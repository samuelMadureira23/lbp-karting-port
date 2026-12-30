"""S2: bombd (TCP + SSL3) -- enquadramento, NetcodeTransaction em XML, handshake `connect` e o servico `directory`.

Especificacao em PROTOCOLO.md §3 (cada fato com fonte). Resumo:
- quadro: u32 BE tamanho (= 20 + payload) | 16 B de MD5 (zeros, ninguem confere) | u8 tipo | u8 origem (0xFE) |
  u16 destino (0xFFFF) | payload XML UTF-8 terminado em 0x00;
- tipos: 97 KeepAlive (payload vazio, so o 0x00), 100 ReliableNetcodeData (o XML);
- XML: `<service name=S><transaction id=N type=T><method> M <param><name> k </name><value> v </value></param>...
  </method></transaction></service>` (formato literal do EBOOT 0x1158e60/0x1158eb0);
- estados: espera `connect:startConnect` -> espera `connect:timeSyncRequest` -> conectado (servico proprio).
"""
from __future__ import annotations

import base64
import logging
import socket
import socketserver
import struct
import threading
import time
import os
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from .sessoes import Sessoes
from .ssl3 import Ssl3Error, Ssl3Server
from .ticket import parse_ticket

log = logging.getLogger("bombd")

PT_KEEPALIVE, PT_NETCODE = 97, 100
HEADER_LEN = 24
MAX_PAYLOAD = 64 * 1024
REQUEST, REPLY = "TRANSACTION_TYPE_REQUEST", "TRANSACTION_TYPE_REPLY"
BOMBD_VERSION = "3.2.8"          # PROTOCOLO.md §3.4: valor que o servidor anuncia; o jogo so imprime (EBOOT 0x1155080)
BOMBD_OS = "1"

# Servicos anunciados no diretorio: (nome, porta, protocolo). Portas: PROTOCOLO.md §3.6.
SERVICOS_PADRAO = [
    ("directory", 10501, "TCP"),
    ("matchmaking", 10510, "TCP"),
    ("gamemanager", 10505, "TCP"),
    ("gamebrowser", 10412, "TCP"),
]


# ---------------------------------------------------------------- quadro
def encode_frame(payload: bytes, ptype: int = PT_NETCODE) -> bytes:
    body = payload + b"\x00"
    return struct.pack(">I", 20 + len(body)) + bytes(16) + struct.pack(">BBH", ptype, 0xFE, 0xFFFF) + body


def read_frame(sock) -> tuple[int, bytes]:
    """Le um quadro inteiro de um objeto com recv(n) (socket ou Ssl3Server). Devolve (tipo, payload sem o 0x00)."""
    def exact(n: int) -> bytes:
        out = b""
        while len(out) < n:
            c = sock.recv(n - len(out))
            if not c:
                raise ConnectionError("conexao fechada")
            out += c
        return out
    hdr = exact(HEADER_LEN)
    length = struct.unpack_from(">I", hdr, 0)[0]
    ptype = hdr[20]
    if length < 20 or length - 20 > MAX_PAYLOAD:
        raise ValueError(f"tamanho de quadro invalido {length}")
    payload = exact(length - 20)
    return ptype, payload.rstrip(b"\x00")


# ---------------------------------------------------------------- transacao
@dataclass
class Transacao:
    service: str
    method: str
    id: int = 0
    type: str = REQUEST
    params: list[tuple[str, str]] = field(default_factory=list)
    error: str = ""

    def get(self, name: str, default: str = "") -> str:
        vals = [v for k, v in self.params if k == name]
        return ",".join(vals) if vals else default   # nomes repetidos unidos por virgula (PROTOCOLO.md §3.2)

    def reply(self, **params) -> "Transacao":
        return Transacao(self.service, self.method, self.id, REPLY, [(k, str(v)) for k, v in params.items()])

    def reply_error(self, error: str) -> "Transacao":
        return Transacao(self.service, self.method, self.id, REPLY, [], error)


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def encode_transacao(t: Transacao) -> bytes:
    out = [f'<service name="{_esc(t.service)}"><transaction id="{t.id}" type="{t.type}"><method> {_esc(t.method)} ']
    if t.error:
        out.append(f"<error>{_esc(t.error)}</error>")
    for k, v in t.params:
        out.append(f"<param><name> {_esc(k)} </name><value> {_esc(v)} </value></param>")
    out.append("</method></transaction></service>")
    return "".join(out).encode("utf-8")


def parse_transacao(payload: bytes) -> Transacao:
    root = ET.fromstring(payload.decode("utf-8", "replace"))
    if root.tag != "service":
        raise ValueError(f"raiz XML inesperada <{root.tag}>")
    tr = root.find("transaction")
    if tr is None:
        raise ValueError("sem <transaction>")
    m = tr.find("method")
    method = (m.text or "").split()[0] if m is not None and (m.text or "").split() else ""
    params = []
    for p in tr.iter("param"):
        params.append(((p.findtext("name") or "").strip(), (p.findtext("value") or "").strip()))
    err = (tr.findtext(".//error") or "").strip()
    return Transacao(root.get("name", ""), method, int(tr.get("id", "0")), tr.get("type", ""), params, err)


# ---------------------------------------------------------------- blob do servicesList
def _w_str(s: str) -> bytes:
    if not s:
        return struct.pack(">i", 0)
    b = s.encode("ascii")
    return struct.pack(">i", len(b) + 1) + b + b"\x00"


def services_list_blob(servicos: list[dict]) -> bytes:
    """ClusterServiceList (PROTOCOLO.md §3.5): ate 8 entradas, as vazias como 8 bytes zero.
    Cada servico tem UMA instancia aqui (um servidor so)."""
    out = b""
    for s in servicos[:8]:
        out += _w_str(s["nome"]) + struct.pack(">i", 1)
        out += _w_str(s["host"]) + _w_str(s["uuid"]) + _w_str(str(s["porta"])) + _w_str(s["protocolo"])
        out += struct.pack(">ii", 0, s["chave"])
    return out + bytes(8 * (8 - min(len(servicos), 8)))


def parse_services_list_blob(blob: bytes) -> list[dict]:
    """Inverso de services_list_blob (o cliente de teste usa para conferir)."""
    p = 0

    def r_int():
        nonlocal p
        v = struct.unpack_from(">i", blob, p)[0]
        p += 4
        return v

    def r_str():
        nonlocal p
        n = r_int()
        if n <= 0:
            return ""
        s = blob[p:p + n - 1].decode("ascii")
        p += n
        return s

    out = []
    for _ in range(8):
        nome, n = r_str(), r_int()
        for _ in range(n):
            out.append({"nome": nome, "host": r_str(), "uuid": r_str(), "porta": int(r_str() or 0),
                        "protocolo": r_str(), "ordem": r_int(), "chave": r_int()})
    return out


# ---------------------------------------------------------------- relogio
_T0_MS = int(time.time() * 1000)
_T0_PERF = time.perf_counter()


def server_time() -> int:
    """Relogio em ms como int32 com sinal (PROTOCOLO.md §3.4: o cliente so usa por diferenca)."""
    ms = _T0_MS + int((time.perf_counter() - _T0_PERF) * 1000)
    return struct.unpack(">i", struct.pack(">I", ms & 0xFFFFFFFF))[0]


ENTRADA_RESERVA_S = float(os.environ.get("LBPK_ENTRADA_RESERVA_S", "5"))


# ---------------------------------------------------------------- servidor
class BombdContexto:
    """O que as conexoes compartilham: chave/certificado, sessoes, o cluster e o endereco anunciado."""

    def __init__(self, key, cert_der: bytes, sessoes: Sessoes, anunciar: str, estrito: bool = False,
                 servicos=SERVICOS_PADRAO):
        self.key, self.cert_der, self.sessoes = key, cert_der, sessoes
        self.anunciar, self.estrito = anunciar, estrito
        self.cluster_uuid = str(uuid.uuid4())
        self.servicos = [{"nome": n, "porta": p, "protocolo": pr, "uuid": str(uuid.uuid4())} for n, p, pr in servicos]
        self.eventos: list[str] = []   # resumo para o teste e o log
        self.gameserver = None          # S5 (gameserver.GameServer), posto pelo __main__ (T-267)
        self.passos = None              # versao.Passos, posto pelo __main__ (T-537)

        # T-467 (teste da rede ruim, rede_ruim.py): "IP de quem pede=IP anunciado;..." faz um dos jogadores passar pelo
        # intermediario e o outro nao. Vazio (sempre, fora do teste) = o mesmo IP para todos.
        self.anuncios = dict(x.split("=", 1) for x in os.environ.get("LBPK_ANUNCIA_PARA", "").split(";") if "=" in x)

    def anuncia_para(self, ip: str) -> str:
        return self.anuncios.get(ip, self.anunciar)

    def servico(self, nome: str) -> dict:
        return next(s for s in self.servicos if s["nome"] == nome)


class _Handler(socketserver.BaseRequestHandler):
    servico_nome = "directory"
    servicos_extra: tuple[str, ...] = ()   # outros nomes de servico aceitos nesta porta
    vazio_se_desconhecido = False          # metodo sem tx_: resposta vazia (True) ou erro methodNotFound
    ctx: BombdContexto

    def handle(self) -> None:
        ctx, peer = self.ctx, f"{self.client_address[0]}:{self.client_address[1]}"
        self.request.settimeout(60)
        tls = Ssl3Server(self.request, ctx.key, ctx.cert_der)
        try:
            tls.handshake()
        except (Ssl3Error, ConnectionError, OSError, ValueError) as e:
            log.warning("%s %s: handshake SSL falhou: %s", self.servico_nome, peer, e)
            ctx.eventos.append(f"ssl_falhou:{e}")
            return
        log.info("%s %s: SSL ok (%s, hello %s)", self.servico_nome, peer, tls.cipher_name(), tls.hello)
        ctx.eventos.append(f"ssl_ok:{tls.cipher_name()}")
        self.tls, self.sessao, self.estado = tls, None, "startConnect"
        timer = threading.Timer(3.0, self._keepalive)   # um keepalive inicial; depois so em resposta (§3.1)
        timer.daemon = True
        timer.start()
        try:
            while True:
                ptype, payload = read_frame(tls)
                if ptype == PT_KEEPALIVE:
                    self._keepalive()
                    continue
                try:
                    t = parse_transacao(payload)
                except (ET.ParseError, ValueError) as e:
                    log.warning("%s %s: XML invalido (%s): %r", self.servico_nome, peer, e, payload[:200])
                    return
                log.info("%s %s <- %s:%s id=%d %s", self.servico_nome, peer, t.service, t.method, t.id,
                         [(k, v if len(v) < 60 else v[:57] + "...") for k, v in t.params])
                resp = self._despacha(t)
                if resp is None:
                    return
                for r in resp if isinstance(resp, list) else [resp]:   # resposta + avisos do servidor (O-4)
                    self._envia(r)
        except (ConnectionError, OSError, Ssl3Error, ValueError) as e:
            log.info("%s %s: fim da conexao (%s)", self.servico_nome, peer, e)
        finally:
            timer.cancel()
            tls.close()

    # --- envio ---
    def _keepalive(self) -> None:
        try:
            self.tls.sendall(encode_frame(b"", PT_KEEPALIVE))
        except (OSError, Ssl3Error):
            pass

    def _envia(self, t: Transacao) -> None:
        log.info("%s -> %s:%s %s%s", self.servico_nome, t.service, t.method, t.params, f" ERRO {t.error}" if t.error else "")
        self.tls.sendall(encode_frame(encode_transacao(t)))

    # --- maquina de estados ---
    def _despacha(self, t: Transacao) -> Transacao | None:
        if t.method == "logClientMessage":   # antes do handshake tambem; o gamemanager grava o texto (O-4b)
            fn = getattr(self, "tx_logClientMessage", None)
            return fn(t) if fn else t.reply()
        if self.estado == "startConnect":
            if t.service != "connect" or t.method != "startConnect":
                log.warning("esperava connect:startConnect, veio %s:%s", t.service, t.method)
                return None
            return self._start_connect(t)
        if self.estado == "timeSyncRequest":
            if t.service != "connect" or t.method != "timeSyncRequest":
                log.warning("esperava connect:timeSyncRequest, veio %s:%s", t.service, t.method)
                return None
            self.estado = "conectado"
            self.ctx.eventos.append("timeSync")
            return t.reply(serverTime=server_time())
        if t.service != self.servico_nome and t.service not in self.servicos_extra:
            return t.reply_error("serviceMismatch")
        fn = getattr(self, "tx_" + t.method, None)
        if fn is None:
            self.ctx.eventos.append(f"nao_atendido:{t.service}:{t.method}")
            if self.vazio_se_desconhecido:
                # O-4: aprender o que o jogo pede sem derrubar a conexao; cada metodo novo fica no log. Com ERRO e nao
                # vazio: o callback do jogo olha o erro primeiro; vazio, ele decodifica parametro ausente (NULL) e le
                # lixo sem limite (RE do requestPlayerCount, func_001B267C/func_00F753BC; o4f caiu logo depois).
                log.warning("NAO ATENDIDO: %s:%s %s (respondido com erro)", t.service, t.method, t.params)
                return t.reply_error("methodNotImplemented")
            return t.reply_error("methodNotFound")
        return fn(t)

    def _start_connect(self, t: Transacao) -> Transacao | None:
        ctx = self.ctx
        tk = {}
        raw = t.get("NPTicket")
        if raw:
            try:
                tk = parse_ticket(base64.b64decode(raw + "=" * (-len(raw) % 4)))
            except ValueError:
                tk = {"formato": "base64 invalido", "online_id": ""}
        sess = ctx.sessoes.achar(t.get("SessionUUID"))
        if sess is None and t.get("SessionKey"):
            try:
                k = base64.b64decode(t.get("SessionKey").split(",")[0])
                if len(k) == 4:
                    sess = ctx.sessoes.por_chave(struct.unpack(">i", k)[0])
            except ValueError:
                pass
        nome = (tk.get("online_id") or t.get("username") or "").strip()
        if sess is None:
            if ctx.estrito:
                return t.reply_error("notLoggedIn")
            # modo leniente (padrao da T-214): sem login no PlayerConnect, cria a sessao aqui
            sess = ctx.sessoes.criar(nome or "anonimo", self.client_address[0])
            log.warning("startConnect sem sessao do PlayerConnect conhecida (SessionUUID=%r): criei %s para %r",
                        t.get("SessionUUID"), sess.session_id, sess.username)
        elif nome and nome.lower() != sess.username.lower():
            if ctx.estrito:
                return t.reply_error("ticketMismatch")
            # Dois jogos no mesmo IP com login no mesmo segundo: o PlayerConnect acha a sessao pelo IP (ultimo_por_ip) e da a do outro.
            # Os dois viravam um jogador so e um derrubava o outro (t529-queda2, 28/12). Quem diz quem ele e, e o tiquete.
            ip = self.client_address[0]
            certa = ctx.sessoes.por_nome(nome, ip) or ctx.sessoes.criar(nome, ip)
            log.info("startConnect: a sessao e de %s e o tiquete e de %s; vale o tiquete", sess.username, nome)
            sess = certa
        self.sessao, self.estado = sess, "timeSyncRequest"
        ctx.eventos.append(f"startConnect:{sess.username}:{tk.get('formato', 'sem tiquete')}")
        svc = ctx.servico(self.servico_nome)
        return t.reply(bombd_version=BOMBD_VERSION, bombd_builddate="2026-11-14", bombd_OS=BOMBD_OS,
                       bombd_ServerIP=ctx.anuncia_para(self.client_address[0]), bombd_ServerPort=svc["porta"], serveruuid=svc["uuid"],
                       clusteruuid=ctx.cluster_uuid, username=sess.username, userid=sess.player_id)


class DirectoryHandler(_Handler):
    servico_nome = "directory"

    def tx_getServiceList(self, t: Transacao) -> Transacao:
        ctx = self.ctx
        lista = [dict(s, host=ctx.anuncia_para(self.client_address[0]), chave=self.sessao.chave) for s in ctx.servicos]
        ctx.eventos.append(f"getServiceList:{len(lista)}")
        return t.reply(ClusterUUID=ctx.cluster_uuid,
                       servicesList=base64.b64encode(services_list_blob(lista)).decode())


# Configuracao do matchmaking que o gamemanager entrega no startConnect (MMConfigFile) e o matchmaking no getConfigFile.
# Escrita por nos com os nomes que o leitor do jogo conhece (netcodematchmakingconfigloader.cpp; EBOOT 0x1167cc8..0x1167e80:
# Version, ThresholdDecaySetting/ValuePair seconds+threshold, MatchSizeDecaySetting type+maxmatchsize+default/ValuePair
# seconds+matchsize, LonelinessReductionMultiplier seconds+multiplier+maxapplications). Ate 8 karts; qualquer tamanho de
# partida e aceito desde o inicio (servidor de amigos, poucos jogadores).
MM_CONFIG = (
    '<Version name="lbpk_server" value="1"/>'
    '<ThresholdDecaySetting timeout="4" seconds="10" threshold="1.0"><ValuePair seconds="0" threshold="0.0"/>'
    '</ThresholdDecaySetting>'
    '<MatchSizeDecaySetting type="1" maxmatchsize="8" default="true"><ValuePair seconds="0" matchsize="1"/><ValuePair seconds="7" matchsize="1"/>'
    '</MatchSizeDecaySetting>'
    '<LonelinessReductionMultiplier seconds="10" multiplier="1" maxapplications="1"/>'
    # T-267 (o4l): a nota de cada partida (GetMatchQuality, func_001A54A8) comeca em 0.0 e so soma o weight dos
    # AdvancedFilter que casam (o valor do jogador = PossibleValue default, ou "_ANY" = casa sempre). O avaliador
    # (func_001A9020) so escolhe nota > 0.0; sem nenhum filtro a nota e 0, nada e escolhido e o jogo chama um vtable
    # NULO (NULL_CALL lr=0x001A9190, run o4l). Um filtro em __JOIN_MODE=OPEN (a partida do servidor tem esse atributo).
    # O valor do PossibleValue e o TEXTO do elemento (o parser func_001A6BF8 so le o atributo default).
    '<AdvancedFilter name="__JOIN_MODE" weight="1.0"><PossibleValue default="true">OPEN</PossibleValue></AdvancedFilter>'
).encode()


# Grupo de pod (docs/ONLINE_POD.md): o jogo hospeda a sala com SERVER_TYPE=kartPark. O nome e o comum, lbpk_<dono>: quem entra
# sabe o nome do dono (PORT_POD_JUNTO). Ate 4 jogadores (POD_Player01..04_Placer).


# t529-jog5/jog6: o convidado que pede a sala no instante em que o pod dele acaba de carregar fica preso em "entrando" (a tela de carga
# ainda esta sumindo e o jogo nao abre outra). Ate a sala valer para ele passam POD_ESPERA_S desde o 1o pedido da conexao; o jogo repete de
# 5 em 5 s, alternando lbpk_<dono> e lbpk_pod, entao o pedido que vale e o 3o, aos 10 s: qualquer valor entre 5 e 10 da no mesmo.
POD_ESPERA_S = 8.0
# T-532: quem sai do pod para uma fase para de pedir; a volta e outra chegada, com outra tela Loading, e o relogio recomeca. No pod o jogo pede de
# 5 em 5 s: 12 s = dois pedidos seguidos que faltaram, mais 2 s de folga. Um engasgo menor nao conta; se contar a toa, custa mais 10 s de espera.
POD_SUMIU_S = 12.0
# Na volta o 1o pedido sai quando a carga do pod COMECA (t532-ens2: 5 s antes de o pod aparecer), e nao quando acaba, como no boot. Mais 5 s: a sala
# vale no pedido dos 15 s (lbpk_pod primeiro) ou dos 20 s, ou seja, 10 a 15 s depois do pod, a mesma folga do boot.
POD_VOLTA_S = POD_ESPERA_S + 5.0


def e_pod(partida: dict) -> bool:
    return dict(partida.get("atributos") or []).get("SERVER_TYPE") == "kartPark"


class GameManagerHandler(_Handler):
    """S3 (T-234): handshake `connect` + o que o jogo pedir. O Karting fala `gamebrowser` por esta mesma conexao
    (PROTOCOLO.md §3.6). Metodos ainda sem regra respondem vazio e ficam no log (NAO ATENDIDO)."""
    servico_nome = "gamemanager"
    servicos_extra = ("gamebrowser", "temp_gamemanager")   # joinGame vem como temp_gamemanager (copia do servico, RE)
    vazio_se_desconhecido = True

    def _start_connect(self, t: Transacao) -> Transacao | None:
        r = super()._start_connect(t)
        if r is not None and not r.error:   # o jogo le MMConfigFile/MMConfigFileSize daqui (EBOOT 0x1165438)
            r.params += [("MMConfigFile", base64.b64encode(MM_CONFIG).decode()), ("MMConfigFileSize", str(len(MM_CONFIG)))]
        return r

    def tx_leaveCurrentGame(self, t: Transacao) -> Transacao:
        """T-267 O-5b: o jogador sai da partida (menu, fim do online). Como no Bombd (spec), um gamename diferente da
        partida atual e ignorado: o Karting manda leave da sala antiga do pod depois de entrar em outra."""
        nome = self.sessao.username if self.sessao else ""
        jogo = next((j for j, p in self._partidas().items() if any(x[1] == nome for x in p["jogadores"])), None)
        pedido = t.get("gamename")
        if jogo is None or (pedido and pedido != jogo):
            return t.reply()
        gs = self.ctx.gameserver
        if gs is None or not gs.expulsa(jogo, nome, "leaveCurrentGame"):
            sai_da_partida(self.ctx, jogo, nome, "UserRequested")   # sem conexao no S5: so a lista da partida
        return t.reply()

    # O-4c (T-234): o X na Community do pod pede gamebrowser:listGamesMatchmaking (searchData = lista de atributos
    # __IS_RANKED=0, __JOIN_MODE=OPEN, __MM_MODE_G=OPEN; region=scea). Vazio, o jogo diz "The matchmaking session
    # failed for some reason". Resposta pelos nomes do EBOOT (serverGameListHeader 0x1165c10, serverGameList 0x1165c28,
    # gameListTimeOfDeath 0x1168ac0); formato do cabecalho pela spec do mnrserveremu (BombGameList.SerializeHeader:
    # u32 n, u32 0, 3 strings u32 tamanho+texto+zero, 255 zeros; a lista: os jogos + 255 zeros). Ainda sem jogos.
    # T-267: o servidor mantem UMA partida aberta (topologia em estrela: a corrida passa pelo S5). Layout do Karting
    # (RE, docs/ONLINE_MAPA.md §2.9): str = u32 BE tamanho + bytes + zero (o tamanho conta o zero; sem ele o jogo copia o nome sem
    # terminador e manda lixo no reserveSlotsInGameForGroup, run o4p). Cabecalho: u32 jogos, u32 0, str clusterUUID,
    # str host_ip, str host_port, str serverUUID (= o serveruuid deste gamemanager: assim o cliente nao troca de
    # gamemanager). Registro: u32 jogadores, u32 0, [jogadores], str gamename, str dono, u32 atributos, pares, u32 0.
    # __MAX_PLAYERS e obrigatorio (sem ele o jogo recusa a partida: tam do grupo <= 0).
    JOGO_NOME = "lbpk_lan_1"
    # COMM_CHECKSUM (T-267, run o5zd): ao receber o joinGameCompleted o cliente compara este atributo da partida com
    # o checksum da propria tabela de NetMessage (soma do 1o campo das 72 entradas + 0x48 + 0x233, impresso com %d;
    # 87659 no EBOOT 1.20). Diferente (ou ausente = "UNKNOWN") -> liga a trava que descarta TODA NetMessage que
    # chega (o jogo fica no LOADING). LBPK_COMM_CHECKSUM troca o valor para outra versao do jogo.
    COMM_CHECKSUM = os.environ.get("LBPK_COMM_CHECKSUM", "87659")
    # SERVER_TYPE (T-267 passo 2, RE do EBOOT 1.20): fora do Pod o cliente so manda a posicao do proprio kart (KartNetState
    # 0x02, func_0071DBC0, a cada 0,1 s) se este atributo da sessao for "competitive" (func_0063352C, chamada em
    # func_0071E6B0). Sem ele os dois correm e nenhum ve o outro. LBPK_SERVER_TYPE=nenhum volta ao comportamento antigo.
    SERVER_TYPE = os.environ.get("LBPK_SERVER_TYPE", "competitive")
    JOGO_ATRIBUTOS = (("__MAX_PLAYERS", "8"), ("__IS_RANKED", "0"), ("__JOIN_MODE", "OPEN"), ("__MM_MODE_G", "OPEN"),
                      ("COMM_CHECKSUM", COMM_CHECKSUM)) + (
                          () if SERVER_TYPE == "nenhum" else (("SERVER_TYPE", SERVER_TYPE),))

    @classmethod
    def _atributos_b64(cls, atributos) -> str:
        """Campo attributes do joinGameCompleted, em base64: u32 contagem e, para cada atributo, chave e valor como
        u32 tamanho (com o NUL) + bytes, big-endian (cliente: func_00197814 -> func_001B267C -> func_00191034; cada
        string tem no maximo 0x20 bytes, func_00F75614)."""
        at = [(k[:31], v[:31]) for k, v in list(atributos)[:32]]
        return base64.b64encode(struct.pack(">I", len(at)) + b"".join(cls._s(k) + cls._s(v) for k, v in at)).decode()

    @classmethod
    def _com_checksum(cls, atributos) -> list:
        """Os atributos da partida com COMM_CHECKSUM (a partida hospedada por jogador pode nao trazer)."""
        at = [(k, v) for k, v in atributos if k != "COMM_CHECKSUM"]
        return at + [("COMM_CHECKSUM", cls.COMM_CHECKSUM)]

    @staticmethod
    def _s(v: str) -> bytes:
        b = v.encode()
        return struct.pack(">I", len(b) + 1) + b + bytes(1)

    # Partidas abertas (T-267): a do servidor so com LBPK_JOGO_DO_SERVIDOR=1 (sem host ela para na tela LOADING: o
    # cliente manda ao host, destino 0xFE, e ninguem responde, run o4s); as outras sao hospedadas por um jogador
    # (gamemanager:hostGame) e o S5 so repassa. nome -> {dono, atributos [(k, v)], jogadores [(uid, nome, handler)]}.
    def _partidas(self) -> dict:
        ctx = self.ctx
        if getattr(ctx, "partidas", None) is None:
            ctx.partidas = {}
            if os.environ.get("LBPK_JOGO_DO_SERVIDOR") == "1":
                ctx.partidas[self.JOGO_NOME] = {"dono": "", "atributos": list(self.JOGO_ATRIBUTOS), "jogadores": []}
        return ctx.partidas

    def _lista_de_jogos(self, t: Transacao) -> Transacao:
        ctx = self.ctx
        svc = ctx.servico(self.servico_nome)
        # Sala fechada (ja largou) ou que nao e OPEN FICA FORA da lista. Ate a exp14 ela ia com __JOIN_MODE=CLOSED: a nota
        # dela no MM_CONFIG dava 0, o jogo nao escolhia nenhuma e chamava um vtable nulo (NULL_CALL lr=0x001A9190, queda do
        # anfitriao em 28/12 21:12, docs/ONLINE_MAPA.md §2.19). Lista vazia so da o aviso "matchmaking failed" (o4t).
        todos = self._partidas() if ctx.gameserver is not None else {}
        jogos = {n: j for n, j in todos.items() if not self._fechada(n) and not self._cheia(n)
                 and not e_pod(j) and dict(j["atributos"]).get("__JOIN_MODE") == "OPEN"}
        cab = (struct.pack(">II", len(jogos), 0) + self._s(ctx.cluster_uuid) + self._s(ctx.anuncia_para(self.client_address[0]))
               + self._s(str(svc["porta"])) + self._s(svc["uuid"]))
        lista = b""
        for nome, j in jogos.items():
            at = j["atributos"]
            lista += (struct.pack(">II", 0, 0) + self._s(nome) + self._s(j["dono"])
                      + struct.pack(">I", len(at))
                      + b"".join(self._s(k) + self._s(v) for k, v in at) + struct.pack(">I", 0))
        return t.reply(serverGameListHeader=base64.b64encode(cab + bytes(64)).decode(),
                       serverGameList=base64.b64encode(lista + bytes(64)).decode(),
                       gameListTimeOfDeath=int(time.time()) + 3600)

    def _fechada(self, jogo: str) -> bool:
        """T-267 O-5b: a sala do SimServer ja largou (quem chega no meio nao entra na corrida)."""
        host = getattr(self.ctx.gameserver, "ao_host", None)
        return hasattr(host, "aberta") and not host.aberta(jogo)

    def _cheia(self, jogo: str) -> bool:
        p = self._partidas().get(jogo) or {}
        vagas = str(dict(p.get("atributos") or []).get("__MAX_PLAYERS", "8"))
        return len(p.get("jogadores") or []) >= (int(vagas) if vagas.isdigit() else 8)

    def _cedo_demais(self, jogo: str) -> bool:
        """O convidado acabou de chegar ao pod dele? So vale para sala de pod; o relogio e por conexao (quem cai e volta conta de novo) e recomeca depois de POD_SUMIU_S sem pedido (foi jogar)."""
        p = self._partidas().get(jogo)
        if p is not None and not e_pod(p):
            return False
        agora = time.monotonic()
        if agora - getattr(self, "_pod_visto", agora) > POD_SUMIU_S:
            self._pod_desde, self._pod_espera = None, POD_VOLTA_S
        self._pod_visto = agora
        self._pod_desde = getattr(self, "_pod_desde", None) or agora      # conta tambem o pedido feito antes de o pod existir
        falta = getattr(self, "_pod_espera", POD_ESPERA_S) - (agora - self._pod_desde)
        if p is None or falta <= 0 or (self.sessao and p["dono"] == self.sessao.username):
            return False
        log.info("reserva em %s cedo demais (faltam %.1f s): gameNotFound, o jogo pede de novo", jogo, falta)
        return True

    def _passo(self, passo: str, jogo: str) -> None:
        """T-537: so o pod conta; quem ja se juntou nao volta a "entrando" quando o grupo muda de sala."""
        if self.ctx.passos is not None and e_pod(self._partidas().get(jogo) or {}):
            self.ctx.passos.marca(self.client_address[0], passo)

    def tx_reserveSlotsInGameForGroup(self, t: Transacao) -> Transacao:
        cedo = self._cedo_demais(t.get("gamename"))
        if cedo or t.get("gamename") not in self._partidas():
            return t.reply_error("gameNotFound")
        if self._fechada(t.get("gamename")) or self._cheia(t.get("gamename")):
            return t.reply_error("gameFull")
        chave = uuid.uuid4().hex[:16]
        self.ctx.eventos.append(f"reserva:{t.get('username')}")
        return t.reply(reservationKey=chave)

    def _porta(self, jogo: str) -> int:
        gs = self.ctx.gameserver
        return getattr(gs, "porta_pod", None) or gs.endereco[1] if e_pod(self._partidas()[jogo]) else gs.endereco[1]

    def tx_joinGame(self, t: Transacao) -> Transacao | list:
        gs = self.ctx.gameserver
        jogo = t.get("gamename")
        if gs is None or jogo not in self._partidas():
            return t.reply_error("gameNotFound")
        if self._fechada(jogo):
            return t.reply_error("gameFull")
        sid = int.from_bytes(os.urandom(4), "big") & 0x7FFFFFFF
        salt = int.from_bytes(os.urandom(4), "big") & 0x7FFFFFFF
        gs.registra(sid, salt)
        nome = self.sessao.username if self.sessao else "?"
        # joinGameCompleted vai pela TCP deste gamemanager quando o cliente terminar o RUDP (startConnect+timeSync no S5)
        gs.ao_pronto[sid] = lambda c, h=self, n=nome, j=jogo: h._join_completo(n, j, c)
        self.ctx.eventos.append(f"joinGame:{nome}")
        self._passo("entrando", jogo)
        return t.reply(listenIP=self.ctx.anuncia_para(self.client_address[0]), listenPort=self._porta(jogo), hashSalt=salt, sessionId=sid)

    # hostGame (RE func_00196C90, estado DoRequestGameHostInfo): guest, attributesCount, attributes. Resposta como a do
    # joinGame (o S5); a partida entra na lista com o jogador como dono e primeiro da playerlist.
    # O Karting manda a memoria do objeto (visto na t529-um1): u32 vtable e, por atributo, 0x44 B = u32 vtable, char nome[32], char valor[32];
    # quantos, so em attributesCount. O outro formato (contagem e strings com tamanho) e o das respostas.
    @staticmethod
    def _le_atributos(b64, quantos=0):
        try:
            b = base64.b64decode(b64 or "")
        except ValueError:
            return []
        if len(b) >= 4 + 0x44 and struct.unpack_from(">I", b, 0)[0] > 32:
            t = lambda p: b[p:p + 32].split(bytes(1))[0].decode("latin-1")
            quantos = int(quantos) if str(quantos or "").isdigit() else 0
            regs = [(t(p + 4), t(p + 36)) for p in range(4, 4 + 0x44 * min(quantos, 32), 0x44) if p + 0x44 <= len(b)]
            return [r for r in regs if r[0]]
        out, pos = [], 4
        try:
            n = struct.unpack_from(">I", b, 0)[0] if len(b) >= 4 else 0
            for _ in range(min(n, 32)):
                par = []
                for _ in range(2):
                    k = struct.unpack_from(">I", b, pos)[0]
                    par.append(b[pos + 4:pos + 4 + k].rstrip(bytes(1)).decode("latin-1"))
                    pos += 4 + k
                out.append(tuple(par))
        except struct.error:
            pass
        return out

    def tx_hostGame(self, t: Transacao) -> Transacao:
        gs = self.ctx.gameserver
        if gs is None or not self.sessao:
            return t.reply_error("noGameServer")
        nome = self.sessao.username
        attrs = self._le_atributos(t.get("attributes"), t.get("attributesCount"))
        log.info("hostGame de %s: attributesCount=%s atributos=%s (bruto %s)", nome, t.get("attributesCount"), attrs,
                 (t.get("attributes") or "")[:120])
        jogo = f"lbpk_{nome}"[:0x1F]
        base = dict(self.JOGO_ATRIBUTOS)
        if dict(attrs).get("SERVER_TYPE") == "kartPark":
            base["__MAX_PLAYERS"] = "4"
        base.update(dict(attrs))
        self._partidas()[jogo] = {"dono": nome, "atributos": list(base.items()), "jogadores": []}
        sid = int.from_bytes(os.urandom(4), "big") & 0x7FFFFFFF
        salt = int.from_bytes(os.urandom(4), "big") & 0x7FFFFFFF
        gs.registra(sid, salt)
        gs.ao_pronto[sid] = lambda c, h=self, n=nome, j=jogo: h._join_completo(n, j, c)
        self.ctx.eventos.append(f"hostGame:{nome}")
        return t.reply(listenIP=self.ctx.anuncia_para(self.client_address[0]), listenPort=self._porta(jogo), hashSalt=salt, sessionId=sid,
                       gamename=jogo)

    # playerlist (RE func_00197814 -> func_0019B630 por entrada): entradas de 0x34 B big-endian: +0 u32 playerid,
    # +4 u32 userid, +8 nome (0x24 B, com zero), +0x2C u32 convidados, +0x30 u32 0. Vazia, o jogo cai logo depois do
    # joinGameCompleted (NULL_CALL lr=0x0062DD94, run o4q: a partida sem jogador). Vai o proprio jogador que entrou.
    @staticmethod
    def _entrada_jogador(playerid: int, userid: int, nome: str, convidados: int = 0) -> bytes:
        n = nome.encode()[:0x23]
        return struct.pack(">II", playerid, userid) + n + bytes(0x24 - len(n)) + struct.pack(">II", convidados, 0)

    def _join_completo(self, nome: str, jogo=None, conexao=None) -> None:
        jogo = jogo or self.JOGO_NOME
        sess = self.sessao
        uid = int(getattr(sess, "player_id", 0) or 0)
        p = self._partidas().setdefault(jogo, {"dono": "", "atributos": list(self.JOGO_ATRIBUTOS), "jogadores": []})
        # avisa quem ja esta na partida (playerJoined, pela TCP de cada um)
        for (_u, n, h) in p["jogadores"]:
            if n == nome:
                continue
            av = Transacao("gamemanager", "playerJoined", h._prox_id(), REQUEST,
                           [("gamename", jogo), ("playername", nome), ("playerid", str(uid)), ("userid", str(uid)),
                            ("numGuests", "0")])
            try:
                h._envia(av)
            except (OSError, Ssl3Error) as e:
                log.warning("playerJoined para %s nao foi (%s)", n, e)
        if conexao is not None:
            conexao.nome = nome
            gs0 = getattr(self.ctx, "gameserver", None)
            if gs0 is not None:   # T-267 O-5b: voltou (reconexao): a conexao velha do mesmo nome sai antes
                threading.Thread(target=gs0.expulsa, args=(jogo, nome, "voltou por outra conexao", conexao),
                                 daemon=True).start()
        p["jogadores"] = [x for x in p["jogadores"] if x[1] != nome] + [(uid, nome, self)]
        if conexao is not None:
            conexao.jogo = jogo   # o S5 repassa por partida (e o 0xFE vai ao dono)
            conexao.jogador = uid
            conexao.sala_pod = e_pod(p)
            conexao.dono = (p["dono"] == nome)
        lista = b"".join(self._entrada_jogador(u, u, n) for (u, n, _h) in p["jogadores"])
        ev = Transacao("gamemanager", "joinGameCompleted", self._prox_id(), REQUEST,
                       [("gamename", jogo), ("gamebrowsername", jogo), ("gameid", "1"),
                        ("numplayerslist", str(len(p["jogadores"]))), ("playerlist", base64.b64encode(lista).decode()),
                        ("attributes", self._atributos_b64(self._com_checksum(p["atributos"])))])
        self.ctx.eventos.append(f"joinGameCompleted:{nome}")
        self._passo("pod", jogo)
        try:
            self._envia(ev)
        except (OSError, Ssl3Error) as e:
            log.warning("joinGameCompleted nao foi (%s)", e)
        # T-267: o servidor e o anfitriao (SimServer): RandomSeed + PlayerCreateInfo + sync objects ao que entrou
        gs = getattr(self.ctx, "gameserver", None)
        host = getattr(gs, "ao_host", None)
        if conexao is not None and not conexao.dono and hasattr(host, "entrou"):
            # T-467: quem dispara a entrada e a 1a mensagem do jogo (ele so fala depois de receber o joinGameCompleted;
            # SimServer.__call__). Com 0,3 s fixos e atraso de internet, a semente e os objetos chegavam por UDP antes do
            # joinGameCompleted, que vem por TCP. O relogio fica so de reserva.
            t = threading.Timer(ENTRADA_RESERVA_S, host.entrou, args=(gs, conexao))
            t.daemon = True
            t.start()

    def _prox_id(self) -> int:
        self._id_srv = getattr(self, "_id_srv", 1000) + 1
        return self._id_srv

    def tx_listGamesMatchmaking(self, t: Transacao) -> Transacao:
        return self._lista_de_jogos(t)

    def tx_listGames(self, t: Transacao) -> Transacao:
        return self._lista_de_jogos(t)

    def _na_pista(self, pid: int) -> int:
        n = 0
        for p in (getattr(self.ctx, "partidas", None) or {}).values():
            if str(dict(p.get("atributos") or []).get("TRACK_CREATIONID", "")) == str(pid):
                n += len(p.get("jogadores") or [])
        return n

    def tx_requestPlayerCount(self, t: Transacao) -> Transacao:
        # O-4f: o planeta da historia pede quantos jogam em cada pista. requestParams (base64, BE): str chave
        # ("TRACK_CREATIONID"), u32 N, N x (u32 id da pista, u32 jogadores). A resposta e o mesmo parametro no mesmo
        # formato (callback func_00193D20, ate 100 pares); devolvemos o pedido com tudo 0 = ninguem jogando.
        rp = base64.b64decode(t.get("requestParams") or "")
        try:
            n = struct.unpack_from(">I", rp, 0)[0]
            if n > 0x20:
                raise ValueError("chave longa")
            fim = 4 + n
            k = struct.unpack_from(">I", rp, fim)[0]
            if k > 100 or len(rp) < fim + 4 + 8 * k:
                raise ValueError("lista")
            pares = [struct.unpack_from(">I", rp, fim + 4 + 8 * i)[0] for i in range(k)]
            # T-267: jogadores por pista = os das partidas hospedadas com TRACK_CREATIONID igual; LBPK_CONTAGEM_TESTE=N
            # soma N a todas (so experimento: ver se o Play da fase oferece o RaceModePicker com gente na pista).
            extra = int(os.environ.get("LBPK_CONTAGEM_TESTE", "0") or 0)
            out = rp[:fim] + struct.pack(">I", k) + b"".join(
                struct.pack(">II", pid, self._na_pista(pid) + extra) for pid in pares)
        except (struct.error, ValueError) as e:
            log.warning("requestPlayerCount: requestParams estranho (%s); respondo lista vazia", e)
            chave = b"TRACK_CREATIONID" + bytes(1)
            out = struct.pack(">I", len(chave)) + chave + struct.pack(">I", 0)
        return t.reply(requestParams=base64.b64encode(out).decode())

    def tx_logClientMessage(self, t: Transacao) -> Transacao:
        # O-4b: o jogo manda o proprio log de erro (caminho do fonte + texto); o log normal corta em 60 caracteres
        for k, v in t.params:
            if k == "message":
                log.warning("%s LOG DO JOGO: %s", self.servico_nome, v)
        return t.reply()


class MatchmakingHandler(_Handler):
    """S4 (T-234): handshake `connect` + getConfigFile; beginMatchmaking/cancelMatchmaking ainda respondem vazio."""
    servico_nome = "matchmaking"
    vazio_se_desconhecido = True
    SALA = GameManagerHandler.JOGO_NOME

    def tx_getConfigFile(self, t: Transacao) -> Transacao:
        return t.reply(configFile=base64.b64encode(MM_CONFIG).decode(), configFileSize=len(MM_CONFIG),
                       configOutOfDate="false")

    # T-267: jogar uma fase com Online Play pede matchmaking:beginMatchmaking (filtros DIFFICULTY_SETTING, MODE_TYPE,
    # SPEED_CLASS, TRACK_GROUP, TRACK_CREATIONID; RE func_006374A8). O servidor escolhe: aviso matchmakingBegin
    # (matchmakingBeginTime) e, havendo partida hospedada por OUTRO jogador, requestJoinGame (gameName, host_uuid,
    # host_cluster_uuid, host_ip, host_port, reservationKey; strings EBOOT 0x11686b0..0x11687c0). Sem partida o cliente
    # decide sozinho (esperado: hospedar, gamemanager:hostGame) [I].
    def _aviso(self, metodo: str, params: list) -> None:
        self._id_srv = getattr(self, "_id_srv", 2000) + 1
        try:
            self._envia(Transacao("matchmaking", metodo, self._id_srv, REQUEST, params))
        except (OSError, Ssl3Error) as e:
            log.warning("%s nao foi (%s)", metodo, e)

    def tx_beginMatchmaking(self, t: Transacao) -> list:
        ctx = self.ctx
        nome = self.sessao.username if self.sessao else "?"
        log.info("beginMatchmaking de %s: %s", nome, [(k, (v or "")[:80]) for k, v in t.params if k != "SessionKey"])
        ctx.eventos.append(f"beginMatchmaking:{nome}")
        out = [t.reply()]
        partidas = getattr(ctx, "partidas", None) or {}
        alvo = next((j for j, p in partidas.items() if p.get("dono") and p["dono"] != nome and not e_pod(p)), None)
        # T-529: o lider de um pod escolheu a fase no computador. Os filtros so trazem __JOIN_MODE e __IS_RANKED (t529-fase1): a pista ele diz
        # depois, ja na sala (EventSettings). Vai para a sala do servidor; o grupo ele mesmo chama (0x48).
        pod = next((p for p in partidas.values() if e_pod(p) and p.get("dono") == nome), None)
        if alvo is None and pod and self.SALA in partidas:
            alvo = self.SALA
            host = getattr(ctx.gameserver, "ao_host", None)
            if hasattr(host, "grupo"):
                host.grupo[alvo] = max(1, len(pod["jogadores"]))     # a corrida espera o grupo, nao um numero fixo
            ctx.lideres_de_pod = getattr(ctx, "lideres_de_pod", set()) | {nome}
        elif alvo is None and nome in getattr(ctx, "lideres_de_pod", ()) and any(x[1] == nome for x in partidas.get(self.SALA, {}).get("jogadores", ())):
            # t529-volta3: "Return to Pod" do lider, ainda na sala da corrida, e o MESMO pedido. A sala do pod acabou quando os dois foram para a
            # corrida; sem resposta o Play da fase seguinte nao faz nada. Ganha um pod novo com o mesmo nome; o grupo ele chama (0x48).
            alvo = f"lbpk_{nome}"[:0x1F]
            partidas[alvo] = {"dono": nome, "jogadores": [], "atributos": list({**dict(GameManagerHandler.JOGO_ATRIBUTOS),
                                                                                 "__MAX_PLAYERS": "4", "SERVER_TYPE": "kartPark"}.items())}
        gm = ctx.servico("gamemanager")

        def depois():
            self._aviso("matchmakingBegin", [("matchmakingBeginTime", str(server_time()))])
            if alvo:
                self._aviso("requestJoinGame", [("gameName", alvo), ("host_uuid", gm["uuid"]),
                                                ("host_cluster_uuid", ctx.cluster_uuid), ("host_ip", ctx.anuncia_para(self.client_address[0])),
                                                ("host_port", str(gm["porta"])),
                                                ("reservationKey", uuid.uuid4().hex[:16])])
                log.info("requestJoinGame -> %s entra em %s", nome, alvo)
        threading.Timer(0.3, depois).start()
        return out

    def tx_cancelMatchmaking(self, t: Transacao) -> Transacao:
        threading.Timer(0.2, lambda: self._aviso("matchmakingCanceled", [])).start()
        return t.reply()


class _TCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = False
    daemon_threads = True


def sai_da_partida(ctx, jogo: str, nome: str, motivo: str = "UserRequested") -> None:
    """T-267 O-5b: tira o jogador da lista da partida e avisa os que ficam (gamemanager:playerLeft gamename,
    playername, reason -- nomes do EBOOT 0x1167050 e da spec do Bombd). Partida de jogador vazia some da lista; a do
    servidor fica (vazia)."""
    p = (getattr(ctx, "partidas", None) or {}).get(jogo)
    if p is None or not any(x[1] == nome for x in p["jogadores"]):
        return
    p["jogadores"] = [x for x in p["jogadores"] if x[1] != nome]
    log.info("partida %s: %s saiu (%s); ficam %d", jogo, nome, motivo, len(p["jogadores"]))
    ctx.eventos.append(f"playerLeft:{nome}")
    for (_u, n, h) in p["jogadores"]:
        av = Transacao("gamemanager", "playerLeft", h._prox_id(), REQUEST,
                       [("gamename", jogo), ("playername", nome), ("reason", motivo)])
        try:
            h._envia(av)
        except (OSError, Ssl3Error) as e:
            log.warning("playerLeft para %s nao foi (%s)", n, e)
    if p.get("dono") and not p["jogadores"]:
        ctx.partidas.pop(jogo, None)


def ouvinte_de_saida(ctx):
    """Para gameserver.ao_sair: a conexao do S5 acabou (RESET, queda, leave) -> sai da partida, a menos que o mesmo
    jogador ja esteja de volta por outra conexao (reconexao)."""
    def f(srv, c, motivo: str) -> None:
        if not c.jogo or not c.nome:
            return
        if any(d.jogo == c.jogo and d.nome == c.nome for d in srv.conexoes.values()):
            return
        sai_da_partida(ctx, c.jogo, c.nome, "UserRequested")
    return f


def make_server(ctx: BombdContexto, host: str, port: int, handler=DirectoryHandler) -> _TCPServer:
    h = type(handler.__name__, (handler,), {"ctx": ctx})
    srv = _TCPServer((host, port), h)
    ctx.servico(handler.servico_nome)["porta"] = srv.server_address[1]   # anuncia a porta real (0 = livre)
    return srv


# ---------------------------------------------------------------- lado cliente (teste)
class BombdClient:
    """Fala com um servico bombd como o jogo falaria (usado pelo cliente de teste)."""

    def __init__(self, host: str, port: int, timeout: float = 15.0):
        from .ssl3 import Ssl3Client
        s = socket.create_connection((host, port), timeout=timeout)
        self.tls = Ssl3Client(s)
        self.tls.handshake()
        self.next_id = 1

    def call(self, service: str, method: str, **params) -> Transacao:
        t = Transacao(service, method, self.next_id, REQUEST, [(k, str(v)) for k, v in params.items()])
        self.next_id += 1
        self.tls.sendall(encode_frame(encode_transacao(t)))
        while True:
            ptype, payload = read_frame(self.tls)
            if ptype == PT_KEEPALIVE:
                continue
            r = parse_transacao(payload)
            if r.id != t.id or r.type != REPLY:
                raise ValueError(f"resposta inesperada id={r.id} tipo={r.type}")
            return r

    def espera(self, method: str) -> Transacao:
        """Le ate chegar um aviso do servidor (REQUEST) com este metodo (T-267: joinGameCompleted)."""
        while True:
            ptype, payload = read_frame(self.tls)
            if ptype == PT_KEEPALIVE:
                continue
            r = parse_transacao(payload)
            if r.type == REQUEST and r.method == method:
                return r

    def close(self) -> None:
        self.tls.close()
