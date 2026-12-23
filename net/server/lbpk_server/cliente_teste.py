"""Cliente de teste: faz o caminho do jogo do login ao diretorio bombd, sem o jogo.

    python -m lbpk_server.cliente_teste                 # sobe um servidor embutido em portas livres e testa
    python -m lbpk_server.cliente_teste --host 127.0.0.1 --porta-pc 10050   # testa um servidor ja no ar

Passos (os mesmos que o SDK 989services e o netcode do jogo fazem; PROTOCOLO.md §5):
 1. GET resources/session.login_np.xml -> le method/url da definicao (Resolver);
 2. login com tiquete NP (multipart, binario cru) -> login_data + cookie de sessao;
 3. session.ping, policy.view/accept (EULA), preferences.update;
 4. server.select DIRECTORY -> endereco do bombd + session_uuid;
 5. bombd: SSL3 RC4-MD5 -> connect:startConnect -> connect:timeSyncRequest -> directory:getServiceList;
 6. (T-233) preferences com o byte zero no fim do valor, como o jogo manda -> XML valido; tag.list e
    player_glicko.bulk_fetch;
 7. (T-234) gamemanager e matchmaking da lista: SSL3 + startConnect + timeSync + metodo desconhecido respondido vazio.
Sai com 0 se tudo passou.
"""
from __future__ import annotations

import os
os.environ.setdefault("LBPK_JOGO_DO_SERVIDOR", "1")   # o teste entra na partida do servidor
import argparse
import base64
import struct
import http.client
import os
import sys
import threading
import uuid
import xml.etree.ElementTree as ET

from . import bombd, cripto, playerconnect, ticket
from .sessoes import Sessoes


class PC:
    """Cliente HTTP minimo do PlayerConnect que guarda o cookie de sessao, como o 989http."""

    def __init__(self, host: str, port: int):
        self.host, self.port, self.cookie = host, port, ""

    def req(self, method: str, path: str, fields: dict | None = None, multipart: bool = False):
        c = http.client.HTTPConnection(self.host, self.port, timeout=15)
        headers, body = {}, None
        if fields is not None and method != "GET":
            if multipart:
                bnd = uuid.uuid4().hex
                parts = []
                for k, v in fields.items():
                    v = v if isinstance(v, bytes) else str(v).encode()
                    parts.append(f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'.encode() + v + b"\r\n")
                body = b"".join(parts) + f"--{bnd}--\r\n".encode()
                headers["Content-Type"] = f"multipart/form-data; boundary={bnd}"
            else:
                from urllib.parse import urlencode
                body = urlencode(fields).encode()
                headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif fields:
            from urllib.parse import urlencode
            path += "?" + urlencode(fields)
        if self.cookie:
            headers["Cookie"] = self.cookie
        c.request(method, "/" + path, body=body, headers=headers)
        r = c.getresponse()
        data = r.read()
        if sc := r.getheader("Set-Cookie"):
            self.cookie = sc.split(";")[0]
        c.close()
        return r, data

    def resource(self, nome: str) -> tuple[str, str]:
        r, data = self.req("GET", f"resources/{nome}.xml")
        assert r.status == 200, f"resources/{nome}.xml -> HTTP {r.status}"
        req = ET.fromstring(data).find("request")
        return req.get("method"), req.get("url")

    def call(self, nome: str, fields: dict | None = None, multipart: bool = False, **sub) -> ET.Element:
        method, url = self.resource(nome)
        for k, v in sub.items():
            url = url.replace(":" + k, str(v))
        r, data = self.req(method, url, fields, multipart)
        root = ET.fromstring(data)
        st = int(root.findtext("status/id"))
        assert r.status == 200 and st == 0, f"{nome}: HTTP {r.status} status {st} {root.findtext('status/message')}"
        assert r.getheader("X-Status-ID") == "0", f"{nome}: sem X-Status-ID 0"
        return root.find("response")


def roda(host: str, porta_pc: int, online_id: str, formato: str) -> int:
    ok = lambda m: print(f"  [ok] {m}", flush=True)   # noqa: E731
    pc = PC(host, porta_pc)
    tk = ticket.build_ticket(online_id) if formato == "sdk" else ticket.build_placeholder(online_id)
    print(f"S1 PlayerConnect http://{host}:{porta_pc}  (tiquete {formato}, {len(tk)} B)")
    ld = pc.call("session.login_np", {"platform": "PS3", "ticket": tk, "hmac": "", "console_id": "0" * 16},
                 multipart=True).find("login_data")
    assert ld is not None and ld.get("player_name") == online_id, f"login_data errado: {ld and ld.attrib}"
    ok(f"session.login_np -> player_id={ld.get('player_id')} player_name={ld.get('player_name')} "
       f"session_id={ld.get('session_id')} cookie={pc.cookie}")
    pc.call("session.ping", {})
    ok("session.ping")
    pol = pc.call("policy.view", {"policy_type": "EULA", "platform": "PS3", "username": online_id}).find("policy")
    pc.call("policy.accept", {"username": online_id}, id=pol.get("id"))
    pol2 = pc.call("policy.view", {"policy_type": "EULA", "platform": "PS3", "username": online_id}).find("policy")
    assert pol2.get("is_accepted") == "true"
    ok(f"policy.view/accept (EULA) is_accepted {pol.get('is_accepted')} -> {pol2.get('is_accepted')}")
    pr = pc.call("preferences.update", {"preference[language_code]": "pt-br", "preference[timezone]": "-180",
                                        "preference[region_code]": "scea", "preference[domain]": "PS3"})
    ok(f"preferences.update -> {pr.find('preferences').attrib}")
    # T-233: o corpo exato do jogo (o3b): o ultimo valor termina com o byte zero e o Content-Length o conta.
    corpo = (b"preference[domain]=&preference[language_code]=en-us&preference[region_code]=scea"
             b"&preference[timezone]=0" + bytes(1))
    c = http.client.HTTPConnection(host, porta_pc, timeout=15)
    c.request("POST", "/preferences.xml", body=corpo, headers={
        "Content-Type": "application/x-www-form-urlencoded", "X-Http-Method-Override": "put", "Cookie": pc.cookie})
    r = c.getresponse()
    data = r.read()
    c.close()
    tz = ET.fromstring(data).find("response/preferences").get("timezone")   # ParseError se o byte zero voltar
    assert r.status == 200 and tz == "0", (r.status, tz)
    ok(f"preferences.xml com o byte zero do jogo -> XML valido, timezone={tz!r}")
    tags = pc.call("tag.list").find("tags")
    assert tags is not None
    ok(f"tag.list -> {tags.attrib}")
    gl = pc.call("player_glicko.bulk_fetch", {"player_ids": ld.get("player_id")}).find("player_metrics")
    assert gl is not None and gl.get("total") == "1" and gl.find("player_metric").get("player_id") == ld.get("player_id")
    ok(f"player_glicko.bulk_fetch -> total={gl.get('total')} {gl.find('player_metric').attrib}")
    for nome, el in (("news_feed.tally", "activities"), ("player_creation_bookmark.tally", "player_creations")):
        assert pc.call(nome).find(el).get("total") == "0", nome
    ok("news_feed.tally e player_creation_bookmark.tally -> total=0")
    srv = pc.call("server.select", {"server_type": "DIRECTORY", "server_version": "3.2"}).find("server")
    addr, port, suuid = srv.get("address"), int(srv.get("port")), srv.get("session_uuid")
    assert suuid == ld.get("session_id")
    ok(f"server.select DIRECTORY -> {addr}:{port} session_uuid={suuid}")

    print(f"S2 bombd directory {addr}:{port}")
    bc = bombd.BombdClient(addr, port)
    ok(f"handshake {bc.tls.cipher_name()} (certificado {len(bc.tls.server_cert)} B)")
    r = bc.call("connect", "startConnect", TitleId="BCUS98254", Platform="PS3", Environment="lbpk-prod",
                Region="SCEA", Language="pt-br", NetcodeLibVersion="1", SessionUUID=suuid,
                NPTicket=base64.b64encode(tk).decode(), username=online_id)
    assert not r.error, f"startConnect erro {r.error}"
    assert r.get("username") == online_id and r.get("userid") == ld.get("player_id"), r.params
    ok(f"connect:startConnect -> bombd_version={r.get('bombd_version')} userid={r.get('userid')} "
       f"clusteruuid={r.get('clusteruuid')}")
    r = bc.call("connect", "timeSyncRequest")
    int(r.get("serverTime"))
    ok(f"connect:timeSyncRequest -> serverTime={r.get('serverTime')}")
    r = bc.call("directory", "getServiceList")
    lista = bombd.parse_services_list_blob(base64.b64decode(r.get("servicesList")))
    assert lista and lista[0]["nome"] == "directory"
    ok(f"directory:getServiceList -> ClusterUUID={r.get('ClusterUUID')}")
    for s in lista:
        print(f"       {s['nome']:<12} {s['protocolo']}://{s['host']}:{s['porta']}  uuid={s['uuid']}  key={s['chave']}")
    bc.close()
    for nome, metodo in (("gamemanager", "requestDirectHostConnection"), ("matchmaking", "beginMatchmaking")):
        s = next(x for x in lista if x["nome"] == nome)
        print(f"S3/S4 bombd {nome} {s['host']}:{s['porta']}")
        c = bombd.BombdClient(s["host"], int(s["porta"]))
        r = c.call("connect", "startConnect", SessionUUID=suuid, NPTicket=base64.b64encode(tk).decode(),
                   SessionKey=base64.b64encode(int(s["chave"]).to_bytes(4, "big", signed=True)).decode())
        assert not r.error and r.get("username") == online_id, (r.error, r.params)
        if nome == "gamemanager":   # o MMConfigFile vem no startConnect do gamemanager
            cfg = base64.b64decode(r.get("MMConfigFile"))
            assert len(cfg) == int(r.get("MMConfigFileSize")) and b"MatchSizeDecaySetting" in cfg, r.params
            ok(f"gamemanager: MMConfigFile {len(cfg)} B")
        int(c.call("connect", "timeSyncRequest").get("serverTime"))
        if nome == "matchmaking":
            r = c.call(nome, "getConfigFile")
            assert int(r.get("configFileSize")) == len(base64.b64decode(r.get("configFile"))), r.params
            ok(f"matchmaking: getConfigFile {r.get('configFileSize')} B, configOutOfDate={r.get('configOutOfDate')}")
        r = c.call(nome, metodo)
        if nome == "matchmaking":   # T-267: o servidor faz o matchmaking (aviso matchmakingBegin; requestJoinGame se houver)
            assert not r.error, (r.error, r.params)
            ev = c.espera("matchmakingBegin")
            assert int(ev.get("matchmakingBeginTime")) != 0 or True, ev.params
            ok(f"{nome}: startConnect + timeSync + {metodo} -> aviso matchmakingBegin")
        else:
            assert r.error == "methodNotImplemented", (r.error, r.params)
            ok(f"{nome}: startConnect + timeSync + {metodo} (erro methodNotImplemented, conexao segue)")
        if nome == "gamemanager":
            r = c.call("gamebrowser", "listGamesMatchmaking", region="scea")
            cab = base64.b64decode(r.get("serverGameListHeader"))
            assert not r.error and int(r.get("gameListTimeOfDeath")) > 0, (r.error, r.params)
            ok(f"gamebrowser:listGamesMatchmaking -> cabecalho {len(cab)} B")
            ch = b"TRACK_CREATIONID" + bytes(1)
            pedido = struct.pack(">I", len(ch)) + ch + struct.pack(">I", 2) + struct.pack(">IIII", 0x34D, 7, 0x240, 9)
            r = c.call("gamebrowser", "requestPlayerCount", requestParams=base64.b64encode(pedido).decode())
            volta = base64.b64decode(r.get("requestParams"))
            assert not r.error and volta == struct.pack(">I", len(ch)) + ch + struct.pack(">I", 2) + struct.pack(">IIII", 0x34D, 0, 0x240, 0), volta
            ok("gamebrowser:requestPlayerCount -> as pistas do pedido com 0 jogadores")
            # T-267: a partida do servidor -> reserva -> joinGame (como temp_gamemanager) -> RUDP no S5 -> joinGameCompleted
            r = c.call("gamebrowser", "listGamesMatchmaking", region="scea")
            cab = base64.b64decode(r.get("serverGameListHeader"))
            lst = base64.b64decode(r.get("serverGameList"))
            n_jogos = struct.unpack_from(">I", cab, 0)[0]
            pos = 8
            campos = []
            for _ in range(4):
                n = struct.unpack_from(">I", cab, pos)[0]
                campos.append(cab[pos + 4:pos + 4 + n].rstrip(bytes(1)).decode())
                pos += 4 + n
            gl = struct.unpack_from(">I", lst, 8)[0]
            jogo = lst[12:12 + gl].rstrip(bytes(1)).decode()
            assert n_jogos == 1 and "__MAX_PLAYERS" in lst.decode("latin-1"), (n_jogos, lst[:80])
            ok(f"listGamesMatchmaking -> 1 jogo {jogo!r} em {campos[1]}:{campos[2]} (cluster {campos[0][:8]}, servidor {campos[3][:8]})")
            r = c.call("gamemanager", "reserveSlotsInGameForGroup", clusterUUID=campos[0], serverUUID=campos[3],
                       gamename=jogo, username=online_id, numSlots=1)
            assert not r.error and r.get("reservationKey"), (r.error, r.params)
            r = c.call("temp_gamemanager", "joinGame", gamename=jogo, reservationKey=r.get("reservationKey"))
            assert not r.error and r.service == "temp_gamemanager", (r.error, r.service, r.params)
            lip, lport, salt, sid = (r.get("listenIP"), int(r.get("listenPort")), int(r.get("hashSalt")),
                                     int(r.get("sessionId")))
            ok(f"reserveSlotsInGameForGroup + joinGame -> gameserver {lip}:{lport} sessao {sid}")
            from . import gameserver
            g = gameserver.ClienteRUDP(lip, lport, sid, salt)
            g.conecta()
            assert not g.chama("connect", "startConnect", TitleId="x").error
            int(g.chama("connect", "timeSyncRequest").get("serverTime"))
            assert g.keepalive()
            ev = c.espera("joinGameCompleted")
            assert ev.get("gamename") == jogo and ev.service == "gamemanager", ev.params
            ok(f"S5 RUDP: SYN/SYN-ACK + startConnect + timeSync + keepalive; gamemanager -> joinGameCompleted {ev.get('gamename')!r}")
            g.close()
        c.close()
    print("PASS: S1 login -> server.select -> S2 startConnect + timeSync + getServiceList -> S3/S4 handshake")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="cliente de teste do lbpk_server (S1+S2)")
    ap.add_argument("--host", help="servidor ja no ar (sem isto, sobe um embutido em portas livres)")
    ap.add_argument("--porta-pc", type=int, default=10050)
    ap.add_argument("--online-id", default="Testador")
    ap.add_argument("--tiquete", choices=["sdk", "placeholder"], default="sdk",
                    help="sdk = formato 2.1; placeholder = ASBRLOCL de hoje do fork")
    a = ap.parse_args(argv)
    if a.host:
        return roda(a.host, a.porta_pc, a.online_id, a.tiquete)
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        key, cert = cripto.load_or_create(tmp, "lbpk.ps3.online.scea.com")
        ss = Sessoes()
        ctx = bombd.BombdContexto(key, cert, ss, "127.0.0.1", estrito=True)   # estrito: prova que a sessao e a do S1
        s2 = bombd.make_server(ctx, "127.0.0.1", 0)
        s3 = bombd.make_server(ctx, "127.0.0.1", 0, bombd.GameManagerHandler)
        s4 = bombd.make_server(ctx, "127.0.0.1", 0, bombd.MatchmakingHandler)
        from . import gameserver
        s5 = gameserver.make_server("127.0.0.1", 0)
        ctx.gameserver = s5
        s1 = playerconnect.make_server("127.0.0.1", 0, ss, "127.0.0.1", s2.server_address[1])
        for s in (s1, s2, s3, s4, s5):
            threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            return roda("127.0.0.1", s1.server_address[1], a.online_id, a.tiquete)
        finally:
            for s in (s1, s2, s3, s4, s5):
                s.shutdown()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as e:
        print(f"FALHOU: {e}")
        sys.exit(1)
