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
import time

os.environ.setdefault("LBPK_MIN_HUMANOS", "2")
os.environ.setdefault("LBPK_JOGO_DO_SERVIDOR", "1")
os.environ.setdefault("LBPK_ESPERA_MAX_S", "0.2")
os.environ.setdefault("LBPK_AVISO_FALTA_S", "0.2")

from . import bombd, gameserver, sessoes, simserver, versao   # noqa: E402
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


def replay(srv, sim, sala, lider, amigo, ev) -> None:
    """Replay do lider (0x42). O jogo de mentira faz o que os dois fizeram na t529-save1 e na t529-rep3: quem RECEBE o 0x42 vai para a sala e diz
    GameroomReady; o lider recarrega no lugar e, se ninguem lhe devolver o aviso, so diz ReadyForEventStart e fica na largada."""
    (cl, ul), (ca, ua) = lider, amigo
    T, pronto = simserver, lambda c, u, tipo: sim(srv, c, True, monta(tipo, u, struct.pack(">I", u)))
    raz = lambda b: struct.unpack_from(">i", b, len(b) - 0x44 + T.OFS_RAZAO)[0]

    def corre(obedece=True, regras=0):
        """Um Replay do comeco ao fim; devolve (quem recebeu o 0x42, estados por que a sala passou, motivos do 0x1F vistos pelo amigo)."""
        sala.estado, sala.race_state, sala.volta_ate = RACE_IN_PROGRESS, T.RS_POS, 0.0
        sala.flags.update({cl.addr: 0, ca.addr: 0})
        sala.resultados, sala.enviou = {ul: ("velho", {})}, {cl.addr, ca.addr}
        n0, passou = len(srv.enviadas), []
        sim(srv, cl, True, monta(T.T_RECOMECA, ul, struct.pack(">I", ul)))
        aviso = [x[0] for x in srv.enviadas[n0:] if x[1] == T.T_RECOMECA]
        if cl.addr in aviso and obedece:                         # o ramo do dono em func_0063C6CC: reenvia as regras guardadas
            sim(srv, cl, True, monta(T.T_EVENT_SETTINGS, ul, ev[:T.OFS_RAZAO] + struct.pack(">i", regras) + ev[T.OFS_RAZAO + 4:]))
        if ca.addr in aviso:
            pronto(ca, ua, T.T_READY)
        pronto(cl, ul, T.T_EVENT_PRONTO)                         # o "pronto" atrasado do recarregamento no lugar
        ordem = [x for x in srv.enviadas[n0:] if x[0] == ca.addr and x[1] == 0x40 and struct.unpack_from(">i", x[2])[0] == sala.guid[T.OBJ_RACE]]
        na_sala = cl.addr in aviso and obedece
        if na_sala:
            pronto(cl, ul, T.T_READY)
        for _ in range(12):
            if not passou or passou[-1] != (sala.estado, sala.race_state):
                passou.append((sala.estado, sala.race_state))
            sala.load_time = 0 if sala.estado != COUNTING else T._i32(bombd.server_time() - 1)
            if sala.estado == T.DOWNLOADING:
                pronto(ca, ua, T.T_DL_OK); pronto(cl, ul, T.T_DL_OK)
            if sala.estado == RACE_IN_PROGRESS and sala.race_state == T.RS_LOADING:
                pronto(ca, ua, T.T_NIS_PRONTO); pronto(cl, ul, T.T_NIS_PRONTO)
            if sala.estado == RACE_IN_PROGRESS and sala.race_state == T.RS_NIS and na_sala:
                pronto(ca, ua, T.T_EVENT_PRONTO)
                if "um" not in passou:
                    sim._sim(srv, sala); passou.append("um"); continue      # um pronto so nao larga
                pronto(cl, ul, T.T_EVENT_PRONTO)
            sim._sim(srv, sala)
        return aviso, list(dict.fromkeys(x for x in passou if x != "um")), [raz(x[2]) for x in ordem]

    with srv._trava:
        aviso, passou, motivos = corre()
        confere(sorted(aviso) == sorted([cl.addr, ca.addr]), "Replay do lider (0x42): o aviso volta aos DOIS, o lider incluido")
        confere(passou == [(1, 0), (2, 0), (3, 0), (4, 1), (6, 2), (6, 6), (6, RS_RACING)],
                "Replay: a sala refaz o caminho inteiro (1 2 3 4 6) e so larga com os dois prontos")
        confere(sala.resultados == {} and not sala.enviou and sala.pista == 0x240 and not sala.recomecando and not sala.volta_ate,
                "Replay: resultado velho apagado, mesma pista, nada pendente depois da largada")
        aviso, passou, motivos = corre(regras=T.RAZAO_SALA)      # Next e depois Replay: o jogo reenvia as regras com o motivo do Next
        confere(motivos == [0] and raz(sala.race) == 0 and passou[-1] == (6, RS_RACING), "Replay depois de um Next: o motivo 6 velho nao vai aos jogos; segundo Replay larga")
        aviso, passou, motivos = corre(obedece=False)
        confere(passou == [(1, 0)] and sala.flags[cl.addr] == 0 and sala.flags[ca.addr] == F_READY,
                "lider que nao obedece: a sala espera, e o ReadyForEventStart atrasado nao conta")
        n0 = len(srv.enviadas)
        sala.volta_ate = time.monotonic() - 1
        sim._sim(srv, sala); sim._sim(srv, sala)
        ordens = [(x[0], raz(x[2])) for x in srv.enviadas[n0:] if x[1] == 0x40 and len(x[2]) == 8 + 0x44]
        confere(ordens == [(cl.addr, T.RAZAO_SALA)], "lider que nao obedece: no prazo, uma ordem so (motivo 6), so para ele")
        n0 = len(srv.enviadas)
        sim(srv, cl, True, monta(T.T_RECOMECA, ul, struct.pack(">I", ul)))
        confere(len(srv.enviadas) == n0 and sala.estado == T.WAITING_MIN, "0x42 repetido com a sala ja esperando: ignorado")
        sala.recomecando, sala.volta_ate = False, 0.0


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


def testa_pod() -> None:
    """Grupo de pod (docs/ONLINE_POD.md): a sala kartPark no servidor, sem jogo."""
    print("pod) dois no mesmo pod: sala kartPark, lugares e o que cada um recebe")
    srv = S5Falso()
    sim = simserver.SimServer()
    sim.srv = srv
    ctx = bombd.BombdContexto(None, b"", None, "26.0.0.1")
    ctx.gameserver, srv.ao_host = srv, sim
    ctx.passos = versao.Passos()
    srv.registra, srv.ao_pronto, srv.endereco = (lambda *a: None), {}, ("26.0.0.1", 10505)
    srv.ao_sair += [sim.saiu, bombd.ouvinte_de_saida(ctx)]

    def cliente(n, nome):
        gm = bombd.GameManagerHandler.__new__(bombd.GameManagerHandler)
        gm.ctx, gm.client_address, gm.recebidas = ctx, ("26.0.0.%d" % n, 0), []
        gm.sessao = type("S", (), {"username": nome, "player_id": n})()
        gm._envia = gm.recebidas.append
        return gm
    ana, bia, caio = cliente(1, "ana"), cliente(2, "bia"), cliente(3, "caio")
    pod = "lbpk_ana"
    for m in ("reserveSlotsInGameForGroup", "joinGame"):
        r = getattr(bia, "tx_" + m)(bombd.Transacao("gamemanager", m, params=[("gamename", pod)]))
        confere(r.error == "gameNotFound" and pod not in bia._partidas(),
                f"{m} antes de o pod existir: erro, e nada e criado")
    # como o jogo manda (t529-um1): a memoria do objeto, com vtables e textos de 32 B; com um registro vazio a mais no fim
    attrs = base64.b64encode(bytes.fromhex("0125eed8") + b"".join(bytes.fromhex("0125eeb8") + k.ljust(32, bytes(1)) + v.ljust(32, bytes(1))
                                                                  for k, v in ((b"SERVER_TYPE", b"kartPark"), (b"", b"")))).decode()
    r = ana.tx_hostGame(bombd.Transacao("gamemanager", "hostGame", params=[("attributes", attrs), ("attributesCount", "1")]))
    confere(bombd.e_pod(ana._partidas()[pod]) and ana._partidas()[pod]["atributos"][0] == ("__MAX_PLAYERS", "4"),
            "os atributos como o jogo os manda: a sala e um pod de 4 lugares")
    confere(r.get("gamename") == pod, "hostGame kartPark: a sala e lbpk_<dono>, que o convidado conhece")
    gs = type("G", (), {"endereco": ("26.0.0.1", 50002), "porta_pod": 50003})()
    ctx.gameserver, antes = gs, ctx.gameserver
    ana._partidas().setdefault(bombd.GameManagerHandler.JOGO_NOME, {"dono": "", "atributos": list(ana.JOGO_ATRIBUTOS), "jogadores": []})
    confere((ana._porta(pod), ana._porta(ana.JOGO_NOME)) == (50003, 50002), "o pod fica em porta propria: dele o jogo abre a 2a conexao, na sala")
    ctx.gameserver = antes

    def escolhe(nome):
        m = bombd.MatchmakingHandler.__new__(bombd.MatchmakingHandler)
        m.ctx, m.client_address, m.recebidas = ctx, ("26.0.0.1", 0), []
        m.sessao = type("S", (), {"username": nome})()
        m._envia = m.recebidas.append
        m.tx_beginMatchmaking(bombd.Transacao("matchmaking", "beginMatchmaking"))
        time.sleep(0.5)
        return [x.get("gameName") for x in m.recebidas if x.method == "requestJoinGame"]
    confere(escolhe("ana") == [ana.JOGO_NOME], "o lider do pod escolheu a fase: requestJoinGame com gameName = a sala do servidor")
    confere(escolhe("zeca") == [], "quem nao tem pod nao e levado a sala")
    velho = ana._partidas().pop(pod)                             # os dois foram para a corrida: o pod acabou
    confere(escolhe("ana") == [], "sem estar na sala da corrida, o lider nao ganha pod")
    ana._partidas()[ana.JOGO_NOME]["jogadores"] = [(1, "ana", ana), (2, "bia", bia)]
    confere(escolhe("bia") == [], "o convidado que pede sala nao vira dono de pod")
    confere(escolhe("ana") == [pod] and bombd.e_pod(ana._partidas()[pod]) and dict(ana._partidas()[pod]["atributos"])["__MAX_PLAYERS"] == "4"
            and ana._porta(pod) == ana.ctx.gameserver.endereco[1], "Return to Pod do lider: pod novo com o mesmo nome (t529-volta3)")
    ana._partidas()[pod], ana._partidas()[ana.JOGO_NOME]["jogadores"] = velho, []
    cs = []

    def entra(gm, n, nome):
        c = conexao(n, nome)
        srv.conexoes[c.addr] = c
        gm._join_completo(nome, pod, c)
        sim(srv, c, True, monta(T_CREATE_INFO, 0x2000 + n, struct.pack(">i", 1) + player_info(n, nome)))
        cs.append(c)
        return c

    def lugares(c):
        b = srv.de_tipo(c.addr, T_CREATE_INFO)[-1][2]
        saida = {}
        for e in simserver.le_player_infos(b):
            a, f = simserver._strings(e)
            saida[simserver.info_nome(e)] = e[a + 4:f - 1].decode()
        return saida
    a = entra(ana, 1, "ana")
    lst = bombd.Transacao("gamebrowser", "listGames")
    confere(pod.encode() not in base64.b64decode(ana._lista_de_jogos(lst).get("serverGameList")),
            "o pod nao aparece no Quick Play")
    confere(not bia.tx_joinGame(bombd.Transacao("temp_gamemanager", "joinGame", params=[("gamename", pod)])).error,
            "o convidado entra pelo nome")
    p = lambda ip="26.0.0.2": ctx.passos.de(ip).get("passo")
    confere(p() == "entrando" and p("26.0.0.1") == "pod", "passos (T-537): o convidado pediu e a conexao da corrida ainda nao completou; o anfitriao esta no pod")
    b = entra(bia, 2, "bia")
    ctx.passos.marca("26.0.0.2", "launcher", "bia")
    confere(p() == "pod" and ctx.passos.nome("26.0.0.2") == "bia", "passos: o convidado chegou ao pod, e a pergunta do launcher nao o volta atras")
    sala = sim.salas[pod]
    confere(sala.tipo == "pod" and not sala.guid, "sala de pod: sem os objetos da corrida")
    dois = {"ana": "POD_Player01_Placer", "bia": "POD_Player02_Placer"}
    confere(lugares(a) == dois and lugares(b) == dois, "os dois recebem a mesma lista, cada um no seu lugar")
    confere([t.method for t in ana.recebidas] == ["joinGameCompleted", "playerJoined"], "o anfitriao e avisado de quem entrou")
    with srv._trava:
        srv.enviadas.clear()
        sim(srv, b, False, monta(simserver.T_UNREL, 0x2002, bytes(20)))
    confere([x[0] for x in srv.enviadas] == [a.addr], "a posicao do convidado no pod vai so ao anfitriao")
    with srv._trava:
        srv.enviadas.clear()
        chama = monta(0x48, 0x2001, bytes(0x210))
        sim(srv, a, True, chama)
    confere([(x[0], x[1], len(x[2])) for x in srv.enviadas] == [(b.addr, 0x48, 0x210)], "o lider chama o grupo (0x48): chega inteira ao outro, e so a ele")
    escolhe("ana")
    x, y = conexao(8, "ana"), conexao(9, "bia")
    x.jogo = y.jogo = ana.JOGO_NOME
    sala = sim._sala(x)
    confere(sala.do_grupo and sala.min_humanos == 2 and not sim.grupo, "a corrida espera os dois do pod, e o numero vale uma vez")
    confere(struct.unpack_from(">i", sala.race, 28)[0] == 2, "o minimo vai tambem nos dados da corrida")
    sala.membros = [x, y]
    sim.saiu(srv, y, "teste")
    confere(sala.min_humanos == 1, "um saiu: quem ficou nao espera por ele")
    del sim.salas[ana.JOGO_NOME]
    srv.expulsa(pod, "ana", "teste")
    c = entra(caio, 3, "caio")
    confere(lugares(c) == {"bia": "POD_Player02_Placer", "caio": "POD_Player01_Placer"},
            "quem sai libera o lugar; quem fica nao muda de lugar")


def testa_entrada_cedo() -> None:
    """t529-jog5/jog6: o convidado que pede a sala no instante em que o pod dele acaba de carregar fica preso em "entrando"."""
    print("cedo) o convidado chega quando o pod do anfitriao ja existe")
    ctx = bombd.BombdContexto(None, b"", None, "26.0.0.1")
    ctx.gameserver = type("G", (), {"ao_host": None, "endereco": ("26.0.0.1", 50002)})()
    relogio = [1000.0]

    def conecta(nome):
        gm = bombd.GameManagerHandler.__new__(bombd.GameManagerHandler)      # um handler por conexao TCP
        gm.ctx, gm.client_address, gm.sessao = ctx, ("26.0.0.9", 0), type("S", (), {"username": nome, "player_id": 9})()
        return gm

    def pede(gm, aos, sala="lbpk_ana"):
        relogio[0] = 1000.0 + aos
        return gm.tx_reserveSlotsInGameForGroup(bombd.Transacao("gamemanager", "r", params=[("gamename", sala), ("username", "x")])).error or "entra"

    def hospeda():
        bia._partidas()["lbpk_ana"] = {"dono": "ana", "jogadores": [], "atributos": [("SERVER_TYPE", "kartPark"), ("__MAX_PLAYERS", "4")]}
    antes, bombd.time = bombd.time, type("T", (), {"monotonic": staticmethod(lambda: relogio[0]), "time": staticmethod(time.time)})
    try:
        bia = conecta("bia")
        hospeda()
        r = [pede(bia, 0), pede(bia, 5, "lbpk_pod"), pede(bia, 10)]
        confere(r == ["gameNotFound", "gameNotFound", "entra"], f"amigo DEPOIS: recusado ao chegar, entra no 3o pedido, aos 10 s {r}")
        r = [pede(conecta("bia"), 15), pede(bia, 15)]
        confere(r == ["gameNotFound", "entra"], f"quem cai e volta (conexao nova) conta de novo; a que segue pedindo nao {r}")
        del bia._partidas()["lbpk_ana"]
        caio = conecta("caio")
        r = [pede(caio, 200), pede(caio, 205, "lbpk_pod")]
        hospeda()
        r.append(pede(caio, 210))
        confere(r == ["gameNotFound", "gameNotFound", "entra"], f"amigo ANTES (t529-jog4): o tempo ja esperado vale, sem atraso a mais {r}")
        confere(pede(conecta("ana"), 300) == "entra", "o dono do pod nao espera")
        # T-532: espera no pod, corre uma fase sozinho, o anfitriao abre o pod, volta; o 1o pedido da volta sai com a tela Loading ainda na frente
        for nome, certo_primeiro, quer in (("davi", True, ["gameNotFound"] * 4 + ["entra"]), ("dora", False, ["gameNotFound"] * 3 + ["entra"])):
            bia._partidas().pop("lbpk_ana", None)
            davi, base = conecta(nome), 500 if certo_primeiro else 700
            r = [pede(davi, base + 5 * i, ("lbpk_ana", "lbpk_pod")[i % 2]) for i in range(4 if certo_primeiro else 3)]
            hospeda()
            salas = ("lbpk_ana", "lbpk_pod") if certo_primeiro else ("lbpk_pod", "lbpk_ana")
            v = [pede(davi, base + 100 + 5 * i, salas[i % 2]) for i in range(len(quer))]
            confere(set(r) == {"gameNotFound"} and v == quer, f"T-532: correu sozinho e voltou ({'nome certo' if certo_primeiro else 'lbpk_pod'} primeiro): espera de novo {v}")
        fabio = conecta("fabio")
        r = [pede(fabio, 900), pede(fabio, 911.9)]
        confere(r == ["gameNotFound", "entra"], f"T-532: um pedido perdido no meio (11,9 s) nao zera o relogio {r}")
        bia._partidas()["lbpk_lan_1"] = {"dono": "", "jogadores": [], "atributos": [("__MAX_PLAYERS", "8")]}
        qp = conecta("dino")
        confere(pede(qp, 400, "lbpk_lan_1") == "entra" and not getattr(qp, "_pod_desde", None), "Quick Play: entra no 1o pedido, sem relogio")
        confere(not conecta("eva").tx_joinGame.__func__.__code__.co_names.count("_cedo_demais"), "joinGame (Return to Pod) nao passa pela espera")
    finally:
        bombd.time = antes


def testa_mesma_sessao() -> None:
    """t529-queda2: dois jogos no mesmo IP recebem a sessao do ultimo login; o tiquete de cada um diz quem ele e."""
    print("sessao) dois jogos no mesmo IP, login no mesmo segundo")
    ctx = bombd.BombdContexto(None, b"", sessoes.Sessoes(), "127.0.0.1")
    ctx.sessoes.criar("bia", "127.0.0.1")
    ana = ctx.sessoes.criar("ana", "127.0.0.1")
    antes, bombd.parse_ticket = bombd.parse_ticket, lambda raw: {"online_id": raw.decode(), "formato": "teste"}
    try:
        chaves = {}
        for nome in ("bia", "ana"):
            d = bombd.DirectoryHandler.__new__(bombd.DirectoryHandler)
            d.ctx, d.client_address = ctx, ("127.0.0.1", 0)
            r = d._start_connect(bombd.Transacao("connect", "startConnect", params=[
                ("NPTicket", base64.b64encode(nome.encode()).decode()), ("SessionUUID", ana.session_id)]))
            chaves[nome] = (r.get("username"), d.sessao.chave)
    finally:
        bombd.parse_ticket = antes
    confere(chaves["bia"][0] == "bia" and chaves["ana"][0] == "ana", "cada jogo e o jogador do proprio tiquete")
    confere(chaves["bia"][1] != chaves["ana"][1], "e cada um leva a sua chave de sessao ao resto do servidor")


def main() -> int:
    testa_mesma_sessao()
    testa_entrada_cedo()
    testa_pod()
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
    reais, at = partidas[JOGO]["jogadores"], partidas[JOGO]["atributos"]
    partidas[JOGO]["jogadores"] = [(i, f"j{i}", None) for i in range(8)]
    confere(notas() == [], "sala cheia (8) fica fora da lista")
    confere(gm.tx_reserveSlotsInGameForGroup(bombd.Transacao("gamemanager", "r", params=[("gamename", JOGO)])).error == "gameFull",
            "e a reserva nela responde gameFull")
    partidas[JOGO]["jogadores"] = []
    confere(notas() == [1.0], "o anfitriao que entra primeiro (sala ainda vazia) acha a propria sala")
    partidas[JOGO]["jogadores"], partidas[JOGO]["atributos"] = reais, [("__JOIN_MODE", "INVITE_ONLY")]
    confere(notas() == [], "sala que nao e OPEN fica fora da lista")
    partidas[JOGO]["atributos"] = at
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
    da_vez = s7.race
    for pista, hoard, liga, quer in ((0x240, 4, "1", (4, "Hoardsmith", "MID")), (0x309, 4, "1", (4, "Sir Hoardelot", "BATTLE")),
                                     (0x240, 0, "1", (0, "", "")), (0x240, 4, "0", (0, "", ""))):
        os.environ["LBPK_CPU_HISTORIA"] = liga
        ev = struct.pack(">17i", 0xC, pista, 8, 1, 1, 1, -1, 2, 4, hoard, 1, 0, 1, 0, 0, 0, 0)       # o do lider na t529-fase5
        with srv._trava:
            sim(srv, c7, True, monta(simserver.T_EVENT_SETTINGS, u7, ev))
            sim._cpus_e_grid(srv, s7)
        v, inteira = lista(c8)
        n = len([x for x in v if x[0]])
        confere(inteira and (n, v[0][2], v[0][3]) == quer, f"historia em grupo: pista {pista:#x}, NumHoard {hoard}, chave {liga} -> {quer}")
    del os.environ["LBPK_CPU_HISTORIA"]
    s7.estado, s7.race_state, s7.fim_em = RACE_IN_PROGRESS, simserver.RS_POS, 0.0
    with srv._trava:
        for _ in range(3):
            sim._sim(srv, s7)
    confere(s7.do_pod and s7.race_state == simserver.RS_POS and s7.voto.estado == 0 and s7.pista == 0x240,
            "depois da corrida da historia: sem votacao nem troca de pista, a sala espera o lider")
    with srv._trava:
        sim(srv, c7, True, monta(simserver.T_EVENT_SETTINGS, u7, ev[:4] + struct.pack(">i", 0x2DE) + ev[8:]))
    confere(s7.estado < RACE_IN_PROGRESS and s7.pista == 0x2DE, "o lider manda a fase seguinte: a mesma sala prepara a corrida nova")
    raz = lambda b: struct.unpack_from(">i", b, len(b) - 0x44 + simserver.OFS_RAZAO)[0]
    s7.estado, s7.race_state = RACE_IN_PROGRESS, simserver.RS_POS
    n0 = len(srv.enviadas)
    with srv._trava:
        sim(srv, c7, True, monta(simserver.T_EVENT_SETTINGS, u7, ev[:simserver.OFS_RAZAO] + struct.pack(">i", 6) + ev[simserver.OFS_RAZAO + 4:]))
    foi = {x[0] for x in srv.enviadas[n0:]}
    confere(s7.estado < RACE_IN_PROGRESS and foi == {c7.addr, c8.addr} and raz(s7.race) == 0 and raz(s7.objetos[s7.guid[simserver.OBJ_RACE]][1]) == 0,
            "Next do lider (motivo 6): vai aos dois e nao fica guardado para quem entrar depois")
    replay(srv, sim, s7, (c7, u7), (c8, u8), ev)
    c9 = conexao(9, "caio")                                      # quem cai no meio da conversa nao prende os outros
    c9.jogo = "cpu_1"
    srv.conexoes[c9.addr] = c9
    with srv._trava:
        s7.membros.append(c9)
        s7.estado, s7.race_state = RACE_IN_PROGRESS, simserver.RS_NIS
        s7.flags.update({c7.addr: F_EVENT, c8.addr: F_EVENT, c9.addr: 0})
        s7.espera_desde = time.monotonic() - 3600
        sim._sim(srv, s7)
        presa = s7.race_state
        srv._remove(c9, "teste: caiu na conversa")
        sim._sim(srv, s7)
    confere((presa, s7.race_state) == (simserver.RS_NIS, simserver.RS_RACING), "pod: so espera quem esta ligado; quem cai sai e a largada segue")
    s7.do_pod, s7.race, s7.perfil_cpu = False, da_vez, ""
    sim._cpus_e_grid(srv, s7)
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
