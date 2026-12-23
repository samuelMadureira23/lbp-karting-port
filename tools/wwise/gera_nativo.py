#!/usr/bin/env python3
"""gera_nativo.py (T-273) -- gera as folhas nativas do job Vorbis do Wwise (6AFF0CB1AB0BB036) a partir do binario do
jogo do usuario, com tools/spu_lane_native.py (traducao "por lane": SSE, embaralhamentos em tempo de compilacao).

Saida (codigo derivado do jogo: fica em work/, fora do git):
  work/spu/lifted_wwise/lifted_rt/akv_imdct_body.inc     corpo da IMDCT (0x2D50..0x3A98)
  work/spu/lifted_wwise/lifted_rt/akv_native_register.c  as folhas + a chave SPU_WWISE_NATIVE
Folhas:
  spu_akv_imdct  (entrada 0x2D48): IMDCT in-place de n/2 floats, n = 64..2048. Recusa (devolve 0, nada escrito) fora disso.
"""
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FP = 0x6AFF0CB1AB0BB036

# 0x3430..0x34F4 e 0x37AC..0x381C: a permutacao de bit-reversal. O original le a tabela de 16 bytes em 0x5A20 com
# rotqby desalinhado e troca duas entradas de 8 bytes com shlqby/rotqmby/selb sobre 4 quadwords; os bytes vizinhos sao
# regravados com o mesmo valor. O efeito e trocar as entradas de 8 bytes em p9 e p10 quando p9 > p10.
BITREV = """    { /* bit-reversal das n/4 entradas de 8 bytes (0x3430..0x34F4, troca em 0x37AC..0x381C) */
        static const uint8_t rev4[16] = { 0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15 };
        uint32_t p9 = i44, idx = 0;
        do {
            const uint32_t rev12 = ((uint32_t)rev4[idx & 15] << 8) | ((uint32_t)rev4[(idx >> 4) & 15] << 4) | rev4[(idx >> 8) & 15];
            p9 -= 8; idx++;
            const uint32_t p10 = i32 + (sln_rotma(rev12, 0u - i39) << 2);
            if (p9 > p10) {
                uint64_t x, y;
                memcpy(&x, ls + (p10 & 0x3FFFFu), 8); memcpy(&y, ls + (p9 & 0x3FFFFu), 8);
                memcpy(ls + (p10 & 0x3FFFFu), &y, 8); memcpy(ls + (p9 & 0x3FFFFu), &x, 8);
            }
        } while (p9 > i32);
    }
"""

MOLDE = r"""/* Gerado por tools/wwise/gera_nativo.py (T-273) -- nao edite a mao; derivado do binario do jogo, fora do git.
 * Folhas nativas do job Vorbis do Wwise (@FP@). So rodam com SPU_WWISE_FAST=1 e SPU_WWISE_NATIVE=1. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <xmmintrin.h>

#define SLN_FMA3 1
#include "spu_lane_native.h"
SLN_TARGET static __attribute__((noinline)) void akv_imdct_fma3(uint8_t* ls, uint32_t n, uint32_t buf, uint32_t parar)
{
#include "akv_imdct_body.inc"
L_ret:;
L_bad:;
}
#undef SLN_FMA3
#define SLN_FMA3 0
#include "spu_lane_native.h"
SLN_TARGET static __attribute__((noinline)) void akv_imdct_sse(uint8_t* ls, uint32_t n, uint32_t buf, uint32_t parar)
{
#include "akv_imdct_body.inc"
L_ret:;
L_bad:;
}

@CONSTS@
/* n = tamanho do bloco (potencia de 2), buf = LSA de n/2 floats big-endian, alinhado em 16. Devolve 1 = feito. */
static int akv_imdct(uint8_t* ls, uint32_t n, uint32_t buf, int fma3, uint32_t parar)
{
    if (n < 64u || n > 2048u || (n & (n - 1u))) return 0;            /* 4096/8192 usam tabelas interpoladas: ficam no lift */
    if ((buf & 15u) || buf < @FIM@u || buf > 0x40000u - 2u * n - 32u) return 0;   /* fora da imagem e dentro da LS */
    /* Nenhuma lane pode chegar ao expoente 255 nem estourar: a entrada tem de ter |x| < 2^64 (o ganho da
     * transformada e limitado por n). Um valor fora disso e conta do caminho exato do lift. */
    {
        const __m128i lim = _mm_set1_epi32(0x5F800000 - 1), em = _mm_set1_epi32(0x7FFFFFFF);
        __m128i ruim = _mm_setzero_si128();
        for (uint32_t o = 0; o < 2u * n; o += 16)
            ruim = _mm_or_si128(ruim, _mm_cmpgt_epi32(_mm_and_si128(sln_bswap(_mm_loadu_si128((const __m128i*)(ls + buf + o))), em), lim));
        if (_mm_movemask_epi8(ruim)) return 0;
    }
    /* As constantes da imagem que o codigo nativo traz embutidas (mascaras de embaralhamento e floats lidos por lqr)
     * tem de estar na LS como no binario: se o job as tiver mudado, o caso e do lift. */
    for (unsigned k = 0; k < sizeof akv_k_addr / sizeof akv_k_addr[0]; k++)
        if (memcmp(ls + akv_k_addr[k], akv_k_bytes[k], 16)) return 0;
    const unsigned csr = _mm_getcsr();
    _mm_setcsr(0xFFC0u);                                             /* tudo mascarado | RZ | FTZ | DAZ (o SPU_RZ_CSR) */
    if (fma3) akv_imdct_fma3(ls, n, buf, parar); else akv_imdct_sse(ls, n, buf, parar);
    _mm_setcsr(csr);
    return 1;
}

#ifdef AKV_STANDALONE
/* Teste fora do jogo: akv_test <ls_entrada> <n> <buf> <ls_saida> <fma3 0|1> [parar_pc] [voltas] */
#include <stdio.h>
#include <windows.h>
int main(int argc, char** argv)
{
    static uint8_t ls[0x40000 + 64], ls0[0x40000 + 64];
    if (argc < 6) return 2;
    FILE* f = fopen(argv[1], "rb"); if (!f || fread(ls0, 1, 0x40000, f) != 0x40000) return 2; fclose(f);
    const uint32_t n = (uint32_t)strtoul(argv[2], 0, 0), buf = (uint32_t)strtoul(argv[3], 0, 0);
    const int fma3 = atoi(argv[5]); const uint32_t parar = argc > 6 ? (uint32_t)strtoul(argv[6], 0, 16) : 0;
    const int voltas = argc > 7 ? atoi(argv[7]) : 1;
    int feito = 0; LARGE_INTEGER a, b, fq; QueryPerformanceFrequency(&fq);
    double melhor = 1e30;
    for (int v = 0; v < voltas; v++) {
        memcpy(ls, ls0, 0x40000);
        QueryPerformanceCounter(&a); feito = akv_imdct(ls, n, buf, fma3, parar); QueryPerformanceCounter(&b);
        const double us = 1e6 * (double)(b.QuadPart - a.QuadPart) / (double)fq.QuadPart; if (us < melhor) melhor = us;
    }
    f = fopen(argv[4], "wb"); if (!f || fwrite(ls, 1, 0x40000, f) != 0x40000) return 2; fclose(f);
    printf("feito=%d us=%.2f\n", feito, melhor);
    return 0;
}
#else
#include <stdio.h>
#include "spu_context.h"
extern int g_spu_fma3;
/* Entrada 0x2D48 do job: r3 = n, r4 = buffer. A funcao original nao usa a pilha nem devolve valor. */
int spu_akv_imdct(spu_context* ctx)
{
    static int on = -1;
    static volatile long feitas, recusadas;      /* L-SPU-012: a folha so vale se RODA; o log conta as entradas */
    if (on < 0) { const char* e = getenv("SPU_WWISE_NATIVE"); on = (e && e[0] == '1') ? 1 : 0; }
    if (!on) return 0;
    const int r = akv_imdct(ctx->ls, ctx->gpr[3]._u32[0], ctx->gpr[4]._u32[0], g_spu_fma3, 0);
    const long k = r ? ++feitas : ++recusadas;
    if (k == 1 || k == 1000 || k == 100000 || k == 1000000)
        fprintf(stderr, "[akv] imdct nativa: %ld feitas, %ld recusadas (n=%u buf=%05X fma3=%d)\n", (long)feitas, (long)recusadas,
                ctx->gpr[3]._u32[0], ctx->gpr[4]._u32[0], g_spu_fma3);
    return r;
}
#endif
"""


def gera(sdk=None, rt=None):
    sdk = sdk or os.path.join(RAIZ, "agents", "lbpk-fable-wwise", "ps3recomp")
    sys.path.insert(0, os.path.join(sdk, "tools"))
    import spu_lane_native as sln
    img = open(os.path.join(RAIZ, "work", "spu", "jobs", "job_6aff.bin"), "rb").read()
    # Sem --instala a saida vai para uma pasta de teste: a lifted_rt e a do build, e so recebe folha ja provada.
    rt = rt or os.path.join(RAIZ, "work", "spu", "lifted_wwise", "nativo_teste")
    os.makedirs(rt, exist_ok=True)
    body, info = sln.translate(
        img, 0x2D50, 0x3A98,
        overrides={0x3430: (0x34F8, BITREV), 0x37AC: (0x3A98, "")},
        bad_targets={0x3820, 0x39F0},
        init={3: ("i", "n"), 4: ("i", "buf"), 5: ("i", "0x2D50u"), 79: ("i", "0x2D50u")})
    # a tabela de bit-reversal de 4 bits (0x5A20) esta embutida a mao no BITREV: entra na mesma conferencia
    if list(img[0x5A20:0x5A30]) != [0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15]:
        sys.exit("a tabela em 0x5A20 nao e a de bit-reversal de 4 bits")
    info["consts"].append((0x5A20, bytes(img[0x5A20:0x5A30])))
    consts = "static const uint32_t akv_k_addr[] = { %s };\nstatic const uint8_t akv_k_bytes[][16] = {\n%s\n};" % (
        ", ".join("0x%X" % k for k, _ in info["consts"]),
        ",\n".join("    { %s }" % ", ".join("0x%02X" % x for x in b) for _, b in info["consts"]))
    # `parar`: so para o teste por etapa (para na entrada do pc dado, como o --fim-pc da referencia).
    linhas = []
    for l in body.splitlines():
        linhas.append(l)
        if l.startswith("L_") and l.endswith(":;"):
            linhas.append("    if (parar == 0x%su) goto L_ret;" % l[2:7])
    open(os.path.join(rt, "akv_imdct_body.inc"), "w", encoding="utf-8", newline="\n").write("\n".join(linhas) + "\n")
    open(os.path.join(rt, "akv_native_register.c"), "w", encoding="utf-8", newline="\n").write(
        MOLDE.replace("@FP@", "%016X" % FP).replace("@FIM@", "0x%X" % len(img)).replace("@CONSTS@", consts))
    print("ok: IMDCT %d linhas, %d inteiros, %d vetores" % (info["lines"], len(info["ints"]), len(info["vecs"])))
    return rt


if __name__ == "__main__":
    sdk = None
    for i, a in enumerate(sys.argv):
        if a == "--ps3recomp":
            sdk = sys.argv[i + 1]
    gera(sdk, os.path.join(RAIZ, "work", "spu", "lifted_wwise", "lifted_rt") if "--instala" in sys.argv else None)
