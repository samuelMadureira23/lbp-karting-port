"""T-1001: wizard: digital or disc source, the source choice and the path panel.

Part of the launcher core that runs INSIDE the class Wizard of the port's wizard.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
wizard.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def digital(self):
        return self.ans["fonte"] == "digital"

    def empty_msg(self):
        return t("Escolha a pasta do jogo instalado ou o PKG primeiro.") if self.digital() else t("Escolha a pasta ou a ISO do jogo primeiro.")

    def pick_source(self):
        new = self.fonte_var.get()
        if new != self.ans["fonte"]:                   # trocou disco <-> digital: o caminho e a conferencia anteriores nao valem
            self.ans["fonte"] = new
            self.ans["game_dir"], self.ans["game_iso"] = "", None
            self.check_state, self.checked_dir, self.pending_advance = None, None, False
            self.iso_key, self.key_src = None, ""
        for w_ in self.src_box.winfo_children():
            w_.destroy()
        self.path_panel(self.src_box)

    def path_panel(self, f):
        """Caminho + botoes. Disco: Pasta, ISO, Procurar no PC. Digital: Pasta, PKG. A linha da chave/licenca aparece so
        quando a conferencia pede (ISO cifrada; jogo digital sem a licenca ou com a errada)."""
        dig = self.digital()
        row = ttk.Frame(f)
        row.pack(fill="x")
        self.game_var = tk.StringVar(value=self.ans["game_dir"])
        ttk.Entry(row, textvariable=self.game_var, width=56).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text=t("Pasta…"), command=self.pick_game).pack(side="left", padx=(8, 0))
        if dig:
            ttk.Button(row, text=t("PKG…"), command=self.pick_pkg).pack(side="left", padx=(6, 0))
        else:
            ttk.Button(row, text=t("ISO…"), command=self.pick_iso).pack(side="left", padx=(6, 0))
            ttk.Button(row, text=t("Procurar no PC"), command=self.search).pack(side="left", padx=(6, 0))
        ttk.Button(row, text=t("Conferir"), command=self.check_game).pack(side="left", padx=(6, 0))
        self.game_var.trace_add("write", self.on_game_text)
        self.wine_hint = ui_deck.make_wine_hint_label(f, self.app.BG, self.app.MUTED, wraplength=self.app.px(780))
        if self.wine_hint is not None:
            self.wine_hint.pack(anchor="w", fill="x", pady=(6, 0))
        self.key_row = ttk.Frame(f)
        line = ttk.Frame(self.key_row)
        line.pack(fill="x")
        ttk.Label(line, text=t("Licença (.rap)") if dig else t("Chave do disco (.dkey)")).pack(side="left")
        self.key_var = tk.StringVar(value="")
        self.key_entry = ttk.Entry(line, textvariable=self.key_var, width=40, show="•")
        self.key_entry.pack(side="left", padx=8)
        self.key_entry.bind("<Return>", lambda _e: self.use_typed_key())
        ttk.Button(line, text=t("Escolher .rap…") if dig else t("Escolher .dkey…"), command=self.pick_key).pack(side="left")
        ttk.Button(line, text=t("Usar o código") if dig else t("Usar a chave"), command=self.use_typed_key).pack(side="left", padx=6)
        # T-912: o aviso do codigo/chave fica embaixo da linha; nao troca a conferencia do jogo nem esconde a linha
        self.key_msg = tk.Label(self.key_row, text="", bg=self.app.BG, fg=self.app.MUTED, font=ui_deck.ui_font(10, root=self), anchor="w",
                                justify="left", wraplength=self.app.px(800))
        self.key_msg.pack(anchor="w", pady=(2, 0))
        self.key_shown_for = None                      # caminho em que a linha ja apareceu: dali ela nao some mais
        self.key_var.trace_add("write", self.on_key_text)
        self.result = tk.Label(f, text="", bg=self.app.BG, fg=self.app.FG, font=ui_deck.mono_font(10, root=self), anchor="w", justify="left",
                               wraplength=self.app.px(800))
        self.result.pack(anchor="w", pady=(10, 4), fill="x")
        self.progress = ttk.Progressbar(f, mode="determinate", maximum=1000)
        self.cancel_btn = ttk.Button(f, text=t("Cancelar"), command=self.cancel_busy)
        self.show_current_check()
