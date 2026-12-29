"""T-520: poe os 3 ganchos do medidor (SPU_SEM_CONTA, runtime/spu/native/semaforo_conta.c do SDK) na espera de semaforo da tarefa #2, so na imagem SPU da impressao digital
73B823DE4DB909BC. A funcao e achada pela FORMA do codigo, sem endereco: volta = bloco que so le RdEventStat, confirma em WrEventAck e pula para o laco; laco = bloco com GETLLAR (208) e
PUTLLC (180) que pula para a volta quando a contagem de 16 bits e zero. Tem de haver exatamente 1. Mexe no lifted_rt de DESTINO.   uso: sem_ganchos.py <lifted_rt de destino>"""
import os, re, sys
FP = "73B823DE4DB909BC"; MARCA = "/* T-520 medidor do semaforo */"
def gancho(s, img):
    if MARCA in s: return s
    P = rf"{img}_spu_func_"; B = {m[1]: m[2] for m in re.finditer(rf"^void {P}([0-9A-F]{{8}}(?:_z)?)\(spu_context\* ctx\) \{{\n(.*?)^\}}", s, re.S | re.M)}; pula = lambda t: re.findall(rf"g_spu_trampoline_fn = {P}([0-9A-F]{{8}}(?:_z)?);", t); A = []
    for v, t in B.items():
        if not re.fullmatch(rf"\s*ctx->gpr\[(\d+)\] = spu_rdch\(ctx, SPU_RdEventStat\);\s*spu_wrch\(ctx, SPU_WrEventAck, ctx->gpr\[\1\]\);\s*\{{ ctx->pc = \w+; g_spu_trampoline_fn = \w+; return; \}}\s*", t): continue
        l = pula(t)[0]; c = B.get(l, "")
        if "spu_il(208)" in c and "spu_il(180)" in c and pula(c) == [v] and re.search(rf"_u16\[0\] == 0\) \{{ ctx->pc = \w+; g_spu_trampoline_fn = {P}{v};", c) and c.count("SPU_RET(ctx);") == 1: A.append((v, l))
    assert len(A) == 1, f"esperas de semaforo achadas: {A}"; v, l = A[0]
    e = l
    while len(q := [k for k, t in B.items() if e in pula(t) and k not in (v, l)]) == 1: e = q[0]          # sobe pelos blocos que so caem um no outro ate o que e chamado
    assert e != l and re.search(rf"{P}{e}\(ctx\); spu_drain_call", s), f"entrada {e} nao e chamada"
    cab = lambda b: f"void {P}{b}(spu_context* ctx) {{\n"; x = "        if (__builtin_expect(t520_on, 0)) t520_nota(ctx, %d);\n"
    for b, n in ((e, 0), (v, 1)): assert s.count(cab(b)) == 1; s = s.replace(cab(b), cab(b) + x % n)
    i = s.index(cab(l)); j = s.index("SPU_RET(ctx);", i); assert j < s.index("\n}\n", i); j = s.rindex("\n", 0, j) + 1; s = s[:j] + x % 2 + s[j:]
    a = '#include "spu_recomp.h"\n'; assert s.count(a) == 1; print(f"{img} ({FP}): entrada {e}, laco {l}, volta {v}")
    return s.replace(a, a + MARCA + "\nextern volatile int t520_on; extern void t520_nota(spu_context*, int);\n")
if __name__ == "__main__":
    dst = sys.argv[1]; m = re.search(rf'spu_t353_register\(0x{FP}ULL.*?"(t353_\d\d)"\)', open(os.path.join(dst, "t353_register.c"), encoding="utf-8").read())
    if not m: sys.exit(f"impressao digital {FP} fora deste lift")
    p = os.path.join(dst, m[1], "spu_recomp.c"); s = gancho(open(p, encoding="utf-8").read(), m[1]); open(p, "w", encoding="utf-8", newline="\n").write(s)
