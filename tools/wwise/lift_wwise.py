#!/usr/bin/env python3
"""lift_wwise.py (T-273) -- o job Vorbis do Wwise (6AFF0CB1AB0BB036) fora da SPU emulada, em duas etapas opt-in.

Etapa A: o MESMO binario liftado de novo com os passes que o lifter ja tem e o lift dos jobs nao usa
         (--merge-chunks --promote-gprs --shufb-hoist), como imagem alternativa (id 56, prefixo job_6affo_).
Etapa B: folhas nativas (runtime/spu/spu_hle_akvorbis.c) chamadas na entrada das funcoes do lift alternativo.

Nada disto troca o lift de sempre: a imagem alternativa so roda com SPU_WWISE_FAST=1 (spu_workload_register_alt),
e as folhas nativas so com SPU_WWISE_NATIVE=1 alem disso.

Saida (codigo gerado do jogo: fora do git):
  work/spu/lifted_wwise/lifted/      copia de work/spu/lifted (o SPU_DIR deste build)
  work/spu/lifted_wwise/lifted_rt/   job_6affo/spu_recomp.{c,h} + wwise_register.c (o CMake do jogo pega <SPU_DIR>/../lifted_rt)
Uso:
  python tools/wwise/lift_wwise.py [--ps3recomp agents/lbpk-fable-wwise/ps3recomp] [--sem-nativo]
  set SPU_DIR=<raiz>\\work\\spu\\lifted_wwise\\lifted  &&  scripts\\build.bat Release lbpk-fable-wwise
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FP = 0x6AFF0CB1AB0BB036
TAM = 32800
CODE_END = 0x5708
IMG = 56                      # 40..53 sao os jobs de sempre; 56 & 31 = 24 nao colide nas mascaras de diagnostico
PREF = "job_6affo_"

# Folhas nativas: endereco de entrada da funcao SPU -> funcao C de runtime/spu/spu_hle_akvorbis.c.
# Cada uma devolve 1 (fez tudo o que a funcao SPU faria ate o `bi $lr`) ou 0 (nao mexeu em nada: segue o lift).
NATIVAS = {
    0x2D48: "spu_akv_imdct",      # IMDCT in-place (tools/wwise/gera_nativo.py; prova: tools/wwise/teste_imdct.py)
}
NATIVAS_REGS = {0x2D48: "3,4"}    # registradores de entrada de cada folha (para o lift tipado chama-la)

# Etapa C: lift TIPADO (tools/spu_typed_lift.py do ps3recomp), ligado por SPU_WWISE_TYPED alem do SPU_WWISE_FAST.
#   akt_: funcoes fora de linha, gancho em TODA funcao (SPU_WWISE_TYPED=<lista hex de entradas>, para isolar uma);
#   akj_: o job inteiro numa funcao so, gancho na entrada 0 (SPU_WWISE_TYPED=job).
TIPADOS = [("akt_", "SPU_WWISE_TYPED", "", True), ("akj_", "SPU_WWISE_TYPED_JOB", "0x0", False)]


def fnv1a64(b):
    h = 1469598103934665603
    for x in b:
        h = ((h ^ x) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def gera_cadeia(tools, rt):
    """Os outros jobs da cadeia Ak (tools/wwise/cadeia.py): imagem alternativa = a mesma traducao do lift de sempre
    (sem passes novos), com o lift tipado do job inteiro na cabeca da funcao de entrada."""
    import cadeia
    linhas, decl = [], []
    for j in cadeia.jobs():
        b = open(j["bin"], "rb").read()
        if len(b) != j["tam"] or fnv1a64(b) != j["fp"]:
            sys.exit("%s.bin nao confere com a tabela (fp %016X, %d bytes)" % (j["nome"], fnv1a64(b), len(b)))
        pasta = j["nome"] + "o"
        out = os.path.join(rt, pasta)
        os.makedirs(out, exist_ok=True)
        cmd = [sys.executable, os.path.join(tools, "spu_lifter.py"), "--auto-functions", j["elf"], "--symbol-prefix",
               j["pref_lift"], "-o", out]
        if j["ce_lift"]:
            cmd += ["--code-end", hex(j["ce_lift"])]
        subprocess.check_call(cmd, stdout=subprocess.DEVNULL)
        cmd = [sys.executable, os.path.join(tools, "spu_typed_lift.py"), j["bin"], "--code-end", hex(j["code_end"]),
               "--prefix", j["pref_tip"], "--env", "SPU_WWISE_TYPED_JOB", "--lift-header", pasta + "/spu_recomp.h",
               "--name", j["pref_tip"] + "typed_register.c", "--hooks", "0x0", "-o", rt]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            sys.exit("%s: lift tipado falhou: %s" % (j["nome"], (r.stdout + r.stderr)[-300:]))
        print("  %s: %s" % (j["nome"], r.stdout.splitlines()[0]))
        cpath = os.path.join(out, "spu_recomp.c")
        src = open(cpath, encoding="utf-8").read()
        cab = "void %sspu_func_00000000(spu_context* ctx) {\n" % j["pref_lift"]
        alvo = '#include "../../runtime/spu/spu_helpers.h"\n'
        if src.count(cab) != 1 or alvo not in src:
            sys.exit("%s: nao achei a funcao de entrada ou o include dos helpers no lift" % j["nome"])
        gancho = "%shook_00000" % j["pref_tip"]
        # SPU_WWISE_TYPED_SKIP=<curto>,<curto>: este job fica no lift comum (isolar um job que divirja).
        src = src.replace(cab, cab + (
            "        { static int _sk = -1; if (_sk < 0) { const char* _e = getenv(\"SPU_WWISE_TYPED_SKIP\"); "
            "_sk = (_e && strstr(_e, \"%s\")) ? 1 : 0; }\n"
            "          if (!_sk) { int _k = %s(ctx); if (_k == 1) SPU_RET(ctx); if (_k) return; } }\n") % (j["curto"], gancho), 1)
        src = src.replace(alvo, alvo + "#include <stdlib.h>\n#include <string.h>\nextern int %s(spu_context* ctx);\n" % gancho, 1)
        open(cpath, "w", encoding="utf-8", newline="\n").write(src)
        decl.append("extern void %sspu_func_00000000(spu_context*);\nextern void %sspu_recomp_register(void);"
                    % (j["pref_lift"], j["pref_lift"]))
        linhas.append("    spu_begin_image(%d); %sspu_recomp_register(); spu_begin_image(0);\n"
                      "    spu_workload_register_alt(0x%016XULL, %sspu_func_00000000, %d, \"%s\", \"SPU_WWISE_FAST\");"
                      % (j["alt"], j["pref_lift"], j["fp"], j["pref_lift"], j["alt"], pasta))
    reg = ("/* Gerado por tools/wwise/lift_wwise.py (T-273) -- nao edite a mao.\n"
           " * Lifts alternativos dos outros jobs da cadeia Ak/Wwise (porta do lift tipado), so com SPU_WWISE_FAST=1. */\n"
           "#include <stdint.h>\n#include <stdlib.h>\n#include \"spu_workload.h\"\n\nextern void spu_begin_image(int image_id);\n"
           + "\n".join(decl) + "\n\n#if defined(__clang__) || defined(__GNUC__)\n__attribute__((constructor))\n#endif\n"
           "static void port_spu_register_ak_chain_alt(void)\n{\n"
           "    /* So com a chave: uma imagem a mais na tabela de funcoes liftadas alonga a cadeia do spu_lookup (um por\n"
           "     * retorno de funcao SPU) de TODOS os jobs. Sem a chave o exe fica igual ao de sempre. */\n"
           "    const char* e = getenv(\"SPU_WWISE_FAST\"); if (!e || e[0] != '1' || e[1]) return;\n"
           + "\n".join(linhas) + "\n}\n")
    open(os.path.join(rt, "cadeia_register.c"), "w", encoding="utf-8", newline="\n").write(reg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sem-cadeia", action="store_true", help="so o job Vorbis (6AFF), sem os outros jobs da cadeia Ak")
    ap.add_argument("--ps3recomp", default=os.path.join(RAIZ, "agents", "lbpk-fable-wwise", "ps3recomp"))
    ap.add_argument("--saida", default=os.path.join(RAIZ, "work", "spu", "lifted_wwise"))
    ap.add_argument("--sem-nativo", action="store_true", help="nao poe os ganchos das folhas nativas")
    ap.add_argument("--sem-tipado", action="store_true", help="nao gera o lift tipado")
    a = ap.parse_args()
    tools = os.path.join(a.ps3recomp, "tools")
    binp = os.path.join(RAIZ, "work", "spu", "jobs", "job_6aff.bin")
    elfp = os.path.join(RAIZ, "work", "spu", "jobs", "job_6aff.elf")
    b = open(binp, "rb").read()
    if len(b) != TAM or fnv1a64(b) != FP:
        sys.exit("job_6aff.bin nao e o 6AFF0CB1AB0BB036 de 32800 bytes (fp %016X, %d bytes)" % (fnv1a64(b), len(b)))

    stock = os.path.join(a.saida, "lifted")
    if os.path.isdir(stock):
        shutil.rmtree(stock)
    shutil.copytree(os.path.join(RAIZ, "work", "spu", "lifted"), stock)

    rt = os.path.join(a.saida, "lifted_rt")
    out = os.path.join(rt, "job_6affo")
    os.makedirs(out, exist_ok=True)
    cmd = [sys.executable, os.path.join(tools, "spu_lifter.py"), "--auto-functions", elfp, "--symbol-prefix", PREF,
           "-o", out, "--code-end", hex(CODE_END), "--merge-chunks", "--promote-gprs", "--shufb-hoist",
           "--report", os.path.join(rt, "job_6affo.report.json")]
    print(" ".join(cmd))
    subprocess.check_call(cmd)

    cpath = os.path.join(out, "spu_recomp.c")
    src = open(cpath, encoding="utf-8").read()
    postos = []
    if not a.sem_nativo:
        decl = []
        for addr, fn in sorted(NATIVAS.items()):
            cab = "void %sspu_func_%08X(spu_context* ctx) {\n" % (PREF, addr)
            if src.count(cab) != 1:
                sys.exit("entrada %05X: esperava 1 funcao, achei %d" % (addr, src.count(cab)))
            decl.append("extern int %s(spu_context* ctx);" % fn)
            # Na entrada os registradores ainda estao no ctx (as locais do --promote-gprs sao carregadas depois).
            # A folha le a propria chave (SPU_WWISE_NATIVE) e devolve 0 quando desligada ou quando recusa o caso.
            src = src.replace(cab, cab + "        if (%s(ctx)) SPU_RET(ctx);\n" % fn, 1)
            postos.append("%05X->%s" % (addr, fn))
        if postos:
            alvo = '#include "../../runtime/spu/spu_helpers.h"\n'
            if alvo not in src:
                sys.exit("nao achei o include dos helpers no lift")
            src = src.replace(alvo, alvo + "\n".join(decl) + "\n", 1)
            open(cpath, "w", encoding="utf-8", newline="\n").write(src)

    if postos:
        import gera_nativo
        gera_nativo.gera(a.ps3recomp, rt)

    if not a.sem_tipado:
        src = open(cpath, encoding="utf-8").read()
        decl = []
        for pref, env, hooks, fora in TIPADOS:
            cmd = [sys.executable, os.path.join(tools, "spu_typed_lift.py"), binp, "--code-end", hex(CODE_END), "--prefix", pref,
                   "--env", env, "--lift-header", "job_6affo/spu_recomp.h", "--name", pref + "typed_register.c", "-o", rt]
            if hooks:
                cmd += ["--hooks", hooks]
            if fora:
                cmd.append("--noinline")
            if not a.sem_nativo:
                for addr, fn in sorted(NATIVAS.items()):
                    cmd += ["--native", "0x%X=%s:%s" % (addr, fn, NATIVAS_REGS[addr])]
            print(" ".join(cmd))
            subprocess.check_call(cmd)
            for l in open(os.path.join(rt, pref + "hooks.txt")):
                e, nome = l.split()[:2]
                cab = "void %sspu_func_%08X(spu_context* ctx) {\n" % (PREF, int(e, 16))
                if src.count(cab) != 1:
                    sys.exit("gancho tipado %s: esperava 1 funcao do lift, achei %d" % (e, src.count(cab)))
                decl.append("extern int %s(spu_context* ctx);" % nome)
                # 1 = a funcao inteira foi feita (retorna como o `bi $lr`); 2 = parou num stop/halt (ja sinalizado).
                # O gancho posto por ultimo fica primeiro: o do job inteiro (akj_) antes do da funcao (akt_).
                src = src.replace(cab, cab + "        { int _k = %s(ctx); if (_k == 1) SPU_RET(ctx); if (_k) return; }\n" % nome, 1)
                postos.append("%s->%s" % (e, nome))
        alvo = '#include "../../runtime/spu/spu_helpers.h"\n'
        src = src.replace(alvo, alvo + "\n".join(decl) + "\n", 1)
        open(cpath, "w", encoding="utf-8", newline="\n").write(src)

    reg = """/* Gerado por tools/wwise/lift_wwise.py (T-273) -- nao edite a mao.
 * Lift alternativo do job Vorbis do Wwise (6AFF0CB1AB0BB036): mesmos bytes, imagem %(img)d, so com SPU_WWISE_FAST=1. */
#include <stdint.h>
#include <stdlib.h>
#include "spu_workload.h"

extern void spu_begin_image(int image_id);
extern void %(pref)sspu_func_00000000(spu_context*);
extern void %(pref)sspu_recomp_register(void);

#if defined(__clang__) || defined(__GNUC__)
__attribute__((constructor))
#endif
static void port_spu_register_wwise_alt(void)
{
    /* So com a chave: uma imagem a mais na tabela de funcoes liftadas alonga a cadeia do spu_lookup (um por
     * retorno de funcao SPU) de TODOS os jobs. Sem a chave o exe fica igual ao de sempre. */
    const char* e = getenv("SPU_WWISE_FAST"); if (!e || e[0] != '1' || e[1]) return;
    spu_begin_image(%(img)d); %(pref)sspu_recomp_register(); spu_begin_image(0);
    spu_workload_register_alt(0x%(fp)016XULL, %(pref)sspu_func_00000000, %(img)d, "job_6affo", "SPU_WWISE_FAST");
}
""" % {"img": IMG, "pref": PREF, "fp": FP}
    open(os.path.join(rt, "wwise_register.c"), "w", encoding="utf-8", newline="\n").write(reg)
    if not a.sem_cadeia and not a.sem_tipado:
        gera_cadeia(tools, rt)
    print("ok: %s (ganchos nativos: %s)" % (rt, ", ".join(postos) or "nenhum"))


if __name__ == "__main__":
    main()
