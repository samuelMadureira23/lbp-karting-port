"""T-522: salas do online, com o anuncio de verdade, so em 127.0.0.x. python launcher/test_salas.py"""
import os
import socket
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
import salas  # noqa: E402
import salas_ui  # noqa: E402
from lbpk_server import anuncio, simserver  # noqa: E402
from nucleo import lan_rooms  # noqa: E402

PORT = {"versao": "0.1.1-exp15", "rede": 1}


def espera(f, s=3.0):
    fim = time.monotonic() + s
    while time.monotonic() < fim:
        v = f()
        if v:
            return v
        time.sleep(0.02)
    return f()


class Rede(unittest.TestCase):
    def anuncia(self, ip="127.0.0.2", nome="Anfitriao", lota=lambda: (1, "aberta"), porta=0, port=PORT):
        a = anuncio.Anuncio(ip, nome, lota, porta, port).inicia()
        self.addCleanup(a.para)
        return a

    def busca(self, porta, alvos=("127.0.0.2",), **k):
        b = salas.Busca(ips=["127.0.0.1"], alvos=alvos, porta=porta, **k).start()
        self.addCleanup(b.stop)
        return b

    def test_acha_a_sala_e_ela_some_quando_fecha(self):
        a = self.anuncia()
        b = self.busca(a.porta)
        s = espera(b.salas)[0]
        self.assertEqual((s["nome"], s["jogadores"], s["maximo"], s["versao"], s["estado"], s["ip"]),
                         ("Anfitriao", 1, 8, "0.1.1-exp15", "aberta", "127.0.0.2"))
        a.para()
        with mock.patch.object(salas, "VALIDADE_S", 0.3):
            self.assertEqual(espera(lambda: not b.salas()), True)

    def test_largou_e_lotacao_mudam_na_lista(self):
        agora = [1, "aberta"]
        a = self.anuncia(lota=lambda: tuple(agora))
        b = self.busca(a.porta)
        self.assertTrue(espera(b.salas))
        agora[:] = 2, "corrida"
        s = espera(lambda: [x for x in b.salas() if x["estado"] == "corrida"])[0]
        self.assertEqual((s["jogadores"], salas.situacao(s, PORT)), (2, ("Já largou", False)))

    def test_duas_salas_e_a_deste_pc_fora_da_lista(self):
        a = self.anuncia()
        self.anuncia("127.0.0.3", "Outro", porta=a.porta)
        self.anuncia("127.0.0.1", "Eu", porta=a.porta)
        b = self.busca(a.porta, ("127.0.0.1", "127.0.0.2", "127.0.0.3"))
        self.assertTrue(espera(lambda: len(b.salas()) == 2))
        time.sleep(0.2)
        self.assertEqual([s["nome"] for s in b.salas()], ["Anfitriao", "Outro"])

    def test_nao_responde_ao_lbp_nem_o_lbp_a_nos(self):
        a = self.anuncia()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(("127.0.0.1", 0))
            s.settimeout(0.4)
            for pkt in (lan_rooms.KNOCK, b"", b"LBPK?SALA1", anuncio.BUSCA + b"12345678x"):
                s.sendto(pkt, ("127.0.0.2", a.porta))
            self.assertRaises(socket.timeout, s.recvfrom, 2048)
            s.sendto(anuncio.BUSCA + b"12345678", ("127.0.0.2", a.porta))
            self.assertTrue(s.recvfrom(2048)[0].startswith(anuncio.RESPOSTA + b"12345678"))
        self.assertNotEqual(anuncio.PORTA, lan_rooms.BEACON_PORT)
        self.assertIsNone(anuncio.le_resposta(lan_rooms.make_beacon("Sackboy"), bytes(8)))
        self.assertIsNone(lan_rooms.parse_beacon(anuncio.monta_resposta(bytes(8), a.sala())))

    def test_a_porta_do_lbp_fica_livre(self):
        """Com a busca do Karting ligada, a UDP 4660 continua livre para o LBP."""
        b = self.busca(anuncio.PORTA)
        espera(lambda: b._socks)
        self.assertNotIn(lan_rooms.BEACON_PORT, [s.getsockname()[1] for s in b._socks.values()])

    def test_resposta_ruim_e_recusada(self):
        boa = {"id": "0" * 16, "nome": "Ana", "jogadores": 1, "maximo": 8, "versao": "1", "rede": 1, "estado": "aberta"}
        z = bytes(8)
        self.assertEqual(anuncio.le_resposta(anuncio.monta_resposta(z, boa), z)["nome"], "Ana")
        self.assertIsNone(anuncio.le_resposta(anuncio.monta_resposta(z, boa), b"x" * 8))
        for k, v in (("nome", "<b>oi</b>"), ("nome", ""), ("nome", None), ("jogadores", 9), ("jogadores", -1), ("maximo", 99),
                     ("jogadores", "a"), ("jogadores", 1e999), ("estado", "x"), ("estado", []), ("id", "zz")):
            self.assertIsNone(anuncio.le_resposta(anuncio.monta_resposta(z, dict(boa, **{k: v})), z), (k, v))
        for corpo in (b"", b"[]", b"{", b"null", b"\xff", b"[" * 400):
            self.assertIsNone(anuncio.le_resposta(anuncio.RESPOSTA + z + corpo, z))

    def test_so_no_radmin(self):
        for ip in ("0.0.0.0", "8.8.8.8", "192.168.0.5", "10.0.0.2", "169.254.1.1", "x", "::1"):
            self.assertRaises(ValueError, anuncio.Anuncio, ip, "Ana", lambda: (0, "menu"))
        for ip in ("127.0.0.1", "26.1.2.3"):
            self.assertTrue(anuncio.da_rede(ip), ip)

    def test_porta_ocupada_nao_derruba_a_partida(self):
        a = self.anuncia()
        with mock.patch.object(anuncio, "PORTA", a.porta), mock.patch.dict(os.environ, LBPK_SALA_NOME="Ana"), \
                mock.patch.object(anuncio.Anuncio.__init__, "__defaults__", (a.porta, None, "quick")):
            self.assertIsNone(anuncio.do_ambiente("127.0.0.2", SimpleNamespace(salas={}), threading.Lock()))
        with mock.patch.dict(os.environ):
            os.environ.pop("LBPK_SALA_NOME", None)
            self.assertIsNone(anuncio.do_ambiente("127.0.0.2", None, None))

    def test_estado_da_partida(self):
        sim, trava = simserver.SimServer(), threading.Lock()
        self.assertEqual(anuncio.lotacao(sim, trava), (0, "menu"))
        s = sim.salas["a"] = simserver.Sala("a", "competitive")
        self.assertEqual(anuncio.lotacao(sim, trava), (0, "menu"))
        s.membros = [1, 2]
        self.assertEqual(anuncio.lotacao(sim, trava), (2, "aberta"))
        s.estado = simserver.RACE_IN_PROGRESS
        self.assertEqual(anuncio.lotacao(sim, trava), (2, "corrida"))
        s.estado = simserver.WAITING_MIN
        self.assertEqual(anuncio.lotacao(sim, trava), (2, "aberta"))

    def test_estado_da_sala_de_pod(self):
        """O grupo no pod = aberta; fora do pod ele esta correndo, mesmo antes da largada."""
        sim, trava = simserver.SimServer(), threading.Lock()
        self.assertEqual(anuncio.lotacao(sim, trava, "pod"), (0, "menu"))
        pod = sim.salas["lbpk_Ana"] = simserver.Sala("lbpk_Ana", "pod")
        pod.membros = [1]
        self.assertEqual(anuncio.lotacao(sim, trava, "pod"), (1, "aberta"))
        sim.salas["a"] = simserver.Sala("a", "competitive")
        pod.membros, sim.salas["a"].membros = [], [1, 2]
        self.assertEqual(anuncio.lotacao(sim, trava, "pod"), (2, "corrida"))

    def test_o_anuncio_diz_que_e_pod(self):
        z = bytes(8)
        a = anuncio.Anuncio("127.0.0.2", "Ana", lambda: (1, "aberta"), 0, PORT, "pod")
        s = anuncio.le_resposta(anuncio.monta_resposta(z, a.sala()), z)
        self.assertEqual((s["modo"], s["maximo"]), ("pod", 4))
        self.assertEqual((salas.situacao(s, PORT), salas.situacao(s, PORT, pod=False)), (("Aberta", True), ("Seu jogo é antigo", False)))
        antigo = {k: v for k, v in a.sala().items() if k != "modo"}                # a exp15 e as anteriores nao mandam o modo
        for sala, modo in ((antigo, "quick"), (dict(antigo, modo=["x"]), "quick")):
            self.assertEqual(anuncio.le_resposta(anuncio.monta_resposta(z, sala), z)["modo"], modo)
        with mock.patch.dict(os.environ, LBPK_SALA_NOME="Ana", LBPK_SALA_MODO="pod"):
            self.assertEqual(anuncio.sala_do_ambiente(), {"nome": "Ana", "modo": "pod"})
        self.assertEqual(anuncio.sala_do_ambiente(), {})


class Ini(unittest.TestCase):
    def test_o_jogar_do_menu_desfaz_a_sala(self):
        vals = {salas.K_IP: "26.9.9.9", salas.K_HOST: "nao"}
        st = {}
        vals.update(salas.entrar(vals, st, " 26.1.2.3 "))
        self.assertEqual((vals[salas.K_IP], vals[salas.K_HOST]), ("26.1.2.3", "nao"))
        copia = dict(st)                                     # o launcher so grava se o estado mudou
        vals.update(salas.criar(vals, st))
        self.assertNotEqual(copia, st)
        self.assertEqual(vals[salas.K_HOST], "sim")
        vals.update(salas.desfazer(vals, st))
        self.assertEqual((vals, st), ({salas.K_IP: "26.9.9.9", salas.K_HOST: "nao"}, {salas.ULTIMO: "26.1.2.3"}))
        self.assertEqual(salas.desfazer(vals, st), {})

    def test_mudanca_a_mao_depois_da_sala_vale(self):
        vals, st = {salas.K_IP: "", salas.K_HOST: "nao"}, {}
        vals.update(salas.criar(vals, st))
        vals[salas.K_IP] = "192.168.0.7"
        self.assertEqual(salas.desfazer(vals, st), {})

    def test_ip_de_fora_e_recusado(self):
        self.assertRaises(ValueError, salas.entrar, {}, {}, "8.8.8.8")

    def test_onde_hospedar(self):
        self.assertEqual(salas.redes(["127.0.0.1", "192.168.0.5", "26.1.2.3", "8.8.8.8"]), ["26.1.2.3"])
        self.assertEqual(salas.redes(["127.0.0.1", "192.168.0.5"]), [])

    def test_apelido(self):
        for n, ok in (("Ana", True), ("a_1", True), ("ab", False), ("1ab", False), ("x" * 17, False), ("", False), ("Zé3", False)):
            self.assertEqual(salas.nick_ok(n), ok, n)
        self.assertTrue(salas.nick_ok(salas.nick_sugerido()))

    def test_pistas_sao_as_do_servidor(self):
        from lbpk_server import cpu, simserver
        self.assertEqual({p[0] for p in salas.PISTAS}, set(simserver.PISTAS_VOTAVEIS))
        self.assertEqual({n[1] for n in salas.NIVEIS}, set(cpu.PERFIS))
        self.assertIn(("Sugar Rush", 582), salas.pistas({}))
        self.assertIn(("Barato do açúcar", 582), salas.pistas({("idioma", "jogo"): "Português (Brasil)"}))
        self.assertEqual(len(dict(salas.pistas({}))), 22)

    def test_textos_em_ingles(self):
        self.assertEqual([x for x in salas_ui.TEXTOS if x not in i18n.EN], [])
        situacoes = {salas.situacao(dict(estado=e, jogadores=j, maximo=8, rede=r), {"rede": 1})[0]
                     for e in anuncio.ESTADOS for j in (1, 8) for r in (1, 2)}
        situacoes.add(salas.situacao(dict(estado="aberta", jogadores=1, maximo=4, rede=1, modo="pod"), {"rede": 1}, pod=False)[0])
        situacoes.add(salas.situacao(dict(estado="aberta", jogadores=1, maximo=4, rede=1, modo="pod"), {"rede": 1}, False, True)[0])
        self.assertEqual(situacoes, set(salas_ui.SITUACOES))


class Launcher(unittest.TestCase):
    def test_criar_leva_o_anuncio_e_jogar_nao(self):
        import launcher
        so = {"LBPK_NUM_CPU": "3", "LBPK_PISTA": "510", "LBPK_CPU_NIVEL": "MAX"}
        for room, nome, extra in ((("criar", "26.1.2.3", {}), "Ana", {}), (("criar", "26.1.2.3", {"cpus": 6}), "Ana", {"LBPK_NUM_CPU": "6"}),
                                  (("criar", "26.1.2.3", {"cpus": 3, "pista": 510, "nivel": "MAX"}), "Ana", so),
                                  (("entrar", "26.1.2.3", {}), None, {}), (None, None, {})):
            env, aberto = {}, []
            me = SimpleNamespace(proc=None, busy=False, dirty=False, st={}, vals={salas.K_NICK: "Ana"},
                                 _room_settings=lambda r: True, _open_game=lambda cmd: aberto.append(cmd))
            with mock.patch.object(launcher.core, "play_command", return_value=([], env, "")), \
                    mock.patch.object(launcher.online_versao, "endereco", return_value=""):
                launcher.Launcher.play_solo(me, room)
            self.assertEqual((env.get("LBPK_SALA_NOME"), len(aberto), me._room), (nome, 1, room))
            self.assertEqual({k: env[k] for k in so if k in env}, extra)      # T-528: o que nao foi escolhido nao vai
            if nome:          # o servidor da sala roda com o Python deste launcher, mesmo fora do PATH
                self.assertEqual(env["PATH"].split(";")[0], str(Path(sys.executable).parent))

    def test_jogar_juntos_no_pod(self):
        """Quem cria abre o proprio pod; quem entra leva o nome do anfitriao, da lista ou (pelo IP) da resposta do servidor."""
        import launcher
        pod, quick = {"nome": "Ana", "modo": "pod"}, {"nome": "Ana", "modo": "quick"}
        for room, sala, tem, chave, abre in (
                (("criar", "26.1.2.3", {"pod": True}), None, True, "criar:Bia", 1),
                (("entrar", "26.1.2.3", {"dono": "Ana"}), pod, True, "entrar:Ana", 1),
                (("entrar", "26.1.2.3", {}), pod, True, "entrar:Ana", 1),
                (("entrar", "26.1.2.3", {}), pod, False, None, 0),           # o exe nao tem o gancho: avisa e nao abre
                (("entrar", "26.1.2.3", {}), quick, True, None, 1),
                (("entrar", "26.1.2.3", {"quick": True}), quick, True, None, 1), (None, pod, True, None, 1)):
            env, aberto, dito = {}, [], []
            me = SimpleNamespace(proc=None, busy=False, dirty=False, st={}, vals={salas.K_NICK: "Bia"}, _room_settings=lambda r: True,
                                 _open_game=lambda cmd, note="": aberto.append(cmd), bg=lambda f: f(), ui=lambda f, *a: f(*a),
                                 play_msg=SimpleNamespace(configure=lambda text: dito.append(text)))
            me._play_checked = lambda cmd, r, me=me: launcher.Launcher._play_checked(me, cmd, r)
            resp = {"estado": "ok", "caso": "igual", "minha": PORT, "dele": PORT, "amigos": [], "sala": sala}
            with mock.patch.object(launcher.core, "play_command", return_value=([], env, "")), \
                    mock.patch.object(salas, "tem_pod", return_value=tem), \
                    mock.patch.object(launcher.online_versao, "pergunta", return_value=resp), \
                    mock.patch.object(launcher.online_versao, "endereco", return_value="26.1.2.3" if sala else ""):
                launcher.Launcher.play_solo(me, room)
            self.assertEqual((env.get(salas.CHAVE_POD), len(aberto)), (chave, abre), room)
            self.assertEqual(env.get("LBPK_SALA_MODO"), "pod" if room and room[0] == "criar" else None)
            if not abre:
                self.assertEqual(dito[-1], launcher.t(salas_ui.SEM_POD))
            elif room and room[0] == "entrar":
                self.assertEqual(salas_ui.no_jogo(me._room), salas_ui.NO_POD_ENTRAR if chave else salas_ui.NO_JOGO)

    def test_copia_do_save(self):
        """Copia antes do ONLINE: guarda as ultimas, nao repete a igual, nao mexe no save nem no que nao e copia."""
        import tempfile
        with tempfile.TemporaryDirectory() as d, mock.patch.object(salas.core, "USER_DIR", Path(d)), \
                mock.patch.object(salas.core, "play_mode", return_value="direto"):
            self.assertIsNone(salas.guarda_save())
            arq = Path(d) / "gamedata/dev_hdd0/home/00000001/savedata/NPUA80848/UP-SAVE"
            arq.parent.mkdir(parents=True)
            onde = Path(d) / "backups/online"
            (onde / "minhas").mkdir(parents=True)
            for i in range(7):
                arq.write_bytes(bytes([i]))
                for _ in range(2):                              # sem mudanca, a segunda nao cria outra
                    with mock.patch.object(salas.time, "strftime", return_value=f"20261229-06000{i}"):
                        self.assertTrue(salas.guarda_save())
            self.assertEqual(sorted(p.name for p in onde.iterdir()), [f"20261229-06000{i}" for i in range(2, 7)] + ["minhas"])
            self.assertEqual([(p / "NPUA80848/UP-SAVE").read_bytes() for p in sorted(onde.glob("2*"))], [bytes([i]) for i in range(2, 7)])
            self.assertEqual(arq.read_bytes(), bytes([6]))
            arq.write_bytes(b"novo")
            with mock.patch.object(salas.shutil, "copytree", side_effect=OSError):
                self.assertIs(salas.guarda_save(), False)

    def test_apelido_igual_pelo_ip(self):
        """Pelo IP so a resposta do servidor diz quem criou a sala: apelido igual (maiuscula ou nao) avisa e nao abre."""
        import launcher
        for nick, modo, abre in (("Ana", "pod", 0), ("aNA", "quick", 0), ("Bia", "pod", 1), ("Bia", "quick", 1)):
            aberto, dito = [], []
            me = SimpleNamespace(proc=1, st={}, vals={salas.K_NICK: nick}, _room=("entrar", "26.1.2.3", {}),
                                 _open_game=lambda cmd, note="": aberto.append(cmd),
                                 play_msg=SimpleNamespace(configure=lambda text: dito.append(text)))
            resp = {"estado": "ok", "caso": "igual", "minha": PORT, "dele": PORT, "amigos": [], "sala": {"nome": "Ana", "modo": modo}}
            with mock.patch.object(salas, "tem_pod", return_value=True):
                launcher.Launcher._play_checked(me, ([], {}, ""), resp)
            self.assertEqual((len(aberto), me.proc), (abre, None), (nick, modo))
            self.assertEqual(dito, [] if abre else [launcher.t(salas_ui.NICK_IGUAL)])

    def test_o_exe_sem_o_gancho_e_reconhecido(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for corpo, tem in ((b"x\0PORT_POD_JUNTO\0", True), (b"x\0PORT_OUTRA\0", False)):
                exe = Path(d) / "a.exe"
                exe.write_bytes(corpo)
                with mock.patch.object(salas.core, "play_exe", return_value=exe), \
                        mock.patch.object(salas.core, "canal_atual", return_value="estavel"):
                    self.assertEqual(salas.tem_pod({}), tem)
                with mock.patch.object(salas.core, "exp_exe", return_value=exe), \
                        mock.patch.object(salas.core, "canal_atual", return_value="experimental"):
                    self.assertEqual(salas.tem_pod({}), tem)

    def test_canal_estavel_manda_trocar_de_canal(self):
        """O jogo certo ja esta no PC, no outro canal: dizer "antigo" mandava atualizar a toa. Sem o outro canal, ou com ele tambem velho, segue "antigo"."""
        import tempfile
        import salas_ui
        with tempfile.TemporaryDirectory() as d:
            novo, velho = Path(d) / "novo.exe", Path(d) / "velho.exe"
            novo.write_bytes(b"x\0PORT_POD_JUNTO\0")
            velho.write_bytes(b"x\0PORT_OUTRA\0")
            for canal, est, exp, tem_exp, quer in (("estavel", velho, novo, True, salas_ui.SEM_POD_CANAL), ("estavel", velho, velho, True, salas_ui.SEM_POD),
                                                   ("estavel", velho, None, False, salas_ui.SEM_POD), ("estavel", novo, novo, True, ""),
                                                   ("experimental", velho, novo, True, ""), ("experimental", novo, velho, True, salas_ui.SEM_POD)):
                with mock.patch.object(salas.core, "play_exe", return_value=est), mock.patch.object(salas.core, "exp_exe", return_value=exp), \
                        mock.patch.object(salas.core, "exp_disponivel", return_value=tem_exp), mock.patch.object(salas.core, "canal_atual", return_value=canal):
                    self.assertEqual(salas_ui.sem_pod({}), quer, (canal, est.name, exp))
        s = {"estado": "aberta", "jogadores": 1, "maximo": 4, "modo": "pod", "rede": 1}
        self.assertEqual((salas.situacao(s, PORT, False, True), salas.situacao(s, PORT, False)), (("Troque para Experimental", False), ("Seu jogo é antigo", False)))
        self.assertEqual(salas.situacao(dict(s, modo="quick"), PORT, False, True), ("Aberta", True))


if __name__ == "__main__":
    unittest.main()
