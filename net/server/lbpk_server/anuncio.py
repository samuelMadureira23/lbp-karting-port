"""Anuncio da sala (T-522): o launcher do amigo acha a partida deste PC sem digitar IP.

Quem procura manda um pacote de busca por broadcast na UDP 10660; este servidor responde so a quem perguntou. Nada sai
daqui sem pergunta. A porta e as marcas sao so do Karting: o LBP e o All-Stars procuram salas na UDP 4660 com outro
formato, entao os dois jogos podem ficar abertos no mesmo PC e as listas nao se misturam.

- So no Radmin (Dono, 28/12) ou em 127.x (teste). Escuta so no IP do servidor, nunca em 0.0.0.0. Nao cria regra de firewall.
- Busca:    b"LBPK?SALA1" + 8 bytes sorteados por quem procura.
- Resposta: b"LBPK!SALA1" + os mesmos 8 bytes + JSON de uma linha (ate 512 bytes no total).
- `estado`: "menu" (ninguem entrou na sala ainda), "aberta" ou "corrida" (ja largou: a sala nao aceita gente).
- `modo`: "pod" (os amigos se juntam no pod do anfitriao, T-529) ou "quick" (Quick Play; e o de quem nao manda o campo).
"""
from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import threading
import time

from . import versao

PORTA = 10660
BUSCA, RESPOSTA = b"LBPK?SALA1", b"LBPK!SALA1"
TAM_SORTEIO = 8
TAM_MAXIMO = 512
JOGADORES_MAXIMO = 8
JOGADORES_POD = 4                 # os lugares do pod (POD_Player01..04_Placer)
MODOS = ("quick", "pod")
ESTADOS = ("menu", "aberta", "corrida")
INTERVALO_S = 0.2                 # no maximo uma resposta por IP neste tempo
_REDES = tuple(ipaddress.ip_network(r) for r in ("26.0.0.0/8", "127.0.0.0/8"))
_ID = re.compile(r"[0-9a-f]{16}")
log = logging.getLogger("lbpk_server.anuncio")


def da_rede(ip: str) -> bool:
    """Radmin ou este PC."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.version == 4 and any(a in r for r in _REDES)


def monta_resposta(sorteio: bytes, sala: dict) -> bytes:
    return RESPOSTA + sorteio + json.dumps(sala, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def limpa_modo(m) -> str:
    return m if m in MODOS else "quick"


def le_resposta(pkt: bytes, sorteio: bytes) -> dict | None:
    """A sala que veio da rede, com cada campo conferido; None se nao for resposta a esta busca."""
    n = len(RESPOSTA)
    if len(pkt) > TAM_MAXIMO or pkt[:n] != RESPOSTA or pkt[n:n + TAM_SORTEIO] != sorteio:
        return None
    try:
        d = json.loads(pkt[n + TAM_SORTEIO:].decode("ascii"))
        quantos, maximo = int(d["jogadores"]), int(d["maximo"])
        sala = {"id": str(d["id"]), "nome": versao.nick(d["nome"]), "jogadores": quantos, "maximo": maximo,
                "versao": versao.limpa(d.get("versao")), "rede": versao.inteiro(d.get("rede")), "estado": d["estado"],
                "modo": limpa_modo(d.get("modo"))}
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        return None
    ok = _ID.fullmatch(sala["id"]) and sala["nome"] and 1 <= maximo <= JOGADORES_MAXIMO and 0 <= quantos <= maximo
    return sala if ok and sala["estado"] in ESTADOS else None


def lotacao(simserver, trava, modo: str = "quick") -> tuple[int, str]:
    """(jogadores na sala, estado) da partida que o Quick Play mostra ou, na sala de pod, do pod: fora dele o grupo esta correndo."""
    if modo == "pod":
        with trava:
            salas = [(len(s.membros), s.tipo) for s in simserver.salas.values() if s.membros]
        no_pod = [n for n, tipo in salas if tipo == "pod"]
        if no_pod:
            return min(max(no_pod), JOGADORES_POD), "aberta"
        return (min(max(n for n, _ in salas), JOGADORES_POD), "corrida") if salas else (0, "menu")
    with trava:
        salas = [(len(s.membros), simserver.aberta(nome)) for nome, s in simserver.salas.items() if s.membros]
    if not salas:
        return 0, "menu"
    abertas = [n for n, aberta in salas if aberta]
    n = max(abertas) if abertas else max(n for n, _ in salas)
    return min(n, JOGADORES_MAXIMO), "aberta" if abertas else "corrida"


class Anuncio:
    """Responde as buscas em segundo plano. `lota()` devolve (jogadores, estado)."""

    def __init__(self, ip: str, nome: str, lota, porta: int = PORTA, port: dict | None = None,
                 modo: str = "quick"):
        if not da_rede(ip):
            raise ValueError(f"a sala so e anunciada no Radmin ou neste PC, nao em {ip}")
        if not versao.nick(nome):
            raise ValueError("apelido do anfitriao invalido")
        self.ip, self.nome, self.lota, self.porta = ip, nome, lota, porta
        self.port = port or versao.do_port()
        self.modo = limpa_modo(modo)
        self.id = secrets.token_hex(8)
        self._vistos: dict[str, float] = {}
        self._fim = threading.Event()
        self._s: socket.socket | None = None
        self._t: threading.Thread | None = None

    def inicia(self) -> "Anuncio":
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            s.bind((self.ip, self.porta))
        except OSError:
            s.close()
            raise
        s.settimeout(0.5)
        self.porta = s.getsockname()[1]
        self._s = s
        self._t = threading.Thread(target=self._roda, name="anuncio-sala", daemon=True)
        self._t.start()
        log.info("sala de %s anunciada em %s, UDP %d", self.nome, self.ip, self.porta)
        return self

    def sala(self) -> dict:
        jogadores, estado = self.lota()
        return {"id": self.id, "nome": self.nome, "jogadores": jogadores,
                "maximo": JOGADORES_POD if self.modo == "pod" else JOGADORES_MAXIMO,
                "versao": self.port["versao"], "rede": self.port["rede"], "estado": estado, "modo": self.modo}

    def _pode(self, ip: str) -> bool:
        agora = time.monotonic()
        if not da_rede(ip) or agora - self._vistos.get(ip, -INTERVALO_S) < INTERVALO_S:
            return False
        if ip not in self._vistos:
            if len(self._vistos) >= 256:
                self._vistos.clear()
            log.info("%s procurou salas", ip)
        self._vistos[ip] = agora
        return True

    def _roda(self) -> None:
        while not self._fim.is_set():
            try:
                pkt, quem = self._s.recvfrom(64)
            except socket.timeout:
                continue
            except OSError:               # 10054: a resposta anterior achou a porta fechada; 10040: pacote grande demais
                self._fim.wait(0.01)
                continue
            if len(pkt) != len(BUSCA) + TAM_SORTEIO or not pkt.startswith(BUSCA) or not self._pode(quem[0]):
                continue
            try:
                self._s.sendto(monta_resposta(pkt[len(BUSCA):], self.sala()), quem)
            except OSError as e:
                log.warning("resposta a %s falhou: %s", quem[0], e)
            except Exception:             # noqa: BLE001 - o anuncio nao pode derrubar a partida
                log.exception("anuncio da sala")

    def para(self) -> None:
        self._fim.set()
        if self._s:
            self._s.close()
        if self._t:
            self._t.join(2)


def sala_do_ambiente() -> dict:
    """A sala que o launcher deste PC abriu (LBPK_SALA_NOME, LBPK_SALA_MODO); {} = nenhuma."""
    nome = versao.nick(os.environ.get("LBPK_SALA_NOME", "").strip())
    return {"nome": nome, "modo": limpa_modo(os.environ.get("LBPK_SALA_MODO"))} if nome else {}


def do_ambiente(ip: str, simserver, trava) -> Anuncio | None:
    """Liga o anuncio se o launcher abriu a sala pelo botao ONLINE (LBPK_SALA_NOME). A partida segue sem ele se falhar."""
    nome = os.environ.get("LBPK_SALA_NOME", "").strip()
    if not nome:
        return None
    modo = limpa_modo(os.environ.get("LBPK_SALA_MODO"))
    try:
        return Anuncio(ip, nome, lambda: lotacao(simserver, trava, modo), modo=modo).inicia()
    except (OSError, ValueError) as e:
        log.warning("a sala nao aparece na busca dos amigos (%s); eles ainda entram pelo IP %s", e, ip)
        return None
