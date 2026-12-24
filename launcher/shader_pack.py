"""T-421 para quem baixa: garante o <cache>/shc_pack.bin (shaders num arquivo só) quando a chave RSX_SHC_PACK está ligada.

O jogo só ACRESCENTA a um arquivo que já existe; quem cria é este passo, no fim do PREPARAR:
- há shaders soltos no cache: '<exe> --pack-shaders' junta tudo (relê, confere e troca de nome);
- cache vazio (1ª instalação, sem a tabela de combinações): grava um arquivo válido com 0 entradas, e a 1ª corrida já enche;
- arquivo bom: fica. De outra versão, cortado ou estragado: é refeito. Sobra de acréscimos > LIMITE_CAUDA: é compactado.
Nada aqui barra o jogo: sem o arquivo, ou com um que não confere, ele lê os soltos como antes ("loose files, as before").
Formato: libs/video/rsx_shc_pack.h (PkHdr, 128 bytes). Versão nova do formato lá = mudar VERSAO aqui.
"""
import os
import struct
import subprocess
from pathlib import Path

import shader_cache

CHAVE, FLAG, NOME = "RSX_SHC_PACK", "--pack-shaders", "shc_pack.bin"
MAGIA, VERSAO = 0x314B434150434853, 1                    # "SHCPACK1"
CAB = struct.Struct("<QIIQIIQQQQ7QQ")                     # magia, versão, tamanho, id, n_ent, n_blob, off_blob, off_ent, fim, hash
TAM = CAB.size
LIMITE_CAUDA = 64 << 20
PRAZO_S = 600
FALHOU = "Shaders: o arquivo único não foi criado; o jogo usa os arquivos soltos."
_INI, _PRIMO, _M64 = 0xCBF29CE484222325, 0x100000001B3, (1 << 64) - 1


def _hash(dados, h=_INI):
    for b in dados:
        h = ((h ^ b) * _PRIMO) & _M64
    return h


def caminho(exe):
    return shader_cache.cache_dir(exe) / NOME


def suporta(exe):
    try:
        return FLAG.encode() in Path(exe).read_bytes()
    except OSError:
        return False


def confere(arq):
    """(motivo ou None, bytes acrescentados pelo jogo). As mesmas checagens do jogo ao abrir, menos a de cada shader."""
    try:
        with open(arq, "rb") as f:
            cab = f.read(TAM)
            tam = os.fstat(f.fileno()).st_size
            if len(cab) < TAM:
                return "cortado", 0
            magia, versao, n, _id, n_ent, n_blob, off_blob, off_ent, fim, h_tab, *_, h_cab = CAB.unpack(cab)
            if magia != MAGIA:
                return "não é um pacote de shaders", 0
            if versao != VERSAO or n != TAM:
                return "de outra versão", 0
            if _hash(cab[:-8]) != h_cab:
                return "cabeçalho não confere", 0
            if fim > tam:
                return "cortado", 0
            if off_blob < TAM or off_ent != off_blob + n_blob * 24 or fim != (off_ent + n_ent * 40 + 15) & ~15:
                return "tabelas fora do lugar", 0
            f.seek(off_blob)
            if _hash(f.read(off_ent + n_ent * 40 - off_blob)) != h_tab:
                return "tabelas não conferem", 0
            return None, tam - fim
    except FileNotFoundError:
        return "não existe", 0
    except OSError as e:
        return f"não abre ({e})", 0


def vazio(ident=None):
    """Bytes de um pacote válido sem nenhuma entrada; o jogo acrescenta a ele."""
    ident = ident or int.from_bytes(os.urandom(8), "little") or 1
    corpo = CAB.pack(MAGIA, VERSAO, TAM, ident, 0, 0, TAM, TAM, TAM, _INI, *[0] * 7, 0)[:-8]
    return corpo + struct.pack("<Q", _hash(corpo))


def _grava_vazio(arq):
    """Cria sem nunca trocar um arquivo que tenha aparecido no meio (jogo aberto, outro PREPARAR)."""
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_name(f"{NOME}.{os.getpid()}.tmp")
    tmp.write_bytes(vazio())
    try:
        os.rename(tmp, arq)                               # no Windows falha se o destino existir
    finally:
        tmp.unlink(missing_ok=True)


def _ha_soltos(pasta):
    try:
        with os.scandir(pasta) as it:
            return any(e.name.endswith((".dxbc", ".pwr")) for e in it)
    except OSError:
        return False


def _limpa_tmp(pasta):
    for t in Path(pasta).glob(NOME + ".*.tmp"):           # gerador interrompido
        try:
            t.unlink()
        except OSError:
            pass                                          # em uso por outro gerador: é dele


def garante(exe, env, log=print, rodar=subprocess.run, logs=None):
    """Deixa um pacote utilizável no cache deste exe. Devolve 'desligado', 'bom', 'gerado', 'vazio' ou 'sem'. Nunca levanta.
    logs: pasta para o shaders_pack.log (o que o gerador disse, ou o motivo da falha)."""
    def anota(texto):
        if logs:
            try:
                Path(logs).mkdir(parents=True, exist_ok=True)
                (Path(logs) / "shaders_pack.log").write_text(texto, encoding="utf-8", errors="replace")
            except OSError:
                pass
    try:
        return _garante(Path(exe).resolve(), env, log, rodar, anota)
    except Exception as e:  # noqa: BLE001 - o pacote é só velocidade de carga: o jogo roda sem ele
        anota(repr(e))
        log(FALHOU)
        return "sem"


def _garante(exe, env, log, rodar, anota):
    if env.get(CHAVE) != "1" or env.get("RSX_SHADER_CACHE") == "0" or shader_cache.do_dono(exe) or not suporta(exe):
        return "desligado"
    arq = caminho(exe)
    motivo, cauda = confere(arq)
    if motivo is None and cauda <= LIMITE_CAUDA:
        return "bom"
    if _ha_soltos(arq.parent):
        amb = dict(env, RSX_SHADER_CACHE_DIR=str(arq.parent))
        try:
            r = rodar([str(exe), FLAG], cwd=str(exe.parent), env=amb, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                      timeout=PRAZO_S, **shader_cache.HIDDEN_CMD)
            code, dito = r.returncode, (r.stdout or b"").decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            code, dito = -1, f"passou de {PRAZO_S} s"
        _limpa_tmp(arq.parent)
        anota(f"antes: {motivo or 'bom'}; código {code}\n{dito}")
        if code == 0 and confere(arq)[0] is None:
            log("Shaders: arquivo único pronto.")
            return "gerado"
        if motivo is None:
            return "bom"                                  # só a compactação falhou: o que havia continua valendo
        log(FALHOU)
        return "sem"
    if motivo != "não existe":
        arq.unlink()                                      # nada solto e o arquivo não presta: recomeça do zero
    _grava_vazio(arq)
    log("Shaders: arquivo único criado; ele enche enquanto se joga.")
    return "vazio"
