"""T-1001: single instance release and the launcher settings file (load, merge, save, keymap).

Part of the launcher core that runs INSIDE the port's core module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from core.py, and test patches on core.X keep working. Do not import this file."""

def release_instance(h):
    if os.name == "nt" and h and h is not True:
        import ctypes
        k = ctypes.WinDLL("kernel32")
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        k.CloseHandle(h)


# T-846: opcoes que mudaram de secao no ini -> onde ficavam antes. load_settings le o lugar antigo enquanto o novo nao
# existe (o valor salvo do usuario continua valendo) e save_settings apaga a chave antiga ao gravar a nova.
MOVED = {("carga", "pular_abertura"): ("video", "pular_abertura"),
         ("controles", "icones"): ("controles", "icones_teclado")}   # T-926: a opcao dos icones ganhou o Xbox 360

# v0.6: opcoes que SAIRAM do launcher. save_settings apaga a chave do ini. Migracao do 'Pular o filme de abertura':
# quem tinha o filme pulado (pular_filme=sim) e a abertura normal passa a ter 'Pular a abertura' ligado (o filme segue
# pulado; os avisos e logos tambem passam a ser pulados). Quem ja tinha 'Pular a abertura' ligado nao muda.
RETIRED = (("carga", "pular_filme"),
           ("audio", "som"))     # T-936: som = mudo vira volume 0 (load_settings); a chave sai do ini ao salvar


MOUSE_KEY = ("controles", "mouse_menus")
MOUSE_CHOSEN = ("controles", "mouse_menus_escolha")     # T-953: marca de que o "liga" foi escolhido de proposito
CHOSEN_YES = ("sim", "liga", "1", "on")

# T-1111 (issue #19): no Wine/Proton o filme de abertura (FFmpeg do kit) trava o boot numa tela azul. Ali o 'Pular a
# abertura' vem LIGADO; so fica desligado se o usuario desligou de proposito no Wine (marca INTRO_WINE_CHOSEN = nao,
# gravada pelo save_settings). Um "nao" sozinho no ini nao vale: as versoes antigas gravavam todas as chaves ao salvar.
INTRO_KEY = ("carga", "pular_abertura")
INTRO_WINE_CHOSEN = ("carga", "pular_abertura_wine")
# T-1175 (issue #32, Steam Deck): no Proton o D3D12 (pelo vkd3d) mostra defeitos graficos que somem no Vulkan. Ali o
# backend vem VULKAN; so fica D3D12 se o usuario escolheu de proposito no Wine (marca BACKEND_WINE_CHOSEN = d3d12, gravada
# pelo save_settings). Um "d3d12" sozinho no ini nao vale: o launcher grava todas as chaves ao salvar (padrao antigo).
# Exe sem Vulkan (sem o glslang no Preparar): o jogo cai sozinho para o D3D12 (main.cpp, T-746).
BACKEND_KEY = ("video", "backend")
BACKEND_WINE_CHOSEN = ("video", "backend_wine")


def load_settings(path=None):
    path = path or SETTINGS_FILE
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read(path, encoding="utf-8-sig")                 # T-514: o Bloco de Notas pode gravar com BOM
    except (configparser.Error, OSError, UnicodeError):      # ini quebrado: abre com os padroes (nao apaga o arquivo)
        cp = configparser.ConfigParser(interpolation=None)
    vals = {}
    for sec, key, _lbl, _opts, default, _env in SETTINGS:
        old = MOVED.get((sec, key))
        if old and not cp.has_option(sec, key) and cp.has_option(*old):
            default = cp.get(*old)
        v = cp.get(sec, key, fallback=default)
        vals[(sec, key)] = LEGACY.get((sec, key), {}).get(v, v)
    if vals.get(MOUSE_KEY) == "liga" and cp.get(*MOUSE_CHOSEN, fallback="").strip().lower() not in CHOSEN_YES:
        vals[MOUSE_KEY] = "desliga"                         # T-953: "liga" gravado sozinho pela v0.6.1, nao escolhido
    if cp.get("carga", "pular_filme", fallback="nao").strip() == "sim":     # RETIRED: o filme continua pulado
        vals[("carga", "pular_abertura")] = "sim"
    if cp.get("audio", "som", fallback="ligado").strip() == "mudo":         # RETIRED (T-936): o mudo continua mudo
        vals[("audio", "volume")] = "0"
    if (vals.get(INTRO_KEY) != "sim" and cp.get(*INTRO_WINE_CHOSEN, fallback="").strip().lower() != "nao"
            and running_under_wine()):
        vals[INTRO_KEY] = "sim"                             # T-1111: no Wine/Proton a abertura e pulada por padrao
    if (vals.get(BACKEND_KEY) != "vulkan" and cp.get(*BACKEND_WINE_CHOSEN, fallback="").strip().lower() != "d3d12"
            and running_under_wine()):
        vals[BACKEND_KEY] = "vulkan"                        # T-1175: no Wine/Proton o Vulkan e o padrao
    return vals


def merge_settings(loaded, mine, disk):
    """Vale a ULTIMA mudanca (coordenador #4717): o menu F3 do jogo grava no mesmo port_settings.ini. Ao salvar, o
    launcher grava so o que o usuario mudou nele desde que abriu (mine != loaded); o resto fica como esta no disco."""
    return {k: (mine[k] if mine.get(k) != loaded.get(k) else disk.get(k, mine[k])) for k in mine}


def save_settings(vals, path=None, extra=None):
    """Grava as opcoes do launcher PRESERVANDO o resto do ini (secoes/chaves do F3 e do cellPad, ex. [controle]).
    extra = {secao: {chave: valor}} para gravar junto (a pagina Controles)."""
    path = path or SETTINGS_FILE
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    if Path(path).is_file():
        try:
            cp.read(path, encoding="utf-8-sig")             # T-514: com BOM o parse falhava e o [controle]/apelido sumia
        except (configparser.Error, UnicodeError):
            cp = configparser.ConfigParser(interpolation=None); cp.optionxform = str
    for sec, items in (extra or {}).items():
        if cp.has_section(sec):
            cp.remove_section(sec)
        cp.add_section(sec)
        for k, v in items.items():
            cp.set(sec, k, str(v))
    for sec, key, _lbl, _opts, default, _env in SETTINGS:
        if not cp.has_section(sec):
            cp.add_section(sec)
        cp.set(sec, key, str(vals.get((sec, key), default)))
    if vals.get(MOUSE_KEY) == "liga":                       # T-953: so chega "liga" aqui se foi escolhido (load_settings)
        cp.set(*MOUSE_CHOSEN, "sim")
    if INTRO_KEY in vals and running_under_wine():         # T-1111: so chega "nao" aqui no Wine se foi escolhido
        if vals[INTRO_KEY] == "nao":
            cp.set(*INTRO_WINE_CHOSEN, "nao")
        else:
            cp.remove_option(*INTRO_WINE_CHOSEN)
    if BACKEND_KEY in vals and running_under_wine():       # T-1175: so chega "d3d12" aqui no Wine se foi escolhido
        if vals[BACKEND_KEY] == "d3d12":
            cp.set(*BACKEND_WINE_CHOSEN, "d3d12")
        else:
            cp.remove_option(*BACKEND_WINE_CHOSEN)
    for old in list(MOVED.values()) + list(RETIRED):        # T-846: a chave antiga sai (o valor ja foi para a nova)
        if cp.has_section(old[0]):
            cp.remove_option(*old)
    buf = io.StringIO()
    buf.write("; Opcoes do port (launcher T-257). As marcadas 'em breve' ainda nao sao lidas pelo jogo.\n")
    cp.write(buf)
    atomic_write(path, buf.getvalue())


LOGIC_HZ = ("120",)                    # T-690: o que liga PORT_LOGIC_HZ (+ RSX_FPS_LIMIT igual); 60 = sem as chaves
                                       # (Dono 13/11: o 144 saiu; so o 120, fora do experimental desde a T-949)
FPS_LIMITS = ("30",)      # T-587: o que gera RSX_FPS_LIMIT (60 = sem a chave)


def keymap_file(stored, user_dir=None):
    """T-1152 (issue #13): o keymap.ini que o jogo deve ler. O launcher guarda o caminho ABSOLUTO; com a pasta do port
    movida/copiada (C: -> D:), ele apontava para a pasta antiga: o jogo dizia 'cannot open PAD_KEYMAP_FILE' e voltava
    as teclas padrao, enquanto a pagina Controles mostrava (e gravava) as do user\keymap.ini da pasta nova. Vale o
    guardado se o arquivo existe; senao o user\keymap.ini desta pasta, se existir; senao nada (o jogo usa o padrao)."""
    own = Path(user_dir or USER_DIR) / "keymap.ini"
    if stored:
        try:
            if Path(stored).is_file():
                return str(stored)
        except OSError:
            pass
    return str(own) if own.is_file() else ""
