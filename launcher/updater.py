"""Procurar atualizacoes pelo launcher (T-411; T-432: para qualquer pessoa, pelo GitHub Releases).

Modo publico (padrao):
  1. le a ultima release de <api>/repos/<repositorio>/releases/latest (API publica do GitHub, sem login);
  2. se a tag (vX.Y.Z) e mais nova que a versao instalada (launcher/release.json), pega o anexo
     LBPKartingPort_kit_vX.Y.Z.zip e a lista SHA256SUMS.txt publicada na MESMA release;
  3. baixa o zip, confere o SHA-256 contra a lista e so entao extrai por cima desta pasta, tirando a pasta do topo;
     o zip inteiro e conferido antes de escrever qualquer arquivo: so as pastas do kit (PASTAS_OK) e os textos da raiz
     (RAIZ_OK); nada do jogo (TIPOS_PROIBIDOS) e nada fora da pasta;
  4. anota a versao em user\\atualizacoes_aplicadas.txt; o launcher reinicia sozinho.
O repositorio fica no port_settings.ini, [atualizacao] repositorio = dono/nome (padrao: launcher/release.json).

Modo de desenvolvimento (escondido, desligado por padrao): com [atualizacao] servidor = http://... no ini, usa o
servidor de pacotes de rede local antigo (<servidor>/pacotes.txt + <servidor>/pacotes/<nome>) da copia portatil.
So esse modo tem o envio do log ao vivo (logsend.py).
Nada sai deste PC: so baixa. Recusa caminhos que saiam da pasta (.., C:\\, \\\\).
"""
import configparser
import datetime
import email.utils
import errno
import hashlib
import http.client
import io
import json
import os
import re
import shutil
import socket
import ssl
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

import core
import pathnorm
import assinatura
import nucleo as _nucleo  # noqa: E402

RELEASE_FILE = Path(__file__).resolve().parent / "release.json"
GITHUB_API = "https://api.github.com"
APPLIED_NAME = "atualizacoes_aplicadas.txt"
NAME_OK = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.()+-]*\.zip")
REPO_OK = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*")
TAG_OK = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:-exp(\d*))?")   # T-392: 0.1.1-exp1 = experimental (menor que 0.1.1)
EXPERIMENTAL_FLAG = "experimental.on"     # launcher/experimental.on: so a presenca vale (ou ter instalado uma -expN)
SUMS_NAME = "SHA256SUMS.txt"
# o que um pacote do kit pode escrever (T-432): o resto da pasta (user\, work\, build*\, o jogo) nunca e tocado
PASTAS_OK = {"launcher", "kit", "src", "scripts", "docs", "net", "tools"}      # T-392: net/ (servidor LAN) e tools/ vao no kit de verdade
RAIZ_OK = {"README.md", "README_PT.md", "README_GITHUB_EN.md", "ORIGEM_KIT.txt", "ORIGEM_KIT.json", "LEIA-ME.txt", "CHANGELOG.md",
           "LICENSE", "THIRD_PARTY_NOTICES.md", "CONTRIBUTING.md", "Abrir Launcher.bat", "Checar online (quem hospeda).bat", "port_settings.ini"}
# atalhos .exe da raiz: o pacote os leva, mas a atualizacao nao troca (podem estar abertos); vem na proxima instalacao
RAIZ_PULAR = {"Open Launcher.exe", "Play LBP Karting.exe", "Abrir Launcher.exe", "Jogar LBP Karting.exe",
              "port_settings.ini"}      # port_settings.ini = as escolhas da pessoa (online, canal): a atualizacao nunca o troca
# T-347: pastas do kit que um pacote nunca escreve (o nucleo le; no All-Stars e o Python embutido). O Karting: nenhuma.
KIT_PULAR = set()
# nada do jogo nem binario do PS3 (mesma lista do kit/montar_pacote.py)
TIPOS_PROIBIDOS = {".elf", ".self", ".sprx", ".prx", ".bin", ".psarc", ".pkg", ".pup", ".rrc", ".rsxf", ".sfo", ".edat",
                   ".sdat", ".rap", ".rif", ".at3", ".at9", ".vag", ".bik", ".pam", ".dds", ".gtf", ".mp4", ".exe", ".dll",
                   ".pdb", ".obj", ".lib", ".gz", ".zip", ".7z", ".rar"}
MAX_ZIP = 200 << 20          # o kit tem ~10 MB; um anexo enorme nao e o kit


def release_info(path=RELEASE_FILE):
    """{'version': '0.3.0', 'repo': 'dono/nome', ...} do launcher/release.json (vazio se faltar)."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _release_path(root):
    """release.json da pasta instalada (o que a atualizacao troca); o deste launcher se ela nao tiver um."""
    p = Path(root) / "launcher" / "release.json"
    return p if p.is_file() else RELEASE_FILE


def installed_version(path=RELEASE_FILE):
    return str(release_info(path).get("version", "0.0.0"))


class Ver(tuple):
    """Versao: tupla (maior, menor, patch) (igual a de antes, p.ex. == (0, 4, 5)) + .pre (None = publica; N = -expN).
    Ordem: 0.4.6-exp1 < 0.4.6-exp2 < 0.4.6 < 0.4.7-exp1."""
    pre = None

    def __new__(cls, nums, pre=None):
        o = tuple.__new__(cls, nums)
        o.pre = pre
        return o

    def _key(self):
        return (tuple(self), 1 if self.pre is None else 0, self.pre or 0)

    @staticmethod
    def _of(o):
        return o._key() if isinstance(o, Ver) else (tuple(o), 1, 0)

    def __eq__(self, o):
        return self._key() == self._of(o)

    def __ne__(self, o):
        return not self == o

    def __lt__(self, o):
        return self._key() < self._of(o)

    def __le__(self, o):
        return self._key() <= self._of(o)

    def __gt__(self, o):
        return self._key() > self._of(o)

    def __ge__(self, o):
        return self._key() >= self._of(o)

    __hash__ = tuple.__hash__


def parse_version(s):
    m = TAG_OK.fullmatch(str(s).strip())
    if not m:
        raise ValueError(f"versão estranha: {s!r}")
    return Ver([int(x) for x in m.groups()[:3]], None if m.group(4) is None else int(m.group(4) or 0))


def ver_str(v):
    """'0.4.6' ou '0.4.6-exp1' (sem o 'v')."""
    return ".".join(map(str, v)) + ("" if getattr(v, "pre", None) is None else f"-exp{v.pre or ''}")


def experimental_enabled(root=core.ROOT):
    """T-392: o canal Experimental so existe para quem tem launcher/experimental.on (so a presenca importa) ou instalou
    uma versao -expN."""
    return (Path(root) / "launcher" / EXPERIMENTAL_FLAG).is_file() or _instalada_exp(root)


def _instalada_exp(root):
    try:
        rel = json.loads((Path(root) / "launcher" / "release.json").read_text(encoding="utf-8-sig"))
        return "-exp" in str(rel.get("version", ""))
    except (OSError, ValueError, AttributeError):
        return False


def _ini(root, ini):
    ini = Path(ini or Path(root) / "port_settings.ini")
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    try:
        if ini.is_file():
            cp.read(ini, encoding="utf-8")
    except (configparser.Error, OSError, UnicodeError):
        pass                                        # ini quebrado: usa os padroes, nao mexe nele
    return cp


def channel(root=core.ROOT, ini=None):
    """'normal' (padrao) ou 'experimental'. Experimental so com o arquivo de ativacao E [atualizacao] canal = experimental."""
    if not experimental_enabled(root):
        return "normal"
    v = _ini(root, ini).get("atualizacao", "canal", fallback="").strip().lower()
    if not v and _instalada_exp(root):
        v = "experimental"                          # T-370: quem instala uma -expN nasce nesse canal e o deixa gravado;
        set_channel(v, root, ini)                   # sem isso o canal Estavel ofereceria "voltar" logo de cara
    return "experimental" if v == "experimental" else "normal"


def set_channel(value, root=core.ROOT, ini=None):
    """Grava [atualizacao] canal no ini local do usuario (sem apagar o resto). False se nao deu."""
    path = Path(ini or Path(root) / "port_settings.ini")
    cp = _ini(root, path)
    try:
        if not cp.has_section("atualizacao"):
            cp.add_section("atualizacao")
        cp.set("atualizacao", "canal", "experimental" if value == "experimental" else "normal")
        buf = io.StringIO()
        cp.write(buf)
        core.atomic_write(path, buf.getvalue())
    except (OSError, configparser.Error, UnicodeError):
        return False
    return True


def is_newer(new, cur, chan="normal"):
    """new > cur; e no canal Normal, quem esta numa versao experimental recebe a publica mais nova mesmo menor (volta ao normal)."""
    if chan != "experimental" and getattr(new, "pre", None) is not None:
        return False  # canal Normal nunca oferece versao experimental, mesmo se a resposta vier errada (codex #10454)
    return new > cur or (chan != "experimental" and getattr(cur, "pre", None) is not None and getattr(new, "pre", None) is None)


def lan_server(root=core.ROOT, ini=None):
    """Servidor de rede local do modo de desenvolvimento ([atualizacao] servidor), ou None (padrao)."""
    url = _ini(root, ini).get("atualizacao", "servidor", fallback="").strip()
    return url.rstrip("/") or None


def server(root=core.ROOT, ini=None):
    """Compatibilidade (logsend antigo): o servidor de rede local, ou None."""
    return lan_server(root, ini)


def repository(root=core.ROOT, ini=None, info=None):
    """dono/nome do repositorio no GitHub: [atualizacao] repositorio no ini, senao o do launcher/release.json."""
    if info is None:
        info = release_info(_release_path(root))
    repo = _ini(root, ini).get("atualizacao", "repositorio", fallback="").strip() or str(info.get("repo", "")).strip()
    if not REPO_OK.fullmatch(repo):
        raise ValueError(f"repositório de atualização inválido: {repo!r} (use dono/nome)")
    return repo


def has_repo(root=core.ROOT, ini=None, info=None):
    """T-182: o Karting so liga Procurar atualizacoes / Abrir o GitHub com um repositorio DO Karting configurado (release.json
    'repo' ou [atualizacao] repositorio). Vazio = False: o launcher esconde o recurso ."""
    try:
        repository(root, ini, info)
        return True
    except ValueError:
        return False


def api_base(root=core.ROOT, ini=None):
    """[atualizacao] api (para testes com uma release falsa local); padrao: a API publica do GitHub."""
    return (_ini(root, ini).get("atualizacao", "api", fallback="").strip() or GITHUB_API).rstrip("/")


def applied_file(root=core.ROOT):
    return Path(root) / "user" / APPLIED_NAME


def applied(root=core.ROOT):
    try:
        return {l.strip() for l in applied_file(root).read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()}
    except OSError:
        return set()


def mark_applied(name, root=core.ROOT):
    f = applied_file(root)
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "a", encoding="utf-8") as out:
        out.write(name + "\n")


# ------------------------------------------------------------------ log, textos e mensagens (T-532)
LOG_NAME = "atualizador.log"
LOG_MAX = 256 * 1024


def log_path(root=core.ROOT):
    return Path(root) / "user" / "logs" / LOG_NAME


def file_log(root, msg):
    '''Uma linha com data em user\\logs\\atualizador.log (sempre, com ou sem erro). Nunca levanta.'''
    try:
        p = log_path(root)
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.is_file() and p.stat().st_size > LOG_MAX:
            os.replace(p, p.with_name("atualizador.antigo.log"))
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except OSError:
        pass


def _tee(root, log):
    def w(s):
        file_log(root, str(s))
        log(s)
    return w


def _t(text):
    '''Traduz um texto do atualizador para o idioma do launcher (sem i18n, devolve igual).'''
    try:
        import i18n
        return i18n.t(text)
    except Exception:
        return text


M_NO_SPACE = "Falta espaço livre no disco para atualizar. Libere espaço no disco do kit e tente de novo."
M_CLOCK = ("A data e a hora deste PC parecem erradas, e por isso a conexão segura com o GitHub falhou. "
           "Acerte o relógio do Windows (Configurações > Hora e idioma) e tente de novo.")
M_DROP = "A conexão caiu no meio do download e não consegui continuar. Confira a internet e tente de novo (ele continua de onde parou)."
M_BUSY = ("Um arquivo do kit está em uso (o jogo aberto ou o antivírus). Feche o jogo, espere o antivírus terminar "
          "e tente de novo. Nada foi alterado.")
M_BADZIP = "O arquivo baixado está corrompido ou incompleto. Nada foi alterado. Tente de novo; se repetir, baixe o kit do site do projeto."
M_SHA = ("O arquivo baixado não confere com a lista de verificação (SHA-256) da versão. Nada foi alterado. "
         "Tente de novo; se repetir, baixe o kit do site do projeto.")
M_PROXY = ("A rede pede usuário e senha no proxy (erro 407). O launcher usa o proxy configurado no Windows, mas não "
           "sabe entrar com senha: baixe o kit pelo navegador, no site do projeto.")
M_BADPKG = "O pacote da atualização tem arquivos que ele não deveria ter. Por segurança nada foi alterado."
M_GAME_OPEN = "O jogo continua aberto. Feche o jogo e clique em Atualizar de novo."
M_REFUSED = ("O computador recusou a conexão com o GitHub: o firewall ou o antivírus está bloqueando o Python, ou o proxy "
             "configurado no Windows está errado. Libere o Python no firewall/antivírus e tente de novo.")
M_REDIRECT = "O GitHub mandou o launcher em círculos (redirecionamento sem fim). Tente de novo mais tarde."

EN_UPD = {
    M_NO_SPACE: "Not enough free disk space to update. Free some space on the kit's drive and try again.",
    M_CLOCK: "This PC's date and time look wrong, so the secure connection to GitHub failed. Fix the Windows clock "
             "(Settings > Time & language) and try again.",
    M_DROP: "The connection dropped in the middle of the download and I could not continue. Check the internet and try "
            "again (it continues where it stopped).",
    M_BUSY: "A kit file is in use (the game is open or the antivirus is holding it). Close the game, wait for the "
            "antivirus to finish and try again. Nothing was changed.",
    M_BADZIP: "The downloaded file is corrupted or incomplete. Nothing was changed. Try again; if it repeats, download "
              "the kit from the project's site.",
    M_SHA: "The downloaded file does not match the version's checksum list (SHA-256). Nothing was changed. Try again; "
           "if it repeats, download the kit from the project's site.",
    M_PROXY: "The network asks for a user and password on the proxy (error 407). The launcher uses the proxy set in "
             "Windows but cannot sign in: download the kit with your browser, from the project's site.",
    M_BADPKG: "The update package has files it should not have. For safety nothing was changed.",
    M_GAME_OPEN: "The game is still open. Close the game and click Update again.",
    M_REFUSED: "This computer refused the connection to GitHub: the firewall or antivirus is blocking Python, or the proxy set in "
               "Windows is wrong. Allow Python in the firewall/antivirus and try again.",
    M_REDIRECT: "GitHub sent the launcher in circles (endless redirect). Try again later.",
    "O GitHub limitou as consultas deste endereço de internet (comum em internet compartilhada). Tente de novo em 1 hora.":
        "GitHub limited the requests from this internet address (common on shared internet). Try again in 1 hour.",
    "Não achei a versão publicada no GitHub (o repositório da atualização está certo?).":
        "I could not find the published version on GitHub (is the update repository right?).",
    "O GitHub respondeu com erro; tente de novo mais tarde.": "GitHub answered with an error; try again later.",
    "A conexão segura com o GitHub foi recusada (antivírus ou proxy que inspeciona HTTPS?). Libere o Python no antivírus ou desligue a verificação de HTTPS dele e tente de novo.":
        "The secure connection to GitHub was refused (an antivirus or proxy that inspects HTTPS?). Allow Python in the antivirus or turn off its HTTPS scanning and try again.",
    "O GitHub demorou demais para responder; tente de novo.": "GitHub took too long to answer; try again.",
    "Sem internet: o endereço github.com não foi encontrado.": "No internet: the address github.com was not found.",
    "A resposta do GitHub veio estranha; tente de novo mais tarde.": "GitHub's answer looked odd; try again later.",
    "Sem conexão com o GitHub (internet, firewall ou antivírus bloqueando o Python?).":
        "No connection to GitHub (internet, firewall or an antivirus blocking Python?).",
    "O jogo está aberto: feche-o para terminar a atualização (espero até {m} min).":
        "The game is open: close it to finish the update (I will wait up to {m} min).",
    "Conexão falhou ({erro}). Nova tentativa {n} de {m} em {s} s...": "Connection failed ({erro}). Attempt {n} of {m} in {s} s...",
    "Continuando o download de onde parou ({mb:.1f} MB já baixados)...": "Continuing the download where it stopped ({mb:.1f} MB already downloaded)...",
    "O servidor ignorou o pedido de continuar; baixando de novo do começo.": "The server ignored the resume request; downloading again from the start.",
    "Procurando atualizações em github.com/{repo} ...": "Looking for updates at github.com/{repo} ...",
    "Baixando {nome} ...": "Downloading {nome} ...",
    "Aplicando {nome} ...": "Applying {nome} ...",
    "  {n} arquivo(s).": "  {n} file(s).",
    "Testar a conexão": "Test the connection",
    "Fechar": "Close",
    "Copiar detalhes": "Copy details",
    "Detalhes copiados. Cole numa mensagem para quem te passou o jogo.": "Details copied. Paste them in a message to whoever gave you the game.",
    "Testando a conexão...": "Testing the connection...",
    "Resultado do teste de conexão": "Connection test result",
    "Conexão com o GitHub: tudo certo.": "Connection to GitHub: all good.",
}
try:                                         # os textos do atualizador entram no dicionario do launcher (sem editar o i18n.py)
    import i18n as _i18n
    _i18n.EN.update(EN_UPD)
except Exception:
    pass


# ------------------------------------------------------------------ rede (T-511)
WEB = "https://github.com"          # plano B sem a API (o limite de 60 consultas/h por endereco de internet)
last_error = None                   # (frase para o usuario, detalhe tecnico) da ultima consulta que falhou


def ssl_context():
    '''Verificacao normal (cadeia + nome, com os certificados do Windows), sem o modo estrito que o Python 3.13+ liga
    por padrao (VERIFY_X509_STRICT): ele recusa a CA dos antivirus que inspecionam HTTPS (Avast, Kaspersky, ESET...),
    que o navegador aceita, e o launcher dizia 'sem internet' com a internet funcionando (T-511).
    T-532: SSL_CERT_FILE (padrao do OpenSSL) soma uma CA propria (rede de empresa) aos certificados do Windows.'''
    ctx = ssl.create_default_context()
    strict = getattr(ssl, "VERIFY_X509_STRICT", 0)
    if strict:
        ctx.verify_flags &= ~strict
    extra = os.environ.get("SSL_CERT_FILE", "").strip()
    if extra and os.path.isfile(extra):
        try:
            ctx.load_verify_locations(cafile=extra)
        except (ssl.SSLError, OSError):
            pass
    return ctx


def urlopen(req, timeout=None):
    # o urllib usa o proxy do Windows (ProxyEnable/ProxyServer do registro) e o das variaveis http(s)_proxy; nao entende PAC/WPAD
    return urllib.request.urlopen(req, timeout=timeout, context=ssl_context())


class IncompleteDownload(OSError):
    '''O servidor fechou antes do fim (a parte baixada fica para continuar).'''


def _clock_error(e):
    for x in (getattr(e, "reason", None), e):
        if isinstance(x, ssl.SSLCertVerificationError):
            m = str(x).lower()
            if getattr(x, "verify_code", 0) in (9, 10) or "not yet valid" in m or "has expired" in m:
                return True
    return False


def explain(e):
    '''Frase curta (o launcher traduz) para o que deu errado ao falar com o GitHub; nunca so 'sem internet'.'''
    if isinstance(e, CheckError):
        return e.msg
    if getattr(e, "errno", None) == errno.ENOSPC:
        return M_NO_SPACE
    if isinstance(e, urllib.error.HTTPError):
        if e.code == 407:
            return M_PROXY
        if e.code in (403, 429):
            return "O GitHub limitou as consultas deste endereço de internet (comum em internet compartilhada). Tente de novo em 1 hora."
        if e.code == 404:
            return "Não achei a versão publicada no GitHub (o repositório da atualização está certo?)."
        if e.code in (301, 302, 303, 307, 308):
            return M_REDIRECT
        return "O GitHub respondeu com erro; tente de novo mais tarde."
    if _clock_error(e):
        return M_CLOCK
    reason = getattr(e, "reason", e)
    if isinstance(reason, str) and "407" in reason:
        return M_PROXY
    if isinstance(reason, ssl.SSLError) or isinstance(e, ssl.SSLError):
        return "A conexão segura com o GitHub foi recusada (antivírus ou proxy que inspeciona HTTPS?). Libere o Python no antivírus ou desligue a verificação de HTTPS dele e tente de novo."
    if isinstance(reason, ConnectionRefusedError) or isinstance(e, ConnectionRefusedError):
        return M_REFUSED
    if isinstance(reason, (socket.timeout, TimeoutError)) or isinstance(e, TimeoutError):
        return "O GitHub demorou demais para responder; tente de novo."
    if isinstance(reason, socket.gaierror):
        return "Sem internet: o endereço github.com não foi encontrado."
    if isinstance(e, (IncompleteDownload, http.client.IncompleteRead, ConnectionResetError, ConnectionAbortedError, BrokenPipeError)) \
            or isinstance(reason, (ConnectionResetError, ConnectionAbortedError, http.client.IncompleteRead)):
        return M_DROP
    if isinstance(e, zipfile.BadZipFile):
        return M_BADZIP
    if isinstance(e, PermissionError):
        return M_BUSY
    if isinstance(e, ValueError):
        return "A resposta do GitHub veio estranha; tente de novo mais tarde."
    return "Sem conexão com o GitHub (internet, firewall ou antivírus bloqueando o Python?)."


class CheckError(OSError):
    '''Falha ao procurar/baixar a atualizacao: msg = frase para o usuario (traduzivel), detail = erro tecnico.'''

    def __init__(self, msg, detail):
        super().__init__(f"{msg} ({detail})")
        self.msg, self.detail = msg, detail


def fail(e, where=""):
    '''O CheckError de qualquer erro de rede/arquivo: a frase explicada + o detalhe tecnico (e uma linha no log).'''
    if isinstance(e, CheckError):
        return e
    return CheckError(explain(e), (where + ": " if where else "") + f"{type(e).__name__}: {e}")


def _request(url, start=0, gh=True):
    h = {"User-Agent": "LBPKartingPort-Launcher"}
    if gh:
        h.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    if start:
        h["Range"] = f"bytes={start}-"
    return urllib.request.Request(url, headers=h)


# T-347: _open, latest_release e _newest_release (canal experimental, que o Karting nao usa) vem do nucleo (parte updater_github)
_nucleo.carregar_em(globals(), "updater_github")


# ------------------------------------------------------------------ GitHub Releases
def _web_release(tag, repo, web):
    ver = ver_str(parse_version(tag))
    base = f"{web}/{repo}/releases/download/{tag}"
    zname = f"LBPKartingPort_kit_v{ver}.zip"
    return {"tag_name": tag, "body": "", "assets": [
        {"name": zname, "size": 0, "browser_download_url": f"{base}/{zname}"},
        {"name": SUMS_NAME, "size": 0, "browser_download_url": f"{base}/{SUMS_NAME}"}]}


def latest_release_web(repo, web=WEB, opener=urlopen, timeout=10, atom=False, exp=True):
    """Plano B (T-511): github.com/<repo>/releases/latest redireciona para .../releases/tag/vX.Y.Z, sem passar pela API
    (que limita 60 consultas por hora por endereco). Monta os anexos pelo nome fixo da release; o SHA256SUMS confere."""
    if atom:                      # T-656: o feed lista tambem os pre-lancamentos
        with _open(opener, f"{web}/{repo}/releases.atom", timeout, gh=False) as r:
            text = r.read().decode("utf-8", errors="replace")
        tags = re.findall(r"/releases/tag/(v?\d+\.\d+\.\d+(?:-exp\d*)?)[\"<]", text)
        if not exp:               # T-283: canal Normal pula so as -exp (pre-release sem -exp vale)
            tags = [t for t in tags if getattr(parse_version(t), "pre", None) is None]
        if not tags:
            raise ValueError("o GitHub não mostrou as versões")
        return _web_release(max(tags, key=parse_version), repo, web)
    with _open(opener, f"{web}/{repo}/releases/latest", timeout, gh=False) as r:
        final = r.geturl()
    m = re.search(r"/releases/tag/(v?\d+\.\d+\.\d+)/?$", urllib.parse.urlparse(final).path)
    if not m:
        raise ValueError("o GitHub não mostrou a última versão")
    return _web_release(m.group(1), repo, web)


def _allowed_download(url, api, repo):
    """Anexo so do proprio repositorio no GitHub (ou do servidor de teste quando [atualizacao] api foi trocado)."""
    u = urllib.parse.urlparse(url)
    if api == GITHUB_API:
        return u.scheme == "https" and u.netloc == "github.com" and \
            u.path.startswith(f"/{repo}/releases/download/")
    a = urllib.parse.urlparse(api)
    return (u.scheme, u.netloc) == (a.scheme, a.netloc)


def pick_assets(rel, api, repo):
    """(zip, sums) da release: o LBPKartingPort_kit_vX.Y.Z.zip da tag e o SHA256SUMS.txt. ValueError se faltar."""
    tag = str(rel.get("tag_name", ""))
    ver = ver_str(parse_version(tag))
    want = f"LBPKartingPort_kit_v{ver}.zip"
    assets = {a.get("name"): a for a in rel.get("assets", []) if isinstance(a, dict)}
    z, s = assets.get(want), assets.get(SUMS_NAME)
    if not z or not s:
        raise ValueError(f"a release {tag} não tem {want} e {SUMS_NAME}")
    for a in (z, s):
        url = str(a.get("browser_download_url", ""))
        if not _allowed_download(url, api, repo):
            raise ValueError(f"anexo fora do repositório: {url!r}")
    if int(z.get("size") or 0) > MAX_ZIP:
        raise ValueError(f"{want} grande demais ({z.get('size')} bytes)")
    return z, s


M_SIG = "Não foi possível confirmar a assinatura da atualização."
_nucleo.carregar_em(globals(), "updater_baixar")


def _top_folder(names):
    """A pasta do topo comum a todos os itens do zip (LBPKartingPort_kit/...), ou None se o zip nao tiver uma."""
    tops = {PurePosixPath(n.replace("\\", "/")).parts[0] for n in names if n.strip("/\\")}
    if len(tops) == 1:
        t = tops.pop()
        if all(n.replace("\\", "/").startswith(t + "/") or n.replace("\\", "/") == t for n in names):
            return t
    return None


# T-347: _target, STAGE_DIR/BACKUP_DIR/JOURNAL/ROLLED_BACK/ROLLBACK_FAIL, _replace, _rmdir_empty, recover, _same_content e
# apply_zip vem do nucleo (parte updater_aplicar)
_nucleo.carregar_em(globals(), "updater_aplicar")


def needs_rebuild(written):
    """O fonte do port ou o kit mudou: o executavel precisa ser montado de novo (aba Preparar)."""
    return any(w.startswith(("src/", "kit/")) for w in written)


def notes_summary(body, lang="en", max_lines=6, max_chars=150):
    """Resumo curto das novidades a partir do corpo da release. O corpo tem o ingles primeiro e o portugues depois de
    uma linha '---'; pega a parte do idioma e as primeiras linhas de lista ('- ...'), sem markdown."""
    parts = [p.strip() for p in re.split(r"\n-{3,}\s*\n", str(body or "").replace("\r\n", "\n")) if p.strip()]
    if not parts:
        return ""
    text = parts[-1] if lang == "pt" and len(parts) > 1 else parts[0]
    items, open_item = [], False
    for raw in text.splitlines():
        ln = raw.strip()
        if ln.startswith(("- ", "* ")):
            items.append(ln[2:].strip())
            open_item = True
        elif open_item and ln and raw[:1].isspace():      # item quebrado em varias linhas no markdown
            items[-1] += " " + ln
        else:
            open_item = False
    if not items:
        items = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    out = []
    for it in items[:max_lines]:
        it = re.sub(r"[*_`]", "", it)
        if len(it) > max_chars:                            # corta no fim de uma frase; senao, com reticencias
            cut = it.rfind(". ", 0, max_chars)
            it = it[:cut + 1] if cut >= 20 else it[:max_chars - 1].rstrip() + "…"
        out.append("• " + it)
    return "\n".join(out)


def check_latest(root=core.ROOT, opener=urlopen, ini=None, timeout=15, lang="en"):
    """So OLHA a ultima release (nao baixa nada), para o aviso ao abrir e o botao do menu.
    Devolve {'tag', 'current', 'newer', 'notes'} ou None quando nao da para saber: pasta de desenvolvimento (git),
    servidor de rede local configurado, sem internet, limite da API do GitHub, resposta estranha. O motivo fica em
    last_error (frase, detalhe) para o launcher mostrar (T-511)."""
    global last_error
    if (Path(root) / ".git").exists() or lan_server(root, ini):
        return None
    try:
        chan = channel(root, ini)
        rel = latest_release(api_base(root, ini), repository(root, ini), opener=opener, timeout=timeout, chan=chan)
        new = parse_version(rel.get("tag_name", ""))
        cur = parse_version(installed_version(_release_path(root)))
    except (OSError, ValueError) as e:
        last_error = (explain(e), f"{type(e).__name__}: {e}")
        file_log(root, "consulta falhou: " + last_error[1])
        return None
    last_error = None
    return {"tag": "v" + ver_str(new), "current": "v" + ver_str(cur), "newer": is_newer(new, cur, chan), "channel": chan,
            "notes": notes_summary(rel.get("body"), lang)}


def wait_for_game(root, log, running=None, minutes=10, poll=2.0, sleep=None, clock=None):
    '''T-532: o jogo aberto trava a troca dos arquivos. Em vez de recusar, avisa e espera ele fechar (ate 'minutes').'''
    running = running or (lambda: core.running_games(root))
    sleep, clock = sleep or time.sleep, clock or time.monotonic
    t0, warned = clock(), False
    while running():
        if not warned:
            log(_t("O jogo está aberto: feche-o para terminar a atualização (espero até {m} min).").format(m=minutes))
            warned = True
        if clock() - t0 > minutes * 60:
            raise CheckError(M_GAME_OPEN, f"o jogo continuou aberto por {minutes} min")
        sleep(poll)


def free_space_ok(root, size):
    '''Espaco para o zip + a copia extraida + o backup da troca (3x o zip, no minimo 100 MB).'''
    need = max(3 * int(size or 0), 100 << 20)
    free = shutil.disk_usage(Path(root)).free
    if free < need:
        raise CheckError(M_NO_SPACE, f"livre {free >> 20} MB, preciso de ~{need >> 20} MB")


class _Retry:
    '''on_retry do download: escreve as linhas no log (e na tela).'''

    def __init__(self, log):
        self.log = log

    def __call__(self, n, m, wait, e):
        self.log(_t("Conexão falhou ({erro}). Nova tentativa {n} de {m} em {s} s...").format(
            erro=f"{type(e).__name__}: {e}"[:120], n=n, m=m, s=wait))

    def resumed(self, got):
        self.log(_t("Continuando o download de onde parou ({mb:.1f} MB já baixados)...").format(mb=got / 1048576))

    def restarted(self):
        self.log(_t("O servidor ignorou o pedido de continuar; baixando de novo do começo."))


def run_github(root=core.ROOT, log=print, progress=None, opener=urlopen, ini=None, game_running=None, sleep=None,
               game_wait_min=10, retries=3):
    '''Procura a ultima release no GitHub e aplica se for mais nova. Devolve (aplicados, mensagem, precisa_recompilar).
    Qualquer falha sai como CheckError (frase traduzivel + detalhe tecnico) e fica em user\\logs\\atualizador.log;
    o kit nunca fica pela metade (apply_zip e atomico).'''
    root = Path(root)
    log = _tee(root, log)
    api, repo = api_base(root, ini), repository(root, ini)
    log(_t("Procurando atualizações em github.com/{repo} ...").format(repo=repo))
    tmpdir = root / "user" / "atualizacao_tmp"
    keep = False
    try:
        try:
            chan = channel(root, ini)
            rel = latest_release(api, repo, opener=opener, chan=chan)
            new = parse_version(rel.get("tag_name", ""))
            cur = parse_version(installed_version(_release_path(root)))
            if not is_newer(new, cur, chan):
                log(f"versao instalada v{ver_str(cur)}; a mais nova e v{ver_str(new)} (canal {chan}): nada a fazer")
                return [], "Você está na versão mais recente.", False
            zasset, sasset = pick_assets(rel, api, repo)
            name = zasset["name"]
            size = int(zasset.get("size") or 0)
            free_space_ok(root, size)
            sums_path, zpath = tmpdir / SUMS_NAME, tmpdir / name
            retry = _Retry(log)
            try:
                download(sasset["browser_download_url"], sums_path, opener=opener, timeout=DOWNLOAD_TIMEOUT, retries=retries, sleep=sleep, on_retry=retry)
                sums_bytes = sums_path.read_bytes()
                if assinatura.CHAVES_PUBLICAS:
                    sig_asset = pick_sig(rel, api, repo)
                    sig_text = None
                    if sig_asset:
                        sig_path = tmpdir / assinatura.SIG_NAME
                        download(sig_asset["browser_download_url"], sig_path, opener=opener,
                                 timeout=DOWNLOAD_TIMEOUT, retries=retries, sleep=sleep, on_retry=retry)
                        sig_text = sig_path.read_text(encoding="utf-8")
                    check_sig(rel["tag_name"], sums_bytes, sig_text, log)
                sums = parse_sums(sums_bytes.decode("utf-8", errors="replace"))
                if name not in sums:
                    raise ValueError(f"{SUMS_NAME} da release não tem o hash de {name}")
                log(_t("Baixando {nome} ...").format(nome=name))
                got = download(zasset["browser_download_url"], zpath, opener=opener, timeout=DOWNLOAD_TIMEOUT, retries=retries, sleep=sleep, on_retry=retry,
                               progress=(lambda g, t: progress(1, 1, g, t)) if progress else None,
                               expect_size=size or None)
            except (OSError, http.client.HTTPException) as e:
                keep = _retryable(e) and (tmpdir / (SUMS_NAME)).exists()      # a parte baixada fica para o proximo clique continuar
                raise
            if got != sums[name]:
                zpath.unlink(missing_ok=True)
                raise CheckError(M_SHA, f"{name}: veio {got[:16]}..., a lista diz {sums[name][:16]}...")
            wait_for_game(root, log, game_running, minutes=game_wait_min, sleep=sleep)
            log(_t("Aplicando {nome} ...").format(nome=name))
            try:
                files = apply_zip(zpath, root, kit=True)
            except ValueError as e:
                raise CheckError(M_BADPKG, str(e)) from e
        except CheckError as e:
            file_log(root, "ERRO: " + e.detail)
            raise
        except (OSError, ValueError, zipfile.BadZipFile, http.client.HTTPException) as e:
            err = fail(e, f"github.com/{repo}")
            file_log(root, "ERRO: " + err.detail)
            raise err from e
    finally:
        if not keep:
            shutil.rmtree(tmpdir, ignore_errors=True)
    tag = "v" + ver_str(new)
    mark_applied(tag, root)
    log(_t("  {n} arquivo(s).").format(n=len(files)))
    return [tag], "Pronto: {n} atualização(ões) aplicada(s).", needs_rebuild(files)


# ------------------------------------------------------------------ detalhes e teste de conexao (T-532)
def _mask(url):
    return re.sub(r"//[^/@\s]+@", "//***@", str(url))


def proxies():
    '''Proxy que o urllib vai usar: variaveis http(s)_proxy ou o do Windows (registro); {} = direto. Sem PAC/WPAD.'''
    try:
        return {k: _mask(v) for k, v in urllib.request.getproxies().items()}
    except Exception:
        return {}


def system_info(root=core.ROOT, ini=None):
    '''Linhas com o que ajuda a entender uma falha: versao, Python/OpenSSL, proxy, relogio, repositorio.'''
    import platform
    try:
        repo = repository(root, ini)
    except ValueError as e:
        repo = f"inválido ({e})"
    px = proxies()
    return [f"Launcher {installed_version(_release_path(root))} | Python {sys.version.split()[0]} | {ssl.OPENSSL_VERSION}",
            f"Windows: {platform.platform()}",
            f"Relógio do PC: {datetime.datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %z')}",
            f"Repositório: {repo} | API: {api_base(root, ini)}",
            "Proxy: " + (", ".join(f"{k}={v}" for k, v in sorted(px.items())) if px else "nenhum (conexão direta)"),
            "Certificado extra (SSL_CERT_FILE): " + (os.environ.get("SSL_CERT_FILE") or "nenhum")]


def details_text(root=core.ROOT, error=None, ini=None, tail=40):
    '''Texto do botao 'Copiar detalhes': o sistema, o erro e o fim de user\\logs\\atualizador.log. Sem senhas nem arquivos do jogo.'''
    out = system_info(root, ini)
    if error:
        out += ["", "Erro: " + str(getattr(error, "detail", error))]
    try:
        lines = log_path(root).read_text(encoding="utf-8", errors="replace").splitlines()[-tail:]
    except OSError:
        lines = []
    return "\n".join(out + ["", f"--- {LOG_NAME} (últimas {len(lines)} linhas) ---"] + lines)


def test_connection(root=core.ROOT, opener=urlopen, ini=None, timeout=8, resolve=None, now=None):
    '''Mostra POR QUE a atualizacao nao chega: DNS, proxy, HTTPS na API, plano B, relogio do PC e o download.
    Devolve (ok, linhas, veredito). Nada e baixado alem de 1 byte do zip.'''
    resolve = resolve or socket.getaddrinfo
    now = now or (lambda: datetime.datetime.now(datetime.timezone.utc))
    lines, bad = list(system_info(root, ini)), []

    def add(ok, text):
        lines.append(("OK  " if ok else "FALHOU  ") + text)
        if not ok:
            bad.append(text)

    try:
        repo, api = repository(root, ini), api_base(root, ini)
    except ValueError as e:
        add(False, str(e))
        return False, lines, str(e)
    host = urllib.parse.urlparse(api).hostname or ""
    try:
        resolve(host, urllib.parse.urlparse(api).port or 443)
        add(True, f"endereço {host} encontrado (DNS)")
    except OSError as e:
        add(False, f"{explain(e)} ({type(e).__name__}: {e})")
        return False, lines, explain(e)
    rel, skew = None, None
    try:
        with _open(opener, f"{api}/repos/{repo}/releases/latest", timeout) as r:
            hdr = r.headers if getattr(r, "headers", None) is not None else {}
            remaining = hdr.get("X-RateLimit-Remaining")
            date = hdr.get("Date")
            rel = json.loads(r.read().decode("utf-8", errors="replace"))
        if not isinstance(rel, dict) or "tag_name" not in rel:
            raise ValueError("resposta sem tag_name")
        add(True, f"API do GitHub respondeu: última versão {rel['tag_name']}" +
            (f" (consultas restantes nesta hora: {remaining})" if remaining else ""))
        if date:
            try:
                skew = abs((now() - email.utils.parsedate_to_datetime(date)).total_seconds())
            except (TypeError, ValueError):
                skew = None
    except (OSError, ValueError, http.client.HTTPException) as e:
        rel = None
        add(False, f"{explain(e)} (API: {type(e).__name__}: {e})")
        if _clock_error(e):
            lines.append("DICA  " + M_CLOCK)
    if api == GITHUB_API:
        try:
            alt = latest_release_web(repo, WEB, opener=opener, timeout=timeout)
            add(True, f"plano B (github.com) respondeu: última versão {alt['tag_name']}")
            rel = rel or alt
        except (OSError, ValueError, http.client.HTTPException) as e:
            add(False, f"{explain(e)} (plano B: {type(e).__name__}: {e})")
    if skew is not None:
        if skew > 300:
            add(False, f"o relógio deste PC difere {int(skew // 60)} min do servidor: {M_CLOCK}")
        else:
            add(True, f"relógio do PC confere com o servidor (diferença de {int(skew)} s)")
    if rel:
        try:
            zasset, _sums = pick_assets(rel, api, repo)
            req = urllib.request.Request(zasset["browser_download_url"], headers={"User-Agent": "LBPKartingPort-Launcher", "Range": "bytes=0-0"})
            with opener(req, timeout=timeout) as r:
                final = urllib.parse.urlparse(r.geturl()).netloc if hasattr(r, "geturl") else ""
                r.read(1)
            add(True, "download do zip funciona" + (f" (veio de {final})" if final else ""))
        except (OSError, ValueError, http.client.HTTPException) as e:
            add(False, f"{explain(e)} (download: {type(e).__name__}: {e})")
    verdict = "Conexão com o GitHub: tudo certo." if not bad else explain_text(bad[0])
    file_log(root, "teste de conexão: " + ("OK" if not bad else "; ".join(bad)[:400]))
    return (not bad), lines, verdict


def explain_text(line):
    '''A parte 'frase' de uma linha de falha do teste (antes do parenteses tecnico).'''
    return line.split(" (", 1)[0] if " (" in line else line



# ------------------------------------------------------------------ rede local (desenvolvimento)
def parse_list(text):
    """Nomes de pacote de pacotes.txt, na ordem. So nomes simples .zip (nada de pasta ou caminho)."""
    out = []
    for line in text.splitlines():
        name = line.strip().split()[0] if line.strip() else ""
        if not name or name.startswith("#"):
            continue
        if not NAME_OK.fullmatch(name):
            raise ValueError(f"nome de pacote estranho no servidor: {name!r}")
        out.append(name)
    return out


def fetch_list(url, opener=urlopen, timeout=8):
    with opener(f"{url}/pacotes.txt", timeout=timeout) as r:
        return parse_list(r.read().decode("utf-8", errors="replace"))


def pending(names, root=core.ROOT):
    done = applied(root)
    return [n for n in names if n not in done]


def run_lan(url, root=core.ROOT, log=print, progress=None, opener=urlopen):
    log(f"Procurando atualizações em {url} ...")
    try:
        names = fetch_list(url, opener=opener)
    except (OSError, ValueError) as e:
        raise OSError(f"não achei o servidor de atualização da rede local ({url}): {e}.") from e
    todo = pending(names, root)
    if not todo:
        return [], "Já estava tudo atualizado.", False
    done, rebuild = [], False
    for i, name in enumerate(todo, 1):
        log(f"[{i}/{len(todo)}] Baixando {name} ...")
        z = Path(root) / "user" / name
        download(f"{url}/pacotes/{name}", z, opener=opener, gh=False,
                 progress=(lambda g, t, i=i: progress(i, len(todo), g, t)) if progress else None)
        log(f"[{i}/{len(todo)}] Aplicando {name} ...")
        try:
            files = apply_zip(z, root)
        finally:
            z.unlink(missing_ok=True)
        mark_applied(name, root)
        done.append(name)
        rebuild = rebuild or needs_rebuild(files)
        log(f"  {len(files)} arquivo(s).")
    return done, "Pronto: {n} atualização(ões) aplicada(s).", rebuild


def run(root=core.ROOT, log=print, progress=None, opener=urlopen, url=None, ini=None):
    """Procura e aplica. Devolve (aplicados, mensagem, precisa_recompilar). Levanta OSError/ValueError com texto para a tela."""
    if (Path(root) / ".git").exists():             # pasta de desenvolvimento: nunca extrai zip por cima do repositorio
        return [], "Esta é a pasta de desenvolvimento (git): atualize pelo git, não pelo launcher.", False
    lan = url or lan_server(root, ini)
    if lan:
        return run_lan(lan.rstrip("/"), root, log, progress, opener)
    return run_github(root, log, progress, opener, ini)
