"""Testes do launcher (T-012), todos sem rede. Os marcados REAL leem o jogo do Dono (só leitura, nada extraído).

python -I launcher/test_launcher.py            (só os sintéticos)
LBPK_TEST_REAL=1 python -I launcher/test_launcher.py   (+ listagem dos .pkg reais e decriptação para pasta temporária)
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import core  # noqa: E402
import sony_update  # noqa: E402

REAL = os.environ.get("LBPK_TEST_REAL") == "1"


class Sintetico(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lbpk_t_"))
        import shader_cache
        from unittest.mock import patch
        p = patch.object(shader_cache, "PASTA_DADOS", self.tmp / "sem_dados")      # a lista que vem no pacote não entra nestes testes
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_sony_simulado(self):
        """Lista + download + conferência + extração contra o servidor falso: chega na 01.20."""
        final = sony_update.simulate(self.tmp, log=lambda *_: None)
        ok, lines = core.check_update(final)
        self.assertTrue(ok, lines)
        self.assertEqual(core.parse_sfo(final / "PARAM.SFO")["APP_VER"], "01.20")

    def test_sony_cadeia(self):
        xml = sony_update.make_xml([("01.19", "http://a.dl.playstation.net/x/A0119.pkg", b"a" * 10),
                                    ("01.20", "http://a.dl.playstation.net/x/A0120.pkg", b"b" * 20)])
        pk = sony_update.parse_ver_xml(xml if isinstance(xml, str) else xml.decode())
        self.assertEqual([p.version for p in sony_update.chain_to(pk)], ["01.19", "01.20"])

    def test_classifica_pkgs(self):
        (self.tmp / "updates").mkdir()
        for v in ("0120", "0101", "0110"):
            (self.tmp / "updates" / f"UP9000-NPUA80848_00-UFGLBPKARTING001-A{v}-V0100-PE.pkg").write_bytes(b"x")
        big = self.tmp / "jogo.pkg"
        with open(big, "wb") as f:
            f.truncate((1 << 30) + 1)
        c = core.classify_pkgs(self.tmp)
        self.assertEqual([v for v, _ in c["updates"]], ["01.01", "01.10", "01.20"])
        self.assertEqual(c["base"], [big])

    def test_rap_e_rpcs3(self):
        r = self.tmp / "rpcs3"
        ex = r / "dev_hdd0" / "home" / "00000001" / "exdata"
        ex.mkdir(parents=True)
        (r / "config").mkdir()
        (ex / core.RAP_NAME).write_bytes(b"\0" * 16)
        (ex / "outro.rap").write_bytes(b"\0" * 16)
        self.assertEqual(core.find_rpcs3([self.tmp]), [r])
        self.assertEqual(core.find_rap([r]), [ex / core.RAP_NAME])

    def test_jogo_errado(self):
        g = self.tmp / "g"
        (g / "USRDIR").mkdir(parents=True)
        (g / "PARAM.SFO").write_bytes(sony_update.make_sfo("BCUS98472", "01.12"))
        ok, _v, lines = core.game_info(g)
        self.assertFalse(ok)
        self.assertIn("ERRO", lines[-1])

    def test_sem_jogo(self):
        found = {"games": [], "pkgs": {"base": [], "updates": []}, "raps": [], "rpcs3": []}
        with self.assertRaises(core.LaunchError):
            core.prepare(found, log=lambda *_: None)

    def test_textos_pt_en(self):
        """Todo texto literal passado a t() no launcher.py e nas mensagens do core tem tradução em inglês."""
        import ast
        import i18n
        src = ast.parse((HERE / "launcher.py").read_text(encoding="utf-8"))
        texts = set()
        for n in ast.walk(src):
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "t" and n.args and isinstance(n.args[0], ast.Constant):
                texts.add(n.args[0].value)
        for f in ("core.py", "launcher.py", "disco.py"):                            # T-482: moldes de Msg
            for n in ast.walk(ast.parse((HERE / f).read_text(encoding="utf-8"))):
                if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "Msg" and n.args and isinstance(n.args[0], ast.Constant):
                    texts.add(n.args[0].value)
        import launcher
        texts |= set(launcher.STEP_LABELS.values()) | {launcher.APP_TITLE}
        texts |= {"Início", "Online", "Avançado", "Jogo", "Licença", "Pacotes"}
        # mensagens que passam por self.say()/LaunchError: literais do core.py e do launcher.py
        core_src = ast.parse((HERE / "core.py").read_text(encoding="utf-8"))
        for n in ast.walk(core_src):
            if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) in ("LaunchError", "log") \
                    and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                texts.add(n.args[0].value)
        faltam = sorted(s for s in texts if i18n.needs_translation(s) and s not in i18n.EN)
        self.assertEqual(faltam, [])

    # ------------------------------------------------------------ T-482: por que o jogo escolhido não serve
    def _pkg(self, path, code, size=0x200):
        path.parent.mkdir(parents=True, exist_ok=True)
        h = bytearray(0xC0)
        h[:4], h[0x30:0x54] = b"\x7fPKG", f"UP9000-{code}_00-UFGLBPKARTING001".encode()
        with open(path, "wb") as f:
            f.write(h)
            f.truncate(size)

    def _disco(self):
        """Uma pasta como a do jogador da issue 1: disco com PS3_GAME, .pkg de outra edição e uma "LIC.rap" de 64 KB.
        O disco aqui é o europeu: o americano (BCES01422) serve desde a T-484 (test_disco.py)."""
        g = self.tmp / "LBPK"
        (g / "PS3_GAME" / "USRDIR").mkdir(parents=True)
        (g / "PS3_GAME" / "PARAM.SFO").write_bytes(sony_update.make_sfo("BCES01422", "01.00"))
        self._pkg(g / "jogo.pkg", "NPUA98254", (1 << 30) + 1)
        (g / "LIC.rap").write_bytes(b"\0" * 65536)
        return g

    def _certo(self):
        g = self.tmp / core.TITLE
        (g / "USRDIR" / "DATA").mkdir(parents=True)
        (g / "USRDIR" / "EBOOT.BIN").write_bytes(b"x")
        (g / "PARAM.SFO").write_bytes(sony_update.make_sfo(core.TITLE, core.TARGET))
        rap = self.tmp / core.RAP_NAME
        rap.write_bytes(b"\0" * 16)
        return g, rap

    def _nos_dois(self, msg):
        import i18n
        antes = i18n.lang()
        try:
            i18n.set_lang("en")
            en = i18n.t(msg)
            i18n.set_lang("pt")
            return i18n.t(msg), en
        finally:
            i18n.set_lang(antes)

    def _prepara(self, found):
        """(linhas do registro, erro) sem gravar nada: o EBOOT, a montagem e os shaders são de mentira."""
        from unittest.mock import patch
        log, erro = [], None
        with patch.object(core, "USER_DIR", self.tmp / "user"), patch.object(core, "decrypt_eboot", return_value="ok"), \
                patch.object(core, "_montar_steps"), patch.object(core, "_shaders_step"), \
                patch.object(core, "install_from_pkgs", side_effect=AssertionError("não pode extrair")):
            try:
                core.prepare(found, log=log.append)
            except core.LaunchError as e:
                erro = e.args[0]
        return log, erro

    def test_t482_edicao_errada(self):
        g = self._disco()
        found = core.discover(game_dir=g, pkg_dir=g, roots=[])
        for k in ("game", "pkgs"):
            pt, en = self._nos_dois(found["why"][k])
            for s in ("BCES01422", "NPUA98254", core.TITLE, core.DISC):
                self.assertIn(s, pt)
                self.assertIn(s, en)
            self.assertIn("BCES01422 (disco, Europa), NPUA98254 (digital, Estados Unidos)", pt)
            self.assertIn("BCES01422 (disc, Europe), NPUA98254 (digital, United States)", en)
            self.assertIn("edições americanas", pt)
            self.assertIn("American editions", en)
            self.assertNotIn(str(self.tmp), pt)                   # só o nome da pasta: a tela vai em print para outras pessoas
        log, erro = self._prepara(found)
        self.assertIn(found["why"]["game"], log)
        self.assertIn(found["why"]["lic"], log)
        self.assertIn("não achei o jogo", erro)

    def test_t482_so_pkg_de_outra_edicao(self):
        d = self.tmp / "pkgs"
        self._pkg(d / "pequeno.pkg", "BCES01422")
        found = core.discover(pkg_dir=d, roots=[])
        self.assertIn("BCES01422 (disco, Europa)", found["why"]["pkgs"])
        self.assertEqual(set(found["why"]), {"pkgs"})

    def test_t482_rap_de_64_kb(self):
        g, _rap = self._certo()
        ruim = self.tmp / "LIC.rap"
        ruim.write_bytes(b"\0" * 65536)
        found = core.discover(game_dir=g, rap_path=ruim, roots=[])
        self.assertEqual(set(found["why"]), {"lic"})
        pt, en = self._nos_dois(found["why"]["lic"])
        for s in ("LIC.rap", "65536", "16 bytes", core.RAP_NAME):
            self.assertIn(s, pt)
            self.assertIn(s, en)
        self.assertIn("não é uma licença .rap", pt)
        self.assertIn("is not a .rap license", en)
        _log, erro = self._prepara(found)
        self.assertEqual(erro, found["why"]["lic"])
        self.assertIn("is not a .rap license", self._nos_dois(erro)[1])     # o erro não perde a tradução

    def test_t482_pasta_sem_jogo(self):
        d = self.tmp / "vazia"
        d.mkdir()
        found = core.discover(game_dir=d, roots=[])
        pt, en = self._nos_dois(found["why"]["game"])
        self.assertIn("Não há jogo em vazia", pt)
        self.assertIn("There is no game in vazia", en)
        for s in (core.TITLE, "PARAM.SFO", "USRDIR", "dev_hdd0\\game", ".pkg"):
            self.assertIn(s, pt)
            self.assertIn(s, en)
        log, erro = self._prepara(found)
        self.assertIn(found["why"]["game"], log)
        self.assertTrue(erro)

    def test_t482_escolheu_no_botao_errado(self):
        d = self.tmp / "meus_pkg"
        self._pkg(d / "jogo.pkg", core.TITLE)
        self.assertIn('escolha essa pasta em "Pasta dos .pkg…"', core.why_folder(d))
        g, _rap = self._certo()
        self.assertIn('escolha essa pasta em "Pasta do jogo…"', core.discover(pkg_dir=g, roots=[])["why"]["pkgs"])

    def test_t482_caminho_certo_nao_muda(self):
        g, rap = self._certo()
        found = core.discover(game_dir=g, rap_path=rap, roots=[])
        self.assertEqual(found["why"], {})
        self.assertEqual((found["games"], found["raps"]), ([g], [rap]))
        log, erro = self._prepara(found)
        self.assertIsNone(erro)
        antes = dict(found)
        antes.pop("why")                                          # sem a chave nova = como era antes
        self.assertEqual(self._prepara(antes)[0], log)
        p = self.tmp / "certos"
        self._pkg(p / "jogo.pkg", core.TITLE, (1 << 30) + 1)
        self._pkg(p / "updates" / f"UP9000-{core.TITLE}_00-UFGLBPKARTING001-A0120-V0100-PE.pkg", core.TITLE)
        found = core.discover(pkg_dir=p, roots=[])
        self.assertEqual((found["why"], len(found["pkgs"]["base"]), len(found["pkgs"]["updates"])), ({}, 1, 1))

    def test_t482_tela(self):
        """A aba Preparar mostra cada motivo uma vez, nunca "vNone", e some com o aviso no caminho certo."""
        from types import SimpleNamespace
        from unittest import mock
        import launcher
        g = self._disco()
        bom, rap = self._certo()
        me = SimpleNamespace(rows={k: mock.Mock() for k in ("game", "lic", "pkgs")}, prep_why=mock.Mock(), prep_head=mock.Mock(),
                             prep_btn=mock.Mock(), busy=False, step_state={}, prep_ready=lambda: False, paint=mock.Mock())
        launcher.Launcher._prep_show(me, core.discover(game_dir=g, rap_path=g / "LIC.rap", pkg_dir=g, roots=[]))
        linhas = {k: me.rows[k].config.call_args.kwargs["text"] for k in me.rows}
        self.assertFalse([v for v in linhas.values() if "None" in v or launcher.t("não serve") not in v], linhas)
        aviso = me.prep_why.configure.call_args.kwargs["text"].split("\n")
        self.assertEqual(len(aviso), 2, aviso)
        me.prep_why.grid.assert_called_once()
        launcher.Launcher._prep_show(me, core.discover(game_dir=bom, rap_path=rap, roots=[]))
        self.assertEqual(me.rows["game"].config.call_args.kwargs["text"], f"{launcher.short(bom)}  (v{core.TARGET})")
        me.prep_why.grid_remove.assert_called_once()

    def test_jogar_com_o_preparo_rodando_pergunta(self):
        """T-446: apertar JOGAR no meio do PREPARAR pergunta antes; "não" não abre nada, "sim" segue, e sem preparo não pergunta."""
        from types import SimpleNamespace
        from unittest import mock
        import launcher
        for busy, answer, asks, goes_on in ((True, False, 1, 0), (True, True, 1, 1), (False, None, 0, 1)):
            me = SimpleNamespace(proc=None, busy=busy, dirty=True, save_all=mock.Mock(return_value=False))
            with mock.patch.object(launcher.messagebox, "askyesno", return_value=answer) as ask:
                launcher.Launcher.play_solo(me)
            self.assertEqual((ask.call_count, me.save_all.call_count), (asks, goes_on))

    def test_preparo_preserva_estado_local(self):
        from unittest.mock import patch
        source = self.tmp / "game"
        license_path = self.tmp / "local.rap"
        found = {"games": [source], "raps": [license_path]}
        with patch.object(core, "USER_DIR", self.tmp), \
                patch.object(core, "game_info", return_value=(True, core.TARGET, [])), \
                patch.object(core, "decrypt_eboot", return_value="checked"), \
                patch.object(core, "_montar_steps"), patch.object(core, "_shaders_step"):
            core.save_state({"minutos": 120})
            st = core.prepare(found, log=lambda _: None)
            self.assertEqual(st, core.load_state())
            self.assertEqual(st["minutos"], 120)
            self.assertEqual(st["rap"], str(license_path))
            self.assertEqual(st["game_dir"], str(source))

    def test_online_local(self):
        from nucleo import online, recursos
        self.assertTrue(recursos.ligado("online"))
        for ip in ("10.0.0.1", "127.0.0.1", "172.31.1.2", "192.168.2.1", "26.4.1.1"):
            self.assertTrue(core.valid_lan_ip(ip))
        for ip in ("8.8.8.8", "172.32.1.2", "192.168.1.300", "::1", "localhost"):
            self.assertFalse(core.valid_lan_ip(ip))
        self.assertEqual(online.pick_my_ip(["192.168.1.2", "26.1.2.3"]), "26.1.2.3")
        ini = self.tmp / "port_settings.ini"
        vals = core.load_settings(ini)
        vals["online", "nick"] = "Kart"
        vals["online", "servidor"] = "26.1.2.3"
        vals["audio", "volume"] = "35"
        core.save_settings(vals, ini)
        self.assertEqual(core.load_settings(ini), vals)
        self.assertNotIn(None, core.settings_env(vals))

    def test_atualizacao_inativa_sem_chave(self):
        import assinatura
        from unittest.mock import patch
        with patch.dict(assinatura.CONFIG, ativa=True, chave_publica=""):
            self.assertFalse(assinatura.habilitada())
        with patch.dict(assinatura.CONFIG, ativa=False, chave_publica="0" * 64):
            self.assertFalse(assinatura.habilitada())

    def test_assinatura_do_kit(self):
        import assinatura
        import updater
        import secrets
        seed = secrets.token_bytes(32)
        keys = {"test": assinatura.publica(seed).hex()}
        sig = assinatura.montar_sig("v1", b"data", seed)
        self.assertEqual(updater.check_sig("v1", b"data", sig, lambda _: None, keys), "test")
        for tag, data, signed in (("v2", b"data", sig), ("v1", b"other", sig), ("v1", b"data", None)):
            with self.assertRaises(updater.CheckError):
                updater.check_sig(tag, data, signed, lambda _: None, keys)

    def test_play_env(self):
        env, tag = core.play_env({"game_dir": "D:/g", "elf": "D:/e.elf"}, ui_lang="pt", root=self.tmp, base={})
        self.assertEqual(env["PS3_VFS_ROOT"], "D:/g")
        self.assertEqual(env["LBPK_ELF"], "D:/e.elf")
        self.assertEqual(env["PORT_UI_LANG"], "pt")
        self.assertEqual(core.play_env({}, ui_lang="xx", base={})[0]["PORT_UI_LANG"], "en")
        self.assertTrue(set(core.ENV_NAMES) >= set(env))

    def test_shader_marker_segue_exe_e_fontes(self):
        """Exe novo ou shaders diferentes => o marcador ready-<SHA do exe> não confere e recompila sozinho."""
        import shader_cache as sc
        game = self.tmp / "g"
        shd = game / "USRDIR" / "DATA" / "SHADERS"
        shd.mkdir(parents=True)
        (shd / "A.CGV").write_bytes(b"v1")
        (shd / "A.CGF").write_bytes(b"f1")
        exe = self.tmp / "LBPKarting.exe"
        exe.write_bytes(b"MZ " + sc.SHC_FLAG.encode())
        self.assertTrue(sc.supports_precompile(exe))
        ident = sc.shader_source_identity(game)
        self.assertEqual(ident["count"], 2)
        self.assertTrue(sc.needs_precompile(exe, game))
        sc.mark_ready(exe, ident, 5)
        self.assertFalse(sc.needs_precompile(exe, game))
        (shd / "A.CGF").write_bytes(b"f2")                              # outro jogo/atualização
        self.assertTrue(sc.needs_precompile(exe, game))
        sc.mark_ready(exe, sc.shader_source_identity(game), 5)
        exe.write_bytes(b"MZ novo " + sc.SHC_FLAG.encode())              # exe novo
        self.assertTrue(sc.needs_precompile(exe, game))
        exe.write_bytes(b"MZ sem opcao")                                  # exe sem a opção: pula, não falha
        self.assertFalse(sc.needs_precompile(exe, game))
        self.assertEqual(sc.parse_shc("[shc] precompile 12/80"), (12, 80))
        self.assertIsNone(sc.parse_shc("outra linha"))

    def _pc_shaders(self, saida, rc=0):
        """Um PC de jogador de mentira: jogo, ELF, exe com a opção e um Popen que grava como foi chamado."""
        import io
        shd = self.tmp / "g" / "USRDIR" / "DATA" / "SHADERS"
        shd.mkdir(parents=True)
        (shd / "A.CGV").write_bytes(b"v1")
        elf = self.tmp / "EBOOT_1.20.elf"
        elf.write_bytes(b"x")
        exe = self.tmp / "build" / core.EXE_NAME
        exe.parent.mkdir()
        exe.write_bytes(b"MZ --precompile-shaders")
        vistos = []

        class P:
            def __init__(self, argv, env=None, **_kw):
                vistos.append((argv, env))
                self.stdout = io.StringIO(saida)

            def wait(self):
                return rc
        return self.tmp / "g", elf, exe, vistos, P

    def test_shaders_recebe_elf_e_0_de_0_nao_e_pronto(self):
        """T-425: o exe recebe o ELF do jogador; 0/0 com código 0 não grava 'pronto' e o marcador antigo de um 0/0 não vale."""
        import shader_cache as sc
        game, elf, exe, vistos, popen = self._pc_shaders("[shc] precompile 0/0 (x)\n[shc] precompile done 0/0 (0.7 s)\n")
        sc.cache_dir(exe).mkdir()
        sc.marker(exe).write_text(json.dumps(sc.shader_source_identity(game)), encoding="utf-8")     # como o launcher antigo gravava
        self.assertTrue(sc.needs_precompile(exe, game))
        self.assertEqual(sc.precompile(exe, elf, {}, game, popen=popen), sc.NADA_FEITO)
        self.assertEqual(vistos[0][0], [str(exe), "--precompile-shaders", str(elf)])
        self.assertTrue(sc.needs_precompile(exe, game))
        with self.assertRaises(ValueError):
            sc.mark_ready(exe, sc.shader_source_identity(game), 0)

    def test_shaders_tabela_e_lista_opcionais(self):
        import shader_cache as sc
        game, elf, exe, vistos, popen = self._pc_shaders("[shc] precompile 3/9\n[shc] precompile done 9/9 (5 s)\n")
        self.assertEqual(sc.precompile(exe, elf, {}, game, popen=popen), 0)
        self.assertNotIn("RSX_CFX_TABLE", vistos[0][1])
        self.assertFalse(sc.needs_precompile(exe, game))
        (exe.parent / sc.TABELA).write_bytes(b"CFXT")                    # a tabela chegou numa atualização: refaz
        (exe.parent / sc.USADOS).write_text("a\n", encoding="utf-8")
        self.assertTrue(sc.needs_precompile(exe, game))
        self.assertEqual(sc.precompile(exe, elf, {}, game, popen=popen), 0)
        self.assertEqual(vistos[1][1]["RSX_CFX_TABLE"], str(exe.parent / sc.TABELA))
        lista = sc.cache_dir(exe) / "warm_used.lst"
        self.assertEqual(lista.read_text(encoding="utf-8"), "a\n")
        self.assertFalse(sc.needs_precompile(exe, game))
        lista.write_text("minha\n", encoding="utf-8")                    # a lista do jogador não é trocada
        sc.precompile(exe, elf, {}, game, popen=popen)
        self.assertEqual(lista.read_text(encoding="utf-8"), "minha\n")

    def test_shaders_chave_que_muda_o_texto_refaz(self):
        """T-470: ligar RSX_FP_FIXES ou RSX_SHADOW_RSX_ORDER com o mesmo exe refaz o preparo; as outras chaves e o marcador antigo não."""
        import shader_cache as sc
        game, elf, exe, vistos, popen = self._pc_shaders("[shc] precompile done 9/9 (5 s)\n")
        self.assertEqual(sc.precompile(exe, elf, {}, game, popen=popen), 0)
        self.assertNotIn("chaves", json.loads(sc.marker(exe).read_text(encoding="utf-8")))      # igual ao que o launcher antigo gravava
        for env in (None, {}, {"RSX_FP_FIXES": "0"}, {"RSX_FP_FIXES": ""}, {"RSX_SHADOW_RSX_ORDER": "0"}, {"RSX_RES_SCALE": "2", "RSX_DESENHO": "2"}):
            self.assertFalse(sc.needs_precompile(exe, game, env=env), env)
        for env in ({"RSX_FP_FIXES": "128"}, {"RSX_SHADOW_RSX_ORDER": "1"}):
            self.assertTrue(sc.needs_precompile(exe, game, env=env), env)
        self.assertEqual(sc.precompile(exe, elf, {"RSX_FP_FIXES": "640"}, game, popen=popen), 0)
        self.assertEqual(vistos[-1][1]["RSX_FP_FIXES"], "640")
        self.assertFalse(sc.needs_precompile(exe, game, env={"RSX_FP_FIXES": "0x280"}))          # 640 em hexadecimal
        for env in ({}, {"RSX_FP_FIXES": "128"}):                                                  # desligou uma: refaz
            self.assertTrue(sc.needs_precompile(exe, game, env=env), env)

    def test_shaders_lista_do_pacote(self):
        """A lista que vem no pacote: cabeçalho e tamanho certos (o git não pode mexer nela) e achada pelo preparo."""
        import shader_cache as sc
        from unittest.mock import patch
        pasta = Path(sc.__file__).resolve().parent / "shaders"
        if not (pasta / sc.TABELA).is_file():
            self.skipTest("pacote sem a lista")
        b = (pasta / sc.TABELA).read_bytes()
        linhas = int.from_bytes(b[12:16], "little")
        self.assertEqual((b[:4], int.from_bytes(b[4:8], "little"), int.from_bytes(b[8:12], "little"), len(b)), (b"CFXT", 1, 0, 80 + 64 * linhas))
        self.assertGreater(linhas, 1000)
        with patch.object(sc, "PASTA_DADOS", pasta):
            self.assertEqual(sc.dado(self.tmp / "build" / core.EXE_NAME, sc.TABELA), pasta / sc.TABELA)

    def test_shaders_so_vertices_sem_tabela_vale_como_pronto(self):
        """T-440: sem tabela o exe prepara os programas de vértice do disco e sai com 4: é pronto, não erro nem 'pulado'."""
        import shader_cache as sc
        saida = "[shc] precompile 3/480\n[shc] precompile done 480/480 (60 s)\n[shc] vertex programs of the disc ready\n"
        game, elf, exe, _v, popen = self._pc_shaders(saida, rc=sc.SO_VERTICES)
        prog = []
        self.assertEqual(sc.precompile(exe, elf, {}, game, popen=popen, progress=lambda n, m: prog.append((n, m))), sc.SO_VERTICES)
        self.assertEqual(prog, [(3, 480), (480, 480)])
        self.assertFalse(sc.needs_precompile(exe, game))
        (exe.parent / sc.TABELA).write_bytes(b"CFXT")                    # a tabela chegou depois: refaz
        self.assertTrue(sc.needs_precompile(exe, game))
        sc.marker(exe).unlink()
        self.assertEqual(sc.precompile(exe, elf, {}, game, popen=popen), sc.SO_VERTICES)
        self.assertFalse(sc.marker(exe).exists())                        # com tabela, sair com 4 não é pronto

    def test_shaders_so_vertices_sem_item_nao_e_pronto(self):
        import shader_cache as sc
        game, elf, exe, _v, popen = self._pc_shaders("[shc] precompile done 0/0 (1 s)\n", rc=sc.SO_VERTICES)
        sc.precompile(exe, elf, {}, game, popen=popen)
        self.assertTrue(sc.needs_precompile(exe, game))

    def test_shaders_passo_do_launcher_com_so_vertices(self):
        """O passo do PREPARAR termina em 'ok' com o código 4 sem tabela, 'skip' com 3 sem tabela e 'skip' com 4 se há tabela."""
        import shader_cache as sc
        from unittest.mock import patch
        game, elf, exe, _v, _p = self._pc_shaders("")
        st = {"game_dir": str(game), "elf": str(elf)}
        for rc, tab, quer in ((sc.SO_VERTICES, False, "ok"), (3, False, "skip"), (sc.SO_VERTICES, True, "skip")):
            if tab:
                (exe.parent / sc.TABELA).write_bytes(b"CFXT")
            passos, falas = [], []
            with patch.object(core, "exe_path", return_value=exe), patch.object(core, "shader_env", return_value={}), \
                    patch.object(core, "logs_dir", return_value=self.tmp), patch.object(sc, "precompile", return_value=rc):
                roda = lambda: core._precompila(st, falas.append, None, lambda n, e: passos.append((n, e)))
                roda()
                self.assertEqual(passos, [("shaders", quer)])
            self.assertIn("prioridade baixa", falas[0])

    @unittest.skipUnless(os.name == "nt", "prioridade do Windows")
    def test_shaders_preparo_em_prioridade_baixa(self):
        import shader_cache as sc
        game, elf, exe, _v, popen = self._pc_shaders("[shc] precompile done 9/9 (5 s)\n")
        flags = []

        class P(popen):
            def __init__(self, argv, env=None, **kw):
                flags.append(kw.get("creationflags", 0))
                super().__init__(argv, env=env, **kw)
        sc.precompile(exe, elf, {}, game, popen=P)
        self.assertTrue(flags[0] & 0x40 and flags[0] & 0x08000000)       # IDLE_PRIORITY_CLASS e sem janela

    def test_shaders_caminho_relativo_vira_absoluto(self):
        import shader_cache as sc
        game, elf, exe, vistos, popen = self._pc_shaders("[shc] precompile done 9/9 (5 s)\n")
        (exe.parent / sc.TABELA).write_bytes(b"CFXT")
        antes = os.getcwd()
        os.chdir(self.tmp)
        try:
            self.assertEqual(sc.precompile(exe.relative_to(self.tmp), elf.relative_to(self.tmp), {}, game, popen=popen), 0)
        finally:
            os.chdir(antes)
        argv, env = vistos[0]
        for p in (argv[0], argv[2], env["RSX_CFX_TABLE"]):
            self.assertTrue(Path(p).is_absolute(), p)

    def test_shaders_step_sem_tabela_nao_barra_o_jogo(self):
        """Sem a tabela o exe sai com 3 (cobertura incompleta): o PREPARAR segue; com ela também."""
        import shader_cache as sc
        from unittest.mock import patch
        game, elf, exe, _v, popen = self._pc_shaders("[shc] precompile FAILED: 1 errors\n", rc=3)
        st, steps, orig = {"game_dir": str(game), "elf": str(elf)}, [], sc.precompile
        with patch.object(core, "exe_path", return_value=exe), patch.object(core, "logs_dir", return_value=self.tmp / "l"), \
                patch.object(sc, "precompile", lambda *a, **k: orig(*a, popen=popen, **k)):
            core._shaders_step(st, lambda *_: None, None, lambda n, s: steps.append((n, s)))
            self.assertEqual(steps, [("shaders", "skip")])
            core._shaders_step(dict(st, elf=""), lambda *_: None, None, lambda n, s: steps.append((n, s)))
            self.assertEqual(steps[1:], [("shaders", "skip")])
            (exe.parent / sc.TABELA).write_bytes(b"CFXT")
            core._shaders_step(st, lambda *_: None, None, lambda n, s: steps.append((n, s)))
            self.assertEqual(steps[2:], [("shaders", "skip")])

    def test_shaders_nunca_no_cache_do_dono(self):
        import shader_cache as sc
        game, elf, _e, vistos, popen = self._pc_shaders("[shc] precompile done 9/9 (5 s)\n")
        for nome in ("build-dono", "build-dono-exp"):
            exe = self.tmp / nome / core.EXE_NAME
            exe.parent.mkdir()
            exe.write_bytes(b"MZ --precompile-shaders")
            self.assertFalse(sc.needs_precompile(exe, game))
            with self.assertRaises(ValueError):
                sc.precompile(exe, elf, {}, game, popen=popen)
        self.assertEqual(vistos, [])

    def test_shader_env_igual_ao_do_jogar(self):
        """As chaves RSX_/VP_/GCM_/EDGE_/FP_ do preparo são as do JOGAR direto: elas mudam o shader compilado."""
        from unittest.mock import patch
        (self.tmp / core.EXE_NAME).write_bytes(b"MZ")
        st, vals = {"game_dir": "D:/g", "elf": "D:/e.elf"}, core.load_settings(self.tmp / "nada.ini")
        with patch.object(core, "load_state", return_value={}):
            jogar = core.play_command(vals, st, root=self.tmp, base_env={})[1]
        preparo = core.shader_env(st, root=self.tmp, vals=vals, base={})
        so = lambda e: {k: v for k, v in e.items() if k.startswith(("RSX_", "VP_", "GCM_", "EDGE_", "FP_"))}
        self.assertTrue(so(jogar))
        self.assertEqual(so(preparo), so(jogar))

    def test_shaders_step_sem_exe_pula(self):
        steps = []
        core._shaders_step({"game_dir": str(self.tmp)}, lambda *_: None, None, lambda n, s: steps.append((n, s)))
        self.assertEqual(steps, [("shaders", "skip")])

    def test_cadeia_incremental(self):
        """As 13 atualizações do Karting são incrementais: sem update_cumulativo a cadeia vai até o alvo, inteira."""
        ref = core.reference()
        self.assertNotIn("update_cumulativo", ref)
        self.assertEqual(len(ref["update_pkgs"]), 13)
        mk = lambda v: sony_update.Package(v, "http://a.dl.playstation.net/" + v, 1, "0" * 40)
        chain = sony_update.chain_to([mk("01.20"), mk("01.02"), mk("01.01"), mk("01.10")], "01.20")
        self.assertEqual(sorted(p.version for p in chain), ["01.01", "01.02", "01.10", "01.20"])      # ordem: parse_ver_xml já ordena

    def test_checagem_legal(self):
        """Portão 'nada do jogo no zip': pega tipo proibido, magia de ELF/SELF/NPD/PKG, arquivo grande e chave em texto."""
        import release_gates as rg
        ok = self.tmp / "ok.py"
        ok.write_text("print('oi')\n", encoding="utf-8")
        self.assertEqual(rg.legal([ok]), [])
        casos = {"jogo.pkg": b"x", "x.rap": b"x" * 16, "EBOOT.BIN": b"x", "a.dat": b"\x7fELF....", "b.dat": b"SCE\0....",
                 "c.dat": b"NPD\0....", "d.json": b'{"klicensee": "' + b"ab" * 16 + b'"}'}
        for nome, dados in casos.items():
            p = self.tmp / nome
            p.write_bytes(dados)
            self.assertTrue(rg.legal([p]), nome)
        big = self.tmp / "grande.json"
        with open(big, "wb") as f:
            f.truncate(rg.MAX_BYTES + 1)
        self.assertTrue(rg.legal([big]))
        self.assertEqual(rg.legal(), [], "o pacote real (launcher/ e tools/) tem de estar limpo")

    def test_drm_edat_conta_uma_vez(self):
        g = self.tmp / "g"
        (g / "USRDIR").mkdir(parents=True)
        (g / "USRDIR" / "DRM-1.EDAT").write_bytes(b"x")
        (g / "USRDIR" / "DRM-1.EDAT.rifkey").write_bytes(b"k")
        self.assertEqual(core.dlc_counts(g)["edat"], 1)


@unittest.skipUnless(REAL, "LBPK_TEST_REAL=1")
class Real(unittest.TestCase):
    def test_lista_pkgs(self):
        c = core.classify_pkgs(core.ROOT / "jogo")
        self.assertEqual(len(c["base"]), 1)
        self.assertEqual(c["updates"][-1][0], "01.20")
        info = core.list_pkg(c["base"][0])
        print("\n  base:", c["base"][0].name, info)
        self.assertTrue(info["eboot"] and info["sfo"] and info["data"])
        self.assertTrue(info["content_id"].startswith("UP9000-NPUA80848_00"))
        last = core.list_pkg(c["updates"][-1][1])
        print("  1.20:", c["updates"][-1][1].name, last)
        self.assertTrue(last["eboot"])

    def test_prepara_do_rpcs3(self):
        tmp = Path(tempfile.mkdtemp(prefix="lbpk_user_"))
        try:
            core.USER_DIR = tmp
            found = core.discover()
            self.assertTrue(found["games"] and found["raps"])
            st = core.prepare(found, log=lambda s: print("  " + s))
            self.assertEqual(st["elf_sha256"], core.reference()["elf_sha256"])
            self.assertEqual(core.sha256_file(st["elf"]), st["elf_sha256"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class Opcoes(unittest.TestCase):
    """T-312: opções no port_settings.ini da raiz, variáveis do exe e o JOGAR pelo jogar_dono.ps1."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lbpk_t312_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_ini_preserva_o_resto(self):
        ini = self.tmp / "port_settings.ini"
        ini.write_text("[video]\nmostrar_fps=completo\n[online]\nnick = Fulano\n[controle]\ncross = norte\n", encoding="utf-8")
        v = core.load_settings(ini)
        self.assertEqual(v[("video", "mostrar_fps")], "completo")
        self.assertEqual(v[("video", "resolucao_interna")], "720p (1x)")
        v[("video", "anisotropia")] = "8x"
        core.save_settings(v, ini)
        txt = ini.read_text(encoding="utf-8")
        self.assertIn("nick = Fulano", txt)
        self.assertIn("cross = norte", txt)
        self.assertEqual(core.load_settings(ini)[("video", "anisotropia")], "8x")

    def test_vale_a_ultima_mudanca(self):
        k1, k2 = ("video", "vsync"), ("video", "mostrar_fps")
        loaded = {k1: "0", k2: "titulo"}
        mine = {k1: "1", k2: "titulo"}                      # o launcher mudou o vsync
        disk = {k1: "0", k2: "completo"}                    # o F3 mudou o fps enquanto o launcher estava aberto
        self.assertEqual(core.merge_settings(loaded, mine, disk), {k1: "1", k2: "completo"})

    def test_settings_env(self):
        v = {s[:2]: s[4] for s in core.SETTINGS}
        self.assertEqual(core.settings_env(v), {"PORT_FPS_CAP": "60", "RSX_VSYNC": "0", "PORT_AUDIO_MUTE": "0"})
        v.update({("video", "resolucao_interna"): "1440p (2x)", ("video", "anisotropia"): "16x",
                  ("video", "mostrar_fps"): "so_fps", ("video", "posicao_fps"): "br", ("video", "modo_janela"): "tela_cheia",
                  ("video", "antisserrilhado"): "FXAA", ("audio", "som"): "mudo", ("idioma", "jogo"): "Português (Brasil)"})
        e = core.settings_env(v)
        self.assertEqual((e["RSX_RES_SCALE"], e["RSX_ANISO"], e["RSX_OVERLAY"], e["RSX_OVERLAY_POS"], e["PORT_WINDOW"],
                          e["RSX_FXAA"], e["PORT_AUDIO_MUTE"], e["PS3_SYSTEM_LANG"]),
                         ("2", "16", "1", "br", "tela_cheia", "1", "1", "17"))

    def test_limite_f3(self):
        for fps in ("30", "60"):
            self.assertEqual(core.settings_env({("desempenho", "limite_quadros"): fps})["PORT_FPS_CAP"], fps)

    def test_quadros_por_segundo_30_e_60(self):
        """T-523: so 30 e 60, padrao 60; o 'sem_limite' salvo antes, ou pelo F3 com o launcher aberto, vira 60."""
        K = ("desempenho", "limite_quadros"); ini = self.tmp / "q.ini"
        self.assertEqual(core.load_settings(ini)[K], "60")                      # quem nunca abriu
        self.assertEqual(core.settings_env({})["PORT_FPS_CAP"], "60")
        for escrito, vale in (("sem_limite", "60"), ("30", "30"), ("60", "60"), ("", "60"), ("120", "60"), ("lixo", "60")):
            ini.write_text("[desempenho]\nlimite_quadros = %s\n[controle]\nf3 = 1\n" % escrito, encoding="utf-8")
            v = core.load_settings(ini)
            self.assertEqual((v[K], core.settings_env(v)["PORT_FPS_CAP"]), (vale, vale), escrito)
        aberto = core.load_settings(ini)                                        # launcher aberto em 60; o F3 grava sem_limite
        ini.write_text("[desempenho]\nlimite_quadros = sem_limite\n[controle]\nf3 = 1\n", encoding="utf-8")
        core.save_settings(core.merge_settings(aberto, dict(aberto), core.load_settings(ini)), ini)
        txt = ini.read_text(encoding="utf-8")
        self.assertIn("limite_quadros = 60", txt); self.assertIn("f3 = 1", txt)
        ini.write_text("[desempenho]\nlimite_quadros = 30\n", encoding="utf-8")       # o F3 grava 30: a escolha fica
        self.assertEqual(core.merge_settings(aberto, dict(aberto), core.load_settings(ini))[K], "30")
        import i18n
        for v in ("30", "60"):
            for t in (lambda s: s, lambda s: i18n.EN[s]):
                self.assertEqual(core.stored_value(*K, core.display_value(*K, v, t), t), v)

    def test_vcvars_path_windows(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import kit_montar as kit
        vc = self.tmp / "VS" / "tools" / "bin" / "vcvars64.bat"
        proc = SimpleNamespace(returncode=0, stdout="Path=C:/VS/bin\nINCLUDE=inc\n")
        with patch.dict(kit.os.environ, {"PATH": "old"}, clear=True), \
                patch.object(kit, "find_vcvars", return_value=str(vc)), \
                patch.object(kit, "find_llvm", return_value="C:/LLVM/bin"), \
                patch.object(kit, "find_cmake", return_value="cmake"), \
                patch.object(kit, "find_ninja", return_value="ninja"), \
                patch.object(kit.subprocess, "run", return_value=proc):
            env = kit.build_env(log=lambda _: None)
        self.assertEqual([k for k in env if k.lower() == "path"], ["PATH"])
        self.assertEqual(env["PATH"].split(";")[0], "C:/LLVM/bin")
        self.assertIn("C:/VS/bin", env["PATH"])

    def test_perf_env_dos_scripts(self):
        sc = self.tmp / "scripts"
        sc.mkdir()
        (sc / "pacote_desempenho.ps1").write_text("Set-Chave A_B 1; Set-Chave C_D 2000   # nota\n# Set-Chave X_Y 9\n", encoding="utf-8")
        (sc / "jogar_dono.ps1").write_text('if (-not $env:PPU_FMA_HW)     { $env:PPU_FMA_HW = "1" }  # T-264\n', encoding="utf-8")
        self.assertEqual(core.perf_env(self.tmp), {"A_B": "1", "C_D": "2000", "PPU_FMA_HW": "1"})
        congeladas = core.HERE / "chaves_jogo.json"         # T-317: a cópia de amigo usa as chaves congeladas pelo pacote
        esperado = (json.loads(congeladas.read_text(encoding="utf-8"))["chaves"] if congeladas.is_file()
                    else core.PERF_INT19)
        self.assertEqual(core.perf_env(self.tmp / "nada"), esperado)
        real = core.perf_env()                              # os scripts de verdade deste port
        self.assertEqual(real.get("PPU_FMA_HW"), "1")
        self.assertEqual(real.get("T147_RESET_JOIN"), "2000")

    def test_jogar_pelo_script_do_dono(self):
        (self.tmp / "build-dono").mkdir()
        (self.tmp / "build-dono" / core.EXE_NAME).write_bytes(b"MZ")
        (self.tmp / "scripts").mkdir()
        (self.tmp / "scripts" / "jogar_dono.ps1").write_text("", encoding="utf-8")
        v = {s[:2]: s[4] for s in core.SETTINGS}
        v[("video", "nitidez")] = "50"
        argv, env, cwd = core.play_command(v, {"minutos": 120, "com_filmes": True}, root=self.tmp, base_env={})
        self.assertEqual(argv[argv.index("-File") + 1], str(self.tmp / "scripts" / "jogar_dono.ps1"))
        self.assertEqual(argv[argv.index("-Minutos") + 1], "120")
        self.assertIn("-ComFilmes", argv)
        self.assertEqual(env["RSX_SHARPEN"], "50")
        self.assertEqual(cwd, str(self.tmp))
        self.assertIsNone(core.play_command(v, {}, root=self.tmp / "vazio", base_env={}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
