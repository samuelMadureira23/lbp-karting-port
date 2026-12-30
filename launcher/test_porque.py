"""T-537: por que o amigo nao aparece, contra o PlayerConnect de verdade (so 127.0.0.x). python launcher/test_porque.py"""
import re
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import json
import urllib.request
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "net" / "server")]
import i18n  # noqa: E402
import launcher  # noqa: E402
import online_versao as ov  # noqa: E402
import porque as P  # noqa: E402
import salas  # noqa: E402
import salas_ui  # noqa: E402
from lbpk_server import playerconnect  # noqa: E402
from lbpk_server.sessoes import Sessoes  # noqa: E402

PY = r"C:\Py\python.exe"
R = "v2.31|Action={a}|Active={v}|Dir=In|{p}{f}App=" + PY + "|Name=python.exe|"


def pt(x):
    return x


def regra(a="Allow", v="TRUE", p="Protocol=6|", f="Profile=Public|"):
    return R.format(a=a, v=v, p=p, f=f)


class Registro(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.f = Path(d.name) / "last_run.log"

    def test_le_aos_poucos_e_a_linha_cortada(self):
        self.f.write_bytes(b"outra\n[pod-junto] PORT_POD_JUNTO=entrar (dono x): armado\n[pod-junto] esta")
        j = P.Jogo(self.f)
        self.assertEqual((j.le().no_pod, j.juntos), (False, False))
        with open(self.f, "ab") as f:
            f.write(b"do do pod: sozinho (vtable 0127F418)\n")
        self.assertEqual((j.le().no_pod, j.juntos), (True, False))
        with open(self.f, "ab") as f:
            f.write(b"[pod-junto] entrou no pod do outro (11.2 s)\n")
        self.assertTrue(j.le().juntos)

    def test_sem_arquivo(self):
        self.assertFalse(P.Jogo(self.f).le().no_pod)


class Muro(unittest.TestCase):
    def test_casos(self):
        udp = regra(p="Protocol=17|")
        for regras, quer in (([regra(), udp], "libera"), ([regra(p="")], "libera"), ([regra()], "sem_regra"), ([], "sem_regra"),
                             ([regra(), udp, regra("Block")], "bloqueia"), ([regra("Block", "FALSE"), regra(), udp], "libera"),
                             ([regra(f="Profile=Private|"), udp], "sem_regra"), ([regra(f=""), udp], "libera"),
                             ([regra(f="Profile=Private|Profile=Public|"), udp], "libera")):
            self.assertEqual(P.firewall(PY, (regras, True)), quer, regras)
        self.assertEqual(P.firewall(PY, ([regra("Block")], False)), "")            # firewall desligado: nada a dizer
        self.assertEqual(P.firewall(r"C:\outro\python.exe", ([regra("Block")], True)), "sem_regra")

    def test_so_leitura(self):
        fonte = (HERE / "porque.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"SetValue|CreateKey|DeleteKey|DeleteValue|KEY_WRITE|KEY_ALL|netsh|subprocess", fonte))
        self.assertIn(P.firewall(), ("", "libera", "bloqueia", "sem_regra"))         # le o deste PC sem cair


class Motivos(unittest.TestCase):
    def setUp(self):
        self.srv = playerconnect.make_server("127.0.0.1", 0, Sessoes(), "127.0.0.1", 1)
        self.srv.sala = {"nome": "dono", "modo": "pod"}
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.jogo = P.Jogo("nao-existe")
        self.jogo.no_pod = True

    def pede(self):
        return ov.pergunta("127.0.0.1", "", porta=self.srv.server_address[1])

    def cria(self, s=300, fw="libera"):
        return P.quem_cria(self.jogo, self.pede(), fw, s, pt)

    def passo(self, passo, ha):
        self.srv.passos.marca("127.0.0.9", passo, "amigo")
        p, _t, n = self.srv.passos._d["127.0.0.9"]
        self.srv.passos._d["127.0.0.9"] = (p, time.monotonic() - ha, n)

    def test_quem_cria_sozinho(self):
        self.assertEqual(self.cria(10), [])
        self.assertEqual(self.cria(), [P.NINGUEM])
        self.assertEqual(self.cria(fw="bloqueia"), [P.FW_BLOQUEIA])
        self.assertEqual(self.cria(fw="sem_regra"), [P.FW_SEM_REGRA])

    def test_quem_cria_ve_cada_passo_do_amigo(self):
        for passo, cedo, tarde, txt in (("launcher", 5, 90, P.AMIGO_SEM_JOGO), ("jogo", 60, 200, P.AMIGO_NO_TUTORIAL), ("entrando", 5, 30, P.AMIGO_PORTA)):
            self.passo(passo, cedo)
            self.assertEqual(self.cria(), [], passo)
            self.passo(passo, tarde)
            self.assertEqual(self.cria(), [txt.format(nome="amigo")], passo)
        self.passo("pod", 0)
        self.assertEqual(self.cria(), [P.AMIGO_AQUI.format(nome="amigo")])

    def test_a_pergunta_do_launcher_nao_volta_o_passo(self):
        self.passo("jogo", 200)
        self.srv.passos.marca("127.0.0.9", "launcher", "amigo")
        self.assertEqual(self.srv.passos.de("127.0.0.9")["passo"], "jogo")

    def test_quem_cria_fora_do_pod_ou_sem_servidor(self):
        self.jogo.no_pod = False
        self.assertEqual((self.cria(100), self.cria(200)), ([], [P.EU_FORA_DO_POD]))
        self.assertEqual(P.quem_cria(self.jogo, {"estado": "sem_resposta"}, "", 60, pt), [P.SEM_SERVIDOR])

    def test_quem_entra(self):
        entra = lambda r, s=60: P.quem_entra(self.jogo, r, s, pt)
        r = self.pede()
        self.assertIs(r["sala"]["pod"], False)
        self.assertEqual(entra(r), [P.ELE_FORA_DO_POD])
        self.srv.passos.pod_aberto = lambda: True
        r = self.pede()
        self.assertEqual(entra(r), [])
        self.assertEqual(entra(dict(r, voce={"passo": "entrando", "ha": 40})), [P.EU_PORTA])
        self.assertEqual(entra({"estado": "sem_resposta"}), [P.SEM_RESPOSTA])
        self.assertEqual(entra({"estado": "ok", "sala": {"nome": "dono", "modo": "pod"}, "voce": {}}), [])      # servidor de antes: nao inventa motivo
        self.jogo.no_pod = False
        self.assertEqual((entra(r), entra(r, 200)), ([], [P.EU_FORA_DO_POD]))
        self.jogo.juntos = True
        self.assertEqual(entra(r), [P.JUNTOS])

    def test_o_amigo_so_ve_o_proprio_passo(self):
        self.passo("jogo", 1)
        with unittest.mock.patch.object(playerconnect._Handler, "_deste_pc", lambda s: False):
            d = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}/port/versao.json?versao=1&rede=1&nick=b", timeout=3).read())
        self.assertNotIn("amigos", d)
        self.assertEqual(d["voce"]["passo"], "launcher")


class NoLauncher(unittest.TestCase):
    """As duas chamadas do launcher e a lista vazia, sem janela."""
    def me(self, jogo, room, **k):
        ditos = []
        m = SimpleNamespace(_room=room, _jogo=jogo, _fw="bloqueia", _aberto=time.monotonic() - 300, vals={salas.K_NICK: "bia"}, ditos=ditos,
                            ui=lambda f: f(), play_msg=SimpleNamespace(configure=lambda text: ditos.append(text)), **k)
        jogo.no_pod = True
        return m

    def test_quem_cria_e_quem_entra(self):
        resp = {"estado": "ok", "minha": {"versao": "1", "rede": 1}, "amigos": [], "sala": {"nome": "ana", "modo": "pod", "pod": False}, "voce": {}}
        with unittest.mock.patch.object(ov, "pergunta", lambda *a, **k: resp), unittest.mock.patch.object(launcher, "t", pt):
            a = self.me(P.Jogo("nao-existe"), ("criar", "26.1.1.1", {"pod": True}))
            launcher.Launcher._friends_versions(a)
            self.assertEqual(a.ditos, [P.FW_BLOQUEIA])
            q = self.me(P.Jogo("nao-existe"), ("criar", "26.1.1.1", {}))              # Quick Play: nada de pod
            launcher.Launcher._friends_versions(q)
            self.assertEqual(q.ditos, [])
            b = self.me(P.Jogo("nao-existe"), ("entrar", "26.1.1.1", {"dono": "ana"}))
            launcher.Launcher._why_not_joined(b)
            self.assertEqual(b.ditos, [P.ELE_FORA_DO_POD])

    def test_lista_vazia_pergunta_ao_ultimo_amigo(self):
        for estado, txt in (("sem_resposta", salas_ui.ULTIMO_MUDO), ("ok", salas_ui.ULTIMO_SEM_SALA), ("antiga", salas_ui.ULTIMO_ANTIGO)):
            j = SimpleNamespace(app=SimpleNamespace(st={salas.ULTIMO: "26.1.1.1"}), _sondando=False, ip_sala="26.9.9.9", ultimo="", vistas=[], voltas=10,
                                busca=SimpleNamespace(erro=""))
            j.sonda = lambda j=j: salas_ui.JanelaOnline.sonda(j)
            with unittest.mock.patch.object(ov, "pergunta", lambda *a, **k: {"estado": estado}):
                salas_ui.JanelaOnline.frase(j)
                fim = time.monotonic() + 3
                while not j.ultimo and time.monotonic() < fim:
                    time.sleep(0.01)
            self.assertEqual(salas_ui.JanelaOnline.frase(j), txt)
        j.app.st, j.ultimo = {}, ""                                       # nunca entrou em sala nenhuma: o texto de sempre
        self.assertEqual(salas_ui.JanelaOnline.frase(j), salas_ui.NENHUMA)


class Textos(unittest.TestCase):
    def test_em_ingles_com_os_mesmos_campos(self):
        campos = lambda x: re.findall(r"\{\w+\}", x)
        for x in P.TEXTOS:
            self.assertIn(x, i18n.EN)
            self.assertEqual(campos(x), campos(i18n.EN[x]))


if __name__ == "__main__":
    unittest.main()
