"""T-359: as etapas do MONTAR (launcher/kit_montar.py) alinhadas ao int44 (SDK 2afc9572). Nada pesado roda: `_run` é trocado por
um gravador, então o teste confere os COMANDOS (ordem, entradas, saídas) e as pastas que cada etapa deixa.
python -m unittest launcher/test_kit_montar.py   (de dentro de launcher/ ou com o caminho do arquivo)
"""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit_montar as kit  # noqa: E402


def _esconde(a):
    return [str(x) for x in a]


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp(prefix="t359_kit_")
        self.addCleanup(shutil.rmtree, d, True)
        self.root = Path(d)
        self.P = kit.paths(self.root)
        (self.P["sdk"] / "tools").mkdir(parents=True)
        for f in ("ppu_flags_abi.py", "ppu_mem_fold.py"):
            (self.P["sdk"] / "tools" / f).write_text("", encoding="utf-8")
        self.P["lift"].mkdir(parents=True)
        for i in range(3):
            (self.P["lift"] / f"ppu_recomp_{i}.cpp").write_text("x", encoding="utf-8")
        (self.P["lift"] / "ppu_hle_nids.cpp").write_text("n", encoding="utf-8")
        (self.P["lift"] / "ppu_recomp.h").write_text("h", encoding="utf-8")
        self.cmds = []

    def gravador(self, efeito=None):
        def run(cmd, log, cwd, env=None, prog=None, logfile=None, total_re=None):
            self.cmds.append(_esconde(cmd))
            if efeito:
                efeito(self.cmds[-1], env)
        return run


class EtapasTests(Base):
    def test_ordem_das_etapas_e_saidas_conhecidas(self):
        ids = [s[0] for s in kit.STEPS]
        self.assertEqual(ids, ["loader", "lift_ppu", "abi_flags", "mem_fold", "spu", "spu_wwise", "spu_tarefas", "compilar"])
        for sid in ids:                                   # toda etapa sabe dizer se a saída existe (senão o plano quebra)
            self.assertIsInstance(kit._outputs_ok(sid, self.P), bool)

    def test_plano_refaz_o_que_vem_depois(self):
        self.assertTrue(all(need for _i, _l, _s, need in kit.plan("sha", self.root)))   # pasta limpa: tudo
        self.assertEqual(kit.VERSAO, "2")

    def test_abi_flags_itera_a_tabela_p1_ate_ficar_estavel(self):
        def efeito(cmd, env):
            tool = Path(cmd[1]).name
            if tool != "ppu_flags_abi.py":
                return
            rel = Path(cmd[cmd.index("--report") + 1])
            if cmd[3] == "-":                              # análise: escreve o relatório e a tabela nova
                n = sum(1 for c in self.cmds if c[3] == "-")
                rel.write_text("entry-live table: %s\n" % ("NOT stable" if n < 3 else "STABLE"), encoding="utf-8")
                Path(cmd[cmd.index("--p1-out") + 1]).write_text("p1 passo %d\n" % n, encoding="utf-8")
            else:                                          # saída final
                Path(cmd[3]).mkdir(parents=True, exist_ok=True)
                for i in range(3):
                    (Path(cmd[3]) / f"ppu_recomp_{i}.cpp").write_text("y", encoding="utf-8")
        with patch.object(kit, "_run", self.gravador(efeito)), patch.object(kit, "jobs_lift", return_value=2):
            kit.step_abi_flags(self.P, "elf", lambda *_: None, None, None)
        analises = [c for c in self.cmds if c[3] == "-"]
        self.assertEqual(len(analises), 3)
        self.assertNotIn("--p1", analises[0])             # o 1º passe parte do nada: a tabela vem do lift desta máquina
        self.assertIn("--p1", analises[1])
        final = self.cmds[-1]
        for flag in ("--ca", "--so", "--cr", "--p1"):
            self.assertIn(flag, final)
        self.assertEqual(final[2], str(self.P["lift"]))
        self.assertEqual(final[3], str(self.P["rp"]))
        self.assertTrue((self.P["rp"] / "ppu_hle_nids.cpp").is_file())   # o que não é ppu_recomp_*.cpp vem do lift

    def test_abi_flags_desiste_se_a_tabela_nao_converge(self):
        def efeito(cmd, env):
            rel = Path(cmd[cmd.index("--report") + 1])
            rel.write_text("entry-live table: NOT stable\n", encoding="utf-8")
            Path(cmd[cmd.index("--p1-out") + 1]).write_text("p1\n", encoding="utf-8")
        with patch.object(kit, "_run", self.gravador(efeito)), patch.object(kit, "jobs_lift", return_value=2):
            with self.assertRaises(kit.MontarError):
                kit.step_abi_flags(self.P, "elf", lambda *_: None, None, None)
        self.assertEqual(len(self.cmds), 8)

    def test_mem_fold_parte_do_rp_e_leva_os_arquivos_comuns(self):
        self.P["rp"].mkdir(parents=True)
        for i in range(3):
            (self.P["rp"] / f"ppu_recomp_{i}.cpp").write_text("r", encoding="utf-8")

        def efeito(cmd, env):
            Path(cmd[3]).mkdir(parents=True, exist_ok=True)
            for i in range(3):
                (Path(cmd[3]) / f"ppu_recomp_{i}.cpp").write_text("m", encoding="utf-8")
        with patch.object(kit, "_run", self.gravador(efeito)), patch.object(kit, "jobs_lift", return_value=2):
            kit.step_mem_fold(self.P, "elf", lambda *_: None, None, None)
        self.assertEqual(self.cmds[0][2:4], [str(self.P["rp"]), str(self.P["mf"])])
        self.assertTrue((self.P["mf"] / "ppu_hle_nids.cpp").is_file())
        self.assertTrue((self.P["mf"] / "ppu_recomp.h").is_file())
        self.assertTrue(self.P["mf"].name.endswith("rpmf"))   # o nome do lift do int30 em diante

    def test_wwise_e_tarefas_chamam_os_scripts_do_pacote(self):
        (self.root / "tools" / "wwise").mkdir(parents=True)
        (self.root / "tools" / "wwise" / "lift_wwise.py").write_text("", encoding="utf-8")
        (self.root / "scripts").mkdir()
        (self.root / "scripts" / "lift_spu_tarefas.py").write_text("", encoding="utf-8")

        def efeito(cmd, env):
            nome = Path(cmd[1]).name
            if nome == "lift_wwise.py":
                (self.P["wwise"] / "lifted").mkdir(parents=True)
                (self.P["wwise"] / "lifted_rt").mkdir()
                (self.P["wwise"] / "lifted" / "jobmods_register.c").write_text("", encoding="utf-8")
                (self.P["wwise"] / "lifted_rt" / "cadeia_register.c").write_text("", encoding="utf-8")
            else:
                (self.P["tarefas"] / "lifted_rt").mkdir(parents=True)
                (self.P["tarefas"] / "lifted_rt" / "t353_register.c").write_text("", encoding="utf-8")
            self.assertEqual(env["PORT_ROOT"], str(self.root))
        with patch.object(kit, "_run", self.gravador(efeito)):
            kit.step_spu_wwise(self.P, "elf", lambda *_: None, None, None)
            kit.step_spu_tarefas(self.P, "ELF.elf", lambda *_: None, None, None)
        self.assertEqual(self.cmds[0][2:], ["--ps3recomp", str(self.P["sdk"]), "--saida", str(self.P["wwise"])])
        self.assertEqual(self.cmds[1][2:], ["--ps3recomp", str(self.P["sdk"]), "--eboot", "ELF.elf", "--saida",
                                            str(self.P["tarefas"]), "--twin", "11,20"])      # as do int44 (T-423)
        self.assertEqual(len(self.cmds), 2)                 # SDK sem a ECC4 nativa: nenhum gancho
        nat = self.P["sdk"] / "runtime" / "spu" / "native"
        nat.mkdir(parents=True, exist_ok=True)
        (nat / "ecc4_cull.c").write_text("", encoding="utf-8")
        with patch.object(kit, "_run", self.gravador(efeito)):
            with self.assertRaises(kit.MontarError):        # SDK com ela e pacote sem a ferramenta: para, em vez de sair sem o ganho
                kit.step_spu_tarefas(self.P, "ELF.elf", lambda *_: None, None, None)
        shutil.rmtree(self.P["tarefas"])
        (self.root / "tools" / "spu60").mkdir(parents=True)
        (self.root / "tools" / "spu60" / "ecc4_ganchos.py").write_text("", encoding="utf-8")
        n = len(self.cmds)

        def efeito2(cmd, env):
            if Path(cmd[1]).name == "lift_spu_tarefas.py":
                efeito(cmd, env)
            else:                                         # o script de verdade é provado em GanchosTests
                f = self.P["tarefas"] / "lifted_rt" / "t353_20" / "spu_recomp.c"
                f.parent.mkdir()
                f.write_text("  if (t411_ecc4_cull_hook(ctx)) {}\n  t411_ecc4_lot_shadow(ctx);\n", encoding="utf-8")
        with patch.object(kit, "_run", self.gravador(efeito2)):
            kit.step_spu_tarefas(self.P, "ELF.elf", lambda *_: None, None, None)
        self.assertEqual(self.cmds[n + 1][1:], [str(self.root / "tools" / "spu60" / "ecc4_ganchos.py"), str(self.P["tarefas"] / "lifted_rt")])
        self.assertTrue(kit._outputs_ok("spu_wwise", self.P))
        self.assertTrue(kit._outputs_ok("spu_tarefas", self.P))


class GanchosTests(Base):
    """T-441: com os scripts de verdade do pacote sobre um lift de mentira (cabeçalhos iguais aos do spu_lifter)."""
    TAREFAS = {"t353_04": ("D9CE186F8A2795E2", 0x57A0), "t353_05": ("45F39FBB0E264851", 0x4E30), "t353_06": ("BF44C66649C49D9A", 0x4B90)}

    def setUp(self):
        super().setUp()
        nat = self.P["sdk"] / "runtime" / "spu" / "native"
        nat.mkdir(parents=True)
        for nativa, rel, _f in kit.GANCHOS:
            (nat / nativa).write_text("", encoding="utf-8")
            d = self.root / rel
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(kit.HERE).parent / rel, d)      # falta no pacote = este teste falha
        (self.root / "scripts").mkdir()
        (self.root / "scripts" / "lift_spu_tarefas.py").write_text("", encoding="utf-8")
        self.sem = ()

    def lift(self):
        rt = self.P["tarefas"] / "lifted_rt"
        shutil.rmtree(rt, ignore_errors=True)
        funcs = {t: ["%s_spu_func_%08X" % (t, ea)] for t, (_fp, ea) in self.TAREFAS.items()}
        funcs["t353_20"] = ["t353_20_spu_func_%08X%s" % (a, s) for a in (0x6D08, 0x7978, 0x8460, 0x8670, 0x9968) for s in ("", "_z")]
        funcs["t353_17"] = ["t353_17_spu_func_000041F8"]                # T-509: a tarefa #17
        fim = "        if (ctx->gpr[3]._u32[0] == 0) { ctx->pc = 0x9968; g_spu_trampoline_fn = t353_20_spu_func_00009968%s; return; }\n"
        corpo = {"t353_20_spu_func_00008670" + s: fim % s for s in ("", "_z")}      # o fim da lista de malhas, onde o mapa entra (T-490)
        funcs["t353_04"] += ["t353_04_spu_func_0000C130" + s for s in ("", "_z")]      # T-510: a Driveline mora na mesma imagem que uma das 3 da spline
        p = "t353_02_spu_func_"                                              # T-520: a espera de semaforo da #2 (quem chama, entrada, laco e volta)
        corpo |= {p + "00001000": f"        {p}00002000(ctx); spu_drain_call(ctx);\n",
                  p + "00002000": f"        {{ ctx->pc = 0x2010; g_spu_trampoline_fn = {p}00002010; return; }}\n",
                  p + "00002010": "        spu_wrch(ctx, MFC_Cmd, spu_il(208));\n"
                                  f"        if (ctx->gpr[5]._u16[0] == 0) {{ ctx->pc = 0x2040; g_spu_trampoline_fn = {p}00002040; return; }}\n"
                                  "        spu_wrch(ctx, MFC_Cmd, spu_il(180));\n        SPU_RET(ctx);\n",
                  p + "00002040": "        ctx->gpr[7] = spu_rdch(ctx, SPU_RdEventStat);\n        spu_wrch(ctx, SPU_WrEventAck, ctx->gpr[7]);\n"
                                  f"        {{ ctx->pc = 0x2010; g_spu_trampoline_fn = {p}00002010; return; }}\n"}
        funcs["t353_02"] = [p + a for a in ("00001000", "00002000", "00002010", "00002040")]
        for t, fs in funcs.items():
            (rt / t).mkdir(parents=True)
            (rt / t / "spu_recomp.c").write_text('#include "spu_recomp.h"\n' + "".join("void %s(spu_context* ctx) {\n%s}\n" % (f, corpo.get(f, "")) for f in fs), encoding="utf-8")
        (rt / "t353_register.c").write_text("".join('spu_t353_register(0x%sULL, 1, "%s");\n' % (fp, t) for t, (fp, _ea) in {**self.TAREFAS, "t353_20": ("ECC480370C889455", 0), "t353_17": ("E2E330D3C0C10035", 0), "t353_02": ("73B823DE4DB909BC", 0)}.items()
                                                    if t not in self.sem), encoding="utf-8")

    def roda(self, troca=None):
        """step_spu_tarefas com o lift trocado; os scripts de gancho rodam mesmo. troca = {nome do script: função no lugar dele}."""
        real = kit._run

        def run(cmd, *a, **k):
            nome = Path(cmd[1]).name
            self.cmds.append(nome)
            if nome == "lift_spu_tarefas.py":
                return self.lift()
            return troca[nome]() if nome in (troca or {}) else real(cmd, *a, **k)
        with patch.object(kit, "_run", run):
            kit.step_spu_tarefas(self.P, "ELF.elf", lambda *_: None, None, None)

    def test_ganchos_entram_no_lift(self):
        self.roda()
        rt = self.P["tarefas"] / "lifted_rt"
        self.assertEqual(self.cmds, ["lift_spu_tarefas.py", "ecc4_ganchos.py", "spline_ganchos.py", "mapa20_ganchos.py", "morph17_ganchos.py", "drive_ganchos.py", "sem_ganchos.py"])
        self.assertEqual(kit.tarefas_com_gancho(rt, "t432_morph_hook"), ["t353_17"])
        self.assertEqual(kit.tarefas_com_gancho(rt, "t432_spline_hook"), sorted(self.TAREFAS))
        self.assertEqual(kit.tarefas_com_gancho(rt, "t510_drive_hook"), ["t353_04"])
        c4 = (rt / "t353_04" / "spu_recomp.c").read_text(encoding="utf-8")
        self.assertEqual(c4.count("if (t510_drive_hook(ctx, 0xC130u, t353_04_spu_func_0000C130"), 2)      # a comum e a copia _z
        self.assertEqual(kit.tarefas_com_gancho(rt, "t520_nota"), ["t353_02"])
        c2 = (rt / "t353_02" / "spu_recomp.c").read_text(encoding="utf-8")
        self.assertEqual([c2.count("t520_nota(ctx, %d);" % i) for i in range(3)], [1, 1, 1])      # comeco, mais uma volta e saida
        for f in ("t411_ecc4_cull_hook", "t432_mapa_inicio", "t432_mapa_desvia", "t432_mapa_confere"):
            self.assertEqual(kit.tarefas_com_gancho(rt, f), ["t353_20"])
        c = (rt / "t353_20" / "spu_recomp.c").read_text(encoding="utf-8")
        self.assertEqual(c.count("if (t432_mapa_desvia(ctx) || ctx->gpr[3]._u32[0] == 0) { ctx->pc = 0x9968;"), 2)     # a comum e a AVX-512
        self.roda()                                                    # montar de novo nao poe duas vezes
        self.assertEqual((rt / "t353_20" / "spu_recomp.c").read_text(encoding="utf-8"), c)
        self.assertEqual((rt / "t353_04" / "spu_recomp.c").read_text(encoding="utf-8"), c4)
        self.assertEqual((rt / "t353_02" / "spu_recomp.c").read_text(encoding="utf-8"), c2)
        for t, (_fp, ea) in self.TAREFAS.items():
            self.assertIn("if (t432_spline_hook(ctx, 0x%X, " % ea, (rt / t / "spu_recomp.c").read_text(encoding="utf-8"))

    def test_sem_o_script_da_spline_o_preparar_para(self):
        (self.root / "tools" / "semrpcs3b" / "t432" / "spline_ganchos.py").unlink()
        with self.assertRaisesRegex(kit.MontarError, "spline_ganchos.py"):
            self.roda()

    def test_gancho_que_nao_entrou_para_o_preparar(self):
        with self.assertRaisesRegex(kit.MontarError, "t432_spline_hook entrou em 0 de 3"):
            self.roda({"spline_ganchos.py": lambda: None})           # o script saiu com 0 e não pôs nada
        self.sem = ("t353_05",)                                      # uma imagem fora do lift: o próprio script acusa
        with self.assertRaises(kit.MontarError):
            self.roda()

    def test_mapa_da_20_sem_script_ou_sem_efeito_para(self):
        """T-490: a chave SPU_ECC4_MAPA sem os 3 ganchos nao faz nada, e o exe compila igual: o PREPARAR tem de parar."""
        with self.assertRaisesRegex(kit.MontarError, "t432_mapa_inicio entrou em 0 de 1"):
            self.roda({"mapa20_ganchos.py": lambda: None})
        (self.root / "tools" / "semrpcs3b" / "t432" / "mapa20_ganchos.py").unlink()
        with self.assertRaisesRegex(kit.MontarError, "mapa20_ganchos.py"):
            self.roda()

    def test_17_sem_script_ou_sem_efeito_para(self):
        """T-509: a chave SPU_MORPH_NATIVE sem o gancho nao faz nada, e o exe compila igual."""
        with self.assertRaisesRegex(kit.MontarError, "t432_morph_hook entrou em 0 de 1"):
            self.roda({"morph17_ganchos.py": lambda: None})
        (self.root / "tools" / "semrpcs3b" / "t432" / "morph17_ganchos.py").unlink()
        with self.assertRaisesRegex(kit.MontarError, "morph17_ganchos.py"):
            self.roda()

    def test_driveline_sem_script_ou_sem_efeito_para(self):
        """T-510: a chave SPU_DRIVE_NATIVE sem o gancho nao faz nada, e o exe compila igual."""
        with self.assertRaisesRegex(kit.MontarError, "t510_drive_hook entrou em 0 de 1"):
            self.roda({"drive_ganchos.py": lambda: None})
        (self.root / "tools" / "t511" / "drive_ganchos.py").unlink()
        with self.assertRaisesRegex(kit.MontarError, "drive_ganchos.py"):
            self.roda()

    def test_medidor_do_semaforo_sem_script_ou_sem_efeito_para(self):
        """T-520: o medidor nao muda o jogo, mas sem ele o lift de quem baixa difere do exe que passou no portao (exp15)."""
        with self.assertRaisesRegex(kit.MontarError, "t520_nota entrou em 0 de 1"):
            self.roda({"sem_ganchos.py": lambda: None})
        (self.root / "tools" / "t520" / "sem_ganchos.py").unlink()
        with self.assertRaisesRegex(kit.MontarError, "sem_ganchos.py"):
            self.roda()

    def test_sdk_antigo_nao_pede_o_gancho_novo(self):
        for nativa, script in (("spline_search.c", "spline_ganchos.py"), ("drive_hook.c", "drive_ganchos.py"), ("semaforo_conta.c", "sem_ganchos.py")):      # a exp14 nao tem as duas ultimas
            (self.P["sdk"] / "runtime" / "spu" / "native" / nativa).unlink()
            self.cmds.clear()
            self.roda()
            self.assertNotIn(script, self.cmds)

    def test_script_de_gancho_novo_refaz_o_lift_das_tarefas(self):
        a = kit._carimbo("spu_tarefas", "sha", self.root), kit._carimbo("spu", "sha", self.root)
        with open(self.root / "tools" / "semrpcs3b" / "t432" / "spline_ganchos.py", "a", encoding="utf-8") as f:
            f.write("# mudou\n")
        b = kit._carimbo("spu_tarefas", "sha", self.root), kit._carimbo("spu", "sha", self.root)
        self.assertNotEqual(a[0], b[0])
        self.assertEqual(a[1], b[1])


class CompilarTests(Base):
    def compila(self, **env_extra):
        exe = kit.exe_path(self.root)

        def efeito(cmd, env):
            if "--build" in cmd:
                exe.parent.mkdir(parents=True, exist_ok=True)
                exe.write_bytes(b"MZ")
            self.envs.append(env)
        self.envs = []
        antes = {k: os.environ.get(k) for k in ("LBPK_KIT_RPCS3", "PORT_NO_RPCS3")}
        os.environ.pop("PORT_NO_RPCS3", None)
        os.environ.pop("LBPK_KIT_RPCS3", None)
        os.environ.update(env_extra)
        try:
            with patch.object(kit, "_run", self.gravador(efeito)), patch.object(kit, "build_env", return_value=dict(os.environ)), \
                    patch.object(kit, "find_cmake", return_value="cmake"), patch.object(kit, "jobs_build", return_value=2):
                kit.step_compilar(self.P, "elf", lambda *_: None, None, None)
        finally:
            for k, v in antes.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v
        return self.cmds[0], self.envs[0]

    def test_padrao_e_o_exe_sem_rpcs3_com_o_lift_do_int44(self):
        cfg, env = self.compila()
        self.assertEqual(env["PORT_NO_RPCS3"], "ON")
        self.assertEqual((env["PORT_FASTMEM2"], env["PORT_VMX_NATIVE"], env["PORT_FASTMEM3"]), ("ON", "ON", "3"))
        self.assertIn(f"-DRECOMP_DIR={self.P['mf']}", cfg)
        self.assertIn(f"-DSPU_DIR={self.P['wwise'] / 'lifted'}", cfg)
        extra = next(c for c in cfg if c.startswith("-DSPU_EXTRA_DIRS="))
        self.assertEqual(extra.split("=", 1)[1].split(";"),
                         [(self.P["wwise"] / "lifted_rt").as_posix(), (self.P["tarefas"] / "lifted_rt").as_posix()])
        self.assertFalse(any(c.startswith("-DRPCS3_SRC") for c in cfg))      # nada do RPCS3 externo, nem o asmjit

    def test_versao_avx2_das_tarefas_so_com_o_sdk_que_a_tem(self):
        self.assertNotIn("-DPORT_SPU_OPS_V3=ON", self.compila()[0])      # T-479: SDK antigo
        (self.P["sdk"] / "tools").mkdir(parents=True, exist_ok=True)
        (self.P["sdk"] / "tools" / "spu_ops_v3.py").write_text("", encoding="utf-8")
        self.cmds.clear()
        self.assertIn("-DPORT_SPU_OPS_V3=ON", self.compila()[0])

    def test_nao_precisa_da_pasta_gpl_nem_do_asmjit(self):
        ext = self.root / "src" / "rpcs3_ext" / "3rdparty" / "asmjit" / "asmjit" / "src"
        ext.mkdir(parents=True)                           # mesmo que a pasta exista, o exe sem RPCS3 a ignora
        cfg, _ = self.compila()
        self.assertFalse(any("rpcs3_ext" in c for c in cfg))
        self.assertFalse((self.P["sdk"] / "third_party_gpl").exists())

    def test_volta_ao_exe_com_rpcs3_so_por_pedido(self):
        ext = self.root / "src" / "rpcs3_ext" / "3rdparty" / "asmjit" / "asmjit" / "src"
        ext.mkdir(parents=True)
        cfg, env = self.compila(LBPK_KIT_RPCS3="1")
        self.assertNotIn("PORT_NO_RPCS3", env)
        self.assertFalse(any(c.startswith("-DSPU_EXTRA_DIRS") for c in cfg))   # sozinho o CMake pega <SPU_DIR>/../lifted_rt
        self.assertTrue(any(c.startswith("-DRPCS3_SRC=") for c in cfg))

    def test_carimbo_muda_com_a_variante(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LBPK_KIT_RPCS3", None)
            a = kit._carimbo("compilar", "sha", self.root)
            os.environ["LBPK_KIT_RPCS3"] = "1"
            b = kit._carimbo("compilar", "sha", self.root)
        self.assertNotEqual(a, b)


if __name__ == "__main__":
    unittest.main()
