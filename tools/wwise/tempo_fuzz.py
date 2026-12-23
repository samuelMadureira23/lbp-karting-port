#!/usr/bin/env python3
"""tempo_fuzz.py (T-273) -- quanto custa o codigo ESCALAR do job Vorbis em cada lift, sem captura real.

Pega casos do fuzz (estado aleatorio) em que a referencia roda muitos passos dentro de uma funcao e retorna (ex.: a
descida bit a bit da arvore do codebook em 0x1A48), e refaz cada um no exe de replay com o lift de sempre, o relift e
o lift tipado. Sai o tempo e os ns por passo de SPU. Nao e o perfil do job (isso depende das capturas reais): mede a
velocidade relativa dos lifts em codigo escalar, que a IMDCT (vetorial) nao mostra.

Uso: python tools/wwise/tempo_fuzz.py [--funcs 1A48,2CE8,18D0] [--casos 6] [--min-passos 15000]
     [--exe work/spu_oraculo/wwise/mini/mini.exe]
"""
import argparse
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oraculo as o
import fuzz_tipado as fz
import teste_tipado as tt
from prova_capturas import funcao_de
from prova_funcoes import fatia_com_fim, replay

T = os.path.join(o.RAIZ, "work", "spu_oraculo", "wwise", "t")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--funcs", default="1A48,2CE8,18D0,2BA0,3FF8")
    ap.add_argument("--casos", type=int, default=6)
    ap.add_argument("--min-passos", type=int, default=15000)
    ap.add_argument("--passos", type=int, default=400000)
    ap.add_argument("--exe", default=os.path.join(o.RAIZ, "work", "spu_oraculo", "wwise", "mini", "mini.exe"))
    ap.add_argument("--job", default="", help="outro job da cadeia Ak (ex.: job_62b1): lift de sempre x tipado em linha")
    a = ap.parse_args()
    job = fz.usa_job(a.job) if a.job else None
    exe = os.path.abspath(a.exe)
    os.makedirs(T, exist_ok=True)
    imagem = bytes(o.ls_do_job()[:fz.CODIGO])
    funcs = [int(x, 16) for x in a.funcs.split(",") if x]
    # o lift tipado EM LINHA (como roda o job inteiro), no arnes fora do exe: cada funcao com sua arvore de chamadas
    exe_in = tt.gera_e_compila(True, ",".join("0x%X" % f for f in funcs), job=job)
    tt.gera_e_compila(False, job=job)
    print("%-6s %-12s %5s %9s | %s" % ("func", "papel", "casos", "passos", "modo: ok, us, ns/passo"))
    for f in funcs:
        rnd = random.Random(7000003 + f)
        modos = [("lift", 40, {}), ("relift", 56, {"SPU_WWISE_FAST": "1"}), ("tipado", 56, {"SPU_WWISE_FAST": "1", "SPU_WWISE_TYPED": "%X" % f})]
        if job:      # cadeia Ak: no exe so ha o lift de sempre (a imagem alternativa e a mesma traducao)
            modos = [("lift", job["img"], {}), ("alternativo", job["alt"], {"SPU_WWISE_FAST": "1"})]
        tot = {m[0]: [0, 0.0] for m in modos}
        tot["tipado em linha"] = [0, 0.0]
        n = passos = tent = 0
        cap = os.path.join(T, "tf.rep")
        while n < a.casos and tent < a.casos * 40:
            tent += 1
            regs, ls = fz.estado(rnd)
            o.captura_run(cap, f, regs, ls, imagem=job["img"] if job else 40, binario=fz.BINARIO)
            ref_ls, ref_g, j, _ = o.roda_ref(cap, [0x20], max_passos=a.passos)
            if j.get("erro") or j.get("fim") != "retorno" or ref_ls[:fz.CODIGO] != imagem or j["passos"] < a.min_passos:
                continue
            n += 1
            passos += j["passos"]
            for nome, img, env in modos:
                cp = os.path.join(T, "tf_%d.rep" % img)
                fatia_com_fim(cap, cp, img, ref_ls, ref_g)
                jr = replay(exe, cp, env, repete=20, voltas=3)
                if jr and jr.get("status") == "ok":
                    tot[nome][0] += 1
                    tot[nome][1] += jr["elapsed_ms"] * 1000.0
            nat, _, txt = tt.roda_cap(exe_in, cap, f, voltas=30)
            if nat == ref_ls:
                tot["tipado em linha"][0] += 1
                tot["tipado em linha"][1] += float(txt.split("us=")[1])
        if not n:
            print("%05X  %-12s sem caso com %d passos ou mais" % (f, a.job or funcao_de(f), a.min_passos))
            continue
        txt = "  ".join("%s %d/%d %.1f us %.2f" % (m, v[0], n, v[1] / max(1, v[0]), 1000.0 * v[1] / max(1, v[0]) / (passos / n))
                        for m, v in tot.items())
        print("%05X  %-12s %5d %9.0f | %s" % (f, a.job or funcao_de(f), n, passos / n, txt))


if __name__ == "__main__":
    main()
