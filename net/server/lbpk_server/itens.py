"""T-267 passo 3: arbitro dos itens da sala (desenho proprio; formatos lidos no EBOOT 1.20, ver docs/ONLINE_MAPA.md §2.13).

O jogo online nao pega nem solta item sozinho: manda o pedido ao anfitriao e so age quando a RESPOSTA volta, inclusive para
quem pediu (func_0053BCEC: evento 1 = pegou, 2 = soltou). Repassar o pedido so aos outros deixava quem pegou sem a arma.

Item avulso (0x1A cria, 0x1B destroi, 0x1C pega, 0x1D solta, 0x2A recusado): 6 x u32 = tipo, id, NameUid, prazo ms, param, flags.
Bloco (0x3B cria, 0x1E destroi): u32 quantos, tipo, NameUid, modo (0 = um dono por vez, 1 = varios), e os ids.
"""
from __future__ import annotations

import struct

T_CRIA, T_DESTROI, T_PEGA, T_SOLTA, T_DESTROI_BLOCO, T_RECUSA, T_CRIA_BLOCO = 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x2A, 0x3B
TIPOS_ITEM = {T_CRIA, T_DESTROI, T_PEGA, T_SOLTA, T_DESTROI_BLOCO, T_CRIA_BLOCO}
MAX_IDS = 3072          # o maior bloco que o jogo monta (0x3014 B)


class Item:
    __slots__ = ("tipo", "varios", "dono", "vence")

    def __init__(self, tipo: int, varios: bool) -> None:
        self.tipo, self.varios, self.dono, self.vence = tipo, varios, 0, 0.0


class Arbitro:
    """Estado dos itens de uma sala. Cada metodo devolve as mensagens [(tipo, carga)] que vao a TODOS os jogadores."""

    def __init__(self) -> None:
        self.itens: dict[int, Item] = {}
        self.contagem = {"pegou": 0, "recusado": 0, "soltou": 0, "venceu": 0}

    def zera(self) -> None:
        self.itens.clear()

    @staticmethod
    def _solto(iid: int, it: Item) -> tuple[int, bytes]:
        msg = (T_SOLTA, struct.pack(">6I", it.tipo, iid, it.dono, 0, 0, 0))
        it.dono, it.vence = 0, 0.0
        return msg

    def trata(self, tipo: int, carga: bytes, agora: float) -> list[tuple[int, bytes]]:
        if tipo in (T_CRIA_BLOCO, T_DESTROI_BLOCO):
            n, t, uid, modo = struct.unpack_from(">4I", carga, 0)
            if n > MAX_IDS:
                raise struct.error(f"bloco de {n} itens")
            ids = struct.unpack_from(f">{n}I", carga, 16)
            if tipo == T_CRIA_BLOCO:
                ids = [i for i in dict.fromkeys(ids) if i not in self.itens]
                for i in ids:
                    self.itens[i] = Item(t, modo == 1)
            else:
                ids = [i for i in dict.fromkeys(ids) if self.itens.pop(i, None)]
            return [(tipo, struct.pack(f">4I{len(ids)}I", len(ids), t, uid, modo, *ids))] if ids else []
        t, iid, uid, prazo = struct.unpack_from(">4I", carga, 0)
        it = self.itens.get(iid)
        if tipo == T_CRIA:
            if it:
                return []
            self.itens[iid] = Item(t, False)
            return [(tipo, carga)]
        if tipo == T_DESTROI:
            return [(tipo, carga)] if self.itens.pop(iid, None) else []
        if tipo == T_PEGA:
            if it is None:                       # bloco que nao vimos: aceita e passa a conhecer
                it = self.itens[iid] = Item(t, False)
            if it.dono and it.dono != uid and not it.varios:
                self.contagem["recusado"] += 1
                return [(T_RECUSA, carga)]
            it.dono, it.vence = uid, agora + prazo / 1000.0 if prazo else 0.0
            self.contagem["pegou"] += 1
            return [(tipo, carga)]
        if tipo == T_SOLTA and it and it.dono and it.dono == uid:
            self.contagem["soltou"] += 1
            return [self._solto(iid, it)]
        return []

    def vencidos(self, agora: float) -> list[tuple[int, bytes]]:
        fora = [(i, it) for i, it in self.itens.items() if it.dono and it.vence and agora >= it.vence]
        self.contagem["venceu"] += len(fora)
        return [self._solto(i, it) for i, it in fora]

    def saiu(self, uid: int) -> list[tuple[int, bytes]]:
        return [self._solto(i, it) for i, it in self.itens.items() if uid and it.dono == uid]
