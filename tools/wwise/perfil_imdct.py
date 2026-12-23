#!/usr/bin/env python3
"""perfil_imdct.py (T-273) -- roda a IMDCT original (0x2D48 do job 6AFF) na referencia com entrada sintetica e
mostra os passos por trecho. Serve para saber onde a funcao gasta as instrucoes antes de reescrever."""
import random
import struct
import sys
import time

sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0])
import oraculo as o

SECS = [(0x2D48, 'ini'), (0x2DC0, 'laco1'), (0x2E38, 'laco2'), (0x2EC8, 'laco3'), (0x2F98, 'passo3'),
        (0x3170, 'borboleta8'), (0x3430, 'bitrev'), (0x34F8, 'passo7a'), (0x3658, 'passo7b'), (0x3728, 'final'),
        (0x37AC, 'troca'), (0x3820, 'fin_interp'), (0x39F0, 'fin_1'), (0x3A98, 'fim')]

random.seed(1)
for n in [int(x) for x in sys.argv[1:]] or (2048, 256, 64):
    ls = o.ls_do_job()
    buf = 0x10000
    for i in range(n // 2):
        struct.pack_into(">f", ls, buf + 4 * i, random.uniform(-1, 1))
    cap = o.RAIZ + '/work/spu_oraculo/wwise/t/imdct_%d.rep' % n
    o.captura_run(cap, 0x2D48, {0: 0x20, 1: 0x3F000, 3: n, 4: buf}, bytes(ls))
    t = time.time()
    ls1, g, j, prof = o.roda_ref(cap, [0x20], perfil=True)
    print(n, "passos", j["passos"], "fim", j["fim"], "erro", j["erro"], "%.2fs" % (time.time() - t))
    diff = [i for i in range(0, o.LS_SIZE, 4) if ls1[i:i + 4] != ls[i:i + 4]]
    print("  LS mudou: %d palavras, de %05X a %05X" % (len(diff), diff[0], diff[-1] + 4))
    tot = sum(prof.values())
    for k, (a, nm) in enumerate(SECS[:-1]):
        b = SECS[k + 1][0]
        s = sum(v for p, v in prof.items() if a <= p < b)
        if s:
            print("   %-10s %6d %5.1f%%" % (nm, s, 100 * s / tot))
