"""T-1001: wizard: PC profile step, summary, custom options, answers, skip and finish.

Part of the launcher core that runs INSIDE the class Wizard of the port's wizard.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
wizard.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    # ------------------------------------------------------------ 3 preset
    def step_preset(self, f):
        app = self.app
        self.label(f, t("Marque o que descreve o seu PC. Só liga opções que o launcher já tem; o jogo em si não muda. "
                        "Tudo pode ser mudado depois nas Opções."), muted=True).pack(anchor="w", pady=(0, 6))
        self.preset_vars = {}
        for name in core.preset_order() + (core.PERFIL_PERSONALIZADO,):   # T-1245: no Proton o Steam Deck vem primeiro
            card = tk.Frame(f, bg=app.BG2, padx=app.px(14), pady=app.px(7))
            card.pack(fill="x", pady=4)
            v = tk.IntVar(value=1 if self.ans["perfil"] == name else 0)
            self.preset_vars[name] = v
            title = t("Personalizado") if name == core.PERFIL_PERSONALIZADO else t(PRESET_TEXTO[name][0])
            top = tk.Frame(card, bg=app.BG2)
            top.pack(fill="x")
            cb = tk.Checkbutton(top, text=title, variable=v, command=lambda n=name: self.pick_preset(n), bg=app.BG2, fg=app.FG,
                                selectcolor=app.BG, activebackground=app.BG2, activeforeground=app.GOLD_HI,
                                font=ui_deck.ui_font(12, "semibold", root=self), bd=0)
            ui_deck.focus_style(cb, app.BG2)
            cb.pack(side="left")
            if name == core.PERFIL_PERSONALIZADO:
                ttk.Button(top, text=t("Escolher as opções…"), command=self.open_custom).pack(side="left", padx=12)
                desc = t("Abre uma janela com as opções de imagem e de carregamento para você escolher uma por uma.")
            else:
                desc = t(PRESET_TEXTO[name][1])
            tk.Label(card, text=desc, bg=app.BG2, fg=app.MUTED, font=ui_deck.ui_font(10, root=self), justify="left", anchor="w",
                     wraplength=app.px(780)).pack(anchor="w", padx=22)
        box = tk.Frame(f, bg=app.BG)                   # resumo em 2 colunas: em 1 so, a ultima linha saia cortada no rodape
        box.pack(anchor="w", pady=(8, 0), fill="x")
        self.summary = tk.Label(box, text="", bg=app.BG, fg=app.FG, justify="left", anchor="w",
                                font=ui_deck.ui_font(10, root=self), wraplength=app.px(800))
        self.summary.grid(row=0, column=0, columnspan=2, sticky="w")
        self.summary_cols = []
        for c in range(2):
            lab = tk.Label(box, text="", bg=app.BG, fg=app.FG, justify="left", anchor="nw",
                           font=ui_deck.ui_font(10, root=self), wraplength=app.px(390))
            lab.grid(row=1, column=c, sticky="nw", padx=(0, app.px(24)))
            self.summary_cols.append(lab)
        self.show_summary()

    def summary_text(self):
        """Todo o resumo do passo 3 (titulo + as 2 colunas), para os testes."""
        return "\n".join(w.cget("text") for w in [self.summary] + self.summary_cols if w.cget("text"))

    def pick_preset(self, name):
        if not self.preset_vars[name].get():           # desmarcou: nenhum preset (o botao Preparar jogo desliga)
            self.ans["perfil"] = None
        else:
            for n, v in self.preset_vars.items():
                if n != name:
                    v.set(0)
            self.ans["perfil"] = name
            if name == core.PERFIL_PERSONALIZADO and self.ans["custom"] is None:
                self.open_custom()
        self.show_summary()

    def show_summary(self):
        name = self.ans["perfil"]
        if getattr(self, "finish_btn", None) is not None and self.finish_btn.winfo_exists():
            self.finish_btn.state(["!disabled"] if name else ["disabled"])
        for lab in self.summary_cols:
            lab.configure(text="")
        if not name:
            self.summary.configure(text=t("Marque um preset para seguir."))
            return
        vals, _st = self.result_vals()
        keys = core.PERFIS[name] if name != core.PERFIL_PERSONALIZADO else [   # T-1245: o Deck tem chaves a mais
            (s, k) for s, k, _l, o, _d, _v in core.SETTINGS if s in CUSTOM_SECTIONS and o]
        lines = []
        for sec, key, label, _o, _d, _v in core.SETTINGS:
            if (sec, key) in keys:
                lines.append(f"• {t(label)}: {core.display_value(sec, key, vals[(sec, key)], t)}")
        self.summary.configure(text=t("Vai ficar assim:"))
        half = (len(lines) + 1) // 2
        self.summary_cols[0].configure(text="\n".join(lines[:half]))
        self.summary_cols[1].configure(text="\n".join(lines[half:]))

    def open_custom(self):
        """Personalizado: janela com as opcoes de imagem e de carregamento (as mesmas das paginas Graficos e Carregamento)."""
        app = self.app
        cur = dict(self.base)
        cur.update(self.ans["custom"] or {})
        w = tk.Toplevel(self)
        w.title(t("Personalizado"))
        w.configure(bg=app.BG)
        w.transient(self.winfo_toplevel())
        w.resizable(True, True)
        ui_deck.install_keyboard_nav(w)
        if hasattr(app, "dark"):
            try:
                app.dark(w)
            except Exception:
                pass
        outer = ttk.Frame(w, padding=app.px(16))
        outer.pack(fill="both", expand=True)
        btns = ttk.Frame(outer)
        btns.pack(side="bottom", fill="x", pady=(12, 0))
        box = ui_deck.ScrollBox(outer, app.BG, scale=app.px)
        box.pack(fill="both", expand=True)
        box.columnconfigure(1, weight=1)
        vars_ = {}
        r = 0
        for sec, key, label, opts, _d, _v in core.SETTINGS:
            if sec not in CUSTOM_SECTIONS or not opts:
                continue
            if (sec, key) == ("video", "resolucao_interna"):
                opts = [o for o in opts if o == "720p (1x)" or core.RES_SCALE.get(o)]     # 1080p: o exe ainda nao le
            ttk.Label(box, text=t(label)).grid(row=r, column=0, sticky="w", padx=(0, 16), pady=3)
            v = tk.StringVar(value=core.display_value(sec, key, cur.get((sec, key), _d), t))
            ttk.Combobox(box, textvariable=v, values=[core.display_value(sec, key, o, t) for o in opts], state="readonly",
                         width=30).grid(row=r, column=1, sticky="we", pady=3)
            vars_[(sec, key)] = v
            r += 1

        def ok():
            self.ans["custom"] = {k: core.stored_value(k[0], k[1], v.get(), t) for k, v in vars_.items()}
            self.ans["perfil"] = core.PERFIL_PERSONALIZADO
            for n, v in self.preset_vars.items():
                v.set(1 if n == core.PERFIL_PERSONALIZADO else 0)
            w.destroy()
            self.show_summary()

        def cancel():
            if self.ans["custom"] is None and self.ans["perfil"] == core.PERFIL_PERSONALIZADO:
                self.ans["perfil"] = None
                self.preset_vars[core.PERFIL_PERSONALIZADO].set(0)
            w.destroy()
            self.show_summary()
        ttk.Button(btns, text=t("Cancelar"), command=cancel).pack(side="right", padx=(8, 0))
        ttk.Button(btns, text=t("OK"), style="Gold.TButton", command=ok).pack(side="right")
        w.protocol("WM_DELETE_WINDOW", cancel)
        w.bind("<Escape>", lambda _e: cancel())
        ui_deck.fit_dialog(w, self.winfo_toplevel(), req_w=app.px(560), req_h=app.px(460), min_w=440, min_h=320, scale=app.px)
        self.custom_win = w

    # ------------------------------------------------------------ fim
    def answers(self):
        a = dict(self.ans)
        if a.get("fonte") == "digital":
            a["game_iso"] = None
        if a.get("game_iso"):                          # ISO montada: o jogo e a unidade; a ISO fica para montar de novo
            a["game_dir"] = a.get("mount_root") or a["game_dir"]
        return a

    def result_vals(self):
        return core.wizard_apply(self.app.vals, self.app.st, self.answers())

    def save_language(self, code):
        if not core.save_ui_language(code):
            messagebox.showwarning(t("Idioma"), t("Não consegui gravar o idioma em port_settings.ini (arquivo quebrado ou sem "
                                                  "permissão). O launcher abre no idioma escolhido, mas o jogo pode usar outro."))

    def skip(self):
        """Primeira vez: 'Pular por agora' marca o assistente como feito (nao insiste) e guarda so o idioma e a pasta ja
        conferida; refazer: so cancela."""
        app = self.app
        if self.busy:
            self.cancel_flag = True
            return
        if self.first:
            try:
                app.st[core.WIZARD_DONE] = True
                app.st["idioma_launcher"] = self.ans["idioma"]
                if self.ans["game_dir"].strip() and not self.digital() and not iso.is_iso_path(self.ans["game_dir"]):
                    app.st["game_dir"] = self.ans["game_dir"].strip()
                    app.game_var.set(self.ans["game_dir"].strip())
                core.save_state(app.st)
            except (OSError, configparser.Error) as e:
                messagebox.showerror(t("Não consegui salvar"), str(e))
                return
            self.save_language(self.ans["idioma"])
            app.wizard_closed({"state": app.st, "prepare": False, "skipped": True})
            return
        i18n.set_lang(self.lang0)
        app.wizard_closed(None)

    def finish(self):
        """'Preparar jogo': grava tudo e abre a tela classica do Preparar."""
        app = self.app
        vals, st = self.result_vals()
        try:
            for k, var in app.opt_vars.items():
                if vals[k] != self.base.get(k):                # so o que o assistente mudou: edicoes nao salvas de outras paginas ficam
                    var.set(core.display_value(k[0], k[1], vals[k], t))
            app.game_var.set(st.get("game_dir", ""))
            if self.digital() and self.rap is not None:
                digital.save_rap(self.rap)                     # a licenca da pessoa: user/licenca, no PC dela
                self.rap = None
            app.st.update(st)
            if "game_iso" not in st:
                app.st.pop("game_iso", None)
            if app.save_all() is False:                         # T-514: o save_all ja mostrou o erro; o assistente fica aberto
                return
        except (OSError, configparser.Error) as e:
            messagebox.showerror(t("Não consegui salvar"), str(e))
            return
        if st.get("idioma_launcher") != self.lang0 or i18n.lang() != self.lang0:
            self.save_language(st["idioma_launcher"])
        app.wizard_closed({"vals": vals, "state": st, "prepare": True})
