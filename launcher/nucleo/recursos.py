"""Optional launcher features, switched on or off by the port in launcher/jogo/manifesto.json, block "recursos".

A port that leaves a key out gets the safe default below: what needs more than the core (the port's mod formats, the
Mod Studio release, LAN support inside the game) starts OFF; the problem report (it only writes a zip on the Desktop and
opens a pre-filled page, nothing is sent by itself) starts ON. PERSONALIZAR.md in the core's kit explains each one."""
import manifesto

DEFAULTS = {
    "relatar": True,     # "Report a problem" button and the report offer after an error
    "mods": False,       # Mod Manager button on the home page (the port gives mods_manager and its mod formats)
    "studio": False,     # Mod Studio: "Open Mod Studio" in the Mod Manager and its update along with the launcher
    "online": False,     # nickname on the home page and the LAN/internet IP block in Advanced (the game must support it)
}


def ligado(nome):
    """True when the feature is on for this port (manifest value, else the default)."""
    valor = (manifesto.M.get("recursos") or {}).get(nome, DEFAULTS[nome])
    return bool(valor)
