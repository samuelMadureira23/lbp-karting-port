"""Sessoes em memoria, compartilhadas entre o PlayerConnect (S1) e o bombd (S2).

O PlayerConnect cria a sessao no login; o bombd a procura pelo id que o jogo traz no startConnect
(PROTOCOLO.md §3.3). Com `arquivo` (o __main__ passa dados/sessoes.json), cada sessao criada vai ao disco e volta
quando o servidor reinicia (T-267 O-5c): quem hospeda fecha e reabre o jogo, e o amigo que ja tinha feito login segue
reconhecido (session.ping, SessionUUID/SessionKey do bombd) e com o mesmo player_id. Sessao parada ha mais de
`VALIDADE_S` (24 h) nao volta. Sem `arquivo`, tudo so em memoria (testes).
"""
from __future__ import annotations

import itertools
import json
import logging
import os
import secrets
import threading
import time
import uuid
from dataclasses import dataclass, field


@dataclass
class Sessao:
    session_id: str               # UUID em texto (o que o jogo carrega nas chamadas seguintes)
    player_id: int
    username: str
    plataforma: str = "PS3"
    jogo: str = "LBPK"
    ip: str = ""
    criada: float = field(default_factory=time.time)
    ultimo_ping: float = field(default_factory=time.time)
    eula_aceita: bool = False
    preferencias: dict = field(default_factory=dict)
    chave: int = 0                # int32 que o bombd anuncia como Key e o jogo devolve em SessionKey (PROTOCOLO.md §3.3)


VALIDADE_S = 24 * 3600
_CAMPOS = ("session_id", "player_id", "username", "plataforma", "jogo", "ip", "criada", "eula_aceita", "chave")
log = logging.getLogger("lbpk_server.sessoes")


class Sessoes:
    def __init__(self, arquivo: str | None = None):
        self._lock = threading.Lock()
        self._por_id: dict[str, Sessao] = {}
        self._players: dict[str, int] = {}
        self._arquivo = arquivo
        self._carrega()
        self._next_player = itertools.count(max(self._players.values(), default=0) + 1)

    def _carrega(self) -> None:
        if not self._arquivo or not os.path.isfile(self._arquivo):
            return
        try:
            with open(self._arquivo, encoding="utf-8") as f:
                d = json.load(f)
            agora = time.time()
            self._players = {str(k): int(v) for k, v in d.get("players", {}).items()}
            for x in d.get("sessoes", []):
                if agora - float(x.get("visto", x.get("criada", 0))) > VALIDADE_S:
                    continue
                s = Sessao(**{k: x[k] for k in _CAMPOS if k in x})
                self._por_id[s.session_id] = s
            log.info("sessoes: %d de volta do disco (%s), %d jogadores conhecidos",
                     len(self._por_id), self._arquivo, len(self._players))
        except (OSError, ValueError, TypeError, KeyError) as e:   # arquivo estragado: comeca do zero, sem cair
            log.warning("sessoes: %s ilegivel (%s); comecando sem sessoes", self._arquivo, e)
            self._por_id, self._players = {}, {}

    def _grava(self) -> None:
        """Chamado com a trava. Grava num temporario e troca (um servidor morto no meio nao estraga o arquivo)."""
        if not self._arquivo:
            return
        d = {"players": self._players,
             "sessoes": [dict({k: getattr(s, k) for k in _CAMPOS}, visto=s.ultimo_ping) for s in self._por_id.values()]}
        tmp = self._arquivo + ".tmp"
        try:
            os.makedirs(os.path.dirname(self._arquivo) or ".", exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f)
            os.replace(tmp, self._arquivo)
        except OSError as e:
            log.warning("sessoes: nao gravei %s (%s)", self._arquivo, e)

    def criar(self, username: str, ip: str = "", plataforma: str = "PS3", jogo: str = "LBPK") -> Sessao:
        with self._lock:
            pid = self._players.get(username.lower())
            if pid is None:
                pid = self._players[username.lower()] = next(self._next_player)
            s = Sessao(str(uuid.uuid4()), pid, username, plataforma, jogo, ip)
            s.chave = secrets.randbelow(0x7FFFFFFE) + 1
            self._por_id[s.session_id] = s
            agora = time.time()
            for sid in [k for k, v in self._por_id.items() if agora - v.ultimo_ping > VALIDADE_S]:
                del self._por_id[sid]    # sessoes velhas saem do arquivo
            self._grava()
            return s

    def achar(self, session_id: str) -> Sessao | None:
        with self._lock:
            s = self._por_id.get((session_id or "").strip().lower())
            if s:
                s.ultimo_ping = time.time()
            return s

    def por_nome(self, username: str, ip: str = "") -> Sessao | None:
        """A sessao mais nova deste jogador (e deste IP, se dado)."""
        with self._lock:
            s = [x for x in self._por_id.values() if x.username.lower() == username.lower() and (not ip or x.ip == ip)]
            return max(s, key=lambda x: x.criada, default=None)

    def por_chave(self, chave: int) -> Sessao | None:
        with self._lock:
            return next((s for s in self._por_id.values() if s.chave == chave), None)

    def todas(self) -> list[Sessao]:
        with self._lock:
            return list(self._por_id.values())

    def salva(self) -> None:
        """Depois de mudar um campo que vai ao disco (eula_aceita)."""
        with self._lock:
            self._grava()
