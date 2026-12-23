#!/usr/bin/env python3
"""lift_spu_tarefas.py -- lift das 25 tarefas SPU do EBOOT do LBP Karting (T-353: tirar o RPCS3 do exe).

As tarefas de taskset (ELFs de SPU dentro do EBOOT, entrada 0x3070) rodavam no SPU do RPCS3 (imagem 900). Este script:
  1. extrai os ELFs de SPU do EBOOT (tools/extract_spu_images.py do ps3recomp) para <saida>/elfs/;
  2. lifta cada um com tools/spu_lifter.py --auto-functions --symbol-prefix t353_NN_ -> <saida>/lifted_rt/t353_NN/;
  3. escreve <saida>/lifted_rt/t353_register.c: cada imagem registrada com image_id 100+NN
       - pela impressao digital de EXECUCAO conhecida (o jogo grava EAs nos dados da imagem antes de despacha-la: o fp
         do arquivo so bate em 3 das 25), e
       - pela impressao digital so do CODIGO (FNV-1a-64 dos segmentos PT_LOAD executaveis, spu_t353_register),
         que vale para as imagens cujo fp de execucao ainda nao foi visto.
O registro so tem efeito com a chave SPU_SEMRPCS3 no exe com RPCS3 (lista de fp curtos, ex. "E412,943F", ou "1"); no
exe sem RPCS3 (PORT_NO_RPCS3) as tarefas vao ao lift por padrao (SPU_SEMRPCS3=0 desliga = MISS).
Tudo em work/ fica fora do git (codigo gerado do jogo, AGENTS 6); so este script e versionado.
Uso: python scripts/lift_spu_tarefas.py --ps3recomp agents/lbpk-semrpcs3/ps3recomp [--saida work/spu/lifted_semrpcs3]
     [--so 8,11] [--so-registro]
"""
import argparse, glob, os, struct, subprocess, sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# worktree de sessao (.claude/worktrees/<x>): work/ e o da raiz do projeto
RAIZ = os.environ.get("PORT_ROOT") or RAIZ.split(os.sep + ".claude" + os.sep + "worktrees" + os.sep)[0]

# EBOOT # -> (fp de execucao visto nos logs, papel). docs/FILA_NATIVO.md, docs/T329_LEVEZA_SPU.md, docs/T353_SEM_RPCS3.md.
CONHECIDAS = {
    0: (0xFD619D7B0446D0B4, "Havok colisao"),
    2: (0x73B823DE4DB909BC, "Havok IA A*"),
    4: (0xD9CE186F8A2795E2, "terreno"),
    5: (0x45F39FBB0E264851, "terreno"),
    6: (0xBF44C66649C49D9A, "terreno SearchSplines"),
    7: (0x47D5A1964160CFCD, "ordenacao (modelos/luzes)"),
    8: (0x943F3CB99C9FBE02, "RenderQueueBuilder"),
    9: (0xBE635475028E59F7, "culling de luzes"),
    10: (0xDAB6DBD5D8D60F35, "ordenacao (modelos/luzes)"),
    11: (0xE4126E6759AA794E, "RenderQueueFlush (fila RSX)"),
    16: (0x84E5F34B9DE2079D, "PoseTask"),
    17: (0xE2E330D3C0C10035, "MultiMorph"),
    20: (0xECC480370C889455, "CullManager (oclusao)"),
    21: (0xDE3B2AAC85A47218, "decodificacao de vertices"),
    22: (0x6F006FB4638F23C9, "heap na LS"),
    23: (0x1C62E6B5950D78F6, "ParticleRenderUpdate"),
}


def fnv1a64(b, h=1469598103934665603):
    for x in b:
        h = ((h ^ x) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def code_fp(b):
    """FNV-1a-64 dos bytes de arquivo dos PT_LOAD com PF_X, na ordem dos cabecalhos (= spu_workload_code_fp)."""
    phoff = struct.unpack(">I", b[0x1C:0x20])[0]
    phentsize, phnum = struct.unpack(">HH", b[0x2A:0x2E])
    h = 1469598103934665603
    for i in range(phnum):
        t, off, va, pa, fs, ms, fl, al = struct.unpack(">8I", b[phoff + i * phentsize: phoff + i * phentsize + 32])
        if t == 1 and (fl & 1) and fs:
            h = fnv1a64(b[off:off + fs], h)
    return h


# Desvios para os nativos (runtime/spu/native/t353_ganchos.c), postos no codigo gerado. Antes moravam como stops do calco
# do RPCS3 (rpcs3_shim/shim_spurs_task.cpp). ("entrada", addr, funcao C): no inicio da funcao liftada de addr,
#   if (gancho(ctx)) SPU_RET(ctx);
# ("chamada", retorno, funcao C): na chamada indireta cujo retorno e `retorno` (texto unico spu_link(retorno)),
#   if (!gancho(ctx)) { spu_indirect_branch(ctx); spu_drain_call(ctx, retorno); }
GANCHOS = {
    "t353_11": [("entrada", 0x5BB0, "t353_e412_bucket_hook")],   # E412: balde nativo (SPU_E412_NATIVE)
    "t353_08": [("chamada", 0x43F0, "t353_943f_call_hook")],     # 943F: funcao de tarefa nativa (SPU_943F_NATIVE)
    "t353_20": [("entrada", 0x44A8, "t353_ecc4_noraster")],      # ECC4: SPU_ECC4_NORASTER (T-321)
}
# T-372 (lbpk-mt2): folhas nativas da E412 (PS3Descomp, runtime/spu/native/e412_nativo.c, SPU_E412_FOLHAS=1). Ficam
# FORA dos GANCHOS padrao ate o SDK com os simbolos estar no lbpk-int (senao o link dos builds antigos quebra); aplicar
# numa copia com tools/mt2/e412_ganchos.py ou juntar ao GANCHOS no proximo lift. ("salto", funcao, ancora, gancho C,
# destino): antes da 1a linha `ancora` da funcao (None = logo na entrada), nas copias normal e _z:
#   if (gancho(ctx)) { ctx->pc = destino; g_spu_trampoline_fn = <nome>_spu_func_<destino><suf>; return; }
GANCHOS_E412_FOLHAS = {
    "t353_11": [("entrada", 0x42A0, "t353_e412_cull_hook"),
                ("salto", 0x4A20, "ctx->gpr[9] = spu_ori(ctx->gpr[26], 0);", "t353_e412_conv_4a30", 0x4944),
                ("salto", 0x4CD8, None, "t353_e412_conv_4cd8", 0x4944)],
}
MARCA = "/* T-353 ganchos */"


def aplicar_ganchos(path, nome, ganchos):
    if not os.path.exists(path):
        return 0
    s = open(path, encoding="utf-8").read()
    if MARCA in s:
        return 0
    decl = MARCA + "\n" + "".join("extern int %s(spu_context*);\n" % (g[3] if g[0] == "salto" else g[2]) for g in ganchos)
    for g in ganchos:
        tipo, addr = g[0], g[1]
        if tipo == "salto":
            _, addr, ancora, fn, dest = g
            for suf in ("", "_z"):
                cab = "void %s_spu_func_%08X%s(spu_context* ctx) {\n" % (nome, addr, suf)
                if s.count(cab) != 1:
                    if suf and s.count(cab) == 0:
                        continue
                    print("ERRO gancho %s: funcao 0x%X%s nao achada (%d)" % (nome, addr, suf, s.count(cab)))
                    return 3
                i0 = s.index(cab) + len(cab)
                i1 = s.index("\n}\n", i0)
                ins = "        if (%s(ctx)) { ctx->pc = 0x%X; g_spu_trampoline_fn = %s_spu_func_%08X%s; return; }\n" % (fn, dest, nome, dest, suf)
                if ancora is None:
                    pos = i0
                else:
                    j = s.find("        " + ancora, i0, i1)
                    if j < 0:
                        print("ERRO gancho %s: ancora '%s' nao achada na 0x%X%s" % (nome, ancora, addr, suf))
                        return 3
                    pos = j
                s = s[:pos] + ins + s[pos:]
            print("%s: gancho salto 0x%X -> %s -> 0x%X" % (nome, addr, fn, dest))
            continue
        fn = g[2]
        if tipo == "entrada":
            for suf in ("", "_z"):   # _z: a copia AVX-512 do --avx512-twin, quando existe
                cab = "void %s_spu_func_%08X%s(spu_context* ctx) {\n" % (nome, addr, suf)
                if s.count(cab) != (1 if not suf else min(1, s.count(cab))):
                    print("ERRO gancho %s: funcao 0x%X%s nao achada (%d)" % (nome, addr, suf, s.count(cab)))
                    return 3
                s = s.replace(cab, cab + "        if (%s(ctx)) SPU_RET(ctx);\n" % fn)
        else:
            alvo = "spu_link(0x%X)" % addr
            velho = "spu_indirect_branch(ctx); spu_drain_call(ctx, 0x%X);" % addr
            linhas = s.split("\n")
            achou = [i for i, l in enumerate(linhas) if alvo in l and velho in l]
            twin = "spu_function_table_z_" in s
            if len(achou) != (2 if twin else 1):
                print("ERRO gancho %s: chamada com retorno 0x%X achada %d vezes" % (nome, addr, len(achou)))
                return 3
            for i in achou:
                linhas[i] = linhas[i].replace(velho, "if (!%s(ctx)) { %s }" % (fn, velho))
            s = "\n".join(linhas)
        print("%s: gancho %s 0x%X -> %s" % (nome, tipo, addr, fn))
    if "spu_function_table_z_" in s:
        cab = "void %s_spu_func_00003070(spu_context* ctx) {\n" % nome
        if s.count(cab) != 1:
            print("ERRO twin %s: entrada 0x3070 nao achada" % nome)
            return 3
        s = s.replace(cab, cab + "    SPU_TWIN_ENTER(%s_spu_func_00003070_z);\n" % nome)
        print("%s: entrada 0x3070 -> copia AVX-512 (_z) quando a CPU tem AVX-512F" % nome)
    s = s.replace('#include "spu_recomp.h"\n', '#include "spu_recomp.h"\n' + decl, 1)
    open(path, "w", encoding="utf-8", newline="\n").write(s)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ps3recomp", default=os.path.join(RAIZ, "src", "ps3recomp"))
    ap.add_argument("--eboot", default=os.path.join(RAIZ, "work", "eboot", "EBOOT_1.20.elf"))
    ap.add_argument("--saida", default=os.path.join(RAIZ, "work", "spu", "lifted_semrpcs3"))
    ap.add_argument("--so", default="", help="so estes numeros do EBOOT (virgula); os outros so entram no registro")
    ap.add_argument("--so-registro", action="store_true", help="nao lifta, so reescreve o registro")
    ap.add_argument("--twin", default="",
                    help="numeros do EBOOT liftados tambem com --avx512-twin (float exato por AVX-512, sem trocar o MXCSR)")
    ap.add_argument("--otimiza", default="",
                    help="T-356 p5: numeros do EBOOT liftados tambem com --promote-gprs --shufb-hoist (registradores do SPU em "
                         "locais C e shufb preparado fora dos lacos; mesmos bits, prova pelo oraculo)")
    ap.add_argument("--otimiza-flags", default="--promote-gprs --shufb-hoist",
                    help="flags do lifter para os numeros do --otimiza")
    ap.add_argument("--extras",default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "lift_spu_tarefas_extras.txt"),
                    help="funcoes que o --auto-functions nao acha (chamadas por ponteiro): linhas '<image_id> 0xEND' "
                         "(o formato do SPU_INTERP_MISSLOG; image_id = 100 + numero no EBOOT)")
    a = ap.parse_args()
    tools = os.path.join(a.ps3recomp, "tools")
    elfdir = os.path.join(a.saida, "elfs")
    rt = os.path.join(a.saida, "lifted_rt")
    os.makedirs(rt, exist_ok=True)
    if not glob.glob(os.path.join(elfdir, "spu_*.elf")):
        subprocess.check_call([sys.executable, os.path.join(tools, "extract_spu_images.py"), a.eboot, "--output", elfdir])
    elfs = sorted(glob.glob(os.path.join(elfdir, "spu_*.elf")))
    so = set(int(x) for x in a.so.split(",") if x)
    twin = set(int(x) for x in a.twin.split(",") if x)
    otim = set(int(x) for x in a.otimiza.split(",") if x)
    extras = {}
    if os.path.exists(a.extras):
        for ln in open(a.extras, encoding="utf-8"):
            ln = ln.split("#")[0].split()
            if len(ln) >= 2:
                extras.setdefault(int(ln[0].replace("img=", "")) - 100, set()).add(int(ln[1], 16))
    imgs = []
    for p in elfs:
        n = int(os.path.basename(p)[4:8])
        b = open(p, "rb").read()
        entry = struct.unpack(">I", b[0x18:0x1C])[0]
        nome = "t353_%02d" % n
        imgs.append((n, nome, entry, fnv1a64(b), code_fp(b), len(b)))
        if a.so_registro or (so and n not in so):
            continue
        cmd = [sys.executable, os.path.join(tools, "spu_lifter.py"), "--auto-functions", p,
               "--symbol-prefix", nome + "_", "-o", os.path.join(rt, nome),
               "--report", os.path.join(a.saida, nome + ".report.json")]
        if n in twin:
            cmd.append("--avx512-twin")
        if n in otim:
            cmd += a.otimiza_flags.split()
        if extras.get(n):
            cmd += ["--extra-funcs", ",".join("0x%X" % x for x in sorted(extras[n]))]
        r = subprocess.run(cmd, capture_output=True, text=True)
        cauda = (r.stdout + r.stderr).splitlines()[-2:]
        print("%s (#%d, %d B, entrada 0x%X): %s" % (nome, n, len(b), entry, " | ".join(cauda)))
        if r.returncode:
            print("ERRO no lifter (%d)" % r.returncode)
            return r.returncode
    todos = dict(GANCHOS)
    for n in twin:
        todos.setdefault("t353_%02d" % n, [])
    for nome, ganchos in todos.items():
        r = aplicar_ganchos(os.path.join(rt, nome, "spu_recomp.c"), nome, ganchos)
        if r:
            return r
    L = ["/* Gerado por scripts/lift_spu_tarefas.py (T-353) -- nao edite a mao. Tarefas SPU do EBOOT do LBP Karting",
         " * liftadas; registro por fp de execucao e por fp do codigo. Codigo gerado do jogo: fica em work/. */",
         "#include <stdint.h>", '#include "spu_workload.h"', "",
         "extern void spu_begin_image(int image_id);",
         ""]
    for n, nome, entry, ffp, cfp, tam in imgs:
        L += ["extern void %s_spu_func_%08X(spu_context*);" % (nome, entry), "extern void %s_spu_recomp_register(void);" % nome]
    L += ["", "__attribute__((constructor)) static void port_spu_register_t353_ctor(void)", "{"]
    for n, nome, entry, ffp, cfp, tam in imgs:
        exe = CONHECIDAS.get(n)
        L.append("    /* #%d %s, %d B, fp do arquivo 0x%016X */" % (n, exe[1] if exe else "(nao vista)", tam, ffp))
        L.append("    if (spu_semrpcs3_selected(0x%016XULL, \"%s\")) {" % (exe[0] if exe else 0, nome))
        L.append("        spu_begin_image(%d); %s_spu_recomp_register();" % (100 + n, nome))
        L.append('        spu_t353_register(0x%016XULL, 0x%016XULL, %s_spu_func_%08X, %d, "%s");'
                 % (exe[0] if exe else 0, cfp, nome, entry, 100 + n, nome))
        L.append("    }")
    L += ["    spu_begin_image(0);", "}", ""]
    open(os.path.join(rt, "t353_register.c"), "w", newline="\n").write("\n".join(L))
    print("escrito %s (%d imagens)" % (os.path.join(rt, "t353_register.c"), len(imgs)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
