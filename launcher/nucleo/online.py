"""Online pelo Launcher (T-411; 30/10: "tem 2000 .bat, tinha que ser tudo pelo launcher normal").

Todos os PCs usam o mesmo botao 'Jogar online', sem papel de host/joiner: no jogo, F3 -> Criar sala ou Procurar salas.
Abre o 1.12 + DLC (o que o launcher ja escolhe em core.play_command) com as mesmas variaveis do
'ONLINE 1/2 *.bat' do TESTE3/3b (T-392). O log vai para user\\logs\\online.log (stdout + stderr).
Sem o botao de firewall (branch claude-cpu60/t392-fw, espera aprovacao).
"""
import ipaddress
import socket

import core

LOG_NAME = "online.log"
TAG = "launcher-online"                    # pasta do cache: user\cache\launcher-online (limpa a cada partida)
# as do 'ONLINE 1/2 *.bat' do TESTE3/3b que nao saem das opcoes do launcher (video/audio/controle/idioma saem do ini)
# T-1264 M1: sem PS3_NET_TRACE/PS3_NET_DUMP por padrao (o rastro guardava IP:porta dos pares e o conteudo dos pacotes
# no online.log). Quem precisa do rastro liga "Log de diagnostico do online" no Avancado (core.NET_DIAG_ENV, T-742).
ENV = {"PS3_NET_ONLINE": "1", "PORT_LAN_LOG": "1",
       "RSX_TEX_SLOTS": "512"}          # 512: o HUD inteiro na 2a fase do KZ4P (o runtime usa 256 sem a chave)
# chaves no port_settings.ini (o F3 do jogo so grava [online] nick). Os IPs ficam no 'Avancado (so se a sala nao
# aparecer)', vazios por padrao: vazio = o jogo procura a sala sozinho em todos os adaptadores (coordenador 30/10)
KEYS = (("online", "nick"), ("online", "amigo_ip"), ("online", "meu_ip"))
SALAS_KEY = ("online", "servidor_salas")    # T-621: host:porta do servidor de salas (vazio = salas da rede)
ADV_KEYS = KEYS[1:] + (SALAS_KEY,)
# T-702 (coordenador #10635): com apelido e Taxa 120 na pagina Online e nas notas da v0.4.6. Prova: pares 60x120 no
# loopback (work/runs/claude-online120/desenho.md): mesmo relogio e lutadores, mas camera/poses/chefe do cenario diferem.
TAXA_AVISO = ("No online, os dois jogadores devem usar a mesma Taxa: misturado funciona, mas câmera, poses e o chefe "
              "do cenário podem diferir.")


def local_ipv4s():
    """IPv4 dos adaptadores deste PC (o da VPN de jogos aparece aqui quando ela esta ligada)."""
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return []
    return sorted({i[4][0] for i in infos})


def default_route_ip():
    """IPv4 de saida padrao (UDP connect: nao manda nenhum pacote). '' sem rede."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))     # TEST-NET-1: so escolhe a rota
            return s.getsockname()[0]
    except OSError:
        return ""


def pick_my_ip(addrs, route=""):
    """O IP para o online: o da VPN de jogos (faixa 26.x) primeiro; sem ele, o IPv4 da LAN (o da rota padrao, se for de LAN;
    senao um 192.168.x que nao termine em .1, que costuma ser adaptador virtual do VMware/Hyper-V). '' se nada servir."""
    ok = [a for a in addrs if core.valid_lan_ip(a)]
    vpn = [a for a in ok if a.startswith("26.")]
    if vpn:
        return vpn[0]
    lan = [a for a in ok if ipaddress.ip_address(a).is_private and not a.startswith(("127.", "169.254."))]
    if route in lan:
        return route
    real = [a for a in lan if a.startswith("192.168.") and not a.endswith(".1")]
    return (real or lan or [""])[0]


def detect_my_ip():
    return pick_my_ip(local_ipv4s(), default_route_ip())


def servidor_salas_ok(txt):
    """T-1259 (T-1015 S9): a mesma regra do jogo (salas.cpp servidor_ok). Vazio = sem servidor (ok). Sem esquema = https;
    http:// so em 127.0.0.1/localhost/[::1] (teste na maquina); sem usuario, ?, # ou espacos; ate 150 letras."""
    u = (txt or "").strip()
    if not u:
        return True
    if len(u) > 150 or any(c in u for c in "?#@\\") or any(ord(c) <= 0x20 or ord(c) >= 0x7F for c in u):
        return False
    if "://" not in u:
        u = "https://" + u
    if u.startswith("https://"):
        http = False
    elif u.startswith("http://"):
        http = True
    else:
        return False
    hostporta = u.split("://", 1)[1].split("/", 1)[0]
    if hostporta.startswith("["):
        host = hostporta[:hostporta.find("]") + 1]
    else:
        host = hostporta.split(":", 1)[0]
    if not host:
        return False
    return not http or host in ("127.0.0.1", "localhost", "[::1]")


def problems(nick, meu_ip="", amigo_ip="", servidor=""):
    """Textos (em pt, passam pelo i18n.t) do que impede o 'Jogar online'; [] = pode abrir. Os IPs sao opcionais."""
    meu_ip, amigo_ip = (meu_ip or "").strip(), (amigo_ip or "").strip()
    out = []
    if not servidor_salas_ok(servidor):
        out.append("Servidor de salas inválido: use https:// (http:// só em 127.0.0.1 ou localhost).")
    if not core.valid_nick((nick or "").strip()):
        out.append("Apelido inválido: 3 a 16 letras, números, - ou _, começando por letra.")
    if meu_ip and not core.valid_lan_ip(meu_ip):
        out.append("Meu IP inválido (o seu na rede local ou na VPN de jogos).")
    if amigo_ip and not core.valid_lan_ip(amigo_ip):
        out.append("IP do amigo inválido (o dele na rede local ou na VPN de jogos).")
    elif amigo_ip and amigo_ip == meu_ip:
        out.append("O IP do amigo é igual ao seu: use o IP do OUTRO PC.")
    return out


def default_nick():
    """T-530: o nome de usuario do Windows como apelido, se servir (3 a 16 letras/numeros/-/_, comecando por letra). '."""
    import os
    u = (os.environ.get("USERNAME") or "").strip().replace(" ", "")
    return u[:16] if core.valid_nick(u[:16]) else ""


def env(nick, meu_ip="", amigo_ip="", auto=""):
    """Variaveis do online (as do .bat do TESTE3/3b). IP vazio = a variavel nao vai (o jogo procura sozinho).
    auto (T-530, sem F3): "host" = o jogo cria a sala sozinho; "join:<ip>" = entra na sala desse IP; "" = F3 no jogo.
    ValueError se algum campo estiver errado."""
    bad = problems(nick, meu_ip, amigo_ip)
    if bad:
        raise ValueError(bad[0])
    out = dict(ENV)
    out["PS3_NP_ONLINE_ID"] = nick.strip()
    # vazio = "" = core.launch_game TIRA a variavel (nao herda um PS3_NET_LAN_* do processo pai; codex #7951)
    out["PS3_NET_LAN_IP"] = (meu_ip or "").strip()
    out["PS3_NET_LAN_PEERS"] = (amigo_ip or "").strip()
    if auto:
        out["PORT_ONLINE_AUTO"] = auto
    return out
