#!/usr/bin/env python3
"""prova_funcoes.py (T-273) -- cada FUNCAO do job Vorbis do Wwise provada e medida com dados reais, fora do jogo.

De capturas reais do job (SPU_JOB_CAPTURE), a referencia (spu_ref) roda o job e grava o estado (registradores + LS) em
cada chegada a entrada da funcao: os "recortes". Para cada recorte:
  - a referencia roda dali ate o retorno da funcao: LS final e registradores (o gabarito) e os passos de SPU;
  - o lift TIPADO da funcao (arnes fora do jogo) roda sobre o mesmo estado: LS inteira + registradores devolvidos;
  - com --exe: o mesmo recorte vira captura de 'run' com o gabarito no fim, e o exe do port a refaz (--spu-replay)
    com o lift de sempre, o relift, o tipado e (IMDCT) a folha nativa: confere a LS final e mede o tempo.
Assim uma funcao que divirja aparece sozinha, e o tempo de cada uma sai por modo.

Uso: python tools/wwise/prova_funcoes.py "work/spu_oraculo/wwise/cap/c1.rep.*" [--funcs 30,1A48] [--por 12] [--jobs 6]
     [--exe build-lbpk-fable-wwise\\LBPKarting.exe] [--tempo]
"""
import argparse
import glob
import json
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oraculo as o
import teste_tipado as tt
from prova_capturas import cabecalho, funcao_de

T = os.path.join(o.RAIZ, "work", "spu_oraculo", "wwise", "t")
# main (0x4A78) e a entrada 0 falam com canais: ficam para o replay do job inteiro (prova_capturas.py).
PADRAO = [0x30, 0xB0, 0x900, 0x1720, 0x18D0, 0x1A48, 0x2268, 0x2558, 0x27E8, 0x2830, 0x2BA0, 0x2CE8, 0x2D48, 0x3A98,
          0x3FF8, 0x43C0, 0x43D8]
# funcoes chamadas milhares de vezes por job: pega uma a cada tantas, para variar o estado
PASSO = {0x30: 53, 0x1A48: 211, 0x27E8: 101, 0x1720: 37, 0x18D0: 37, 0x43C0: 7}


def saidas_dos_ganchos(job=None):
    d = {}
    for l in open(os.path.join(tt.pasta_do(job), "akt_hooks.txt")):
        p = l.split()
        out = [t for t in p[3][4:].split(",") if t] if len(p) > 3 else []
        d[int(p[0], 16)] = [(int(t.split(":")[0]), int(t.split(":")[1])) for t in out]
    return d


def fatia_com_fim(fatia, dest, imagem, ls_fim, gpr_fim):
    b = bytearray(open(fatia, "rb").read())
    struct.pack_into("<I", b, 12, imagem)
    b += struct.pack("<4I", 0xFFFFFFFF, 0, 0, 0)
    b += b"".join(struct.pack("<4I", *w) for w in gpr_fim)
    b += ls_fim
    open(dest, "wb").write(b)


def replay(exe, cap, env_extra, repete=30, voltas=3):
    env = dict(os.environ)
    env.update(env_extra)
    env["SPU_REPLAY_REPEAT"] = str(repete)
    pref = os.path.join(T, "pf.out")
    melhor = None
    for _ in range(voltas):
        subprocess.run([exe, "--spu-replay", cap, "lift", pref], capture_output=True, text=True, env=env,
                       cwd=os.path.join(o.RAIZ, "work"))
        try:
            j = json.load(open(pref + ".json"))
        except Exception:
            return None
        if j["status"] != "ok":
            return j
        if melhor is None or j["elapsed_ms"] < melhor["elapsed_ms"]:
            melhor = j
    return melhor


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("capturas", nargs="+")
    ap.add_argument("--funcs", default="")
    ap.add_argument("--por", type=int, default=12, help="recortes por funcao")
    ap.add_argument("--jobs", type=int, default=6, help="de quantas capturas de job tirar os recortes")
    ap.add_argument("--exe", default="")
    ap.add_argument("--aceita-run", action="store_true", help="(teste da ferramenta) aceita captura de 'run' como fonte")
    ap.add_argument("--tempo", action="store_true", help="mede o tipado em linha fora do jogo (compila ~1 min)")
    ap.add_argument("--saida", default=os.path.join(o.RAIZ, "work", "spu_oraculo", "wwise", "prova_funcoes.json"))
    a = ap.parse_args()
    if a.exe:
        a.exe = os.path.abspath(a.exe)
    caps = []
    for p in a.capturas:
        caps += sorted(glob.glob(p)) or [p]
    jobs = [c for c in caps if os.path.isfile(c) and (cabecalho(c) or {}).get("fp") == o.FP
            and (a.aceita_run or not (cabecalho(c)["modo"] & 0x80000000))]
    if not jobs:
        sys.exit("nenhuma captura de job do 6AFF")
    passo_job = max(1, len(jobs) // a.jobs)
    jobs = jobs[::passo_job][:a.jobs]
    funcs = [int(x, 16) for x in a.funcs.split(",") if x] or PADRAO
    os.makedirs(T, exist_ok=True)
    exe = tt.gera_e_compila(False)
    saidas = saidas_dos_ganchos()
    exe_in = tt.gera_e_compila(True, ",".join("0x%X" % f for f in funcs)) if a.tempo else None
    if a.tempo:
        tt.gera_e_compila(False)            # deixa o akt_hooks.txt de todas as funcoes
    res = {}
    print("%-6s %-12s %7s %9s %9s | %s" % ("func", "papel", "iguais", "passos", "tip us", "no exe: modo ok us ..."))
    for f in funcs:
        fat = []
        cada = max(1, a.por // len(jobs))
        for k, jb in enumerate(jobs):
            fat += o.recorta(jb, f, os.path.join(T, "fat_%05X_%d" % (f, k)), maximo=cada, passo=PASSO.get(f, 1))
        r = {"n": 0, "ok": 0, "passos": 0, "tip_us": 0.0, "falhas": [], "exe": {}}
        for ft in fat:
            g, ls = o.le_run(ft)
            ret = g[0][0] & 0x3FFFC
            ref_ls, ref_g, j, _ = o.roda_ref(ft, [ret])
            if j["erro"] or j["fim"] != "retorno":
                r["falhas"].append(("ref", os.path.basename(ft), j["erro"], j["fim"]))
                continue
            r["n"] += 1
            r["passos"] += j["passos"]
            nat, gn, txt = tt.roda_cap(exe, ft, f)
            igual = nat == ref_ls
            ruins = []
            if igual:
                for reg, lv in saidas.get(f, []):
                    if (gn[reg] != ref_g[reg]) if lv == 2 else (gn[reg][0] != ref_g[reg][0]):
                        ruins.append("r%d ref=%s tip=%s" % (reg, ["%08X" % x for x in ref_g[reg]], ["%08X" % x for x in gn[reg]]))
            if igual and not ruins:
                r["ok"] += 1
            else:
                d = [k for k in range(0, o.LS_SIZE, 4) if nat is None or nat[k:k + 4] != ref_ls[k:k + 4]]
                r["falhas"].append(("tipado", os.path.basename(ft), txt, len(d), ["%05X" % k for k in d[:5]], ruins[:3]))
            if exe_in:
                _, _, txt = tt.roda_cap(exe_in, ft, f, voltas=300)
                try:
                    r["tip_us"] += float(txt.split("us=")[1])
                except Exception:
                    pass
            if a.exe:
                modos = [("lift", 40, {}), ("relift", 56, {"SPU_WWISE_FAST": "1"}), ("tipado", 56, {"SPU_WWISE_FAST": "1", "SPU_WWISE_TYPED": "%X" % f})]
                if f == 0x2D48:
                    modos.append(("nativo", 56, {"SPU_WWISE_FAST": "1", "SPU_WWISE_NATIVE": "1"}))
                for nome, img, env in modos:
                    cp = os.path.join(T, "pf_%d.rep" % img)
                    fatia_com_fim(ft, cp, img, ref_ls, ref_g)
                    jr = replay(a.exe, cp, env)
                    e = r["exe"].setdefault(nome, {"ok": 0, "us": 0.0})
                    if jr and jr["status"] == "ok":
                        e["ok"] += 1
                        e["us"] += jr["elapsed_ms"] * 1000.0
        n = max(1, r["n"])
        txt_exe = "  ".join("%s %d/%d %.1f" % (m, e["ok"], r["n"], e["us"] / max(1, e["ok"])) for m, e in r["exe"].items())
        print("%05X  %-12s %3d/%-3d %9.0f %9.2f | %s" % (f, funcao_de(f), r["ok"], r["n"], r["passos"] / n, r["tip_us"] / n, txt_exe))
        for fl in r["falhas"][:3]:
            print("       FALHA", fl)
        res["%05X" % f] = r
    json.dump(res, open(a.saida, "w"), indent=1)
    return 0 if all(v["ok"] == v["n"] and not v["falhas"] for v in res.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
