"""T-421 no PREPARAR: o shc_pack.bin de quem baixa. Com LBPK_EXE_PACK=<LBPKarting.exe> confere também com o exe de verdade."""
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402
import shader_cache  # noqa: E402
import shader_pack as sp  # noqa: E402

LIGADA = {"RSX_SHC_PACK": "1"}
EXE_REAL = os.environ.get("LBPK_EXE_PACK", "")


def refaz_hash(b):
    b = bytearray(b)
    b[120:128] = struct.pack("<Q", sp._hash(b[:120]))
    return bytes(b)


class Pacote(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.exe = Path(self.d.name).resolve() / "build" / "LBPKarting.exe"
        self.exe.parent.mkdir()
        self.exe.write_bytes(b"MZ --pack-shaders")
        self.arq = sp.caminho(self.exe)
        self.ditos, self.rodou = [], []
        p = patch.object(shader_cache, "PASTA_DADOS", Path(self.d.name) / "sem_dados")      # a lista que vem no pacote não entra nestes testes
        p.start()
        self.addCleanup(p.stop)

    def gerador(self, code=0, grava=None):
        def rodar(cmd, **k):
            self.rodou.append((cmd, k["env"]))
            if code == 0:
                self.arq.write_bytes(grava or sp.vazio())
            return subprocess.CompletedProcess(cmd, code, b"[shc] dito")
        return rodar

    def garante(self, env=LIGADA, **k):
        return sp.garante(self.exe, env, self.ditos.append, k.get("rodar") or self.gerador(), logs=self.d.name)

    def solto(self):
        self.arq.parent.mkdir(exist_ok=True)
        (self.arq.parent / "0011223344556677.dxbc").write_bytes(b"x")

    def test_cache_vazio_ganha_arquivo_valido(self):
        self.assertEqual(self.garante(), "vazio")
        self.assertEqual(self.arq.stat().st_size, 128)
        self.assertEqual(sp.confere(self.arq), (None, 0))
        self.assertEqual(self.rodou, [])                               # o gerador não faz arquivo vazio: não adianta chamar
        antes = self.arq.read_bytes()
        self.assertEqual(self.garante(), "bom")
        self.assertEqual(self.arq.read_bytes(), antes)                 # um PREPARAR repetido não apaga o que o jogo pôs

    def test_acrescimos_do_jogo_ficam(self):
        self.garante()
        with open(self.arq, "ab") as f:
            f.write(b"r" * 5000)
        self.solto()
        self.assertEqual((self.garante(), self.rodou), ("bom", []))
        with patch.object(sp, "LIMITE_CAUDA", 4999):                   # muita sobra: o gerador compacta
            self.assertEqual(self.garante(), "gerado")
            with open(self.arq, "ab") as f:
                f.write(b"r" * 5000)
            self.assertEqual(self.garante(rodar=self.gerador(code=1)), "bom")   # não conseguiu (jogo aberto): o antigo vale
        self.assertEqual(self.arq.stat().st_size, 5128)

    def test_soltos_viram_pacote_pelo_exe(self):
        self.solto()
        self.assertEqual(self.garante(), "gerado")
        cmd, env = self.rodou[0]
        self.assertEqual(cmd, [str(self.exe), "--pack-shaders"])
        self.assertEqual(env["RSX_SHADER_CACHE_DIR"], str(self.arq.parent))

    def test_ruim_e_refeito_ou_sai(self):
        bom = sp.vazio(7)
        outra = refaz_hash(bom[:8] + struct.pack("<I", 2) + bom[12:])
        for ruim, porque in ((b"", "cortado"), (bom[:60], "cortado"), (outra, "de outra versão"), (b"Z" * 128, "não é um pacote de shaders"),
                             (bom[:20] + b"\x01" + bom[21:], "cabeçalho não confere")):
            with self.subTest(porque=porque, n=len(ruim)):
                self.arq.parent.mkdir(exist_ok=True)
                self.arq.write_bytes(ruim)
                self.assertEqual(sp.confere(self.arq)[0], porque)
                self.assertEqual(self.garante(), "vazio")
                self.assertIsNone(sp.confere(self.arq)[0])

    def test_falha_nunca_barra(self):
        self.solto()
        (self.arq.parent / "shc_pack.bin.123.tmp").write_bytes(b"x")
        self.assertEqual(self.garante(rodar=self.gerador(code=1)), "sem")
        self.assertFalse(self.arq.exists())
        self.assertEqual(list(self.arq.parent.glob("*.tmp")), [])
        self.assertIn("arquivos soltos", self.ditos[-1])
        self.assertIn("código 1\n[shc] dito", (Path(self.d.name) / "shaders_pack.log").read_text(encoding="utf-8"))

        def demora(cmd, **k):
            raise subprocess.TimeoutExpired(cmd, 1)

        def quebra(cmd, **k):
            raise OSError("negado")
        self.assertEqual(self.garante(rodar=demora), "sem")
        self.assertEqual(self.garante(rodar=quebra), "sem")
        self.assertEqual(self.garante(rodar=self.gerador(grava=b"lixo")), "sem")   # saiu com 0 e o arquivo não presta

    def test_so_quando_a_chave_esta_ligada(self):
        self.assertEqual(self.garante(env={}), "desligado")
        self.assertEqual(self.garante(env={"RSX_SHC_PACK": "0"}), "desligado")
        self.assertEqual(self.garante(env=dict(LIGADA, RSX_SHADER_CACHE="0")), "desligado")
        self.exe.write_bytes(b"MZ velho")                              # exe da exp4 ou mais antigo
        self.assertEqual(self.garante(), "desligado")
        sam = self.exe.parent.parent / "build-dono-exp" / "LBPKarting.exe"
        sam.parent.mkdir()
        sam.write_bytes(b"MZ --pack-shaders")
        self.assertEqual(sp.garante(sam, LIGADA, self.ditos.append), "desligado")
        self.assertFalse(self.arq.parent.exists())
        self.assertFalse(sp.caminho(sam).exists())

    def test_o_preparar_chama_no_fim(self):
        """Sem a tabela o preparo sai como 'skip'; o arquivo único tem de sair assim mesmo."""
        jogo = Path(self.d.name) / "jogo"
        (jogo / "USRDIR" / "DATA" / "SHADERS").mkdir(parents=True)
        (jogo / "USRDIR" / "DATA" / "SHADERS" / "A.CGV").write_bytes(b"a")
        elf = Path(self.d.name) / "e.elf"
        elf.write_bytes(b"e")
        self.exe.write_bytes(b"MZ --precompile-shaders --pack-shaders")
        passos = []
        with patch.object(core, "exe_path", lambda *a: self.exe), patch.object(core, "shader_env", lambda st: dict(LIGADA)), \
                patch.object(shader_cache, "precompile", lambda *a, **k: 3), patch.object(core, "logs_dir", lambda: Path(self.d.name)):
            core._shaders_step({"game_dir": str(jogo), "elf": str(elf)}, self.ditos.append, None, lambda *a: passos.append(a))
        self.assertEqual(passos, [("shaders", "skip")])
        self.assertIsNone(sp.confere(self.arq)[0])

    @unittest.skipUnless(EXE_REAL, "LBPK_EXE_PACK não dado")
    def test_exe_de_verdade(self):
        """O exe aceita o arquivo vazio, e com arquivo ausente, de outra versão ou cortado segue pelos soltos, sem erro."""
        pasta = self.arq.parent

        def abre():
            r = subprocess.run([EXE_REAL, "--pack-shaders", "verify"], env=dict(os.environ, RSX_SHADER_CACHE_DIR=str(pasta)),
                               cwd=self.d.name, capture_output=True, text=True, errors="replace", timeout=60, **shader_cache.HIDDEN_CMD)
            return r.stdout + r.stderr
        self.assertEqual(self.garante(), "vazio")
        self.assertIn("0 entries, 0 blobs", abre())
        bom = self.arq.read_bytes()
        for ruim, porque in ((refaz_hash(bom[:8] + struct.pack("<I", 2) + bom[12:]), "another format version"), (bom[:64], "truncated"),
                             (None, "not there")):
            self.arq.unlink()
            if ruim:
                self.arq.write_bytes(ruim)
            t = abre()
            self.assertIn(porque, t)
            self.assertIn("loose files, as before", t)


class Textos(unittest.TestCase):
    def test_ingles(self):
        import i18n
        import re
        fonte = Path(sp.__file__).read_text(encoding="utf-8")
        for s in re.findall(r'"(Shaders: [^"]+)"', fonte):
            self.assertIn(s, i18n.EN)


if __name__ == "__main__":
    unittest.main()
