"""T-267: o servidor como ANFITRIAO da sala (o "SimServer").

No LBP Karting o cliente nunca hospeda: IsHost (func_0019AF84) devolve sempre 0 e RequestHostGame (func_0019DC44,
slot +0x24 da vtable 0x125F9D8) nao tem chamador. Depois do joinGame o cliente manda as mensagens de jogo ao destino
0xFE (0x66, confiavel) e 0xFFFE (0x65), e e o servidor quem responde.

Comportamento escrito a partir da descricao publica do protocolo (projeto Bombd, usado so como especificacao; nenhum
codigo copiado) e das amostras dos nossos runs (o4s). Envelope NetMessage: u8 tipo, u8 extra (bits 16..23 do tamanho
no Karting), u16 BE tamanho total com o cabecalho de 8, u32 BE remetente, carga.
"""
from __future__ import annotations

import logging
import os
import random
import struct
import threading
import time

from . import bombd

log = logging.getLogger("simserver")

TIPOS = {
    0x01: "PodNetState", 0x02: "KartNetState", 0x15: "EventStart", 0x19: "PlayerStateUpdate",
    0x1F: "EventSettingsUpdate", 0x25: "GameroomReady", 0x2B: "MessageUnreliableBlock", 0x2C: "PlayerSessionInfo",
    0x2D: "SyncObjectCreate", 0x34: "BulkPlayerStateUpdate", 0x35: "RandomSeed", 0x3A: "NisStart",
    0x3C: "GameroomRequestStartEvent", 0x3F: "PlayerLeave", 0x40: "SyncObjectUpdate", 0x41: "SyncObjectRemove",
    0x43: "PlayerCreateInfo", 0x4A: "MessageReliableBlock", 0x14: "ReadyForEventStart", 0x37: "DownloadTracksComplete",
    0x38: "DownloadTracksFailed", 0x39: "ReadyForNisStart", 0x2F: "PlayerFinishedEvent", 0x30: "SpectatorInfo",
    0x4D: "PostRaceVoteForTrack",
}


def nome(tipo: int) -> str:
    return TIPOS.get(tipo, f"0x{tipo:02x}")


def le_mensagens(dados: bytes) -> list[tuple[int, int, bytes]]:
    """Separa as NetMessages de um bloco: [(tipo, remetente, carga)]."""
    out, i = [], 0
    while i + 8 <= len(dados):
        tipo, extra, tam, rem = struct.unpack_from(">BBHI", dados, i)
        total = tam | (extra << 16)
        if total < 8 or i + total > len(dados):
            log.warning("NetMessage com tamanho %d fora do bloco (%d B em %d): %s", total, len(dados), i,
                        dados[i:i + 32].hex())
            break
        out.append((tipo, rem, dados[i + 8:i + total]))
        i += total
    if i < len(dados) and not out:
        log.warning("bloco sem NetMessage: %s", dados[:32].hex())
    return out


def monta(tipo: int, remetente: int, carga: bytes) -> bytes:
    total = 8 + len(carga)
    return struct.pack(">BBHI", tipo, (total >> 16) & 0xFF, total & 0xFFFF, remetente & 0xFFFFFFFF) + carga


SIM_UID = 0xCA325F81          # StringHashU32("SimServer") (CRC-32 MSB, init FFFFFFFF, sem xor final)
DESTINO_SRV = 0x02            # byte [2] dos 0x66 que o servidor manda (o cliente manda 0xFE)
# destino dos 0x65 repassados (posicao dos karts): 0xFFFF = todos; LBPK_DESTINO_NC=jogador usa o id do proprio cliente
_NC = os.environ.get("LBPK_DESTINO_NC", "0xFFFF")
DESTINO_NC = None if _NC == "jogador" else int(_NC, 0)
T_SEED, T_CREATE_INFO, T_STATE, T_BULK = 0x35, 0x43, 0x19, 0x34
T_UNREL, T_REL, T_SYNC_C, T_SYNC_U, T_SYNC_R = 0x2B, 0x4A, 0x2D, 0x40, 0x41
T_PLAYER_LEAVE = 0x3F          # PlayerLeave: i32 LeaveReason (0 Generic) + nome (u32 tamanho+1, ASCII, NUL) -- spec Bombd
# T-267 O-5b: espera maxima (s) por todos num passo da largada (DownloadTracksComplete, ReadyForNisStart,
# ReadyForEventStart); depois segue com quem respondeu, para um jogador travado nao segurar a sala inteira.
ESPERA_MAX_S = float(os.environ.get("LBPK_ESPERA_MAX_S", "60"))
RACER_PENDING, RACER = 3, 4      # PlayerJoinStatus (Pending 0, SpectatorPending 1, Spectator 2)
# T-267 o5zk: sem o proprio PlayerInfo de volta o cliente da sala Competitive corre como espectador; LBPK_ECO_INFO=0 volta
# ao comportamento antigo (repassar so aos outros).
ECO_INFO = os.environ.get("LBPK_ECO_INFO", "1") != "0"
# Operation que o CLIENTE entende no 0x43 vindo do anfitriao (func_00632F14, T-267 o5zn): 1 -> SpectatorPending; 2 -> corredor
# (RacerPending/Racer, sem condicao); 3 -> RacerPending so com a flag +0x51 da sessao; 4 -> SpectatorPending com a flag;
# >= 5 ignorado. O RacerPending=3 do Bombd deixava o cliente em Pending (0) e ele largava como espectador.
INFO_OP = int(os.environ.get("LBPK_INFO_OP", "2"))
T_EVENT_SETTINGS, T_READY, T_DL_OK, T_NIS_PRONTO, T_NIS, T_EVENT_PRONTO, T_EVENT_START = 0x1F, 0x25, 0x37, 0x39, 0x3A, 0x14, 0x15

# Sala Competitive do Karting (o gameroom do Quick Play). ObjectType = StringHashU32 do NET_OBJECT_* (spec Bombd).
OBJ_VOTE, OBJ_GAMEROOM, OBJ_SPECT, OBJ_AI, OBJ_GRID, OBJ_RACE = (0xEF3B09CF, 0x894B7010, 0xD833C0A6, 0x22791C1F,
                                                                  0x01AFF699, 0x3910461C)
# RoomState / RaceState / flags do jogador
WAITING_MIN, READY, DOWNLOADING, COUNTING, RACE_IN_PROGRESS = 1, 2, 3, 4, 6
RS_COUNTDOWN, RS_LOADING, RS_RACING, RS_NIS = 1, 2, 3, 6
F_READY, F_DL, F_NIS, F_EVENT = 1, 2, 4, 8


def str_hash_u32(txt: str) -> int:
    crc = 0xFFFFFFFF
    for ch in txt.encode("ascii"):
        crc ^= ch << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) if crc & 0x80000000 else (crc << 1)
            crc &= 0xFFFFFFFF
    return crc


def le_player_infos(carga: bytes) -> list[bytes]:
    """PlayerInfo (0x43): i32 n; cada um 25 B fixos (Operation, NetcodeUserId, GamePlayerId, PlayerConnectId,
    GuestOfNameUid, bool IsGroupLeader, PlayerGroupId) + 3 strings (u32 tam com o NUL, bytes)."""
    n = struct.unpack_from(">i", carga, 0)[0]
    out, i = [], 4
    for _ in range(max(0, n)):
        j = i + 25
        for _ in range(3):
            j += 4 + struct.unpack_from(">I", carga, j)[0]
        out.append(carga[i:j])
        i = j
    return out


def _strings(e: bytes) -> tuple[int, int]:
    """(inicio da 3a string, fim) de um PlayerInfo."""
    j = 25
    for _ in range(2):
        j += 4 + struct.unpack_from(">I", e, j)[0]
    return j, j + 4 + struct.unpack_from(">I", e, j)[0]


def com_pod(e: bytes, local: str) -> bytes:
    """Troca a PodLocation (3a string: u32 tamanho com o NUL, texto, NUL)."""
    a, b = _strings(e)
    t = local.encode("ascii") + bytes(1)
    return e[:a] + struct.pack(">I", len(t)) + t + e[b:]


def info_nome(e: bytes) -> str:
    n = struct.unpack_from(">I", e, 25)[0]
    return e[29:29 + n].rstrip(bytes(1)).decode("ascii", "replace")


def _str(t: str) -> bytes:
    b = t.encode("ascii")
    return struct.pack(">I", len(b) + 1) + b + bytes(1)


def _i32(v: int) -> int:
    return struct.unpack(">i", struct.pack(">I", v & 0xFFFFFFFF))[0]


# Pistas Action _VERSUS com votable=1 no CAREER.XML (CreationId = sufixo hex do nome; T-267 §2.11).
PISTAS_VOTAVEIS = (520, 624, 738, 759, 915, 903, 630, 913, 612, 705, 579, 772, 501, 657, 959, 582, 610, 510, 828, 821,
                   729, 708)


def pista_da_sala() -> int:
    fixa = os.environ.get("LBPK_PISTA", "").strip()
    return int(fixa, 0) if fixa else random.choice(PISTAS_VOTAVEIS)


def event_settings(pista: int, min_humanos: int) -> bytes:
    """EventSettings do Karting: 17 x i32 (0x44 B). Version 0xC, CreationId, MaxPlayers, RaceType (Action 1),
    OwnerNetcodeUserId, Private, SeriesEventIndex, MinHumans, MaxHumans, NumHoard, AiEnabled, UpdateReason,
    CareerEventIndex, LevelType, ScoreboardType (Time 1), TeamEnabled, StoryDifficulty (Normal 1)."""
    return struct.pack(">17i", 0xC, pista, 8, 1, -1, 0, -1, min_humanos, 8, 0, 1, 0, -1, 0, 1, 0, 1)


class Sala:
    def __init__(self, nome: str, tipo: str) -> None:
        self.nome = nome
        self.tipo = tipo
        self.seed = random.getrandbits(31)
        self.infos: dict[int, bytes] = {}       # NetcodeUserId -> PlayerInfo (Operation reescrita)
        self.estados: dict[int, bytes] = {}     # remetente (NameUid) -> 25 B do PlayerStateUpdate
        self.objetos: dict[int, list] = {}      # Guid -> [msg Create, msg Update | None]
        self.membros: list = []                 # Conexao
        self.flags: dict = {}                   # addr -> PlayerStateFlags
        self.uid: dict = {}                     # addr -> NameUid (remetente das NetMessages)
        self.guid: dict[int, int] = {}          # ObjectType -> Guid dos objetos do servidor
        self.estado = 0                         # RoomState (None)
        self.load_time = 0
        self.race_state = 0
        self.sessao_uid = random.getrandbits(31)
        self.info_de: dict = {}                 # addr -> NetcodeUserIds que essa conexao criou (0x43)
        self.dono_obj: dict[int, tuple] = {}    # Guid -> addr de quem criou o objeto (0x2D)
        self.espera_desde = 0.0                 # monotonic: inicio do passo atual da largada
        # CreationId oficial (< 10000): o sufixo hex do nome da pista no CAREER.XML do jogo; 288 nao existe e o cliente
        # sai do DownloadTrackBeforeGameRoom (T-267 o5zi). Sem LBPK_PISTA cada sala sorteia uma pista da lista votavel
        # (O-5b); LBPK_PISTA=612 (GARDENGRIP_VERSUS) fixa uma.
        self.pista = pista_da_sala()
        self.min_humanos = int(os.environ.get("LBPK_MIN_HUMANOS", "1"))
        self.contagem_ms = int(os.environ.get("LBPK_CONTAGEM_MS", "15000"))
        self.race = event_settings(self.pista, self.min_humanos)

    # dados dos objetos do servidor
    def d_gameroom(self) -> bytes:
        trava = 5000.0 if self.estado == COUNTING else 0.0
        return struct.pack(">iiffBBi", self.estado, self.load_time, trava, trava, 0, 0, self.sessao_uid)

    def d_spect(self) -> bytes:
        return struct.pack(">5i8I", self.race_state, 0, 3, 0, 0, *([0] * 8))

    def d_grid(self) -> bytes:
        uids = [u for u in self.uid.values() if u][:12]
        return b"".join(struct.pack(">IB", u, 0) for u in uids) + bytes(5 * (12 - len(uids)))

    def iniciais(self) -> list:
        """(tipo, tag, dados) na ordem do construtor Competitive + RaceSettings (o servidor e o dono)."""
        return [(OBJ_VOTE, "VotePackage", bytes(40)), (OBJ_GAMEROOM, "GameroomState", self.d_gameroom()),
                (OBJ_SPECT, "SpectatorInfo", self.d_spect()), (OBJ_AI, "AiInfo", bytes(160)),
                (OBJ_GRID, "StartingGrid", self.d_grid()), (OBJ_RACE, "EventSettings", self.race)]


class SimServer:
    """Uma sala por partida do gameserver (Conexao.jogo). Comportamento do anfitriao (SimServer do Bombd, tipo Pod):
    na entrada RandomSeed + lista de PlayerCreateInfo + sync objects; 0x43 do cliente guardado (RacerPending) e
    repassado aos outros; 0x19 vira BulkPlayerStateUpdate a todos; blocos e o resto repassados aos outros."""

    def __init__(self) -> None:
        self.vistos: dict[str, int] = {}
        self.salas: dict[str, Sala] = {}
        self.tipo = os.environ.get("LBPK_SALA_TIPO", "competitive")
        self.srv = None
        self._fim = threading.Event()

    def _sala(self, c) -> Sala:
        k = c.jogo or "?"
        if k not in self.salas:
            sala = Sala(k, self.tipo)
            if sala.tipo == "competitive":
                for tipo, tag, dados in sala.iniciais():
                    guid = random.getrandbits(31)
                    sala.guid[tipo] = guid
                    cri = monta(T_SYNC_C, SIM_UID, _str("SimServer") + _str(tag) + struct.pack(">Ii", tipo, guid))
                    sala.objetos[guid] = [cri, self._upd(guid, dados)]
                log.info("sala %s Competitive: pista %d, MinHumans %d, contagem %d ms", k, sala.pista,
                         sala.min_humanos, sala.contagem_ms)
            self.salas[k] = sala
        return self.salas[k]

    @staticmethod
    def _upd(guid: int, dados: bytes) -> bytes:
        return monta(T_SYNC_U, SIM_UID, struct.pack(">ii", guid, len(dados)) + dados)

    def _sync(self, srv, sala: Sala, tipo: int, dados: bytes) -> None:
        guid = sala.guid[tipo]
        sala.objetos[guid][1] = self._upd(guid, dados)
        for d in sala.membros:
            self._manda(srv, d, sala.objetos[guid][1])

    # --- tick: maquina de estados da sala Competitive (SimUpdate) ---
    def inicia(self, srv) -> None:
        self.srv = srv
        threading.Thread(target=self._laco, name="simserver-tick", daemon=True).start()

    def _laco(self) -> None:
        while not self._fim.wait(0.1):
            with self.srv._trava:
                for sala in list(self.salas.values()):
                    if sala.tipo == "competitive" and sala.membros:
                        try:
                            self._sim(self.srv, sala)
                        except Exception:      # noqa: BLE001 - o tick nao pode morrer
                            log.exception("tick da sala %s", sala.nome)

    def _muda(self, srv, sala: Sala, estado: int) -> None:
        log.info("sala %s: RoomState %d -> %d", sala.nome, sala.estado, estado)
        sala.estado = estado
        sala.espera_desde = time.monotonic()
        sala.load_time = 0
        sala.race_state = 0
        if estado <= READY:
            for k in sala.flags:
                sala.flags[k] &= F_READY
        if estado == COUNTING:
            sala.load_time = _i32(bombd.server_time() + sala.contagem_ms)
            sala.race_state = RS_COUNTDOWN
            if ECO_INFO:
                for uid, e in list(sala.infos.items()):
                    sala.infos[uid] = struct.pack(">i", INFO_OP) + e[4:]
                self._infos(srv, sala)
            self._sync(srv, sala, OBJ_GRID, sala.d_grid())
            self._sync(srv, sala, OBJ_SPECT, sala.d_spect())
        self._sync(srv, sala, OBJ_GAMEROOM, sala.d_gameroom())

    def _race(self, srv, sala: Sala, rs: int) -> None:
        log.info("sala %s: RaceState %d -> %d", sala.nome, sala.race_state, rs)
        sala.race_state = rs
        sala.espera_desde = time.monotonic()
        self._sync(srv, sala, OBJ_SPECT, sala.d_spect())

    def _todos(self, sala: Sala, f: int) -> bool:
        if all(sala.flags.get(c.addr, 0) & f for c in sala.membros):
            return True
        if time.monotonic() - sala.espera_desde < ESPERA_MAX_S:
            return False
        faltam = [c.addr for c in sala.membros if not sala.flags.get(c.addr, 0) & f]
        log.warning("sala %s: %d s esperando a flag %d de %s; segue sem eles", sala.nome, ESPERA_MAX_S, f, faltam)
        return True

    # --- saida e queda (T-267 O-5b; a saida em si e desenho proprio da T-357, abaixo) ---
    def aberta(self, jogo: str) -> bool:
        """A sala aceita gente nova? Nao depois da largada (sem fim de corrida ainda, quem chega no meio nao tem
        como entrar na corrida): ate a sala esvaziar e fechar. Sala que nao existe = aberta."""
        sala = self.salas.get(jogo)
        return sala is None or sala.estado < RACE_IN_PROGRESS

    # Saida de jogador (T-357, desenho proprio; registro de origem de cada decisao em docs/LANCAMENTO_PUBLICO.md §1.5.1).
    # Duas fases com um unico ponto de contato: _retirar() so mexe no ESTADO da sala e devolve um recibo; _avisos_de_saida()
    # transforma o recibo + o estado final nos avisos; saiu() entrega. Nada e enviado antes de o estado estar fechado.
    def _retirar(self, sala: Sala, c) -> dict | None:
        """Fase 1 (sem rede): tira `c` da sala e de TODA tabela que o indexa (o endereco dele e a chave em flags, uid,
        info_de e dono_obj). Devolve o recibo {nome, objetos, grid_aberto} ou None se `c` nao era membro."""
        if c not in sala.membros:
            return None
        sala.membros.remove(c)
        sala.flags.pop(c.addr, None)
        uid = sala.uid.pop(c.addr, None)
        if uid is not None:
            sala.estados.pop(uid, None)
        for pid in sala.info_de.pop(c.addr, ()):
            sala.infos.pop(pid, None)
        dele = [g for g, dono in sala.dono_obj.items() if dono == c.addr]
        for g in dele:
            del sala.dono_obj[g]
            sala.objetos.pop(g, None)
        return {"nome": getattr(c, "nome", "") or "", "objetos": dele,
                "grid_aberto": sala.tipo == "competitive" and sala.estado < RACE_IN_PROGRESS}

    def _avisos_de_saida(self, sala: Sala, recibo: dict) -> list[bytes]:
        """Fase 2a (sem rede): as mensagens que CADA sobrevivente recebe, nesta ordem: o que sumiu com ele
        (SyncObjectRemove, um por objeto) -> quem saiu (PlayerLeave). A ordem e a que o cliente ja tratava nas sessoes
        reais (fato de protocolo; T-357 nao a muda sem prova com 2 jogos). O grid e o BulkPlayerStateUpdate dependem do
        estado de cada destino e saem depois, por _regrid()."""
        avisos = [monta(T_SYNC_R, SIM_UID, struct.pack(">i", g)) for g in recibo["objetos"]]
        if recibo["nome"]:
            b = recibo["nome"].encode("ascii", "replace")
            avisos.append(monta(T_PLAYER_LEAVE, SIM_UID, struct.pack(">iI", 0, len(b) + 1) + b + bytes(1)))
        return avisos

    def _regrid(self, srv, sala: Sala) -> None:
        """Antes da largada o grid depende de quantos humanos ficaram: refaz e reenvia o estado dos jogadores."""
        self._sync(srv, sala, OBJ_GRID, sala.d_grid())
        self._bulk(srv, sala)

    def saiu(self, srv, c, motivo: str = "") -> None:
        """Ouvinte do gameserver (ao_sair, trava do S5 tomada): o jogador sai da sala. Sala vazia fecha (a proxima
        entrada abre uma nova: semente e pista novas); senao cada sobrevivente recebe os avisos e, antes da largada,
        o grid novo."""
        sala = self.salas.get(c.jogo or "?")
        recibo = self._retirar(sala, c) if sala is not None else None
        if recibo is None:
            return
        log.info("sala %s: %s (%s) saiu (%s); %d objeto(s) dele removidos, %d jogador(es) ficam", sala.nome, c.addr,
                 recibo["nome"] or "?", motivo, len(recibo["objetos"]), len(sala.membros))
        if not sala.membros:
            log.info("sala %s vazia: fechada", sala.nome)
            self.salas.pop(sala.nome, None)
            return
        avisos = self._avisos_de_saida(sala, recibo)
        for destino in list(sala.membros):
            for msg in avisos:
                self._manda(srv, destino, msg)
        if recibo["grid_aberto"]:
            self._regrid(srv, sala)

    def _sim(self, srv, sala: Sala) -> None:
        agora = bombd.server_time()
        if sala.estado < RACE_IN_PROGRESS:
            prontos = sum(1 for c in sala.membros if sala.flags.get(c.addr, 0) & F_READY)
            tem_min = prontos >= sala.min_humanos
            if tem_min and sala.estado <= WAITING_MIN:
                self._muda(srv, sala, READY)
            elif sala.estado == READY:
                self._muda(srv, sala, DOWNLOADING)
            elif not tem_min and sala.estado != WAITING_MIN:
                self._muda(srv, sala, WAITING_MIN)
            elif sala.estado == DOWNLOADING and self._todos(sala, F_DL):
                self._muda(srv, sala, COUNTING)
            elif sala.estado == COUNTING and _i32(agora - sala.load_time) >= 0:
                self._muda(srv, sala, RACE_IN_PROGRESS)
                self._race(srv, sala, RS_LOADING)
        elif sala.race_state == RS_LOADING and self._todos(sala, F_NIS):
            for d in sala.membros:
                self._manda(srv, d, monta(T_NIS, SIM_UID, struct.pack(">i", agora)))
            self._race(srv, sala, RS_NIS)
        elif sala.race_state == RS_NIS and self._todos(sala, F_EVENT):
            for d in sala.membros:
                self._manda(srv, d, monta(T_EVENT_START, SIM_UID, struct.pack(">i", _i32(agora + 5000))))
                sala.flags[d.addr] = 0
            self._race(srv, sala, RS_RACING)

    def _bulk(self, srv, sala: Sala) -> None:
        corpo = struct.pack(">i", len(sala.estados)) + b"".join(sala.estados.values())
        for d in sala.membros:
            self._manda(srv, d, monta(T_BULK, SIM_UID, corpo))

    def _manda(self, srv, c, msg: bytes) -> None:
        # byte [2] do 0x66: o Bombd escreve 0x02; LBPK_DESTINO=jogador usa o id que o proprio cliente poe no byte [1]
        # dos pacotes dele (o5t/o5u: com 0x02 o RUDP entrega mas nenhuma NetMessage chega a fila do jogo)
        modo = os.environ.get("LBPK_DESTINO", "jogador")
        destino = None if modo == "jogador" else int(modo, 0)
        srv.envia_jogo(c, msg, remetente=0xFE, destino=destino)

    def _infos(self, srv, sala: Sala) -> None:
        """Lista inteira de PlayerInfo (0x43) do anfitriao a TODOS, inclusive a quem pediu."""
        infos = list(sala.infos.values())
        msg = monta(T_CREATE_INFO, SIM_UID, struct.pack(">i", len(infos)) + b"".join(infos))
        log.info("sala %s: PlayerInfo de %d jogador(es) a todos (Operation %s)", sala.nome, len(infos),
                 [struct.unpack_from(">i", e, 0)[0] for e in infos])
        for d in sala.membros:
            self._manda(srv, d, msg)

    def _outros(self, sala: Sala, c):
        return [d for d in sala.membros if d is not c]

    def entrou(self, srv, c) -> None:
        """Chamado depois do joinGameCompleted (fora do laco do S5: pega a trava)."""
        with srv._trava:
            self._entra(srv, c)

    def _entra(self, srv, c) -> None:
        sala = self._sala(c)
        if c in sala.membros:
            return
        sala.membros.append(c)
        self._manda(srv, c, monta(T_SEED, SIM_UID, struct.pack(">i", sala.seed)))
        infos = list(sala.infos.values())
        self._manda(srv, c, monta(T_CREATE_INFO, SIM_UID, struct.pack(">i", len(infos)) + b"".join(infos)))
        for cri, upd in sala.objetos.values():
            self._manda(srv, c, cri)
            if upd:
                self._manda(srv, c, upd)
        log.info("%s entrou na sala %s (seed %08x, %d jogadores, %d objetos)", c.addr, sala.nome, sala.seed,
                 len(infos), len(sala.objetos))

    def __call__(self, srv, c, confiavel: bool, dados: bytes) -> None:
        sala = self._sala(c)
        if c not in sala.membros:
            self._entra(srv, c)
        i = 0
        for tipo, rem, carga in le_mensagens(dados):
            tam = 8 + len(carga)
            bruto = dados[i:i + tam]
            i += tam
            k = nome(tipo)
            self.vistos[k] = self.vistos.get(k, 0) + 1
            if self.vistos[k] <= 4:
                log.info("%s (%s) -> anfitriao: %s de %08x, %d B: %s", c.addr, "0x66" if confiavel else "0x65", k,
                         rem, len(carga), (carga if tipo == T_CREATE_INFO else carga[:64]).hex())
            try:
                self._trata(srv, sala, c, tipo, rem, carga, bruto)
            except (struct.error, IndexError) as e:
                log.warning("%s: %s mal formado (%s)", c.addr, k, e)

    def _trata(self, srv, sala: Sala, c, tipo: int, rem: int, carga: bytes, bruto: bytes) -> None:
        if rem and c.addr not in sala.uid:
            sala.uid[c.addr] = rem
            if sala.tipo == "competitive" and sala.estado == COUNTING:   # chegou na contagem: entra no grid
                self._sync(srv, sala, OBJ_GRID, sala.d_grid())
        flag = {T_READY: F_READY, T_DL_OK: F_DL, T_NIS_PRONTO: F_NIS, T_EVENT_PRONTO: F_EVENT}.get(tipo)
        if flag:
            sala.flags[c.addr] = sala.flags.get(c.addr, 0) | flag
            log.info("sala %s: %s de %08x (flags %d)", sala.nome, nome(tipo), rem, sala.flags[c.addr])
            if tipo == T_READY:
                self._bulk(srv, sala)
            return
        if tipo == T_EVENT_SETTINGS and sala.tipo == "competitive":
            if len(carga) >= 0x44:
                sala.race = carga[:0x44]
                sala.pista = struct.unpack_from(">i", carga, 4)[0]
                self._sync(srv, sala, OBJ_RACE, sala.race)
            return
        if tipo == T_CREATE_INFO and sala.tipo == "competitive":
            for e in le_player_infos(carga):
                uid = struct.unpack_from(">i", e, 4)[0]
                sala.info_de.setdefault(c.addr, set()).add(uid)
                sala.infos[uid] = struct.pack(">i", INFO_OP if ECO_INFO else RACER_PENDING) + e[4:]
                log.info("sala %s: jogador %s (NetcodeUserId %d) RacerPending", sala.nome, info_nome(e), uid)
            if ECO_INFO:
                self._infos(srv, sala)
            else:
                for d in self._outros(sala, c):
                    self._manda(srv, d, bruto)
            return
        if tipo == T_CREATE_INFO:
            for e in le_player_infos(carga):
                uid = struct.unpack_from(">i", e, 4)[0]
                sala.info_de.setdefault(c.addr, set()).add(uid)
                sala.infos[uid] = struct.pack(">i", RACER_PENDING) + e[4:]
                log.info("sala %s: jogador %s (NetcodeUserId %d, GamePlayerId %d) RacerPending", sala.nome,
                         info_nome(e), uid, struct.unpack_from(">i", e, 8)[0])
            # sala Pod: o anfitriao poe cada um num placer do Pod (POD_Player01..04_Placer, SCENERY.BIN do
            # CREATIONSTATION) e manda a lista inteira a TODOS, inclusive a quem pediu
            for n, (uid, e) in enumerate(list(sala.infos.items())):
                sala.infos[uid] = com_pod(e, f"POD_Player{n + 1:02d}_Placer")
            infos = list(sala.infos.values())
            msg = monta(T_CREATE_INFO, SIM_UID, struct.pack(">i", len(infos)) + b"".join(infos))
            for d in sala.membros:
                self._manda(srv, d, msg)
        elif tipo == T_STATE:
            if len(carga) >= 29:
                sala.estados[rem] = carga[4:29]
            self._bulk(srv, sala)
        elif tipo == T_UNREL:
            for d in self._outros(sala, c):
                srv.envia_jogo_nc(d, bruto, remetente=0xFE, destino=DESTINO_NC)
        elif tipo in (T_SYNC_C, T_SYNC_U, T_SYNC_R):
            j = 0
            if tipo == T_SYNC_C:
                for _ in range(2):
                    j += 4 + struct.unpack_from(">I", carga, j)[0]
                guid = struct.unpack_from(">i", carga, j + 4)[0]
                sala.objetos[guid] = [bruto, None]
                sala.dono_obj[guid] = c.addr
            else:
                guid = struct.unpack_from(">i", carga, 0)[0]
                if tipo == T_SYNC_R:
                    sala.objetos.pop(guid, None)
                    sala.dono_obj.pop(guid, None)
                elif guid in sala.objetos:
                    sala.objetos[guid][1] = bruto
            for d in self._outros(sala, c):
                self._manda(srv, d, bruto)
        else:
            for d in self._outros(sala, c):
                self._manda(srv, d, bruto)
