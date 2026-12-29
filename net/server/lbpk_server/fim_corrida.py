"""T-267 passo 3: chegada, resultado final e votacao da proxima pista (desenho proprio; docs/ONLINE_MAPA.md §2.13).

Sem rede: funcoes puras e o estado da votacao. O SimServer decide quando enviar.
"""
from __future__ import annotations

import random
import re
import struct

T_CHEGOU, T_PARCIAL, T_FINAL, T_VOTO = 0x2F, 0x16, 0x17, 0x4D
CHEGOU = 0xFFFF                      # progresso de quem terminou a corrida
# O jogo fecha sempre com "></EventResult>" (func_002449D8: ">" e depois "</nome>"), nunca com "/>": no o5a-st3 o padrao antigo leu 0 linhas.
_ELEM = re.compile(r"<EventResult\b[^<>]*(?:/>|>\s*</EventResult>)")
_ATTR = re.compile(r'([A-Za-z]+)\s*=\s*"([^"<>]*)"')
MAX_XML = 16384


def _texto(b: bytes, i: int) -> tuple[str, int]:
    n = struct.unpack_from(">I", b, i)[0]
    if n > MAX_XML or i + 4 + n > len(b):
        raise struct.error(f"texto de {n} B")
    return b[i + 4:i + 4 + n].split(b"\0")[0].decode("ascii", "replace"), i + 4 + n


def progresso(carga: bytes):
    """Bloco 0x2B com os KartNetState (0x02, 52 B): (NameUid do kart, progresso 0..0xFFFF). O progresso (+0x0A) so chega a
    CHEGOU quando o kart termina, no mesmo decimo de segundo do PlayerFinishedEvent (9 provas gravadas; T-527)."""
    i = 8
    while i + 8 <= len(carga):
        tipo, ex, tam = struct.unpack_from(">BBH", carga, i)
        tam |= ex << 16
        if tam < 8 or i + tam > len(carga):
            return
        if tipo == 2 and tam == 60:
            yield struct.unpack_from(">I", carga, i + 8 + 0x30)[0], struct.unpack_from(">H", carga, i + 8 + 0x0A)[0]
        i += tam


def le_parcial(carga: bytes) -> dict[int, tuple[str, dict]]:
    """EventResultsPreliminary: u32 NameUid, i32, f32, XML, destino -> {ownerUID: (elemento como veio, atributos)}."""
    xml, _ = _texto(carga, 12)
    out = {}
    for el in _ELEM.findall(xml):
        a = dict(_ATTR.findall(el))
        if a.get("ownerUID", "").isdigit():
            out[int(a["ownerUID"])] = (el, a)
    return out


def _num(a: dict, k: str) -> float:
    try:
        return float(a.get(k, 0))
    except ValueError:
        return 0.0


def ordena(res: dict[int, tuple[str, dict]]) -> list[int]:
    """Ordem de chegada (ownerUID). Corrida: quem completou, pelo tempo; depois quem andou mais. Pontos/batalha: maior primeiro."""
    campo = next((a.get("scoreSortField") for _, a in res.values()), "") or "raceTimeScore"
    if campo in ("battleKills", "pointsScored"):
        return sorted(res, key=lambda u: -_num(res[u][1], campo))

    def chave(u):
        a = res[u][1]
        feito = _num(a, "percentComplete")
        return (0, _num(a, "eventScore")) if feito >= 1.0 else (1, -feito)
    return sorted(res, key=chave)


def final(uid_srv: int, res: dict[int, tuple[str, dict]], fim: int, tela_s: float, destino: str = "destGameroom") -> bytes:
    # fim = hora do servidor em que o pos-corrida ACABA ("SET POST RACE SERVER FINISH TIME", func_005EDF94; T-433)
    xml = '<?xml version="1.0"?>\n' + "".join("\n" + res[u][0] for u in ordena(res))
    corpo = struct.pack(">Iif", uid_srv, fim, tela_s)
    for t in (xml, destino):
        b = t.encode("ascii", "replace") + b"\0"
        corpo += struct.pack(">I", len(b)) + b
    return corpo


class Votacao:
    """VotePackage (40 B): i32 estado (0 nada, 1 votando, 2 fechada), i32 vencedora (-1 = ainda nao), 4 x (pista, votos)."""

    def __init__(self) -> None:
        self.estado, self.vencedora, self.pistas, self.votos = 0, -1, [], {}

    def abre(self, atual: int, todas, sorteio=random) -> None:
        outras = [p for p in todas if p != atual]
        self.estado, self.vencedora, self.votos = 1, -1, {}
        self.pistas = [atual] + sorteio.sample(outras, min(3, len(outras)))

    def vota(self, quem, pista: int) -> bool:
        if self.estado != 1 or pista not in self.pistas:
            return False
        self.votos[quem] = pista
        return True

    def fecha(self, sorteio=random) -> int:
        """Mais votada; empate (ou nenhum voto) e sorteado entre as empatadas."""
        n = [sum(1 for v in self.votos.values() if v == p) for p in self.pistas]
        self.vencedora = sorteio.choice([p for p, k in zip(self.pistas, n) if k == max(n)])
        self.estado = 2
        return self.vencedora

    def dados(self) -> bytes:
        s = [(p, sum(1 for v in self.votos.values() if v == p)) for p in self.pistas] + [(0, 0)] * (4 - len(self.pistas))
        return struct.pack(">2i", self.estado, self.vencedora) + b"".join(struct.pack(">2i", *x) for x in s)
