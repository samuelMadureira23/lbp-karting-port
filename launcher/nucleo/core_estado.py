"""T-1001: launcher state file (launcher.json) and the launcher/F3 language lists.

Part of the launcher core that runs INSIDE the port's core module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from core.py, and test patches on core.X keep working. Do not import this file."""

# ---------------------------------------------------------------- estado, status e avancado

UI_LANGS = ("en", "pt", "es", "ru", "fr")  # T-954: idiomas do launcher (T-1161: + frances)
F3_LANGS = ("en", "pt", "es", "ru", "fr")  # o F3 do jogo (rsx_menu_i18n.h); T-1166: frances desde a 0.7.7 (exe antigo le "fr" como ingles)


def save_ui_language(code, path=None):
    """Share the Launcher/F3 language without changing the game's text/voice setting."""
    path = Path(path) if path else SETTINGS_FILE
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    try:
        if path.is_file():
            cp.read(path, encoding="utf-8")
        if not cp.has_section("interface"):
            cp.add_section("interface")
        cp.set("interface", "idioma", code if code in F3_LANGS else "en")      # T-954: o F3 le os idiomas dele
        buf = io.StringIO()
        cp.write(buf)
        atomic_write(path, buf.getvalue())
    except (OSError, configparser.Error, UnicodeError):
        return False        # ini quebrado ou sem permissao: nao apaga nada e nao derruba quem chamou (T-365, revisao)
    return True


_STATE_UNREADABLE = set()      # T-679: launcher.json que existia mas estava travado ao abrir (antivirus/OneDrive)


def load_state(path=None, tries=10):
    """T-679: arquivo travado = tenta de novo por ~1 s; ainda travado = {} e o save_state seguinte junta o que estava
    salvo em vez de apagar (antes: game_dir/update_dir/versao sumiam). JSON estragado ou que nao e dict = {} com uma
    copia em launcher.json.ruim (antes: sem rastro; uma lista passava e quebrava depois)."""
    path = Path(path) if path else STATE_FILE
    for i in range(tries):
        try:
            txt = path.read_text(encoding="utf-8-sig")
            break
        except FileNotFoundError:
            return {}
        except OSError:
            if i == tries - 1:
                _STATE_UNREADABLE.add(str(path))
                return {}
            time.sleep(0.1)
    try:
        st = json.loads(txt)
    except ValueError:
        st = None
    if not isinstance(st, dict):
        try:
            shutil.copyfile(path, path.with_name(path.name + ".ruim"))
        except OSError:
            pass
        return {}
    _STATE_UNREADABLE.discard(str(path))
    return st


def save_state(st, path=None):
    path = Path(path) if path else STATE_FILE
    guard_real_user_write(path)                         # T-921: antes do mkdir (nem a pasta user\ nasce num teste)
    if str(path) in _STATE_UNREADABLE:            # T-679: estava travado ao abrir: junta o que ja estava salvo
        try:
            old = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            old = None
        if isinstance(old, dict):
            for k, v in old.items():
                st.setdefault(k, v)
            _STATE_UNREADABLE.discard(str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, json.dumps(st, ensure_ascii=False, indent=1))
