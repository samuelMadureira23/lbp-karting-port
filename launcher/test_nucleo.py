"""T-347 (motor unico T-1001): launcher/nucleo/ is the shared launcher core (copied by D:\\PS3Descomp\\tools\\kit\\launcher\\
levar.py). It holds no game data and only reaches the port through nucleo.PORT_INTERFACE. The Karting loads only some of
it (CARREGADAS); the rest is a feature the Karting does not have yet (NAO_CARREGADAS, with the reason).
Model: the All-Stars test_nucleo.py (claude-pisca); here the interface check covers only what the port loads."""
import ast
import importlib
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import nucleo  # noqa: E402

GAME_WORDS = ("NPUA80848", "UFGLBPKARTING", "LBPKarting", "Karting")
PART_OWNERS = ("core", "launcher", "updater", "i18n", "prep", "wizard", "assinatura")
# Core files the Karting loads: whole modules (re-exported by launcher/<name>.py) and parts (run inside launcher/<owner>.py).
CARREGADAS = {"pathnorm", "llvm_portable", "msvc_portable", "prep_tempos", "i18n_motor", "launcher_tk", "updater_github", "updater_aplicar",
              "launcher_menu", "launcher_volume", "updater_baixar", "assinatura_verificar", "assinatura_ed25519"}
# Owner modules the Karting does not have: their parts cannot run here.
SEM_DONO = {"prep": "o Karting nao tem prep.py (o Preparar mora no core.py)",
            "wizard": "assistente do Karting esta em launcher.py"}


def nao_carregada(stem):
    """Why a core file is not loaded by the Karting ('' = it is loaded)."""
    if stem in CARREGADAS or stem == "__init__":
        return ""
    owner = stem.split("_")[0]
    if owner in SEM_DONO and not (HERE / f"{stem}.py").exists():
        return SEM_DONO[owner]
    return "recurso que o Karting ainda nao usa (APLICAR_NO_PORT.md: entra quando o port quiser o recurso)"


def is_part(f):
    return f.stem.split("_")[0] in PART_OWNERS and not (HERE / f"{f.stem}.py").exists()


class NucleoTests(unittest.TestCase):
    def core_files(self):
        return sorted((HERE / "nucleo").glob("*.py"))

    def loaded(self):
        return [f for f in self.core_files() if f.stem in CARREGADAS]

    def test_core_copy_has_version(self):
        self.assertRegex((HERE / "nucleo" / "NUCLEO_VERSAO.txt").read_text(encoding="utf-8").strip(), r"^\d+\.\d+\.\d+$")

    def test_every_core_file_is_loaded_or_has_a_reason(self):
        stems = {f.stem for f in self.core_files()}
        self.assertLessEqual(CARREGADAS, stems)
        for s in stems:
            self.assertTrue(s in CARREGADAS or s == "__init__" or nao_carregada(s), s)

    def test_loaded_parts_are_loaded_by_their_host(self):
        for f in self.loaded():
            if not is_part(f):
                continue
            host = (HERE / f"{f.stem.split('_')[0]}.py").read_text(encoding="utf-8")
            self.assertTrue(f'_nucleo.carregar_em(globals(), "{f.stem}")' in host
                            or f'_nucleo.carregar_na_classe(globals(), locals(), "{f.stem}")' in host, f.name)

    def test_core_parts_only_read_names_core_has(self):
        """A loaded part only reads names its host module has (class parts: also names of that class at class level)."""
        import builtins
        import symtable
        for f in self.loaded():
            if not is_part(f):
                continue
            owner = f.stem.split("_")[0]
            mod = importlib.import_module(owner)
            src = f.read_text(encoding="utf-8")
            host = (HERE / f"{owner}.py").read_text(encoding="utf-8")
            in_class = f'carregar_na_classe(globals(), locals(), "{f.stem}")' in host
            top = symtable.symtable(src, str(f), "exec")
            defined = {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported()}
            free_top, free_inner, todo = set(), set(), list(top.get_children())
            for s in top.get_symbols():
                if s.is_referenced() and not s.is_assigned() and not s.is_imported():
                    free_top.add(s.get_name())
            while todo:
                t = todo.pop()
                todo.extend(t.get_children())
                free_inner |= {s.get_name() for s in t.get_symbols() if s.is_global() and s.is_referenced()}
            known = set(dir(builtins)) | {"__file__", "__name__"}
            if in_class:
                cls = [c for c in vars(mod).values() if isinstance(c, type) and c.__module__ == mod.__name__
                       and any(getattr(c, n, None) is not None for n in defined)]
                missing = {n for n in free_top - defined - known if not hasattr(mod, n) and not any(hasattr(c, n) for c in cls)}
                missing |= {n for n in free_inner - known if not hasattr(mod, n)}
            else:
                missing = {n for n in (free_top | free_inner) - defined - known if not hasattr(mod, n)}
            self.assertEqual(sorted(missing), [], f.name)

    def test_loaded_core_texts_have_english(self):
        import i18n
        for f in self.loaded():
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "t" and n.args \
                        and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str) \
                        and i18n.needs_translation(n.args[0].value):
                    self.assertIn(n.args[0].value, i18n.EN, f.name)

    def test_port_provides_what_the_loaded_core_uses(self):
        for f in self.loaded():
            tree = ast.parse(f.read_text(encoding="utf-8"))
            for m, names in nucleo.PORT_INTERFACE.items():
                used = {x.attr for x in ast.walk(tree) if isinstance(x, ast.Attribute)
                        and isinstance(x.value, ast.Name) and x.value.id == m}
                used |= {a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == m for a in n.names}
                if used:
                    mod = importlib.import_module(m)
                    for a in used:
                        self.assertTrue(hasattr(mod, a), f"{f.name} uses {m}.{a}")

    def test_core_only_imports_the_interface_from_the_port(self):
        port = {p.stem for p in HERE.glob("*.py")} - {p.stem for p in self.core_files()}
        for f in self.core_files():
            tree = ast.parse(f.read_text(encoding="utf-8"))
            for n in ast.walk(tree):
                mods = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                       [n.module] if isinstance(n, ast.ImportFrom) and n.module and not n.level else []
                for m in mods:
                    if m.split(".")[0] in port:
                        self.assertIn(m.split(".")[0], nucleo.PORT_INTERFACE, f"{f.name} imports {m}")

    def test_no_game_data_in_the_core(self):
        for f in self.core_files():
            src = f.read_text(encoding="utf-8")
            for w in GAME_WORDS:
                self.assertNotIn(w, src, f"{f.name}: {w}")

    def test_old_names_are_the_same_module(self):
        for f in self.loaded():
            if not is_part(f):
                self.assertIs(importlib.import_module(f.stem), importlib.import_module("nucleo." + f.stem), f.stem)


if __name__ == "__main__":
    unittest.main()
