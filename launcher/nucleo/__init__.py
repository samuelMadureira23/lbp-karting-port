"""Launcher core (T-1001): the part of the launcher that is the same for every PS3 port.

The source of truth is D:\\PS3Descomp\\tools\\kit\\launcher (package nucleo_launcher); each port keeps a copy here and
levar.py refuses to overwrite a copy that was edited in the port. Game data lives in launcher/jogo/manifesto.json and in
the port's own modules, never here. The old module names in launcher/ re-export these modules, so imports and test
patches keep working unchanged.

What the port gives the core (the port's own modules, used by name; PORT_INTERFACE below is the exact list):
  core:  the port's core.py. Some of it is core code too (nucleo/core_*.py run inside it), but the core also calls
         game-bound parts: play_command, exe_stale, exe_reads, option_state, SETTINGS, display_value, stored_value...
  i18n:  t(text), lang(), LANGS
  manifesto:  M (the game data, launcher/jogo/manifesto.json)
  updater:  urlopen(url_or_request, ...) (HTTPS with Windows certificates), details_text(), test_connection()
  diag:  gpus() (video cards and driver versions, for the shader cache identity)
  controls, pad_devices:  the game's button map and the pad/keyboard detection
  assinatura:  the port's update signature check (it holds the port's public key, so it stays in the port)
  digital, iso:  the PS3 PKG/RAP license and ISO handling (platform keys: they stay in the port)
  prep:  find_game, find_game_iso (the game folder/ISO search, with the port's disc titles), its steps and times
  wizard:  Wizard (the first-run assistant; most of it is core, nucleo/wizard_*.py)
  mods_manager, code_mods, script_mods:  the port's mod engine and mod formats (the Mod Manager window is core)
  modstudio_kit:  the port's Mod Studio release (only with "recursos": "studio" on)
  video_info:  effective_lines (the port's video log summary, for the problem report)
Optional features (online, mods, Studio, problem report) are switched by the manifest block "recursos": recursos.py.
Parts (nucleo/<module>_*.py) run inside a port module and read its globals; launcher/test_nucleo.py checks that every
name they read exists there and that every attribute they use on a port module is listed below."""

PORT_INTERFACE = {
    "core": ("ROOT", "USER_DIR", "SETTINGS", "running_under_wine", "atomic_write", "logs_dir", "last_log",
             "guard_real_user_write", "load_settings", "merge_settings", "save_settings", "save_state",
             "save_ui_language", "stored_value", "display_value", "option_state", "exe_reads", "exe_stale",
             "play_command", "stop_precompile", "running_games", "FOLDER_DESKTOP", "FOLDER_DOCUMENTS",
             "FOLDER_DOWNLOADS", "known_folder", "fixed_drives", "is_game_dir", "load_json", "PIPELINE_FILE",
             "pipeline_steps", "proton_tools", "ISO_BAD_KEY", "ISO_DECRYPT", "ISO_NEEDS_KEY", "ISO_OPEN",
             "PERFIL_PERSONALIZADO", "PERFIS", "RES_SCALE", "WIZARD_DONE", "WIZARD_STEPS", "check_game_rows",
             "check_iso", "preset_order", "valid_nick", "wizard_apply", "DISC_TITLES", "EU_TITLE", "ShcEta",
             "direct_play_ready", "game_sfo", "merged_play_env", "play_env", "saves_dir", "shc_phase_label",
             "update_ready", "valid_lan_ip", "HIDDEN_CMD", "desktop_dir", "engine_id", "load_state", "GAME_SHORTCUT",
             "LOGIC_HZ", "PLAY_SHORTCUT_STATE", "check_and_copy_elf", "decrypt_eboot", "eboot_bin_for", "kill_tree",
             "missing_disc_files", "normalize_game_dir", "status", "_child_pids", "abort_precompile",
             "can_open_game", "launch_game", "psarc_problems", "read_shaders_progress", "supports_vk_precompile",
             "write_shaders_progress"),
    "i18n": ("t", "lang", "LANGS", "unit_min", "set_lang", "EN"),
    "manifesto": ("M",),
    "updater": ("urlopen", "details_text", "test_connection", "RELEASE_FILE", "installed_version", "lan_server",
                "release_info", "repository", "explain", "channel", "check_latest", "experimental_enabled",
                "last_error"),
    "diag": ("gpus", "collect", "issue_url", "write_bundle", "Anon", "PREP_LOG", "copy_details"),
    "controls": ("ARROWS", "DEFAULT_MAP", "FUNCS", "KB_BUTTONS", "KB_LABELS", "TYPES", "assign", "load_keyboard",
                 "map_section", "phys_label", "save_keyboard", "set_key", "tk_key_name", "PHYS", "PHYS_NAMES",
                 "PS3_NAMES", "parse_sony_report", "SONY_PIDS", "SONY_VID"),
    "assinatura": ("AssinaturaInvalida", "CHAVES_PUBLICAS", "SIG_NAME", "verificar"),
    "digital": ("BAD_RAP", "DigitalError", "INSTALL", "NEEDS_RAP", "OK", "check", "find_rap", "install_pkg",
                "install_target", "is_pkg_path", "parse_rap_code", "read_rap", "save_rap"),
    "iso": ("Iso", "IsoError", "decrypted_copy_path", "find_key_file", "is_iso_path", "mount", "parse_key",
            "read_key_file"),
    "prep": ("find_game", "find_game_iso", "STEPS", "minutes", "find_rpcs3", "shaders_state", "next_step"),
    "code_mods": ("CodeConsentRequired", "CodeToolsRequired"),
    "mods_manager": ("AlreadyInstalled", "ModError", "Manager"),
    "modstudio_kit": ("NoCompatibleStudio", "STUDIO_PUBLICO", "StudioOpen", "core", "fetch", "launch", "locate",
                      "pinned_sha", "present", "searched", "studio_repository", "up_to_date", "take_studio_request",
                      "take_update_request", "update_if_installed", "update_studio_now", "write_available"),
    "script_mods": ("ScriptConsentRequired", "ScriptPowerConsentRequired"),
    "video_info": ("effective_lines",),
    "wizard": ("Wizard",),
}


def _exec_sem_doc(arq, ns_globals, ns_locals):
    """exec a part file; its docstring describes the part, so the host's __doc__ is kept as it was."""
    tinha, doc = "__doc__" in ns_locals, ns_locals.get("__doc__")
    exec(compile(arq.read_text(encoding="utf-8"), str(arq), "exec"), ns_globals, ns_locals)
    if tinha:
        ns_locals["__doc__"] = doc
    else:
        ns_locals.pop("__doc__", None)


def carregar_em(ns, parte):
    """Run nucleo/<parte>.py inside a port module's namespace (pass its globals()).

    Used for the generic parts of the port's core.py (nucleo/core_*.py): the functions keep living in core, so
    core.X, test patches on core.X and the names they read from core all stay exactly as before."""
    from pathlib import Path
    arq = Path(__file__).with_name(parte + ".py")
    _exec_sem_doc(arq, ns, ns)


def carregar_na_classe(ns_globals, ns_class, parte):
    """Run nucleo/<parte>.py inside a class body of a port module: call it there as
    carregar_na_classe(globals(), locals(), "<parte>").

    The part keeps the class indentation under an `if True:` line, so its text (and every string in it) is byte for
    byte what the class had. Methods get the module's globals and land in the class namespace at the same position;
    their __qualname__ is set to "<Class>.<name>" as if written in the class. Parts must not use super() without
    arguments, __class__ or private names (__x): those need the class compiler."""
    import types
    from pathlib import Path
    arq = Path(__file__).with_name(parte + ".py")
    antes = set(ns_class)
    _exec_sem_doc(arq, ns_globals, ns_class)
    dono = ns_class.get("__qualname__", "")
    for nome in set(ns_class) - antes:
        obj = ns_class[nome]
        for f in (obj, getattr(obj, "__func__", None), getattr(obj, "fget", None), getattr(obj, "fset", None)):
            if isinstance(f, types.FunctionType) and f.__qualname__ == nome:
                f.__qualname__ = f"{dono}.{nome}"
