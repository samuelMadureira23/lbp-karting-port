"""Testes da aba Controles (T-016) e da leitura da fonte do jogo, sem rede.

python -I launcher/test_controles.py
Os testes de janela abrem um Tk de verdade e pulam sozinhos se nao houver display.
LBPK_TEST_REAL=1 -> tambem le o MEGAFONT.GFX do jogo instalado do Dono (so leitura).
"""
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import controls  # noqa: E402
import core  # noqa: E402
import game_font  # noqa: E402

REAL = os.environ.get("LBPK_TEST_REAL") == "1"
REAL_GAME = Path(r"C:\Users\usuario\Documents\rpcs3-v0.0.28-15372-38a5313e_win64\dev_hdd0\game\NPUA80848")


class Settings(unittest.TestCase):
    """port_settings.ini: ida e volta, so as diferencas, troca de botao sem sumir botao."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lbpk_t16_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_ida_e_volta_do_tipo_e_mapa(self):
        import controles_ui
        p = self.tmp / "port_settings.ini"
        self.assertEqual(controles_ui.read_type(p), "auto")            # sem arquivo = auto
        m = controls.assign(controls.DEFAULT_MAP, "cross", "norte")
        controles_ui.write_settings(p, "ds5", m)
        self.assertEqual(controles_ui.read_type(p), "ds5")
        self.assertEqual(controls.load_map(p), m)
        texto = p.read_text(encoding="utf-8")
        self.assertIn("[controle]", texto)
        self.assertIn("cross = norte", texto)
        self.assertNotIn("circle = leste", texto)                      # padrao nao vai para o arquivo

    def test_mapa_padrao_nao_escreve_secao(self):
        import controles_ui
        p = self.tmp / "port_settings.ini"
        controles_ui.write_settings(p, "auto", dict(controls.DEFAULT_MAP))
        self.assertNotIn("\n[controle]\n", p.read_text(encoding="utf-8"))   # sem troca: nem a secao

    def test_troca_de_botao_nao_perde_botao(self):
        m = controls.assign(controls.DEFAULT_MAP, "cross", "norte")
        self.assertEqual(m["cross"], "norte")
        self.assertEqual(m["triangle"], "sul")
        self.assertEqual(sorted(m.values()), sorted(controls.DEFAULT_MAP.values()))

    def test_teclado_ida_e_volta(self):
        p = self.tmp / "keymap.ini"
        kb = controls.load_keyboard(p)
        self.assertEqual(kb["cross"], [])
        kb = controls.set_key(kb, "cross", "space")
        kb = controls.set_key(kb, "square", "space")                   # a tecla sai do botao antigo
        controls.save_keyboard(p, kb)
        lido = controls.load_keyboard(p)
        self.assertEqual(lido["square"], ["space"])
        self.assertEqual(lido["cross"], [])

    def test_tk_key_name(self):
        self.assertEqual(controls.tk_key_name("Return"), "enter")
        self.assertEqual(controls.tk_key_name("a"), "a")
        self.assertEqual(controls.tk_key_name("F5"), "f5")
        self.assertIsNone(controls.tk_key_name("KP_Enter"))             # nao e tecla do cellPad


class RelatorioDualSense(unittest.TestCase):
    def test_bluetooth_simples_completado_nao_vira_usb(self):
        """T-530: o Windows completa o relatorio 0x01 do Bluetooth ate 78 bytes; so 64 exatos e USB."""
        simples = bytes([0x01, 128, 128, 128, 128, 0x28, 0x01, 0, 0, 0])
        for tam in (10, 78):
            self.assertEqual(controls.parse_sony_report("ds5", simples + bytes(tam - 10)), {"sul", "l1"}, tam)
        usb = bytes([0x01, 128, 128, 128, 128, 0, 0, 0, 0x28, 0x01]) + bytes(54)
        self.assertEqual(controls.parse_sony_report("ds5", usb), {"sul", "l1"})


class GameFontSintetico(unittest.TestCase):
    """Formato do .GFX (CFX + zlib + tag 75) com um arquivo montado por nos."""

    def make_gfx(self, names=(("KartTitle", 515), ("KartBody", 426))):
        def tag(code, payload):
            """Tag do SWF: cabecalho de 2 B ou o formato longo (0x3F) quando o corpo passa de 62 B."""
            if len(payload) < 0x3F:
                return struct.pack("<H", (code << 6) | len(payload)) + payload
            return struct.pack("<HI", (code << 6) | 0x3F, len(payload)) + payload

        body = bytearray(b"\x00" + struct.pack("<HH", 0x1E00, 1))     # RECT vazio + frame rate + 1 frame
        for n, glyphs in names:
            nome = n.encode() + b"\0"
            rec = struct.pack("<HBBB", 2, 0x84, 1, len(nome)) + nome + struct.pack("<H", glyphs)
            rec += struct.pack(f"<{glyphs}H", *range(glyphs))           # offsets u16 crescentes (flag 0x84)
            rec += struct.pack("<I", 40)                               # offset da tabela de codigos
            rec += b"\x00" * 40                                        # corpo dos glifos (nao importa aqui)
            body += tag(75, rec)
        body += struct.pack("<H", 0)                                   # End
        return b"CFX" + bytes([8]) + struct.pack("<I", len(body)) + zlib.compress(bytes(body))

    def test_le_os_nomes_e_os_glifos(self):
        raw = self.make_gfx()
        recs = game_font.font_records(game_font.cfx_body(raw))
        self.assertEqual([r["name"] for r in recs], ["KartTitle", "KartBody"])
        self.assertEqual([r["glyphs"] for r in recs], [515, 426])
        self.assertIsNotNone(recs[0]["offsets"])
        self.assertEqual(len(recs[0]["offsets"]["offsets"]), 515)       # um offset por glifo (T-026)
        self.assertEqual(recs[0]["offsets"]["offsets"][:2], [0, 1])
        self.assertEqual(recs[0]["offsets"]["code_offset"], 40)

    def test_offsets_invalidos_viram_none(self):
        lixo = struct.pack("<HBBB", 2, 0x84, 1, 4) + b"abcd" + struct.pack("<H", 8) + b"\xff" * 20
        self.assertIsNone(game_font.offsets_of(lixo))

    def test_arquivo_estranho_nao_levanta(self):
        self.assertRaises(game_font.GfxError, game_font.cfx_body, b"nada a ver")
        tmp = Path(tempfile.mkdtemp(prefix="lbpk_t16f_"))
        try:
            jog = tmp / "jogo"
            (jog / "USRDIR" / "DATA" / "UI" / "FONTS").mkdir(parents=True)
            (jog / "USRDIR" / "DATA" / "UI" / "FONTS" / "MEGAFONT.GFX").write_bytes(b"CFX\x08" + b"\0\0\0\0")
            self.assertIsNone(game_font.load(jog))
            self.assertEqual(game_font.find(tmp), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_family_por_papel(self):
        f = game_font.GameFont([{"name": "KartTitle"}, {"name": "KartBody"}])
        self.assertEqual(f.family("titulo"), "KartTitle")
        self.assertEqual(f.family("corpo"), "KartBody")
        self.assertIsNone(f.family("nao_existe"))


class GameFontReal(unittest.TestCase):
    @unittest.skipUnless(REAL and REAL_GAME.is_dir(), "LBPK_TEST_REAL=1 e o jogo instalado")
    def test_fontes_do_jogo_do_dono(self):
        f = game_font.load(REAL_GAME)
        self.assertIsNotNone(f)
        self.assertEqual(sorted(f.names), ["KartBody", "KartHeader", "KartSubHeader", "KartTitle"])
        self.assertGreaterEqual(max(r["glyphs"] for r in f.records), 400)


class Janela(unittest.TestCase):
    """Aba Controles num Tk de verdade (pula sem display): carrega o mapa e grava o ini."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lbpk_t16w_"))
        self.old = core.USER_DIR, core.SETTINGS_FILE
        core.USER_DIR = self.tmp
        core.SETTINGS_FILE = self.tmp / "port_settings.ini"     # T-312: a aba grava no ini da raiz (o do exe)

    def tearDown(self):
        core.USER_DIR, core.SETTINGS_FILE = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_aba_controles_abre_e_grava(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        import tkinter as tk
        import launcher
        try:
            app = launcher.Launcher("Controles")
        except tk.TclError as e:
            if "display" in str(e):
                self.skipTest(str(e))
            raise
        try:
            app.withdraw()
            self.assertEqual(set(app.ctrl_cells), set(controls.DEFAULT_MAP))
            self.assertFalse(hasattr(app, "build_pad"))
            app.pad_reader = Mock()
            app.pad_reader.pressed.side_effect = [[], ["norte"], [], []]
            app.on_row_click("cross")
            app.after_cancel(app._pad_id)
            app.poll_pad()
            self.assertEqual(app.ctrl_map["cross"], "norte")
            self.assertEqual(app.ctrl_map["triangle"], "sul")
            app.set_ctrl_table("teclado")
            self.assertEqual(set(app.ctrl_cells), set(controls.KB_BUTTONS))
            app.on_row_click("cross")
            app.on_key(SimpleNamespace(keysym="Escape"))
            self.assertIsNone(app.ctrl_wait)
            self.assertFalse(app.kb_dirty)
            app.on_row_click("cross")
            app.on_key(SimpleNamespace(keysym="z"))
            self.assertTrue(app.save_all())
            self.assertEqual(controls.load_map(core.SETTINGS_FILE)["cross"], "norte")
            self.assertEqual(controls.load_keyboard(self.tmp / "keymap.ini")["cross"][0], "z")
            app.reset_controls()
            self.assertEqual(app.kb, app.kb_default)
            self.assertEqual(app.ctrl_map["cross"], "norte")
            app.set_ctrl_table("controle")
            app.reset_controls()
            self.assertEqual(app.ctrl_map, controls.DEFAULT_MAP)
        finally:
            app.destroy()


if __name__ == "__main__":
    unittest.main(verbosity=2)
