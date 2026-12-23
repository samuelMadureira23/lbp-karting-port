#!/usr/bin/env python3
"""gerar_fila_audio.py -- T-406/T-414: gera, na pasta do build, o que o src/lbpk/fila_audio.cpp precisa da versao que esta sendo
compilada. Le src/lbpk/fila_audio_versoes.txt (tabela por versao), acha no lift a linha cujo codigo tem a FORMA esperada (as
gravacoes da insercao, na ordem, e o laco que esvazia pela cabeca) e escreve:
  - a copia das 3 funcoes do lift com o nome fa_<VA>; na que insere, a chamada a fila_audio_insere antes das gravacoes;
  - fila_audio_tabela: SHA-256 do EBOOT e os pares funcao do lift / copia. O exe confere o SHA antes de ligar.
Nenhuma linha serve = tabela vazia (o conserto fica desligado e o log diz), nunca build quebrado nem endereco adivinhado.
Saida = codigo gerado do jogo: nao versionar. Teste: python tools/nativo/gerar_fila_audio.py --teste"""
import argparse, glob, os, re, subprocess, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
CAB = '#include "ppu_recomp.h"\n'
DECL = ('struct FilaAudioTabela { const char* versao; const char* sha256; void (*lift[3])(ppu_context*); void (*copia[3])(ppu_context*); };\n'
        'extern const FilaAudioTabela fila_audio_tabela;\n')
ACESSO = re.compile(r'vm_(?:rd|read|wr|write)32\(\s*ctx->gpr\[\d+\]\s*[,+]\s*(-?\w+)')


def acessos(trecho):
    """[(r|w, deslocamento)] dos acessos de 32 bits do trecho, na ordem (serve aos dois dialetos do lift)."""
    return [('r' if re.match(r'vm_r', m[0]) else 'w', int(m[1], 0)) for m in ACESSO.finditer(trecho)]


def forma_ok(corpos, ini, fim):
    """None se as 3 funcoes tem a forma esperada; senao, o motivo."""
    insere, esvazia, destroi = corpos
    a, b = f'\nloc_{ini}:\n', f'\nloc_{fim}:\n'
    if insere.count(a) != 1 or insere.count(b) != 1: return 'rotulos da insercao'
    t = insere.split(a)[1].split(b)[0]
    if acessos(t) != [('w', 0x14), ('r', 0x78), ('w', 4), ('w', 0), ('w', 4), ('w', 0x78)] or 'func_' in t:
        return f'gravacoes da insercao: {acessos(t)}'
    for nome, c in (('esvazia', esvazia), ('destroi', destroi)):
        if ('r', 0x7C) not in acessos(c): return f'{nome} nao le a cabeca da fila'
    return None


def le_tabela(p):
    for l in open(p, encoding='utf-8'):
        c = l.split('#')[0].split()
        if c: yield c


def corpos_do_lift(recomp, vas):
    r = {}
    for f in sorted(glob.glob(os.path.join(recomp, 'ppu_recomp_[0-9]*.cpp'))):
        t = open(f, encoding='utf-8', errors='replace').read()
        for v in vas:
            i = t.find(f'\nvoid func_{v}(ppu_context* ctx) {{')
            if v not in r and i >= 0: r[v] = t[i:t.index('\n}\n', i) + 3]
        if len(r) == len(vas): break
    return [r.get(v) for v in vas]


def gera(recomp, tabela, out):
    for versao, sha, *vas, ini, fim in le_tabela(tabela):
        corpos = corpos_do_lift(recomp, vas)
        motivo = 'funcao ausente no lift' if None in corpos else forma_ok(corpos, ini, fim)
        if motivo:
            print(f'gerar_fila_audio: {versao} nao serve a este lift ({motivo})'); continue
        r = subprocess.call([sys.executable, os.path.join(AQUI, 'extrair_lift.py'), '--recomp', recomp, '--out', out, '--prefix', 'fa_', *vas])
        if r: return r
        t = open(out, encoding='utf-8').read()
        a = f'\nloc_{ini}:\n'
        t = t.replace(a, a + '        if (fila_audio_insere((uint32_t)ctx->gpr[30], (uint32_t)ctx->gpr[29], (uint32_t)ctx->gpr[31])) '
                      f'goto loc_{fim};\n')
        i = t.index('\nvolatile unsigned long long fa_n_')
        t = t[:i] + '\nbool fila_audio_insere(uint32_t g, uint32_t pedido, uint32_t id);   /* fila_audio.cpp */\n' + t[i:]
        t += '\n' + DECL + f'const FilaAudioTabela fila_audio_tabela = {{ "{versao}", "{sha}",\n    {{ ' + ', '.join('func_' + v for v in vas) \
             + ' },\n    { ' + ', '.join('fa_' + v for v in vas) + ' } };\n'
        open(out, 'w', encoding='utf-8', newline='\n').write(t)
        print(f'gerar_fila_audio: {versao}'); return 0
    print('gerar_fila_audio: AVISO, nenhuma versao da tabela serve; AUDIO_FILA_SEGURA fica sem efeito neste exe')
    open(out, 'w', encoding='utf-8', newline='\n').write(CAB + DECL + 'const FilaAudioTabela fila_audio_tabela = {};\n')
    return 0


def teste():
    boa = '\nloc_A:\n vm_wr32(ctx->gpr[29], 0x14, 29, x);\n y = vm_rd32(ctx->gpr[30], 0x78, 30);\n vm_wr32(ctx->gpr[5], 0x4, 5, x);\n' \
          ' vm_wr32(ctx->gpr[3], 0x0, 3, x);\n vm_wr32(ctx->gpr[3], 0x4, 3, x);\n vm_wr32(ctx->gpr[30], 0x78, 30, x);\nloc_B:\n'
    velha = re.sub(r'(vm_(?:rd|wr)32\(ctx->gpr\[\d+\]), (\w+), \d+', r'\1 + \2', boa).replace('vm_rd', 'vm_read').replace('vm_wr32', 'vm_write32')
    laco = ' x = vm_rd32(ctx->gpr[31], 0x7C, 31);'
    assert forma_ok([boa, laco, laco], 'A', 'B') is None
    assert forma_ok([velha, laco, laco], 'A', 'B') is None
    linhas = boa.split('\n')
    linhas[4], linhas[5] = linhas[5], linhas[4]
    assert forma_ok(['\n'.join(linhas), laco, laco], 'A', 'B')            # outra ordem de gravacao
    assert forma_ok([boa.replace('0x78', '0x7C'), laco, laco], 'A', 'B')   # outro deslocamento
    assert forma_ok([boa.replace('loc_A', 'loc_C'), laco, laco], 'A', 'B')
    assert forma_ok([boa, laco.replace('0x7C', '0x80'), laco], 'A', 'B')
    print('6 casos OK'); return 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--recomp'); ap.add_argument('--tabela'); ap.add_argument('--out'); ap.add_argument('--teste', action='store_true')
    a = ap.parse_args()
    sys.exit(teste() if a.teste else gera(a.recomp, a.tabela, a.out))
