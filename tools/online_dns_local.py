"""DNS minimo do online local (T-216, docs/ONLINE_MAPA.md §2.5): o jogo tem cliente DNS proprio e manda consultas A por
UDP 53 ao PS3_NET_DNS (ex.: lbpk.telemetry.online.scea.com). Este responder so escuta em 127.0.0.1 (ou no IP dado), NUNCA
encaminha nada para fora: dominio da lista -> o IP do servidor; qualquer outro nome -> NXDOMAIN.

Uso: python -I tools/online_dns_local.py --ip 127.0.0.1 [--escutar 127.0.0.1] [--log arq] [--segundos N]
     [--dominios scea.com,playstation.net,playstation.com,sony.com,sonyentertainmentnetwork.com] [--rede-radmin]

O-5(b) (LAN pelo Radmin VPN, decisao do Dono 14/11): --rede-radmin libera a faixa 26.0.0.0/8 e so ela. No PC do amigo:
--escutar 127.0.0.2 --ip <IP Radmin do PC do servidor> --rede-radmin (o jogo dele pergunta ao DNS local e recebe o IP do
Dono). Para --escutar num 26.x o IP tem de estar num adaptador "Radmin" desta maquina. 0.0.0.0 e outras faixas publicas
continuam recusados.
"""
import argparse, ipaddress, os, socket, struct, subprocess, time

RADMIN_REDE = ipaddress.ip_network("26.0.0.0/8")


def interface_de(ip):
    """Nome do adaptador do Windows que tem este IP ('' se nenhum ou fora do Windows)."""
    if os.name != "nt":
        return ""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "(Get-NetIPAddress -IPAddress '%s' -ErrorAction Stop).InterfaceAlias" % ipaddress.ip_address(ip)],
                           capture_output=True, text=True, timeout=20, creationflags=0x08000000)   # CREATE_NO_WINDOW
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def ip_ok(ip, radmin, local):
    """loopback ou LAN privada; 26.x so com --rede-radmin (e, se local=True, num adaptador Radmin desta maquina)."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if a.is_unspecified:
        return False
    if a in RADMIN_REDE:
        return radmin and (not local or "radmin" in interface_de(ip).lower())
    return a.is_loopback or a.is_private


def nome_da_consulta(pkt, i=12):
    partes = []
    while i < len(pkt):
        n = pkt[i]
        if n == 0:
            return ".".join(partes), i + 1
        if n & 0xC0:   # ponteiro: nao aparece em consulta normal
            return ".".join(partes), i + 2
        partes.append(pkt[i + 1:i + 1 + n].decode("latin1"))
        i += 1 + n
    return ".".join(partes), i


def resposta(pkt, ip, dominios):
    if len(pkt) < 12:
        return None, "", False
    tid, flags, qd = struct.unpack(">HHH", pkt[:6])
    if qd < 1:
        return None, "", False
    nome, fim = nome_da_consulta(pkt)
    if fim + 4 > len(pkt):
        return None, nome, False
    qtype, qclass = struct.unpack(">HH", pkt[fim:fim + 4])
    pergunta = pkt[12:fim + 4]
    nosso = any(nome.lower() == d or nome.lower().endswith("." + d) for d in dominios)
    rd = flags & 0x0100
    if nosso and qtype == 1 and qclass == 1:
        cab = struct.pack(">HHHHHH", tid, 0x8400 | rd | 0x0080, 1, 1, 0, 0)
        rr = b"\xc0\x0c" + struct.pack(">HHIH", 1, 1, 60, 4) + socket.inet_aton(ip)
        return cab + pergunta + rr, nome, True
    rcode = 0 if nosso else 3          # nosso mas nao-A: resposta vazia; resto: NXDOMAIN
    cab = struct.pack(">HHHHHH", tid, 0x8400 | rd | 0x0080 | rcode, 1, 0, 0, 0)
    return cab + pergunta, nome, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ip", default="127.0.0.1", help="IP devolvido para os dominios da lista")
    ap.add_argument("--escutar", default="127.0.0.1")
    ap.add_argument("--porta", type=int, default=53)
    ap.add_argument("--dominios", default="scea.com,playstation.net,playstation.com,sony.com,sonyentertainmentnetwork.com")
    ap.add_argument("--log", default=None)
    ap.add_argument("--segundos", type=int, default=0, help="0 = ate ser morto")
    ap.add_argument("--rede-radmin", action="store_true", help="libera a faixa 26.x do Radmin VPN (so ela)")
    a = ap.parse_args()
    if not ip_ok(a.escutar, a.rede_radmin, local=True):
        raise SystemExit("--escutar %s recusado: so loopback, LAN privada ou (com --rede-radmin) o IP 26.x de um adaptador "
                         "Radmin desta maquina" % a.escutar)
    if not ip_ok(a.ip, a.rede_radmin, local=False):
        raise SystemExit("--ip %s recusado: so loopback, LAN privada ou (com --rede-radmin) 26.x" % a.ip)
    dominios = [d.strip().lower() for d in a.dominios.split(",") if d.strip()]
    log = open(a.log, "a", encoding="utf-8", buffering=1) if a.log else None
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((a.escutar, a.porta))
    s.settimeout(0.5)
    fim = time.time() + a.segundos if a.segundos else None
    if log:
        log.write("%s DNS local em %s:%d -> %s para %s\n" % (time.strftime("%H:%M:%S"), a.escutar, a.porta, a.ip, dominios))
    while fim is None or time.time() < fim:
        try:
            pkt, par = s.recvfrom(2048)
        except socket.timeout:
            continue
        except OSError:
            continue
        r, nome, ok = resposta(pkt, a.ip, dominios)
        if r:
            s.sendto(r, par)
        if log:
            log.write("%s %s:%d A? %s -> %s\n" % (time.strftime("%H:%M:%S"), par[0], par[1], nome,
                                                 a.ip if ok else ("NXDOMAIN/vazio" if r else "ignorado")))


if __name__ == "__main__":
    main()
