"""T-527: karts do computador na corrida online (desenho proprio; formato lido no EBOOT 1.20, docs/ONLINE_MAPA.md §2.14).

O jogo online ja sabe correr com CPU: na carga da corrida (GSRACEFLOW, QueueLoadAIOnline) ele le a lista do objeto
NET_OBJECT_AI_INFO do anfitriao e cria um kart por vaga. Cada CPU tem um DONO: o jogo do dono simula o kart e transmite a
posicao; os outros so o desenham. Sem lista (160 bytes zerados, como era ate a T-527) nao ha CPU.

10 vagas x 4 textos (u32 tamanho com o NUL, bytes; vazio = u32 0): OwnerName (apelido puro do dono, a 2a string do
PlayerInfo), UIDName (online_ai_N; o hash dele e o NameUid do kart), AIName (nome no CAREER.XML do disco), AIProfile.
"""
from __future__ import annotations

import os
import struct

VAGAS, MAX_KARTS = 10, 8          # vagas do objeto; EventSettings.MaxPlayers
PERFIL = "MID"                    # o perfil dos CPU da historia
PERFIS = ("MIN", "MID", "MAX", "UBER")   # os do jogo, do mais facil ao mais dificil (func_002FBFD8; DATA/LUA/RACERPROFILES.LBIN)
# Nomes do CAREER.XML (tabela <ai name=...>, que da kart e personagem); os da corrida da historia na Wedding.
NOMES = ("Hoardsley", "Hoardelita", "Hoardonso", "Hoardez", "Botsworth", "Speedy-bot", "Sackalicious")


def quantos() -> int:
    """LBPK_NUM_CPU: maximo de CPU por corrida; 0 (padrao) = so gente."""
    try:
        return max(0, min(len(NOMES), int(os.environ.get("LBPK_NUM_CPU", "0") or 0)))
    except ValueError:
        return 0


def perfil() -> str:
    """LBPK_CPU_NIVEL (T-528): o nivel dos CPU; vazio ou desconhecido = o de sempre."""
    p = os.environ.get("LBPK_CPU_NIVEL", "").strip().upper()
    return p if p in PERFIS else PERFIL


def apelido(info: bytes) -> str:
    """2a string do PlayerInfo (25 B fixos + 3 textos): o apelido sem o prefixo, com que o jogo compara o OwnerName."""
    j = 25 + 4 + struct.unpack_from(">I", info, 25)[0]
    n = struct.unpack_from(">I", info, j)[0]
    return info[j + 4:j + 4 + n].split(b"\0")[0].decode("ascii", "replace")


def reparte(donos: list, maximo: int) -> list[tuple]:
    """donos = [(chave da conexao, apelido)] na ordem da sala -> [(chave, apelido, UIDName, AIName)], um CPU para cada um
    por vez. Apelido vazio, longo ou repetido nao recebe CPU (os dois jogos se achariam donos do mesmo kart)."""
    nomes = [n for _, n in donos]
    bons = [(k, n) for k, n in donos if 0 < len(n) < 0x20 and nomes.count(n) == 1]
    n = min(maximo, MAX_KARTS - len(donos)) if bons else 0
    return [(*bons[i % len(bons)], f"online_ai_{i}", NOMES[i]) for i in range(max(0, n))]


def dados(lista: list[tuple]) -> bytes:
    out, nivel = b"", perfil()
    for _, dono, uid, nome in lista:
        for t in (dono, uid, nome, nivel):
            b = t.encode("ascii", "replace") + b"\0"
            out += struct.pack(">I", len(b)) + b
    return out + bytes(16 * (VAGAS - len(lista)))
