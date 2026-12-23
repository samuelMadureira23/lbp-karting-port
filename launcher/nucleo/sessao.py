"""T-966 (R6): a última partida fechou direito? O Jogar anota o começo (user/ultima_sessao.json) e o runtime deixa a prova do
fechamento normal (PS3_HDD1_CLEAN_MARK: a marca ou a linha '[close]' no log, T-846). Na próxima abertura o launcher olha e,
se o jogo caiu, oferece o Relatar problema UMA vez. Nada é enviado.

'crash'  = o log tem [CRASH] ou a placa de vídeo caiu (device removed)
'fechou' = não há prova de fechamento normal: travou, foi fechado à força, ou o PC desligou. Só com um exe que deixa a prova
           (senão não dá para saber e o launcher não pergunta nada).
"""
import json
import re
import time
from pathlib import Path

import core

RECORD = "ultima_sessao.json"
MARK = "jogo_fechou_ok.txt"             # marca própria quando o 'Guardar cache' está desligado (a do cache fica no hdd1)
TAIL = 512 << 10
_CRASH_RE = re.compile(r"^\[CRASH\] code=|\bdevice removed \(0x", re.M)
_CLOSE_RE = re.compile(r"^\[close\] |sys_process_exit\(code=0\)", re.M)


def _path(root):
    return Path(root) / "user" / RECORD


def mark_path(root):
    return Path(root) / "user" / MARK


def begin(root, log_name, mark, now=None):
    """Antes de abrir o jogo. mark = caminho da marca que o runtime vai gravar (None = este exe não deixa prova)."""
    if mark:
        try:
            Path(mark).unlink()
        except OSError:
            pass
    core.guard_real_user_write(_path(root))                       # T-921
    _path(root).parent.mkdir(parents=True, exist_ok=True)
    core.atomic_write(_path(root), json.dumps({"inicio": now or time.time(), "log": log_name, "marca": str(mark or ""),
                                               "avisado": False}))


def forget(root):
    """O jogo nem chegou a abrir: não há partida para contar."""
    try:
        _path(root).unlink()
    except OSError:
        pass


def _read(root):
    try:
        r = json.loads(_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return r if isinstance(r, dict) else None


def _tail(path):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - TAIL))
            return f.read().decode("utf-8", "replace").replace("\r\n", "\n")
    except OSError:
        return None


def last_problem(root, running=None):
    """None | 'crash' | 'fechou'. running() = o jogo está aberto agora (então a partida não acabou)."""
    r = _read(root)
    if not r or r.get("avisado"):
        return None
    if running is not None and running():
        return None
    name = Path(str(r.get("log") or "")).name                    # só o nome: nunca sai de user/logs
    tail = _tail(core.logs_dir(root) / name) if name else None
    if tail is None:
        return None
    if _CRASH_RE.search(tail):
        return "crash"
    mark = r.get("marca")
    if not mark or Path(mark).is_file() or _CLOSE_RE.search(tail):
        return None
    return "fechou"


def told(root):
    """Já perguntou por esta partida: não pergunta de novo."""
    r = _read(root)
    if r:
        r["avisado"] = True
        try:
            core.atomic_write(_path(root), json.dumps(r))
        except OSError:
            forget(root)                                     # não deu para anotar: apaga, para não perguntar toda vez
