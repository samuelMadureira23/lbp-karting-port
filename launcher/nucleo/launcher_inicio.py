"""T-1001: home page: busy guard, child processes, close, home build, mods notice, update and Studio checks

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def heavy_busy(self):
        for attr, name in self.HEAVY:
            if self.__dict__.get(attr):
                return name
        return None

    def refuse_if_busy(self, title):
        name = self.heavy_busy()
        if name:
            messagebox.showwarning(title, t("Espere terminar o que está rodando agora: {tarefa}.").format(tarefa=t(name)))
        return bool(name)

    def track_child(self, p):
        """O processo de um passo (cmd -> ninja -> clang-cl): o fechar da janela fecha ele junto (nao fica orfao)."""
        self.__dict__.setdefault("_children", set()).add(p)
        return p

    def untrack_child(self, p):
        self.__dict__.get("_children", set()).discard(p)

    def on_close(self):
        """T-671: fechar com a montagem rodando pergunta antes e fecha os processos dela (antes a compilacao seguia sozinha
        e o proximo PREPARAR montava por cima)."""
        name = self.heavy_busy()
        if self._shc_running():                             # T-980: parar aqui nao perde nada
            if not messagebox.askyesno(t("Fechar"), t("O preparo dos gráficos ainda não terminou. Se fechar agora, ele continua de onde parou quando você abrir o launcher de novo. Fechar?")):
                return
        elif name and not messagebox.askyesno(t("Fechar"), t("Ainda está rodando: {tarefa}. Se fechar agora, ela para no meio e precisa ser feita de novo. Fechar mesmo assim?").format(tarefa=t(name))):
            return
        for p in list(self.__dict__.get("_children", ())):
            core.kill_tree(p.pid)
        self.restart = False
        self.destroy()

    # ------------------------------------------------------------ Inicio
    # ------------------------------------------------------------ Inicio (T-267: no tema do jogo)
    # Fundo, logo e elenco vem do JOGO DO USUARIO (PS3_GAME/PIC1, ICON0, PIC0) e os textos usam a FONTE do jogo dele
    # (game_font: headerfont/normalfont do titlescreen.psarc, chave lida da memoria do ELF). Nada disso vai no pacote.
    # Sem pasta/ELF: visual neutro nosso (degrade azul) e fonte do sistema, no mesmo layout.
    HOME_W, HOME_H = 990, 650
    PANEL_W = 430                   # T-703: era 400 e 'JOGAR COM AMIGOS' passava por cima do filete dourado
    MENU_X, MENU_H = 52, 36         # margem esquerda e altura de linha dos itens do menu
    GOLD, GOLD_HI, INK = "#f6b21b", "#ffd25a", "#14213d"
    WHITE_FILL = ((255, 255, 255), (198, 222, 255))
    GOLD_FILL = ((255, 236, 150), (242, 160, 18))
    CHIP_BG, CHIP_LINE = "#0d2a5c", "#3f6db5"       # botoes pequenos por cima da arte (Atualizar, Relatar problema)

    def build_home(self):
        f = self.home
        self.canvas = c = tk.Canvas(f, width=S(self.HOME_W), height=S(self.HOME_H), highlightthickness=0, bg="#06204a",
                                    takefocus=True)
        c.pack(fill="both", expand=True)
        c.bind("<Configure>", self.place_art)
        c.bind("<FocusIn>", self._focus_home_menu)
        c.bind("<FocusOut>", self._focus_home_menu)
        c.bind("<Up>", self._focus_home_menu)
        c.bind("<Down>", self._focus_home_menu)
        c.bind("<Right>", self._focus_home_chips)
        c.bind("<Return>", self._invoke_home_menu)
        c.bind("<space>", self._invoke_home_menu)
        self._menu_index = None
        self._home_offset = 0
        self._menu_motion = None
        self._menu_hover = None
        self._menu_rows = {}
        self._menu_marker = None
        self._menu_marker_pos = None
        self._menu_marker_alpha = 0
        self.art, self._art_dir, self.fonts, self._img, self._hover = {}, None, {}, {}, {}
        # T-703: estado e recado abaixo de um filete, separados do menu (o estado parecia legenda do ultimo item) e
        # quebrados na largura do painel; o recado desce sozinho quando o estado ocupa mais de uma linha
        text_w = self.PANEL_W - self.MENU_X - 24
        self.status_lbl = _GameText(self, "status", self.MENU_X, 468, 23, max_w=text_w)
        self.play_msg = _GameText(self, "msg", self.MENU_X, 498, 19, max_w=text_w)
        self.status_lbl.push = self.play_msg
        self.keys_hint = _GameText(self, "keys", self.MENU_X, 606, 16, max_w=text_w)
        # T-432: Atualizar fixo no canto do menu, sempre visivel; fica dourado com a versao nova (pedido de 02/11)
        self._latest = None
        bar = tk.Frame(f, bg="#06204a")             # T-656: Atualizar + (so com experimental.on) o seletor de canal ao lado
        bar.place(in_=c, relx=1.0, x=-S(18), y=S(16), anchor="ne")
        self.home_upd_btn = tk.Button(bar, text="⟳  " + t("Atualizar"), command=self.home_update_click,
                                      font=ui_deck.ui_font(10, "semibold", root=self), relief="flat", bd=0, padx=S(14),
                                      pady=S(5), cursor="hand2", highlightthickness=2, highlightcolor=ui_deck.FOCUS_COLOR)
        self.home_upd_btn.pack(side="right")
        if updater.experimental_enabled():            # Dono 12/11: Estavel / Experimental do lado do Atualizar
            self.chan_names = {"normal": t("Estável"), "experimental": t("Experimental")}
            self.chan_var = tk.StringVar(value=self.chan_names[updater.channel()])
            cc = ttk.Combobox(bar, textvariable=self.chan_var, values=list(self.chan_names.values()), state="readonly",
                              width=12, font=ui_deck.ui_font(10, root=self))
            cc.pack(side="right", padx=(0, S(8)), ipady=S(3))
            cc.bind("<<ComboboxSelected>>", self.change_channel)
            self.chan_cb = cc
        # T-703: a versao e uma etiqueta na MESMA cor dos botoes do canto, logo abaixo do Atualizar (era uma caixa de
        # outro azul, colada e desalinhada); os tres botoes pequenos tem a mesma fonte, cor e borda
        self.home_upd_lbl = tk.Label(f, text="v" + updater.installed_version(), font=ui_deck.ui_font(10, root=self),
                                     bg=self.CHIP_BG, fg="#c9d8f0", wraplength=S(420), justify="right", padx=S(8), pady=S(2))   # T-514: frase longa quebra, nao corta
        self.home_upd_lbl.place(in_=c, relx=1.0, x=-S(18), y=S(62), anchor="ne")
        chip = dict(font=ui_deck.ui_font(10, "semibold", root=self), relief="flat", bd=0, cursor="hand2", bg=self.CHIP_BG,
                    fg="white", activebackground=self.GOLD, activeforeground=self.INK, highlightthickness=2,
                    highlightbackground=self.CHIP_LINE, highlightcolor=ui_deck.FOCUS_COLOR)
        self.home_upd_copy = tk.Button(f, text=t("Copiar detalhes"), command=self.copy_update_details, padx=S(10),
                                       pady=S(2), **chip)
        # T-668: Relatar problema sempre a mao, no canto de baixo (monta o pacote de diagnostico; nada e enviado sozinho)
        self.home_report_btn = tk.Button(f, text="⚑  " + t("Relatar problema"), command=self.report_problem, padx=S(12),
                                         pady=S(4), **chip)
        if recursos.ligado("relatar"):                     # manifest "recursos" (nucleo/recursos.py)
            self.home_report_btn.place(in_=c, relx=1.0, rely=1.0, x=-S(18), y=-S(16), anchor="se")
        # T-936 (revisao T-933 L1): era 'Mods' + um '!' solto; o proprio botao diz que esta em construcao
        mods_txt = t("Mods (em breve)") if mods_dialog.UNDER_CONSTRUCTION else t("Mods")
        self.home_mods_btn = tk.Button(f, text=mods_txt, command=self.show_mods, padx=S(14), pady=S(4), **chip)
        if recursos.ligado("mods"):
            self.home_mods_btn.place(in_=c, relx=1.0, rely=1.0, x=-S(18), y=-S(60), anchor="se")
        # T-709 (Dono 14/11): o apelido do online fica sempre visivel no Inicio, numa linha so a esquerda do Atualizar e
        # da mesma altura dele ("Apelido:", o nome em dourado e o botao Mudar apelido); no lugar da aba Online. Segue o
        # Atualizar quando o texto dele cresce (aviso de versao nova); a linha da versao fica ABAIXO, sem tocar nele
        box = self.home_nick_box = tk.Frame(f, bg=self.CHIP_BG, highlightthickness=1, highlightbackground=self.CHIP_LINE)
        self.home_nick_lbl = tk.Label(box, text=t("Apelido") + ":", bg=self.CHIP_BG, fg="#c9d8f0",
                                      font=ui_deck.ui_font(10, root=self))
        self.home_nick_lbl.pack(side="left", padx=(S(10), S(6)))
        self.home_nick_name = tk.Label(box, text="", bg=self.CHIP_BG, font=ui_deck.ui_font(11, "black", root=self))
        self.home_nick_name.pack(side="left", padx=(0, S(8)))
        nick_chip = dict(chip, highlightthickness=2, highlightbackground=self.CHIP_BG)
        self.home_nick_btn = tk.Button(box, text="", command=self.edit_nick, padx=S(10), **nick_chip)
        self.home_nick_btn.pack(side="left", fill="y", padx=(0, 1), pady=1)
        if recursos.ligado("online"):
            self.home_nick_box.place(in_=bar, relx=0.0, rely=0.0, relheight=1.0, x=-S(10), anchor="ne")
        self.opt_vars[("online", "nick")].trace_add("write", self.refresh_nick_chip)
        self._nick_fitting = False
        f.bind("<Configure>", lambda _e: self._fit_soon(), add="+")
        f.bind("<Configure>", self._cap_home_size, add="+")
        self.refresh_nick_chip()
        self._upd_ui(None)
        self.game_var.trace_add("write", self.mark_dirty)
        self.draw_art()

    def _cap_home_size(self, _e=None):
        """T-936 (revisao T-933 L3): maximizada numa tela grande, o Inicio para no tamanho da arte do jogo (o fundo vai ate
        1920x1080) e fica no centro; os botoes dos cantos acompanham (place in_=canvas). Antes o menu ficava preso a
        esquerda, os botoes nos cantos da tela e a arte no meio, com faixas vazias em volta."""
        f = self.home
        mw, mh = max(1920, S(self.HOME_W)), max(1080, S(self.HOME_H))
        px, py = max(0, (f.winfo_width() - mw) // 2), max(0, (f.winfo_height() - mh) // 2)
        if (px, py) != self.__dict__.get("_home_pad"):
            self._home_pad = (px, py)
            self.canvas.pack_configure(padx=px, pady=py)

    def mods_notice(self):
        messagebox.showinfo(t("Mods"), t(mods_dialog.NOTICE), parent=self)

    def show_mods(self):
        if mods_dialog.UNDER_CONSTRUCTION:                 # T-936 (L32): em construcao, so o aviso (sem a tabela apagada)
            self.mods_notice()
            return
        previous = getattr(self, "mods_window", None)
        if previous is not None and previous.winfo_exists():
            previous.lift()
            return
        try:
            manager = mods_manager.Manager.for_play(state=dict(self.st))
        except mods_manager.ModError:
            manager = None
        self.mods_window = mods_dialog.ModsDialog(self, manager, S)

    # ------------------------------------------------------------ Atualizar no menu + aviso ao abrir (T-432)
    def _upd_ui(self, info, failed_msg=None, details=True):
        """Botao e linha do canto conforme a ultima verificacao (info None = nao deu para saber)."""
        self._latest = info
        cur = "v" + updater.installed_version()
        self.home_upd_copy.place_forget()
        if getattr(self, "home_nick_box", None) is not None:
            self._fit_soon()
        if info and info["newer"]:
            self.home_upd_btn.configure(text="⟳  " + t("Atualizar · {v} disponível").format(v=info["tag"]),
                                        bg=self.GOLD, fg=self.INK, activebackground=self.GOLD_HI,
                                        activeforeground=self.INK, highlightbackground=self.GOLD_HI)
            self.home_upd_lbl.configure(text=t("{v} disponível").format(v=info["tag"]) + f"  ({cur})", fg=self.GOLD_HI)
            return
        self.home_upd_btn.configure(text="⟳  " + t("Atualizar"), bg="#0d2a5c", fg="white", activebackground=self.GOLD,
                                    activeforeground=self.INK, highlightbackground="#3f6db5")
        if info:
            self.home_upd_lbl.configure(text=f"{cur} · " + t("Você está na versão mais recente"), fg="#c9d8f0")
        else:
            self.home_upd_lbl.configure(text=failed_msg or cur, fg="#c9d8f0")
            if failed_msg and details:                       # T-532: 'Copiar detalhes' tambem no canto do menu
                self._place_update_copy()

    def _place_update_copy(self):
        self.home_upd_lbl.update_idletasks()
        y = self.home_upd_lbl.winfo_y() + self.home_upd_lbl.winfo_reqheight() + S(6)
        self.home_upd_copy.place(in_=self.canvas, relx=1.0, x=-S(18), y=y, anchor="ne")

    def _check_latest(self, then):
        """Verificacao em segundo plano (so le a API; nao baixa nada); then(info) roda na tela."""
        def run():
            try:
                info = updater.check_latest(lang=i18n.lang())
            except Exception as e:                 # T-678: IncompleteRead/BadStatusLine... prendiam 'Procurando versao nova'
                updater.last_error = ("Não deu para ver se há versão nova (sem internet?).", f"{type(e).__name__}: {e}")
                info = None
            self.log_q.put(("ui", lambda: then(info)))
        self.bg(run)

    def report_callback_exception(self, exc, val, tb):
        """T-678: erro num clique (callback do Tk) ia so para o stderr, que some no pythonw: a tela ficava parada sem
        aviso. Agora vai para o log da aba Preparar e aparece numa janela curta."""
        import traceback
        txt = "".join(traceback.format_exception(exc, val, tb))
        try:
            self.log("[erro na tela] " + txt.rstrip())
        except Exception:
            pass
        print(txt, file=sys.stderr)
        try:
            messagebox.showerror(t("Algo deu errado."), f"{type(val).__name__}: {val}")
        except Exception:
            pass

    def auto_check_update(self):
        """Toda abertura: ve sozinho se ha versao nova; falhou (sem internet, limite da API): so anota no log."""
        self._auto_update_id = None
        if os.environ.get("PORT_UPDATE_CHECK", "1") == "0" or (core.ROOT / ".git").exists():
            return

        def then(info):
            self._upd_ui(info)
            if info is None:
                self.log(self._check_failed_msg(detail=True))
                return
            modstudio_kit.write_available(info)              # T-1021: o Studio avisa sem ir a internet
            if info["newer"] and self.wiz is None:
                self.ask_update(info)
        self._check_latest(then)

    def poll_studio_request(self):
        """T-1021: o Mod Studio mostrou 'versao nova' e a pessoa clicou Atualizar (o Studio ja fechou e deixou o pedido em
        user/pedido_atualizar.json). Vale para o launcher que o Studio abriu e para um que ja estava aberto."""
        if not recursos.ligado("studio"):                  # the port has no Mod Studio: nothing to poll
            return
        self._studio_req_id = self.after(3000, self.poll_studio_request)
        try:
            asked = modstudio_kit.take_update_request()
            asked_studio = modstudio_kit.take_studio_request()
        except Exception:
            return
        if asked_studio:                                   # T-1192: a versao nova do STUDIO (release propria)
            self.log(t("Mod Studio: procurando a versão nova (o Studio reabre sozinho)..."))
            threading.Thread(target=modstudio_kit.update_studio_now, kwargs={"log": self.log}, daemon=True,
                             name="modstudio-pedido").start()
        if not asked:
            return
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except tk.TclError:
            pass
        if self.wiz is None and not self.__dict__.get("_upd_busy"):
            self.check_updates()

    def update_studio_later(self):
        """T-1021: quem ja tem o Studio recebe o da versao deste launcher (depois de uma atualizacao), numa thread."""
        self._studio_upd_id = None
        if not modstudio_kit.STUDIO_PUBLICO or not recursos.ligado("studio"):   # T-1169: v0.7.6 sem o Studio
            return

        def go():
            if modstudio_kit.update_if_installed(log=self.log):
                self.log(t("Mod Studio atualizado para a versão desta atualização."))
        threading.Thread(target=go, daemon=True, name="modstudio-atualizar").start()

    @staticmethod
    def _check_failed_msg(detail=False):
        """T-511: o motivo de verdade (limite do GitHub, antivírus/HTTPS, demora...) em vez de sempre 'sem internet?'."""
        err = updater.last_error
        if not err:
            return t("Não deu para ver se há versão nova (sem internet?).")
        return t(err[0]) + (f"  [{err[1]}]" if detail else "")

    def home_update_click(self):
        if self._latest and self._latest["newer"]:
            self.ask_update(self._latest)
            return
        if (core.ROOT / ".git").exists():
            self._upd_ui(None, t("Esta é a pasta de desenvolvimento (git): atualize pelo git, não pelo launcher."), details=False)
            return
        self.home_upd_lbl.configure(text=t("Procurando versão nova..."))

        def then(info):
            if info is None:
                self.log(self._check_failed_msg(detail=True))
            self._upd_ui(info, self._check_failed_msg())
            if info and info["newer"]:
                self.ask_update(info)
        self._check_latest(then)

    def ask_update(self, info):
        """Aviso 'Atualizacao disponivel' com a versao, as novidades (corpo da release) e Atualizar / Agora nao."""
        old = getattr(self, "upd_dialog", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return
        d = self.upd_dialog = tk.Toplevel(self)
        d.title(t("Atualização disponível"))
        d.configure(bg=self.BG)
        d.transient(self)
        d.resizable(True, True)
        d.bind("<Escape>", lambda _e: d.destroy())
        pad = S(22)
        tk.Label(d, text=t("Atualização disponível"), font=ui_deck.ui_font(16, "black", root=self), bg=self.BG,
                 fg=self.GOLD).pack(anchor="w", padx=pad, pady=(S(18), S(4)))
        tk.Label(d, text=t("Há uma versão nova do port: {new} (você tem {cur}).").format(new=info["tag"], cur=info["current"]),
                 font=ui_deck.ui_font(11, root=self), bg=self.BG, fg=self.FG, wraplength=S(540), justify="left").pack(anchor="w", padx=pad)
        row = tk.Frame(d, bg=self.BG)
        row.pack(side="bottom", fill="x", padx=pad, pady=(S(8), S(18)))
        body = ui_deck.ScrollBox(d, self.BG, scale=S)
        body.pack(fill="both", expand=True, padx=pad, pady=(S(6), 0))
        if info.get("notes"):
            tk.Label(body, text=t("Novidades:"), font=ui_deck.ui_font(10, "semibold", root=self), bg=self.BG,
                     fg=self.GOLD_HI).pack(anchor="w", pady=(S(6), S(2)))
            tk.Label(body, text=info["notes"], justify="left", wraplength=S(540), font=ui_deck.ui_font(10, root=self), bg=self.BG2,
                     fg=self.FG, padx=S(12), pady=S(8), anchor="w").pack(fill="x")
        tk.Label(body, text=t("Quer atualizar agora? O launcher baixa, confere o download e reabre sozinho. Seus saves e "
                              "configurações ficam. Depois o jogo é montado de novo uma vez (de 10 a 30 min; os programas "
                              "são reaproveitados)."), justify="left", wraplength=S(540), font=ui_deck.ui_font(10, root=self),
                 bg=self.BG, fg=self.MUTED).pack(anchor="w", pady=(S(12), S(6)))

        def now():
            d.destroy()
            self.check_updates()
        ok_btn = ttk.Button(row, text=t("Atualizar"), style="Gold.TButton", command=now)
        ok_btn.pack(side="right")
        ttk.Button(row, text=t("Agora não"), command=d.destroy).pack(side="right", padx=S(8))
        ui_deck.fit_dialog(d, self, req_w=S(600), min_w=460, min_h=260, scale=S)
        d.lift()
        d.after_idle(lambda: d.winfo_exists() and ok_btn.focus_set())

    def _text_img(self, text, height, fill, font="headerfont", outline=(10, 22, 56)):
        """PhotoImage do texto na fonte do jogo (cache por texto/estilo); None sem a fonte do jogo."""
        gf = self.fonts.get(font)
        if gf is None or not gf.covers(text):         # T-954: letra que a fonte do jogo nao tem -> fonte do sistema
            return None
        key = (font, text, height, fill, outline)
        if key not in self._img:
            self._img[key] = tk.PhotoImage(data=gf.render(text, height * UI, fill=fill, outline=outline))
        return self._img[key]
