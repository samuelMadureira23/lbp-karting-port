#!/usr/bin/env python3
"""ab_peso.py (T-273) -- lado a lado do peso dos jobs do Wwise entre runs do jogo (PORT_SPU_WEIGHT).

Cada run grava as versoes do TSV com `python scripts/spu_weight_janela.py grava <tsv> <pasta>` (em paralelo ao jogo).
Aqui a janela de cada run sao os ultimos --seg segundos antes da ultima versao (com -Rota pista o fim do run e a
corrida), e a conta e a mesma do spu_weight_janela.py (diferenca de duas versoes, somando as imagens de mesma
impressao digital: o lift de sempre e a imagem alternativa do mesmo job caem na mesma linha).

Uso: python tools/wwise/ab_peso.py base=work/runs/t273/a0 fast=work/runs/t273/a1 [--seg 60] [--md]
"""
import argparse
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "..", "..", "scripts"))
import cadeia
import spu_weight_janela as sw

VORBIS = 0x6AFF0CB1AB0BB036


def jobs_wwise():
    out = [("6AFF", "%016X" % VORBIS)]
    for j in cadeia.jobs():
        out.append((j["curto"].upper(), "%016X" % j["fp"]))
    return out


def janela(pasta, seg, fim_s=None):
    sn = sw.snaps(pasta)
    if len(sn) < 2:
        raise SystemExit("%s: menos de 2 versoes do TSV" % pasta)
    s1 = sn[-1] if fim_s is None else [s for s in sn if s[1] <= fim_s * 1000][-1]
    s0 = [s for s in sn if s[1] <= s1[1] - seg * 1000]
    s0 = s0[-1] if s0 else sn[0]
    a, b = sw.soma(s0[3]), sw.soma(s1[3])
    dt = (s1[1] - s0[1]) / 1000.0
    lin = {}
    for k, v in b.items():
        z = a.get(k, dict(n=0, cpu=0.0))
        lin[k] = (v["n"] - z["n"], v["cpu"] - z["cpu"], v["name"], v["image_id"])
    return dt, s1[0] - s0[0], lin


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help="rotulo=pasta das versoes (spu_weight_janela.py grava)")
    ap.add_argument("--seg", type=float, default=60.0)
    ap.add_argument("--fim-s", type=float, default=None, help="fim da janela em s do relogio do TSV (padrao: ultima versao)")
    ap.add_argument("--md", action="store_true")
    a = ap.parse_args()
    runs = []
    for r in a.runs:
        rot, pasta = r.split("=", 1)
        dt, dfl, lin = janela(pasta, a.seg, a.fim_s)
        runs.append((rot, dt, dfl, lin))
    sep = " | " if a.md else "  "
    cab = ["job"] + ["%s: jobs/s  ms/job   ms/s" % r[0] for r in runs]
    print(("| " if a.md else "") + sep.join(cab) + (" |" if a.md else ""))
    if a.md:
        print("|" + "---|" * len(cab))
    tot = [0.0] * len(runs)
    for nome, fp in jobs_wwise():
        cel = [nome]
        for i, (rot, dt, dfl, lin) in enumerate(runs):
            n = cpu = 0
            for (f, kind), (dn, dcpu, _nm, _img) in lin.items():
                if f == fp:
                    n += dn
                    cpu += dcpu
            tot[i] += cpu / dt
            cel.append("%7.0f %7.3f %6.1f" % (n / dt, cpu / n if n else 0.0, cpu / dt))
        print(("| " if a.md else "") + sep.join(cel) + (" |" if a.md else ""))
    cel = ["Wwise"] + ["%22.1f" % t for t in tot]
    print(("| " if a.md else "") + sep.join(cel) + (" |" if a.md else ""))
    cel = ["SPU toda"] + ["%22.1f" % (sum(v[1] for v in r[3].values()) / r[1]) for r in runs]
    print(("| " if a.md else "") + sep.join(cel) + (" |" if a.md else ""))
    cel = ["janela"] + ["%14.0f s %5.1f fps" % (r[1], r[2] / r[1]) for r in runs]
    print(("| " if a.md else "") + sep.join(cel) + (" |" if a.md else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
