"""Teste da sala Competitive sem jogo (T-267 O-5b): 3 jogadores, um sai no meio, queda, reconexao e sala que fecha.

python -m lbpk_server.teste_salas   (dentro de net/server). Sai 0 com PASS. Usa um S5 falso (so registra o que o
SimServer manda) e as funcoes de verdade do SimServer, do gameserver (remocao) e do gamemanager (lista da partida).
"""
from __future__ import annotations

import base64
import os
import struct
import sys
import threading

os.environ.setdefault("LBPK_MIN_HUMANOS", "2")
os.environ.setdefault("LBPK_JOGO_DO_SERVIDOR", "1")
os.environ.setdefault("LBPK_ESPERA_MAX_S", "0.2")
os.environ.setdefault("LBPK_AVISO_FALTA_S", "0.2")

from . import bombd, gameserver, simserver   # noqa: E402
from .simserver import (COUNTING, F_DL, F_EVENT, F_NIS, F_READY, RACE_IN_PROGRESS, RS_RACING, SIM_UID,  # noqa: E402
                        T_CREATE_INFO, T_PLAYER_LEAVE, T_SYNC_C, T_SYNC_R, monta)

JOGO = "lbpk_lan_1"
falhas: list[str] = []


def confere(cond: bool, txt: str) -> None:
    print(("  [ok] " if cond else "  [FALHA] ") + txt)
    if not cond:
        falhas.append(txt)


class S5Falso:
    """O minimo do gameserver.GameServer que o SimServer usa, com a remocao de verdade."""

    def __init__(self) -> None:
        self._trava = threading.Lock()
        self.conexoes: dict = {}
        self.enviadas: list = []      # (addr, tipo, carga)
        self.ao_sair: list = []
        self.eventos: list = []

    def envia_jogo(self, c, msg, remetente=0xFE, destino=None):
        self.enviadas.append((c.addr, msg[0], msg[8:]))

    def envia_jogo_nc(self, c, msg, remetente=0xFE, destino=None):
        self.enviadas.append((c.addr, msg[0], msg[8:]))

    _remove = gameserver.GameServer._remove
    expulsa = gameserver.GameServer.expulsa

    def de_tipo(self, addr, tipo):
        return [x for x in self.enviadas if x[0] == addr and x[1] == tipo]


def conexao(n: int, nome: str) -> gameserver.Conexao:
    c = gameserver.Conexao(("26.0.0.%d" % n, 5000 + n), 1, 100 + n, 0, 0, 0, 0)
    c.jogo, c.nome, c.jogador = JOGO, nome, n
    return c


def player_info(uid: int, nome: str) -> bytes:
    b = nome.encode() + bytes(1)
    corpo = struct.pack(">iiiiiBi", 0, uid, uid, uid, 0, 0, 0)
    for t in (b, bytes(1), bytes(1)):
        corpo += struct.pack(">I", len(t)) + t
    return corpo


def reinicio() -> None:
    import json
    import tempfile
    import time
    from .sessoes import VALIDADE_S, Sessoes
    with tempfile.TemporaryDirectory() as d:
        arq = os.path.join(d, "dados", "sessoes.json")
        a = Sessoes(arq)
        s1, s2 = a.criar("amigo1", "26.0.0.1"), a.criar("Amigo2", "26.0.0.2")
        s2.eula_aceita = True
        a.salva()
        b = Sessoes(arq)   # o "servidor novo"
        r1, r2 = b.achar(s1.session_id), b.achar(s2.session_id.upper())
        confere(bool(r1 and r2), "as duas sessoes reconhecidas pelo servidor novo (session.ping / SessionUUID)")
        confere(bool(r1 and r1.player_id == s1.player_id and r1.username == "amigo1"), "mesmo player_id e nome")
        confere(bool(r2 and r2.eula_aceita), "EULA aceita continua aceita")
        confere(b.por_chave(s2.chave) is r2, "SessionKey do bombd acha a sessao")
        s3 = b.criar("amigo3")
        confere(s3.player_id not in (s1.player_id, s2.player_id), "jogador novo nao repete player_id")
        confere(b.criar("AMIGO1").player_id == s1.player_id, "o mesmo nick volta com o mesmo player_id")
        with open(arq, encoding="utf-8") as f:
            dd = json.load(f)
        for x in dd["sessoes"]:
            if x["session_id"] == s1.session_id:
                x["visto"] = time.time() - VALIDADE_S - 1
        with open(arq, "w", encoding="utf-8") as f:
            json.dump(dd, f)
        confere(Sessoes(arq).achar(s1.session_id) is None, "sessao parada ha mais de 24 h nao volta")
        with open(arq, "w", encoding="utf-8") as f:
            f.write("{estragado")
        confere(Sessoes(arq).todas() == [], "arquivo estragado: comeca sem sessoes, sem cair")
        confere(Sessoes(None).criar("x").player_id == 1 and not os.path.exists(os.path.join(d, "None")),
                "sem arquivo: so memoria (como antes)")


def main() -> int:
    srv = S5Falso()
    sim = simserver.SimServer()
    sim.srv = srv
    ctx = bombd.BombdContexto(None, b"", None, "26.0.0.1")
    ctx.gameserver = srv
    srv.ao_host = sim
    srv.ao_sair += [sim.saiu, bombd.ouvinte_de_saida(ctx)]
    gm = bombd.GameManagerHandler.__new__(bombd.GameManagerHandler)
    gm.ctx = ctx
    gm.client_address = ("127.0.0.1", 0)
    partidas = gm._partidas()

    def notas():
        """A nota que o jogo daria a cada sala da lista (func_001A54A8: 1 se __JOIN_MODE = OPEN). Nota 0 = o jogo cai."""
        b = base64.b64decode(gm._lista_de_jogos(bombd.Transacao("gamebrowser", "listGames")).get("serverGameList"))
        cab = base64.b64decode(gm._lista_de_jogos(bombd.Transacao("gamebrowser", "listGames")).get("serverGameListHeader"))
        pos, saida = 0, []

        def texto():
            nonlocal pos
            n = struct.unpack_from(">I", b, pos)[0]
            pos += 4 + n
            return b[pos - n:pos - 1].decode()
        for _ in range(struct.unpack_from(">I", cab, 0)[0]):
            pos += 8
            texto(), texto()
            pos += 4
            at = dict((texto(), texto()) for _ in range(struct.unpack_from(">I", b, pos - 4)[0]))
            pos += 4
            saida.append(1.0 if at.get("__JOIN_MODE") == "OPEN" else 0.0)
        return saida
    confere(notas() == [1.0], "Quick Play com a sala aberta: a sala esta na lista, com nota acima de 0")
    avisos = []

    class Tcp:   # o "handler" de cada jogador na lista da partida: so registra os avisos do gamemanager
        def __init__(self, nome):
            self.nome = nome

        def _prox_id(self):
            return 1

        def _envia(self, t):
            avisos.append((self.nome, t.method, dict(t.params)))

    js = [conexao(i + 1, f"amigo{i + 1}") for i in range(3)]
    print("1) tres jogadores entram, um objeto de cada")
    for i, c in enumerate(js):
        srv.conexoes[c.addr] = c
        partidas[JOGO]["jogadores"].append((c.jogador, c.nome, Tcp(c.nome)))
        sim.entrou(srv, c)
        sim(srv, c, True, monta(T_CREATE_INFO, 0x1000 + i, struct.pack(">i", 1) + player_info(i + 1, c.nome)))
        cri = monta(T_SYNC_C, 0x1000 + i, simserver._str("Kart") + simserver._str("Obj") + struct.pack(">Ii", 7, 900 + i))
        sim(srv, c, True, cri)
    sala = sim.salas[JOGO]
    confere(len(sala.membros) == 3 and len(sala.infos) == 3, "3 membros e 3 PlayerInfo na sala")
    confere(sum(1 for g in sala.dono_obj if g >= 900) == 3, "dono de cada objeto registrado")
    confere(sim.aberta(JOGO), "sala aberta no lobby")

    print("2) amigo3 cai (queda/RESET) no lobby")
    with srv._trava:
        srv._remove(js[2], "teste: queda")
    confere(js[2] not in sala.membros and 3 not in sala.infos, "amigo3 fora da sala e da lista de PlayerInfo")
    confere(900 + 2 not in sala.objetos, "objeto do amigo3 removido")
    for c in js[:2]:
        rm = [x for x in srv.de_tipo(c.addr, T_SYNC_R) if struct.unpack(">i", x[2][:4])[0] == 902]
        pl = srv.de_tipo(c.addr, T_PLAYER_LEAVE)
        confere(bool(rm), f"{c.nome} recebeu SyncObjectRemove do objeto 902")
        ok = pl and struct.unpack_from(">iI", pl[-1][2]) == (0, len("amigo3") + 1) and pl[-1][2][8:14] == b"amigo3"
        confere(bool(ok), f"{c.nome} recebeu PlayerLeave(Generic, 'amigo3')")
    confere([x for x in partidas[JOGO]["jogadores"] if x[1] == "amigo3"] == [], "amigo3 fora da partida do gamemanager")
    confere(any(a[1] == "playerLeft" and a[2].get("playername") == "amigo3" for a in avisos),
            "gamemanager:playerLeft de amigo3 aos outros")

    print("2b) saida (T-357, desenho proprio): avisos na ordem, grid so antes da largada, 2a saida e inofensiva")
    for c in js[:2]:
        ordem = [x[1] for x in srv.enviadas if x[0] == c.addr and x[1] in (T_PLAYER_LEAVE, T_SYNC_R)]
        confere(ordem[-2:] == [T_SYNC_R, T_PLAYER_LEAVE], f"{c.nome}: SyncObjectRemove (o que sumiu) antes do PlayerLeave (quem saiu), a ordem que o cliente ja tratava")
    n_enviadas = len(srv.enviadas)
    srv.ao_sair[0](srv, js[2], "de novo")                   # sim.saiu de novo para quem ja saiu: nada acontece
    confere(len(srv.enviadas) == n_enviadas, "segunda saida do mesmo jogador nao envia nada")
    recibo = sim._retirar(sala, js[1])
    confere(recibo is not None and recibo["nome"] == "amigo2" and recibo["objetos"] == [901] and recibo["grid_aberto"],
            "_retirar: recibo com nome, objetos e grid aberto (sem rede)")
    confere(sim._retirar(sala, js[1]) is None and js[1].addr not in sala.flags and js[1].addr not in sala.info_de,
            "_retirar: tabelas indexadas pelo endereco limpas e 2a chamada devolve None")
    est, tmp = sala.estado, conexao(9, "tmp")                # membro descartavel: nao mexe nos de verdade
    sala.membros.append(tmp)
    sala.estado = simserver.RACE_IN_PROGRESS
    confere(sim._retirar(sala, tmp)["grid_aberto"] is False, "_retirar: depois da largada o grid nao reabre")
    sala.estado = est
    sala.membros.append(js[1])                              # desfaz para o resto do teste (reconexao do passo 3)
    sala.info_de[js[1].addr] = ()
    sala.dono_obj[901] = js[1].addr
    sala.objetos[901] = []

    print("3) amigo2 volta por outra conexao (reconexao): a velha sai, a nova fica")
    novo = conexao(4, "amigo2")
    srv.conexoes[novo.addr] = novo
    n = srv.expulsa(JOGO, "amigo2", "voltou por outra conexao", novo)
    confere(n == 1 and js[1] not in sala.membros, "conexao velha do amigo2 encerrada")
    confere(any(x[1] == "amigo2" for x in partidas[JOGO]["jogadores"]),
            "amigo2 continua na partida (a conexao nova existe)")
    sim.entrou(srv, novo)
    confere(novo in sala.membros, "conexao nova do amigo2 na sala")

    print("4) largada: a sala fecha para quem chega; um travado nao segura a sala")
    for c in sala.membros:
        sala.flags[c.addr] = F_READY
    for _ in range(4):
        sim._sim(srv, sala)
    sala.flags[js[0].addr] |= F_DL       # o novo amigo2 nunca manda DownloadTracksComplete
    import time
    time.sleep(0.3)
    sim._sim(srv, sala)
    confere(sala.estado == COUNTING, "contagem comeca mesmo com um sem DownloadTracksComplete (espera maxima)")
    sala.load_time = simserver._i32(bombd.server_time() - 1)   # a contagem acabou
    sim._sim(srv, sala)
    confere(sala.estado == RACE_IN_PROGRESS and not sim.aberta(JOGO), "correndo: sala fechada para quem chega")
    for c in sala.membros:
        sala.flags[c.addr] = F_NIS | F_EVENT
    sim._sim(srv, sala)
    sim._sim(srv, sala)
    confere(sala.race_state == RS_RACING, "chega a Racing")
    confere(gm._fechada(JOGO), "gamemanager ve a sala fechada (joinGame -> gameFull)")
    confere(0.0 not in notas(), "Quick Play com a corrida andando: nenhuma sala de nota 0 na lista (queda de 28/12 21:12)")
    confere(notas() == [], "e a lista vai vazia")

    print("4b) itens (passo 3): quem pede recebe a resposta; um dono por vez; o prazo devolve o item")
    ca, cb = sala.membros[0], sala.membros[1]
    ua, ub = 0xBB56DC58, 0xD74759F0
    sala.uid[ca.addr], sala.uid[cb.addr] = ua, ub

    def recebe(c, tipo, carga, uid):
        srv.enviadas.clear()
        with srv._trava:
            sim(srv, c, True, monta(tipo, uid, carga))

    bloco = struct.pack(">4I2I", 2, 0, 0, 0, 0x447A4355, 0x31611C50)
    recebe(ca, 0x3B, bloco, ua)
    confere(srv.de_tipo(ca.addr, 0x3B) and srv.de_tipo(cb.addr, 0x3B), "bloco de itens registrado e confirmado aos dois")
    recebe(cb, 0x3B, bloco, ub)
    confere(not srv.enviadas, "o mesmo bloco de novo nao cria nada")
    pega_a = bytes.fromhex("00000000447a4355bb56dc58000007d00000000000000000")     # 0x1C real do run o5a-st2
    pega_b = bytes.fromhex("00000000447a4355d74759f0000007d00000000000000000")
    recebe(ca, 0x1C, pega_a, ua)
    confere(srv.de_tipo(ca.addr, 0x1C) == [(ca.addr, 0x1C, pega_a)] and bool(srv.de_tipo(cb.addr, 0x1C)),
            "quem pegou o item recebe a confirmacao (antes so o outro recebia)")
    recebe(cb, 0x1C, pega_b, ub)
    confere(bool(srv.de_tipo(cb.addr, 0x2A)) and not srv.de_tipo(cb.addr, 0x1C), "item com dono: recusado")
    solta = sala.arbitro.vencidos(time.monotonic() + 3)
    confere(len(solta) == 1 and solta[0][0] == 0x1D and struct.unpack(">6I", solta[0][1])[:3] == (0, 0x447A4355, ua),
            "passado o prazo de 2 s o servidor solta o item")
    recebe(cb, 0x1C, pega_b, ub)
    confere(bool(srv.de_tipo(cb.addr, 0x1C)), "solto, o outro pega")
    recebe(cb, 0x1D, struct.pack(">6I", 1, 0x717469D4, 0, 0, 0, 0), ub)
    confere(not srv.enviadas, "soltar item sem dono nao gera aviso")

    print("4c) chegada, resultado, votacao e volta a sala (passo 3)")

    def parcial(uid, linhas):
        xml = b'<?xml version="1.0"?>\n' + b"".join(b"\n" + x.encode() for x in linhas) + bytes(1)
        return struct.pack(">Iif", uid, 0, 0.0) + struct.pack(">I", len(xml)) + xml + struct.pack(">I", 1) + bytes(1)

    def linha(uid, tempo, feito=1.0):
        return (f'<EventResult ownerUID="{uid}" RaceUID="7" percentComplete="{feito}" eventScore="{tempo}" '
                'scoreSortField="raceTimeScore" scoreSortOrder="ascending"></EventResult>')

    recebe(cb, 0x2F, struct.pack(">I", ub), ub)
    confere(sala.race_state == simserver.RS_ESPERA_FIM and bool(srv.de_tipo(ca.addr, 0x2F)) and sala.t_fim != 0,
            "o 1o a chegar avisa os outros e comeca a espera")
    recebe(cb, 0x16, parcial(ub, [linha(ub, 91.5)]), ub)
    confere(not srv.de_tipo(ca.addr, 0x16), "o resultado parcial nao e repassado")
    srv.enviadas.clear()
    sim._sim(srv, sala)
    confere(not srv.de_tipo(ca.addr, 0x17), "sem o resultado do outro, espera")
    recebe(ca, 0x16, parcial(ua, [linha(ua, 88.25), linha(ub, 1.0)]), ua)
    srv.enviadas.clear()
    sim._sim(srv, sala)
    fa, fb = srv.de_tipo(ca.addr, 0x17), srv.de_tipo(cb.addr, 0x17)
    confere(len(fa) == 1 and len(fb) == 1 and fa[0][2] == fb[0][2], "o mesmo resultado final para os dois")
    xml, j = simserver.fim_corrida._texto(fa[0][2], 12)
    confere(0 < xml.find(f'ownerUID="{ua}"') < xml.find(f'ownerUID="{ub}"') and 'eventScore="91.5"' in xml,
            "ordem pelo tempo; o tempo de cada um e o que ele mesmo mandou")
    confere(struct.unpack_from(">i", fa[0][2], 4)[0] == sala.t_pos and struct.unpack_from(">i", sala.race, 4 * 13)[0] == 2,
            "0x17 com a hora em que o pos-corrida acaba, e LevelType 2: o jogo volta sozinho (T-433)")
    confere(simserver.fim_corrida._texto(fa[0][2], j)[0] == "destGameroom", "destino: a sala")
    confere(abs(simserver._i32(gameserver.agora_ms() - bombd.server_time())) <= 50,
            "um relogio so: a hora dos pacotes UDP e a das mensagens (T-433)")
    confere(sala.race_state == simserver.RS_POS and sala.voto.estado == 1 and len(sala.voto.pistas) == 4
            and len(sala.voto.dados()) == 40, "tela de resultado com 4 pistas para votar")
    alvo = sala.voto.pistas[2]
    recebe(ca, 0x4D, struct.pack(">i", alvo), ua)
    recebe(cb, 0x4D, struct.pack(">i", 1), ub)
    confere(sala.voto.votos == {ca.addr: alvo}, "voto valido conta; pista fora da lista nao")
    sala.fim_em = time.monotonic() - 0.1
    srv.enviadas.clear()
    sim._sim(srv, sala)
    confere(sala.pista == alvo and struct.unpack_from(">i", sala.race, 4)[0] == alvo and sala.voto.estado == 2,
            "a mais votada vira a proxima pista")
    confere(sala.estado == simserver.WAITING_MIN and sim.aberta(JOGO), "sala de volta ao lobby e aberta")
    sala.flags[ca.addr] = F_READY
    sala.volta_ate = time.monotonic() - 0.1
    srv.enviadas.clear()
    sim._sim(srv, sala)
    ordem = [struct.unpack_from(">i", x[2], 8 + 44)[0] for x in srv.de_tipo(cb.addr, 0x40)
             if struct.unpack_from(">i", x[2])[0] == sala.guid[simserver.OBJ_RACE]]
    confere(6 in ordem and not srv.de_tipo(ca.addr, 0x40), "so quem nao voltou recebe a ordem de voltar (razao 6)")
    for c in sala.membros:
        sala.flags[c.addr] = F_READY
    for _ in range(3):
        sim._sim(srv, sala)
    confere(sala.estado == simserver.DOWNLOADING and not sala.arbitro.itens, "2a corrida comeca a carregar, itens zerados")
    for c in sala.membros:
        sala.flags[c.addr] |= F_DL
    sim._sim(srv, sala)
    sala.load_time = simserver._i32(bombd.server_time() - 1)
    sim._sim(srv, sala)
    for c in sala.membros:
        sala.flags[c.addr] = F_NIS | F_EVENT
    sim._sim(srv, sala)
    sim._sim(srv, sala)
    confere(sala.race_state == RS_RACING and not sala.resultados and not sala.enviou, "2a corrida larga, sem resto da 1a")
    r = {1: ("a", {"percentComplete": "0.4"}), 2: ("b", {"percentComplete": "0.9"}), 3: ("c", {"percentComplete": "1", "eventScore": "9"})}
    confere(simserver.fim_corrida.ordena(r) == [3, 2, 1], "quem nao terminou fica atras, por distancia")

    print("4d) os dois chegam e nenhum jogo avisa (t527-cpu4): a corrida fecha mesmo assim (T-527)")

    def anda(c, uid, prog, kart=None):
        """uma posicao (0x2B com um KartNetState) do kart, com o progresso dado."""
        k = bytearray(52)
        struct.pack_into(">H", k, 0x0A, prog)
        struct.pack_into(">I", k, 0x30, kart or uid)
        with srv._trava:
            sim(srv, c, False, monta(0x2B, uid, struct.pack(">IIBBH", 60, 60, 2, 0, 60) + struct.pack(">I", uid) + bytes(k)))

    def tick():
        srv.enviadas.clear()
        sim._sim(srv, sala)

    anda(ca, ua, 0xFFFF)
    anda(cb, ub, 0xFFFF)
    time.sleep(0.25)
    tick()
    confere(sala.race_state == RS_RACING, "o 0xFFFF velho da corrida anterior nao conta como chegada")
    anda(ca, ua, 0x8000)
    anda(cb, ub, 0xFFF0)
    time.sleep(0.25)
    tick()
    confere(sala.race_state == RS_RACING and not srv.de_tipo(ca.addr, 0x2F), "correndo, ate o ultimo metro: nada")
    anda(ca, ua, 0xFFFF, kart=ub)
    anda(ca, ua, 0xFFFF)
    anda(cb, ub, 0xFFFF)
    tick()
    confere(sala.race_state == RS_RACING, "acabou de chegar: da tempo ao aviso do proprio jogo")
    time.sleep(0.25)
    tick()
    av, bv = srv.de_tipo(ca.addr, 0x2F), srv.de_tipo(cb.addr, 0x2F)
    prazo = simserver._i32(struct.unpack(">Ii", av[0][2])[1] - bombd.server_time()) if av else 0
    confere(len(av) == len(bv) == 1 and av[0][2] == bv[0][2] and struct.unpack_from(">I", av[0][2])[0] == 4 and 3000 < prazo <= 5000,
            "o servidor avisa os dois, uma vez, com o fim daqui a 5 s (ninguem mais corre)")
    confere(sala.race_state == simserver.RS_ESPERA_FIM, "a sala passa a esperar o fim")
    recebe(ca, 0x16, parcial(ua, [linha(ua, 88.25)]), ua)
    recebe(cb, 0x16, parcial(ub, [linha(ub, 89.0)]), ub)
    tick()
    confere(len(srv.de_tipo(ca.addr, 0x17)) == 1 and sala.race_state == simserver.RS_POS, "os resultados fecham a corrida")

    def larga_de_novo():
        sala.zera_fim()
        sala.estado, sala.race_state = RACE_IN_PROGRESS, RS_RACING

    larga_de_novo()
    for c, u in ((ca, ua), (cb, ub)):
        anda(c, u, 0x8000)
    anda(ca, ua, 0xFFFF)
    time.sleep(0.25)
    tick()
    av = srv.de_tipo(cb.addr, 0x2F)
    prazo = simserver._i32(struct.unpack(">Ii", av[0][2])[1] - bombd.server_time()) if av else 0
    confere(28000 < prazo <= 30000, "um ainda corre: 30 s depois do 1o a chegar, como no jogo")
    sala.fim_em = time.monotonic() - 0.1 if av else 0.0
    tick()
    confere(sala.race_state == simserver.RS_POS, "ninguem manda resultado: o prazo do servidor fecha a corrida")
    larga_de_novo()
    anda(ca, ua, 0x8000)
    recebe(cb, 0x2F, struct.pack(">I", ub), ub)
    anda(ca, ua, 0xFFFF)
    time.sleep(0.25)
    tick()
    confere(not srv.de_tipo(ca.addr, 0x2F) and not srv.de_tipo(cb.addr, 0x2F), "o jogo avisou: o servidor nao repete")

    print("5) todos saem: a sala fecha sozinha e a proxima entrada abre uma nova")
    for c in list(sala.membros):
        with srv._trava:
            srv._remove(c, "teste: saiu")
    confere(JOGO not in sim.salas and sim.aberta(JOGO), "sala vazia fechada; aberta de novo")
    confere(partidas[JOGO]["jogadores"] == [], "partida do servidor vazia (continua na lista)")
    c5 = conexao(5, "amigo5")
    srv.conexoes[c5.addr] = c5
    sim.entrou(srv, c5)
    confere(sim.salas[JOGO] is not sala and sim.salas[JOGO].estado == 0, "sala nova (estado 0) para quem chega depois")
    _ = SIM_UID

    print("5b) posicao dos karts (T-267 passo 2): a sala diz SERVER_TYPE e o bloco 0x2B vai aos outros, igual e sem voltar")
    GM = bombd.GameManager if hasattr(bombd, "GameManager") else type(gm)
    confere(dict(GM.JOGO_ATRIBUTOS).get("SERVER_TYPE") == "competitive", "SERVER_TYPE=competitive nos atributos da partida")
    c6 = conexao(6, "amigo6")
    srv.conexoes[c6.addr] = c6
    sim.entrou(srv, c6)
    srv.enviadas.clear()
    estado = bytes(range(60))
    with srv._trava:
        sim(srv, c5, False, monta(0x2B, 0xBB56DC58, estado))
    confere(srv.de_tipo(c6.addr, 0x2B) == [(c6.addr, 0x2B, estado)] and not srv.de_tipo(c5.addr, 0x2B),
            "KartNetState de um chega ao outro")

    print("7) CPU na corrida (T-527): lista, donos, grid, resultado e saida do dono")
    from . import cpu
    H = simserver.str_hash_u32

    def lista(c):
        """a ultima lista AiInfo que c recebeu: 10 x (OwnerName, UIDName, AIName, AIProfile), lida como o jogo le."""
        d = [x[2] for x in srv.de_tipo(c.addr, 0x40) if struct.unpack_from(">i", x[2])[0] == s7.guid[simserver.OBJ_AI]][-1]
        d, j, out = d[8:], 0, []
        for _ in range(40):
            n = struct.unpack_from(">I", d, j)[0]
            out.append(d[j + 4:j + 4 + n].rstrip(bytes(1)).decode())
            j += 4 + n
        return [tuple(out[i:i + 4]) for i in range(0, 40, 4)], j == len(d)

    def info2(uid, unico, puro):
        corpo = struct.pack(">iiiIiBi", 0, uid, uid, H(unico), 0, 0, 0)
        for x in (unico, puro, ""):
            corpo += simserver._str(x)
        return struct.pack(">i", 1) + corpo

    confere(cpu.quantos() == 0 and cpu.dados([]) == bytes(160), "sem LBPK_NUM_CPU a lista vai vazia, como antes")
    os.environ["LBPK_NUM_CPU"] = "6"
    c7, c8 = conexao(7, "ana"), conexao(8, "bia")
    c7.jogo = c8.jogo = "cpu_1"
    u7, u8 = H("aaana"), H("bbbia")
    for c, u, n, unico in ((c7, u7, "ana", "aaana"), (c8, u8, "bia", "bbbia")):
        srv.conexoes[c.addr] = c
        sim.entrou(srv, c)
        sim(srv, c, True, monta(T_CREATE_INFO, u, info2(c.jogador, unico, n)))
    s7 = sim.salas["cpu_1"]
    sim._muda(srv, s7, COUNTING)
    v7, inteira = lista(c7)
    confere(inteira and v7 == lista(c8)[0], "a mesma lista de CPU aos dois, com as 10 vagas inteiras")
    confere([x[0] for x in v7] == ["ana", "bia"] * 3 + [""] * 4 and [x[1] for x in v7[:6]] == [f"online_ai_{i}" for i in range(6)]
            and len({x[2] for x in v7[:6]}) == 6 and {x[3] for x in v7[:6]} == {"MID"}, "6 CPU, 3 de cada jogador, nomes diferentes")
    grid = [struct.unpack_from(">I", s7.d_grid(), 5 * i)[0] for i in range(12)]
    confere(grid == [u7, u8] + [H(f"online_ai_{i}") for i in range(6)] + [0] * 4, "grid: os 2 jogadores e os 6 CPU")
    s7.estado, s7.race_state = RACE_IN_PROGRESS, RS_RACING
    k0, k1 = H("online_ai_0"), H("online_ai_1")
    with srv._trava:
        sim(srv, c7, True, monta(0x16, u7, parcial(u7, [linha(u7, 90.0), linha(k0, 80.0), linha(k1, 1.0)])))
        sim(srv, c8, True, monta(0x16, u8, parcial(u8, [linha(u8, 95.0), linha(k0, 2.0), linha(k1, 85.0)])))
    confere(simserver.fim_corrida.ordena(s7.resultados) == [k0, k1, u7, u8], "cada CPU vale pelo que o dono dele mandou")
    with srv._trava:
        srv._remove(c8, "teste: saiu correndo")
    confere([x[0] for x in lista(c7)[0]] == ["ana"] * 3 + [""] * 7 and k1 not in s7.dono_cpu, "o dono sai: os CPU dele saem da lista")
    ordem = [x[1] for x in srv.enviadas if x[0] == c7.addr]
    confere(ordem.index(T_PLAYER_LEAVE) < len(ordem) - 1 - ordem[::-1].index(0x40), "PlayerLeave antes da lista nova")
    confere(cpu.reparte([(1, "x"), (2, "x")], 6) == [] and len(cpu.reparte([(i, f"j{i}") for i in range(5)], 6)) == 3,
            "apelido repetido nao recebe CPU; o total nunca passa de 8 karts")
    um = [(1, "ana", "online_ai_0", "Hoardez")]
    base = cpu.dados(um)
    for v, quer in (("", "MID"), ("max", "MAX"), ("UBER", "UBER"), ("xx", "MID")):
        os.environ["LBPK_CPU_NIVEL"] = v
        confere(cpu.dados(um) == base.replace(simserver._str("MID"), simserver._str(quer)), f"nivel dos CPU '{v}' (T-528): perfil {quer}")
    del os.environ["LBPK_CPU_NIVEL"]
    os.environ["LBPK_PISTA"] = "510"
    confere({simserver.pista_da_sala() for _ in range(20)} == {510}, "pista escolhida vale para a sala (T-528)")
    del os.environ["LBPK_PISTA"]
    confere(len({simserver.pista_da_sala() for _ in range(200)}) > 5, "sem escolha a pista e sorteada")
    del os.environ["LBPK_NUM_CPU"]

    print("6) servidor reiniciado (O-5c): o login de quem ja entrou volta do disco")
    reinicio()
    print("PASS" if not falhas else f"FAIL: {len(falhas)} falha(s)")
    return 0 if not falhas else 1


if __name__ == "__main__":
    sys.exit(main())
