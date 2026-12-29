"""Checa se este PC esta pronto para HOSPEDAR o online do LBP Karting (T-267 O-5b; guia docs/COMO_JOGAR_ONLINE_RADMIN.md).

Rode com o Python que o jogo vai usar (o mesmo do PATH):  python kit\\checar_online.py
Confere, sem mudar nada:
  1. Python 3.10+ e o pythonw.exe ao lado (o jogo sobe o servidor sem janela com ele);
  2. o servidor e o DNS do port na pasta (net\\server\\lbpk_server e tools\\online_dns_local.py);
  3. o IP 26.x do Radmin VPN neste PC;
  4. as portas livres nesse IP: TCP 10050/10501/10505/10510, UDP 50002, 50003, 53 e 10660 (ninguem mais hospedando);
  5. o port_settings.ini: [online] hospedar=sim e nick.
Sai 0 se tudo pronto, 1 se falta algo (cada falta diz o que fazer). --so-arquivos = so 1 e 2 (teste do pacote).
"""
from __future__ import annotations

import argparse
import configparser
import json
import os
import shutil
import socket
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
TCP = (10050, 10501, 10505, 10510)
UDP = (50002, 50003, 53, 10660)      # 50003: o pod dos amigos (T-529); 10660: o anuncio da sala (T-522)
faltas: list[str] = []


def linha(ok: bool, txt: str, conserto: str = "") -> None:
    print(("  [ok]    " if ok else "  [FALTA] ") + txt)
    if not ok:
        faltas.append(txt)
        if conserto:
            print("          -> " + conserto)


def ip_radmin() -> str:
    try:
        nomes = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return ""
    return next((a[4][0] for a in nomes if a[4][0].startswith("26.")), "")


def porta_livre(ip: str, porta: int, tipo: int) -> bool:
    s = socket.socket(socket.AF_INET, tipo)
    try:
        s.bind((ip, porta))
        return True
    except OSError:
        return False
    finally:
        s.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--so-arquivos", action="store_true", help="so Python e arquivos (sem rede nem ini)")
    ap.add_argument("--ini", default=os.environ.get("PORT_SETTINGS_INI") or str(RAIZ / "port_settings.ini"))
    a = ap.parse_args(argv)
    try:
        versao = json.loads((RAIZ / "launcher" / "release.json").read_text("utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        versao = "desconhecida"
    print("Online do LBP Karting: este PC pode hospedar?")
    print(f"Versao do port neste PC: {versao} (o amigo deve usar a mesma)\n")

    v = sys.version_info
    linha(v >= (3, 10), f"Python {v.major}.{v.minor} ({sys.executable})", "instale o Python 3.11+ de python.org")
    pyw = Path(sys.executable).with_name("pythonw.exe")
    no_path = shutil.which("pythonw") or shutil.which("python")
    linha(bool(no_path), f"Python no PATH ({no_path or 'nao achado'})",
          "reinstale o Python marcando 'Add python.exe to PATH' (o jogo procura o Python pelo PATH)")
    if os.name == "nt":
        linha(pyw.is_file(), f"pythonw.exe ao lado ({pyw})", "o jogo usa python.exe sem janela se faltar; reinstale")
    srv = RAIZ / "net" / "server" / "lbpk_server" / "servidor_karting.py"
    dns = RAIZ / "tools" / "online_dns_local.py"
    linha(srv.is_file(), f"servidor do port ({srv.relative_to(RAIZ)})", "o pacote esta incompleto: baixe o kit de novo")
    linha(dns.is_file(), f"DNS do port ({dns.relative_to(RAIZ)})", "o pacote esta incompleto: baixe o kit de novo")
    if not a.so_arquivos:
        ip = ip_radmin()
        linha(bool(ip), f"IP do Radmin VPN neste PC: {ip or 'nenhum 26.x'}",
              "abra o Radmin VPN e entre (ou crie) a rede; sem ele o servidor so serve este PC (127.0.0.1)")
        if ip:
            ocupadas = [f"TCP {p}" for p in TCP if not porta_livre(ip, p, socket.SOCK_STREAM)]
            ocupadas += [f"UDP {p}" for p in UDP if not porta_livre(ip, p, socket.SOCK_DGRAM)]
            linha(not ocupadas, "portas livres em %s (%s)" % (ip, ", ".join(ocupadas) or "TCP 10050/10501/10505/10510, "
                                                              "UDP 50002, 50003, 53 e 10660"),
                  "outro servidor ja esta aberto (outro jogo com Hospedar=Sim?): feche-o antes")
            print(f"\n  No launcher: ONLINE > Criar sala. A sala aparece sozinha para os amigos; se nao aparecer, o IP e {ip}.")
        cfg = configparser.ConfigParser(strict=False)
        lido = bool(cfg.read(a.ini, encoding="utf-8"))
        hosp = cfg.get("online", "hospedar", fallback="").strip().lower() if lido else ""
        nick = cfg.get("online", "nick", fallback="").strip() if lido else ""
        # T-522: o Criar sala do launcher preenche os dois; aqui so informa
        print(f"  {Path(a.ini).name}: [online] hospedar={hosp or '(vazio)'}, nick={nick or '(vazio)'} (o Criar sala preenche os dois)")
        print("\n  Firewall: na primeira vez o Windows pergunta pelo Python; marque REDES PUBLICAS (o Radmin e publica).")
    print("\nRESULT:", "PRONTO" if not faltas else f"FALTA {len(faltas)} item(ns)")
    return 0 if not faltas else 1


if __name__ == "__main__":
    sys.exit(main())
