"""T-1001: release.json, installed version, version parsing/compare, repository, channel, HTTPS opener and errors.

Part of the launcher core that runs INSIDE the port's updater module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from updater.py, and test patches on updater.X keep working. Do not import this file."""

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
    """T-656: o canal Experimental so existe para quem tem launcher/experimental.on (so a presenca importa)."""
    return (Path(root) / "launcher" / EXPERIMENTAL_FLAG).is_file()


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
    return "experimental" if _ini(root, ini).get("atualizacao", "canal", fallback="").strip().lower() == "experimental" else "normal"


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
M_SIG = ("A atualização não está assinada pelo autor do projeto (ou a assinatura não confere). Por segurança nada foi "
         "alterado. Se repetir, avise no site do projeto.")
M_LAN_SIG = ("O servidor de atualização da rede local não tem assinatura do autor. Por segurança nada foi alterado "
             "(para desenvolvimento: [atualizacao] sem_assinatura = 1 no .ini).")
M_GAME_OPEN = "O jogo continua aberto. Feche o jogo e clique em Atualizar de novo."
M_REFUSED = ("O computador recusou a conexão com o GitHub: o firewall ou o antivírus está bloqueando o Python, ou o proxy "
             "configurado no Windows está errado. Libere o Python no firewall/antivírus e tente de novo.")
M_REDIRECT = "O GitHub mandou o launcher em círculos (redirecionamento sem fim). Tente de novo mais tarde."
M_ROOT = ("A conexão segura com o GitHub falhou: o Windows não reconheceu o certificado (Windows recém-instalado ainda "
          "sem os certificados raiz, ou um antivírus/proxy que inspeciona HTTPS). Abra https://github.com uma vez no "
          "Edge e tente de novo; se repetir, libere o Python no antivírus ou desligue a verificação de HTTPS dele.")

EN_UPD = {
    M_SIG: "The update is not signed by the project's author (or the signature does not match). For safety nothing was "
           "changed. If it repeats, report it on the project's site.",
    M_LAN_SIG: "The local network update server has no author signature. For safety nothing was changed (for "
               "development: [atualizacao] sem_assinatura = 1 in the .ini).",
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
    M_ROOT: "The secure connection to GitHub failed: Windows did not recognize the certificate (a fresh Windows still "
            "without its root certificates, or an antivirus/proxy that inspects HTTPS). Open https://github.com once in "
            "Edge and try again; if it repeats, allow Python in the antivirus or turn off its HTTPS scanning.",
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
    "Detalhes copiados. Cole no relato (botão Relatar problema).": "Details copied. Paste them into your report (Report a problem button).",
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


# T-562: Windows recem-instalado. O Windows nao traz todas as raizes no repositorio: ele baixa a raiz de uma CA na
# primeira vez que um programa DELE (navegador, SChannel) valida um site com ela ("atualizacao automatica de raizes").
# O Python so le o repositorio e nao dispara essa busca: CERTIFICATE_VERIFY_FAILED "unable to get local issuer
# certificate" no GitHub, sem antivirus nem proxy (VM de teste, 08/11). Saida, nesta ordem, uma vez por processo:
#  1. pedir ao Windows que valide os sites do GitHub (PowerShell/.NET = SChannel) -> ele baixa e instala a raiz que
#     falta; o contexto novo do Python le o repositorio de novo;
#  2. somar a lista de CAs da Mozilla que ja vem com o Python do usuario (certifi, ou a copia dentro do pip).
# Os dois so mudam QUEM confia; a verificacao (cadeia + nome) continua igual. CA de antivirus/empresa nao entra aqui.
GITHUB_HOSTS = ("github.com", "api.github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
UNKNOWN_ISSUER = (2, 19, 20)            # X509_V_ERR_UNABLE_TO_GET_ISSUER_CERT(_LOCALLY), SELF_SIGNED_CERT_IN_CHAIN
_extra_ca = None                        # lista de CAs somada depois que ela resolveu (vale para o resto do processo)
_warmed = set()                         # hosts que o Windows ja validou neste processo
ssl_log = []                            # o que o plano B fez (o launcher mostra no 'Copiar detalhes')


def _unknown_issuer(e):
    for x in (getattr(e, "reason", None), e):
        if isinstance(x, ssl.SSLCertVerificationError) and getattr(x, "verify_code", 0) in UNKNOWN_ISSUER:
            return True
    return False


def warm_windows_roots(hosts, run=None, timeout=60):
    '''Pede ao Windows (SChannel, pelo .NET do PowerShell 5.1) que abra https://<host>/ de cada host: a validacao da
    cadeia do proprio Windows baixa a raiz que falta para o repositorio. Nada e baixado alem do inicio da resposta.
    Devolve True se rodou (o resultado de cada site nao importa).'''
    hosts = [h for h in hosts if h not in _warmed and re.fullmatch(r"[a-z0-9.-]+", h)]
    if not hosts or os.name != "nt":
        return False
    _warmed.update(hosts)
    ps = ("[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;"
          + "".join(f"try{{$r=[Net.WebRequest]::Create('https://{h}/');$r.Method='HEAD';$r.Timeout=15000;"
                    f"$r.GetResponse().Close()}}catch{{}};" for h in hosts))
    import subprocess
    run = run or subprocess.run
    try:
        run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as e:
        ssl_log.append(f"T-562: PowerShell para buscar a raiz falhou ({e})")
        return False
    ssl_log.append("T-562: pedi ao Windows a raiz de " + ", ".join(hosts))
    return True


def bundled_cafile():
    '''A lista de CAs da Mozilla que vem com o Python do usuario: certifi, se instalado; senao a do pip (o instalador
    do python.org traz o pip). Nada e baixado. None = nao achei.'''
    try:
        import certifi
        p = certifi.where()
        if os.path.isfile(p):
            return p
    except Exception:
        pass
    import importlib.util
    try:
        spec = importlib.util.find_spec("pip")
    except (ImportError, ValueError):
        spec = None
    for d in (spec.submodule_search_locations or []) if spec else []:
        p = os.path.join(d, "_vendor", "certifi", "cacert.pem")
        if os.path.isfile(p):
            return p
    return None


def _ctx_with(cafile):
    ctx = ssl_context()
    if cafile:
        ctx.load_verify_locations(cafile=cafile)
    return ctx


def urlopen(req, timeout=None, _open=None, _warm=None, _cafile=None):
    # o urllib usa o proxy do Windows (ProxyEnable/ProxyServer do registro) e o das variaveis http(s)_proxy; nao entende PAC/WPAD
    global _extra_ca
    _open = _open or urllib.request.urlopen
    try:
        return _open(req, timeout=timeout, context=_ctx_with(_extra_ca))
    except urllib.error.URLError as e:
        if not _unknown_issuer(e) or _extra_ca:
            raise
        first = e
    host = urllib.parse.urlsplit(req.full_url if isinstance(req, urllib.request.Request) else str(req)).hostname or ""
    gh = host == "github.com" or host.endswith((".github.com", ".githubusercontent.com"))
    hosts = [host] + [h for h in GITHUB_HOSTS if h != host]     # so os sites do GitHub (nada de PowerShell a outro host)
    if gh and (_warm or warm_windows_roots)(hosts):
        try:
            return _open(req, timeout=timeout, context=_ctx_with(None))
        except urllib.error.URLError as e:
            if not _unknown_issuer(e):
                raise
    cafile = _cafile() if _cafile else bundled_cafile()
    if not cafile:
        ssl_log.append("T-562: sem a lista de CAs do certifi/pip para o plano B")
        raise first
    r = _open(req, timeout=timeout, context=_ctx_with(cafile))
    _extra_ca = cafile
    ssl_log.append(f"T-562: conexao segura conferida com a lista de CAs de {cafile}")
    return r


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
    if _unknown_issuer(e):                                   # T-562: raiz que o Windows ainda nao baixou
        return M_ROOT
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
