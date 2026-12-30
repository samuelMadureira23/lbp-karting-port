"""S1: PlayerConnect HTTP (porta 10050) -- o servidor web que o SDK 989services do jogo chama.

Especificacao em PROTOCOLO.md §1 e §4 (cada fato com fonte). Resumo do fluxo:
1. o jogo pede a DEFINICAO de cada servico em `GET resources/<nome>.xml` (Resolver embutido no EBOOT 0x12a5698);
2. chama o servico no `url` da definicao (form ou multipart), com o tiquete NP no `session.login_np`;
3. cada resposta e `<result><status><id/><message/></status><response>...</response></result>`, com os
   cabecalhos X-Status-ID/X-Status-Message (o SDK os le, EBOOT 0x12a5db8).
So o minimo do login ao bombd: login, ping, presenca, logout, EULA, preferencias e `server.select` (que diz onde
esta o diretorio bombd). Criacoes, rankings e comentarios ficam para depois (S6).
"""
from __future__ import annotations

import base64
import binascii
import datetime as _dt
import json
import logging
import re
import urllib.parse
import socketserver
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import escape, quoteattr

from . import anuncio, versao
from .sessoes import Sessao, Sessoes
from .ticket import parse_ticket

log = logging.getLogger("playerconnect")
COOKIE = "playerconnect_session_id"
EULA_TEXTO = ("Servidor LOCAL do port de PC do LittleBigPlanet Karting (lbpk_server). Nao e um servico da Sony. "
              "Seus dados ficam so neste computador ou na sua rede local.")

# --------------------------------------------------------------------------------------------------------------
# Definicoes de servico servidas em resources/<nome>.xml. Escritas por nos a partir da especificacao
# (PROTOCOLO.md §1.3): nome do servico -> (metodo, url, login_required, params, elemento de resposta, atributos).
# params: (nome, tipo, obrigatorio)
SERVICOS = {
    "session.login_np": ("POST", "session/login_np.xml", False,
                         [("platform", "string", True), ("ticket", "binary", True), ("hmac", "string", True),
                          ("console_id", "string", True)],
                         ("login_data", "Hash", [("player_id", "integer"), ("player_name", "string"),
                                                 ("presence", "string"), ("platform", "string"),
                                                 ("login_time", "datetime"), ("ip_address", "string"),
                                                 ("session_id", "string")])),
    "session.ping": ("POST", "session/ping.xml", True, [], None),
    "session.set_presence": ("POST", "session/set_presence.xml", True, [("presence", "string", True)], None),
    "session.logout": ("POST", "session/logout.xml", True, [], None),
    "policy.view": ("GET", "policies/view.xml", False,
                    [("policy_type", "string", False), ("platform", "string", False), ("username", "string", False)],
                    ("policy", "Policy", [("id", "integer"), ("name", "string"), ("is_accepted", "boolean")])),
    "policy.accept": ("POST", "policies/:id/accept.xml", False,
                      [("id", "integer", True), ("username", "string", False)], None),
    "preferences.update": ("PUT", "preferences.xml", False,
                           [("preference[language_code]", "string", False), ("preference[timezone]", "string", False),
                            ("preference[region_code]", "string", False), ("preference[domain]", "string", False)],
                           ("preferences", "Hash", [("language_code", "string"), ("domain", "string"),
                                                    ("ip_address", "string"), ("region_code", "string"),
                                                    ("timezone", "string")])),
    "server.select": ("POST", "servers/select.xml", True,
                      [("server_type", "string", True), ("server_version", "string", False)],
                      ("server", "Server", [("address", "string"), ("port", "integer"),
                                            ("server_private_key", "string"), ("server_type", "string"),
                                            ("session_uuid", "string")])),
    "content_url.list": ("GET", "content_urls.xml", False, [], ("content_urls", "Array", [("total", "integer")])),
    "announcement.list": ("GET", "announcements.xml", False, [("platform", "string", False)],
                          ("announcements", "Array", [("total", "integer")])),
    "profanity_filter.list": ("GET", "profanity_filters.xml", False, [],
                              ("profanity_filters", "Array", [("total", "integer")])),
}


# Definicoes com <vector>, escritas por nos a partir da forma publica dos recursos (O-3: o jogo pede as duas logo
# depois do login_np). O caminho da requisicao e o nosso.
SERVICOS_XML = {
    "tag.list": ('<resource name="tag.list"><request method="GET" url="tags.xml"/>'
                 '<response name="response" type="anchor"><element name="tags" type="anchor">'
                 '<attribute name="language" type="string"/><attribute name="language_code" type="string"/>'
                 '<vector name="tag" type="anchor"><attribute name="category" type="string"/>'
                 '<attribute name="key" type="string"/><attribute name="name" type="string"/>'
                 '<attribute name="type" type="string"/></vector></element></response></resource>'),
    "player_glicko.bulk_fetch": ('<resource name="player_glicko.bulk_fetch">'
                                 '<request method="GET" url="player_glickos/bulk_fetch.xml" login_required="true">'
                                 '<param name="player_ids" type="array" required="true"/></request>'
                                 '<response name="response" type="anchor"><element name="player_metrics" type="anchor">'
                                 '<attribute name="total" type="integer"/><vector name="player_metric" type="anchor">'
                                 '<attribute name="deviation" type="string"/><attribute name="num_games" type="string"/>'
                                 '<attribute name="player_id" type="integer"/><attribute name="points" type="integer"/>'
                                 '<attribute name="volatility" type="string"/></vector></element></response></resource>'),
    # O-4b (T-234): o pod pede as duas contagens logo depois do handshake do gamemanager (run o4b, 404 antes)
    "news_feed.tally": ('<resource name="news_feed.tally"><request method="GET" url="news_feed.tally.xml" login_required="true"/>'
                        '<response name="response" type="anchor"><element name="activities" type="anchor">'
                        '<attribute name="total" type="integer"/></element></response></resource>'),
    "player_creation_bookmark.tally": ('<resource name="player_creation_bookmark.tally">'
                                       '<request method="GET" url="player_creation_bookmark.tally.xml" login_required="true"/>'
                                       '<response name="response" type="anchor"><element name="player_creations" type="anchor">'
                                       '<attribute name="total" type="integer"/></element></response></resource>'),
}


def resource_xml(nome: str) -> str:
    if nome in SERVICOS_XML:
        return SERVICOS_XML[nome]
    metodo, url, login, params, resp = SERVICOS[nome]
    out = [f'<resource name={quoteattr(nome)}>',
           f'<request method="{metodo}" url={quoteattr(url)}' + (' login_required="true"' if login else "") + ">"]
    for p, tipo, obrig in params:
        out.append(f'<param name={quoteattr(p)} type="{tipo}" required="{"true" if obrig else "false"}"/>')
    out.append("</request>")
    out.append('<response name="response" type="anchor">')
    if resp:
        el, tipo, attrs = resp
        out.append(f'<element name="{el}" type="{tipo}">')
        out += [f'<attribute name="{a}" type="{t}"/>' for a, t in attrs]
        out.append("</element>")
    out.append("</response></resource>")
    return "".join(out)


def services_xml() -> str:
    """Agregado `<services vMajor vMinor>` (o SDK tambem sabe ler; EBOOT 0x12a59c8). Servido como reserva."""
    return ('<services vMajor="1" vMinor="0">' + "".join(resource_xml(n) for n in list(SERVICOS) + list(SERVICOS_XML))
            + "</services>")


# --------------------------------------------------------------------------------------------------------------
def envelope(corpo: str = "", status: int = 0, msg: str = "Successful completion") -> str:
    return (f'<?xml version="1.0" encoding="UTF-8"?><result><status><id>{status}</id><message>{escape(msg)}'
            f"</message></status><response>{corpo}</response></result>")


def _attrs(**kv) -> str:
    return "".join(f" {k}={quoteattr(str(v))}" for k, v in kv.items())


def _hora(t: _dt.datetime | None = None) -> str:
    t = (t or _dt.datetime.now().astimezone()).replace(microsecond=0)
    return t.isoformat()


def parse_multipart(body: bytes, content_type: str) -> dict[str, bytes]:
    m = re.search(r'boundary="?([^";]+)"?', content_type)
    if not m:
        return {}
    sep = b"--" + m.group(1).encode()
    out = {}
    for part in body.split(sep)[1:]:
        if part.startswith(b"--"):
            break
        part = part[2:] if part.startswith(b"\r\n") else part
        head, _, data = part.partition(b"\r\n\r\n")
        nm = re.search(rb'name="([^"]*)"', head)
        if nm:
            out[nm.group(1).decode("utf-8", "replace")] = data[:-2] if data.endswith(b"\r\n") else data
    return out


def decode_ticket(raw: bytes) -> bytes:
    """O tiquete pode vir cru (multipart binario) ou em Base64 (PROTOCOLO.md §1.4). Tenta Base64 primeiro."""
    s = raw.rstrip(b"\x00\r\n ")
    try:
        dec = base64.b64decode(s + b"=" * (-len(s) % 4), validate=True)
        if parse_ticket(dec)["formato"] != "desconhecido":
            return dec
    except (binascii.Error, ValueError):
        pass
    return raw


class PlayerConnectServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, addr, sessoes: Sessoes, bombd_host: str, bombd_porta: int):
        super().__init__(addr, _Handler)
        self.sessoes, self.bombd_host, self.bombd_porta = sessoes, bombd_host, bombd_porta
        self.ultimo_por_ip: dict[str, str] = {}
        self.eventos: list[str] = []
        self.nao_atendidos: list[str] = []
        self.anuncia_para = lambda _ip: bombd_host   # o __main__ troca pela do bombd (T-467)
        self.minha_versao = versao.do_port()       # T-467
        self.sala = anuncio.sala_do_ambiente()     # T-529
        self.passos = versao.Passos()              # T-537; o __main__ poe o mesmo no bombd
        self.versoes: dict[str, dict] = {}         # ip -> {'versao', 'rede', 'nick'} que o launcher dele disse
        self.eula_aceita = False   # --eula-aceita: responde is_accepted=true (o run por pad nao aceita; T-236)   # caminhos que o jogo pediu e nao conhecemos (para o O-2/O-3)


    def server_bind(self) -> None:
        """Sem o socket.getfqdn() do HTTPServer: a busca reversa do IP prendia a subida do servidor por ~2 s (T-467)."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class _Handler(BaseHTTPRequestHandler):
    server: PlayerConnectServer
    protocol_version = "HTTP/1.1"
    server_version = "lbpk_server/0.1"

    def log_message(self, fmt, *args):  # o log vai pelo logging
        log.debug("%s %s", self.address_string(), fmt % args)

    # --- entrada ---
    def _params(self) -> dict[str, bytes]:
        # T-233: o jogo manda as strings do formulario com o terminador C (timezone=0 + byte zero; o Content-Length
        # conta esse byte). Sem cortar, o byte vai para o XML da resposta, o XML fica invalido e o jogo da erro com
        # HTTP 200 (O-3: parava no SET_PREFERENCES; runs lbpk-online-o3b..o3o). So texto: o multipart leva o
        # tiquete binario, que tem bytes zero de verdade.
        def texto(v: bytes) -> bytes:
            return v.split(bytes(1), 1)[0]

        url = urllib.parse.urlsplit(self.path)
        p = {k: texto(v[0].encode()) for k, v in urllib.parse.parse_qs(url.query, keep_blank_values=True).items()}
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        ct = self.headers.get("Content-Type", "")
        if "multipart/form-data" in ct:
            p.update(parse_multipart(body, ct))
        elif body:
            p.update({k: texto(v[0].encode("latin-1")) for k, v in
                      urllib.parse.parse_qs(body.decode("latin-1"), keep_blank_values=True).items()})
        return p

    def _lista(self, nome: str) -> list[str]:
        """Todos os valores de um parametro de vetor (nome ou nome[], repetido ou separado por virgula) da query
        (os GET do jogo mandam os vetores na query)."""
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query, keep_blank_values=True)
        vals = q.get(nome, []) + q.get(nome + "[]", [])
        out = []
        for v in vals:
            out += [x for x in v.split(bytes(1).decode())[0].split(",") if x]
        return out

    def _sessao(self, p: dict[str, bytes]) -> Sessao | None:
        sv = self.server
        jar = {}
        for c in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = c.strip().partition("=")
            jar[k] = v
        for sid in (jar.get(COOKIE), (p.get("session_id") or b"").decode(), (p.get("session_uuid") or b"").decode()):
            if sid and (s := sv.sessoes.achar(sid)):
                return s
        sid = sv.ultimo_por_ip.get(self.client_address[0])   # leniente: ultimo login deste IP
        return sv.sessoes.achar(sid) if sid else None

    # --- saida ---
    def _envia(self, corpo: str, http: int = 200, ctype: str = "application/xml; charset=utf-8",
               status_id: int | None = 0, status_msg: str = "Successful completion", cookie: str = "") -> None:
        b = corpo.encode("utf-8")
        self.send_response(http)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        if status_id is not None:
            self.send_header("X-Status-ID", str(status_id))
            self.send_header("X-Status-Message", status_msg)
        if cookie:
            self.send_header("Set-Cookie", f"{COOKIE}={cookie}; Path=/")
        self.end_headers()
        self.wfile.write(b)

    def _ok(self, corpo: str = "", cookie: str = "") -> None:
        self._envia(envelope(corpo), cookie=cookie)

    def _erro(self, status: int, msg: str) -> None:
        self._envia(envelope("", status, msg), status_id=status, status_msg=msg)

    # --- roteamento ---
    def do_GET(self):
        self._rota()

    def do_POST(self):
        self._rota()

    def do_PUT(self):
        self._rota()

    def _rota(self) -> None:
        path = urllib.parse.urlsplit(self.path).path.lstrip("/")
        try:
            p = self._params()
        except (ValueError, OSError) as e:
            log.warning("corpo invalido em %s: %s", path, e)
            return self._erro(-1, "Bad request")
        log.info("%s %s /%s %s", self.client_address[0], self.command, path,
                 {k: (v[:40] + b"..." if len(v) > 40 else v) for k, v in p.items()})
        self.server.eventos.append(f"{self.command} /{path}")
        m = re.fullmatch(r"(?:.*/)?resources/([^/]+)\.xml", path)
        if m:
            return self._resource(m.group(1))
        m = re.fullmatch(r"policies/(\d+)/accept\.xml", path)
        if m:
            return self._policy_accept(p)
        fn = {
            versao.CAMINHO: self._versao,
            "session/login_np.xml": self._login,
            "session/ping.xml": self._ping,
            "session/set_presence.xml": self._presence,
            "session/logout.xml": self._logout,
            "policies/view.xml": self._policy_view,
            "preferences.xml": self._preferences,
            "servers/select.xml": self._select,
            "content_urls.xml": self._content_urls,
            "announcements.xml": lambda p: self._ok('<announcements total="0"/>'),
            "profanity_filters.xml": lambda p: self._ok('<profanity_filters total="0"/>'),
            "tags.xml": lambda p: self._ok('<tags language="English" language_code="en-us"/>'),
            "player_glickos/bulk_fetch.xml": self._glicko,
            "news_feed.tally.xml": lambda p: self._ok('<activities total="0"/>'),
            "player_creation_bookmark.tally.xml": lambda p: self._ok('<player_creations total="0"/>'),
        }.get(path)
        if fn is None:
            self.server.nao_atendidos.append(f"{self.command} /{path}")
            log.warning("NAO ATENDIDO: %s /%s (registrado para o O-2/O-3)", self.command, path)
            return self._envia("not found", 404, "text/plain", status_id=None)
        fn(p)

    # --- servicos ---
    def _resource(self, nome: str) -> None:
        if nome in SERVICOS or nome in SERVICOS_XML:
            return self._envia('<?xml version="1.0" encoding="UTF-8"?>' + resource_xml(nome), status_id=None)
        if nome in ("services", "Resolver") or re.fullmatch(r"[0-9a-fA-F-]{32,36}", nome):
            log.info("definicao agregada pedida como %r: servindo <services>", nome)
            return self._envia('<?xml version="1.0" encoding="UTF-8"?>' + services_xml(), status_id=None)
        self.server.nao_atendidos.append(f"resource {nome}")
        log.warning("NAO ATENDIDO: definicao resources/%s.xml (servico ainda nao implementado)", nome)
        self._envia("not found", 404, "text/plain", status_id=None)

    # --- versao do port (T-467) ---
    def _deste_pc(self) -> bool:
        return self.client_address[0] in ("127.0.0.1", self.connection.getsockname()[0])

    def _versao(self, p) -> None:
        """O launcher de quem entra diz a versao dele e recebe a deste PC. So quem hospeda (pedido deste mesmo PC) ve a
        lista de quem ja se apresentou."""
        sv, ip = self.server, self.client_address[0]
        t = {k: v.decode("utf-8", "replace") for k, v in p.items()}
        dele = {"versao": versao.limpa(t.get("versao")), "rede": versao.inteiro(t.get("rede")),
                "nick": versao.nick(t.get("nick"))}
        if dele["versao"] and (ip in sv.versoes or len(sv.versoes) < 64):
            novo = sv.versoes.get(ip) != dele
            sv.versoes[ip] = dele
            if novo:
                self._loga_versao(ip, dele["nick"] or ip)
        out = dict(sv.minha_versao)
        if sv.sala:                               # T-529: quem entra pelo IP nao viu a lista; precisa do nome e do modo
            out["sala"] = dict(sv.sala, pod=bool(sv.passos.pod_aberto()))
        if self._deste_pc():
            sem = {"versao": "", "rede": 0, "nick": ""}
            out["amigos"] = [dict(v, nick=v["nick"] or versao.nick(sv.passos.nome(k)), caso=versao.compara(sv.minha_versao, v), **sv.passos.de(k))
                             for k in dict.fromkeys([*sv.versoes, *sv.passos.ips()]) if k != ip for v in [sv.versoes.get(k, sem)]]
        else:
            sv.passos.marca(ip, "launcher", dele["nick"])
            out["voce"] = sv.passos.de(ip)
        self._envia(json.dumps(out), ctype="application/json; charset=utf-8", status_id=None)

    def _loga_versao(self, ip: str, quem: str) -> None:
        sv = self.server
        dele = sv.versoes.get(ip) or {}
        caso = versao.compara(sv.minha_versao, dele)
        log.log(logging.INFO if caso == "igual" else logging.WARNING, "VERSAO %s: %s", ip,
                versao.texto(caso, quem, sv.minha_versao["versao"], dele.get("versao", "")))
        sv.eventos.append(f"versao:{caso}")

    def _login(self, p) -> None:
        raw = p.get("ticket", b"")
        tk = parse_ticket(decode_ticket(raw)) if raw else {"formato": "ausente", "online_id": ""}
        nome = tk.get("online_id") or ""
        if not nome:
            nome = "Jogador_" + self.client_address[0].replace(".", "_")
            log.warning("login sem online id legivel no tiquete (formato %s, %d B): usando %r",
                        tk.get("formato"), len(raw), nome)
        plat = (p.get("platform") or b"PS3").decode("ascii", "replace")
        s = self.server.sessoes.criar(nome, self.client_address[0], plat)
        self.server.ultimo_por_ip[self.client_address[0]] = s.session_id
        self.server.eventos.append(f"login:{nome}:{tk.get('formato')}")
        log.info("login: %s (player_id %d, tiquete %s, sessao %s)", nome, s.player_id, tk.get("formato"), s.session_id)
        if not self._deste_pc():   # o proprio dono do servidor nao precisa se apresentar
            self.server.passos.marca(self.client_address[0], "jogo", nome)
            self._loga_versao(self.client_address[0], nome)
        self._ok("<login_data" + _attrs(player_id=s.player_id, player_name=s.username, presence="ONLINE",
                                        platform=plat, login_time=_hora(), ip_address=self.client_address[0],
                                        session_id=s.session_id) + "/>", cookie=s.session_id)

    def _exige_sessao(self, p) -> Sessao | None:
        s = self._sessao(p)
        if s is None:
            self._erro(-130, "The player doesn't exist")
        return s

    def _ping(self, p) -> None:
        if self._exige_sessao(p):
            self._ok()

    def _presence(self, p) -> None:
        if s := self._exige_sessao(p):
            s.preferencias["presence"] = (p.get("presence") or b"").rstrip(b"\x00").decode("ascii", "replace")
            self._ok()

    def _logout(self, p) -> None:
        self._ok()

    def _policy_view(self, p) -> None:
        s = self._sessao(p)
        self._ok("<policy" + _attrs(id=1, name="Online User Agreement",
                                    is_accepted="true" if (s and s.eula_aceita) or self.server.eula_aceita else "false")
                 + ">" + escape(EULA_TEXTO) + "</policy>")

    def _policy_accept(self, p) -> None:
        if s := self._sessao(p):
            s.eula_aceita = True
            self.server.sessoes.salva()   # O-5c: vale depois de reiniciar
        self._ok()

    def _preferences(self, p) -> None:
        pref = {k[len("preference["):-1]: v.decode("utf-8", "replace") for k, v in p.items()
                if k.startswith("preference[") and k.endswith("]")}
        if s := self._sessao(p):
            s.preferencias.update(pref)
        self._ok("<preferences" + _attrs(domain=pref.get("domain", ""), ip_address=self.client_address[0],
                                         language_code=pref.get("language_code", ""),
                                         region_code=pref.get("region_code", ""),
                                         timezone=pref.get("timezone", "")) + "/>")

    def _select(self, p) -> None:
        s = self._exige_sessao(p)
        if not s:
            return
        tipo = (p.get("server_type") or b"DIRECTORY").decode("ascii", "replace").upper()
        if tipo != "DIRECTORY":
            log.warning("server.select pediu %s: so o DIRECTORY existe; respondo o diretorio", tipo)
        sv = self.server
        exp = (_dt.datetime.now().astimezone() + _dt.timedelta(days=1)).strftime("%a %b %d %H:%M:%S %z %Y")
        self.server.eventos.append(f"select:{tipo}")
        self._ok("<server" + _attrs(address=sv.anuncia_para(self.client_address[0]), port=sv.bombd_porta, server_private_key="",
                                    server_type=tipo, session_uuid=s.session_id)
                 + "><ticket" + _attrs(expiration_date=exp, player_id=s.player_id, session_uuid=s.session_id,
                                       signature="0" * 32, username=s.username) + "/></server>")

    def _glicko(self, p) -> None:
        """Pontuacao inicial do Glicko para cada jogador pedido (sem historico de corrida neste servidor)."""
        ids = self._lista("player_ids")
        itens = "".join("<player_metric" + _attrs(deviation="350.0", num_games="0", player_id=i, points="1500",
                                                    volatility="0.06") + "/>" for i in ids if i.isdigit())
        self._ok(f'<player_metrics total="{len(ids)}">{itens}</player_metrics>')

    def _content_urls(self, p) -> None:
        self._ok('<content_urls total="0"/>')


def make_server(host: str, port: int, sessoes: Sessoes, bombd_host: str, bombd_porta: int) -> PlayerConnectServer:
    return PlayerConnectServer((host, port), sessoes, bombd_host, bombd_porta)
