"""T-467: aviso de versoes diferentes, contra o PlayerConnect de verdade (so 127.0.0.x). python launcher/test_online_versao.py"""
import ast
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "net" / "server")]
import i18n  # noqa: E402
import online_versao as ov  # noqa: E402
from lbpk_server import playerconnect, versao  # noqa: E402
from lbpk_server.sessoes import Sessoes  # noqa: E402

EU = versao.do_port()


def pt(x):
    return x


class Versoes(unittest.TestCase):
    def sobe(self, host="127.0.0.2", **dele):
        srv = playerconnect.make_server(host, 0, Sessoes(), host, 1)
        srv.minha_versao = dict(EU, **dele)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def pede(self, srv, nick="amigo"):
        return ov.pergunta(srv.server_address[0], nick, porta=srv.server_address[1])

    def test_pacote_diz_a_versao(self):
        self.assertTrue(EU["versao"])
        self.assertGreaterEqual(EU["rede"], 1)

    def test_igual_nao_diz_nada(self):
        srv = self.sobe()
        self.assertEqual(ov.aviso(self.pede(srv), pt), ("", ""))
        self.assertIn("versao:igual", srv.eventos)

    def test_diferente_avisa_e_deixa(self):
        caso, txt = ov.aviso(self.pede(self.sobe(versao="0.1.1-exp99")), pt)
        self.assertEqual(caso, "diferente")
        self.assertIn("0.1.1-exp99", txt)
        self.assertIn(EU["versao"], txt)

    def test_rede_diferente_pergunta(self):
        srv = self.sobe(versao="0.2.0", rede=EU["rede"] + 1)
        self.assertEqual(ov.aviso(self.pede(srv), pt)[0], "rede")
        self.assertIn("versao:rede", srv.eventos)

    def test_servidor_antigo(self):
        with mock.patch.object(versao, "CAMINHO", "outro.json"):       # a exp9 responde 404
            self.assertEqual(self.pede(self.sobe())["estado"], "antiga")

    def test_ninguem_no_ar(self):
        t0 = time.monotonic()
        with mock.patch.object(ov, "LIMITE_S", 0.5):
            r = ov.pergunta("127.0.0.2", "a", porta=9, limite=0.5)
        self.assertEqual(r["estado"], "sem_resposta")
        self.assertTrue(ov.aviso(r, pt)[1])
        self.assertLess(time.monotonic() - t0, 3)

    def test_lista_so_para_quem_hospeda(self):
        srv = self.sobe("127.0.0.1")
        srv.versoes["26.1.2.3"] = {"nick": "ana", "versao": "0.1.1-exp99", "rede": EU["rede"]}
        txt = ov.avisos_de_quem_hospeda(self.pede(srv), pt)
        self.assertEqual(len(txt), 1)
        self.assertIn("ana", txt[0])
        with mock.patch.object(playerconnect._Handler, "_deste_pc", lambda self: False):
            self.assertEqual(self.pede(srv)["amigos"], [])

    def test_texto_hostil_nao_passa(self):
        for ruim in ("1.0\nx", "<b>", "a" * 40, "%s", None, "1.0 2"):
            self.assertEqual(versao.limpa(ruim), "")
        self.assertEqual((versao.inteiro("-1"), versao.inteiro("x"), versao.inteiro("99999")), (0, 0, 0))
        self.assertEqual(versao.nick("a b"), "")

    def test_so_pergunta_a_quem_deve(self):
        v = {("online", "hospedar"): "nao", ("online", "servidor"): " 26.1.2.3 "}
        self.assertEqual(ov.endereco(v), "26.1.2.3")
        self.assertEqual(ov.endereco(v | {("online", "hospedar"): "sim"}), "")
        self.assertEqual(ov.endereco({("online", "servidor"): "8.8.8.8"}), "")
        self.assertEqual(ov.pergunta("8.8.8.8")["estado"], "sem_regra")

    def test_ingles_completo(self):
        for arq in ("online_versao.py", "launcher.py"):
            for n in ast.walk(ast.parse((HERE / arq).read_text(encoding="utf-8"))):
                if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "t" and n.args and isinstance(n.args[0], ast.Constant):
                    s = n.args[0].value
                    self.assertTrue(not i18n.needs_translation(s) or s in i18n.EN, s)
        for pt_txt, en in i18n.EN.items():
            if "{dele}" in pt_txt:
                self.assertTrue("{dele}" in en and "{minha}" in en, en)

    def test_botao_jogar(self):
        """Rede diferente: 'nao' nao abre o jogo, 'sim' abre; versao so diferente abre sem perguntar."""
        import launcher
        base = {"minha": EU, "dele": {"versao": "0.2.0", "rede": 9}, "estado": "ok"}
        for caso, resposta, perguntas, abre in (("rede", False, 1, 0), ("rede", True, 1, 1), ("diferente", None, 0, 1), ("igual", None, 0, 1)):
            me = SimpleNamespace(proc=1, _room=None, vals={("online", "nick"): "Ana"}, play_msg=mock.Mock(), _open_game=mock.Mock())
            with mock.patch.object(launcher.messagebox, "askyesno", return_value=resposta) as ask:
                launcher.Launcher._play_checked(me, ("argv", {}, "."), dict(base, caso=caso))
            self.assertEqual((ask.call_count, me._open_game.call_count, me.proc), (perguntas, abre, None), caso)


if __name__ == "__main__":
    unittest.main()
