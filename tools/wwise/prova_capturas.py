#!/usr/bin/env python3
"""prova_capturas.py (T-273) -- capturas REAIS do job Vorbis do Wwise (6AFF0CB1AB0BB036): prova, tempo e perfil.

Entrada: capturas SPUREP01 de job (SPU_JOB_CAPTURE=<arq>,40,<ms>,0 com o lift de sempre). Tres perguntas:
 1. ORACULO  (D:\\PS3Descomp\\tools\\difftest_spu\\run.py): o lift de sempre fez o que o codigo original faz?
             Com os controles negativos (--float ieee e 1 byte de PUT trocado), que tem de reprovar.
 2. REPLAY   (LBPKarting.exe --spu-replay): o lift de sempre, o lift alternativo (SPU_WWISE_FAST=1) e o alternativo
             com as folhas nativas (SPU_WWISE_NATIVE=1) refazem cada captura: mesma sequencia de DMA, mesmos bytes em
             cada PUT, mesma LS final. E quanto tempo cada um leva (processo quente, SPU_REPLAY_REPEAT).
 3. PERFIL   (spu_ref_w --perfil): passos de SPU por funcao do job, para escolher a proxima folha.

Uso: python tools/wwise/prova_capturas.py "work/spu_oraculo/wwise/cap/c1.rep.*" [--exe <exe>] [--so perfil|replay|oraculo]
     [--max N] [--saida work/spu_oraculo/wwise/prova.json]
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

FP = 0x6AFF0CB1AB0BB036
DIFF = r"D:\PS3Descomp\tools\difftest_spu\run.py"
# Entradas das funcoes do job (docs/WWISE_NATIVO.md).
FUNCS = [(0x0, "entrada"), (0x30, "get_bits"), (0xB0, "pacote"), (0x900, "residuo"), (0x1720, "f1720"), (0x18D0, "f18D0"),
         (0x1A48, "codebook"), (0x2268, "res_a"), (0x2558, "res_b"), (0x27E8, "f27E8"), (0x2830, "setup_bloco"),
         (0x2BA0, "f2BA0"), (0x2CE8, "f2CE8"), (0x2D48, "imdct"), (0x3A98, "janela"), (0x3FF8, "floor_curva"),
         (0x43C0, "f43C0"), (0x43D8, "floor"), (0x4A78, "main"), (0x5708, "dados")]


def funcao_de(pc, funcs=None):
    nome = "?"
    for a, n in (funcs or FUNCS):
        if pc >= a:
            nome = n
    return nome


def alvos(qual):
    """Os jobs a provar: [(nome, fp, funcoes, tem_nativo)]. '' = so o Vorbis; 'todos' = Vorbis + cadeia Ak; ou um nome."""
    vorbis = ("job_6aff", FP, FUNCS, True)
    INFO["job_6aff"] = (o.JOB_BIN, 40, 56)
    if not qual:
        return [vorbis]
    import cadeia
    rt = os.path.join(o.RAIZ, "work", "spu", "lifted_wwise", "lifted_rt")
    out = [vorbis] if qual in ("todos", "job_6aff") else []
    for j in cadeia.jobs():
        if qual not in ("todos", j["nome"]):
            continue
        INFO[j["nome"]] = (j["bin"], j["img"], j["alt"])
        fs = []
        try:
            for l in open(os.path.join(rt, j["pref_tip"] + "hooks.txt")):
                fs.append(int(l.split()[0], 16))
        except OSError:
            pass
        # as funcoes do job: as do lift tipado (o arquivo de ganchos so tem a entrada; a lista toda vem do fuzz)
        try:
            for l in open(os.path.join(o.RAIZ, "work", "spu", "lifted_wwise", "tipado_teste", j["nome"], "akt_hooks.txt")):
                fs.append(int(l.split()[0], 16))
        except OSError:
            pass
        out.append((j["nome"], j["fp"], [(f, "f%05X" % f) for f in sorted(set(fs))] + [(j["code_end"], "dados")], False))
    return out


INFO = {}        # nome do job -> (binario, imagem do lift de sempre, imagem alternativa); alvos() preenche
_BIN = {}


def e_do_job(cap, nome):
    """A captura e deste job? Compara o comeco da LS com o binario do job, menos os 4 bytes de 0x1C8: o runtime grava
    ali o spuNum antes de capturar (T-041), e por isso a impressao digital do cabecalho de uma captura REAL nunca e a
    do job (so as capturas sinteticas do oraculo.py levam a do job)."""
    arq = INFO[nome][0]
    if arq not in _BIN:
        _BIN[arq] = open(arq, "rb").read()
    b = _BIN[arq]
    with open(cap, "rb") as f:
        h = f.read(40)
        if h[:8] != b"SPUREP01":
            return False
        tgpr, tls, tbin = struct.unpack_from("<3I", h, 20)
        if tbin != len(b):
            return False
        f.seek(40 + tgpr)
        ls = f.read(len(b))
    return ls[:0x1C8] == b[:0x1C8] and ls[0x1CC:] == b[0x1CC:]


def normaliza(cap, nome, pasta):
    """Copia da captura para a REFERENCIA: devolve a LS[0x1C8:0x1CC] ao codigo do job. O runtime grava ali o spuNum
    (o job fica na LS 0 no port; no PS3 esse endereco e do kernel). O lift roda codigo estatico e nao ve a troca; a
    referencia interpreta a LS e, nos jobs que EXECUTAM 0x1C8 (6AFF, 0544, 68F5), para num `stop 0` aos ~200 passos
    (veredito 'sequencia' em todas). Se o job lesse 0x1C8 como dado a copia divergiria do lift: fica conservador."""
    b = _BIN[INFO[nome][0]]
    c = bytearray(open(cap, "rb").read())
    off = 40 + struct.unpack_from("<I", c, 20)[0]
    c[off + 0x1C8:off + 0x1CC] = b[0x1C8:0x1CC]
    os.makedirs(pasta, exist_ok=True)
    dst = os.path.join(pasta, os.path.basename(cap))
    open(dst, "wb").write(c)
    return dst


def ls_final(rel):
    """Quantas capturas fecham com a LS final igual a do jogo, fora os 4 bytes do spuNum (0x1C8) que a copia trocou."""
    n = ig = gp = 0
    for it in (rel or {}).get("capturas", []):
        f = it.get("final") or {}
        if not f.get("tem"):
            continue
        n += 1
        lista = (f.get("ls_diferente") or {}).get("lista") or []
        if all(a >= 0x1C8 and b <= 0x1CC for a, b in lista):
            ig += 1
        if not f.get("gpr_diferentes"):
            gp += 1
    # registradores: o lift tipado do job inteiro so devolve r0, r1 e r3 (os de um job que acabou ninguem le), entao
    # em captura feita com SPU_WWISE_TYPED_JOB=1 eles diferem da referencia por construcao; a LS tem de bater.
    return "LS %d/%d, registradores %d/%d" % (ig, n, gp, n)


def cabecalho(cap):
    with open(cap, "rb") as f:
        h = f.read(40)
    if h[:8] != b"SPUREP01":
        return None
    ver, img, modo, tgpr, tls, tbin = struct.unpack_from("<6I", h, 8)
    fp = struct.unpack_from("<Q", h, 32)[0]
    return {"img": img, "modo": modo, "bin": tbin, "fp": fp}


def oraculo_run(caps, extra, saida):
    cmd = [sys.executable, DIFF] + caps + ["--tabelas", o.TABELAS, "--saida", saida] + extra
    r = subprocess.run(cmd, capture_output=True, text=True)
    linhas = [l for l in (r.stdout + r.stderr).splitlines() if l.strip()]
    try:
        rel = json.load(open(saida))
    except Exception:
        rel = None
    return linhas, rel


def conta_vereditos(rel):
    c = {}
    itens = rel if isinstance(rel, list) else (rel or {}).get("capturas", (rel or {}).get("casos", []))
    for it in itens:
        v = it.get("veredito", "?")
        c[v] = c.get(v, 0) + 1
    return c


def troca_put(cap, dest):
    """Copia a captura com 1 byte do primeiro PUT trocado (controle negativo). Devolve False se nao ha PUT."""
    b = bytearray(open(cap, "rb").read())
    pos = 40 + 2048 + 0x40000
    while pos + 16 <= len(b):
        cmd, lsa, ea, size = struct.unpack_from("<4I", b, pos)
        if cmd == 0xFFFFFFFF:
            break
        pos += 16
        if cmd >= 0x80000000:          # leitura de canal: evento sem bytes
            continue
        pos += size                    # o que havia na memoria do jogo em EA (entrada do GET; antes do PUT)
        if (cmd & 0x20) and not (cmd & 0x40):
            if size:                   # os bytes que o job escreveu
                b[pos + size // 2] ^= 0x10
                open(dest, "wb").write(b)
                return True
            pos += size
    return False


def replay(exe, cap, env_extra, pref, voltas=3, repete=20, img=None):
    env = dict(os.environ)
    env.update(env_extra)
    if img is not None:
        # captura real: a impressao digital do cabecalho nao identifica o job (ver e_do_job), entao o replay confia
        # no id de imagem do cabecalho (SPU_REPLAY_NOFP=1) e a copia leva a imagem que este modo quer rodar
        b = bytearray(open(cap, "rb").read())
        struct.pack_into("<I", b, 12, img)
        cap = pref + ".cap"
        open(cap, "wb").write(b)
        env["SPU_REPLAY_NOFP"] = "1"
    env["SPU_REPLAY_REPEAT"] = str(repete)
    melhor, falha = None, None
    for _ in range(voltas):
        r = subprocess.run([exe, "--spu-replay", cap, "lift", pref], capture_output=True, text=True, env=env,
                           cwd=os.path.join(o.RAIZ, "work"))
        try:
            j = json.load(open(pref + ".json"))
        except Exception:
            return None, (r.stderr or r.stdout)[-300:]
        if j["status"] != "ok":
            return j, (r.stderr or r.stdout)[-300:]
        if melhor is None or j["elapsed_ms"] - j["dma_ms"] < melhor["elapsed_ms"] - melhor["dma_ms"]:
            melhor = j
        falha = (r.stderr or "")
    return melhor, falha


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("capturas", nargs="+")
    ap.add_argument("--exe", default=os.path.join(o.RAIZ, "build-lbpk-fable-wwise", "LBPKarting.exe"))
    ap.add_argument("--so", default="", help="oraculo | replay | perfil (padrao: os tres)")
    ap.add_argument("--max", type=int, default=0)
    ap.add_argument("--typed", default="", help="modo extra: SPU_WWISE_TYPED=<lista hex de entradas> (ou 1 = todas)")
    ap.add_argument("--modos", default="", help="so estes modos do replay (nomes separados por virgula)")
    ap.add_argument("--saida", default=os.path.join(o.RAIZ, "work", "spu_oraculo", "wwise", "prova.json"))
    ap.add_argument("--job", default="", help="job_62b1 ... | todos (Vorbis + cadeia Ak); padrao: so o Vorbis (6AFF)")
    a = ap.parse_args()
    a.exe = os.path.abspath(a.exe)      # o replay roda com cwd = work/
    lista = alvos(a.job)
    if not lista:
        sys.exit("job desconhecido: " + a.job)
    tudo, rc = {}, 2
    for nome, fp, funcs, nativo in lista:
        print("=== %s (fp %016X)" % (nome, fp))
        r = prova(a, nome, fp, funcs, nativo)
        if r is not None:
            tudo[nome] = r
            rc = 0
    json.dump(tudo if a.job else tudo.get("job_6aff", {}), open(a.saida, "w"), indent=1)
    return rc


def prova(a, nome_job, fp_job, funcs, nativo):
    caps = []
    for p in a.capturas:
        caps += sorted(glob.glob(p)) or [p]
    caps = [c for c in caps if os.path.isfile(c) and not c.endswith((".json", ".bin", ".ls", ".gpr", ".prof", ".neg"))]
    bons = []
    for c in caps:
        h = cabecalho(c)
        if h and not (h["modo"] & 0x80000000) and (h["fp"] == fp_job or e_do_job(c, nome_job)):
            bons.append(c)
    print("capturas: %d arquivos, %d sao jobs do %s" % (len(caps), len(bons), nome_job))
    if a.max:
        bons = bons[:a.max]
    if not bons:
        return None
    T = os.path.join(o.RAIZ, "work", "spu_oraculo", "wwise", "t")
    os.makedirs(T, exist_ok=True)
    res = {"capturas": len(bons)}
    norm = [normaliza(c, nome_job, os.path.join(T, "norm")) for c in bons] if nome_job in INFO and all(
        e_do_job(c, nome_job) for c in bons) else bons

    if a.so in ("", "oraculo"):
        linhas, rel = oraculo_run(norm, [], os.path.join(T, "orac.json"))
        res["oraculo"] = conta_vereditos(rel)
        res["ls_final"] = ls_final(rel)
        res["passos_oraculo"] = (rel or {}).get("resumo", {}).get("passos")
        res["bytes_put"] = (rel or {}).get("resumo", {}).get("bytes_put")
        print("ORACULO (o que rodou no jogo x codigo original):", res["oraculo"], "| final igual:",
              res["ls_final"], "| passos", res["passos_oraculo"], "| bytes de PUT", res["bytes_put"])
        linhas, rel = oraculo_run(norm[:8], ["--float", "ieee"], os.path.join(T, "orac_ieee.json"))
        res["controle_ieee"] = conta_vereditos(rel)
        print("  controle --float ieee (tem de divergir quando ha float):", res["controle_ieee"])
        neg = os.path.join(T, "put_trocado.neg")
        feito = next((c for c in norm if troca_put(c, neg)), None)
        if feito:
            linhas, rel = oraculo_run([neg], [], os.path.join(T, "orac_neg.json"))
            res["controle_put"] = conta_vereditos(rel)
            print("  controle 1 byte de PUT trocado (tem de divergir):", res["controle_put"])
        else:
            print("  controle de PUT: nenhuma captura com PUT")

    if a.so in ("", "replay"):
        modos = [("lift de sempre", {}),
                 ("relift", {"SPU_WWISE_FAST": "1", "SPU_REPLAY_ANYIMG": "1"}),
                 ("relift+nativo", {"SPU_WWISE_FAST": "1", "SPU_WWISE_NATIVE": "1", "SPU_REPLAY_ANYIMG": "1"}),
                 ("tipado", {"SPU_WWISE_FAST": "1", "SPU_WWISE_TYPED_JOB": "1", "SPU_REPLAY_ANYIMG": "1"}),
                 ("tipado+nativo", {"SPU_WWISE_FAST": "1", "SPU_WWISE_TYPED_JOB": "1", "SPU_WWISE_NATIVE": "1",
                                    "SPU_REPLAY_ANYIMG": "1"})]
        if a.typed:      # ganchos tipados so nestas funcoes (isolar uma que diverge): lista hex de entradas
            modos.append(("tipado[%s]" % a.typed, {"SPU_WWISE_FAST": "1", "SPU_WWISE_TYPED": a.typed, "SPU_REPLAY_ANYIMG": "1"}))
        if not nativo:   # cadeia Ak: a imagem alternativa e a mesma traducao do lift; o que muda e o lift tipado
            modos = [modos[0], ("alternativo", modos[1][1]), modos[3]]
        if a.modos:
            modos = [m for m in modos if m[0] in a.modos.split(",") or m[0] == "lift de sempre"]
        tab = {m[0]: {"ok": 0, "us": 0.0, "falhas": []} for m in modos}
        por_cap = []
        for c in bons:
            linha = {"cap": os.path.basename(c)}
            for nome, env in modos:
                j, err = replay(a.exe, c, env, os.path.join(T, "rp_real"),
                                img=INFO[nome_job][2 if env.get("SPU_WWISE_FAST") else 1])
                if j and j["status"] == "ok":
                    tab[nome]["ok"] += 1
                    us = (j["elapsed_ms"] - j["dma_ms"]) * 1000.0
                    tab[nome]["us"] += us
                    linha[nome] = us
                else:
                    tab[nome]["falhas"].append((os.path.basename(c), j, (err or "").replace("\n", " / ")[-200:]))
            por_cap.append(linha)
        res["replay"] = {}
        base = None
        for nome, _ in modos:
            t = tab[nome]
            # tempo so das capturas em que os tres modos fecharam: soma comparavel
            comuns = [l for l in por_cap if all(m[0] in l for m in modos)]
            soma = sum(l[nome] for l in comuns)
            base = base or soma or 1.0
            res["replay"][nome] = {"ok": t["ok"], "us_medio": soma / max(1, len(comuns)), "rel": soma / base}
            print("REPLAY %-22s ok %d/%d   %.1f us/job (%d comuns)   %.2fx do lift de sempre" % (
                nome, t["ok"], len(bons), soma / max(1, len(comuns)), len(comuns), soma / base))
            for f in t["falhas"][:3]:
                print("   FALHA", f)
        res["por_captura"] = por_cap

    if a.so in ("", "perfil"):
        ref = o.ref_exe()
        tot = {}
        passos = []
        for c in norm:
            pf = os.path.join(T, "perfil_real.tsv")
            r = subprocess.run([ref, c, "--tabelas", o.TABELAS, "--perfil", pf], capture_output=True, text=True)
            n = 0
            try:
                for l in open(pf):
                    pc, k = l.split()
                    f = funcao_de(int(pc, 16), funcs)
                    tot[f] = tot.get(f, 0) + int(k)
                    n += int(k)
            except Exception:
                continue
            passos.append(n)
        s = sum(tot.values()) or 1
        res["perfil"] = {"passos_por_job": s / max(1, len(passos)), "min": min(passos or [0]), "max": max(passos or [0]),
                         "funcoes": {k: v / s for k, v in tot.items()}}
        print("PERFIL: %.0f passos de SPU por job (min %d, max %d)" % (s / max(1, len(passos)), min(passos or [0]), max(passos or [0])))
        for k, v in sorted(tot.items(), key=lambda x: -x[1]):
            print("   %-12s %5.1f%%" % (k, 100.0 * v / s))
    return res


if __name__ == "__main__":
    sys.exit(main())
