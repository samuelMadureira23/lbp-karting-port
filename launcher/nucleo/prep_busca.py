"""T-1001: finding RPCS3 and the game folder: user folders, OneDrive, drives, games.yml, short scan.

Part of the launcher core that runs INSIDE the port's prep module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from prep.py, and test patches on prep.X keep working. Do not import this file."""



def _home(env=None):
    env = env or os.environ
    return Path(env.get("USERPROFILE") or Path.home())


ONEDRIVE_ENV = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")
ONEDRIVE_SUB = ("Documents", "Documentos", "Desktop", "Área de Trabalho", "Downloads")
USER_DEPTH = 3     # T-518: ...\OneDrive\Documentos\Emuladores\rpcs3 = 3 niveis abaixo do Documentos


def search_roots(env=None, drives=None, known=None):
    """Onde procurar o RPCS3 e o jogo: [(pasta, profundidade)]. Pastas do usuario (as conhecidas do Windows, que com o
    OneDrive ficam dentro dele, e as do OneDrive) com 3 niveis; a pasta do usuario e a raiz de TODOS os discos fixos
    com 2 (para ser rapido). T-518: antes era so C:..G: e o OneDrive ficava de fora."""
    env = env or os.environ
    h = _home(env)
    if known is None:
        known = [core.known_folder(g) for g in (core.FOLDER_DOCUMENTS, core.FOLDER_DESKTOP, core.FOLDER_DOWNLOADS)]
    user = [Path(k) for k in known if k]
    for var in ONEDRIVE_ENV:
        od = env.get(var)
        if od:
            user += [Path(od) / sub for sub in ONEDRIVE_SUB] + [Path(od)]
    user += [h / "Documents", h / "Desktop", h / "Downloads"]
    roots = [(u, USER_DEPTH) for u in user] + [(h, 2), (Path(r"C:\Program Files"), 2), (Path(r"C:\Games"), 2)]
    for d in (drives if drives is not None else core.fixed_drives()):
        roots.append((Path(f"{d}:\\"), 2))
    seen, out = set(), []
    for r, depth in roots:
        k = str(r).lower().rstrip("\\/")
        if k not in seen:
            seen.add(k)
            out.append((r, depth))
    return out


def _roots(roots, depth):
    """Aceita [pasta] (com a profundidade padrao) ou [(pasta, profundidade)]."""
    for r in roots if roots is not None else search_roots():
        yield (r if isinstance(r, tuple) else (r, depth))


def _isfile(p):
    """is_file que não quebra em pasta protegida (Python 3.11 levanta OSError, ex. D:/WpSystem)."""
    try:
        return Path(p).is_file()
    except OSError:
        return False


def _isdir(p):
    try:
        return Path(p).is_dir()
    except OSError:
        return False


def _children(p, depth):
    """p e as subpastas até 'depth' níveis (ignora o que não dá para ler)."""
    out, level = [p], [p]
    for _ in range(depth):
        nxt = []
        for d in level:
            try:
                nxt += [c for c in d.iterdir() if not c.name.startswith(("$", ".")) and _isdir(c)]
            except OSError:
                pass
        out += nxt
        level = nxt
    return out


def find_rpcs3(roots=None, depth=2):
    """Pastas do RPCS3 (com rpcs3.exe), na ordem em que aparecem."""
    found = []
    for r, dep in _roots(roots, depth):
        if not _isdir(r):
            continue
        for d in _children(r, dep):
            if _isfile(d / "rpcs3.exe") and d not in found:
                found.append(d)
    return found


def games_yml(rpcs3_dir):
    """config/games.yml (ou games.yml) do RPCS3: {código: pasta}."""
    out = {}
    for f in (Path(rpcs3_dir) / "config" / "games.yml", Path(rpcs3_dir) / "games.yml"):
        try:
            for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                k, sep, v = line.partition(":")
                if sep and k.strip() and not line.startswith((" ", "#")):
                    out[k.strip()] = v.strip().strip("'\"")
        except OSError:
            continue
    return out


is_game_dir = core.is_game_dir      # T-677: a mesma regra do menu (core.status)


def find_game(rpcs3_dirs, roots=None, depth=2):
    """Pasta do jogo: 1º a que o RPCS3 conhece (games.yml), depois uma varredura curta das pastas comuns."""
    for r in rpcs3_dirs:
        yml = games_yml(r)
        for p in (yml.get(tid) for tid in TITLES):
            if p and _isdir(p) and is_game_dir(p):
                return Path(p)
    for r, dep in _roots(roots, depth):
        if not _isdir(r):
            continue
        for d in _children(r, dep):
            if _isfile(d / "PS3_GAME" / "PARAM.SFO") and is_game_dir(d):
                return d
    return None
