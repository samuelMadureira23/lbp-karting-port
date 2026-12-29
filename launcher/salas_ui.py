"""T-522: a janela ONLINE do launcher: procurar salas, criar sala e, de reserva, entrar por IP. A logica esta em salas.py."""
import tkinter as tk
from tkinter import ttk

import core
import salas

TITULO = "Online"
RADMIN = "Radmin VPN ligado. O amigo precisa estar na mesma rede do Radmin."
SEM_REDE = "Radmin VPN desligado. Ligue o Radmin e entre na mesma rede do seu amigo."
APELIDO = "Seu apelido"
NICK_RUIM = "Apelido: de 3 a 16 letras, números, - ou _, começando por letra."
NICK_IGUAL = "Seu apelido é igual ao de quem criou a sala. Troque o seu."
B_PROCURAR, B_CRIAR, B_IP = "Procurar salas", "Criar sala", "Entrar por IP"
B_ENTRAR, B_ENTRAR_IP, B_FECHAR = "Entrar na sala", "Entrar", "Fechar"
COLUNAS = (("nome", "Anfitrião", 170), ("jogadores", "Jogadores", 90), ("versao", "Versão", 120), ("situacao", "Situação", 170))
D_CRIAR = "Seu PC vira o anfitrião e a sala aparece na lista dos seus amigos. Se o Windows perguntar pelo Python, permita também em redes públicas."
B_CPU = "Karts do computador"
D_CPU = "A corrida fecha 30 segundos depois do primeiro kart a chegar, mesmo se for do computador."
B_PISTA, SORTEADA, NENHUM, B_NIVEL = "Pista", "Sorteada", "Nenhum", "Nível"
D_PISTA = "Vale para a primeira corrida. As seguintes saem da votação no fim de cada corrida."
D_SEM_SERVIDOR = "Este pacote não inclui o servidor para hospedar partidas."
D_SEM_RADMIN = "Para criar sala, ligue o Radmin VPN e abra esta janela de novo."
D_IP = "Só se a sala não aparecer na lista: digite o IP de quem criou a sala."
PROCURANDO = "Procurando salas…"
NENHUMA = "Nenhuma sala ainda. Peça para o amigo clicar em ONLINE > Criar sala. Se o Windows perguntar sobre a rede, permita o acesso."
ESCOLHA = "Clique numa sala para escolher."
LARGOU = "Essa corrida já largou. Espere a sala abrir de novo."
CHEIA = "Essa sala está cheia."
IP_RUIM = "Use um IP da rede local ou do Radmin."
NO_JOGO = "No jogo: computador do pod > Community > Quick Play. Entrem juntos: a corrida larga 15 segundos depois que os dois estiverem prontos."
SITUACOES = ("Aberta", "Abrindo", "Já largou", "Cheia", "Outra versão: atualizem")
TEXTOS = (TITULO, RADMIN, SEM_REDE, APELIDO, NICK_RUIM, NICK_IGUAL, B_PROCURAR, B_CRIAR, B_IP, B_ENTRAR, B_ENTRAR_IP,
          B_FECHAR, D_CRIAR, B_CPU, D_CPU, B_PISTA, SORTEADA, NENHUM, D_PISTA, B_NIVEL, *(n[0] for n in salas.NIVEIS), D_SEM_SERVIDOR, D_SEM_RADMIN, D_IP, PROCURANDO, NENHUMA, ESCOLHA, LARGOU, CHEIA, IP_RUIM, NO_JOGO,
          *(c[1] for c in COLUNAS), *SITUACOES)
RELER_MS = 500
ESPERA_VAZIA = 6                       # leituras antes de dizer que nao ha sala (3 s)


class JanelaOnline(tk.Toplevel):
    """`jogar(acao, ip, nick, opcoes)` abre o jogo; acao = 'criar' ou 'entrar'; opcoes = o que foi escolhido no Criar sala
    (cpus, pista, nivel: os nomes de salas.ambiente_da_sala)."""

    def __init__(self, app, t, S, jogar, busca=None, ips=None):
        super().__init__(app)
        self.app, self.t, self.jogar = app, t, jogar
        self.withdraw()
        self.title(t(TITULO))
        self.configure(bg=app.BG)
        self.transient(app)
        self.resizable(False, False)
        self.vistas, self.voltas, self._job = [], 0, None
        self.minha = salas.minha_versao()
        self.ip_sala = (salas.redes(ips) or [""])[0]
        pad, larg = S(24), S(590)

        def texto(parent, txt, cor=app.MUTED, fonte=("Segoe UI", 10), **kw):
            return tk.Label(parent, text=t(txt), bg=app.BG, fg=cor, font=fonte, wraplength=larg, justify="left", anchor="w", **kw)

        def titulo(txt):
            tk.Frame(self, bg=app.LINE, height=1).pack(fill="x", padx=pad, pady=(S(12), S(8)))
            texto(self, txt, app.GOLD, ("Segoe UI Black", 13)).pack(fill="x", padx=pad)

        rodape = tk.Frame(self, bg=app.BG)
        rodape.pack(side="bottom", fill="x", padx=pad, pady=(S(6), S(14)))
        ttk.Button(rodape, text=t(B_FECHAR), command=self.fechar).pack(side="right")

        topo = tk.Frame(self, bg=app.BG)
        topo.pack(fill="x", padx=pad, pady=(S(14), S(6)))
        texto(topo, APELIDO, app.FG).pack(side="left")
        self.nick = tk.StringVar(value=app.vals[salas.K_NICK].strip() or salas.nick_sugerido())
        self.nick_ent = ttk.Entry(topo, textvariable=self.nick, width=20)
        self.nick_ent.pack(side="left", padx=(S(10), 0))
        texto(self, RADMIN if self.ip_sala else SEM_REDE, app.FG if self.ip_sala else "#ffb36b").pack(fill="x", padx=pad)

        titulo(B_PROCURAR)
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
        texto(self, NO_JOGO, app.FG).pack(fill="x", padx=pad, pady=(S(4), 0))       # o passo que mais confunde: junto do botao

        titulo(B_CRIAR)
        linha = tk.Frame(self, bg=app.BG)
        linha.pack(fill="x", padx=pad)
        pode = salas.pode_criar()
        self.criar_btn = ttk.Button(linha, text=t(B_CRIAR), style="Gold.TButton", command=self.criar)
        self.criar_btn.pack(side="right")
        if not (pode and self.ip_sala):
            self.criar_btn.state(["disabled"])
        d = texto(linha, D_SEM_SERVIDOR if not pode else D_CRIAR if self.ip_sala else D_SEM_RADMIN)
        d.configure(wraplength=S(420))
        d.pack(side="left", fill="x", expand=True)
        grade = tk.Frame(self, bg=app.BG)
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

        titulo(B_IP)
        linha = tk.Frame(self, bg=app.BG)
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
        self.entrar_btn.state(["!disabled"] if s and salas.situacao(s, self.minha)[1] else ["disabled"])

    def reler(self):
        self._job = None
        self.vistas = self.busca.salas()
        self.voltas += 1
        ids = [s["id"] for s in self.vistas]
        for velho in self.lista.get_children():
            if velho not in ids:
                self.lista.delete(velho)
        for i, s in enumerate(self.vistas):
            txt, pode = salas.situacao(s, self.minha)
            v = (s["nome"], f"{s['jogadores']}/{s['maximo']}", s["versao"] or "?", self.t(txt))
            tags = () if pode else ("fechada",)
            if self.lista.exists(s["id"]):
                self.lista.item(s["id"], values=v, tags=tags)
                self.lista.move(s["id"], "", i)
            else:
                self.lista.insert("", i, iid=s["id"], values=v, tags=tags)
        self.botao()
        self.estado.configure(text=self.t(self.frase()))
        self._job = self.after(RELER_MS, self.reler)

    def frase(self):
        if self.busca.erro == "sem_rede":
            return SEM_REDE
        if self.busca.erro:
            return D_SEM_SERVIDOR
        if not self.vistas:
            return NENHUMA if self.voltas > ESPERA_VAZIA else PROCURANDO
        s = self.escolhida()
        if s is None:
            return ESCOLHA
        if s["estado"] == "corrida":
            return LARGOU
        return CHEIA if s["jogadores"] >= s["maximo"] else ""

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
        if s and salas.situacao(s, self.minha)[1]:
            self.vai("entrar", s["ip"], s["nome"])

    def entrar_ip(self):
        ip = self.ip.get().strip()
        if not core.valid_lan_ip(ip):
            self.erro(IP_RUIM)
            return
        self.vai("entrar", ip)

    def criar(self):
        if self.ip_sala:
            todas = {"cpus": self.cpu_cb.valor(), "pista": self.pista_cb.valor(), "nivel": self.nivel_cb.valor() if self.nivel_cb else ""}
            self.vai("criar", self.ip_sala, opcoes={k: v for k, v in todas.items() if v})

    def fechar(self):
        self.busca.stop()
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        self.destroy()
