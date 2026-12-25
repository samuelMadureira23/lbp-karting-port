"""T-432: copia um lifted_rt e poe o gancho da busca na curva nativa (SPU_SPLINE_NATIVE, runtime/spu/native/spline_search.c do SDK)
na entrada da funcao, so nas imagens SPU cuja impressao digital esta na tabela. Nao toca no lift de origem.
uso: python tools/semrpcs3b/t432/spline_ganchos.py <lifted_rt de origem> <lifted_rt de destino>     (SPU_EXTRA_DIRS aponta para o destino)
     (um caminho so = no proprio lugar, como o PREPARAR do pacote; T-441)"""
import os, re, shutil, sys

MARCA = "/* T-432 gancho da busca na curva */"
# impressao digital da imagem -> (entrada da funcao na LS, endereco das 4 constantes na LS)
IMAGENS = {"D9CE186F8A2795E2": (0x57A0, 0x16FD0), "45F39FBB0E264851": (0x4E30, 0x13060), "BF44C66649C49D9A": (0x4B90, 0xB940)}


def gancho(s, img, ea, k0):
    if MARCA in s:
        return s
    a = '#include "spu_recomp.h"\n'
    assert s.count(a) == 1
    s = s.replace(a, a + MARCA + "\nextern int t432_spline_hook(spu_context*, unsigned int, unsigned int, void (*)(spu_context*));\n")
    n = 0
    for suf in ("", "_z"):      # _z: a copia AVX-512, quando existe
        f = "%s_spu_func_%08X%s" % (img, ea, suf)
        cab = "void %s(spu_context* ctx) {\n" % f
        assert s.count(cab) == (1 if not suf else s.count(cab)) <= 1, cab
        if cab in s:
            s = s.replace(cab, cab + "        if (t432_spline_hook(ctx, 0x%X, 0x%X, %s)) { SPU_RET(ctx); }\n" % (ea, k0, f)); n += 1
    return s


def main():
    src, dst = sys.argv[1], sys.argv[-1]
    if len(sys.argv) > 2:
        assert os.path.abspath(src) != os.path.abspath(dst)
        if os.path.exists(dst):
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
    reg = open(os.path.join(dst, "t353_register.c"), encoding="utf-8").read()
    achou = 0
    for fp, (ea, k0) in IMAGENS.items():
        m = re.search(r'spu_t353_register\(0x%sULL.*?"(t353_\d\d)"\)' % fp, reg)
        if not m:
            print("impressao digital", fp, "fora deste lift: sem gancho"); continue
        p = os.path.join(dst, m[1], "spu_recomp.c")
        s = gancho(open(p, encoding="utf-8").read(), m[1], ea, k0)
        open(p, "w", encoding="utf-8", newline="\n").write(s); achou += 1
        print("%s (%s): gancho em 0x%X" % (m[1], fp, ea))
    if achou != len(IMAGENS):
        sys.exit("so %d de %d imagens" % (achou, len(IMAGENS)))


if __name__ == "__main__":
    main()
