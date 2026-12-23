#!/usr/bin/env python3
"""gpl_check.py -- falha se o LBPKarting.exe tem codigo do RPCS3 (GPL).  T-071 (lbpk-nativo), spec §6 / CRITICA_DIA2 §7.6.

Uso:  python scripts/gpl_check.py <pasta-do-build | LBPKarting.exe> [--expect-gpl] [--quiet]

Le o .map do link (o build.bat liga /MAP) e confere, em ordem:
  1. ARQUIVO: nenhum simbolo atribuido a rpcs3_spu, rpcs3_rsx ou asmjit_static (as bibliotecas GPL do
     third_party_gpl/), nem a objeto cujo caminho tenha third_party_gpl;
  2. NOME: nenhum simbolo com identificador so do RPCS3 (spu_thread::, cpu_thread, named_thread, asmjit::, ...) -- pega o
     GPL que entrou por outra biblioteca (ex.: copiado para dentro do runtime);
  3. IMAGEM: o proprio .exe nao tem as cadeias que so o RPCS3 deixa (nome de classe/arquivo do RPCS3).
Sem .map, so o passo 3 roda e o resultado e INCONCLUSIVO-parcial (sai 3) a menos que --allow-no-map.
Saida: 0 = limpo; 1 = achou GPL; 2 = uso/arquivo ausente; 3 = so a imagem foi checada (sem .map).
--expect-gpl inverte (teste do teste): sai 0 so se ACHAR GPL (para provar que o verificador enxerga o exe com RPCS3).
Calibrado contra o exe GPL (build-lbpk-pod: 9669 simbolos em rpcs3_spu, 358 em asmjit_static) e contra o exe limpo
(build-lbpk-nativo-nogpl): 0 falsos positivos nos dois sentidos; ver docs/ALVO_SEM_GPL.md."""
import os, re, sys

GPL_ARCHIVES = ('rpcs3_spu', 'rpcs3_rsx', 'asmjit_static', 'rpcs3_rsx_bridge')
# Identificadores que so existem no codigo do RPCS3 (nenhum aparece nos 102 mil simbolos nao-GPL do exe de hoje).
GPL_IDENT = ('asmjit', 'spu_recompiler', 'spu_runtime', 'spu_interpreter_rt', 'named_thread', 'cpu_thread@', 'thread_ctrl',
             'atomic_wait_engine', 'SPUDisAsm', 'rpcs3_shim_', 'id_manager', 'lv2_obj@', 'spu_thread@', 'spu_cache',
             'perf_stat_local', 'fmt_class_string', 'rsx@@', '@rsx@', 'rsx_live_bridge', 'GLFragmentProgram',
             'VKFragmentProgram', 'VKGSRender', 'shared_mutex@@')
# Cadeias no .exe que so entram com o RPCS3 (calibrar: strings do exe GPL ausentes no limpo).
GPL_STRINGS = (b'SPUASMJIT', b'spu_recompiler', b'asmjit::', b'RPCS3_', b'rpcs3.exe', b'SPURS: SPU_CACHE',
               b'VKGSRender', b'rsx::thread')
ROW = re.compile(r'^ [0-9a-f]{4}:[0-9a-f]{8}\s+(\S+)\s+([0-9a-f]{16})\s+(?:f\s+i\s+|f\s+|i\s+)?(\S+)\s*$')


def find_paths(arg):
    if os.path.isdir(arg):
        exe = os.path.join(arg, 'LBPKarting.exe')
    else:
        exe = arg
    mp = os.path.splitext(exe)[0] + '.map'
    return exe, mp


def scan_map(mp):
    """Devolve (n_simbolos, achados_por_arquivo, achados_por_nome)."""
    n = 0
    by_arch, by_name = {}, {}
    ident_re = [(i, i) for i in GPL_IDENT]
    with open(mp, encoding='latin-1') as f:
        for line in f:
            m = ROW.match(line)
            if not m:
                continue
            n += 1
            sym, obj = m.group(1), m.group(3)
            arch = obj.split(':')[0] if ':' in obj else obj
            if arch in GPL_ARCHIVES or 'third_party_gpl' in obj.replace('\\', '/'):
                by_arch.setdefault(arch, []).append(sym)
                continue
            for ident, _ in ident_re:
                if ident in sym:
                    by_name.setdefault(ident, []).append((sym, obj))
                    break
    return n, by_arch, by_name


def scan_image(exe):
    hits = {}
    with open(exe, 'rb') as f:
        data = f.read()
    for s in GPL_STRINGS:
        c = data.count(s)
        if c:
            hits[s.decode()] = c
    return hits


def main(argv):
    quiet = '--quiet' in argv
    expect_gpl = '--expect-gpl' in argv
    allow_no_map = '--allow-no-map' in argv
    args = [a for a in argv[1:] if not a.startswith('--')]
    if len(args) != 1:
        print(__doc__)
        return 2
    exe, mp = find_paths(args[0])
    if not os.path.isfile(exe):
        print(f'gpl_check: {exe} nao existe')
        return 2
    found = False
    have_map = os.path.isfile(mp)
    if have_map:
        n, by_arch, by_name = scan_map(mp)
        if not quiet:
            print(f'gpl_check: {mp}: {n} simbolos')
        if n < 1000:
            print('gpl_check: .map com poucos simbolos -- formato inesperado, resultado nao confiavel')
            return 2
        for a, syms in sorted(by_arch.items()):
            found = True
            print(f'  GPL por arquivo: {a}: {len(syms)} simbolos (ex.: {syms[0][:90]})')
        for i, rows in sorted(by_name.items()):
            found = True
            print(f'  GPL por nome: "{i}": {len(rows)} simbolos (ex.: {rows[0][0][:90]} em {rows[0][1]})')
    else:
        print(f'gpl_check: sem {mp} (o build liga /MAP); so a imagem sera checada')
    img = scan_image(exe)
    for s, c in sorted(img.items()):
        found = True
        print(f'  GPL na imagem: "{s}" x{c} em {os.path.basename(exe)}')
    if expect_gpl:
        print('gpl_check --expect-gpl:', 'OK, enxerga o GPL' if found else 'FALHOU: nao viu GPL no exe que deveria ter')
        return 0 if found else 1
    if found:
        print('gpl_check: FALHOU -- ha codigo do RPCS3 (GPL) no exe')
        return 1
    if not have_map and not allow_no_map:
        print('gpl_check: INCONCLUSIVO (sem .map)')
        return 3
    print('gpl_check: PASS -- nenhum simbolo, arquivo ou cadeia do RPCS3 no exe')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
