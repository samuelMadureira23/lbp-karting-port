"""T-513: testes do 'Adicionar DLC' (launcher/dlc_install.py) com PKG sintético, sem nada do jogo.
python -m unittest launcher/test_dlc_install.py
"""
import os
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["PORT_UPDATE_CHECK"] = "0"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402
import dlc_install as di  # noqa: E402
import sony_update as su  # noqa: E402


def tmpdir(test):
    d = Path(tempfile.mkdtemp(prefix="t513_"))
    test.addCleanup(shutil.rmtree, d, True)
    return d


def edat(license=3, body=b"x" * 16):
    return b"NPD\0" + struct.pack(">II", 3, license) + body


def update_dir(test):
    """Pasta de update 1.20 mínima (PARAM.SFO 01.20 + USRDIR/EBOOT.BIN), como o check_update espera."""
    d = tmpdir(test) / "NPUA80848"
    (d / "USRDIR").mkdir(parents=True)
    (d / "PARAM.SFO").write_bytes(su.make_sfo())
    (d / "USRDIR" / "EBOOT.BIN").write_bytes(b"EBOOT-1.20")
    (d / "USRDIR" / "sbe_char_setup.psarc").write_bytes(b"psarc")
    return d


def dlc_pkg(test, debug=False, cid="UP9000-NPUA80848_00-LBPKDLCTESTE00001", extra=None):
    files = {"PARAM.SFO": su.make_sfo(ver="01.00"), "ICON0.PNG": b"png", "USRDIR": None,
             
             "USRDIR/DRM-0000001.EDAT": edat(),
             "USRDIR/DRM-0000002.EDAT": edat()}
    files.update(extra or {})
    p = tmpdir(test) / ("dlc_dbg.pkg" if debug else "dlc.pkg")
    p.write_bytes(su.make_pkg(files, content_id=cid, debug=debug))
    return p


class DlcInstallTests(unittest.TestCase):
    def check(self, upd, res):
        self.assertTrue((upd / "USRDIR/DRM-0000001.EDAT").read_bytes().startswith(b"NPD\0"))
        self.assertEqual(su.make_sfo(), (upd / "PARAM.SFO").read_bytes())          # a raiz do update não muda
        self.assertFalse((upd / "ICON0.PNG").exists())
        self.assertEqual((upd / "USRDIR/EBOOT.BIN").read_bytes(), b"EBOOT-1.20")
        self.assertEqual(res["edat"], 2)
        self.assertIn("2 arquivo(s) de direito", res["linhas"][-1])
        self.assertEqual(res["pagos"], [])

    def test_retail_pkg(self):
        upd = update_dir(self)
        self.check(upd, di.install([dlc_pkg(self)], upd, log=lambda s: None))

    def test_relative_update_dir(self):
        upd = update_dir(self)
        old = os.getcwd()
        os.chdir(upd.parent)
        try:
            res = di.install([dlc_pkg(self)], upd.name, log=lambda s: None)
        finally:
            os.chdir(old)
        self.check(upd, res)
        self.assertEqual(res["ativadas"]["direitos"], ["DRM-0000001.EDAT", "DRM-0000002.EDAT"])

    def test_debug_pkg_revision_0(self):
        upd = update_dir(self)
        self.check(upd, di.install([dlc_pkg(self, debug=True)], upd, log=lambda s: None))

    def test_debug_pkg_refused_by_sony_path(self):
        with self.assertRaises(su.UpdateError):
            su.PkgFile(dlc_pkg(self, debug=True))                                   # o update da Sony é só retail

    def test_other_game_refused(self):
        upd = update_dir(self)
        with self.assertRaises(di.DlcError) as cm:
            di.install([dlc_pkg(self, cid="UP9000-BCUS98999_00-OUTROJOGO0000001")], upd, log=lambda s: None)
        self.assertIn("outro jogo", str(cm.exception))
        self.assertFalse((upd / "USRDIR/entitlements").exists())

    def test_disc_folder_takes_disc_dlc(self):
        """T-484: na pasta montada pelo disco entra a DLC do disco, e só ela; na digital, só a digital."""
        cid = "UP9000-BCUS98254_00-LBPKDLCTESTE00001"
        upd = update_dir(self)
        (upd / "PARAM.SFO").write_bytes(su.make_sfo(title="BCUS98254"))
        with self.assertRaises(di.DlcError):                                       # disco sem a marca do PREPARAR
            di.install([dlc_pkg(self, cid=cid)], upd, log=lambda s: None)
        (upd / core.DISC_MARK).write_text("{}", encoding="utf-8")
        with self.assertRaises(di.DlcError) as cm:
            di.install([dlc_pkg(self)], upd, log=lambda s: None)
        self.assertIn("NPUA80848", str(cm.exception))
        self.assertFalse((upd / "USRDIR/DRM-0000001.EDAT").exists())
        res = di.install([dlc_pkg(self, cid=cid)], upd, log=lambda s: None)
        self.assertEqual(res["edat"], 2)
        self.assertTrue((upd / "USRDIR/DRM-0000002.EDAT").is_file())
        with self.assertRaises(di.DlcError):
            di.install([dlc_pkg(self, cid=cid)], update_dir(self), log=lambda s: None)

    def test_update_pkg_refused(self):
        upd = update_dir(self)
        bad = dlc_pkg(self, extra={"USRDIR/EBOOT.BIN": b"outro"})
        with self.assertRaises(di.DlcError) as cm:
            di.install([bad], upd, log=lambda s: None)
        self.assertIn("não DLC", str(cm.exception))
        self.assertEqual((upd / "USRDIR/EBOOT.BIN").read_bytes(), b"EBOOT-1.20")

    def test_corrupt_pkg(self):
        upd = update_dir(self)
        p = tmpdir(self) / "ruim.pkg"
        p.write_bytes(b"\x7fPKG" + b"\0" * 300)
        with self.assertRaises(di.DlcError) as cm:
            di.install([p], upd, log=lambda s: None)
        self.assertIn("corrompido", str(cm.exception))

    def test_path_escape_refused(self):
        upd = update_dir(self)
        bad = dlc_pkg(self, extra={"USRDIR/../../fora.edat": edat()})
        with self.assertRaises(di.DlcError) as cm:
            di.install([bad], upd, log=lambda s: None)
        self.assertIn("fora da pasta", str(cm.exception))
        self.assertFalse((upd.parent.parent / "fora.edat").exists())
        self.assertFalse((upd / "USRDIR/entitlements").exists())                   # nada gravado

    def test_no_space(self):
        upd = update_dir(self)
        with self.assertRaises(di.DlcError) as cm:
            di.install([dlc_pkg(self)], upd, log=lambda s: None, free=1024)
        self.assertIn("espaço", str(cm.exception))

    def test_needs_update_first(self):
        with self.assertRaises(di.DlcError) as cm:
            di.install([dlc_pkg(self)], tmpdir(self), log=lambda s: None)
        self.assertIn("1.20 primeiro", str(cm.exception))

    def test_loose_edat_rap_and_paid_license(self):
        upd = update_dir(self)
        di.install([dlc_pkg(self)], upd, log=lambda s: None)
        src = tmpdir(self)
        (src / "DRM-0000001.EDAT").write_bytes(edat(license=2, body=b"novo"))             # mesmo nome: vai para o mesmo lugar
        (src / "DRM-0000009.EDAT").write_bytes(edat())
        (src / "UP9000-NPUA80848_00-X.rap").write_bytes(b"\0" * 16)
        res = di.install(sorted(src.iterdir()), upd, log=lambda s: None)
        self.assertTrue((upd / "USRDIR/DRM-0000001.EDAT").read_bytes().endswith(b"novo"))
        self.assertTrue((upd / "USRDIR/DRM-0000009.EDAT").is_file())      # T-540: em USRDIR, não em entitlements/
        self.assertEqual(res["rap"], 1)
        self.assertEqual(res["pagos"], ["DRM-0000001.EDAT"])
        self.assertIn("3 arquivo(s) de direito", res["linhas"][-1])

    def test_only_rap(self):
        upd = update_dir(self)
        r = tmpdir(self) / "a.rap"
        r.write_bytes(b"\0" * 16)
        with self.assertRaises(di.DlcError) as cm:
            di.install([r], upd, log=lambda s: None)
        self.assertIn(".rap", str(cm.exception))

    def test_bad_edat(self):
        upd = update_dir(self)
        e = tmpdir(self) / "x.edat"
        e.write_bytes(b"lixo")
        with self.assertRaises(di.DlcError):
            di.install([e], upd, log=lambda s: None)

    def test_describe_names_the_dlcs(self):
        a = di.describe(["USRDIR/DRM-0000002.EDAT", "USRDIR/sub/DRM-0000001.EDAT", "USRDIR/online_pass.edat"])
        self.assertEqual(a, {"direitos": ["DRM-0000001.EDAT", "DRM-0000002.EDAT"], "outros": 1})

    def test_summary_text_pt_and_en(self):
        import i18n
        import importlib.util
        spec = importlib.util.spec_from_file_location("launcher_app_t513", Path(__file__).resolve().parent / "launcher.py")
        launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(launcher)
        upd = update_dir(self)
        res = di.install([dlc_pkg(self)], upd, log=lambda s: None)
        try:
            i18n.set_lang("pt")
            self.assertTrue(launcher.Launcher.dlc_summary(res).startswith("DLCs ativadas: 2 direito(s)."))
            i18n.set_lang("en")
            txt = launcher.Launcher.dlc_summary(res)
            self.assertTrue(txt.startswith("DLCs activated: 2 entitlement(s)."), txt)
        finally:
            i18n.set_lang("en")

    def test_every_new_text_has_english(self):
        """launcher.py inteiro (t("...")) e as mensagens de erro do dlc_install (DlcError) têm tradução."""
        import ast
        import re
        import i18n
        here = Path(__file__).resolve().parent
        src = ast.parse((here / "launcher.py").read_text(encoding="utf-8"))
        texts = {n.args[0].value for n in ast.walk(src) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "t"
                 and n.args and isinstance(n.args[0], ast.Constant)}
        d = (here / "dlc_install.py").read_text(encoding="utf-8")
        texts |= set(re.findall(r'DlcError\(\s*"([^"]+)"', d)) | {di.NEED_UPDATE}
        self.assertEqual(sorted(s for s in texts if i18n.needs_translation(s) and s not in i18n.EN), [])

    def test_windows_normalized_names_refused(self):
        """T-539 (casos do Codex, work/runs/codex-t538/dlc_paths_probe.json): nomes que o Win32 grava em outro
        arquivo. Antes 'USRDIR/EBOOT.BIN.' e 'USRDIR/EBOOT.BIN ' passavam e sobrescreviam o EBOOT.BIN."""
        for bad in ("USRDIR/EBOOT.BIN.", "USRDIR/EBOOT.BIN ", "UsrDir/Eboot.Bin", "USRDIR/EBOOT.BIN. . ",
                    "USRDIR/.. /.. /escape.edat", "USRDIR/EBOOT~1.BIN", "USRDIR/CON.edat", "USRDIR/x.edat:fluxo",
                    "USRDIR\\entitlements/x.edat", "USRDIR/drm-0000001.edat"):
            with self.subTest(bad=bad):
                upd = update_dir(self)
                with self.assertRaises(di.DlcError):
                    di.install([dlc_pkg(self, extra={bad: b"MAU"})], upd, log=lambda s: None)
                self.assertEqual((upd / "USRDIR/EBOOT.BIN").read_bytes(), b"EBOOT-1.20")
                self.assertFalse((upd / "USRDIR/entitlements").exists())               # nada gravado
                self.assertFalse((upd.parent / "escape.edat").exists())

    def test_safe_target_table(self):
        out = tmpdir(self)
        for bad in ("USRDIR/CON", "USRDIR/nul.edat", "USRDIR/Com1.txt", "USRDIR/LPT9", "USRDIR/aux .edat",
                    "USRDIR/COM¹", "USRDIR/a:b", "USRDIR/x::$DATA", "USRDIR\\x.edat", "USRDIR/x\\y", "../x",
                    "USRDIR/../x", "USRDIR/./x", "USRDIR//x", "USRDIR/EBOOT.BIN.", "USRDIR/x ", "USRDIR/ x",
                    "USRDIR/PROGRA~1", "/abs", "C:/x", "USRDIR/a<b", "USRDIR/a\x01b", ""):
            with self.subTest(bad=bad), self.assertRaises(su.UpdateError):
                su.safe_target(out, bad)
        for ok in ("USRDIR", "USRDIR/", "USRDIR/DRM-0000001.EDAT", "USRDIR/a.b.c.psarc",
                   "USRDIR/CONSOLE.edat", "USRDIR/COM10.edat", "USRDIR/nul_x.edat", "PARAM.SFO", "USRDIR/a~b"):
            with self.subTest(ok=ok):
                self.assertTrue(str(su.safe_target(out, ok)).startswith(str(out.resolve())))
        self.assertEqual(su.norm_name("UsrDir/EBOOT.BIN. "), "usrdir/eboot.bin")

    def test_only_dlc_file_types_written(self):
        upd = update_dir(self)
        res = di.install([dlc_pkg(self, extra={"USRDIR/musica.xvag": b"x", "USRDIR/x.rifkey": b"k" * 16,
                                               "USRDIR/PARAM.SFO": b"sfo", "USRDIR/extra.pck": b"pck"})],
                         upd, log=lambda s: None)
        self.assertFalse((upd / "USRDIR/musica.xvag").exists())
        self.assertFalse((upd / "USRDIR/x.rifkey").exists())                          # .rifkey só sai do .rap
        self.assertFalse((upd / "USRDIR/PARAM.SFO").exists())
        self.assertTrue((upd / "USRDIR/extra.pck").is_file())
        self.assertEqual(res["edat"], 2)

    def test_loose_edat_goes_to_usrdir_not_entitlements(self):
        """T-540 (bug do All-Stars, corrigido de início): .edat solto vai para USRDIR/ (ou a pasta do homônimo)."""
        upd = update_dir(self)
        (upd / "USRDIR" / "sub").mkdir()
        (upd / "USRDIR" / "sub" / "DRM-0000007.EDAT").write_bytes(edat())      # já instalado numa subpasta
        src = tmpdir(self)
        (src / "DRM-0000005.EDAT").write_bytes(edat())
        (src / "DRM-0000007.EDAT").write_bytes(edat())
        res = di.install(sorted(src.iterdir()), upd, log=lambda s: None)
        self.assertTrue((upd / "USRDIR/DRM-0000005.EDAT").is_file())
        self.assertFalse((upd / "USRDIR/entitlements").exists())
        self.assertTrue((upd / "USRDIR/sub/DRM-0000007.EDAT").is_file())        # sobrescreveu o homônimo no lugar
        self.assertFalse((upd / "USRDIR/DRM-0000007.EDAT").exists())
        self.assertEqual(res["ativadas"]["direitos"], ["DRM-0000005.EDAT", "DRM-0000007.EDAT"])

    def test_content_title(self):
        self.assertEqual(di.content_title("UP9000-NPUA80848_00-PSASBR0ALLDLCFIX"), "NPUA80848")
        self.assertEqual(di.content_title("AVATAR-INSTALLER_00-0000000000000000"), "INSTALLER")
        self.assertEqual(di.content_title("lixo"), "")


if __name__ == "__main__":
    unittest.main()
