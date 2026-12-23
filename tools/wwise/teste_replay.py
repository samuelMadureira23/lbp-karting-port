#!/usr/bin/env python3
"""teste_replay.py (T-273) -- a IMDCT do job Vorbis do Wwise dentro do EXE do port, fora do jogo (--spu-replay):
lift de sempre (imagem 40) x lift alternativo (imagem 56) x lift alternativo com a folha nativa, contra a referencia.

Cada caso e uma captura sintetica de 'run' (entrada 0x2D48) cujo bloco de fim traz a LS e os registradores finais da
REFERENCIA (spu_ref). O replay do exe diz OK so se a LS final dele for igual a essa. Mede tambem o tempo (elapsed_ms).

Uso: python tools/wwise/teste_replay.py [--exe build-lbpk-fable-wwise\\LBPKarting.exe] [--casos N]
"""
import json
import os
import random
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oraculo as o
from teste_imdct import entrada

T = os.path.join(o.RAIZ, "work", "spu_oraculo", "wwise", "t")


def captura_com_fim(caminho, entrada_pc, regs, ls, imagem, ls_fim, gpr_fim):
    o.captura_run(caminho, entrada_pc, regs, ls, imagem=imagem)
    with open(caminho, "ab") as f:
        f.write(struct.pack("<4I", 0xFFFFFFFF, 0, 0, 0))
        f.write(b"".join(struct.pack("<4I", *w) for w in gpr_fim))
        f.write(ls_fim)


def replay(exe, cap, env_extra, voltas=5):
    env = dict(os.environ)
    env.update(env_extra)
    env["SPU_REPLAY_GPR"] = "1"
    env["SPU_REPLAY_REPEAT"] = "40"      # o json fica com a ultima volta: tempo com o processo quente
    pref = os.path.splitext(cap)[0] + ".out"
    melhor = None
    r = None
    for _ in range(voltas):
        r = subprocess.run([exe, "--spu-replay", cap, "lift", pref], capture_output=True, text=True, env=env,
                           cwd=os.path.join(o.RAIZ, "work"))
        try:
            j = json.load(open(pref + ".json"))
        except Exception:
            return None, r
        if melhor is None or j["elapsed_ms"] < melhor["elapsed_ms"]:
            melhor = j
    return melhor, r


def main():
    exe = os.path.join(o.RAIZ, "build-lbpk-fable-wwise", "LBPKarting.exe")
    casos = 2
    for i, a in enumerate(sys.argv):
        if a == "--exe":
            exe = os.path.abspath(sys.argv[i + 1])
        if a == "--casos":
            casos = int(sys.argv[i + 1])
    rnd = random.Random(7)
    modos = [("lift de sempre (img 40)", 40, {}),
             ("relift (img 56)", 56, {"SPU_WWISE_FAST": "1"}),
             ("relift + IMDCT nativa", 56, {"SPU_WWISE_FAST": "1", "SPU_WWISE_NATIVE": "1"}),
             ("relift + IMDCT tipada", 56, {"SPU_WWISE_FAST": "1", "SPU_WWISE_TYPED": "2D48"}),
             ("tipada + nativa", 56, {"SPU_WWISE_FAST": "1", "SPU_WWISE_TYPED": "2D48", "SPU_WWISE_NATIVE": "1"})]
    res = {m[0]: {"ok": 0, "tot": 0, "us": {}} for m in modos}
    for n in (64, 256, 1024, 2048):
        for tipo in ("uniforme", "zeros", "bits", "pequeno")[:casos + 2]:
            for c in range(casos):
                buf = 0x10000 + 0x100 * c
                ls = o.ls_do_job()
                ls[0x8030:] = rnd.randbytes(o.LS_SIZE - 0x8030)
                w = entrada(tipo, n, rnd)
                struct.pack_into(">%dI" % len(w), ls, buf, *w)
                regs = {0: 0x20, 1: 0x3F800, 3: n, 4: buf}
                cap0 = os.path.join(T, "rp.rep")
                o.captura_run(cap0, 0x2D48, regs, bytes(ls))
                ref, g, j, _ = o.roda_ref(cap0, [0x20])
                for nome, img, env in modos:
                    cap = os.path.join(T, "rp_%d.rep" % img)
                    captura_com_fim(cap, 0x2D48, regs, bytes(ls), img, ref, g)
                    jr, r = replay(exe, cap, env, voltas=3)
                    res[nome]["tot"] += 1
                    if jr and jr["status"] == "ok":
                        res[nome]["ok"] += 1
                        res[nome]["us"].setdefault(n, []).append(jr["elapsed_ms"] * 1000.0)
                    elif res[nome]["tot"] - res[nome]["ok"] <= 2:
                        print("  FALHA %s n=%d %s: %s | %s" % (nome, n, tipo, jr, (r.stderr or "")[-300:].replace("\n", " / ")))
    for nome, _, _ in modos:
        r = res[nome]
        t = "  ".join("n=%d: %.1f us" % (n, min(v)) for n, v in sorted(r["us"].items()))
        print("%-26s LS final = referencia em %d/%d   %s" % (nome, r["ok"], r["tot"], t))


if __name__ == "__main__":
    main()
