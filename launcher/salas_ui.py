"""T-522/T-529: a janela ONLINE do launcher. O principal e jogar juntos no pod (criar a sala ou entrar numa da lista); o Quick
Play e o IP a mao ficam em Outras opcoes. A logica esta em salas.py."""
import threading
import tkinter as tk
from tkinter import ttk

import core
import online_versao
import salas

TITULO = "Online"
RADMIN = "Radmin VPN ligado. O amigo precisa estar na mesma rede do Radmin."
SEM_REDE = "Radmin VPN desligado. Ligue o Radmin e entre na mesma rede do seu amigo."
APELIDO = "Seu apelido"
NICK_RUIM = "Apelido: de 3 a 16 letras, números, - ou _, começando por letra."
NICK_IGUAL = "Seu apelido é igual ao de quem criou a sala. Troque o seu."
T_POD, T_LISTA, B_CRIAR = "Jogar juntos no pod", "Salas dos amigos", "Criar sala"
B_MAIS, B_MENOS = "Outras opções", "Menos opções"
T_QUICK, B_CRIAR_QUICK, B_IP = "Quick Play", "Criar sala Quick Play", "Entrar por IP"
B_ENTRAR, B_ENTRAR_IP, B_FECHAR = "Entrar na sala", "Entrar", "Fechar"
COLUNAS = (("nome", "Anfitrião", 150), ("modo", "Onde", 90), ("jogadores", "Jogadores", 80), ("versao", "Versão", 110),
           ("situacao", "Situação", 160))
MODO = {"pod": "Pod", "quick": "Quick Play"}
D_CRIAR = "Vocês se encontram no seu pod, e você escolhe a fase no computador. A sala aparece na lista dos seus amigos. Se o Windows perguntar pelo Python, permita também em redes públicas."
B_CPU = "Karts do computador"
D_CPU = "A corrida fecha 30 segundos depois do primeiro kart a chegar, mesmo se for do computador."
B_PISTA, SORTEADA, NENHUM, B_NIVEL = "Pista", "Sorteada", "Nenhum", "Nível"
D_PISTA = "Vale para a primeira corrida. As seguintes saem da votação no fim de cada corrida."
D_SEM_SERVIDOR = "Este pacote não inclui o servidor para hospedar partidas."
D_SEM_RADMIN = "Para criar sala, ligue o Radmin VPN e abra esta janela de novo."
D_IP = "Só se a sala não aparecer na lista: digite o IP de quem criou a sala."
PROCURANDO = "Procurando salas…"
D_QUICK = "Sem se encontrar no pod: cada um entra pelo computador do pod > Community > Quick Play, e a pista é a daqui."
SEM_POD_CANAL = "O canal Estável ainda não junta vocês no pod. Feche esta janela, troque para Experimental no alto do launcher e abra o ONLINE de novo."
SEM_POD = "O jogo deste PC ainda não sabe juntar vocês no pod. Atualize o port e prepare o jogo de novo. Até lá, use o Quick Play em Outras opções."
NENHUMA = "Nenhuma sala ainda. Peça para o amigo clicar em ONLINE > Criar sala. Se o Windows perguntar sobre a rede, permita o acesso."
ULTIMO_MUDO = "Nenhuma sala ainda. O PC do seu último amigo não respondeu: o jogo dele está fechado, ele saiu da rede do Radmin ou o Python está bloqueado no Firewall dele."
ULTIMO_SEM_SALA = "O PC do seu último amigo responde, mas a sala dele não aparece aqui. Ele precisa abrir por ONLINE > Criar sala. Se já abriu, use Outras opções > Entrar por IP."
ULTIMO_ANTIGO = "O PC do seu último amigo responde, mas com uma versão antiga do port, que não junta vocês no pod. Peça para ele atualizar."
ESCOLHA = "Clique numa sala para escolher."
LARGOU = "Essa corrida já largou. Espere a sala abrir de novo."
CHEIA = "Essa sala está cheia."
IP_RUIM = "Use um IP da rede local ou do Radmin."
NO_JOGO = "No jogo: computador do pod > Community > Quick Play. Entrem juntos: a corrida larga 15 segundos depois que os dois estiverem prontos."
NO_POD_CRIAR = "No jogo: espere no seu pod. Quando o seu amigo aparecer, vá ao computador > Story e escolha a fase. Ele vai junto. A sala espera 10 minutos; se ele demorar mais, feche o jogo e crie outra. Depois da corrida, só você escolhe: Replay repete a fase com os dois, e Return to Pod volta com ele ao pod."
SEM_COPIA = "Não deu para copiar seu save antes de abrir o jogo."
NO_POD_ENTRAR = "No jogo: espere no seu pod, sem abrir o computador. Você passa sozinho para o pod do seu amigo, e quem escolhe a fase é ele."
SITUACOES = ("Aberta", "Abrindo", "Já largou", "Cheia", "Outra versão: atualizem", "Seu jogo é antigo", "Troque para Experimental")
TEXTOS = (TITULO, RADMIN, SEM_REDE, APELIDO, NICK_RUIM, NICK_IGUAL, T_POD, T_LISTA, B_CRIAR, B_MAIS, B_MENOS, T_QUICK,
          B_CRIAR_QUICK, B_IP, D_QUICK, SEM_POD, SEM_POD_CANAL, SEM_COPIA, NO_POD_CRIAR, NO_POD_ENTRAR, *MODO.values(), B_ENTRAR, B_ENTRAR_IP,
          B_FECHAR, D_CRIAR, B_CPU, D_CPU, B_PISTA, SORTEADA, NENHUM, D_PISTA, B_NIVEL, *(n[0] for n in salas.NIVEIS), D_SEM_SERVIDOR, D_SEM_RADMIN, D_IP, PROCURANDO, NENHUMA, ULTIMO_MUDO, ULTIMO_SEM_SALA, ULTIMO_ANTIGO, ESCOLHA, LARGOU, CHEIA, IP_RUIM, NO_JOGO,
          *(c[1] for c in COLUNAS), *SITUACOES)


def sem_pod(st):
    """O motivo de não dar para juntar no pod com o jogo que o JOGAR abre, ou ''."""
    return "" if salas.tem_pod(st) else SEM_POD_CANAL if salas.pod_so_no_outro_canal(st) else SEM_POD


RELER_MS = 500
ESPERA_VAZIA = 6                       # leituras antes de dizer que nao ha sala (3 s)


def no_jogo(sala):
    """O que fazer depois que o jogo abre. sala = (acao, ip, opcoes), como o launcher guarda."""
    if sala[2].get("pod"):
        return NO_POD_CRIAR
    return NO_POD_ENTRAR if sala[2].get("dono") else NO_JOGO


class JanelaOnline(tk.Toplevel):
    """`jogar(acao, ip, nick, opcoes)` abre o jogo; acao = 'criar' ou 'entrar'. Opcoes de quem cria: pod=True ou
    o que foi escolhido no Quick Play (os nomes de salas.ambiente_da_sala); de quem entra num pod: dono = apelido do anfitriao."""

    def __init__(self, app, t, S, jogar, busca=None, ips=None):
        super().__init__(app)
        self.app, self.t, self.jogar = app, t, jogar
        self.withdraw()
        self.title(t(TITULO))
        self.configure(bg=app.BG)
        self.transient(app)
        self.resizable(False, False)
        self.vistas, self.voltas, self._job = [], 0, None
        self.ultimo, self._sondando = "", False
        self.minha = salas.minha_versao()
        self.sem_pod = sem_pod(app.st)
        self.tem_pod = not self.sem_pod
        self.ip_sala = (salas.redes(ips) or [""])[0]
        pad, larg = S(24), S(590)

        def texto(parent, txt, cor=app.MUTED, fonte=("Segoe UI", 10), **kw):
            return tk.Label(parent, text=t(txt), bg=app.BG, fg=cor, font=fonte, wraplength=larg, justify="left", anchor="w", **kw)

        def titulo(txt, dono=self):
            tk.Frame(dono, bg=app.LINE, height=1).pack(fill="x", padx=pad, pady=(S(12), S(8)))
            texto(dono, txt, app.GOLD, ("Segoe UI Black", 13)).pack(fill="x", padx=pad)

        rodape = tk.Frame(self, bg=app.BG)
        rodape.pack(side="bottom", fill="x", padx=pad, pady=(S(6), S(14)))
        ttk.Button(rodape, text=t(B_FECHAR), command=self.fechar).pack(side="right")
        self.mais_btn = ttk.Button(rodape, text=t(B_MAIS), command=self.mais)
        self.mais_btn.pack(side="left")

        topo = tk.Frame(self, bg=app.BG)
        topo.pack(fill="x", padx=pad, pady=(S(14), S(6)))
        texto(topo, APELIDO, app.FG).pack(side="left")
        self.nick = tk.StringVar(value=app.vals[salas.K_NICK].strip() or salas.nick_sugerido())
        self.nick_ent = ttk.Entry(topo, textvariable=self.nick, width=20)
        self.nick_ent.pack(side="left", padx=(S(10), 0))
        texto(self, RADMIN if self.ip_sala else SEM_REDE, app.FG if self.ip_sala else "#ffb36b").pack(fill="x", padx=pad)

        pode = salas.pode_criar()

        def linha_de_criar(dono, botao, txt, estilo, comando, liga=True):
            linha = tk.Frame(dono, bg=app.BG)
            linha.pack(fill="x", padx=pad)
            b = ttk.Button(linha, text=t(botao), style=estilo, command=comando)
            b.pack(side="right")
            if not (pode and self.ip_sala and liga):
                b.state(["disabled"])
            d = texto(linha, D_SEM_SERVIDOR if not pode else D_SEM_RADMIN if not self.ip_sala else txt,
                      app.MUTED if liga else "#ffb36b")
            d.configure(wraplength=S(420))
            d.pack(side="left", fill="x", expand=True)
            return b

        titulo(T_POD)
        self.criar_btn = linha_de_criar(self, B_CRIAR, self.sem_pod or D_CRIAR, "Gold.TButton", self.criar, self.tem_pod)

        titulo(T_LISTA)
        st = ttk.Style(self)
        st.configure("Salas.Treeview", background=app.BG2, fieldbackground=app.BG2, foreground=app.FG, borderwidth=0,
                     rowheight=S(26), font=("Segoe UI", 10))
        st.configure("Salas.Treeview.Heading", background=app.BG, foreground=app.MUTED, relief="flat",
                     font=("Segoe UI Semibold", 9))
        st.map("Salas.Treeview.Heading", background=[("active", app.BG)])
        st.map("Salas.Treeview", background=[("selected", app.GOLD)], foreground=[("selected", app.INK)])
        self.lista = ttk.Treeview(self, columns=[c[0] for c in COLUNAS], show="headings", height=4, selectmode="browse",
                                  style="Salas.Treeview")
        for chave, nome, w in COLUNAS:
            self.lista.heading(chave, text=t(nome), anchor="w")
            self.lista.column(chave, width=S(w), anchor="w", stretch=chave == "situacao")
        self.lista.tag_configure("fechada", foreground=app.MUTED)
        self.lista.pack(fill="x", padx=pad, pady=(S(6), S(4)))
        linha = tk.Frame(self, bg=app.BG)
        linha.pack(fill="x", padx=pad)
        self.entrar_btn = ttk.Button(linha, text=t(B_ENTRAR), style="Gold.TButton", command=self.entrar_sala)
        self.entrar_btn.pack(side="right", anchor="n")
        self.estado = tk.Label(linha, text=t(PROCURANDO), bg=app.BG, fg=app.MUTED, font=("Segoe UI", 10), wraplength=S(420),
                               justify="left", anchor="nw", height=3)
        self.estado.pack(side="left", fill="x", expand=True)

        extra = self.extra = tk.Frame(self, bg=app.BG)                     # fechado ate o Outras opcoes
        titulo(T_QUICK, extra)
        self.quick_btn = linha_de_criar(extra, B_CRIAR_QUICK, D_QUICK, "TButton", self.criar_quick)
        grade = tk.Frame(extra, bg=app.BG)
        grade.pack(fill="x", padx=pad, pady=(S(6), 0))
        grade.columnconfigure(2, weight=1)

        def escolha(rotulo, itens, largura, dica=""):
            """Lista de escolha; a primeira e a de sempre, e volta a ela toda vez que a janela abre. itens = [(texto, valor)]."""
            n = grade.grid_size()[1]
            texto(grade, rotulo, app.FG).grid(row=n, column=0, sticky="w", pady=S(3))
            cb = ttk.Combobox(grade, values=[i[0] for i in itens], state="readonly" if pode and self.ip_sala else "disabled", width=largura)
            cb.current(0)
            cb.valor = lambda: itens[cb.current()][1]
            cb.grid(row=n, column=1, sticky="w", padx=S(10), pady=S(3))
            d = texto(grade, dica, fonte=("Segoe UI", 9))
            d.configure(wraplength=S(225))
            d.grid(row=n, column=2, sticky="ew")
            return cb

        self.pista_cb = escolha(B_PISTA, [(t(SORTEADA), 0), *salas.pistas(app.vals)], 30, D_PISTA)
        self.cpu_cb = escolha(B_CPU, [(t(NENHUM), 0), *((str(n), n) for n in range(1, salas.CPUS + 1))], 9, D_CPU)
        # "Normal" primeiro: e o de sempre
        niveis = sorted(((t(n), v if v != "MID" else "") for n, v in salas.NIVEIS), key=lambda x: x[1] != "")
        self.nivel_cb = escolha(B_NIVEL, niveis, 14) if salas.NIVEL_NA_TELA else None

        titulo(B_IP, extra)
        linha = tk.Frame(extra, bg=app.BG)
        linha.pack(fill="x", padx=pad)
        ttk.Button(linha, text=t(B_ENTRAR_IP), command=self.entrar_ip).pack(side="right")
        self.ip = tk.StringVar(value=app.vals[salas.K_IP].strip())
        ent = ttk.Entry(linha, textvariable=self.ip, width=16)
        ent.pack(side="right", padx=S(8))
        d = texto(linha, D_IP)
        d.configure(wraplength=S(330))
        d.pack(side="left", fill="x", expand=True)

        self.msg = tk.Label(self, text="", bg=app.BG, fg="#ff8a8a", font=("Segoe UI Semibold", 10), wraplength=larg,
                            justify="left", anchor="w")
        self.msg.pack(fill="x", padx=pad, pady=(S(8), 0))

        self.busca = busca or salas.Busca(alvos=[app.vals[salas.K_IP].strip()]).start()
        self.lista.bind("<<TreeviewSelect>>", lambda _e: self.botao())
        self.lista.bind("<Double-Button-1>", lambda e: self.lista.identify_row(e.y) and self.entrar_sala())
        ent.bind("<Return>", lambda _e: self.entrar_ip())
        self.bind("<Escape>", lambda _e: self.fechar())
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        self.botao()
        self.reler()

    # ------------------------------------------------------------ lista
    def escolhida(self):
        sel = self.lista.selection()
        return next((s for s in self.vistas if sel and s["id"] == sel[0]), None)

    def botao(self):
        s = self.escolhida()
        self.entrar_btn.state(["!disabled"] if s and salas.situacao(s, self.minha, self.tem_pod, self.sem_pod == SEM_POD_CANAL)[1] else ["disabled"])

    def reler(self):
        self._job = None
        self.vistas = self.busca.salas()
        self.voltas += 1
        ids = [s["id"] for s in self.vistas]
        for velho in self.lista.get_children():
            if velho not in ids:
                self.lista.delete(velho)
        for i, s in enumerate(self.vistas):
            txt, pode = salas.situacao(s, self.minha, self.tem_pod, self.sem_pod == SEM_POD_CANAL)
            v = (s["nome"], self.t(MODO[s["modo"]]), f"{s['jogadores']}/{s['maximo']}", s["versao"] or "?", self.t(txt))
            tags = () if pode else ("fechada",)
            if self.lista.exists(s["id"]):
                self.lista.item(s["id"], values=v, tags=tags)
                self.lista.move(s["id"], "", i)
            else:
                self.lista.insert("", i, iid=s["id"], values=v, tags=tags)
        self.botao()
        self.estado.configure(text=self.t(self.frase()))
        self._job = self.after(RELER_MS, self.reler)

    def sonda(self):
        """T-537: com a lista vazia, pergunta ao PC da ultima sala em que este PC entrou (uma por vez, fora da janela)."""
        ip = self.app.st.get(salas.ULTIMO, "")
        if self._sondando or not core.valid_lan_ip(ip) or ip == self.ip_sala:
            return
        self._sondando = True

        def vai():
            r = online_versao.pergunta(ip).get("estado")
            self.ultimo = {"sem_resposta": ULTIMO_MUDO, "ok": ULTIMO_SEM_SALA, "antiga": ULTIMO_ANTIGO}.get(r, "")
            self._sondando = False
        threading.Thread(target=vai, name="ultimo-amigo", daemon=True).start()

    def frase(self):
        if self.busca.erro == "sem_rede":
            return SEM_REDE
        if self.busca.erro:
            return D_SEM_SERVIDOR
        if not self.vistas:
            if self.voltas > ESPERA_VAZIA and self.voltas % 10 == 0:
                self.sonda()
            return (self.ultimo or NENHUMA) if self.voltas > ESPERA_VAZIA else PROCURANDO
        self.ultimo = ""
        s = self.escolhida()
        if s is None:
            return ESCOLHA
        if s["estado"] == "corrida":
            return LARGOU
        if s["jogadores"] >= s["maximo"]:
            return CHEIA
        return self.sem_pod if s["modo"] == "pod" else ""

    def mais(self):
        """Abre ou fecha as opcoes de reserva (Quick Play e IP)."""
        aberto = bool(self.extra.winfo_manager())
        if aberto:
            self.extra.pack_forget()
        else:
            self.extra.pack(fill="x", before=self.msg)
        self.mais_btn.configure(text=self.t(B_MAIS if aberto else B_MENOS))
        self.update_idletasks()                                # a janela cresceu: sobe se passar do fim da tela
        y = min(self.winfo_rooty(), self.winfo_screenheight() - self.winfo_reqheight() - 90)
        if y < self.winfo_rooty():
            self.geometry(f"+{self.winfo_x()}+{max(0, y)}")

    # ------------------------------------------------------------ botoes
    def erro(self, txt):
        self.msg.configure(text=self.t(txt))

    def apelido(self, dono=""):
        nick = self.nick.get().strip()
        ruim = NICK_RUIM if not salas.nick_ok(nick) else NICK_IGUAL if dono and nick.lower() == dono.lower() else ""
        if ruim:
            self.erro(ruim)
            self.nick_ent.focus_set()
            return ""
        return nick

    def vai(self, acao, ip, dono="", opcoes=None):
        nick = self.apelido(dono)
        if nick:
            self.fechar()
            self.jogar(acao, ip, nick, opcoes or {})

    def entrar_sala(self):
        s = self.escolhida()
        if s and salas.situacao(s, self.minha, self.tem_pod, self.sem_pod == SEM_POD_CANAL)[1]:
            self.vai("entrar", s["ip"], s["nome"], {"dono": s["nome"]} if s["modo"] == "pod" else {"quick": True})

    def entrar_ip(self):
        ip = self.ip.get().strip()
        if not core.valid_lan_ip(ip):
            self.erro(IP_RUIM)
            return
        self.vai("entrar", ip)

    def criar(self):
        if self.ip_sala:
            self.vai("criar", self.ip_sala, opcoes={"pod": True})

    def criar_quick(self):
        if self.ip_sala:
            todas = {"cpus": self.cpu_cb.valor(), "pista": self.pista_cb.valor(), "nivel": self.nivel_cb.valor() if self.nivel_cb else ""}
            self.vai("criar", self.ip_sala, opcoes={k: v for k, v in todas.items() if v})

    def fechar(self):
        self.busca.stop()
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        self.destroy()
