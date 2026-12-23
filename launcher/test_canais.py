"""T-391/T-392: canais Estável e Experimental no núcleo do launcher (sem Tk, sem rede, pasta temporária falsa).
Rodar: python -I launcher/test_canais.py
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402


class Canais(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="lbpk_canais_"))
        (self.root / "scripts").mkdir()
        (self.root / "scripts" / "jogar_dono.ps1").write_text("# toco\n", encoding="utf-8")
        (self.root / "build-dono").mkdir()
        (self.root / "build-dono" / core.EXE_NAME).write_bytes(b"MZ")
        (self.root / "build-dono" / "VERSAO.txt").write_text("22/12 01:31 | int39 (lbpk-int a613e2fd): x | PASS\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def exp(self, versao=True):
        d = self.root / "build-dono-exp"
        d.mkdir(exist_ok=True)
        (d / core.EXE_NAME).write_bytes(b"MZ")
        if versao:
            (d / "VERSAO.txt").write_text("22/12 05:00 | v0.1.1-exp1 int40 (T-1) | PASS\n", encoding="utf-8")

    def cmd(self, st):
        argv, _env, _cwd = core.play_command({}, st, root=self.root, base_env={})
        return argv

    def test_sem_exe_experimental_nao_ha_seletor_e_cai_na_estavel(self):
        self.assertFalse(core.exp_disponivel(self.root))
        self.assertEqual(core.canal_atual({"canal": "experimental"}, self.root), "estavel")
        self.assertNotIn("-Canal", self.cmd({"canal": "experimental"}))

    def test_padrao_estavel_e_jogar_igual_ao_de_hoje(self):
        self.exp()
        self.assertTrue(core.exp_disponivel(self.root))
        self.assertEqual(core.canal_atual({}, self.root), "estavel")
        self.assertEqual(core.canal_atual({"canal": "estavel"}, self.root), "estavel")
        self.assertNotIn("-Canal", self.cmd({}))
        self.assertNotIn("-Canal", self.cmd({"canal": "estavel"}))

    def test_experimental_passa_o_canal_ao_script(self):
        self.exp()
        argv = self.cmd({"canal": "experimental", "minutos": 30})
        self.assertEqual(argv[argv.index("-Canal") + 1], "experimental")
        self.assertEqual(argv[argv.index("-Minutos") + 1], "30")

    def test_exe_experimental_some_depois_de_escolhido(self):
        self.exp()
        shutil.rmtree(self.root / "build-dono-exp")
        self.assertEqual(core.canal_atual({"canal": "experimental"}, self.root), "estavel")
        self.assertNotIn("-Canal", self.cmd({"canal": "experimental"}))

    def test_linha_curta_da_versao_de_cada_canal(self):
        self.exp()
        est = core.version_short(core.build_version_canal("estavel", self.root))
        exp = core.version_short(core.build_version_canal("experimental", self.root))
        self.assertEqual(est, "int39")
        self.assertEqual(exp, "v0.1.1-exp1 int40")
        self.assertEqual(core.build_version_canal("experimental", self.root / "nada"), "")

    def test_textos_novos_tem_traducao(self):
        import i18n
        for s in ("Estável", "Experimental", "Versão experimental: traz a novidade logo, mas pode ter falhas. Seu save é copiado antes da primeira partida de cada versão nova."):
            self.assertTrue(not i18n.needs_translation(s) or s in i18n.EN, s)


if __name__ == "__main__":
    unittest.main()
