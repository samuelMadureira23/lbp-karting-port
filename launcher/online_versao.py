"""T-467: antes de entrar na partida de um amigo, confere se os dois usam a mesma versao do port.

A regra mora no servidor (net/server/lbpk_server/versao.py), que tambem anota quem entrou. Aqui ficam a pergunta por HTTP
ao PC de quem hospeda (so rede local ou Radmin, ate 2 s, sem proxy) e o texto para a tela. Nada aqui impede de jogar.
"""
import importlib.util
import json
import urllib.error
import urllib.parse
import urllib.request

import core

PORTA = 10050
LIMITE_S = 2.0
_SEM_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _regra():
    """O modulo versao.py do servidor deste pacote; None se o pacote veio sem o servidor."""
    p = core.ROOT / "net" / "server" / "lbpk_server" / "versao.py"
    if not p.is_file():
        return None
    spec = importlib.util.spec_from_file_location("lbpk_versao", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def endereco(vals):
    """O IP do amigo, quando este PC entra na partida dele; '' ao hospedar ou jogar sozinho."""
    if vals.get(("online", "hospedar")) == "sim":
        return ""
    ip = (vals.get(("online", "servidor")) or "").strip()
    return ip if core.valid_lan_ip(ip) else ""


def _passo(x):
    """T-537: ate onde o amigo chegou, como o servidor viu; {} nas versoes antigas."""
    if x.get("passo") not in ("launcher", "jogo", "entrando", "pod"):
        return {}
    return {"passo": x["passo"], "ha": min(max(int(x.get("ha") or 0), 0), 86400)}


def pergunta(ip, nick="", porta=PORTA, limite=LIMITE_S):
    """{'estado': 'ok', 'minha', 'dele', 'amigos', 'sala'} ou {'estado': 'sem_resposta' | 'antiga' | 'sem_regra'}."""
    r = _regra()
    if r is None or not core.valid_lan_ip(ip):
        return {"estado": "sem_regra"}
    minha = r.do_port()
    q = urllib.parse.urlencode({"versao": minha["versao"], "rede": minha["rede"], "nick": r.nick(nick)})
    try:
        with _SEM_PROXY.open(f"http://{ip}:{porta}/{r.CAMINHO}?{q}", timeout=limite) as f:
            d = json.loads(f.read(65536).decode("utf-8"))
        dele = {"versao": r.limpa(d.get("versao")), "rede": r.inteiro(d.get("rede"))}
        amigos = [{"nick": r.nick(a.get("nick")), "versao": r.limpa(a.get("versao")), "rede": r.inteiro(a.get("rede")), **_passo(a)}
                  for a in d.get("amigos", [])[:16]]
        s = d.get("sala") or {}                              # T-529: {} nas versoes antigas e fora do ONLINE
        sala = {"nome": r.nick(s.get("nome")), "modo": "pod" if s.get("modo") == "pod" else "quick"}
        if isinstance(s.get("pod"), bool):                   # T-537: o pod do anfitriao ja existe?
            sala["pod"] = s["pod"]
        voce = _passo(d.get("voce") or {})
    except urllib.error.HTTPError:
        return {"estado": "antiga", "minha": minha}         # o servidor da exp9 e das anteriores nao conhece a pergunta
    except (OSError, ValueError, AttributeError, TypeError):
        return {"estado": "sem_resposta", "minha": minha}
    return {"estado": "ok", "minha": minha, "dele": dele, "amigos": amigos, "sala": sala, "voce": voce, "caso": r.compara(minha, dele)}


def aviso(resp, t):
    """(caso, texto para a tela). Caso 'rede' = pergunte antes de abrir; os outros so informam. '' = nada a dizer."""
    estado = resp.get("estado")
    if estado == "sem_resposta":
        return "", t("Seu amigo ainda não abriu a partida, ou o IP dele está errado. Peça para ele abrir o jogo primeiro.")
    if estado == "antiga":
        return "", t("Seu amigo usa uma versão mais antiga do port. Se algo der errado na corrida, atualizem os dois.")
    if estado != "ok" or resp["caso"] in ("igual", "desconhecida"):
        return "", ""
    v = {"dele": resp["dele"]["versao"], "minha": resp["minha"]["versao"]}
    if resp["caso"] == "rede":
        return "rede", t("Seu amigo usa a versão {dele} e você usa a {minha}. Elas não funcionam juntas no online. Atualizem os dois para a mesma versão.").format(**v)
    return "diferente", t("Seu amigo usa a versão {dele} e você usa a {minha}. Dá para jogar assim.").format(**v)


def avisos_de_quem_hospeda(resp, t):
    """Uma linha por amigo que entrou com versao diferente da deste PC."""
    r = _regra()
    out = []
    for a in resp.get("amigos", []) if r else []:
        caso = r.compara(resp["minha"], a)
        v = {"nome": a["nick"] or "?", "dele": a["versao"], "minha": resp["minha"]["versao"]}
        if caso == "rede":
            out.append(t("{nome} usa a versão {dele} e você usa a {minha}. Elas não funcionam juntas no online. Atualizem os dois para a mesma versão.").format(**v))
        elif caso == "diferente":
            out.append(t("{nome} usa a versão {dele} e você usa a {minha}. Dá para jogar assim.").format(**v))
    return out
