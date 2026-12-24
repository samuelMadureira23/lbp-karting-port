"""T-411: copia um lifted_rt e poe na ECC4 (t353_20) os ganchos do laco de culling nativo, sem tocar no lift compartilhado.
uso: python tools/spu60/ecc4_ganchos.py <lifted_rt de origem> <lifted_rt de destino>   (um caminho so = no proprio lugar, como o PREPARAR do pacote)
O build aponta SPU_EXTRA_DIRS para o destino no lugar do lifted_semrpcs3/lifted_rt (tools/spu60/build.ps1)."""
import os, shutil, sys

MARCA = "/* T-411 ganchos da ECC4 */"


def ganchos(s):
    if MARCA in s:
        return s
    a = '#include "spu_recomp.h"\n'
    assert s.count(a) == 1
    s = s.replace(a, a + MARCA + "\nextern int t411_ecc4_cull_hook(spu_context*);\nextern int t411_ecc4_lot_shadow(spu_context*);\n")
    for suf in ("", "_z"):      # _z: a copia AVX-512
        for addr, corpo in ((0x6D08, "        if (t411_ecc4_cull_hook(ctx)) { ctx->pc = 0x7EA0; g_spu_trampoline_fn = t353_20_spu_func_00007EA0%s; return; }\n" % suf),
                            (0x7978, "        t411_ecc4_lot_shadow(ctx);\n")):
            cab = "void t353_20_spu_func_%08X%s(spu_context* ctx) {\n" % (addr, suf)
            assert s.count(cab) == 1, cab
            s = s.replace(cab, cab + corpo)
    return s


def main():
    dst = sys.argv[-1]
    if len(sys.argv) > 2:
        if os.path.exists(dst):
            shutil.rmtree(dst)
        shutil.copytree(sys.argv[1], dst)
    p = os.path.join(dst, "t353_20", "spu_recomp.c")
    s = ganchos(open(p, encoding="utf-8").read())
    open(p, "w", encoding="utf-8", newline="\n").write(s)
    print("t353_20: ganchos 0x6D08 e 0x7978 postos em", p)


if __name__ == "__main__":
    main()
