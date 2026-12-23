"""T-1001: online page: LAN/internet fields, nickname chip and editor, my IP, confirm dialog

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    # ------------------------------------------------------------ jogar
    # ------------------------------------------------------------ Online (T-411)
    def online_fields(self):
        return [self.opt_vars[k].get().strip() for k in online.KEYS]          # apelido, IP do amigo, meu IP

    def build_online_vars(self):
        """T-709 (Dono 14/11): a aba Online saiu das Opcoes. Apelido (botao do Inicio) e IPs (Avancado) guardam os
        valores aqui, como as outras opcoes, e vao ao ini pelo save_all."""
        for sec, key, _label, _opts, _default, _var in core.SETTINGS:
            if sec == "online":
                v = tk.StringVar(value=core.display_value(sec, key, self.vals[(sec, key)], t))
                v.trace_add("write", self.mark_dirty)
                self.opt_vars[(sec, key)] = v

    def refresh_online_warn(self):
        """Erros dos IPs (so no Avancado); o apelido invalido e tratado na janela do Inicio."""
        _nick, amigo, meu = self.online_fields()
        sv = self.opt_vars[online.SALAS_KEY].get().strip() if online.SALAS_KEY in self.opt_vars else ""
        bad = [t(p) for p in online.problems("Aaa", meu, amigo, sv)] if (amigo or meu or sv) else []
        if getattr(self, "online_warn", None) is not None and self.online_warn.winfo_exists():
            self.online_warn.configure(text="\n".join(bad))
            (self.online_warn.grid if bad else self.online_warn.grid_remove)()     # T-936 (L28)

    # ------------------------------------------------------------ apelido no Inicio (T-709)
    def nick_chip_text(self):
        """(nome mostrado, cor, texto do botao): sem apelido valido, 'Sem apelido' em cor de aviso."""
        nick = self.opt_vars[("online", "nick")].get().strip()
        if core.valid_nick(nick):
            return nick, self.GOLD_HI, t("Mudar apelido")
        return t("Sem apelido"), "#ffb36b", t("Definir apelido")

    def refresh_nick_chip(self, *_):
        name = getattr(self, "home_nick_name", None)
        if name is not None and name.winfo_exists():
            txt, color, btn = self.nick_chip_text()
            name.configure(text=txt, fg=color)
            self.home_nick_btn.configure(text=btn)
            self._fit_soon()

    def _fit_soon(self):
        """Um unico ajuste do painel do apelido por vez (e cancelado no destroy)."""
        if getattr(self, "_fit_job", None) is None:
            self._fit_job = self.after_idle(self._fit_run)

    def _fit_run(self):
        self._fit_job = None
        self.fit_nick_box()

    def fit_nick_box(self):
        """O painel do apelido nunca passa do filete dourado do menu: sem espaco esconde o rotulo 'Apelido:', e sem
        espaco ainda corta o nome com '...' (o nome completo continua no ini e no botao Mudar apelido)."""
        box, name = getattr(self, "home_nick_box", None), getattr(self, "home_nick_name", None)
        if box is None or not box.winfo_exists() or self._nick_fitting:
            return
        self._nick_fitting = True
        try:
            full, _color, _btn = self.nick_chip_text()   # _btn: o texto inteiro do botao (o lapis e so sem espaco)
            lbl = self.home_nick_lbl
            if not lbl.winfo_manager():
                lbl.pack(side="left", padx=(S(10), S(6)), before=name)
            name.configure(text=full)
            name.pack_configure(padx=(0, S(8)))
            self.home_nick_btn.configure(text=_btn)
            self.update_idletasks()
            bar = self.home_upd_btn.master
            avail = bar.winfo_x() - self.canvas.winfo_x() - S(10) - S(self.PANEL_W) - S(8)   # T-936: o Inicio pode estar centrado
            if avail <= S(120):
                return                                     # janela ainda sem tamanho
            if box.winfo_reqwidth() > avail:               # T-936 (L2): primeiro o botao vira um lapis
                self.home_nick_btn.configure(text="✎")
                self.update_idletasks()
            if box.winfo_reqwidth() > avail:               # depois sai o 'Apelido:', mas o nome guarda a margem
                lbl.pack_forget()
                name.pack_configure(padx=(S(10), S(8)))
                self.update_idletasks()
            n = len(full)
            while box.winfo_reqwidth() > avail and n > 3:
                n -= 1
                name.configure(text=full[:n] + "…")
                self.update_idletasks()
        finally:
            self._nick_fitting = False

    def edit_nick(self):
        """Janela pequena: valida (core.valid_nick), salva no ini e mostra o erro sem fechar se o apelido nao servir."""
        var = self.opt_vars[("online", "nick")]
        w = tk.Toplevel(self)
        w.title(t("Apelido"))
        w.configure(bg=self.BG)
        w.resizable(True, True)
        w.transient(self)
        tk.Label(w, text=t("Seu apelido no online (o nome que os outros jogadores veem):"), bg=self.BG, fg=self.FG,
                 font=ui_deck.ui_font(11, root=self), wraplength=S(380), justify="left").pack(padx=S(20), pady=(S(18), S(8)), anchor="w")
        ev = tk.StringVar(value=var.get().strip() or online.default_nick())
        ent = ttk.Entry(w, textvariable=ev, width=28)
        ent.pack(padx=S(20), anchor="w")
        err = tk.Label(w, text="", bg=self.BG, fg="#ff8a8a", font=ui_deck.ui_font(10, root=self), wraplength=S(380), justify="left")
        err.pack(padx=S(20), pady=(S(6), 0), anchor="w")
        self._nick_dlg = (w, ev, err)

        def ok(_e=None):
            nick = ev.get().strip()
            if not core.valid_nick(nick):
                err.configure(text=t("Apelido inválido: 3 a 16 letras, números, - ou _, começando por letra."))
                return
            var.set(nick)
            if self.save_all() is not False:
                self.refresh_nick_chip()
                w.destroy()
        self._nick_ok = ok
        row = ttk.Frame(w)
        row.pack(padx=S(20), pady=(S(12), S(16)), anchor="e")
        ttk.Button(row, text=t("Cancelar"), command=w.destroy).pack(side="right", padx=(S(8), 0))
        ttk.Button(row, text=t("Salvar"), style="Gold.TButton", command=ok).pack(side="right")
        ent.bind("<Return>", ok)
        w.bind("<Escape>", lambda _e: w.destroy())
        ui_deck.fit_dialog(w, self, min_w=380, min_h=170, scale=S)
        try:
            w.grab_set()
        except tk.TclError:
            pass
        ent.focus_set()
        ent.select_range(0, "end")

    def detect_my_ip(self):
        ip = online.detect_my_ip()
        if ip:
            self.opt_vars[("online", "meu_ip")].set(ip)
        else:
            messagebox.showwarning(t("Online"), t("Não achei o IP da rede local nem de uma VPN de jogos (LAN virtual). Ligue a VPN e digite o seu IP."))

    def confirm(self, title, msg, yes, no=None, alt=None, perigo=False):
        """T-529 (item 6): pergunta com os botoes no idioma do launcher (o Sim/Nao do Windows segue o idioma do sistema).
        T-1127: perigo=True (autorizar codigo) tira o destaque do "sim" e poe o foco no "nao": Enter sem ler nao autoriza."""
        res = {"ok": False}
        w = tk.Toplevel(self)
        w.title(title)
        w.configure(bg=self.BG)
        w.resizable(True, True)
        w.transient(self)
        tk.Label(w, text=msg, bg=self.BG, fg=self.FG, font=ui_deck.ui_font(11, root=self), wraplength=S(420), justify="left").pack(
            padx=S(20), pady=(S(18), S(12)), anchor="w")
        row = ttk.Frame(w)
        row.pack(padx=S(20), pady=(0, S(16)), anchor="e")

        def done(v):
            res["ok"] = v
            w.destroy()
        yes_btn = ttk.Button(row, text=yes, style="TButton" if perigo else "Gold.TButton", command=lambda: done(True))
        yes_btn.pack(side="left", padx=(0, 8))
        if alt:                                            # T-666 (item 1): 2a acao (ex.: Baixar de novo / Como resolver)
            ttk.Button(row, text=alt[0], command=lambda: done("alt")).pack(side="left", padx=(0, 8))
        no_btn = ttk.Button(row, text=no or t("Agora não"), style="Gold.TButton" if perigo else "TButton", command=lambda: done(False))
        no_btn.pack(side="left")
        w.protocol("WM_DELETE_WINDOW", lambda: done(False))
        w.bind("<Escape>", lambda _e: done(False))
        ui_deck.fit_dialog(w, self, min_w=380, min_h=150, scale=S)
        w.grab_set()
        w.after_idle(lambda: w.winfo_exists() and (no_btn if perigo else yes_btn).focus_set())
        self.wait_window(w)
        if res["ok"] == "alt":
            alt[1]()
            return False
        return res["ok"]
