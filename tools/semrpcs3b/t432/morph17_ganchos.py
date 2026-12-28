"""T-432: poe o gancho da tarefa #17 nativa (SPU_MORPH_NATIVE, runtime/spu/native/morph17.c do SDK) na entrada da funcao 0x41F8, so na
imagem SPU de impressao digital E2E330D3C0C10035. Mexe no lifted_rt de DESTINO, que ja tem de existir (rode depois do spline_ganchos.py).
uso: python tools/semrpcs3b/t432/morph17_ganchos.py <lifted_rt de destino>"""
import os, re, sys
MARCA = "/* T-432 gancho da tarefa #17 */"
FP = "E2E330D3C0C10035"


def gancho(s, img):
    if MARCA in s and "t432_morph_hook" in s:
        return s
    s = s.replace(MARCA + "\n", "")     # a marca sozinha ficou no lift da int58 quando o gancho saiu
    a = '#include "spu_recomp.h"\n'
    assert s.count(a) == 1
    s = s.replace(a, a + MARCA + "\nextern int t432_morph_hook(spu_context*, void (*)(spu_context*));\n")
    for suf in ("", "_z"):
        f = "%s_spu_func_000041F8%s" % (img, suf)
        cab = "void %s(spu_context* ctx) {\n" % f
        assert s.count(cab) <= 1 and (suf or s.count(cab) == 1), cab
        s = s.replace(cab, cab + "        if (t432_morph_hook(ctx, %s)) { SPU_RET(ctx); }\n" % f)
    return s


def main():
    dst = sys.argv[1]
    m = re.search(r'spu_t353_register\(0x%sULL.*?"(t353_\d\d)"\)' % FP, open(os.path.join(dst, "t353_register.c"), encoding="utf-8").read())
    if not m:
        sys.exit("impressao digital %s fora deste lift" % FP)
    p = os.path.join(dst, m[1], "spu_recomp.c")
    s = gancho(open(p, encoding="utf-8").read(), m[1])
    open(p, "w", encoding="utf-8", newline="\n").write(s)
    print("%s (%s): gancho em 0x41F8" % (m[1], FP))


if __name__ == "__main__":
    main()
