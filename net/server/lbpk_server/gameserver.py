"""S5 gameserver: o UDP confiavel ("RUDP", netcodereliableudp.cpp) da partida do LBP Karting (T-267).

Especificacao do lado do cliente por engenharia reversa estatica do EBOOT 1.20 (docs/ONLINE_MAPA.md §2.9, PROTOCOLO.md §4).
Codigo nosso; nada aqui fala com a internet.

Pacote (big-endian; byte 0 = tipo):
  0x60 RESET     20 B  [4..7] seq, [12..15] MAGIC                                  sem HMAC
  0x61 KEEPALIVE 16 B  [4..7] now, [8..11] now                                     sem HMAC
  0x62 SYN       20 B  [2..3] HMAC16, [4..7] seq, [8..11] sessionId, [12..15] MAGIC, [16..19] seq inicial dos 0x66
  0x63 ACK       16 B  [1] tipo confirmado, [4..7] seq confirmada, [8..11] now de quem manda
  0x64 XML       16+n  [1] 1 no ultimo fragmento, [2..3] id da mensagem, [4..7] seq, [8..11] HMAC32, [16..] ate 0x400 B
  0x65 JOGO      8+n   [1] remetente, [2..3] destino, [4..5] n, [6..7] HMAC16                     nao confiavel
  0x66 JOGO      16+n  [1] remetente, [2] destino, [3] ult+tam alto, [4..7] seq, [8..9] id, [10..11] tam,
                       [12..13] HMAC16, [14..15] n                                               confiavel
HMAC: chave = hashSalt (u32 BE, 4 bytes); A = MD5((k^0x5c)+dados), B = MD5((k^0x36)+A); dobra 16 = XOR das palavras
little-endian de 16 bits de B; dobra 32 = XOR das palavras little-endian de 32 bits; o campo do HMAC vai zerado no calculo.
Por cima dos 0x64 vai o XML do bombd (o mesmo de bombd.encode_transacao) com o byte zero no fim, sem o quadro TCP.
"""
from __future__ import annotations

import hashlib
import logging
import os
import select
import socket
import struct
import threading
import time
from dataclasses import dataclass, field

from . import bombd

log = logging.getLogger("gameserver")

MAGIC = 0x012DFC36
T_RESET, T_KEEPALIVE, T_SYN, T_ACK, T_XML, T_JOGO_NC, T_JOGO = 0x60, 0x61, 0x62, 0x63, 0x64, 0x65, 0x66
FRAG = 0x400
REENVIO_MS = (500, 700, 1400, 4000)      # o ritmo do proprio jogo
# T-467: cada pacote perdido segura todos os seguintes (o jogo entrega em ordem). Com a ida e volta medida pelos ACKs, o
# reenvio sai logo depois do prazo em que a resposta deveria ter vindo, e nunca espera mais de 1 s. LBPK_REENVIO_FIXO=1 volta
# aos tempos fixos.
REENVIO_FIXO = os.environ.get("LBPK_REENVIO_FIXO") == "1"
RTO_MIN_MS, RTO_MAX_MS = 150, 1000
# Queda (T-267 O-5b): o cliente manda keepalive 0x61 a cada ~8-9 s mesmo parado no lobby (o5b3: 8 em 70 s) e, correndo,
# 0x65 o tempo todo; 25 s sem nada = caiu (fechou o jogo, perdeu a rede). LBPK_INATIVO_S troca.
INATIVO_S = float(os.environ.get("LBPK_INATIVO_S", "25"))


def agora_ms() -> int:
    """Hora dos pacotes UDP. TEM de ser a mesma do bombd.server_time(): o jogo acerta o relogio dele por aqui (campo +0x244,
    func_0018A81C) e compara com ela toda hora que o anfitriao manda (largada, fim, pos-corrida). Com o time.monotonic() os
    prazos chegavam sempre vencidos (T-433, runs o5a-st5 e st7)."""
    return bombd.server_time() & 0xFFFFFFFF


def _hmac_md5(chave: int, dados: bytes) -> bytes:
    k = struct.pack(">I", chave & 0xFFFFFFFF)
    a = hashlib.md5(bytes(b ^ 0x5C for b in k) + dados).digest()
    return hashlib.md5(bytes(b ^ 0x36 for b in k) + a).digest()


def hmac16(chave: int, dados: bytes) -> int:
    b = _hmac_md5(chave, dados)
    x = 0
    for i in range(8):
        x ^= b[2 * i] | (b[2 * i + 1] << 8)
    return x


def hmac32(chave: int, dados: bytes) -> int:
    b = _hmac_md5(chave, dados)
    x = 0
    for i in range(4):
        x ^= int.from_bytes(b[4 * i:4 * i + 4], "little")
    return x


def _com_h16(chave: int, pkt: bytes, pos: int) -> bytes:
    z = pkt[:pos] + bytes(2) + pkt[pos + 2:]
    return pkt[:pos] + struct.pack(">H", hmac16(chave, z)) + pkt[pos + 2:]


def _confere_h16(chave: int, pkt: bytes, pos: int) -> bool:
    return struct.unpack_from(">H", pkt, pos)[0] == hmac16(chave, pkt[:pos] + bytes(2) + pkt[pos + 2:])


def syn(chave: int, seq: int, sid: int, seq66: int) -> bytes:
    return _com_h16(chave, struct.pack(">BBHIIII", T_SYN, 0, 0, seq, sid, MAGIC, seq66), 2)


def ack(tipo: int, seq: int) -> bytes:
    return struct.pack(">BBHIII", T_ACK, tipo, 0, seq, agora_ms(), 0)


def xml_pkt(chave: int, seq: int, msg_id: int, ultimo: bool, dados: bytes) -> bytes:
    p = struct.pack(">BBHIII", T_XML, 1 if ultimo else 0, msg_id & 0xFFFF, seq, 0, 0) + dados
    return p[:8] + struct.pack(">I", hmac32(chave, p)) + p[12:]


def jogo_pkt(chave: int, remetente: int, destino: int, seq: int, msg_id: int, total: int, ultimo: bool,
             dados: bytes) -> bytes:
    b3 = (0x80 if ultimo else 0) | ((total >> 16) & 0x7F)
    p = struct.pack(">BBBBIHHHH", T_JOGO, remetente & 0xFF, destino & 0xFF, b3, seq, msg_id & 0xFFFF, total & 0xFFFF,
                    0, len(dados)) + dados
    return _com_h16(chave, p, 12)


@dataclass
class Conexao:
    addr: tuple
    chave: int
    sid: int
    c_xml: int                 # proxima seq 0x64 esperada do cliente
    c_jogo: int                # proxima seq 0x66 esperada do cliente
    s_seq: int                 # proximo seq nosso (SYN-ACK, 0x64, RESET)
    s_jogo: int                # proximo seq nosso dos 0x66
    msg_id: int = 1
    conectada: bool = False
    visto: float = field(default_factory=time.monotonic)
    pendentes: dict = field(default_factory=dict)      # (tipo, seq) -> [pacote, proximo_envio, tentativas]
    xml_fora: dict = field(default_factory=dict)       # seq -> (ultimo, msg_id, dados)
    xml_partes: list = field(default_factory=list)
    jogo_fora: dict = field(default_factory=dict)
    jogador: int = 0           # id do remetente nos 0x65/0x66
    jogo: str | None = None    # partida (T-267): o repasse e por partida, nao por sessao
    dono: bool = False         # hospedeiro da partida: recebe o destino 0xFE/0xFFFE
    id_rede: int | None = None  # o id que o proprio cliente poe no byte [1] dos 0x65/0x66 (o4s: 01)
    host_partes: dict = field(default_factory=dict)    # msg_id -> [bytes] (mensagem ao anfitriao em pedacos)
    rtt: float = 0.0           # ida e volta em ms (media movel; 0 = ainda nao medida) e a variacao dela
    rtt_var: float = 0.0
    nome: str = ""             # nome do jogador (o gamemanager poe no joinGameCompleted; T-267 O-5b)


class DuasPortas:
    """T-529: o pod em porta propria (a seguinte). Do pod o grupo vai para a sala da corrida SEM sair do pod antes, e o jogo nao abre uma 2a
    conexao com um ip:porta em que ja esta (t529-fase3: joinGame aceito e nenhum SYN) [I]. O cliente usa a mesma porta local nas duas; por
    isso quem chega por aqui tem a chave (ip, porta, porta do pod)."""

    def __init__(self, normal, host: str, porta: int):
        self.normal, self.porta = normal, porta
        self.pod = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.pod.bind((host, porta))

    def recvfrom(self, n: int):
        prontos = select.select([self.normal, self.pod], [], [], 0.05)[0]
        if not prontos:
            raise socket.timeout
        pkt, addr = prontos[0].recvfrom(n)
        return pkt, addr if prontos[0] is self.normal else (*addr[:2], self.porta)

    def sendto(self, pkt: bytes, addr) -> int:
        return self.pod.sendto(pkt, addr[:2]) if len(addr) == 3 else self.normal.sendto(pkt, addr)

    def close(self) -> None:
        self.normal.close()
        self.pod.close()


class GameServer:
    """Um socket UDP; cada cliente e um par (ip, porta). Sessoes conhecidas: sessionId -> hashSalt (o gamemanager
    registra antes de mandar listenIP/listenPort/hashSalt/sessionId ao cliente)."""

    def __init__(self, host: str, porta: int, ao_xml=None):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((host, porta))
        self.sock.settimeout(0.05)
        self.endereco = self.sock.getsockname()
        self.porta_pod = None
        if porta:                     # nos testes (porta 0) um socket basta
            self.sock = DuasPortas(self.sock, host, porta + 1)
            self.porta_pod = porta + 1
        self.sessoes: dict[int, int] = {}
        self.conexoes: dict[tuple, Conexao] = {}
        self.ao_xml = ao_xml or self._xml_padrao
        self.eventos: list[str] = []
        self._contagem: dict = {}
        self._amostras = 0
        self._amostras_srv = 0
        self._ultimo_resumo = 0.0
        self.ao_pronto: dict = {}   # sessionId -> funcao(conexao): o gamemanager manda joinGameCompleted (T-267)
        # T-267: no Karting o ANFITRIAO da sala e o servidor (IsHost do cliente e sempre 0; RequestHostGame nao tem
        # chamador). Sem jogador dono na partida, o que vai ao 0xFE/0xFFFE chega aqui: funcao(srv, conexao,
        # confiavel, dados) com a mensagem inteira (pedacos 0x66 remontados).
        self.ao_host = None
        # T-267 O-5b: quem quer saber de uma conexao que acabou (RESET, queda, expulsa): funcao(srv, conexao, motivo),
        # chamada com a trava do S5 tomada (o SimServer tira da sala; o gamemanager avisa playerLeft aos outros)
        self.ao_sair: list = []
        self._fim = threading.Event()
        self._trava = threading.Lock()

    # --- sessoes ---
    def registra(self, sid: int, salt: int) -> None:
        self.sessoes[sid & 0xFFFFFFFF] = salt & 0xFFFFFFFF

    # --- laco ---
    def serve_forever(self) -> None:
        log.info("gameserver RUDP em %s:%d", *self.endereco)
        while not self._fim.is_set():
            try:
                pkt, addr = self.sock.recvfrom(0x800)
            except socket.timeout:
                pkt = None
            except OSError:
                pkt = None
            with self._trava:
                if pkt:
                    try:
                        self._recebe(pkt, addr)
                    except (struct.error, ValueError) as e:
                        log.warning("%s: pacote ruim (%s) %s", addr, e, pkt[:24].hex())
                self._reenvia()

    def shutdown(self) -> None:
        self._fim.set()

    def server_close(self) -> None:
        self.sock.close()

    # --- envio ---
    @staticmethod
    def _espera(c: Conexao, tentativas: int) -> float:
        """Segundos ate reenviar um pacote que ja saiu `tentativas` vezes sem ACK."""
        if REENVIO_FIXO or not c.rtt:
            return REENVIO_MS[min(tentativas, 4) - 1] / 1000
        base = max(RTO_MIN_MS, c.rtt + max(30.0, 4 * c.rtt_var))
        return min(RTO_MAX_MS, base * (1, 1.5, 2, 3)[min(tentativas, 4) - 1]) / 1000

    def _manda(self, c: Conexao, pkt: bytes, confiavel: bool = False, ao_ack=None) -> None:
        self.sock.sendto(pkt, c.addr)
        if confiavel:
            seq = struct.unpack_from(">I", pkt, 4)[0]
            t = time.monotonic()
            c.pendentes[(pkt[0], seq)] = [pkt, t + self._espera(c, 1), 1, t, ao_ack]

    def _confirmado(self, c: Conexao, tipo: int, seq: int) -> None:
        p = c.pendentes.pop((tipo, seq), None)
        if p is None:
            return
        if p[2] == 1:       # so o que nao foi reenviado mede a ida e volta (senao nao se sabe de qual envio e o ACK)
            m = (time.monotonic() - p[3]) * 1000
            if not c.rtt:
                c.rtt, c.rtt_var = max(m, 1.0), m / 2
            else:
                c.rtt_var += (abs(m - c.rtt) - c.rtt_var) / 4
                c.rtt += (m - c.rtt) / 8
        if p[4]:
            p[4]()

    def _reenvia(self) -> None:
        t = time.monotonic()
        for c in list(self.conexoes.values()):
            if c.conectada and t - c.visto > INATIVO_S:
                self._remove(c, "inativo %d s" % INATIVO_S)
                continue
            for k, v in list(c.pendentes.items()):
                if t >= v[1]:
                    self.sock.sendto(v[0], c.addr)
                    v[2] += 1
                    v[1] = t + self._espera(c, v[2])

    def _remove(self, c: Conexao, motivo: str) -> None:
        """Fim de uma conexao (com a trava tomada): sai da tabela e avisa os ouvintes de ao_sair."""
        if self.conexoes.get(c.addr) is c:
            self.conexoes.pop(c.addr)
        log.info("%s: conexao encerrada (%s), partida %s, jogador %s", c.addr, motivo, c.jogo, c.jogador)
        self.eventos.append("saiu")
        for f in list(self.ao_sair):
            try:
                f(self, c, motivo)
            except Exception:      # noqa: BLE001 - um ouvinte com erro nao derruba o S5
                log.exception("ao_sair")

    def expulsa(self, jogo: str | None, nome: str, motivo: str, menos=None) -> int:
        """Encerra as conexoes do jogador (pelo nome) nesta partida (saiu pelo gamemanager ou voltou por outra
        conexao); de outra thread (toma a trava). menos = a conexao que fica. Devolve quantas."""
        with self._trava:
            alvo = [c for c in self.conexoes.values()
                    if c.jogo == jogo and c.nome == nome and c is not menos]
            for c in alvo:
                self._remove(c, motivo)
            return len(alvo)

    def envia_xml(self, c: Conexao, t: bombd.Transacao, ao_ack=None) -> None:
        dados = bombd.encode_transacao(t) + bytes(1)
        log.info("gameserver -> %s %s:%s %s", c.addr, t.service, t.method, t.params)
        partes = [dados[i:i + FRAG] for i in range(0, len(dados), FRAG)] or [b""]
        mid = c.msg_id
        c.msg_id = (c.msg_id + 1) & 0xFFFF
        for i, p in enumerate(partes):
            self._manda(c, xml_pkt(c.chave, c.s_seq, mid, i == len(partes) - 1, p), confiavel=True,
                        ao_ack=ao_ack if i == len(partes) - 1 else None)
            c.s_seq = (c.s_seq + 1) & 0xFFFFFFFF

    def envia_jogo(self, c: Conexao, dados: bytes, remetente: int = 0xFE, destino: int | None = None) -> None:
        """Mensagem de jogo confiavel (0x66) do servidor-anfitriao ao cliente, em pedacos de FRAG."""
        destino = (c.id_rede if c.id_rede is not None else c.jogador) if destino is None else destino
        mid = c.msg_id
        c.msg_id = (c.msg_id + 1) & 0xFFFF
        partes = [dados[i:i + FRAG] for i in range(0, len(dados), FRAG)] or [b""]
        for i, d in enumerate(partes):
            if self._amostras_srv < 30:
                self._amostras_srv += 1
                log.info("%s: 0x66 do servidor seq %08x grupo %d (%d B) tipo 0x%02x", c.addr, c.s_jogo, mid, len(d),
                         dados[0] if dados else 0)
            self._manda(c, jogo_pkt(c.chave, remetente, destino, c.s_jogo, mid, len(dados), i == len(partes) - 1, d),
                        confiavel=True)
            c.s_jogo = (c.s_jogo + 1) & 0xFFFFFFFF

    def envia_jogo_nc(self, c: Conexao, dados: bytes, remetente: int = 0xFE, destino: int | None = None) -> None:
        """Mensagem de jogo nao confiavel (0x65): [1] remetente, [2..3] destino, [4..5] n, [6..7] HMAC16."""
        destino = (c.id_rede if c.id_rede is not None else c.jogador) if destino is None else destino
        p = struct.pack(">BBHHH", T_JOGO_NC, remetente & 0xFF, destino & 0xFFFF, len(dados), 0) + dados
        self.sock.sendto(_com_h16(c.chave, p, 6), c.addr)

    def _sem_dono(self, origem: Conexao) -> bool:
        return self.ao_host is not None and not any(
            d.dono and d.jogo == origem.jogo for d in self.conexoes.values() if d is not origem)

    # --- recepcao ---
    def _conta(self, addr, tipo: int, pkt: bytes) -> None:
        """Contagem por tipo (log a cada 10 s) e os primeiros pacotes de jogo em hex: o que o cliente manda depois
        do joinGameCompleted (T-267 o4r: tela LOADING parada)."""
        k = (addr, tipo)
        self._contagem[k] = self._contagem.get(k, 0) + 1
        if tipo in (T_JOGO, T_JOGO_NC) and self._amostras < 40:
            self._amostras += 1
            log.info("%s: amostra 0x%02x %d B: %s", addr, tipo, len(pkt), pkt[:96].hex())
        agora = time.monotonic()
        if agora - self._ultimo_resumo >= 10 and self._contagem:
            self._ultimo_resumo = agora
            log.info("pacotes recebidos (acumulado): %s",
                     ", ".join(f"{a[0]}:{a[1]} 0x{t:02x}={n}" for (a, t), n in sorted(self._contagem.items())))

    def _recebe(self, pkt: bytes, addr) -> None:
        tipo = pkt[0]
        self._conta(addr, tipo, pkt)
        c = self.conexoes.get(addr)
        if c:
            c.visto = time.monotonic()
        if tipo == T_SYN:
            self._syn(pkt, addr, c)
        elif c is None:
            log.info("%s: tipo 0x%02x sem conexao (ignorado)", addr, tipo)
        elif tipo == T_ACK:
            self._confirmado(c, pkt[1], struct.unpack_from(">I", pkt, 4)[0])
        elif tipo == T_KEEPALIVE:
            self.sock.sendto(ack(T_KEEPALIVE, struct.unpack_from(">I", pkt, 4)[0]), addr)
        elif tipo == T_XML:
            self._xml(c, pkt)
        elif tipo == T_JOGO:
            self._jogo(c, pkt)
        elif tipo == T_JOGO_NC:
            self._jogo_nc(c, pkt)
        elif tipo == T_RESET:
            self.eventos.append("reset")
            self._remove(c, "RESET do cliente")
        else:
            log.info("%s: tipo 0x%02x desconhecido (%d B)", addr, tipo, len(pkt))

    def _syn(self, pkt: bytes, addr, c: Conexao | None) -> None:
        _, _, _, seq, sid, magic, seq66 = struct.unpack_from(">BBHIIII", pkt)
        if c is not None and c.sid == sid:
            # SYN repetido (o nosso ACK se perdeu): so confirma de novo
            self.sock.sendto(ack(T_SYN, seq), addr)
            return
        salt = self.sessoes.get(sid)
        candidatos = [salt] if salt is not None else list(set(self.sessoes.values()))
        chave = next((k for k in candidatos if _confere_h16(k, pkt, 2)), None)
        if chave is None:
            log.warning("%s: SYN de sessao %08x com HMAC que nao confere (salts conhecidos: %d)", addr, sid, len(candidatos))
            self.eventos.append("syn_hmac_ruim")
            return
        s0 = agora_ms()
        c = Conexao(addr, chave, sid, c_xml=(seq + 1) & 0xFFFFFFFF, c_jogo=seq66, s_seq=s0, s_jogo=s0 ^ 0x5A5A)
        c.jogador = len([x for x in self.conexoes.values() if x.sid == sid])
        self.conexoes[addr] = c
        log.info("%s: SYN sessao %08x seq %08x (magic %08x); SYN-ACK seq %08x", addr, sid, seq, magic, s0)
        self.sock.sendto(ack(T_SYN, seq), addr)
        self._manda(c, syn(chave, s0, sid, c.s_jogo), confiavel=True)
        c.conectada = True     # o primeiro 0x64 nosso usa o MESMO seq do SYN-ACK (o cliente espera S0, sem +1)
        self.eventos.append("syn")

    def _xml(self, c: Conexao, pkt: bytes) -> None:
        z = pkt[:8] + bytes(4) + pkt[12:]
        if struct.unpack_from(">I", pkt, 8)[0] != hmac32(c.chave, z):
            log.warning("%s: 0x64 com HMAC32 ruim", c.addr)
            return
        seq = struct.unpack_from(">I", pkt, 4)[0]
        self.sock.sendto(ack(T_XML, seq), c.addr)
        if ((seq - c.c_xml) & 0xFFFFFFFF) >= 0x80000000 or seq in c.xml_fora:
            return    # velho ou repetido
        c.xml_fora[seq] = (pkt[1] == 1, struct.unpack_from(">H", pkt, 2)[0], pkt[16:])
        while c.c_xml in c.xml_fora:
            ultimo, _mid, dados = c.xml_fora.pop(c.c_xml)
            c.c_xml = (c.c_xml + 1) & 0xFFFFFFFF
            c.xml_partes.append(dados)
            if ultimo:
                msg = b"".join(c.xml_partes).rstrip(bytes(1))
                c.xml_partes = []
                try:
                    t = bombd.parse_transacao(msg)
                except Exception as e:      # noqa: BLE001 - XML do cliente: so registra
                    log.warning("%s: XML invalido (%s): %r", c.addr, e, msg[:200])
                    continue
                log.info("gameserver <- %s %s:%s %s", c.addr, t.service, t.method,
                         [(k, v if len(v) < 60 else v[:57] + "...") for k, v in t.params])
                self.eventos.append(f"{t.service}:{t.method}")
                pronto = self._ao_pronto(c, t)
                for r in self.ao_xml(self, c, t) or []:
                    self.envia_xml(c, r, ao_ack=pronto)

    def _jogo(self, c: Conexao, pkt: bytes) -> None:
        if not _confere_h16(c.chave, pkt, 12):
            log.warning("%s: 0x66 com HMAC16 ruim", c.addr)
            return
        seq = struct.unpack_from(">I", pkt, 4)[0]
        self.sock.sendto(ack(T_JOGO, seq), c.addr)
        if ((seq - c.c_jogo) & 0xFFFFFFFF) >= 0x80000000 or seq in c.jogo_fora:
            return
        c.jogo_fora[seq] = pkt
        while c.c_jogo in c.jogo_fora:
            p = c.jogo_fora.pop(c.c_jogo)
            c.c_jogo = (c.c_jogo + 1) & 0xFFFFFFFF
            self._repassa_jogo(c, p)

    def _repassa_jogo(self, origem: Conexao, p: bytes) -> None:
        """[I] Estrela: repassa aos outros da mesma sessao (destino 0xFF = todos), com o seq e o HMAC de cada destino."""
        destino = p[2]
        _, rem, _, b3, _seq, mid, tot, _h, n = struct.unpack_from(">BBBBIHHHH", p)
        if origem.id_rede is None:
            origem.id_rede = rem
        if destino == 0xFE and self._sem_dono(origem):
            partes = origem.host_partes.setdefault(mid, [])
            partes.append(p[16:16 + n])
            if b3 & 0x80:
                try:
                    self.ao_host(self, origem, True, b"".join(origem.host_partes.pop(mid)))
                except Exception:      # noqa: BLE001 - erro do anfitriao nao derruba o S5
                    log.exception("anfitriao (SimServer)")
            return
        for c in self.conexoes.values():
            if not self._alvo(origem, c, destino, 0xFF, 0xFE):
                continue
            total = tot | ((b3 & 0x7F) << 16)
            self._manda(c, jogo_pkt(c.chave, rem, destino, c.s_jogo, mid, total, bool(b3 & 0x80), p[16:16 + n]),
                        confiavel=True)
            c.s_jogo = (c.s_jogo + 1) & 0xFFFFFFFF

    @staticmethod
    def _alvo(origem: Conexao, d: Conexao, destino: int, todos: int, host: int) -> bool:
        """[I] Estrela por partida: todos (0xFF/0xFFFF), o hospedeiro (0xFE/0xFFFE, o run o4s mostrou o cliente
        mandando ao 0xFE logo depois do joinGameCompleted) ou um jogador pelo id."""
        if d is origem or d.jogo is None or d.jogo != origem.jogo:
            return False
        if destino == todos:
            return True
        if destino == host:
            return d.dono
        return destino == (d.jogador & (0xFF if todos == 0xFF else 0xFFFF))

    def _jogo_nc(self, c: Conexao, pkt: bytes) -> None:
        if not _confere_h16(c.chave, pkt, 6):
            return
        n = struct.unpack_from(">H", pkt, 4)[0]
        destino = struct.unpack_from(">H", pkt, 2)[0]
        if c.id_rede is None:
            c.id_rede = pkt[1]
        if destino == 0xFFFE and self._sem_dono(c):
            try:
                self.ao_host(self, c, False, pkt[8:8 + n])
            except Exception:      # noqa: BLE001 - erro do anfitriao nao derruba o S5
                log.exception("anfitriao (SimServer)")
            return
        for d in self.conexoes.values():
            if not self._alvo(c, d, destino, 0xFFFF, 0xFFFE):
                continue
            self.sock.sendto(_com_h16(d.chave, pkt[:6] + bytes(2) + pkt[8:8 + n], 6), d.addr)

    # --- camada de cima (XML do bombd) ---
    def _ao_pronto(self, c: Conexao, t: bombd.Transacao):
        """O joinGameCompleted (TCP) so pode sair depois que o jogo TEM a resposta do timeSync (UDP): so ai ele esta no
        estado que o aceita. Antes saia 0,2 s depois do envio, e com atraso ou perda chegava primeiro (T-467)."""
        if t.service != "connect" or t.method != "timeSyncRequest" or c.sid not in self.ao_pronto:
            return None
        cb = self.ao_pronto.pop(c.sid)

        def dispara():
            tm = threading.Timer(0.2, cb, args=(c,))
            tm.daemon = True
            tm.start()
        return dispara

    @staticmethod
    def _xml_padrao(srv: "GameServer", c: Conexao, t: bombd.Transacao):
        if t.service == "connect" and t.method == "startConnect":
            return [t.reply(gameserver="true", serverTime=bombd.server_time())]
        if t.service == "connect" and t.method == "timeSyncRequest":
            return [t.reply(serverTime=bombd.server_time())]
        if t.method == "logClientMessage":
            log.warning("gameserver LOG DO JOGO: %s", t.get("message"))
            return [t.reply()]
        log.warning("gameserver NAO ATENDIDO: %s:%s %s (respondido com erro)", t.service, t.method, t.params)
        return [t.reply_error("methodNotImplemented")]


def make_server(host: str, porta: int, ao_xml=None) -> GameServer:
    return GameServer(host, porta, ao_xml)


# ------------------------------------------------------------------ cliente de teste (o lado do jogo, pela RE)
class ClienteRUDP:
    def __init__(self, host: str, porta: int, sid: int, salt: int, timeout: float = 5.0):
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.connect((host, porta))
        self.s.settimeout(timeout)
        self.salt, self.sid = salt, sid
        self.seq = agora_ms()
        self.seq66 = self.seq ^ 0x1234
        self.msg = 1
        self.s_xml = None

    def _le(self) -> bytes:
        return self.s.recv(0x800)

    def conecta(self) -> None:
        c0 = self.seq
        self.s.send(syn(self.salt, c0, self.sid, self.seq66))
        self.seq = (self.seq + 1) & 0xFFFFFFFF
        viu_ack = viu_syn = False
        while not (viu_ack and viu_syn):
            p = self._le()
            if p[0] == T_ACK and p[1] == T_SYN and struct.unpack_from(">I", p, 4)[0] == c0:
                viu_ack = True
            elif p[0] == T_SYN:
                assert _confere_h16(self.salt, p, 2), "SYN-ACK com HMAC ruim"
                s0 = struct.unpack_from(">I", p, 4)[0]
                self.s_xml = s0
                self.s.send(ack(T_SYN, s0))
                viu_syn = True

    def chama(self, service: str, method: str, **params) -> bombd.Transacao:
        t = bombd.Transacao(service, method, self.msg, bombd.REQUEST, [(k, str(v)) for k, v in params.items()])
        dados = bombd.encode_transacao(t) + bytes(1)
        partes = [dados[i:i + FRAG] for i in range(0, len(dados), FRAG)]
        for i, d in enumerate(partes):
            self.s.send(xml_pkt(self.salt, self.seq, self.msg, i == len(partes) - 1, d))
            self.seq = (self.seq + 1) & 0xFFFFFFFF
        self.msg += 1
        partes = []
        while True:
            p = self._le()
            if p[0] != T_XML:
                continue
            seq = struct.unpack_from(">I", p, 4)[0]
            assert struct.unpack_from(">I", p, 8)[0] == hmac32(self.salt, p[:8] + bytes(4) + p[12:]), "HMAC32 ruim"
            self.s.send(ack(T_XML, seq))
            if seq != self.s_xml:
                continue
            self.s_xml = (self.s_xml + 1) & 0xFFFFFFFF
            partes.append(p[16:])
            if p[1] == 1:
                return bombd.parse_transacao(b"".join(partes).rstrip(bytes(1)))

    def keepalive(self) -> bool:
        n = agora_ms()
        self.s.send(struct.pack(">BBHIII", T_KEEPALIVE, 0, 0, n, n, 0))
        p = self._le()
        return p[0] == T_ACK and p[1] == T_KEEPALIVE and struct.unpack_from(">I", p, 4)[0] == n

    def close(self) -> None:
        self.s.send(struct.pack(">BBHIIII", T_RESET, 0, 0, self.seq, 0, MAGIC, 0))
        self.s.close()
