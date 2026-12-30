"""T-522: salas do online, sem digitar IP (o padrao do LBP e do All-Stars). So a logica; a janela fica em salas_ui.py.

So pela rede do Radmin (Dono, 28/12). O IP a mao continua aceitando a rede local, como antes.
- Procurar: uma busca por segundo na rede do Radmin (UDP 10660, so do Karting); responde o servidor de quem criou a
  sala (net/server/lbpk_server/anuncio.py). Cada busca sai de uma porta temporaria do IP daquela rede: nenhuma porta
  fixa fica presa aqui, e o LBP (UDP 4660) nao e tocado.
- Criar / Entrar: poem [online] hospedar/servidor no port_settings.ini, que e o que o jogo le ao abrir, e guardam o que
  havia antes. O proximo JOGAR do menu desfaz isso, para nao voltar a sala sozinho.
"""
import re
import secrets
import shutil
import socket
import sys
import threading
import time
from pathlib import Path

import core
import online_versao
from nucleo import lan_rooms, online

VALIDADE_S = 5.0
PERIODO_S = 1.0
K_IP, K_HOST, K_NICK = ("online", "servidor"), ("online", "hospedar"), ("online", "nick")
ANTES = "online_antes"                 # no estado do launcher: o que estava no ini e o que o ONLINE pos
ULTIMO = "online_ultimo_amigo"          # no estado do launcher: o IP da ultima sala, para dizer por que ela nao aparece (T-537)
SERVIDOR = ("net/server/lbpk_server/servidor_karting.py", "net/server/lbpk_server/anuncio.py", "tools/online_dns_local.py")
CHAVE_POD = "PORT_POD_JUNTO"            # lida por src/lbpk/pod_junto.cpp: "criar:<eu>" ou "entrar:<dono>"
_NICK = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,15}")


def _anuncio():
    """O modulo anuncio.py do servidor deste pacote; None se o pacote veio sem o servidor."""
    import importlib
    pasta = str(core.ROOT / "net" / "server")
    if not (core.ROOT / SERVIDOR[1]).is_file():
        return None
    if pasta not in sys.path:
        sys.path.append(pasta)
    return importlib.import_module("lbpk_server.anuncio")


def nick_ok(nick):
    return bool(_NICK.fullmatch(nick or ""))


def nick_sugerido():
    """Um apelido que nao diz quem e a pessoa (o nome do Windows pode ser o nome dela)."""
    return f"Jogador{secrets.randbelow(9000) + 1000}"


# ------------------------------------------------------------ redes deste PC
def redes(ips=None):
    """IPs deste PC no Radmin VPN (26.x), onde as salas existem. [] = Radmin desligado."""
    return [i for i in (online.local_ipv4s() if ips is None else ips) if core.valid_lan_ip(i) and i.startswith("26.")]


def pode_criar():
    return all((core.ROOT / p).is_file() for p in SERVIDOR)


# ------------------------------------------------------------ procurar
class Busca:
    """Busca em segundo plano. salas() devolve as vistas nos ultimos VALIDADE_S segundos, sem as deste PC."""

    def __init__(self, ips=None, alvos=(), porta=None, mostra_minhas=False):
        self.mod = _anuncio()
        self.porta = porta or (self.mod.PORTA if self.mod else 0)
        self.ips, self.alvos, self.mostra_minhas = ips, tuple(alvos), mostra_minhas
        self.erro = "" if self.mod else "sem_servidor"
        self._salas, self._socks, self._meus = {}, {}, set()
        self._sorteio = secrets.token_bytes(8)
        self._trava = threading.Lock()
        self._fim = threading.Event()
        self._t = None

    def start(self):
        if self.mod and self._t is None:
            self._t = threading.Thread(target=self._roda, name="busca-salas", daemon=True)
            self._t.start()
        return self

    def stop(self):
        self._fim.set()

    def _abre(self):
        """Um socket por rede. Relido de tempos em tempos: o Radmin pode ser ligado com a janela aberta."""
        atuais = list(self.ips) if self.ips is not None else redes()
        self._meus = set(atuais)
        for ip in [i for i in self._socks if i not in atuais]:
            self._socks.pop(ip).close()
        for ip in atuais:
            if ip in self._socks:
                continue
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                s.bind((ip, 0))
                s.setblocking(False)
                self._socks[ip] = s
            except OSError:
                s.close()
        self.erro = "" if self._socks else "sem_rede"

    def _pergunta(self):
        pkt = self.mod.BUSCA + self._sorteio
        for ip, s in self._socks.items():
            destinos = [] if ip.startswith("127.") else [d for d in lan_rooms.bcast_dsts([ip]) if d != "255.255.255.255"]
            destinos += [a for a in self.alvos if core.valid_lan_ip(a) and a.startswith("127.") == ip.startswith("127.")]
            for d in destinos:
                try:
                    s.sendto(pkt, (d, self.porta))
                except OSError:
                    pass                          # rede sem rota: as outras seguem

    def _recebe(self):
        for s in list(self._socks.values()):
            for _ in range(64):                   # teto por volta: um vizinho barulhento nao prende a busca
                try:
                    pkt, (ip, porta) = s.recvfrom(1024)
                except BlockingIOError:
                    break
                except OSError:                   # 10054: ninguem escutando naquele IP
                    continue
                if porta != self.porta or not core.valid_lan_ip(ip) or (ip in self._meus and not self.mostra_minhas):
                    continue
                sala = self.mod.le_resposta(pkt, self._sorteio)
                if sala:
                    with self._trava:
                        if sala["id"] in self._salas or len(self._salas) < 64:
                            velha = self._salas.get(sala["id"])
                            # a mesma sala por duas redes: fica o IP ja mostrado
                            if velha and velha["ip"] != ip and time.monotonic() - velha["visto"] < VALIDADE_S:
                                continue
                            self._salas[sala["id"]] = dict(sala, ip=ip, visto=time.monotonic())

    def _roda(self):
        prox = prox_redes = 0.0
        try:
            while not self._fim.is_set():
                agora = time.monotonic()
                if agora >= prox_redes:
                    prox_redes = agora + 5.0
                    self._abre()
                if agora >= prox:
                    prox = agora + PERIODO_S
                    self._pergunta()
                self._recebe()
                self._fim.wait(0.05)
        finally:
            for s in self._socks.values():
                s.close()
            self._socks.clear()

    def salas(self):
        agora = time.monotonic()
        with self._trava:
            for k in [k for k, s in self._salas.items() if agora - s["visto"] > VALIDADE_S]:
                del self._salas[k]
            out = [dict(s) for s in self._salas.values()]
        return sorted(out, key=lambda s: (s["estado"] == "corrida", s["nome"].lower(), s["ip"]))


def situacao(sala, minha, pod=True, canal=False):
    """(texto pt, pode entrar). minha = versao.do_port() deste PC; pod = o jogo deste PC sabe entrar no pod de outro;
    canal = não sabe, mas o do outro canal (Experimental), já instalado, sabe."""
    if sala["estado"] == "corrida":
        return "Já largou", False
    if sala["jogadores"] >= sala["maximo"]:
        return "Cheia", False
    if sala.get("modo") == "pod" and not pod:
        return ("Troque para Experimental" if canal else "Seu jogo é antigo"), False
    if sala["rede"] and minha.get("rede") and sala["rede"] != minha["rede"]:
        return "Outra versão: atualizem", True       # o aviso da T-467 pergunta antes de abrir
    return ("Aberta" if sala["estado"] == "aberta" else "Abrindo"), True


def tem_pod(st=None):
    """O jogo que o JOGAR abre sabe juntar os amigos no pod? O nome da chave esta escrito no exe (T-529)."""
    exe = core.exp_exe() if core.canal_atual(st) == "experimental" else core.play_exe()
    return exe is None or CHAVE_POD in core.exe_reads(exe, {CHAVE_POD})       # sem exe, quem avisa e o JOGAR


def pod_so_no_outro_canal(st=None):
    """O JOGAR abre a Estável, que não junta no pod, e a Experimental deste PC junta: falta só trocar o canal, não atualizar (T-533)."""
    return core.canal_atual(st) != "experimental" and core.exp_disponivel() and not tem_pod(st) and CHAVE_POD in core.exe_reads(core.exp_exe(), {CHAVE_POD})


def minha_versao():
    r = online_versao._regra()
    return r.do_port() if r else {"versao": "", "rede": 0}


# ------------------------------------------------------------ o que muda no ini
def _poe(vals, st, novo):
    """Poe `novo` no ini e guarda o que havia antes (so na primeira vez: entrar em duas salas seguidas nao apaga)."""
    antes = st.get(ANTES)
    if not antes or any(vals.get(("online", k)) != v for k, v in antes["posto"].items()):
        antes = {"era": {k[1]: vals.get(k, "") for k in (K_IP, K_HOST)}}
    st[ANTES] = {"era": antes["era"], "posto": novo}        # dict novo: o launcher compara o estado de antes com o de depois
    return {("online", k): v for k, v in novo.items()}


def entrar(vals, st, ip):
    ip = (ip or "").strip()
    if not core.valid_lan_ip(ip):
        raise ValueError("Use um IP da rede local ou do Radmin.")
    st[ULTIMO] = ip
    return _poe(vals, st, {"servidor": ip, "hospedar": "nao"})


def criar(vals, st):
    """O IP que ja estava la fica: so a hospedagem muda."""
    return _poe(vals, st, {"servidor": vals.get(K_IP, ""), "hospedar": "sim"})


def desfazer(vals, st):
    """O JOGAR do menu: devolve o que havia antes da sala. {} = nada a mudar, ou alguem mexeu depois (vale a mudanca)."""
    antes = st.pop(ANTES, None)
    if not antes or any(vals.get(("online", k)) != v for k, v in antes["posto"].items()):
        return {}
    return {("online", k): v for k, v in antes["era"].items() if vals.get(("online", k)) != v}


# ------------------------------------------------------------ copia do save (T-529: os dois jogos gravam na corrida em grupo)
GUARDADOS = 5
_COPIA = re.compile(r"\d{8}-\d{6}")


def _conteudo(pasta):
    return {p.relative_to(pasta).as_posix(): p.read_bytes() for p in sorted(pasta.rglob("*")) if p.is_file()}


def guarda_save(root=None, env=None):
    """Copia o save do JOGAR antes de abrir pelo ONLINE e fica com as ultimas GUARDADOS copias. Devolve True (copiou, ou nada mudou desde
    a ultima), None (ainda nao ha save) ou False (nao deu). Nunca mexe no save."""
    root, env = Path(root or core.ROOT), env or {}
    dev = core.play_mode(root) == "dono"                     # as pastas do jogar_dono.ps1; no pacote, a pasta user
    casa, destino = (root / "work/saves/dono", root / "work/saves/online_backup") if dev else (core.USER_DIR, core.USER_DIR / "backups" / "online")
    dados = Path(env["PS3_GAMEDATA_ROOT"]) if env.get("PS3_GAMEDATA_ROOT") else casa / "gamedata"
    save = dados / "dev_hdd0/home/00000001/savedata"
    try:
        if not save.is_dir() or not any(p.is_file() for p in save.rglob("*")):
            return None
        copias = sorted(p for p in destino.glob("*") if _COPIA.fullmatch(p.name) and p.is_dir()) if destino.is_dir() else []
        if copias and _conteudo(copias[-1]) == _conteudo(save):
            return True
        nova = destino / time.strftime("%Y%m%d-%H%M%S")
        parcial = destino / (nova.name + ".parcial")
        shutil.rmtree(parcial, ignore_errors=True)
        shutil.copytree(save, parcial)
        parcial.rename(nova)
        for velha in (copias + [nova])[:-GUARDADOS]:
            shutil.rmtree(velha, ignore_errors=True)
        return True
    except OSError:
        return False


CPUS = 6                               # T-527: o que foi provado com 2 jogadores; o servidor limita a 8 karts no total
# T-528: pistas da sala (as votaveis do servidor), com o nome que o jogo mostra em ingles e em portugues do Brasil
PISTAS = (
    (510, "After the Wedding", "Depois do casamento"), (738, "Cakes on a Train", "Bolos num trem"),
    (630, "Drum Smash", "Tambores rufadores"), (915, "Egg Kartin'", "Kart com ovos"),
    (913, "Firebug Circuit", "Circuito incendiário"), (959, "Future Perfect", "Futuro perfeito"),
    (612, "Garden Grip", "Jardim majestoso"), (705, "Huge Monster Rally", "Rally da Monstra Gigante"),
    (579, "Huge Spaceship", "Espaçonave gigante"), (828, "The Infallible Breakfast Machine", "Eficaz máquina de café da manhã"),
    (501, "King's Castle", "Castelo do rei"), (759, "Lost in Bass", "Perdido no baixo"),
    (610, "Mine the Gap", "Cuidado onde pisa"), (903, "Night Rider", "Piloto noturno"),
    (772, "RoboBun Test Chamber", "Câmara de testes do RoboBun"), (821, "Roots Of All Evil", "Raízes de todo o mal"),
    (657, "Serpent's Shrine", "Templo da serpente"), (582, "Sugar Rush", "Barato do açúcar"),
    (729, "Turtle Island", "Ilha da Tartaruga"), (708, "2.0 Bee Or Not 2.0 Bee", "Abelhudos"),
    (624, "World's Fair in Love and War", "Feira mundial de amor e guerra"), (520, "Zeppelins Rule!", "Os Zepelins mandam!"))
# nivel dos CPU (func_002FBFD8). Fora da tela ate uma prova mostrar que ele muda a corrida online
NIVEIS = (("Fácil", "MIN"), ("Normal", "MID"), ("Difícil", "MAX"), ("Muito difícil", "UBER"))
NIVEL_NA_TELA = False


def pistas(vals):
    """[(nome, id)] em ordem alfabetica, no idioma em que o jogo vai abrir (sem o texto dele, o jogo cai no ingles)."""
    col = 2 if vals.get(("idioma", "jogo")) == "Português (Brasil)" else 1
    return sorted(((p[col], p[0]) for p in PISTAS), key=lambda x: x[0].lower())


def ambiente_de_quem_entra(dono):
    """dono = apelido de quem criou uma sala de pod; vazio = Quick Play, sem variavel nenhuma."""
    return {CHAVE_POD: f"entrar:{dono}"} if nick_ok(dono) else {}


def ambiente_da_sala(nick, env, cpus=0, pista=0, nivel="", pod=False):
    """Variaveis do jogo de quem cria: o servidor que ele abre herda e anuncia a sala. O jogo so procura o Python no PATH, e o
    instalador do python.org nao o poe la: vai na frente a pasta do Python que roda este launcher."""
    novo = {"LBPK_SALA_NOME": nick, "PATH": f"{Path(sys.executable).parent};{env.get('PATH', '')}"}
    if pod:                                                    # a fase quem escolhe e o anfitriao, no computador do pod
        return dict(novo, LBPK_SALA_MODO="pod", **{CHAVE_POD: f"criar:{nick}"})
    if cpus:                                                   # sem CPU: as mesmas variaveis de sempre
        novo["LBPK_NUM_CPU"] = str(cpus)
        if nivel:
            novo["LBPK_CPU_NIVEL"] = nivel
    if pista:                                                  # sem escolha o servidor sorteia, como sempre
        novo["LBPK_PISTA"] = str(pista)
    return novo
