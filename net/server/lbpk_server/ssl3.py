"""SSL 3.0 minimo (RFC 6101), lado servidor e lado cliente, em Python puro.

Origem: adaptado de `net/server/allstars_server/ssl3.py` do port irmao All-Stars (nosso ecossistema, mesmo dono).
La o lado servidor foi provado contra o cliente SSL embutido de um jogo PS3 de 2012 (SSLv2/v3 ClientHello, RC4).
Mudancas aqui:
- sem pycryptodome (RC4/RSA de `cripto.py`, biblioteca padrao);
- RC4-MD5 (0x0004) preferida, porque e a suite do bombd (PROTOCOLO.md §2.1); RC4-SHA (0x0005) aceita;
- fila de mensagens de handshake (varias mensagens num registro), necessaria para o lado cliente;
- `Ssl3Client`, usado pelo cliente de teste para provar o servidor sem o jogo.
Sem renegociacao, retomada de sessao nem certificado de cliente. Inseguro (SSLv3/RC4): so 127.0.0.1/LAN.
"""
from __future__ import annotations

import hashlib
import os
import socket
import struct
import threading

from .cripto import RC4, RsaKey, cert_public_key

V30 = 0x0300
CT_CCS, CT_ALERT, CT_HS, CT_APP = 20, 21, 22, 23
HS_CHELLO, HS_SHELLO, HS_CERT, HS_SDONE, HS_CKX, HS_FIN = 1, 2, 11, 14, 16, 20
SUITES = {0x0004: ("md5", 16), 0x0005: ("sha1", 20)}   # ordem = preferencia do servidor
SUITE_NAMES = {0x0004: "SSLv3 RC4-MD5", 0x0005: "SSLv3 RC4-SHA"}
PAD1, PAD2 = 0x36, 0x5C


class Ssl3Error(Exception):
    pass


def _h(name: str, *parts: bytes) -> bytes:
    h = hashlib.new(name)
    for p in parts:
        h.update(p)
    return h.digest()


def _padlen(name: str) -> int:
    return 48 if name == "md5" else 40


def derive(secret: bytes, r1: bytes, r2: bytes, n: int) -> bytes:
    """SSLv3: MD5(secret + SHA1('A'*i + secret + r1 + r2)) concatenado ate n bytes (RFC 6101 §6.1, §6.2.2)."""
    out, i = b"", 1
    while len(out) < n:
        out += _h("md5", secret, _h("sha1", bytes([0x40 + i]) * i, secret, r1, r2))
        i += 1
    return out[:n]


def finished(master: bytes, hs: bytes, sender: bytes) -> bytes:
    """Finished do SSLv3 (RFC 6101 §5.6.9): MD5 e SHA1 com pad1/pad2."""
    md5 = _h("md5", master, bytes([PAD2]) * 48, _h("md5", hs, sender, master, bytes([PAD1]) * 48))
    sha = _h("sha1", master, bytes([PAD2]) * 40, _h("sha1", hs, sender, master, bytes([PAD1]) * 40))
    return md5 + sha


class _Dir:
    """Estado de cifra de um sentido."""

    def __init__(self):
        self.rc4: RC4 | None = None
        self.mac_key = b""
        self.mac_name = ""
        self.seq = 0

    def mac(self, ct: int, data: bytes) -> bytes:
        n = _padlen(self.mac_name)
        inner = _h(self.mac_name, self.mac_key, bytes([PAD1]) * n, struct.pack(">QBH", self.seq, ct, len(data)), data)
        return _h(self.mac_name, self.mac_key, bytes([PAD2]) * n, inner)


def _keys(master: bytes, crand: bytes, srand: bytes, suite: int):
    mac_name, ml = SUITES[suite]
    kb = derive(master, srand, crand, 2 * ml + 32)
    return mac_name, kb[:ml], kb[ml:2 * ml], kb[2 * ml:2 * ml + 16], kb[2 * ml + 16:]   # cmac smac ckey skey


class _Ssl3Base:
    def __init__(self, sock: socket.socket):
        self.s = sock
        self.rd, self.wr = _Dir(), _Dir()
        self.buf = b""        # bytes crus do socket
        self.hsq = b""        # bytes de handshake ainda nao consumidos
        self.hs_msgs = b""    # transcricao (para o Finished)
        self.app = b""
        self.suite = 0
        self.wlock = threading.Lock()

    # --- registros ---
    def _recv_exact(self, n: int) -> bytes:
        while len(self.buf) < n:
            c = self.s.recv(65536)
            if not c:
                raise ConnectionError("conexao fechada pelo outro lado")
            self.buf += c
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _read_record(self):
        ct, ver, ln = struct.unpack(">BHH", self._recv_exact(5))
        data = self._recv_exact(ln)
        if self.rd.rc4 is not None:
            data = self.rd.rc4.decrypt(data)
            ml = SUITES[self.suite][1]
            body, mac = data[:-ml], data[-ml:]
            if self.rd.mac(ct, body) != mac:
                raise Ssl3Error("MAC do registro nao confere")
            self.rd.seq += 1
            data = body
        if ct == CT_ALERT:
            raise Ssl3Error(f"alerta recebido: nivel {data[0]} codigo {data[1]}" if len(data) >= 2 else "alerta")
        return ct, ver, data

    def _write_record(self, ct: int, data: bytes) -> None:
        if self.wr.rc4 is not None:
            data = self.wr.rc4.encrypt(data + self.wr.mac(ct, data))
            self.wr.seq += 1
        self.s.sendall(struct.pack(">BHH", ct, V30, len(data)) + data)

    def _hs(self, typ: int, body: bytes) -> bytes:
        m = struct.pack(">B", typ) + len(body).to_bytes(3, "big") + body
        self.hs_msgs += m
        return m

    def _read_hs(self, want: int, record_hash: bool = True) -> bytes:
        while True:
            if len(self.hsq) >= 4:
                n = int.from_bytes(self.hsq[1:4], "big")
                if len(self.hsq) >= 4 + n:
                    break
            ct, _ver, data = self._read_record()
            if ct != CT_HS:
                raise Ssl3Error(f"esperava handshake {want}, veio registro {ct}")
            self.hsq += data
        n = int.from_bytes(self.hsq[1:4], "big")
        msg, self.hsq = self.hsq[:4 + n], self.hsq[4 + n:]
        if msg[0] != want:
            raise Ssl3Error(f"esperava handshake {want}, veio {msg[0]}")
        if record_hash:
            self.hs_msgs += msg
        return msg

    def _read_ccs(self) -> None:
        ct, _v, data = self._read_record()
        if ct != CT_CCS:
            raise Ssl3Error(f"esperava ChangeCipherSpec, veio {ct}")

    def cipher_name(self) -> str:
        return SUITE_NAMES.get(self.suite, "?")

    # --- dados de aplicacao (interface de socket) ---
    def recv(self, n: int) -> bytes:
        while not self.app:
            ct, _v, data = self._read_record()
            if ct == CT_APP:
                self.app += data
            elif ct == CT_HS:
                raise Ssl3Error("renegociacao nao suportada")
        out, self.app = self.app[:n], self.app[n:]
        return out

    def sendall(self, data: bytes) -> None:
        with self.wlock:
            for i in range(0, len(data), 16384):
                self._write_record(CT_APP, data[i:i + 16384])

    def settimeout(self, t) -> None:
        self.s.settimeout(t)

    def close(self) -> None:
        try:
            self.s.close()
        except OSError:
            pass


class Ssl3Server(_Ssl3Base):
    """Embrulha um socket TCP ja aceito. Depois de handshake(), `hello` resume o ClientHello (para o log)."""

    def __init__(self, sock: socket.socket, key: RsaKey, cert_der: bytes):
        super().__init__(sock)
        self.key, self.cert_der = key, cert_der
        self.hello: dict = {}

    def _read_v2_hello(self):
        """ClientHello no formato SSLv2 (RFC 6101 ap. E). O desafio vira o client_random (alinhado a direita
        em 32 B); a mensagem sem o cabecalho de 2 B entra na transcricao."""
        h = self._recv_exact(2)
        n = ((h[0] & 0x7F) << 8) | h[1]
        b = self._recv_exact(n)
        if b[0] != 1:
            raise Ssl3Error(f"registro SSLv2 tipo {b[0]} (esperava CLIENT-HELLO)")
        cver, cs_len, sid_len, ch_len = struct.unpack_from(">HHHH", b, 1)
        p = 9
        specs = [int.from_bytes(b[p + i:p + i + 3], "big") for i in range(0, cs_len, 3)]
        p += cs_len + sid_len
        challenge = b[p:p + ch_len]
        self.hs_msgs += b
        suites = [x for x in specs if x < 0x10000]   # specs >= 0x10000 sao cifras so do SSLv2
        return cver, challenge[-32:].rjust(32, b"\x00"), suites

    def handshake(self) -> None:
        first = self.s.recv(1, socket.MSG_PEEK) if not self.buf else self.buf[:1]
        if not first:
            raise ConnectionError("conexao fechada antes do ClientHello")
        if first[0] & 0x80:
            cver, crand, suites = self._read_v2_hello()
            fmt = "SSLv2"
        else:
            b = self._read_hs(HS_CHELLO)[4:]
            cver = struct.unpack_from(">H", b, 0)[0]
            crand = b[2:34]
            p = 34
            p += 1 + b[p]
            n = struct.unpack_from(">H", b, p)[0]
            p += 2
            suites = [struct.unpack_from(">H", b, p + i)[0] for i in range(0, n, 2)]
            fmt = "SSLv3"
        self.hello = {"formato": fmt, "versao": f"0x{cver:04X}", "suites": [f"{s:04X}" for s in suites]}
        self.suite = next((s for s in SUITES if s in suites), 0)
        if not self.suite:
            self._write_record(CT_ALERT, bytes([2, 40]))   # handshake_failure
            raise Ssl3Error(f"nenhuma suite RC4 em comum: {self.hello['suites']}")
        srand = os.urandom(32)
        out = self._hs(HS_SHELLO, struct.pack(">H", V30) + srand + b"\x20" + os.urandom(32)
                       + struct.pack(">HB", self.suite, 0))
        c = self.cert_der
        out += self._hs(HS_CERT, (len(c) + 3).to_bytes(3, "big") + len(c).to_bytes(3, "big") + c)
        out += self._hs(HS_SDONE, b"")
        self._write_record(CT_HS, out)

        enc = self._read_hs(HS_CKX)[4:]
        if len(enc) == self.key.size + 2:   # cliente estilo TLS (com prefixo de tamanho)
            enc = enc[2:]
        pm = self.key.decrypt_pkcs1(enc)
        if pm is None or len(pm) != 48:
            raise Ssl3Error(f"pre-master invalido ({len(enc)} B cifrados)")
        master = derive(pm, crand, srand, 48)
        mac_name, cmac, smac, ckey, skey = _keys(master, crand, srand, self.suite)

        self._read_ccs()
        self.rd.rc4, self.rd.mac_key, self.rd.mac_name = RC4(ckey), cmac, mac_name
        expect = finished(master, self.hs_msgs, b"CLNT")
        if self._read_hs(HS_FIN)[4:] != expect:
            raise Ssl3Error("Finished do cliente nao confere")
        self._write_record(CT_CCS, b"\x01")
        self.wr.rc4, self.wr.mac_key, self.wr.mac_name = RC4(skey), smac, mac_name
        self._write_record(CT_HS, self._hs(HS_FIN, finished(master, self.hs_msgs, b"SRVR")))


class Ssl3Client(_Ssl3Base):
    """Lado cliente (so para o cliente de teste). Aceita qualquer certificado e guarda o DER em `server_cert`."""

    def __init__(self, sock: socket.socket, suites=(0x0004,)):
        super().__init__(sock)
        self.offer = list(suites)
        self.server_cert = b""

    def handshake(self) -> None:
        crand = os.urandom(32)
        body = struct.pack(">H", V30) + crand + b"\x00" + struct.pack(">H", 2 * len(self.offer))
        body += b"".join(struct.pack(">H", s) for s in self.offer) + b"\x01\x00"
        self._write_record(CT_HS, self._hs(HS_CHELLO, body))

        sh = self._read_hs(HS_SHELLO)[4:]
        if struct.unpack_from(">H", sh, 0)[0] != V30:
            raise Ssl3Error("servidor nao respondeu SSL 3.0")
        srand = sh[2:34]
        p = 34 + 1 + sh[34]
        self.suite = struct.unpack_from(">H", sh, p)[0]
        if self.suite not in self.offer:
            raise Ssl3Error(f"servidor escolheu suite nao oferecida {self.suite:04X}")
        cm = self._read_hs(HS_CERT)[4:]
        first_len = int.from_bytes(cm[3:6], "big")
        self.server_cert = cm[6:6 + first_len]
        self._read_hs(HS_SDONE)

        pm = struct.pack(">H", V30) + os.urandom(46)
        self._write_record(CT_HS, self._hs(HS_CKX, cert_public_key(self.server_cert).encrypt_pkcs1(pm)))
        master = derive(pm, crand, srand, 48)
        mac_name, cmac, smac, ckey, skey = _keys(master, crand, srand, self.suite)
        self._write_record(CT_CCS, b"\x01")
        self.wr.rc4, self.wr.mac_key, self.wr.mac_name = RC4(ckey), cmac, mac_name
        self._write_record(CT_HS, self._hs(HS_FIN, finished(master, self.hs_msgs, b"CLNT")))

        self._read_ccs()
        self.rd.rc4, self.rd.mac_key, self.rd.mac_name = RC4(skey), smac, mac_name
        expect = finished(master, self.hs_msgs, b"SRVR")
        if self._read_hs(HS_FIN)[4:] != expect:
            raise Ssl3Error("Finished do servidor nao confere")
