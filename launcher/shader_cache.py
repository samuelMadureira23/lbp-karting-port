"""Gancho do cache de shaders (T-015; molde do All-Stars T-266/T-514).

O Karting traz os shaders Cg já compilados para o RSX em USRDIR/DATA/SHADERS (.cgv, .cgf e os .TEMPLATE.BIN). O exe os lê do
disco do próprio jogador, traduz e compila antes de jogar (T-359); aqui fica o que o launcher precisa para pedir isso.
- Pasta: <pasta do exe>/shadercache/. Pronto = existe 'ready-<SHA-256 do exe>.txt' com a identidade das fontes, e o preparo
  fez pelo menos 1 item (T-425: sem o ELF o exe fazia 0/0, saía com 0 e o marcador dizia "pronto").
- O exe só lê os programas do disco se receber o ELF, e o que ele compila depende das chaves do jogo: o ambiente tem de ser o
  mesmo do JOGAR (core.shader_env).
- Opcionais, ao lado do exe ou em launcher/shaders/: lbpk_shaders.cfxt (que combinações de shader e estado o jogo usa: só
  hashes e números) e lbpk_usados.lst (quais carregar primeiro). Sem a tabela o exe prepara os shaders do disco, de
  vértice (T-440: paradas de 1 a 2 s na primeira corrida) e de pixel (T-359: 0,1 s cada), e sai com SO_VERTICES; o estado de
  desenho (PSO) o jogo cria jogando.
- O preparo roda em prioridade baixa: o PC de quem baixa continua usável.
- O cache do build do Dono (build-dono*) nunca é preparado por aqui (scripts/preparar_dono.py).
- Identidade das fontes = SHA-256 de cada .cgv/.cgf do jogo do usuário + versão. Exe novo (outro SHA) ou shaders
  diferentes (outro jogo/atualização) => marcador não confere => recompila sozinho. Lição do All-Stars: atualizar o
  launcher sem recompilar deixou a biblioteca incompleta (38 mil em vez de ~46 mil).
- Pré-compilar: '<exe> --precompile-shaders <ELF>' (stdout '[shc] precompile N/M' e '[shc] precompile done M/M'). Só exes que
  tiverem a opção (o texto aparece no exe) pré-compilam; nos outros o JOGAR segue como antes.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

SHC_FLAG = "--precompile-shaders"
_SHC_RE = re.compile(r"\[shc\] precompile (?:done )?(\d+)/(\d+)")
_DONE_RE = re.compile(r"\[shc\] precompile done (\d+)/(\d+)")
TABELA, USADOS = "lbpk_shaders.cfxt", "lbpk_usados.lst"
PASTA_DADOS = Path(__file__).resolve().parent / "shaders"        # o que veio no pacote
MARCA = 2                                   # versão do marcador: os da 1 podem ser de um preparo 0/0 e não valem mais
NADA_FEITO = -1                             # precompile(): o exe saiu com 0 sem preparar nada
CHAVES_TEXTO = ("RSX_FP_FIXES", "RSX_SHADOW_RSX_ORDER")   # mudam o texto dos shaders do disco; a escala não entra: o exe monta as 4 (T-463)
SO_VERTICES = 4                             # sem tabela, os shaders do disco ficaram prontos (vale como pronto); nome da T-440, antes dos de pixel
HIDDEN_CMD = {"creationflags": 0x08000000} if os.name == "nt" else {}        # CREATE_NO_WINDOW
PREPARO_CMD = {"creationflags": 0x08000000 | 0x40} if os.name == "nt" else {}  # e IDLE_PRIORITY_CLASS: só usa CPU que sobra


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def shader_dir(game_dir):
    return Path(game_dir) / "USRDIR" / "DATA" / "SHADERS"


def shader_source_identity(game_dir, version="01.20", hasher=sha256_file):
    """Identidade dos shaders do disco/atualização do usuário: lista (nome, tamanho, SHA-256) dos .cgv/.cgf."""
    d = shader_dir(game_dir)
    files = sorted(p for p in d.iterdir() if p.suffix.lower() in (".cgv", ".cgf")) if d.is_dir() else []
    if not files:
        raise RuntimeError("não achei os shaders (.cgv/.cgf) do jogo; preparo não confirmado")
    table = [[p.name.lower(), p.stat().st_size, hasher(p)] for p in files]
    return {"schema": 1, "game_version": version, "count": len(table),
            "table_sha256": hashlib.sha256(json.dumps(table).encode()).hexdigest()}


def cache_dir(exe):
    return Path(exe).parent / "shadercache"


def marker(exe, hasher=sha256_file):
    return cache_dir(exe) / f"ready-{hasher(exe)}.txt"


def dado(exe, nome):
    """Arquivo opcional do preparo: ao lado do exe ou em launcher/shaders/. None = não veio."""
    for d in (Path(exe).parent, PASTA_DADOS):
        if (d / nome).is_file():
            return d / nome
    return None


def do_dono(exe):
    return Path(exe).resolve().parent.name.lower().startswith("build-dono")


def chaves_texto(env):
    """T-470: as chaves do jogo que mudam o texto dos shaders, como o exe as lê (máscara 0x.. ou decimal; ligada = começa por 1).
    Só as que saem do padrão, para o marcador de antes desta mudança continuar valendo em quem não liga nenhuma."""
    r = {}
    m = re.match(r"\s*(0[xX][0-9a-fA-F]+|\d+)", str((env or {}).get(CHAVES_TEXTO[0]) or ""))
    v = m.group(1) if m else "0"
    n = int(v, 16) if v[:2].lower() == "0x" else int(v, 8 if re.fullmatch(r"0[0-7]+", v) else 10)
    if n:
        r[CHAVES_TEXTO[0]] = n
    if str((env or {}).get(CHAVES_TEXTO[1]) or "").startswith("1"):
        r[CHAVES_TEXTO[1]] = 1
    return r


def _marca(exe, identity, itens, hasher=sha256_file, env=None):
    """O que o marcador guarda. A tabela entra: quando ela chegar (ou mudar), o preparo é refeito. As chaves também (T-470)."""
    tab = dado(exe, TABELA)
    m = dict(identity, marca=MARCA, itens=int(itens), tabela=hasher(tab) if tab else "")
    ch = chaves_texto(env)
    return dict(m, chaves=ch) if ch else m


def cache_ready(exe, identity, hasher=sha256_file, env=None):
    try:
        m = json.loads(marker(exe, hasher).read_text(encoding="utf-8"))
        return m.get("itens", 0) > 0 and m == _marca(exe, identity, m["itens"], hasher, env)
    except (OSError, ValueError, AttributeError, TypeError):
        return False


def mark_ready(exe, identity, itens, hasher=sha256_file, env=None):
    if itens <= 0:
        raise ValueError("preparo sem nenhum item não é pronto")
    m = marker(exe, hasher)
    m.parent.mkdir(parents=True, exist_ok=True)
    tmp = m.with_name(m.name + ".tmp")
    tmp.write_text(json.dumps(_marca(exe, identity, itens, hasher, env)), encoding="utf-8")
    os.replace(tmp, m)


def supports_precompile(exe):
    """O exe tem a opção? (o nome da opção aparece no binário; exe ausente = não)."""
    try:
        return SHC_FLAG.encode() in Path(exe).read_bytes()
    except OSError:
        return False


def parse_shc(line):
    m = _SHC_RE.search(line)
    return (int(m.group(1)), int(m.group(2))) if m else None


def needs_precompile(exe, game_dir, version="01.20", hasher=sha256_file, env=None):
    """True se o exe sabe pré-compilar e o cache não confere com este exe + estes shaders + as chaves de texto do `env` do JOGAR."""
    if not Path(exe).is_file() or do_dono(exe) or not supports_precompile(exe):
        return False
    return not cache_ready(exe, shader_source_identity(game_dir, version), hasher, env)


def precompile(exe, elf, env, game_dir, version="01.20", progress=None, popen=subprocess.Popen, logs=None):
    """Roda o exe com --precompile-shaders <ELF>; progress(n, m) a cada linha '[shc]'. Grava o marcador só se tiver preparado
    algo e terminar com 0, ou com SO_VERTICES sem haver tabela; devolve o código do exe, ou NADA_FEITO (0/0)."""
    if do_dono(exe):
        raise ValueError("o cache do build do Dono não é preparado pelo launcher")
    exe, elf = Path(exe).resolve(), Path(elf).resolve()      # o exe roda na pasta dele: caminho relativo não abriria a tabela
    ident = shader_source_identity(game_dir, version)
    env, tab, usados = dict(env), dado(exe, TABELA), dado(exe, USADOS)
    if tab:
        env.setdefault("RSX_CFX_TABLE", str(tab))
    lista = cache_dir(exe) / "warm_used.lst"
    if usados and not lista.exists():                 # a lista do próprio jogador, quando existe, vale mais
        lista.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(usados, lista)
    itens = 0
    logf = None
    if logs:
        Path(logs).mkdir(parents=True, exist_ok=True)
        logf = open(Path(logs) / "shaders.log", "w", encoding="utf-8", errors="replace")
    try:
        p = popen([str(exe), SHC_FLAG, str(elf)], cwd=str(Path(exe).parent), env=env, stdout=subprocess.PIPE,
                  stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **PREPARO_CMD)
        for line in p.stdout:
            if logf:
                logf.write(line)
            fim = _DONE_RE.search(line)
            if fim:
                itens = int(fim.group(1))
            nm = parse_shc(line)
            if nm and progress:
                progress(*nm)
        code = p.wait()
    finally:
        if logf:
            logf.close()
    if code == 0 and itens <= 0:
        return NADA_FEITO
    if code == 0 or (code == SO_VERTICES and not tab and itens > 0):
        mark_ready(exe, ident, itens, env=env)
    return code
