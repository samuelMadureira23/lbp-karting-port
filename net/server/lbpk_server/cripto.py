"""Cripto minima em Python puro (so biblioteca padrao) para o servidor local do Karting.

O bombd do jogo fala SSL 3.0 com RC4 e troca de chaves RSA (PROTOCOLO.md §2). O OpenSSL 3 do Python nao faz mais
SSL3/RC4 e nao ha pip install nesta frente, entao tudo aqui e escrito a mao:
- RC4;
- RSA: geracao de chave (Miller-Rabin), PKCS#1 v1.5 tipo 2 (cifra) e tipo 1 com SHA-256 (assinatura);
- DER minimo: o suficiente para montar um certificado X.509 v3 autoassinado e ler de volta a chave publica dele;
- PEM da chave privada (PKCS#1) e do certificado.

Inseguro por definicao (SSLv3/RC4, sem tempo constante): usar so em 127.0.0.1/LAN.
"""
from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import os
import secrets


# ---------------------------------------------------------------- RC4
class RC4:
    """Cifra de fluxo RC4 com estado (cada sentido da conexao tem a sua)."""

    def __init__(self, key: bytes):
        s = list(range(256))
        j = 0
        for i in range(256):
            j = (j + s[i] + key[i % len(key)]) & 0xFF
            s[i], s[j] = s[j], s[i]
        self.s, self.i, self.j = s, 0, 0

    def crypt(self, data: bytes) -> bytes:
        s, i, j = self.s, self.i, self.j
        out = bytearray(len(data))
        for k, b in enumerate(data):
            i = (i + 1) & 0xFF
            j = (j + s[i]) & 0xFF
            s[i], s[j] = s[j], s[i]
            out[k] = b ^ s[(s[i] + s[j]) & 0xFF]
        self.i, self.j = i, j
        return bytes(out)

    encrypt = decrypt = crypt


# ---------------------------------------------------------------- RSA
_SMALL_PRIMES = [p for p in range(3, 2000, 2) if all(p % q for q in range(3, int(p ** 0.5) + 1, 2))]


def _probable_prime(n: int, rounds: int = 40) -> bool:
    if n < 2:
        return False
    for p in _SMALL_PRIMES:
        if n % p == 0:
            return n == p
    d, r = n - 1, 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(rounds):
        a = secrets.randbelow(n - 3) + 2
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _gen_prime(bits: int, e: int) -> int:
    while True:
        c = secrets.randbits(bits) | (1 << (bits - 1)) | (1 << (bits - 2)) | 1
        if c % e != 1 and _probable_prime(c):
            return c


class RsaKey:
    def __init__(self, n: int, e: int, d: int = 0, p: int = 0, q: int = 0):
        self.n, self.e, self.d, self.p, self.q = n, e, d, p, q

    @property
    def size(self) -> int:
        return (self.n.bit_length() + 7) // 8

    @classmethod
    def generate(cls, bits: int = 2048, e: int = 65537) -> "RsaKey":
        while True:
            p = _gen_prime(bits // 2, e)
            q = _gen_prime(bits - bits // 2, e)
            n = p * q
            if p != q and n.bit_length() == bits:
                break
        d = pow(e, -1, (p - 1) * (q - 1))
        return cls(n, e, d, p, q)

    def _private(self, c: int) -> int:
        if self.p and self.q:   # CRT
            m1 = pow(c, self.d % (self.p - 1), self.p)
            m2 = pow(c, self.d % (self.q - 1), self.q)
            h = (pow(self.q, -1, self.p) * (m1 - m2)) % self.p
            return m2 + h * self.q
        return pow(c, self.d, self.n)

    # PKCS#1 v1.5 tipo 2 (cifra)
    def encrypt_pkcs1(self, msg: bytes) -> bytes:
        k = self.size
        if len(msg) > k - 11:
            raise ValueError("mensagem grande demais para RSA")
        ps = b""
        while len(ps) < k - 3 - len(msg):
            ps += bytes(b for b in os.urandom(k) if b)
        em = b"\x00\x02" + ps[:k - 3 - len(msg)] + b"\x00" + msg
        return pow(int.from_bytes(em, "big"), self.e, self.n).to_bytes(k, "big")

    def decrypt_pkcs1(self, ct: bytes) -> bytes | None:
        k = self.size
        if len(ct) != k:
            return None
        em = self._private(int.from_bytes(ct, "big")).to_bytes(k, "big")
        if em[:2] != b"\x00\x02":
            return None
        sep = em.find(b"\x00", 2)
        if sep < 10:
            return None
        return em[sep + 1:]

    # PKCS#1 v1.5 tipo 1 com SHA-256 (assinatura do certificado)
    def sign_sha256(self, data: bytes) -> bytes:
        k = self.size
        digest_info = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(data).digest()
        em = b"\x00\x01" + b"\xff" * (k - 3 - len(digest_info)) + b"\x00" + digest_info
        return self._private(int.from_bytes(em, "big")).to_bytes(k, "big")

    def verify_sha256(self, data: bytes, sig: bytes) -> bool:
        k = self.size
        em = pow(int.from_bytes(sig, "big"), self.e, self.n).to_bytes(k, "big")
        digest_info = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(data).digest()
        return em == b"\x00\x01" + b"\xff" * (k - 3 - len(digest_info)) + b"\x00" + digest_info


# ---------------------------------------------------------------- DER minimo
def _len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def tlv(tag: int, body: bytes) -> bytes:
    return bytes([tag]) + _len(len(body)) + body


def der_int(v: int) -> bytes:
    b = v.to_bytes(max(1, (v.bit_length() + 8) // 8), "big")   # +8: bit de sinal sempre 0
    return tlv(0x02, b)


def der_seq(*items: bytes) -> bytes:
    return tlv(0x30, b"".join(items))


def der_set(*items: bytes) -> bytes:
    return tlv(0x31, b"".join(items))


def der_oid(dotted: str) -> bytes:
    parts = [int(x) for x in dotted.split(".")]
    out = bytearray([40 * parts[0] + parts[1]])
    for p in parts[2:]:
        chunk = [p & 0x7F]
        p >>= 7
        while p:
            chunk.append(0x80 | (p & 0x7F))
            p >>= 7
        out += bytes(reversed(chunk))
    return tlv(0x06, bytes(out))


DER_NULL = b"\x05\x00"


def der_read(buf: bytes, off: int = 0) -> tuple[int, bytes, int]:
    """Le um TLV em off. Devolve (tag, conteudo, proximo_offset)."""
    tag = buf[off]
    ln = buf[off + 1]
    off += 2
    if ln & 0x80:
        nb = ln & 0x7F
        ln = int.from_bytes(buf[off:off + nb], "big")
        off += nb
    return tag, buf[off:off + ln], off + ln


def der_children(body: bytes) -> list[tuple[int, bytes]]:
    out, off = [], 0
    while off < len(body):
        tag, val, off = der_read(body, off)
        out.append((tag, val))
    return out


# ---------------------------------------------------------------- X.509 / PEM
OID_RSA = "1.2.840.113549.1.1.1"
OID_SHA256_RSA = "1.2.840.113549.1.1.11"
OID_CN, OID_O, OID_C = "2.5.4.3", "2.5.4.10", "2.5.4.6"
OID_BASIC_CONSTRAINTS = "2.5.29.19"


def _name(cn: str, org: str, country: str) -> bytes:
    return der_seq(
        der_set(der_seq(der_oid(OID_C), tlv(0x13, country.encode()))),       # PrintableString
        der_set(der_seq(der_oid(OID_O), tlv(0x0C, org.encode()))),           # UTF8String
        der_set(der_seq(der_oid(OID_CN), tlv(0x0C, cn.encode()))),
    )


def _utctime(t: _dt.datetime) -> bytes:
    return tlv(0x17, t.strftime("%y%m%d%H%M%SZ").encode())


def spki(key: RsaKey) -> bytes:
    rsa_pub = der_seq(der_int(key.n), der_int(key.e))
    return der_seq(der_seq(der_oid(OID_RSA), DER_NULL), tlv(0x03, b"\x00" + rsa_pub))


def self_signed_cert(key: RsaKey, cn: str, org: str = "lbpk_server local", country: str = "BR",
                     days: int = 3650) -> bytes:
    """Certificado X.509 v3 autoassinado (RSA + SHA-256), DER."""
    now = _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0)
    alg = der_seq(der_oid(OID_SHA256_RSA), DER_NULL)
    name = _name(cn, org, country)
    ext = tlv(0xA3, der_seq(der_seq(der_oid(OID_BASIC_CONSTRAINTS), tlv(0x01, b"\xff"),   # critico
                                    tlv(0x04, der_seq(tlv(0x01, b"\xff"))))))             # CA:TRUE
    tbs = der_seq(
        tlv(0xA0, der_int(2)),                                     # v3
        der_int(secrets.randbits(63) | 1),
        alg,
        name,
        der_seq(_utctime(now - _dt.timedelta(days=1)), _utctime(now + _dt.timedelta(days=days))),
        name,
        spki(key),
        ext,
    )
    return der_seq(tbs, alg, tlv(0x03, b"\x00" + key.sign_sha256(tbs)))


def cert_public_key(cert_der: bytes) -> RsaKey:
    """Le a chave RSA publica de um certificado DER (o cliente de teste usa para o ClientKeyExchange)."""
    _t, cert, _ = der_read(cert_der)
    _t, tbs, _ = der_read(cert)
    kids = der_children(tbs)
    if kids and kids[0][0] == 0xA0:
        kids = kids[1:]
    _t, spk = kids[5]                       # serial, alg, issuer, validity, subject, spki
    _alg, (_bt, bitstr) = der_children(spk)
    _st, rsa_pub, _ = der_read(bitstr[1:])  # pula o byte de bits nao usados; RSAPublicKey ::= SEQUENCE {n, e}
    (_nt, n_body), (_et, e_body) = der_children(rsa_pub)
    return RsaKey(int.from_bytes(n_body, "big"), int.from_bytes(e_body, "big"))


def cert_verify_self(cert_der: bytes) -> bool:
    """Confere a assinatura de um certificado autoassinado com a propria chave."""
    _t, cert, _ = der_read(cert_der)
    kids = der_children(cert)
    tbs = tlv(0x30, kids[0][1])
    sig = kids[2][1][1:]
    return cert_public_key(cert_der).verify_sha256(tbs, sig)


def pem(kind: str, der: bytes) -> str:
    b = base64.b64encode(der).decode()
    lines = [b[i:i + 64] for i in range(0, len(b), 64)]
    return f"-----BEGIN {kind}-----\n" + "\n".join(lines) + f"\n-----END {kind}-----\n"


def unpem(text: str) -> bytes:
    body = [ln for ln in text.strip().splitlines() if not ln.startswith("-----")]
    return base64.b64decode("".join(body))


def key_to_pem(key: RsaKey) -> str:
    dp, dq = key.d % (key.p - 1), key.d % (key.q - 1)
    qinv = pow(key.q, -1, key.p)
    der = der_seq(der_int(0), der_int(key.n), der_int(key.e), der_int(key.d), der_int(key.p), der_int(key.q),
                  der_int(dp), der_int(dq), der_int(qinv))
    return pem("RSA PRIVATE KEY", der)


def key_from_pem(text: str) -> RsaKey:
    _t, body, _ = der_read(unpem(text))
    v = [int.from_bytes(x[1], "big") for x in der_children(body)]
    return RsaKey(n=v[1], e=v[2], d=v[3], p=v[4], q=v[5])


def load_or_create(dir_path: str, cn: str, bits: int = 2048) -> tuple[RsaKey, bytes]:
    """Chave e certificado do servidor em dir_path (gerados na primeira vez; ficam fora do git)."""
    os.makedirs(dir_path, exist_ok=True)
    kp, cp = os.path.join(dir_path, "bombd_key.pem"), os.path.join(dir_path, "bombd_cert.pem")
    if os.path.exists(kp) and os.path.exists(cp):
        with open(kp, encoding="ascii") as f:
            key = key_from_pem(f.read())
        with open(cp, encoding="ascii") as f:
            cert = unpem(f.read())
        return key, cert
    key = RsaKey.generate(bits)
    cert = self_signed_cert(key, cn)
    with open(kp, "w", encoding="ascii") as f:
        f.write(key_to_pem(key))
    with open(cp, "w", encoding="ascii") as f:
        f.write(pem("CERTIFICATE", cert))
    return key, cert
