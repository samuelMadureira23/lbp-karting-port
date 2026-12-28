#!/usr/bin/env python3
"""extrair_lift.py -- copia o corpo liftado de funcoes PPU para um .cpp com outro nome (T-272, lbpk-fable-quente).

O PORT_NATIVE_HOT desvia a entrada da funcao liftada para o codigo nativo; o modo sombra e as provas precisam
da ORIGINAL ainda chamavel. Este script le RECOMP_DIR (codigo gerado, fora do git) e escreve, na pasta do build,
`nho_<VA>` = o mesmo texto de `func_<VA>`, com um contador volatil no comeco (o corpo fica diferente do original,
entao o linker nao funde os dois com /OPT:ICF e o desvio nao pega a copia).

  python tools/nativo/extrair_lift.py --recomp work/recompiled_1.20 --out build-x/native_hot_orig.cpp 001E2610 00F88AA8 ...
A saida e codigo gerado do jogo: nao versionar."""
import argparse, glob, os, re, sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--recomp', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--prefix', default='nho_')
    ap.add_argument('--lista', action='append', default=[], help='arquivo com um VA por linha (1a coluna; # comenta)')
    ap.add_argument('--troca', action='append', default=[], help='nome=outro: troca o identificador nos corpos copiados (T-429)')
    ap.add_argument('vas', nargs='*')
    a = ap.parse_args()
    vas = list(a.vas)
    for f in a.lista:
        for l in open(f, encoding='utf-8'):
            l = l.split('#')[0].strip()
            if l: vas.append(l.split()[0])
    want = []
    for v in vas:
        v = v.upper().replace('0X', '').zfill(8)
        if v not in want: want.append(v)
    found = {}
    preamble = None
    for f in sorted(glob.glob(os.path.join(a.recomp, 'ppu_recomp_[0-9]*.cpp'))):
        if len(found) == len(want): break
        txt = open(f, encoding='utf-8', errors='replace').read()
        if not any(f'void func_{v}(ppu_context* ctx) {{' in txt for v in want if v not in found): continue
        if preamble is None:
            preamble = txt[:re.search(r'^void func_[0-9A-F]{8}\(ppu_context\* ctx\) \{', txt, re.M).start()]
        for v in want:
            if v in found: continue
            head = f'void func_{v}(ppu_context* ctx) {{'
            i = txt.find('\n' + head)
            if i < 0: continue
            i += 1
            j = txt.index('\n}\n', i) + 3
            found[v] = txt[i + len(head):j]
    miss = [v for v in want if v not in found]
    if miss:
        print('extrair_lift: nao achei', miss, file=sys.stderr); return 1
    for t in a.troca:
        de, para = t.split('=')
        for v in want: found[v] = re.sub(rf'\b{de}\b', para, found[v])
    out = ['/* GERADO por tools/nativo/extrair_lift.py a partir do lift (codigo do jogo): NAO versionar. */\n', preamble]
    out += [f'void {p}(ppu_context* ctx);\n' for p in sorted({t.split('=')[1] for t in a.troca})]
    for v in want:
        out.append(f'\nvolatile unsigned long long {a.prefix}n_{v};\nvoid {a.prefix}{v}(ppu_context* ctx) {{\n        {a.prefix}n_{v} = {a.prefix}n_{v} + 1;')
        out.append(found[v])
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    open(a.out, 'w', encoding='utf-8', newline='\n').write(''.join(out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
