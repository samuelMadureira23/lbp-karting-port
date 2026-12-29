"""T-510: poe o gancho da alisa nativa (SPU_DRIVE_NATIVE, runtime/spu/native/drive_hook.c do SDK) na entrada da funcao 0xC130, so na imagem SPU #4
(impressao digital D9CE186F8A2795E2). Mexe no lifted_rt de DESTINO, que ja tem de existir (rode depois do morph17_ganchos.py).
uso: python tools/t511/drive_ganchos.py <lifted_rt de destino>"""
import os, re, sys
MARCA = "/* T-510 gancho da Driveline */"; FP = "D9CE186F8A2795E2"
def gancho(s, img):
    if MARCA in s: return s
    a = '#include "spu_recomp.h"\n'; assert s.count(a) == 1
    s = s.replace(a, a + MARCA + "\nextern int t510_drive_hook(spu_context*, uint32_t, void (*)(spu_context*));\n")
    for suf in ("", "_z"):
        f = f"{img}_spu_func_0000C130{suf}"; cab = f"void {f}(spu_context* ctx) {{\n"; assert s.count(cab) <= 1 and (suf or s.count(cab) == 1), cab
        s = s.replace(cab, cab + f"        if (t510_drive_hook(ctx, 0xC130u, {f})) {{ SPU_RET(ctx); }}\n")
    return s
if __name__ == "__main__":
    dst = sys.argv[1]; m = re.search(rf'spu_t353_register\(0x{FP}ULL.*?"(t353_\d\d)"\)', open(os.path.join(dst, "t353_register.c"), encoding="utf-8").read())
    if not m: sys.exit(f"impressao digital {FP} fora deste lift")
    p = os.path.join(dst, m[1], "spu_recomp.c"); s = gancho(open(p, encoding="utf-8").read(), m[1]); open(p, "w", encoding="utf-8", newline="\n").write(s); print(f"{m[1]} ({FP}): gancho em 0xC130")
