#!/usr/bin/env python3
"""fuzz_tipado.py (T-273) -- fuzz diferencial do lift tipado do job Vorbis: cada funcao, com registradores e LS
aleatorios, contra a referencia (spu_ref do PS3Descomp). Nao substitui a prova com capturas reais (estado aleatorio
sai cedo dos lacos); serve para pegar erro grosseiro dos atalhos do lift tipado (carga direta, gravacao de elemento,
insercao) em caminhos que a IMDCT e o leitor de bits nao percorrem.

Um caso so conta quando a referencia RETORNA da funcao dentro do teto de passos, sem halt/stop/canal e sem escrever
em cima do proprio codigo (o lift, tipado ou nao, nao segue codigo reescrito). Compara a LS inteira e os
registradores que a funcao devolve (akt_hooks.txt).

Uso: python tools/wwise/fuzz_tipado.py [--casos 40] [--funcs 30,1A48] [--semente 1] [--passos 300000]
"""
import argparse
import os
import random
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oraculo as o
import teste_tipado as tt
from prova_capturas import funcao_de
from prova_funcoes import PADRAO, saidas_dos_ganchos

T = os.path.join(o.RAIZ, "work", "spu_oraculo", "wwise", "t")
CODIGO = 0x5708
DADOS = (0x10000, 0x30000)          # onde os ponteiros aleatorios caem
PILHA = 0x3F000
LIVRE = 0x8030                      # 1o byte depois do binario do job (o resto da LS e aleatorio)
BINARIO = 32800


def palavra(rnd):
    k = rnd.random()
    if k < 0.30:
        return rnd.randrange(0, 64)
    if k < 0.45:
        return rnd.randrange(0, 4096)
    if k < 0.75:
        return rnd.randrange(DADOS[0], DADOS[1]) & ~(3 if rnd.random() < 0.3 else 15)
    if k < 0.85:
        return struct.unpack(">I", struct.pack(">f", rnd.uniform(-4.0, 4.0)))[0]
    if k < 0.90:
        return 0xFFFFFFFF - rnd.randrange(0, 16)
    return rnd.getrandbits(32)


def estado(rnd):
    ls = o.ls_do_job()
    n = (o.LS_SIZE - LIVRE) // 4
    struct.pack_into(">%dI" % n, ls, LIVRE, *[palavra(rnd) for _ in range(n)])
    regs = {r: tuple(palavra(rnd) for _ in range(4)) for r in range(2, 128)}
    for r in range(3, 15):              # argumentos: quase sempre ponteiro para a area de dados (senao a funcao sai na 1a carga)
        if rnd.random() < 0.7:
            regs[r] = (rnd.randrange(DADOS[0], DADOS[1]) & ~15,) + regs[r][1:]
    regs[0] = (0x20, 0, 0, 0)
    regs[1] = (PILHA, 0, 0, 0)
    return regs, bytes(ls)


def usa_job(nome):
    """Troca o job do fuzz (e do oraculo.py) por outro da cadeia Ak. Devolve a entrada de cadeia.jobs()."""
    global CODIGO, LIVRE, BINARIO
    import cadeia
    job = {j["nome"]: j for j in cadeia.jobs()}[nome]
    o.JOB_BIN, o.FP = job["bin"], job["fp"]
    CODIGO, BINARIO = job["code_end"], job["tam"]
    LIVRE = ((job["tam"] + 15) & ~15) + 0x10
    return job


def roda_tipado(exe, cap, entrada):
    pout, pg = os.path.join(T, "fz.ls1"), os.path.join(T, "fz.gpr")
    env = dict(os.environ)
    env["SPU_WWISE_TYPED"] = "1"
    try:
        r = subprocess.run([exe, cap, "%X" % entrada, "@", pout, pg, "1", "1", "1"], capture_output=True, text=True,
                           env=env, timeout=20)
    except subprocess.TimeoutExpired:
        return None, None, "tempo esgotado"
    if r.returncode:
        return None, None, (r.stdout + r.stderr).strip()[-120:]
    g = open(pg, "rb").read()
    return open(pout, "rb").read(), [struct.unpack_from("<4I", g, i * 16) for i in range(128)], ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--casos", type=int, default=40)
    ap.add_argument("--funcs", default="")
    ap.add_argument("--semente", type=int, default=1)
    ap.add_argument("--passos", type=int, default=300000)
    ap.add_argument("--job", default="", help="outro job da cadeia Ak (ex.: job_62b1); sem isto, o Vorbis (6AFF)")
    a = ap.parse_args()
    os.makedirs(T, exist_ok=True)
    job = usa_job(a.job) if a.job else None
    exe = tt.gera_e_compila(False, job=job)
    saidas = saidas_dos_ganchos(job)
    funcs = [int(x, 16) for x in a.funcs.split(",") if x] or (sorted(saidas) if job else PADRAO)
    imagem = bytes(o.ls_do_job()[:CODIGO])
    cap = os.path.join(T, "fz.rep")
    tudo_ok = True
    print("%-6s %-12s %8s %8s %9s  %s" % ("func", "papel", "validos", "iguais", "passos", "descartes"))
    for f in funcs:
        rnd = random.Random(a.semente * 100003 + f)
        val = ok = passos = 0
        desc = {}
        falhas = []
        tent = 0
        while val < a.casos and tent < a.casos * 6:
            tent += 1
            regs, ls = estado(rnd)
            o.captura_run(cap, f, regs, ls, binario=BINARIO)
            ref_ls, ref_g, j, _ = o.roda_ref(cap, [0x20], max_passos=a.passos)
            motivo = None
            if j.get("erro"):
                motivo = "erro"
            elif j.get("fim") != "retorno":
                motivo = str(j.get("fim"))
            elif ref_ls[:CODIGO] != imagem:
                motivo = "codigo reescrito"
            if motivo:
                desc[motivo] = desc.get(motivo, 0) + 1
                continue
            val += 1
            passos += j["passos"]
            nat, gn, txt = roda_tipado(exe, cap, f)
            if nat is None and txt.startswith(("wrch", "rdch")):
                # a funcao fala com um canal (DMA) e a referencia deixou passar: o arnes nao tem canais, entao o caso
                # nao prova nada (fica para as capturas reais)
                desc["canal (sem arnes)"] = desc.get("canal (sem arnes)", 0) + 1
                val -= 1
                passos -= j["passos"]
                continue
            ruins = []
            if nat is not None and nat == ref_ls:
                for reg, lv in saidas.get(f, []):
                    if (gn[reg] != ref_g[reg]) if lv == 2 else (gn[reg][0] != ref_g[reg][0]):
                        ruins.append("r%d" % reg)
            if nat is not None and nat == ref_ls and not ruins:
                ok += 1
            else:
                d = [] if nat is None else [k for k in range(0, o.LS_SIZE, 4) if nat[k:k + 4] != ref_ls[k:k + 4]]
                falhas.append((tent, txt, len(d), ["%05X" % k for k in d[:4]], ruins[:3]))
                keep = os.path.join(T, "fz_falha_%05X_%d.rep" % (f, tent))
                o.captura_run(keep, f, regs, ls, binario=BINARIO)
        print("%05X  %-12s %8d %8d %9.0f  %s" % (f, a.job or funcao_de(f), val, ok, passos / max(1, val),
                                                 ", ".join("%s %d" % kv for kv in sorted(desc.items()))))
        for fl in falhas[:3]:
            print("       FALHA", fl)
        tudo_ok = tudo_ok and ok == val
    return 0 if tudo_ok else 1


if __name__ == "__main__":
    sys.exit(main())
