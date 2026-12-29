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

# T-529, historia em grupo: pista -> perfil e os karts da Hoard, na ordem do CAREER.XML do disco. Quantos entram quem diz e o
# lider do pod (EventSettings.NumHoard, 4 na Garden Grip; t529-fase5).
HISTORIA = {
    0x34D: "MID|Hoardsmith|Hoardratio|Hoardymore",
    0x240: "MID|Hoardsmith|Hoardymore|Hoardratio|Hoardsworth",
    0x2DE: "MID|Hoardsley|Hoardelita|Hoardonso|Hoardez",
    0x35D: "MID|Hoardsley|Hoardratio|Hoardford|Hoardsworth",
    0x2F3: "MID|Hoardriguez|Hoardoza|Hoardnandez|Hoard Prince",
    0x3A2: "MID|Hoardheart|Hoardmont|Hoardstone|Hoardford",
    0x3B7: "MID|Hoardimer|P. Hoarderson|Hoardford|Hoardheart",
    0x309: "BATTLE|Sir Hoardelot|Duke Hoardley|Sir Hoardbeard|Sir Hoardamere",
    0x2B1: "MID|Hoardosawa|Miles|Alvin",
    0x365: "MID|Hoard Dude|Hoardselhoff|P. Hoarderson|Hoard Scheider",
    0x254: "MID|Hoard-san|Hoardsama|Hoard Queen|Hoardoki",
    0x2BB: "MID|Hoardyama|Hoardsaki|Hoardzuki|Hoardkun",
    0x3AB: "MID|Hoardsashi|Hoardamoto|Hoardugawa|Rex Hoard",
    0x287: "BATTLE|Hoardshido|Hoardira|Hoardosawa|Zahoardichi",
    0x2AC: "MID|Hoardfrey|Hoardinald|Hoardtrude|Duke of Hoard",
    0x316: "BATTLE|Nikola Hoardsla|Alex G. Hoard|Ben Hoardlin|Isaac Hoardton",
    0x2CB: "MID|Hoardie Oakley|Wyatt Hoard|Hoard Wayne|Viscount Hoard",
    0x271: "MID|Grace Hoard|Franklin Hoard|Susie Hoard|Grant Hoard",
    0x3E6: "BATTLE|Captain Hoard|General Hoard|Baron Hoard|Major Hoard",
    0x371: "MID|Hoardette|Hoardimer|Hoardhouse|Hoardmund",
    0x348: "MID|Hoardini|Hoard Tsar|Hoardothy|Hoardelia",
    0x32B: "MID|Hoardmero|Hoardenstein|Unhoarded|Hoardblood",
    0x396: "BATTLE|Botsworth|Sackington|Sackbert",
    0x337: "BATTLE|Hoardratio|Hoards McGee|Hoardelle|Hoardheart",
    0x419: "BATTLE|Hoardberry|Hoardenia|Hoardodendron|Hoardchard",
    0x2BE: "MID|Hoardfly|Hoardsquito|Hoard Baroness|Hoardipede",
    0x2FE: "MID|Sackbert|Mr. Sack|Speedy-bot",
    0x226: "MID|N. Hoardstrong|B. Hoardrin|Hoardentina T.|Y. Hoardarin",
    0x288: "BATTLE|Dr. Hoardbot|Lord Hoard|Henry Hoard|Prof Hoardard",
    0x2B0: "MID|Spatiohoard|Astrohoard|Cosmohoard|Xenohoard",
    0x2BA: "MID|Hoard Robinson|Hoardotron|James T. Hoard|Hoard Rogers",
    0x3AD: "MID|Freddie Hoardury|Disco Hoard|Hoardtown|Hoardey M.",
    0x2B9: "MID|Hoards McGee|Hoardelle|Hoard Emperor|Hoardalina",
    0x2BF: "MID|Hoard Minion 1|Hoard Minion 2|Hoard Minion 3|Hoard Minion 4",
}


def da_historia(pista: int, quantos: int) -> tuple[int, str, tuple]:
    """(quantos, perfil, nomes) dos CPU da fase que o lider do pod escolheu. LBPK_CPU_HISTORIA=0 = so gente."""
    perfil_, *nomes = HISTORIA.get(pista, "|".join((PERFIL, *NOMES))).split("|")
    if os.environ.get("LBPK_CPU_HISTORIA", "1") == "0":
        quantos = 0
    return max(0, min(len(nomes), quantos)), perfil_, tuple(nomes)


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


def reparte(donos: list, maximo: int, nomes_cpu: tuple = NOMES) -> list[tuple]:
    """donos = [(chave da conexao, apelido)] na ordem da sala -> [(chave, apelido, UIDName, AIName)], um CPU para cada um
    por vez. Apelido vazio, longo ou repetido nao recebe CPU (os dois jogos se achariam donos do mesmo kart)."""
    nomes = [n for _, n in donos]
    bons = [(k, n) for k, n in donos if 0 < len(n) < 0x20 and nomes.count(n) == 1]
    n = min(maximo, MAX_KARTS - len(donos)) if bons else 0
    return [(*bons[i % len(bons)], f"online_ai_{i}", nomes_cpu[i]) for i in range(max(0, n))]


def dados(lista: list[tuple], nivel: str = "") -> bytes:
    out, nivel = b"", nivel or perfil()
    for _, dono, uid, nome in lista:
        for t in (dono, uid, nome, nivel):
            b = t.encode("ascii", "replace") + b"\0"
            out += struct.pack(">I", len(b)) + b
    return out + bytes(16 * (VAGAS - len(lista)))
