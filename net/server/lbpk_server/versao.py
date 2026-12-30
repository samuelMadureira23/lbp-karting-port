"""Versao do port, para avisar quando dois jogadores usam versoes diferentes (T-467).

launcher/release.json traz "version" (a do pacote) e "rede": o numero do nosso protocolo de rede. "rede" so sobe quando
uma mudanca impede duas versoes de correr juntas; enquanto for igual, versao diferente e so um aviso.
"""
from __future__ import annotations

import json
import os
import re
import time

CAMINHO = "port/versao.json"      # GET no PlayerConnect (TCP 10050): so o launcher usa, o jogo nunca pede
AQUI = os.path.dirname(os.path.abspath(__file__))
RELEASE = os.path.normpath(os.path.join(AQUI, "..", "..", "..", "launcher", "release.json"))
_VERSAO = re.compile(r"[0-9A-Za-z.\-+]{1,32}")
_NICK = re.compile(r"[0-9A-Za-z_\-]{1,16}")


def do_port(arquivo: str = RELEASE) -> dict:
    """{'versao': '0.1.1-exp9', 'rede': 1}; versao '' e rede 0 = nao sei."""
    try:
        with open(arquivo, encoding="utf-8-sig") as f:
            d = json.load(f)
        return {"versao": limpa(d.get("version")), "rede": inteiro(d.get("rede"))}
    except (OSError, ValueError, AttributeError):
        return {"versao": "", "rede": 0}


def limpa(v) -> str:
    """Texto que veio da rede vai para o log e para a tela: so o formato de versao passa."""
    v = str(v or "")
    return v if _VERSAO.fullmatch(v) else ""


def nick(v) -> str:
    v = str(v or "")
    return v if _NICK.fullmatch(v) else ""


def inteiro(v) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return 0
    return n if 0 < n < 10000 else 0


class Passos:
    """T-537: ate onde cada amigo chegou, por IP, para o launcher dizer por que ele nao aparece: launcher (perguntou a versao), jogo (fez
    login), entrando (pediu um lugar no pod e ganhou), pod (a conexao da corrida completou). `pod_aberto` = o pod do anfitriao existe."""
    ORDEM = ("launcher", "jogo", "entrando", "pod")

    def __init__(self):
        self._d: dict[str, tuple[str, float, str]] = {}
        self.pod_aberto = lambda: False

    def marca(self, ip: str, passo: str, nome: str = "") -> None:
        velho = self._d.get(ip)
        if velho is None and len(self._d) >= 64:
            return
        nome = nome or (velho[2] if velho else "")
        if velho and (velho[0] == passo or passo == "launcher"):     # repetir nao zera o relogio, e o launcher pergunta o tempo todo
            self._d[ip] = (velho[0], velho[1], nome)
        else:
            self._d[ip] = (passo, time.monotonic(), nome)

    def de(self, ip: str) -> dict:
        p = self._d.get(ip)
        return {"passo": p[0], "ha": int(time.monotonic() - p[1])} if p else {}

    def nome(self, ip: str) -> str:
        return (self._d.get(ip) or ("", 0, ""))[2]

    def ips(self) -> list[str]:
        return list(self._d)


def compara(minha: dict, dele: dict) -> str:
    """'igual', 'diferente' (da para jogar), 'rede' (nao combinam) ou 'desconhecida' (um dos dois nao disse)."""
    if not minha.get("versao") or not dele.get("versao"):
        return "desconhecida"
    if minha.get("rede") and dele.get("rede") and minha["rede"] != dele["rede"]:
        return "rede"
    return "igual" if minha["versao"] == dele["versao"] else "diferente"


def texto(caso: str, quem: str, minha: str, dele: str) -> str:
    """A linha do log do servidor, em portugues e em ingles."""
    pt, en = {
        "igual": ("mesma versao do port ({d})", "same port version ({d})"),
        "diferente": ("versoes diferentes, da para jogar: {q} usa {d}, este PC usa {m}",
                      "different versions, you can still play: {q} has {d}, this PC has {m}"),
        "rede": ("versoes que NAO combinam: {q} usa {d}, este PC usa {m}; atualizem os dois",
                 "versions that do NOT work together: {q} has {d}, this PC has {m}; update both"),
        "desconhecida": ("{q} nao disse a versao do port (v0.1.1-exp9 ou mais antiga, ou aberto fora do launcher)",
                         "{q} did not say its port version (v0.1.1-exp9 or older, or not started from the launcher)"),
    }[caso]
    k = {"q": quem or "?", "m": minha or "?", "d": dele or "?"}
    return pt.format(**k) + " / " + en.format(**k)
