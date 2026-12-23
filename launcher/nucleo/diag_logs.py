"""T-1001: log readers: preparation log, error and tail lines, decoding

Part of the launcher core that runs INSIDE the port's diag module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from diag.py, and test patches on diag.X keep working. Do not import this file."""

# --------------------------------------------------------------------------------------------- log inteiro do PREPARAR
PREP_LOG = "preparar.log"            # user/logs: o PREPARAR inteiro (o log do Avançado guarda só as últimas 3000 linhas)
PREP_LOG_PREV = "preparar.prev.log"
LOG_NAMES = (PREP_LOG, PREP_LOG_PREV, "last_run.log", "last_run.prev.log", "shaders.log", "shaders_ferramenta.log",
             "online.log", "online.prev.log", "preparo_tempos.txt", "launcher_exe.log")
LOG_MAX = 8 << 20                    # por log dentro do pacote (texto); maior que isso: começo + linhas de erro + fim
HEAD_KEEP, TAIL_KEEP = 256 << 10, 4 << 20


class PrepLog:
    """Grava todas as linhas do PREPARAR em user/logs/preparar.log (o anterior vira preparar.prev.log).
    Thread-safe: o PREPARAR roda numa thread e os programas em outra (T-568)."""

    def __init__(self, folder):
        self.path = Path(folder) / PREP_LOG
        self._lock = threading.Lock()
        self._f = None
        try:
            core.guard_real_user_write(self.path)                 # T-921: teste nao gira o preparar.log de verdade
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.is_file():
                os.replace(self.path, self.path.with_name(PREP_LOG_PREV))
            self._f = open(self.path, "w", encoding="utf-8", errors="replace", newline="\n")
            self._f.write(f"=== PREPARAR {datetime.datetime.now():%Y-%m-%d %H:%M:%S} ===\n")
        except OSError:
            self._f = None                   # sem disco/permissão: o PREPARAR segue sem o arquivo

    def write(self, text):
        with self._lock:
            if self._f is None:
                return
            try:
                self._f.write(str(text).rstrip("\n") + "\n")
            except (OSError, ValueError):
                self._f = None

    def close(self):
        with self._lock:
            if self._f is not None:
                try:
                    self._f.close()
                except OSError:
                    pass
                self._f = None


# ----------------------------------------------------------------------------------------------- linhas de erro
_ERR_RE = re.compile(
    r"FAILED:|\bfatal error\b|\berror\s*(?:[A-Z]{1,4}\d{2,5}\b|:)|\bLNK\d{4}\b|\bout of memory\b|\bbad_alloc\b|"
    r"ninja: build stopped|ninja: error|No space left|not enough space|n[ãa]o h[áa] espa[çc]o|Traceback \(most recent|"
    r"(?-i:\bERRO\b)|c[óo]digo -?\d+\)|exit code -?[1-9]|\bAccess is denied|Acesso negado|cannot open (?:file|output)", re.I)
_NOT_ERR_RE = re.compile(r"-Werror|\b0 error|\berror(?:s)? generated\b.*\b0\b|warning:", re.I)
# filtro barato e sensível a maiúsculas para o arquivo inteiro (o _ERR_RE com re.I leva 13 s em 64 MB; este, 0,9 s); a
# linha candidata ainda passa pelo _ERR_RE
_PRE_RE = re.compile(r"AILED:|rror|RROR|LNK\d|emory|EMORY|bad_alloc|inja:|pace|spa[çc]o|raceback|ERRO|[óo]digo|xit code|"
                     r"enied|egado|annot open")
FAILED_AFTER = 4                     # depois de 'FAILED:' vem o comando e as linhas do compilador: guarda algumas


def error_lines(lines, limit=80, width=400):
    """As linhas que dizem o erro (FAILED:, error:, LNK, out of memory...), com as que vêm logo depois de um FAILED:.
    Sem repetir; no máximo `limit` linhas de até `width` caracteres. lines = lista ou texto."""
    if isinstance(lines, str):
        lines = lines.splitlines()
    out, seen, after = [], set(), 0
    for ln in lines:
        s = ln.rstrip()
        noise = bool(_NOT_ERR_RE.search(s))
        hit = bool(_ERR_RE.search(s)) and not noise
        if hit or (after > 0 and not noise):
            key = s.strip()
            if key and key not in seen:
                seen.add(key)
                out.append(s[:width])
                if len(out) >= limit:
                    break
            after = FAILED_AFTER if "FAILED:" in s else max(0, after - 1)
    return out


def tail_lines(path, n=40, max_bytes=1 << 20):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            data = f.read().decode("utf-8", "replace")
    except OSError:
        return []
    return data.splitlines()[-n:]


def file_error_lines(path, limit=80, width=400):
    """error_lines de um arquivo inteiro, em blocos de 16 MB: o regex roda sobre o bloco (não linha a linha), e só as
    linhas com acerto (mais as que vêm depois de um FAILED:) passam pelo error_lines. 174 MB: ~51 s linha a linha."""
    picked = []
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            rest = ""
            while True:
                data = f.read(16 << 20)
                buf = rest + data
                if not buf:
                    break
                cut = buf.rfind("\n") + 1 if data else len(buf)
                block, rest = buf[:cut], buf[cut:]
                last_end = -1
                for m in _PRE_RE.finditer(block):
                    a = block.rfind("\n", 0, m.start()) + 1
                    if a <= last_end:
                        continue                                # outra ocorrência na mesma linha (ou no contexto)
                    e = block.find("\n", a)
                    e = len(block) if e < 0 else e
                    line = block[a:e]
                    last_end = e
                    if not _ERR_RE.search(line):
                        continue
                    b = e + 1
                    if "FAILED:" in line:                       # o comando e as linhas do compilador vêm logo depois
                        for _ in range(FAILED_AFTER):
                            nb = block.find("\n", b)
                            b = len(block) if nb < 0 else nb + 1
                        last_end = b - 1
                    picked.extend(block[a:b].splitlines())
                if len(picked) > limit * 8 or not data:
                    break
    except OSError:
        return []
    return error_lines(picked, limit, width)


def copy_details(msg, details, prep_log, widget_tail, anon=None):
    """Texto do 'Copiar detalhes' do PREPARAR: a frase, o detalhe, as LINHAS DE ERRO do log inteiro e só então o fim."""
    anon = anon or (lambda s: s)
    errs = file_error_lines(prep_log) if prep_log and Path(prep_log).is_file() else error_lines(widget_tail)
    parts = [msg, (details or "").strip()]
    if errs:
        parts += ["--- linhas de erro / error lines ---"] + errs
    else:
        parts += ["--- nenhuma linha de erro achada no log / no error line found ---"]
    tail = widget_tail if isinstance(widget_tail, list) else str(widget_tail or "").splitlines()
    parts += ["--- fim do log / log tail ---"] + [l for l in tail[-25:]]
    return anon("\n".join(p for p in parts if p is not None))


# ------------------------------------------------------------------------------------------------ anonimização
def decode_log(data):
    """Texto de um log: UTF-8; a linha que não é UTF-8 (programas que escrevem em ANSI) vira cp1252, sem perder letra."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    out = []
    for ln in data.split(b"\n"):
        try:
            out.append(ln.decode("utf-8"))
        except UnicodeDecodeError:
            out.append(ln.decode("cp1252", "replace"))
    return "\n".join(out)


def _loose(word):
    """Regex de um nome. Letra com acento casa com qualquer coisa que ela vira num log de outra codificação (cp850, cp1252,
    UTF-8 lido errado, U+FFFD, '?'): o nome não escapa por causa do acento."""
    return re.sub(r"\x00+", lambda _m: r"(?:[^\x00-\x7f]{1,8}|\?{1,4})",
                  "".join(re.escape(c) if ord(c) < 128 else "\x00" for c in word))


_TAG = r"(<(?:USUARIO|PC|PASTA|EMPRESA|PASTA_DO_(?:PORT|JOGO|UPDATE|ISO)|APELIDO\d+|SERVIDOR\d+|IP\d+(?::\w+)?|HEX32|MAC)>)"
# nomes de servidor que não dizem nada da pessoa (os do jogo e os STUN públicos)
_PUBLIC_HOST = re.compile(r"(?:^|\.)(?:playstation\.(?:net|com|org)|sony\.com|sonyentertainmentnetwork\.com|scea\.com|"
                          r"google\.com|cloudflare\.com)$", re.I)
