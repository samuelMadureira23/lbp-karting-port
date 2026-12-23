"""Game manifest (T-1001, single launcher engine): the GAME data the launcher uses (disc codes, file and exe names,
languages, PC profiles, built-in modes...) lives in launcher/jogo/manifesto.json. The code reads it from here and never
hard-codes any of these values; another port swaps the manifest, not the code. Standard library only: it is imported by
modules that also run on their own (digital, sony_update, dlc_install)."""
import json
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parent / "jogo" / "manifesto.json"


def carregar(arquivo=ARQUIVO):
    return json.loads(Path(arquivo).read_text(encoding="utf-8"))


M = carregar()


def perfis(d):
    """{"name": {"section.key": value}} -> {"name": {("section", "key"): value}} (the shape of core.PERFIS)."""
    return {n: {tuple(k.split(".", 1)): v for k, v in p.items()} for n, p in d.items()}
