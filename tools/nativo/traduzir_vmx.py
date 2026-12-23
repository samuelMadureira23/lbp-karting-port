#!/usr/bin/env python3
"""traduzir_vmx.py -- traduz funcoes liftadas cheias de VMX para "registradores vetoriais locais" (T-272).

O lift guarda os 32 registradores vetoriais na memoria do contexto, em ordem de byte do PS3, e escreve cada
instrucao como chamada ou laco de bytes sobre eles. Aqui o MESMO corpo liftado e reescrito linha a linha:
  - cada ctx->vr[N] que a funcao usa vira uma variavel local __m128i vN (4 palavras ja na ordem do PC);
  - cada instrucao VMX conhecida vira a operacao em linha do src/lbpk/native_vmx_ops.inc (os mesmos bits);
  - linha VMX desconhecida: os registradores que ela cita sao gravados no contexto, a linha original roda, e eles
    sao relidos (a traducao e total: o que nao conhece fica como estava);
  - chamada que recebe o ctx: os locais que podem estar mais novos que o contexto ("sujos") sao gravados antes, e
    depois dela so sao relidos os que ainda vao ser usados ("vivos"); todo return grava os sujos (ver traduzir()).
O resto (inteiros, desvios, memoria, FPU) fica byte a byte o texto do lift.

  python tools/nativo/traduzir_vmx.py --recomp work/recompiled_1.20 --out build-x/native_auto_body.inc [--lista arq | VA ...]
  --sabotar-fluxo X: controle negativo do verificador de fluxo (ver verificar())
  --censo: so conta, por funcao, linhas VMX traduzidas / de reserva / chamadas (para escolher o que entra)
A saida e codigo gerado do jogo: nao versionar. Prova: tools/nativo/prova_auto.py."""
import argparse, glob, os, re, sys

R = r'ctx->vr\[(\d+)\]'


TPL_TEXT = []      # os moldes literais, na ordem: a prova por operacao (prova_auto.py --ops) instancia cada um


def tpl(text):
    TPL_TEXT.append(text)
    """molde literal -> regex; @D@ @A@ @B@ @C@ = registrador, @E@ = expressao, @N@ = inteiro, @O@ = operador"""
    out = re.escape(text)
    for k in 'DABCS':
        out = out.replace(re.escape(f'@{k}@'), f'(?P<{k}>\\d+)')
    out = out.replace(re.escape('@E@'), '(?P<E>.+?)').replace(re.escape('@N@'), '(?P<N>-?\\d+)').replace(re.escape('@M@'), '(?P<M>\\d+)')
    out = out.replace(re.escape('@O@'), '(?P<O>[-+|^])').replace(re.escape('@O2@'), '(?P=O)')
    return re.compile('^' + out + '$')


V = lambda m, k: 'v' + m.group(k)
FLT3 = {'vmaddfp': 'nx_madd', 'vnmsubfp': 'nx_nmsub'}
FLT2 = {'vaddfp': 'nx_add', 'vsubfp': 'nx_sub', 'vmaxfp': 'nx_max', 'vminfp': 'nx_min'}
CMP = {'vcmpeqfp': 'nx_cmpeqfp', 'vcmpgefp': 'nx_cmpgefp', 'vcmpgtfp': 'nx_cmpgtfp', 'vcmpequw': 'nx_cmpequw',
       'vcmpgtsw': 'nx_cmpgtsw', 'vcmpgtuw': 'nx_cmpgtuw'}
BIT = {'|': '_mm_or_si128', '^': '_mm_xor_si128'}
ARI = {'+': '_mm_add_epi32', '-': '_mm_sub_epi32'}

# (regex, funcao que devolve (texto novo, [registradores escritos]))
RULES = [
    (tpl('{ uint64_t ea = @E@ & ~0xFULL; vm_raw_ld16(&ctx->vr[@D@], ea); }'),
     lambda m: (f'{{ uint64_t ea = {m["E"]} & ~0xFULL; {V(m, "D")} = nx_ld(ea); }}', [m['D']])),
    (tpl('{ uint64_t ea = @E@ & ~0xFULL; vm_raw_st16(ea, &ctx->vr[@S@]); }'),
     lambda m: (f'{{ uint64_t ea = {m["E"]} & ~0xFULL; nx_st(ea, {V(m, "S")}); }}', [])),
    (tpl('{ uint32_t* d = (uint32_t*)&ctx->vr[@D@]; uint32_t val = ((uint32_t*)&ctx->vr[@A@])[@M@]; d[0] = d[1] = d[2] = d[3] = val; }'),
     lambda m: (f'{V(m, "D")} = NX_SPLTW({V(m, "A")}, {m["M"]});', [m['D']])),
    (tpl('{ uint32_t v[4]; for(int i=0;i<4;i++) v[i]=(uint32_t)(int32_t)@N@; ppu_vstu4(&ctx->vr[@D@],v); }'),
     lambda m: (f'{V(m, "D")} = _mm_set1_epi32({m["N"]});', [m['D']])),
    (re.compile(rf'^vmx_(vmaddfp|vnmsubfp)\(&{R}, &{R}, &{R}, &{R}, ctx->vscr\);$'),
     lambda m: (f'v{m[2]} = {FLT3[m[1]]}(v{m[3]}, v{m[4]}, v{m[5]}, JM);', [m[2]])),
    (re.compile(rf'^vmx_(vaddfp|vsubfp|vmaxfp|vminfp)\(&{R}, &{R}, &{R}, ctx->vscr\);$'),
     lambda m: (f'v{m[2]} = {FLT2[m[1]]}(v{m[3]}, v{m[4]}, JM);', [m[2]])),
    (re.compile(rf'^vmx_vrefp\(&{R}, &{R}, ctx->vscr\);$'),
     lambda m: (f'v{m[1]} = nx_refp(v{m[2]}, JM);', [m[1]])),
    (re.compile(rf'^\(void\)vmx_({"|".join(CMP)})\(&{R}, &{R}, &{R}\);$'),
     lambda m: (f'v{m[2]} = {CMP[m[1]]}(v{m[3]}, v{m[4]});', [m[2]])),
    (re.compile(rf'^\{{ uint32_t _c6 = vmx_({"|".join(CMP)})\(&{R}, &{R}, &{R}\); ctx->cr = \(ctx->cr & ~0xF0u\) \| \(_c6 << 4\); \}}$'),
     lambda m: (f'{{ const nxv t_ = {CMP[m[1]]}(v{m[3]}, v{m[4]}); v{m[2]} = t_; ctx->cr = (ctx->cr & ~0xF0u) | (nx_c6(t_) << 4); }}', [m[2]])),
    (tpl('{ uint64_t* d = (uint64_t*)&ctx->vr[@D@]; uint64_t* a = (uint64_t*)&ctx->vr[@A@]; uint64_t* b = (uint64_t*)&ctx->vr[@B@]; d[0] = a[0] @O@ b[0]; d[1] = a[1] @O2@ b[1]; }'),
     lambda m: (f'{V(m, "D")} = {BIT[m["O"]]}({V(m, "A")}, {V(m, "B")});', [m['D']])),
    (tpl('{ uint64_t* d=(uint64_t*)&ctx->vr[@D@]; uint64_t* a=(uint64_t*)&ctx->vr[@A@]; uint64_t* b=(uint64_t*)&ctx->vr[@B@]; for(int i=0;i<2;i++) d[i]=a[i]&b[i]; }'),
     lambda m: (f'{V(m, "D")} = _mm_and_si128({V(m, "A")}, {V(m, "B")});', [m['D']])),
    (tpl('{ uint64_t* d=(uint64_t*)&ctx->vr[@D@]; uint64_t* a=(uint64_t*)&ctx->vr[@A@]; uint64_t* b=(uint64_t*)&ctx->vr[@B@]; d[0]=a[0]&~b[0]; d[1]=a[1]&~b[1]; }'),
     lambda m: (f'{V(m, "D")} = _mm_andnot_si128({V(m, "B")}, {V(m, "A")});', [m['D']])),
    (tpl('{ uint64_t* d=(uint64_t*)&ctx->vr[@D@]; uint64_t* a=(uint64_t*)&ctx->vr[@A@]; uint64_t* b=(uint64_t*)&ctx->vr[@B@]; d[0]=~(a[0]|b[0]); d[1]=~(a[1]|b[1]); }'),
     lambda m: (f'{V(m, "D")} = nx_nor({V(m, "A")}, {V(m, "B")});', [m['D']])),
    (tpl('{ uint64_t* d=(uint64_t*)&ctx->vr[@D@]; uint64_t* a=(uint64_t*)&ctx->vr[@A@]; uint64_t* b=(uint64_t*)&ctx->vr[@B@]; uint64_t* c=(uint64_t*)&ctx->vr[@C@]; d[0]=(a[0]&~c[0])|(b[0]&c[0]); d[1]=(a[1]&~c[1])|(b[1]&c[1]); }'),
     lambda m: (f'{V(m, "D")} = nx_sel({V(m, "A")}, {V(m, "B")}, {V(m, "C")});', [m['D']])),
    (tpl('{ uint8_t* a = (uint8_t*)&ctx->vr[@A@]; uint8_t* b = (uint8_t*)&ctx->vr[@B@]; uint8_t* c = (uint8_t*)&ctx->vr[@C@]; uint8_t* d = (uint8_t*)&ctx->vr[@D@]; uint8_t tmp[16]; for (int i = 0; i < 16; i++) { uint8_t sel = c[i] & 0x1F; tmp[i] = (sel < 16) ? a[sel] : b[sel - 16]; } memcpy(d, tmp, 16); }'),
     lambda m: (f'{V(m, "D")} = nx_perm({V(m, "A")}, {V(m, "B")}, {V(m, "C")});', [m['D']])),
    (tpl('{ uint32_t* d=(uint32_t*)&ctx->vr[@D@]; uint32_t* a=(uint32_t*)&ctx->vr[@A@]; uint32_t* b=(uint32_t*)&ctx->vr[@B@]; uint32_t t[4]; t[0]=a[0]; t[1]=b[0]; t[2]=a[1]; t[3]=b[1]; memcpy(d, t, 16); }'),
     lambda m: (f'{V(m, "D")} = _mm_unpacklo_epi32({V(m, "A")}, {V(m, "B")});', [m['D']])),
    (tpl('{ uint32_t* d=(uint32_t*)&ctx->vr[@D@]; uint32_t* a=(uint32_t*)&ctx->vr[@A@]; uint32_t* b=(uint32_t*)&ctx->vr[@B@]; uint32_t t[4]; t[0]=a[2]; t[1]=b[2]; t[2]=a[3]; t[3]=b[3]; memcpy(d, t, 16); }'),
     lambda m: (f'{V(m, "D")} = _mm_unpackhi_epi32({V(m, "A")}, {V(m, "B")});', [m['D']])),
    (tpl('{ uint8_t tmp[32]; memcpy(tmp, &ctx->vr[@A@], 16); memcpy(tmp+16, &ctx->vr[@B@], 16); memcpy(&ctx->vr[@D@], tmp + @M@, 16); }'),
     lambda m: (f'{V(m, "D")} = NX_SLDOI({V(m, "A")}, {V(m, "B")}, {m["M"]});', [m['D']])),
    (tpl('{ uint64_t ea = @E@; uint32_t sh = (uint32_t)(ea & 0xF); uint8_t* m = vm_base + (uint32_t)(ea & ~0xFULL); uint8_t* d = (uint8_t*)&ctx->vr[@D@]; for (int i = 0; i < 16; i++) d[i] = (sh + (uint32_t)i < 16) ? m[sh + i] : 0; }'),
     lambda m: (f'{{ uint64_t ea = {m["E"]}; {V(m, "D")} = nx_lvlx(ea); }}', [m['D']])),
    (tpl('{ uint64_t ea = @E@; uint32_t sh = (uint32_t)(ea & 0xF); uint8_t* m = vm_base + (uint32_t)(ea & ~0xFULL); uint8_t* d = (uint8_t*)&ctx->vr[@D@]; for (int i = 0; i < 16; i++) d[i] = ((uint32_t)i >= 16u - sh) ? m[i - (int)(16u - sh)] : 0; }'),
     lambda m: (f'{{ uint64_t ea = {m["E"]}; {V(m, "D")} = nx_lvrx(ea); }}', [m['D']])),
    (tpl('{ uint64_t ea = @E@; uint32_t sh = (uint32_t)(ea & 0xF); uint8_t* m = vm_base + (uint32_t)(ea & ~0xFULL); const uint8_t* s = (const uint8_t*)&ctx->vr[@S@]; for (uint32_t i = 0; i < 16u - sh; i++) m[sh + i] = s[i]; }'),
     lambda m: (f'{{ uint64_t ea = {m["E"]}; nx_stvlx(ea, {V(m, "S")}); }}', [])),
    (tpl('{ uint64_t ea = @E@; uint32_t sh = (uint32_t)(ea & 0xF); uint8_t* m = vm_base + (uint32_t)(ea & ~0xFULL); const uint8_t* s = (const uint8_t*)&ctx->vr[@S@]; for (uint32_t i = 16u - sh; i < 16u; i++) m[i - (16u - sh)] = s[i]; }'),
     lambda m: (f'{{ uint64_t ea = {m["E"]}; nx_stvrx(ea, {V(m, "S")}); }}', [])),
    (tpl('{ const uint8_t* a=(const uint8_t*)&ctx->vr[@A@]; const uint8_t* b=(const uint8_t*)&ctx->vr[@B@]; uint8_t d[16]; for(int i=0;i<4;i++){ uint32_t x=0,y=0; for(int k=0;k<4;k++){ x=(uint32_t)((x<<8)|a[i*4+k]); y=(uint32_t)((y<<8)|b[i*4+k]); } uint32_t r=(uint32_t)(x@O@y); for(int k=0;k<4;k++) d[i*4+k]=(uint8_t)(r>>(8*(4-1-k))); } memcpy(&ctx->vr[@D@], d, 16); }'),
     lambda m: (f'{V(m, "D")} = {ARI[m["O"]]}({V(m, "A")}, {V(m, "B")});', [m['D']]) if m['O'] in ARI else None),
    (re.compile(rf'^vmx_(vslw|vsrw|vsraw|vrlw)\(&{R}, &{R}, &{R}\);$'),
     lambda m: (f'v{m[2]} = nx_{m[1][1:]}(v{m[3]}, v{m[4]});', [m[2]])),
    (re.compile(rf'^vmx_(vcfsx|vcfux)\(&{R}, &{R}, (\d+)\);$'),
     lambda m: (f'v{m[2]} = nx_{m[1][1:]}(v{m[3]}, {m[4]});', [m[2]])),
    (re.compile(rf'^vmx_vrsqrtefp\(&{R}, &{R}, ctx->vscr\);$'),
     lambda m: (f'v{m[1]} = nx_rsqrte(v{m[2]}, JM);', [m[1]])),
    (re.compile(r'^\{ uint64_t ea = (?P<E>.+?); ea &= ~(?P<M>\d)ULL; \{ (?P<T>uint\d+_t) _e; memcpy\(&_e, \(const uint8_t\*\)&ctx->vr\[(?P<S>\d+)\] \+ \(ea & 15\), \d\); VM_RAW_ST\((?P=T), ea, _e\); \} \}$'),
     lambda m: (f'{{ uint64_t ea = {m["E"]}; ea &= ~{m["M"]}ULL; NX_STVE({m["T"]}, ea, v{m["S"]}); }}', [])),
]
CALL = re.compile(r'[(,]\s*ctx\s*[,)]')
RET = re.compile(r'\breturn;')


def carregar(recomp, want):
    found = {}; pre = None
    for f in sorted(glob.glob(os.path.join(recomp, 'ppu_recomp_[0-9]*.cpp'))):
        if len(found) == len(want): break
        txt = open(f, encoding='utf-8', errors='replace').read()
        if pre is None:
            pre = txt[:re.search(r'^void func_[0-9A-F]{8}\(ppu_context\* ctx\) \{', txt, re.M).start()]
        for v in want:
            if v in found: continue
            head = f'\nvoid func_{v}(ppu_context* ctx) {{'
            i = txt.find(head)
            if i < 0: continue
            j = txt.index('\n}\n', i)
            found[v] = txt[i + len(head):j]
    return found, pre


LABEL = re.compile(r'^(loc_[0-9A-Za-z_]+):$')
GOTO = re.compile(r'\bgoto\s+(loc_[0-9A-Za-z_]+)\s*;')


def bits(regs):
    b = 0
    for r in regs: b |= 1 << int(r)
    return b


def lista(b): return [r for r in range(32) if b >> r & 1]


def componentes(n, succ):
    """componente fortemente conexo de cada linha (Tarjan, sem recursao): duas linhas no mesmo = estao num laco"""
    idx = [-1] * n; low = [0] * n; comp = [-1] * n; na_pilha = [False] * n
    pilha = []; cont = 0; nc = 0
    for raiz in range(n):
        if idx[raiz] >= 0: continue
        trab = [(raiz, iter(sorted(t for t in succ[raiz] if t < n)))]
        idx[raiz] = low[raiz] = cont; cont += 1; pilha.append(raiz); na_pilha[raiz] = True
        while trab:
            v, it = trab[-1]
            avancou = False
            for w in it:
                if idx[w] < 0:
                    idx[w] = low[w] = cont; cont += 1; pilha.append(w); na_pilha[w] = True
                    trab.append((w, iter(sorted(t for t in succ[w] if t < n))))
                    avancou = True
                    break
                if na_pilha[w]: low[v] = min(low[v], idx[w])
            if avancou: continue
            trab.pop()
            if trab: low[trab[-1][0]] = min(low[trab[-1][0]], low[v])
            if low[v] == idx[v]:
                while True:
                    w = pilha.pop(); na_pilha[w] = False; comp[w] = nc
                    if w == v: break
                nc += 1
    return comp


def verificar(lines, kind, succ, pred, use, dfn, todos, din, lout, lin0, flush, direto_ld, direto_st):
    """Validacao da traducao, independente das analises que decidiram o que emitir: percorre o que VAI ser emitido e
    prova, para todo caminho do grafo (inclusive os blocos que nenhum caso de teste executa), que
      - todo local lido por uma linha traduzida, gravado antes de chamada/return ou gravado numa aresta esta VALIDO
        (foi carregado ou definido desde a ultima vez que o contexto mudou por fora);
      - toda linha original que roda direto no contexto (chamada, return, stvx direto) encontra o contexto EM DIA
        para todo registrador que ela pode ler (chamada e return: todos).
    Estado por registrador: L = local valido, C = contexto em dia. Juncao = E (vale so o que vale por todas as
    entradas); ponto fixo a partir do otimista. Devolve (lista de erros, numero de exigencias conferidas)."""
    n = len(lines); FIM = n; ALL = todos
    Lin = [ALL] * n; Cin = [ALL] * n
    erros = []; conf = [0]

    def arestas(i, L, C, check):
        def exige(S, V, que):
            if not check: return
            conf[0] += 1
            if S & ~V: erros.append(f'linha {i} ({kind[i]}): {que} v{lista(S & ~V)} | {lines[i][:70]}')
        k = kind[i]; res = {}
        if k == 'call':
            exige(din[i], L, 'grava antes da chamada local nao valido')
            exige(ALL, C | din[i], 'chamada com o contexto atrasado em')
            pula = bool(GOTO.search(lines[i]))          # goto dentro da linha da chamada sairia antes da recarga
            for t in succ[i]:
                if t != FIM: res[t] = (0 if pula else lout[i], ALL)
            return res
        if k == 'ret':
            exige(din[i], L, 'grava antes do return local nao valido')
            exige(ALL, C | din[i], 'return com o contexto atrasado em')
        elif k == 'fb':
            exige(use[i], L, 'grava antes da linha de reserva local nao valido')
            L |= use[i]; C |= use[i]
        elif k == 'vmx':
            if i in direto_ld: C |= dfn[i]; L &= ~dfn[i]
            elif i in direto_st: exige(use[i], C, 'stvx direto com o contexto atrasado em')
            else:
                exige(use[i], L, 'le local nao valido')
                L |= dfn[i]; C &= ~dfn[i]
        for t in succ[i]:
            if t == FIM: continue
            f = flush[i].get(t, 0)
            exige(f, L, f'grava na aresta para a linha {t} local nao valido')
            res[t] = (L, C | f)
        return res

    for check in (False, True):
        mudou = True
        while mudou:
            mudou = False
            novoL = [ALL] * n; novoC = [ALL] * n
            novoL[0] = lin0                           # a entrada da funcao: carregados os de lin0, contexto em dia
            for i in range(n):
                for t, (l, c) in arestas(i, Lin[i], Cin[i], False).items():
                    novoL[t] &= l; novoC[t] &= c
            if novoL != Lin or novoC != Cin: Lin, Cin = novoL, novoC; mudou = True
        if check:
            for i in range(n): arestas(i, Lin[i], Cin[i], True)
    return erros, conf[0]


def traduzir(va, body, cov0=0, sabotar=None):
    """devolve (texto C da funcao, estatistica, blocos de cobertura) ou (None, motivo).

    Cada registrador vetorial que a funcao cita vira um local. Em cada ponto, para cada registrador, o local esta
    SUJO (mais novo que o contexto), LIMPO (igual) ou VELHO (o contexto e que vale). Analises de fluxo sobre as
    linhas (rotulos e gotos do lift; aresta a mais so deixa tudo mais conservador):
      1. SUJO, para frente. Num rotulo fica sujo so o que chega sujo por TODAS as entradas, mais o que chega sujo
         por uma aresta de dentro de um laco (senao gravaria a cada volta). O que chega sujo por uma entrada e nao fica
         e gravado NAQUELA aresta. Assim a saida rapida de uma funcao (if (...) goto epilogo) nao paga pelo que o
         caminho longo sujou.
      2. VIVO, para tras: o local ainda vai ser lido. Gravar e ler. Depois de uma chamada que recebe o ctx so se
         recarrega o que esta vivo; na entrada da funcao, idem. Como gravar e um uso, todo registrador gravado
         esta valido por qualquer caminho (se algo o deixou velho sem redefinicao no meio, ele estava vivo ali e
         foi recarregado).
      3. Salvar/restaurar de prologo e epilogo direto no contexto: stvx de registrador que nao esta sujo roda como
         a linha original (o contexto vale); lvx cujo destino nao e lido depois roda como a linha original e o
         local fica velho. O par salva/restaura de v20-v31 custa entao o mesmo que no lift.
    Chamada: grava os sujos antes. Return: grava os sujos."""
    lines = [l.strip() for l in body.split('\n')]
    lines = [l for l in lines if l] + ['return;']           # o fim do corpo e um return como os outros
    n = len(lines)
    kind = [''] * n; text = list(lines); use = [0] * n; dfn = [0] * n; regra = [-1] * n
    st = {'vmx': 0, 'ok': 0, 'reserva': 0, 'chamadas': 0, 'linhas': n - 1, 'desconhecidas': {}}
    labels = {}; todos = 0
    for i, l in enumerate(lines):
        m = LABEL.match(l)
        if m: labels[m[1]] = i
        regs = re.findall(R, l)
        is_call = bool(CALL.search(l))
        if not regs:
            kind[i] = 'call' if is_call else 'ret' if RET.search(l) else 'plain'
            st['chamadas'] += is_call
            continue
        st['vmx'] += 1
        new = None
        if not is_call:
            for k, (rx, fn) in enumerate(RULES):
                m = rx.match(l)
                if m:
                    new = fn(m)
                    if new: regra[i] = k
                    break
        if new:
            st['ok'] += 1
            kind[i] = 'vmx'; text[i] = new[0]
            toks = re.findall(r'\bv(\d+)\b', new[0])
            dfn[i] = bits(new[1])
            use[i] = bits(r for r in set(toks) if r not in new[1] or toks.count(r) > 1)
        else:
            if is_call or RET.search(l) or 'goto' in l:
                return None, f'linha VMX com chamada/desvio: {l[:120]}'
            st['reserva'] += 1
            key = re.sub(r'\d+', 'N', l)[:90]
            st['desconhecidas'][key] = st['desconhecidas'].get(key, 0) + 1
            kind[i] = 'fb'; use[i] = dfn[i] = bits(regs)
        todos |= use[i] | dfn[i]
    # arestas
    FIM = n
    succ = []
    for i, l in enumerate(lines):
        sc = set()
        for g in GOTO.findall(l):
            if g not in labels: return None, f'goto para fora da funcao: {g}'
            sc.add(labels[g])
        if RET.search(l): sc.add(FIM)
        if not (l == 'return;' or re.match(r'^goto\s+loc_[0-9A-Za-z_]+\s*;$', l)):
            sc.add(i + 1 if i + 1 < n else FIM)
        succ.append(sc)
    pred = [[] for _ in range(n + 1)]
    for i, sc in enumerate(succ):
        for t in sc: pred[t].append(i)
    LD, ST = 0, 1                       # RULES[0] = lvx, RULES[1] = stvx
    comp = componentes(n, succ)
    # "lido de verdade" (sem contar gravacao): para escolher os lvx que podem ir direto ao contexto
    rin = [0] * (n + 1); mudou = True
    while mudou:
        mudou = False
        for i in range(n - 1, -1, -1):
            o = 0
            for t in succ[i]: o |= rin[t]
            k = kind[i]
            v = 0 if k == 'call' else (use[i] | (o & ~dfn[i])) if k in ('vmx', 'fb') else o
            if v != rin[i]: rin[i] = v; mudou = True
    rout = [0] * n
    for i in range(n):
        for t in succ[i]: rout[i] |= rin[t]
    direto_ld = {i for i in range(n) if regra[i] == LD and not (dfn[i] & rout[i])}
    while True:
        # 1. SUJO
        din = [0] * (n + 1); dout = [0] * n; mudou = True
        def T(i, d):
            k = kind[i]
            if k == 'call': return 0
            if k == 'fb' or i in direto_ld: return d & ~dfn[i]
            if k == 'vmx': return d | dfn[i]
            return d
        while mudou:
            mudou = False
            for i in range(n):
                ps = pred[i]
                if ps:
                    must = -1; loop = 0
                    for q in ps:
                        must &= dout[q]
                        if comp[q] == comp[i]: loop |= dout[q]
                    if i == 0: must = 0            # a entrada da funcao tambem chega aqui, sem nada sujo
                    d = (must & 0xFFFFFFFF) | loop
                else:
                    d = 0
                o = T(i, d)
                if d != din[i] or o != dout[i]: din[i] = d; dout[i] = o; mudou = True
        flush = [{t: dout[i] & ~din[t] for t in succ[i] if t < n} for i in range(n)]      # gravado na aresta i -> t
        direto_st = {i for i in range(n) if regra[i] == ST and not (use[i] & din[i])}
        # 2. VIVO
        lin = [0] * (n + 1); lout = [0] * n; mudou = True
        while mudou:
            mudou = False
            for i in range(n - 1, -1, -1):
                o = 0
                for t in succ[i]:
                    o |= lin[t]
                    if t < n: o |= flush[i][t]
                k = kind[i]
                if k == 'call': v = din[i]
                elif k == 'ret': v = din[i] | o
                elif i in direto_ld or i in direto_st: v = o
                elif k in ('vmx', 'fb'): v = use[i] | (o & ~dfn[i])
                else: v = o
                if o != lout[i] or v != lin[i]: lout[i] = o; lin[i] = v; mudou = True
        ruim = {i for i in direto_ld if dfn[i] & lout[i]}       # o destino ainda e lido/gravado depois: lvx normal
        if not ruim: break
        direto_ld -= ruim
    if sabotar == 'aresta': flush = [{t: 0 for t in f} for f in flush]         # controles negativos do verificador:
    elif sabotar == 'recarga': lout = [0] * n                                   # cada um tira uma das pecas que o
    elif sabotar == 'entrada': lin[0] = 0                                       # alocador decide; o verificador tem
    elif sabotar == 'direto': direto_st = {i for i in range(n) if regra[i] == ST}     # de reprovar
    erros, conf = verificar(lines, kind, succ, pred, use, dfn, todos, din, lout, lin[0], flush, direto_ld, direto_st)
    st['conferidas'] = conf
    if erros: return None, f'verificador: {len(erros)} erro(s), o primeiro: {erros[0]}'
    OUT = lambda b: ''.join(f'nx_out(&ctx->vr[{r}], v{r}); ' for r in lista(b))
    IN = lambda b: ''.join(f'v{r} = nx_in(&ctx->vr[{r}]); ' for r in lista(b))
    out = []; cov = []           # cov: [indice global do bloco, linhas VMX no bloco]
    def bloco():
        cov.append([cov0 + len(cov), 0])
        out.append(f'NX_COV({cov[-1][0]});')
    bloco()
    def desvio(m, i):               # goto com gravacao na aresta
        f = flush[i].get(labels[m[1]], 0)
        if f: st['arestas'] += 1
        return '{ ' + OUT(f) + m[0] + ' }' if f else m[0]
    st['gravados'] = st['recarregados'] = st['arestas'] = 0
    for i, l in enumerate(lines):
        k = kind[i]
        if k == 'call':
            out.append('{ ' + OUT(din[i]) + l + ' ' + IN(lout[i]) + 'JM = nx_jm(ctx->vscr); }')
            st['gravados'] += len(lista(din[i])); st['recarregados'] += len(lista(lout[i]))
        elif k == 'ret':
            if i == n - 1: out.append(OUT(din[i]).rstrip() or ';')
            else: out.append(RET.sub('{ ' + OUT(din[i]) + 'return; }', GOTO.sub(lambda m, i=i: desvio(m, i), l)))
        elif k == 'vmx':
            out.append(l if i in direto_ld or i in direto_st else text[i]); cov[-1][1] += 1
        elif k == 'fb':
            rs = use[i]
            out.append('{ ' + OUT(rs) + l + ' ' + IN(rs) + ('JM = nx_jm(ctx->vscr); ' if 'vscr' in l else '') + '}'); cov[-1][1] += 1
        else:
            out.append(GOTO.sub(lambda m, i=i: desvio(m, i), l))
            if 'ctx->vscr' in l and re.search(r'ctx->vscr\s*(=|\|=|&=)', l): out.append('JM = nx_jm(ctx->vscr);')
        if i + 1 < n and (i + 1) in succ[i]:
            f = flush[i].get(i + 1, 0)
            if f: out.append(OUT(f).rstrip()); st['arestas'] += 1
            if LABEL.match(l) or len(succ[i]) > 1: bloco()
    regs = lista(todos)
    head = [f'NH_TGT static void a_{va}(ppu_context* ctx) {{',
            '        nxv JM = nx_jm(ctx->vscr);']
    if regs:
        head.append('        nxv ' + ', '.join(f'v{r} = nx_in(&ctx->vr[{r}])' if lin[0] >> r & 1 else f'v{r}' for r in regs) + ';')
    st['regs'] = len(regs); st['entrada'] = len(lista(lin[0])); st['blocos'] = len(cov); st['diretos'] = len(direto_ld) + len(direto_st)
    return '\n'.join(head + ['        ' + o for o in out] + ['}', '']), st, cov


def norm(v): return v.upper().replace('0X', '').replace('FUNC_', '').zfill(8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--recomp', required=True); ap.add_argument('--out'); ap.add_argument('--lista')
    ap.add_argument('--pre', help='onde gravar o preambulo do lift (auxiliares que o corpo usa)')
    ap.add_argument('--censo', action='store_true'); ap.add_argument('--folhas', action='store_true', help='so funcoes sem chamada')
    ap.add_argument('--sabotar-fluxo', choices=['aresta', 'recarga', 'entrada', 'direto'],
                    help='controle negativo do verificador: tira uma decisao do alocador; as funcoes que dependem dela tem de sair FORA')
    ap.add_argument('vas', nargs='*')
    a = ap.parse_args()
    vas = list(a.vas); corpos = {}
    if a.lista:
        for l in open(a.lista, encoding='utf-8'):
            l = l.split('#')[0].strip()
            if l:
                vas.append(l.split()[0])
                if len(l.split()) > 1: corpos[norm(l.split()[0])] = l.split()[1].lower()     # sse | fma | ambos
    want = []
    for v in vas:
        v = norm(v)
        if v not in want: want.append(v)
    found, pre = carregar(a.recomp, want)
    fora = 0; conferidas = 0
    funcs = []; names = []; covs = []          # covs: (indice do bloco, VA, linhas VMX no bloco), para a cobertura da prova
    for v in want:
        if v not in found:
            print(f'{v} nao achei no lift', file=sys.stderr); continue
        r = traduzir(v, found[v], len(covs), a.sabotar_fluxo)
        if r[0] is None:
            fora += 1
            print(f'{v} FORA: {r[1]}', file=sys.stderr); continue
        txt, st, cov = r
        if a.folhas and st['chamadas']:
            print(f'{v} FORA: {st["chamadas"]} chamadas (so folhas)', file=sys.stderr); continue
        if a.censo:
            print(f'{v} linhas {st["linhas"]} vmx {st["vmx"]} traduzidas {st["ok"]} reserva {st["reserva"]} chamadas {st["chamadas"]} regs {st["regs"]} entrada {st["entrada"]} blocos {st["blocos"]} diretos {st["diretos"]} arestas {st["arestas"]} por chamada: grava {st["gravados"] / max(1, st["chamadas"]):.1f} recarrega {st["recarregados"] / max(1, st["chamadas"]):.1f}'
                  + ''.join(f'\n      {n}x {k}' for k, n in sorted(st['desconhecidas'].items(), key=lambda x: -x[1])[:4]))
        funcs.append(txt); names.append(v); covs += [(k, v, nv) for k, nv in cov]; conferidas += st['conferidas']
    print(f'traduzidas {len(names)} funcoes, {fora} fora; verificador de fluxo: {conferidas} exigencias conferidas em todos os caminhos, 0 erros nas traduzidas',
          file=sys.stderr)
    if a.out:
        new = ('/* GERADO por tools/nativo/traduzir_vmx.py a partir do lift (codigo do jogo): NAO versionar.\n'
               ' * Incluido duas vezes pelo native_auto.cpp (com e sem FMA3), dentro de um namespace. */\n'
               + '\n'.join(funcs)
               + '\n#define NHA_LIST(X) ' + ' '.join(f'X({v}, {int(corpos.get(v, "ambos") in ("sse", "ambos"))}, {int(corpos.get(v, "ambos") in ("fma", "ambos"))})' for v in names) + '\n'
               + f'#define NHA_COV_N {len(covs)}\n#define NHA_COV_BLOCKS(X) ' + ' '.join(f'X({k}, 0x{v}u, {nv})' for k, v, nv in covs) + '\n')
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        open(a.out, 'w', encoding='utf-8', newline='\n').write(new)
    if a.pre:
        new = '/* GERADO por tools/nativo/traduzir_vmx.py: o preambulo dos fontes liftados. NAO versionar. */\n' + pre
        os.makedirs(os.path.dirname(os.path.abspath(a.pre)), exist_ok=True)
        open(a.pre, 'w', encoding='utf-8', newline='\n').write(new)
    return 0


if __name__ == '__main__':
    sys.exit(main())
