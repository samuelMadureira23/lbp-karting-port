#!/usr/bin/env python3
"""teste_imdct.py (T-273) -- prova fora do jogo da IMDCT nativa do job Vorbis do Wwise.

Para cada caso: a referencia (spu_ref, interpretador escrito da ISA, sem os helpers do port) roda o codigo ORIGINAL
da funcao 0x2D48 sobre uma LS sintetica; a folha nativa roda sobre a mesma LS; compara-se a LS INTEIRA, byte a byte,
nas duas variantes (FMA3 e SSE2 com double). Controle negativo: a referencia com float IEEE tem de divergir.

Uso: python tools/wwise/teste_imdct.py [--casos N] [--parar PC] [--tempo]
"""
import os
import random
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gera_nativo
import oraculo as o

T = os.path.join(o.RAIZ, "work", "spu_oraculo", "wwise", "t")
SDK = os.path.join(o.RAIZ, "agents", "lbpk-fable-wwise", "ps3recomp")


def compila():
    rt = gera_nativo.gera(SDK)
    exe = os.path.join(o.BUILD, "akv_test.exe")
    subprocess.check_call([r"C:\Program Files\LLVM\bin\clang.exe", "-O2", "-msse4.1", "-ffp-contract=off", "-DAKV_STANDALONE",
                           "-D_CRT_SECURE_NO_WARNINGS", "-Wno-unused-label", "-I", os.path.join(SDK, "runtime", "spu"), "-I", rt,
                           os.path.join(rt, "akv_native_register.c"), "-o", exe])
    return exe


def entrada(tipo, n, rnd):
    """n/2 palavras de 32 bits."""
    m = n // 2
    if tipo == "uniforme":
        return [struct.unpack(">I", struct.pack(">f", rnd.uniform(-1, 1)))[0] for _ in range(m)]
    if tipo == "grande":        # perto do limite aceito (|x| < 2^64)
        return [struct.unpack(">I", struct.pack(">f", rnd.uniform(-1, 1) * 2.0 ** rnd.randint(40, 62)))[0] for _ in range(m)]
    if tipo == "pequeno":       # resultados perto de Smin: zeros por underflow
        return [struct.unpack(">I", struct.pack(">f", rnd.uniform(-1, 1) * 2.0 ** rnd.randint(-126, -100)))[0] for _ in range(m)]
    if tipo == "zeros":         # +0, -0, subnormais e poucos valores: cancelamentos e sinais de zero
        e = [0x00000000, 0x80000000, 0x00000001, 0x807FFFFF, 0x3F800000, 0xBF800000, 0x00800000, 0x80800000]
        return [rnd.choice(e) for _ in range(m)]
    if tipo == "espectro":      # poucas raias, como um bloco de audio tonal
        w = [0] * m
        for _ in range(8):
            w[rnd.randrange(m)] = struct.unpack(">I", struct.pack(">f", rnd.uniform(-4000, 4000)))[0]
        return w
    if tipo == "bits":          # bits ao acaso com expoente limitado
        return [(rnd.getrandbits(32) & 0x807FFFFF) | (rnd.randint(1, 0xBE) << 23) for _ in range(m)]
    raise ValueError(tipo)


def main():
    casos = 3
    parar = 0
    for i, a in enumerate(sys.argv):
        if a == "--casos":
            casos = int(sys.argv[i + 1])
        if a == "--parar":
            parar = int(sys.argv[i + 1], 16)
    os.makedirs(T, exist_ok=True)
    exe = compila()
    rnd = random.Random(20261115)
    tot = ok = 0
    ieee_div = 0
    falhas = []
    for n in (64, 128, 256, 512, 1024, 2048):
        for tipo in ("uniforme", "espectro", "zeros", "pequeno", "grande", "bits"):
            for c in range(casos):
                buf = rnd.choice((0x10000, 0x20000, 0x8030 + 0x10 * rnd.randrange(64), 0x3F000 - 2 * n - 0x40))
                buf &= ~15
                ls = o.ls_do_job()
                for k in range(0x8030, o.LS_SIZE, 4):       # residuo no resto da LS: a folha so pode mexer no buffer
                    pass
                lixo = rnd.randbytes(o.LS_SIZE - 0x8030)
                ls[0x8030:] = lixo
                w = entrada(tipo, n, rnd)
                struct.pack_into(">%dI" % len(w), ls, buf, *w)
                cap = os.path.join(T, "imdct.rep")
                o.captura_run(cap, 0x2D48, {0: 0x20, 1: 0x3F800, 3: n, 4: buf}, bytes(ls))
                ref, g, j, _ = o.roda_ref(cap, [parar or 0x20])
                if j["erro"] or j["fim"] != "retorno":
                    falhas.append(("ref", n, tipo, c, j["erro"], j["fim"]))
                    continue
                open(os.path.join(T, "imdct.ls0"), "wb").write(ls)
                for fma3 in (1, 0):
                    r = subprocess.run([exe, os.path.join(T, "imdct.ls0"), str(n), hex(buf), os.path.join(T, "imdct.nat"),
                                        str(fma3)] + (["%X" % parar] if parar else []), capture_output=True, text=True)
                    nat = open(os.path.join(T, "imdct.nat"), "rb").read()
                    tot += 1
                    if "feito=1" in r.stdout and nat == ref:
                        ok += 1
                    else:
                        d = [k for k in range(0, o.LS_SIZE, 4) if nat[k:k + 4] != ref[k:k + 4]]
                        falhas.append(("nat", n, tipo, c, "fma3=%d" % fma3, r.stdout.strip(), len(d),
                                       ["%05X(+%X) ref=%s nat=%s" % (k, k - buf, ref[k:k + 4].hex(), nat[k:k + 4].hex()) for k in d[:6]]))
                if c == 0 and tipo == "uniforme" and not parar:
                    ri, _, ji, _ = o.roda_ref(cap, [0x20], float_ieee=True)
                    ieee_div += ri != ref
    print("IMDCT nativa x referencia: %d/%d iguais (LS inteira); controle IEEE divergiu em %d/6 tamanhos" % (ok, tot, ieee_div))
    for f in falhas[:12]:
        print("  FALHA", f)
    if "--tempo" in sys.argv:
        for n in (256, 2048):
            ls = o.ls_do_job()
            w = entrada("uniforme", n, rnd)
            struct.pack_into(">%dI" % len(w), ls, 0x10000, *w)
            open(os.path.join(T, "imdct.ls0"), "wb").write(ls)
            for fma3 in (1, 0):
                r = subprocess.run([exe, os.path.join(T, "imdct.ls0"), str(n), "0x10000", os.path.join(T, "imdct.nat"), str(fma3),
                                    "0", "2000"], capture_output=True, text=True)
                print("  tempo n=%d fma3=%d: %s" % (n, fma3, r.stdout.strip()))
    return 0 if ok == tot and not falhas else 1


if __name__ == "__main__":
    sys.exit(main())
