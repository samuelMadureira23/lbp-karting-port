"""T-1001: anonymizer and system probes (Windows, CPU, GPU, RAM)

Part of the launcher core that runs INSIDE the port's diag module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from diag.py, and test patches on diag.X keep working. Do not import this file."""

NET_LINE_MAX = 2000                  # uma linha de rede de verdade tem poucas centenas de letras; a maior que isso não vai
NAMES_MAX = 150                      # nomes trocados no texto TODO (cada um varre o log); os outros só na posição deles

# T-966: as linhas onde o jogo escreve apelido, nome de sala ou servidor (sceNp*.c, np_psnr.c, sysNet.c, net_tunnel.c,
# cellHttp.c, cellNet.c, salas.cpp, game_hacks.cpp). Nelas, o que está entre aspas e as posições abaixo saem SEMPRE, mesmo
# que o nome seja curto ou estranho demais para ser trocado no resto do texto.
_NET_LINE = re.compile(r"\[(?:game-hack\] (?:online|lan)|salas\]|psnr\]|net-inet\]|cellHttp\]|cellNet\]|"
                       r"sys_net\] (?:room|this PC|gethost)|sceNp(?:Matching2|Basic|Manager|Util|Score|Lookup)?\])[^\n]*")
_QUOTED = re.compile(r"(?<![A-Za-z0-9])'([^\n]{0,120}?)'(?=[\s:,;.)(]|$)|\"([^\"\n]{0,200})\"")
_NAME_AT = re.compile(r"\broom \d+: (\S{1,120})(?= (?:joined|left)\b)|\bmember \d+ \(([^\n]{1,120}?)\)(?= at )|"
                      r"AddBlockListEntry\(([^)\n]{1,120})\)|\(to=([^\s,)]{1,120})|subj(?:ect)?=([^)\n]{1,120})|"
                      r"\bas '[^\n]{0,120}?' -> ([^\n]{1,120}?)(?=, lan ip)")
_HOST_AT = re.compile(r"\bservidor (?:https?://)?([^\s,'()/]+)|(?:connected to|could not reach|Connected to|connect\(\) failed to|"
                      r"DNS lookup failed for|Resolved|\bSTUN) ([A-Za-z0-9_.\-]+(?::\d+)?)|\bhost=([^\s,)]+)|"
                      r"\[psnr\] ([A-Za-z0-9_.\-]+:\d+)(?=: another)")
_URL_AT = re.compile(r"\bhttps?://[^\s'\")]+", re.I)
_ENV_LATE = re.compile(r"(\[getenv\] late write \w+: was )([^\n]*), now ([^\n]*)")
_ENV_DIFF = re.compile(r"(\[getenv-verify\] MISMATCH \w+: cached=)([^\n]*) real=([^\n]*)")
_ENV_NICK = re.compile(r"(PS3_NP_ONLINE_ID[=\"': ]+)([^\s\"'<(][^\s\"']*)")
_PLAIN_VALUE = re.compile(r"[-+]?[\d.]{0,8}|\(null\)")


def _is_ip(s):
    try:
        ipaddress.ip_address(s)
        return True
    except ValueError:
        return False


class Anon:
    """Troca caminhos e nomes pessoais por marcadores. Mesma instância = mesma numeração (IPs, apelidos) no pacote todo."""

    def __init__(self, root=None, state=None, home=None, user=None, pc=None, nicks=(), hosts=()):
        state = state or {}
        home = home if home is not None else os.path.expanduser("~")
        user = user if user is not None else (os.environ.get("USERNAME") or Path(home).name)
        pc = pc if pc is not None else (os.environ.get("COMPUTERNAME") or platform.node())
        iso = str(state.get("game_iso") or "")
        pairs = []
        for p, tag in ((state.get("update_dir"), "<PASTA_DO_UPDATE>"), (state.get("game_dir"), "<PASTA_DO_JOGO>"),
                       (iso, "<PASTA_DO_ISO>\\game.iso"), (re.split(r"[\\/][^\\/]*$", iso)[0], "<PASTA_DO_ISO>"),
                       (root, "<PASTA_DO_PORT>"), (home, r"C:\Users\<USUARIO>")):
            if p and len(str(p).rstrip("\\/")) >= 4:
                pairs.append((str(p).rstrip("\\/"), tag))
        pairs.sort(key=lambda x: -len(x[0]))        # o mais longo primeiro: a pasta do jogo dentro do port fica a do jogo
        self._paths = []
        for p, tag in pairs:
            alts = {p, p.replace("\\", "/"), p.replace("/", "\\"), p.replace("\\", "\\\\")}
            rx = re.compile("|".join(_loose(a) for a in sorted(alts, key=len, reverse=True)), re.I)
            self._paths.append((rx, tag.replace("\\", "/") if "/" in p and "\\" not in p else tag))
        self._words = []
        for w, tag in ((user, "<USUARIO>"), (pc, "<PC>")):
            if w and len(w) >= 2 and w.lower() not in _NOT_NAMES:        # 2 letras: só igualzinho (maiúsculas), senão trocaria palavras comuns
                self._words.append((self._word_rx(w, 0 if len(w) == 2 else re.I), tag))
        self._ips, self._nicks, self._hosts = {}, {}, {}
        self.add_nicks(nicks)
        for h in hosts:
            self._host(str(h or "").strip(), True)

    @staticmethod
    def _word_rx(w, flags=re.I):
        return re.compile(_TAG + r"|(?<![A-Za-z0-9])" + _loose(w) + r"(?![A-Za-z0-9])", flags)

    def _nick(self, name):
        """O marcador de um apelido/nome de sala (cria na 1a vez)."""
        k = name.lower()
        if k not in self._nicks:
            # curto demais (ou só número) para trocar no texto inteiro: só nas posições em que o jogo escreve um nome
            wide = (len(k) >= 3 and not k.isdigit() and k not in _NOT_NAMES and re.search(r"\w", k)
                    and len(self._nicks) < NAMES_MAX)
            self._nicks[k] = (self._word_rx(name) if wide else None, f"<APELIDO{len(self._nicks) + 1}>")
        return self._nicks[k][1]

    def add_nicks(self, nicks):
        """T-966: apelidos do online (o da pessoa e os dos amigos): somem do texto todo."""
        for n in nicks:
            n = str(n or "").strip()
            if n and not re.fullmatch(_TAG, n):
                self._nick(n)

    def _host(self, h, sure=False):
        """O marcador de um servidor. sure = é um servidor com certeza; senão só com cara de um (ponto ou porta)."""
        if "://" in h:
            h = h.split("://", 1)[1]
        name, sep, port = h.split("/")[0].partition(":")
        if (not re.search("[A-Za-z]", name) or not (sure or sep or "." in name) or _is_ip(name) or _PUBLIC_HOST.search(name)
                or re.fullmatch(_TAG, name)):
            return h
        k = name.lower()
        if k not in self._hosts:
            self._hosts[k] = (self._word_rx(name), f"<SERVIDOR{len(self._hosts) + 1}>")
        return self._hosts[k][1] + sep + port

    _IP_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])")
    KEEP_IPS = {"127.0.0.1", "0.0.0.0", "255.255.255.255"}

    def _ip(self, m):
        s = m.group(1)
        try:
            a = ipaddress.IPv4Address(s)
        except ValueError:
            return s                                 # número de versão como 1.2.3.4000: não é IP
        if s in self.KEEP_IPS:
            return s
        if s not in self._ips:
            kind = "radmin" if s.startswith("26.") else ("lan" if a.is_private else ("loop" if a.is_loopback else "net"))
            self._ips[s] = f"<IP{len(self._ips) + 1}:{kind}>"
        return self._ips[s]

    def learn(self, text):
        """Aprende os apelidos, salas e servidores de um log, para sumirem de TODOS (antes de trocar qualquer um)."""
        self._net(text)

    # ------------------------------------------------------------ linhas de rede
    @staticmethod
    def _swap(m, fn):
        """O texto do match com o(s) grupo(s) trocado(s) por fn(grupo)."""
        s, base, out, last = m.group(0), m.start(), [], 0
        for i in range(1, m.re.groups + 1):
            if m.group(i):
                out += [s[last:m.start(i) - base], fn(m.group(i))]
                last = m.end(i) - base
        return "".join(out) + s[last:]

    def _quoted(self, name):
        n = name.strip()
        if not n or re.fullmatch(r"NPWR\d+(?:_\d+)?|<[^>]*>|\(null\)", n) or _is_ip(n.rsplit(":", 1)[0]):
            return name
        if re.fullmatch(r"[\w.\-]+\.[A-Za-z]{2,}(?::\d+)?", n):
            return self._host(n)
        kind, sep, room = n.partition(":")
        if sep and kind in ("criar", "entrar", "join"):          # PORT_SALA 'criar:<nome>', PORT_ONLINE_AUTO 'join:<ip>'
            return kind + sep + (room if not room or _is_ip(room) else self._nick(room))
        return self._nick(n)

    def _net_line(self, m):
        s = m.group(0)
        if len(s) > NET_LINE_MAX:
            return s[:s.index("]") + 1] + " (very long line, not included)"
        in_quotes = lambda q: "'" + self._host(q.group(1), True) + "'"
        if s.startswith("[cellHttp]"):
            if "AddRequestHeader(" in s:
                return re.sub(r"(AddRequestHeader\([^,]*, ').*(?='\))", r"\1(not included)", s)
            s = re.sub(r"'([^'\n]*)'", in_quotes, _URL_AT.sub("<URL>", s))
        elif s.startswith("[sys_net] gethost"):
            s = re.sub(r"'([^'\n]*)'", in_quotes, s)
        else:
            a, b = s.find("'"), s.rfind("'")
            if a < b and (s.startswith("[sys_net]") or (s.startswith("[salas]") and "PORT_SALA" not in s)):
                s = s[:a + 1] + self._quoted(s[a + 1:b]) + s[b:]       # um nome só na linha: aspas dentro dele não o quebram
            s = _NAME_AT.sub(lambda q: self._swap(q, self._quoted), s)
            s = _QUOTED.sub(lambda q: self._swap(q, self._quoted), s)
        return _HOST_AT.sub(lambda q: self._swap(q, self._host), s)

    @staticmethod
    def _env_change(m):
        val = lambda v: v if _PLAIN_VALUE.fullmatch(v) else "(not included)"
        return m.group(1) + val(m.group(2)) + (", now " if m.re is _ENV_LATE else " real=") + val(m.group(3))

    # o conteúdo dos pacotes de rede em hexadecimal (PS3_NET_DUMP) leva apelido e IP em bytes, que podem vir cortados em duas
    # linhas: o tamanho fica, o conteúdo não
    _PACKET_RE = re.compile(r"\[sys_net\]   ([0-9a-f]{2,})(\.\.\.)?(?=\s|$)")

    def _net(self, text):
        if "[" in text:
            text = _NET_LINE.sub(self._net_line, text)
            text = self._PACKET_RE.sub(lambda m: f"[sys_net]   ({len(m.group(1)) // 2} bytes, not included)", text)
            text = _ENV_DIFF.sub(self._env_change, _ENV_LATE.sub(self._env_change, text))
        return _ENV_NICK.sub(lambda m: m.group(1) + self._quoted(m.group(2)), text)

    # qualquer pasta de usuário do Windows (também a curta, C:\Users\JOAOSI~1, e a de outra conta do PC)
    _USERS_RE = re.compile(r"((?:[A-Za-z]:|(?<![\w.])/[a-z])[\\/]{1,4}(?:Users|Documents and Settings)[\\/]{1,4})"
                           r"(?!(?:Public|Default|All Users)(?:[\\/]|$))(?!<)"
                           r"([^\\/:*?\"<>|\r\n]{1,64}(?=[\\/])|[^\s\\/:*?\"<>|]+)", re.I | re.M)

    # pasta que não é do port, do jogo nem do sistema (D:\Fulano\Coisas\x.dat): fica a unidade e o nome do arquivo
    _OTHER_RE = re.compile(r"(?<![A-Za-z])([A-Za-z]:(?:\\\\|[\\/]))(?!(?:Windows|Program Files(?: \(x86\))?|ProgramData|Users|"
                           r"Documents and Settings|BuildTools|msys64|mingw64)(?:[\\/]|$))(?!<)"
                           r"(?:[^\\/:*?\"<>|\r\n]{1,255}(\\\\|[\\/])){1,40}", re.I | re.M)
    _UNC_RE = re.compile(r"(?<![\w:\\/.>)])((?:\\\\){1,2})(?![?.\\])[^\\/:*?\"<>|\r\n]{1,64}(\\{1,2})[^\\/:*?\"<>|\r\n]{1,255}")
    _ONEDRIVE_RE = re.compile(r"((?:OneDrive|SharePoint|Dropbox) (?:- |\())[^\\/\r\n\"'<>]{1,120}")

    def __call__(self, text):
        if not text:
            return text
        text = self._net(text)
        for rx, tag in self._paths:
            text = rx.sub(lambda m, tag=tag: tag, text)
        text = self._USERS_RE.sub(lambda m: m.group(1) + "<USUARIO>", text)
        text = self._ONEDRIVE_RE.sub(lambda m: m.group(1) + "<EMPRESA>", text)
        text = self._OTHER_RE.sub(lambda m: f"{m.group(1)}<PASTA>{m.group(2)}", text)
        text = self._UNC_RE.sub(lambda m: f"{m.group(1)}<PASTA>", text)
        keep = lambda tag: lambda m: m.group(1) or tag               # um marcador já posto não é trocado de novo
        names = [x for x in list(self._nicks.values()) + list(self._hosts.values()) if x[0] is not None]
        for rx, tag in sorted(names, key=lambda x: -len(x[0].pattern)) + self._words:
            text = rx.sub(keep(tag), text)
        text = self._HID_RE.sub(r"\1<SERIE>", text)
        text = self._MAC_RE.sub("<MAC>", text)
        text = self._IP6_RE.sub(self._ip6, text)
        text = self._HEX32_RE.sub("<HEX32>", text)
        return self._IP_RE.sub(self._ip, text)

    # número de série do controle (no Bluetooth costuma ser o MAC); o modelo (vid:pid) fica (cellPad.c, pad_pin)
    _HID_RE = re.compile(r"(\bhid:[0-9a-f]{4}:[0-9a-f]{4}:[sp]:)[^\s,;'\"|]{1,200}", re.I)
    _MAC_RE = re.compile(r"(?<![0-9A-Fa-f:-])[0-9A-Fa-f]{2}(?:([:-])[0-9A-Fa-f]{2})(?:\1[0-9A-Fa-f]{2}){4}(?![0-9A-Fa-f:-])")
    _IP6_RE = re.compile(r"(?<![0-9A-Za-z:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![0-9A-Za-z:])")
    _HEX32_RE = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{32}(?![0-9A-Fa-f])")

    def _ip6(self, m):
        s = m.group(0)
        if re.fullmatch(r"\d{1,2}:\d{2}:\d{2}", s):     # hora
            return s
        try:
            a = ipaddress.IPv6Address(s)
        except ValueError:
            return s
        if a.is_loopback or a.is_unspecified:
            return s
        if s not in self._ips:
            self._ips[s] = f"<IP{len(self._ips) + 1}:v6>"
        return self._ips[s]


def anon_state(state, anon):
    """user/launcher.json para o pacote: IPs viram marcador, caminhos passam pela anonimização."""
    def leaf(v):                                     # folha a folha: trocar no JSON pronto quebrava as barras dos caminhos
        if isinstance(v, dict):
            return {anon(str(k)): leaf(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [leaf(x) for x in v]
        return anon(v) if isinstance(v, str) else v
    out = {}
    for k, v in (state or {}).items():
        if k in ("meu_ip", "amigo_ip") and v:
            out[k] = "<IP>"
        elif isinstance(v, str):
            out[k] = anon(v)
        else:
            out[k] = leaf(v)
    return out


# ------------------------------------------------------------------------------------------------ informações do PC
def _reg(path, name, hive=None):
    try:
        import winreg
        with winreg.OpenKey(hive or winreg.HKEY_LOCAL_MACHINE, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except (OSError, ImportError):
        return None


def windows_version():
    if os.name != "nt":
        return platform.platform()
    cv = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    name, disp, build, ubr = (_reg(cv, n) for n in ("ProductName", "DisplayVersion", "CurrentBuildNumber", "UBR"))
    if build and str(build).isdigit() and int(build) >= 22000 and name:
        name = name.replace("Windows 10", "Windows 11")           # o registro ainda diz 10 no Windows 11
    return " ".join(str(x) for x in (name or "Windows", disp or "", f"(build {build}.{ubr})" if build else "") if x).strip()


def cpu_info():
    name = _reg(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString") or platform.processor()
    return f"{str(name).strip()} ({os.cpu_count()} threads)"


def ram_gb():
    if os.name != "nt":
        return None
    import ctypes

    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MS()
    m.dwLength = ctypes.sizeof(MS)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return None
    return round(m.ullTotalPhys / 2**30, 1), round(m.ullAvailPhys / 2**30, 1), round(m.ullTotalPageFile / 2**30, 1)


GPU_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


def gpus():
    """[(nome, driver, data)] pelas chaves da classe de vídeo (lidas sem admin)."""
    out = []
    if os.name != "nt":
        return out
    for i in range(16):
        sub = f"{GPU_CLASS}\\{i:04d}"
        desc = _reg(sub, "DriverDesc")
        if desc is None:
            if i > 4:
                break
            continue
        if "Basic Display" in str(desc) or "Remote" in str(desc) or "Parsec" in str(desc) or "Virtual" in str(desc):
            continue
        out.append((str(desc), str(_reg(sub, "DriverVersion") or "?"), str(_reg(sub, "DriverDate") or "?")))
    return out


_ADAPTER = re.compile(r"^\[D3D12\] adapter: (.+?)\s*$", re.M)


def game_adapter(root, max_bytes=4 << 20):
    """A placa que o jogo usou no último run (linha '[D3D12] adapter:' do last_run.log), ou None.
    T-1102: a 1a placa do registro pode ser a iGPU (issue #26: RTX 4070 Super saiu como 'AMD Radeon(TM) Graphics')."""
    try:
        with open(core.last_log(root), "rb") as f:
            m = _ADAPTER.search(f.read(max_bytes).decode("utf-8", "replace"))
    except (OSError, TypeError):
        return None
    name = m.group(1).strip() if m else ""
    return name if name and name != "system default" else None


def ordered_gpus(found, used):
    """A placa do jogo primeiro (o campo 'GPU:' do formulário pega a 1a linha); as outras marcadas '(not used by the game)'.
    Sem a linha no log, fica a ordem do registro, como antes."""
    if not used:
        return list(found)
    key = lambda s: " ".join(s.upper().split())
    same = [g for g in found if key(g[0]) == key(used)]
    first = same[0] if same else (used + " (used by the game)", "?", "?")
    return [first] + [(g[0] + " (not used by the game)", g[1], g[2]) for g in found if g is not first]


def nvidia_version(driver):
    """'32.0.15.6636' -> '566.36' (a versão que a NVIDIA mostra); outro formato volta igual."""
    p = str(driver).split(".")
    if len(p) == 4 and len(p[3]) == 4 and p[2][-1:].isdigit():
        return f"{p[2][-1]}{p[3][:2]}.{p[3][2:]}"
    return driver


def disk_free_gb(path):
    try:
        u = shutil.disk_usage(str(path))
        return round(u.free / 2**30, 1), round(u.total / 2**30, 1)
    except OSError:
        return None
