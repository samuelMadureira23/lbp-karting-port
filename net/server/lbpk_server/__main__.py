"""Servidor online LOCAL do LBP Karting: `python -m lbpk_server` (de net/server) ou `python servidor_karting.py`.

Sobe:
- S1 PlayerConnect HTTP (porta 10050);
- S2 diretorio bombd TCP+SSL3 (porta 10501);
- S3 gamemanager (10505) e S4 matchmaking (10510), bombd TCP+SSL3: handshake + metodos aprendidos no O-4 (T-234);
- S5 gameserver (UDP 50002): o RUDP da partida (gameserver.py, T-267);
- com LBPK_SALA_NOME no ambiente, o anuncio da sala (UDP 10660; anuncio.py, T-522).

Escuta so em 127.0.0.1 por padrao. `--escutar` aceita um IP da rede local, mas nunca 0.0.0.0 sem
`--rede-local-confirmada`. Nada aqui fala com a internet.
"""
from __future__ import annotations

import argparse
import ipaddress
import logging
import os
import subprocess
import sys
import threading

from . import anuncio, bombd, cripto, gameserver, playerconnect, simserver
from .sessoes import Sessoes

AQUI = os.path.dirname(os.path.abspath(__file__))
DADOS_PADRAO = os.path.join(AQUI, "dados")   # chave e certificado gerados (fora do git: .gitignore)


RADMIN_REDE = ipaddress.ip_network("26.0.0.0/8")   # faixa que o Radmin VPN da aos adaptadores


def interface_de(ip: str) -> str:
    """Nome do adaptador do Windows que tem este IP ('' se nenhum ou fora do Windows)."""
    if os.name != "nt":
        return ""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            f"(Get-NetIPAddress -IPAddress '{ipaddress.ip_address(ip)}' -ErrorAction Stop).InterfaceAlias"],
                           capture_output=True, text=True, timeout=20, creationflags=0x08000000)   # CREATE_NO_WINDOW
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def _ip_permitido(ip: str, confirmado: bool, radmin: bool = False) -> bool:
    """Padrao: loopback ou rede privada. 0.0.0.0 so com --rede-local-confirmada. A faixa 26.0.0.0/8 (publica no
    papel) so com --rede-radmin E com o IP num adaptador do Radmin desta maquina (decisao do Dono, 14/11)."""
    a = ipaddress.ip_address(ip)
    if a.is_loopback:
        return True
    if a.is_unspecified:
        return confirmado
    if a in RADMIN_REDE:
        return radmin and "radmin" in interface_de(ip).lower()
    return a.is_private


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="lbpk_server", description=__doc__.splitlines()[0])
    ap.add_argument("--escutar", default="127.0.0.1", help="IP onde escutar (padrao 127.0.0.1; so loopback/LAN)")
    ap.add_argument("--anunciar", default=None, help="IP que o jogo deve usar para o bombd (padrao = --escutar)")
    ap.add_argument("--porta-pc", type=int, default=10050, help="PlayerConnect HTTP (padrao 10050)")
    ap.add_argument("--porta-dir", type=int, default=10501, help="diretorio bombd SSL3 (padrao 10501)")
    ap.add_argument("--dados", default=DADOS_PADRAO, help="pasta da chave/certificado do bombd")
    ap.add_argument("--porta-gm", type=int, default=10505, help="gamemanager bombd SSL3 (padrao 10505; T-234)")
    ap.add_argument("--porta-mm", type=int, default=10510, help="matchmaking bombd SSL3 (padrao 10510; T-234)")
    ap.add_argument("--porta-gs", type=int, default=50002, help="gameserver RUDP (UDP; padrao 50002; T-267)")
    ap.add_argument("--eula-aceita", action="store_true",
                    help="policy.view responde is_accepted=true (teste: o run por pad nao aceita a EULA; T-236)")
    ap.add_argument("--estrito", action="store_true", help="bombd exige sessao do PlayerConnect (padrao: leniente)")
    ap.add_argument("--rede-local-confirmada", action="store_true", help="permite --escutar 0.0.0.0")
    ap.add_argument("--rede-radmin", action="store_true",
                    help="permite --escutar num IP 26.x do adaptador Radmin VPN desta maquina (so essa faixa)")
    ap.add_argument("-v", "--verboso", action="store_true")
    a = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if a.verboso else logging.INFO,
                        format="%(asctime)s %(name)-13s %(message)s", datefmt="%H:%M:%S")
    if not _ip_permitido(a.escutar, a.rede_local_confirmada, a.rede_radmin):
        extra = ""
        if ipaddress.ip_address(a.escutar) in RADMIN_REDE:
            extra = (" (faixa do Radmin: precisa de --rede-radmin e do IP num adaptador Radmin desta maquina; "
                     f"adaptador achado: {interface_de(a.escutar) or 'nenhum'})")
        print(f"recusado: --escutar {a.escutar} nao e loopback nem rede local (servidor so local, AGENTS §6){extra}")
        return 2
    anunciar = a.anunciar or (a.escutar if a.escutar != "0.0.0.0" else "127.0.0.1")

    key, cert = cripto.load_or_create(a.dados, "lbpk.ps3.online.scea.com")
    sessoes = Sessoes(os.path.join(a.dados, "sessoes.json"))   # T-267 O-5c: login sobrevive ao reinicio
    ctx = bombd.BombdContexto(key, cert, sessoes, anunciar, estrito=a.estrito)
    s2 = bombd.make_server(ctx, a.escutar, a.porta_dir)
    s3 = bombd.make_server(ctx, a.escutar, a.porta_gm, bombd.GameManagerHandler)
    s4 = bombd.make_server(ctx, a.escutar, a.porta_mm, bombd.MatchmakingHandler)
    s1 = playerconnect.make_server(a.escutar, a.porta_pc, sessoes, bombd_host=anunciar, bombd_porta=a.porta_dir)
    s1.eula_aceita = a.eula_aceita
    s1.anuncia_para = ctx.anuncia_para
    s5 = gameserver.make_server(a.escutar, a.porta_gs)
    s5.ao_host = simserver.SimServer()   # T-267: o servidor e o anfitriao da sala (destino 0xFE/0xFFFE)
    s5.ao_host.inicia(s5)
    s5.ao_sair += [s5.ao_host.saiu, bombd.ouvinte_de_saida(ctx)]   # T-267 O-5b: saida/queda -> sala e partida
    ctx.passos = s1.passos         # T-537: ate onde cada amigo chegou, para o launcher
    s1.passos.pod_aberto = lambda: any(bombd.e_pod(j) for j in list((getattr(ctx, "partidas", None) or {}).values()))
    ctx.gameserver = s5            # o gamemanager registra sessionId/hashSalt aqui e manda listenIP/listenPort ao cliente
    servidores = (s1, s2, s3, s4, s5)

    for srv in servidores:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    sala = anuncio.do_ambiente(a.escutar, s5.ao_host, s5._trava)
    logging.getLogger("lbpk_server").info(
        "no ar: PlayerConnect http://%s:%d  |  bombd (SSL3) directory %d, gamemanager %d, matchmaking %d, gameserver UDP %d em %s  |  "
        "anuncia %s%s  |  Ctrl+C para sair", a.escutar, a.porta_pc, a.porta_dir, a.porta_gm, a.porta_mm, a.porta_gs, a.escutar,
        anunciar, "  |  EULA ja aceita" if a.eula_aceita else "")
    print("Para o jogo: PS3_NET_ONLINE=1 PS3_NP_LOCAL=1 "
          f"PS3_NET_HOSTS=lbpk.ps3.online.scea.com={anunciar};*.lbpk.ps3.online.scea.com={anunciar}", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        if sala:
            sala.para()
        for srv in servidores:
            srv.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
