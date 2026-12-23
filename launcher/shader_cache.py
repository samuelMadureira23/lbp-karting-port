"""Gancho do cache de shaders (T-015; molde do All-Stars T-266/T-514).

O Karting traz 239 pares de shader Cg já compilados para o RSX em USRDIR/DATA/SHADERS (.cgv vértice, .cgf fragmento).
O compilador/tradutor do port ainda não existe: aqui fica só o que o launcher precisa para quando existir.
- Pasta: <pasta do exe>/shadercache/. Pronto = existe 'ready-<SHA-256 do exe>.txt' com a identidade das fontes.
- Identidade das fontes = SHA-256 de cada .cgv/.cgf do jogo do usuário + versão. Exe novo (outro SHA) ou shaders
  diferentes (outro jogo/atualização) => marcador não confere => recompila sozinho. Lição do All-Stars: atualizar o
  launcher sem recompilar deixou a biblioteca incompleta (38 mil em vez de ~46 mil).
- Pré-compilar: '<exe> --precompile-shaders' (stdout '[shc] precompile N/M' e '[shc] precompile done M/M'). Só exes que
  tiverem a opção (o texto aparece no exe) pré-compilam; nos outros o JOGAR segue como antes.
"""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

SHC_FLAG = "--precompile-shaders"
_SHC_RE = re.compile(r"\[shc\] precompile (?:done )?(\d+)/(\d+)")
HIDDEN_CMD = {"creationflags": 0x08000000} if os.name == "nt" else {}        # CREATE_NO_WINDOW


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


def cache_ready(exe, identity, hasher=sha256_file):
    try:
        return json.loads(marker(exe, hasher).read_text(encoding="utf-8")) == identity
    except (OSError, ValueError):
        return False


def mark_ready(exe, identity, hasher=sha256_file):
    m = marker(exe, hasher)
    m.parent.mkdir(parents=True, exist_ok=True)
    tmp = m.with_name(m.name + ".tmp")
    tmp.write_text(json.dumps(identity), encoding="utf-8")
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


def needs_precompile(exe, game_dir, version="01.20", hasher=sha256_file):
    """True se o exe sabe pré-compilar e o cache não confere com este exe + estes shaders."""
    if not Path(exe).is_file() or not supports_precompile(exe):
        return False
    return not cache_ready(exe, shader_source_identity(game_dir, version), hasher)


def precompile(exe, env, game_dir, version="01.20", progress=None, popen=subprocess.Popen, logs=None):
    """Roda o exe com --precompile-shaders; progress(n, m) a cada linha '[shc]'. Grava o marcador se terminar com 0."""
    ident = shader_source_identity(game_dir, version)
    logf = None
    if logs:
        Path(logs).mkdir(parents=True, exist_ok=True)
        logf = open(Path(logs) / "shaders.log", "w", encoding="utf-8", errors="replace")
    try:
        p = popen([str(exe), SHC_FLAG], cwd=str(Path(exe).parent), env=env, stdout=subprocess.PIPE,
                  stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **HIDDEN_CMD)
        for line in p.stdout:
            if logf:
                logf.write(line)
            nm = parse_shc(line)
            if nm and progress:
                progress(*nm)
        code = p.wait()
    finally:
        if logf:
            logf.close()
    if code == 0:
        mark_ready(exe, ident)
    return code
