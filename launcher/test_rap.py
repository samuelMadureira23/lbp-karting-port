"""T-533: .rap -> chave RIF (launcher/rap.py) e o .rifkey que o "Adicionar DLC" grava. Tudo sintético.
python -m unittest launcher/test_rap.py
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
import dlc_install as di  # noqa: E402
import rap  # noqa: E402
import sony_update as su  # noqa: E402

CID = "UP9000-NPUA80848_00-SBKTESTEDLC00001"
KEY = bytes(range(0x10, 0x20))                            # chave RIF sintética conhecida


def edat(cid, license):
    h = bytearray(0x100)
    h[:4] = b"NPD\0"
    h[4:12] = struct.pack(">II", 3, license)
    h[0x10:0x10 + len(cid)] = cid.encode()
    return bytes(h)


class RapTests(unittest.TestCase):
    def tmp(self):
        d = Path(tempfile.mkdtemp(prefix="t533_"))
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def update_dir(self):
        d = self.tmp() / "NPUA80848"
        (d / "USRDIR").mkdir(parents=True)
        (d / "PARAM.SFO").write_bytes(su.make_sfo())
        (d / "USRDIR" / "EBOOT.BIN").write_bytes(b"EBOOT-1.20")
        return d

    def test_known_answer(self):
        """Valor fixo. O algoritmo foi conferido em 06/11 com dois .edat pagos reais do PC (LittleBigPlanet e
        Minecraft, licença 2): a chave tirada do .rap de cada um decifra no edat.c com todos os blocos conferidos."""
        self.assertEqual(rap.rap_to_rif(bytes(range(16))).hex(), KAT)

    def test_round_trip(self):
        for seed in range(64):
            k = bytes((seed * 37 + i * 11) & 0xFF for i in range(16))
            self.assertEqual(rap.rap_to_rif(rap.rif_to_rap(k)), k)
        self.assertEqual(rap.rap_to_rif(rap.rif_to_rap(b"\0" * 16)), b"\0" * 16)          # empréstimo em tudo
        self.assertEqual(rap.rap_to_rif(rap.rif_to_rap(b"\xff" * 16)), b"\xff" * 16)

    def test_bad_sizes(self):
        with self.assertRaises(rap.RapError):
            rap.rap_to_rif(b"\0" * 15)
        r = self.tmp() / "x.rap"
        r.write_bytes(b"\0" * 17)
        with self.assertRaises(rap.RapError):
            rap.read_rap(r)

    def test_content_ids(self):
        e = self.tmp() / "a.edat"
        e.write_bytes(edat(CID.lower(), 2))
        self.assertEqual(rap.edat_content_id(e), CID)
        self.assertEqual(rap.rap_content_id(Path("x") / (CID.lower() + ".rap")), CID)

    def test_pkg_with_paid_edat_and_rap(self):
        """DLC comprada: .pkg com .edat pago (licença 2) + o .rap da conta -> <edat>.rifkey = a chave do .rap."""
        upd = self.update_dir()
        files = {"USRDIR": None, 
                 "USRDIR/DRM-0000005.EDAT": edat(CID, 2),
                 "USRDIR/DRM-0000004.EDAT": edat("UP9000-NPUA80848_00-OUTRADLC0000001", 2)}
        pkg = self.tmp() / "dlc.pkg"
        pkg.write_bytes(su.make_pkg(files, content_id=CID))
        r = self.tmp() / (CID + ".rap")
        r.write_bytes(rap.rif_to_rap(KEY))
        res = di.install([pkg, r], upd, log=lambda s: None)
        side = upd / "USRDIR/DRM-0000005.EDAT.rifkey"
        self.assertEqual(side.read_bytes(), KEY)
        self.assertFalse((upd / "USRDIR/DRM-0000004.EDAT.rifkey").exists())
        self.assertEqual(res["liberadas"], ["DRM-0000005.EDAT"])
        self.assertEqual(res["pagos"], ["DRM-0000004.EDAT"])           # a outra DLC paga segue sem .rap
        self.assertEqual(res["rap_sobrando"], [])
        import core
        self.assertEqual(core.dlc_counts(upd)["edat"], 2)   # o .rifkey não conta como direito

    def test_rap_alone_after_the_pkg(self):
        """O .rap pode vir depois: só .rap na seleção libera o .edat pago já instalado."""
        upd = self.update_dir()
        e = upd / "USRDIR/DRM-0000006.EDAT"
        e.parent.mkdir(parents=True, exist_ok=True)
        e.write_bytes(edat(CID, 1))
        r = self.tmp() / (CID.lower() + ".rap")
        r.write_bytes(rap.rif_to_rap(KEY))
        res = di.install([r], upd, log=lambda s: None)
        self.assertEqual((upd / "USRDIR/DRM-0000006.EDAT.rifkey").read_bytes(), KEY)
        self.assertEqual((res["liberadas"], res["pagos"], res["edat"]), (["DRM-0000006.EDAT"], [], 0))

    def test_rap_without_dlc_and_bad_rap(self):
        upd = self.update_dir()
        r = self.tmp() / (CID + ".rap")
        r.write_bytes(rap.rif_to_rap(KEY))
        with self.assertRaises(di.DlcError) as cm:
            di.install([r], upd, log=lambda s: None)
        self.assertIn("Escolha também o .pkg", str(cm.exception))
        bad = self.tmp() / "ruim.rap"
        bad.write_bytes(b"\0" * 5)
        with self.assertRaises(di.DlcError) as cm:
            di.install([bad], upd, log=lambda s: None)
        self.assertIn("não é um .rap válido", str(cm.exception))

    def test_free_edat_gets_no_key(self):
        upd = self.update_dir()
        e = upd / "USRDIR/DRM-0000003.EDAT"
        e.parent.mkdir(parents=True, exist_ok=True)
        e.write_bytes(edat(CID, 3))
        src = self.tmp()
        (src / "DRM-0000003.EDAT").write_bytes(edat(CID, 3))
        (src / (CID + ".rap")).write_bytes(rap.rif_to_rap(KEY))
        res = di.install(sorted(src.iterdir()), upd, log=lambda s: None)
        self.assertFalse(e.with_name("DRM-0000003.EDAT.rifkey").exists())
        self.assertEqual((res["liberadas"], res["rap_sobrando"]), ([], [CID + ".rap"]))


KAT = "56b28b74268d9326cf9b3a522e7215b4"


if __name__ == "__main__":
    unittest.main()
