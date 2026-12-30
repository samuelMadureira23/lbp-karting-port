"""T-537: por que o amigo ainda nao apareceu. So le e avisa: o registro do jogo deste PC, o que o servidor da sala viu de cada um
(net/server/lbpk_server, `passos`) e as regras do Firewall do Windows no registro do sistema. Nada aqui muda configuracao nenhuma.
"""
import re
import sys
from pathlib import Path

POD_S = 150          # o jogo leva de 50 a 110 s da abertura ao pod; depois disso quase sempre e o tutorial
SERVIDOR_S = 45      # o servidor da sala sobe nos primeiros segundos do jogo de quem cria
SOZINHO_S = 90       # sala aberta ha tanto tempo e ninguem chegou
ENTRANDO_S = 20      # pediu a sala e a conexao da corrida (UDP) nao completa
JOGO_S = 60          # o launcher do amigo falou com este PC e o jogo dele nao

SEM_SERVIDOR = "A sala não abriu neste PC. Feche o jogo, confira se não há outra partida online aberta aqui e crie a sala de novo."
EU_FORA_DO_POD = "Seu jogo ainda não chegou ao pod. Se ele está no tutorial, termine o tutorial: os amigos só se juntam no pod."
NINGUEM = "Ninguém chegou ao seu PC ainda. Confiram se os dois estão na mesma rede do Radmin e se o seu amigo vê a sua sala no ONLINE."
FW_BLOQUEIA = "O Firewall do Windows está bloqueando o Python neste PC, e a sala precisa dele. Nas configurações do Firewall, permita o Python em redes públicas."
FW_SEM_REGRA = "O Firewall do Windows ainda não liberou o Python em redes públicas neste PC, e a sala precisa dele. Se o Windows perguntar, permita."
AMIGO_SEM_JOGO = "{nome} achou a sua sala, mas o jogo dele ainda não falou com o seu PC. Se demorar, peça para ele fechar o jogo e entrar de novo."
AMIGO_NO_TUTORIAL = "O jogo de {nome} está aberto, mas ainda não chegou ao pod. Se ele está no tutorial, precisa terminar primeiro."
AMIGO_PORTA = "{nome} pede para entrar, mas a conexão não completa. O mais provável é porta fechada neste PC: permita o Python no Firewall em redes públicas (UDP 50002 e 50003)."
AMIGO_AQUI = "{nome} está no seu pod. Se um dos dois fechar o jogo e não conseguir voltar, fechem os dois e criem outra sala."
SEM_RESPOSTA = "O PC do seu amigo não respondeu. Confiram se o jogo dele está aberto, se os dois estão na mesma rede do Radmin e se o Python está permitido no Firewall dele."
ELE_FORA_DO_POD = "O jogo do seu amigo está aberto, mas ele ainda não está no pod. Se ele está no tutorial, precisa terminar primeiro. Você entra sozinho depois."
EU_PORTA = "O PC do seu amigo respondeu, mas a conexão do jogo não completa. O mais provável é porta fechada lá: o Python precisa estar permitido no Firewall dele em redes públicas (UDP 50002 e 50003)."
JUNTOS = "Vocês estão no mesmo pod. Se um dos dois fechar o jogo e não conseguir voltar, fechem os dois e criem outra sala."
TEXTOS = (SEM_SERVIDOR, EU_FORA_DO_POD, NINGUEM, FW_BLOQUEIA, FW_SEM_REGRA, AMIGO_SEM_JOGO, AMIGO_NO_TUTORIAL, AMIGO_PORTA, AMIGO_AQUI,
          SEM_RESPOSTA, ELE_FORA_DO_POD, EU_PORTA, JUNTOS)


class Jogo:
    """O registro do jogo aberto (last_run.log), lido aos poucos: ele passa de 80 mil linhas."""

    def __init__(self, arquivo):
        self.arquivo, self.pos, self.resto = Path(arquivo), 0, b""
        self.no_pod = self.juntos = False

    def le(self):
        try:
            with open(self.arquivo, "rb") as f:
                f.seek(self.pos)
                novo = f.read(8 << 20)
        except OSError:
            return self
        self.pos += len(novo)
        linhas = (self.resto + novo).split(b"\n")
        self.resto = linhas.pop()[-4096:]
        for x in linhas:
            if b"[pod-junto]" not in x:
                continue
            if b"estado do pod" in x:
                self.no_pod = True
            if b"entrou no pod do outro" in x or b"o outro jogador entrou" in x:
                self.juntos = True
        return self


# ------------------------------------------------------------ Firewall do Windows (so leitura)
_FW = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"


def _regras():
    """([textos das regras], firewall ligado nas redes publicas?); None fora do Windows ou sem leitura."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _FW + r"\PublicProfile") as k:
            ligado = winreg.QueryValueEx(k, "EnableFirewall")[0] != 0
        out = []
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _FW + r"\FirewallRules") as k:
            for i in range(winreg.QueryInfoKey(k)[1]):
                out.append(str(winreg.EnumValue(k, i)[1]))
        return out, ligado
    except (ImportError, OSError):
        return None


def firewall(exe=None, regras=None):
    """'bloqueia', 'sem_regra', 'libera' ou '' (desligado, ou nao deu para ler) para o Python que abre a sala, na entrada das redes publicas."""
    lido = _regras() if regras is None else regras
    if not lido or not lido[1]:
        return ""
    alvo = str(exe or Path(sys.executable).parent / "python.exe").lower()
    acoes = set()
    for r in lido[0]:
        campos = [c.partition("=")[::2] for c in r.split("|") if "=" in c]
        d = dict(campos)
        perfis = {v for k, v in campos if k == "Profile"}
        if d.get("Active") != "TRUE" or d.get("Dir") != "In" or d.get("App", "").lower() != alvo or (perfis and "Public" not in perfis):
            continue
        acoes.add((d.get("Action"), d.get("Protocol", "")))
    if any(a == "Block" for a, _ in acoes):                    # no Windows o bloqueio vale mais que a permissao
        return "bloqueia"
    libera = {p for a, p in acoes if a == "Allow"}
    return "libera" if "" in libera or {"6", "17"} <= libera else "sem_regra"


# ------------------------------------------------------------ o que dizer
def quem_cria(jogo, resp, fw, segundos, t):
    """Uma lista de linhas para quem criou a sala do pod; [] = nada a dizer ainda."""
    if resp.get("estado") == "sem_resposta":
        return [t(SEM_SERVIDOR)] if segundos >= SERVIDOR_S else []
    if not jogo.no_pod:
        return [t(EU_FORA_DO_POD)] if segundos >= POD_S else []
    out = []
    for a in resp.get("amigos", []):
        passo, ha, nome = a.get("passo", ""), a.get("ha", 0), a.get("nick") or "?"
        txt = {"pod": AMIGO_AQUI, "entrando": AMIGO_PORTA if ha >= ENTRANDO_S else "", "jogo": AMIGO_NO_TUTORIAL if ha >= POD_S else "",
               "launcher": AMIGO_SEM_JOGO if ha >= JOGO_S else ""}.get(passo, "")
        if txt:
            out.append(t(txt).format(nome=nome))
    if not resp.get("amigos") and segundos >= SOZINHO_S:
        out.append(t({"bloqueia": FW_BLOQUEIA, "sem_regra": FW_SEM_REGRA}.get(fw, NINGUEM)))
    return out


def quem_entra(jogo, resp, segundos, t):
    """O mesmo, para quem entrou na sala do pod de um amigo."""
    if jogo.juntos:
        return [t(JUNTOS)]
    if not jogo.no_pod:
        return [t(EU_FORA_DO_POD)] if segundos >= POD_S else []
    if resp.get("estado") == "sem_resposta":
        return [t(SEM_RESPOSTA)]
    voce, sala = resp.get("voce") or {}, resp.get("sala") or {}
    if voce.get("passo") == "entrando" and voce.get("ha", 0) >= ENTRANDO_S:
        return [t(EU_PORTA)]
    if sala.get("pod") is False:                               # so os servidores novos dizem
        return [t(ELE_FORA_DO_POD)]
    return []
