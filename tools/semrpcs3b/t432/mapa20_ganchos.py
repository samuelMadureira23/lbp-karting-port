"""T-432: poe na #20 (fp ECC480370C889455) os 3 ganchos da peca "mapa vazio" (SPU_ECC4_MAPA, runtime/spu/native/ecc4_mapa.c do SDK).
uso: python tools/semrpcs3b/t432/mapa20_ganchos.py <lifted_rt de origem> <lifted_rt de destino>   (um caminho so = no proprio lugar)"""
import os, re, shutil, sys
MARCA = "/* T-432 ganchos do mapa da #20 */"
FP = "ECC480370C889455"


def gancho(s, img):
    if MARCA in s:
        return s
    a = '#include "spu_recomp.h"\n'
    assert s.count(a) == 1
    s = s.replace(a, a + MARCA + "\nextern int t432_mapa_inicio(spu_context*);\nextern int t432_mapa_desvia(spu_context*);\nextern void t432_mapa_confere(spu_context*);\n")
    for suf in ("", "_z"):      # _z: a copia AVX-512
        cab = lambda x: "void %s_spu_func_%08X%s(spu_context* ctx) {\n" % (img, x, suf)
        for x, corpo in ((0x8460, "        t432_mapa_inicio(ctx);\n"), (0x9968, "        t432_mapa_confere(ctx);\n")):
            assert s.count(cab(x)) == 1, cab(x)
            s = s.replace(cab(x), cab(x) + corpo)
        d = "        if (ctx->gpr[3]._u32[0] == 0) { ctx->pc = 0x9968; g_spu_trampoline_fn = %s_spu_func_00009968%s; return; }\n" % (img, suf)
        assert s.count(d) == 1, d
        i = s.index(cab(0x8670)); assert i < s.index(d) < s.index("\n}\n", i)       # o desvio e o da funcao 0x8670
        s = s.replace(d, d.replace("if (ctx", "if (t432_mapa_desvia(ctx) || ctx"))
    return s


def main():
    dst = sys.argv[-1]
    if len(sys.argv) > 2:
        assert not os.path.exists(dst), "o destino ja existe"
        shutil.copytree(sys.argv[1], dst)
    m = re.search(r'spu_t353_register\(0x%sULL.*?"(t353_\d\d)"\)' % FP, open(os.path.join(dst, "t353_register.c"), encoding="utf-8").read())
    assert m, "impressao digital fora deste lift"
    p = os.path.join(dst, m[1], "spu_recomp.c")
    s = gancho(open(p, encoding="utf-8").read(), m[1])
    open(p, "w", encoding="utf-8", newline="\n").write(s)
    print("%s (%s): ganchos em 0x8460, 0x86CC e 0x9968" % (m[1], FP))


if __name__ == "__main__":
    main()
