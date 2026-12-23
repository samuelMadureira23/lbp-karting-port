#!/usr/bin/env python3
"""teste_tipado.py (T-273) -- prova fora do jogo do LIFT TIPADO (tools/spu_typed_lift.py) do job Vorbis do Wwise.

Gera o lift tipado, compila com um arnes minimo (sem o runtime do jogo: so os cabecalhos dos helpers) e compara cada
funcao com a REFERENCIA (spu_ref, interpretador escrito da ISA) sobre a LS inteira e os registradores que a funcao
devolve. Casos sinteticos, para funcoes que nao dependem do estado do decodificador:
  2D48  IMDCT            (entrada r3 = n, r4 = buffer)
  0030  leitor de bits   (entrada r3 = estado, r4 = quantos bits)
As outras funcoes so se provam com capturas reais do job (tools/wwise/prova_capturas.py).

Uso: python tools/wwise/teste_tipado.py [--casos N] [--inline] [--tempo]
"""
import os
import random
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oraculo as o
from teste_imdct import entrada

SDK = os.path.join(o.RAIZ, "agents", "lbpk-fable-wwise", "ps3recomp")
SAIDA = os.path.join(o.RAIZ, "work", "spu", "lifted_wwise", "tipado_teste")
RT = os.path.join(o.RAIZ, "work", "spu", "lifted_wwise", "lifted_rt")
T = os.path.join(o.RAIZ, "work", "spu_oraculo", "wwise", "t")
CLANG = r"C:\Program Files\LLVM\bin\clang.exe"

ARNES = r"""/* Arnes de teste do lift tipado (gerado por tools/wwise/teste_tipado.py). */
#define SPU_RZ_IMPL
#define TL_SELFTEST
#include "akt_typed.c"
#include <windows.h>
#ifndef g_spu_xfloat
int g_spu_xfloat = 2;
#endif
int g_spu_fdiag, g_spu_simd = 1, g_spu_wwsjob_image = 2, g_wws_code_probe, g_wws_read_probe;
unsigned long long g_spu_fnan;
void spu_halt(spu_context* c) { (void)c; fprintf(stderr, "HALT\n"); exit(3); }
void spu_stop(spu_context* c) { (void)c; fprintf(stderr, "STOP\n"); exit(3); }
u128 (spu_rdch)(spu_context* c, uint32_t ch) { (void)c; fprintf(stderr, "rdch %u\n", ch); exit(4); }
void (spu_wrch)(spu_context* c, uint32_t ch, u128 v) { (void)c; (void)v; fprintf(stderr, "wrch %u\n", ch); exit(4); }
static int chama(uint32_t e, spu_context* ctx)
{
    switch (e) {
@CASOS@
    }
    return -1;
}
/* tl_test <ls_in> <entrada hex> <regs "3=hex,4=hex"> <ls_out> <gpr_out> <fma3> [voltas] [rep] */
int main(int argc, char** argv)
{
    static uint8_t ls0[0x40000 + 64];
    static spu_context ctx;
    if (argc < 7) return 2;
    static u128 base[128]; const int de_captura = argv[3][0] == '@';   /* argv[1] = captura de 'run' (regs + LS) */
    FILE* f = fopen(argv[1], "rb"); if (!f) return 2;
    if (de_captura && (fseek(f, 40, SEEK_SET) || fread(base, 1, sizeof base, f) != sizeof base)) return 2;
    if (fread(ls0, 1, 0x40000, f) != 0x40000) return 2;
    fclose(f);
    const uint32_t e = (uint32_t)strtoul(argv[2], 0, 16);
    g_spu_fma3 = atoi(argv[6]);
#ifndef g_spu_rz
    g_spu_rz = 1;
#endif
    const int voltas = argc > 7 ? atoi(argv[7]) : 1, rep = argc > 8 ? atoi(argv[8]) : 1;
    ctx.ls = (uint8_t*)_aligned_malloc(0x40000 + 64, 64);
    if (tl_selftest(&ctx)) { fputs("SELFTEST ", stderr); return 5; }   /* os atalhos do lift tipado == helpers do lift */
    int nreg = 0, qual[16]; u128 valor[16];
    for (const char* p = argv[3]; *p && nreg < 16; ) {
        char* q; const unsigned long reg = strtoul(p, &q, 10); if (*q != '=') break;
        const uint32_t x = (uint32_t)strtoul(q + 1, &q, 16);       /* nas 4 palavras, como o oraculo.captura_run */
        qual[nreg] = (int)(reg & 127); for (int w = 0; w < 4; w++) valor[nreg]._u32[w] = x; nreg++;
        p = (*q == ',') ? q + 1 : q;
    }
    spu_rz_enter();
    double melhor = 1e30; int k = 0; LARGE_INTEGER a, b, fq; QueryPerformanceFrequency(&fq);
    for (int v = 0; v < voltas; v++) {
        memcpy(ctx.ls, ls0, 0x40000);
        QueryPerformanceCounter(&a);
        for (int r = 0; r < rep; r++) {
            if (de_captura) memcpy(ctx.gpr, base, sizeof base);
            for (int i = 0; i < nreg; i++) ctx.gpr[qual[i]] = valor[i];
            k = chama(e, &ctx);
        }
        QueryPerformanceCounter(&b);
        const double us = 1e6 * (double)(b.QuadPart - a.QuadPart) / (double)fq.QuadPart / rep; if (us < melhor) melhor = us;
    }
    spu_rz_leave();
    f = fopen(argv[4], "wb"); if (!f || fwrite(ctx.ls, 1, 0x40000, f) != 0x40000) return 2; fclose(f);
    f = fopen(argv[5], "wb"); if (!f || fwrite(ctx.gpr, 1, sizeof ctx.gpr, f) != sizeof ctx.gpr) return 2; fclose(f);
    printf("feito=%d us=%.3f\n", k, melhor);
    return 0;
}
"""


def pasta_do(job=None):
    return os.path.join(SAIDA, job["nome"]) if job else SAIDA


def gera_e_compila(inline, ganchos="0x30,0x2D48", job=None):
    """inline=False: funcoes fora de linha, gancho em todas. inline=True: cada gancho com a arvore inteira em linha
    (como o job inteiro no jogo); `ganchos` limita quais (compilar todos em linha leva ~1 min)."""
    # job: uma entrada de cadeia.jobs() (outro job da cadeia Ak); sem ele, o Vorbis (6AFF). Cada job na sua pasta.
    SAIDA = pasta_do(job)
    os.makedirs(SAIDA, exist_ok=True)
    bin_ = job["bin"] if job else os.path.join(o.RAIZ, "work", "spu", "jobs", "job_6aff.bin")
    subprocess.check_call([sys.executable, os.path.join(SDK, "tools", "spu_typed_lift.py"), bin_, "--code-end",
                           hex(job["code_end"]) if job else "0x5708",
                           "--prefix", "akt_", "--env", "SPU_WWISE_TYPED", "--lift-header",
                           (job["nome"] + "o" if job else "job_6affo") + "/spu_recomp.h",
                           "-o", SAIDA] + (["--hooks", ganchos] if inline and ganchos else []), stdout=subprocess.DEVNULL)
    casos = []
    for l in open(os.path.join(SAIDA, "akt_hooks.txt")):
        e, nome = l.split()[:2]
        casos.append("    case 0x%s: { extern int %s(spu_context*); return %s(ctx); }" % (e, nome, nome))
    open(os.path.join(SAIDA, "tl_test.c"), "w", newline="\n").write(ARNES.replace("@CASOS@", "\n".join(casos)))
    exe = os.path.join(SAIDA, "tl_test_inline.exe" if inline else "tl_test.exe")
    # as mesmas chaves do build do jogo para o codigo SPU (src/lbpk/CMakeLists.txt: PORT_SPU_LEAN + FMODE_FIXED)
    cmd = [CLANG, "-O2", "-msse4.1", "-DSPU_USE_DISPATCH_MT", "-DSPU_SIMD_FORCE", "-DSPU_LS_NODIAG", "-DSPU_FMODE_FIXED",
           "-D_CRT_SECURE_NO_WARNINGS", "-Wno-unused-label", "-Wno-unused-function",
           "-I", os.path.join(SDK, "runtime", "spu"), "-I", RT, "-I", SAIDA, os.path.join(SAIDA, "tl_test.c"), "-o", exe]
    if not inline:
        cmd.insert(1, "-DTL_FN=static __attribute__((noinline))")
    subprocess.check_call(cmd)
    return exe


def roda(exe, ls, entrada_pc, regs, fma3=1, voltas=1, rep=1):
    os.makedirs(T, exist_ok=True)
    pin, pout, pg = os.path.join(T, "tl.ls0"), os.path.join(T, "tl.ls1"), os.path.join(T, "tl.gpr")
    open(pin, "wb").write(ls)
    env = dict(os.environ)
    env["SPU_WWISE_TYPED"] = "1"
    r = subprocess.run([exe, pin, "%X" % entrada_pc, ",".join("%d=%X" % kv for kv in regs.items()), pout, pg, str(fma3),
                        str(voltas), str(rep)], capture_output=True, text=True, env=env)
    if r.returncode:
        return None, None, r.stdout + r.stderr
    g = open(pg, "rb").read()
    return open(pout, "rb").read(), [struct.unpack_from("<4I", g, i * 16) for i in range(128)], r.stdout.strip()


def roda_cap(exe, captura, entrada_pc, fma3=1, voltas=1):
    """A funcao tipada sobre uma captura de 'run' (registradores inteiros + LS): (ls, gpr, texto)."""
    os.makedirs(T, exist_ok=True)
    pout, pg = os.path.join(T, "tl.ls1"), os.path.join(T, "tl.gpr")
    env = dict(os.environ)
    env["SPU_WWISE_TYPED"] = "1"
    r = subprocess.run([exe, captura, "%X" % entrada_pc, "@", pout, pg, str(fma3), str(voltas), "1"],
                       capture_output=True, text=True, env=env)
    if r.returncode:
        return None, None, r.stdout + r.stderr
    g = open(pg, "rb").read()
    return open(pout, "rb").read(), [struct.unpack_from("<4I", g, i * 16) for i in range(128)], r.stdout.strip()


def main():
    casos = 2
    for i, a in enumerate(sys.argv):
        if a == "--casos":
            casos = int(sys.argv[i + 1])
    inline = "--inline" in sys.argv
    exe = gera_e_compila(inline)
    rnd = random.Random(273)
    falhas = []
    tot = ok = 0
    # IMDCT (2D48): LS inteira
    for n in (64, 256, 1024, 2048):
        for tipo in ("uniforme", "zeros", "bits", "pequeno", "grande", "espectro"):
            for c in range(casos):
                buf = rnd.choice((0x10000, 0x20000, 0x3F000 - 2 * n - 0x40)) & ~15
                ls = o.ls_do_job()
                ls[0x8030:] = rnd.randbytes(o.LS_SIZE - 0x8030)
                w = entrada(tipo, n, rnd)
                struct.pack_into(">%dI" % len(w), ls, buf, *w)
                regs = {0: 0x20, 1: 0x3F800, 3: n, 4: buf}
                cap = os.path.join(T, "tl.rep")
                o.captura_run(cap, 0x2D48, regs, bytes(ls))
                ref, g, j, _ = o.roda_ref(cap, [0x20])
                for fma3 in (1, 0):
                    nat, gn, txt = roda(exe, bytes(ls), 0x2D48, regs, fma3)
                    tot += 1
                    if nat == ref:
                        ok += 1
                    else:
                        d = [k for k in range(0, o.LS_SIZE, 4) if nat is None or nat[k:k + 4] != ref[k:k + 4]]
                        falhas.append(("imdct", n, tipo, fma3, txt, len(d), ["%05X" % k for k in d[:4]]))
    print("IMDCT tipada x referencia: %d/%d iguais (LS inteira)" % (ok, tot))
    # leitor de bits (0030): estado em 3 quadwords (+0 bit, +0x10 resto, +0x20 ponteiro), LS inteira + r3
    tot2 = ok2 = 0
    for c in range(60 * casos):
        ls = o.ls_do_job()
        ls[0x8030:] = rnd.randbytes(o.LS_SIZE - 0x8030)
        st = 0x9000 + 0x10 * rnd.randrange(64)
        ptr = 0x10000 + rnd.randrange(0x2000)
        bit = rnd.randrange(8)
        resto = rnd.randrange(1, 4000)
        # as outras palavras dos quadwords de estado ficam com o residuo (o original as recalcula e regrava)
        struct.pack_into(">I", ls, st, bit)
        struct.pack_into(">I", ls, st + 0x10, resto)
        struct.pack_into(">I", ls, st + 0x20, ptr)
        nb = rnd.randrange(0, 33) if c % 7 else rnd.choice((0, 1, 31, 32))
        regs = {0: 0x20, 1: 0x3F800, 3: st, 4: nb}
        cap = os.path.join(T, "tl.rep")
        o.captura_run(cap, 0x30, regs, bytes(ls))
        ref, g, j, _ = o.roda_ref(cap, [0x20])
        nat, gn, txt = roda(exe, bytes(ls), 0x30, regs)
        tot2 += 1
        if nat == ref and gn is not None and gn[3][0] == g[3][0]:
            ok2 += 1
        else:
            falhas.append(("bits", nb, bit, txt, "r3 ref=%08X nat=%s" % (g[3][0], gn and "%08X" % gn[3][0])))
    print("leitor de bits tipado x referencia: %d/%d iguais (LS inteira + r3)" % (ok2, tot2))
    for f in falhas[:10]:
        print("  FALHA", f)
    if "--tempo" in sys.argv:
        for n in (256, 2048):
            ls = o.ls_do_job()
            w = entrada("uniforme", n, rnd)
            struct.pack_into(">%dI" % len(w), ls, 0x10000, *w)
            _, _, txt = roda(exe, bytes(ls), 0x2D48, {0: 0x20, 1: 0x3F800, 3: n, 4: 0x10000}, 1, voltas=2000)
            print("  tempo IMDCT tipada n=%d: %s" % (n, txt))
        ls = o.ls_do_job()
        ls[0x10000:0x20000] = rnd.randbytes(0x10000)
        struct.pack_into(">I", ls, 0x9000, 0)
        struct.pack_into(">I", ls, 0x9010, 0x8000)
        struct.pack_into(">I", ls, 0x9020, 0x10000)
        _, _, txt = roda(exe, bytes(ls), 0x30, {0: 0x20, 1: 0x3F800, 3: 0x9000, 4: 7}, 1, voltas=200, rep=20000)
        print("  tempo leitor de bits tipado (7 bits): %s" % txt)
    return 0 if (ok == tot and ok2 == tot2) else 1


if __name__ == "__main__":
    sys.exit(main())
