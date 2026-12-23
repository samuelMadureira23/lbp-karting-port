"""T-1001: players row and controller detection, key icons preview.

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def draw_icons_preview(self, *_):
        """Os 3 botoes da opcao escolhida (no Automatico, as 3 familias pequenas: Xbox, PS3, teclado)."""
        c = getattr(self, "icons_preview", None)
        if c is None:
            return
        c.delete("all")
        icon = self.icons_value()
        fams = ("xbox", "playstation", "teclado") if icon == "auto" else (icon,)
        size = S(20) if icon == "auto" else S(26)
        h = int(c.cget("height"))
        cy, x = h // 2, 0
        for gi, fam in enumerate(fams):
            if gi:                                     # um traco fino entre as familias
                x += S(6)
                c.create_line(x, cy - size // 2 + 2, x, cy + size // 2 - 2, fill=self.MUTE_C)
                x += S(7)
            for kind, txt in self._preview_items(fam):
                if kind == "key":
                    font = ui_deck.ui_font(-max(8, int(size * 0.5)), "bold", root=c)
                    w = max(size, tkfont.Font(root=c, font=font).measure(txt) + S(10))
                    c.create_image(x, cy, image=self._preview_img("key", size, w), anchor="w")
                    c.create_text(x + w / 2, cy - 1, text=txt, fill="#ffffff", font=font)
                elif kind == "xbox":
                    w = size
                    c.create_image(x, cy, image=self._preview_img("xbox", size, txt), anchor="w")
                    face = txt in key_preview.XBOX_COLORS
                    font = ui_deck.ui_font(-max(7, int(size * (0.5 if face or len(txt) == 1 else 0.3))), "black", root=c)
                    if face:                           # sombra escura, letra branca (como no jogo)
                        c.create_text(x + w / 2 + 1, cy + 1, text=txt, fill="#202020", font=font)
                    c.create_text(x + w / 2, cy, text=txt, fill="#fafafa" if face else "#1c1c20", font=font)
                else:
                    w = size
                    c.create_image(x, cy, image=self._preview_img("ps", size, txt), anchor="w")
                x += w + S(3)
        c.configure(width=max(1, x))
        self._layout_icons_row()

    def build_players_row(self, f):
        """T-908 (Dono 24/11): quem e o jogador 1..4 ao abrir o jogo ([controles] jogadorN). Automatico = o primeiro
        dispositivo USADO vira o P1 (um controle parado nao segura o lugar). No jogo, F3 > Controles > Jogadores troca na
        hora e tem o Detectar."""
        # T-913 (Dono 25/11): a lista mostra os controles LIGADOS pelo nome (pad_devices.py, mesmas regras do F3);
        # o ini guarda o ID do controle (opt_vars), a caixa mostra o nome (player_combo_vars).
        if getattr(self, "_player_det", None):         # a aba foi remontada no meio de um Detectar
            self._player_det.stop()
        grid = ttk.Frame(f); grid.pack(fill="x", padx=8, pady=(0, 2))
        lab = ttk.Frame(grid)
        lab.grid(row=0, column=0, rowspan=4, sticky="nw", padx=(0, S(8)))
        ttk.Label(lab, text=t("Jogadores")).pack(side="left")
        self.help_players = self._help(lab, self.PLAYERS_HELP)       # T-932: a explicacao foi para o '?'
        self.help_players.btn.pack(side="left", padx=(S(5), 0))
        grid.columnconfigure(4, weight=1)
        self.player_combo_vars, self.player_combos, self.player_btns, self.player_choices = {}, {}, {}, {}
        self.player_seen, self.player_detecting, self._player_det, self._player_det_id = {}, None, None, None
        for n in range(1, 5):
            key = ("controles", f"jogador{n}")
            v = tk.StringVar(value=self.vals.get(key, "auto") or "auto")
            v.trace_add("write", self.mark_dirty)
            if n == 1:
                v.trace_add("write", self.on_p1_change)      # T-932: os nomes da tabela seguem o controle do P1
            self.opt_vars[key] = v
            r, c = n - 1, 1                            # um jogador por linha: o nome inteiro cabe na caixa
            ttk.Label(grid, text=f"{n}", style="Muted.TLabel").grid(row=r, column=c, sticky="e", padx=(0, 2), pady=1)
            cv = tk.StringVar()
            cb = ttk.Combobox(grid, textvariable=cv, state="readonly", width=40,   # T-932: cabe na janela menor
                              postcommand=self.refresh_players)
            cb.grid(row=r, column=c + 1, sticky="w", pady=1)
            cb.bind("<<ComboboxSelected>>", lambda _e, n=n: self.on_player_pick(n))
            b = ttk.Button(grid, text=t("Detectar"), command=lambda n=n: self.start_player_detect(n))
            b.grid(row=r, column=c + 2, sticky="w", padx=(4, 0), pady=1)
            self.player_combo_vars[n], self.player_combos[n], self.player_btns[n] = cv, cb, b
        self.refresh_players()
        self.player_hint = ttk.Label(grid, text="", style="Muted.TLabel", wraplength=S(232), justify="left")
        self.player_hint.grid(row=0, column=4, rowspan=4, sticky="new", padx=(S(14), 0))
        self.player_hint.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(e.width - 4, 120)))
        ttk.Frame(f).pack(pady=(0, 6))
        self._player_hint_default()

    PLAYERS_HELP = ("Automático: o primeiro controle ou teclado usado vira o jogador 1. Detectar: aperte um botão no "
                    "controle (ou uma tecla). A escolha fica gravada pelo controle; se ele estiver desligado, o jogador "
                    "fica no automático. No jogo: F3 > Controles > Jogadores.")

    def _player_hint_default(self):
        """T-932: sem texto parado ao lado dos jogadores (a explicacao esta no '?'); so o recado do Detectar aparece."""
        self.player_hint.configure(text="")

    def refresh_players(self, devs=None):
        """Remonta as 4 listas com os controles ligados agora (ao abrir a lista, ao detectar, ao escolher)."""
        devs = pad_devices.connected_devices() if devs is None else devs
        for d in devs:
            self.player_seen[d.id] = d.product
        vals = {n: self.opt_vars[("controles", f"jogador{n}")].get() for n in range(1, 5)}
        for n in range(1, 5):
            taken = {v for m, v in vals.items() if m != n}
            ch = pad_devices.choices(vals[n], devs, t, taken, self.player_seen)
            self.player_choices[n] = ch
            self.player_combos[n].configure(values=[lbl for lbl, _v in ch])
            if self.player_detecting != n:
                self.player_combo_vars[n].set(next(lbl for lbl, v in ch if v == vals[n]))

    def _set_player(self, n, value):
        """Grava o controle do jogador n; quem tinha esse controle (ou o teclado) fica com o antigo do n (troca, como no F3)."""
        var = self.opt_vars[("controles", f"jogador{n}")]
        if value != "auto":
            for m in range(1, 5):
                other = self.opt_vars[("controles", f"jogador{m}")]
                if m != n and other.get() == value:
                    other.set(var.get())
        if var.get() != value:
            var.set(value)

    def on_player_pick(self, n):
        lbl = self.player_combo_vars[n].get()
        value = next((v for l, v in self.player_choices.get(n, ()) if l == lbl), None)
        if value is not None:
            self._set_player(n, value)
        self.refresh_players()

    def start_player_detect(self, n):
        again = self.player_detecting == n
        self.stop_player_detect()
        if again:                                      # clicar de novo cancela
            return
        if hasattr(self, "cancel_wait"):
            self.cancel_wait()
        devs = pad_devices.connected_devices()
        self.refresh_players(devs)
        self.player_detecting, self._player_det_t = n, 0
        self._player_det = pad_devices.Detector(devs)
        self.player_combo_vars[n].set(t("Aperte um botão..."))
        self.player_btns[n].configure(text=t("Cancelar"))
        self.player_hint.configure(text=t("Aperte um botão no controle que vai ser o jogador {n} (ou uma tecla, para o "
                                          "teclado). Esc ou Cancelar desiste.").format(n=n))
        self.bind("<KeyPress>", self.on_player_detect_key)
        self._player_det_id = self.after(30, self.poll_player_detect)

    def stop_player_detect(self, msg=None):
        n, self.player_detecting = self.player_detecting, None
        if self._player_det_id:
            try:
                self.after_cancel(self._player_det_id)
            except (tk.TclError, ValueError):
                pass
            self._player_det_id = None
        if self._player_det:
            self._player_det.stop()
            self._player_det = None
        if n is None:
            return
        try:
            self.unbind("<KeyPress>")
        except tk.TclError:
            pass
        self.player_btns[n].configure(text=t("Detectar"))
        self.refresh_players()
        if msg:
            self.player_hint.configure(text=msg)
        else:
            self._player_hint_default()

    def poll_player_detect(self):
        self._player_det_id = None
        n, det = self.player_detecting, self._player_det
        if n is None or det is None:
            return
        dev = det.poll()
        if dev is not None:
            self._set_player(n, dev.id)
            self.stop_player_detect(t("Jogador {n}: {nome}.").format(n=n, nome=pad_devices.device_label(dev, t)))
            return
        self._player_det_t += 30
        if self._player_det_t >= 10000:
            self.stop_player_detect(t("Nenhum botão apertado. Clique em Detectar e aperte um botão no controle."))
            return
        self._player_det_id = self.after(30, self.poll_player_detect)

    def on_player_detect_key(self, ev):
        n = self.player_detecting
        if n is None:
            return None
        if ev is not None and getattr(ev, "keysym", "") == "Escape":
            self.stop_player_detect()
            return "break"
        self._set_player(n, "teclado")
        self.stop_player_detect(t("Jogador {n}: {nome}.").format(n=n, nome=t("Teclado")))
        return "break"

    def _show_kind(self):
        """'teclado' (a tabela do teclado) ou o controle dos nomes da tabela (T-932: segue os icones, names_kind)."""
        return "teclado" if getattr(self, "ctrl_table", "controle") == "teclado" else self.names_kind()

    def _pad_name(self, kind, phys):
        """Nome do botao fisico no controle escolhido."""
        if phys in ("up", "down", "left", "right"):
            return f"{t('Direcional')} {controls.ARROWS[phys]}"
        if kind == "ps3":                              # T-936 (L14): os nomes do PS3 (START/SELECT, nao OPTIONS/SHARE)
            return PS3_PHYS.get(phys) or phys.upper()
        k = kind if kind in controls.TYPES else "xbox"
        return controls.phys_label(k, phys)

    def _rows(self):
        """[(chave, funcao legivel, valor)] da lista atual."""
        kind = self._show_kind()
        if kind == "teclado":
            out = []
            for b in controls.KB_BUTTONS:
                name = controls.KB_LABELS.get(b)
                out.append((b, t(name) if name else self.func_name(b), ", ".join(self.kb.get(b, [])) or "—"))
            return out
        return [(fn, self.func_name(fn), self._pad_name(kind, self.ctrl_map[fn])) for fn, _lbl in controls.FUNCS]

    @staticmethod
    def func_name(fn):
        """T-936 (revisao T-933 L15/L16): o nome da funcao no jogo, sem repetir o botao ('Pular', nao 'Pular (X)'; o
        botao ja esta ao lado). Mover leva a seta (sao 4 linhas); botao sem funcao na luta diz isso."""
        lbl = FUNC_EXTRA.get(fn) or dict(controls.FUNCS).get(fn)
        if fn in controls.ARROWS:
            return f"{t(lbl)} {controls.ARROWS[fn]}"
        return t(lbl) if lbl else t("Sem função na luta")

    def build_ctrl_list(self):
        """Duas colunas 'funcao | botao' (o teclado, com 24 linhas, vira duas listas lado a lado)."""
        for w in self.ctrl_list.winfo_children():
            w.destroy()
        self.ctrl_cells = {}
        self._p1_now = False                           # T-932: relê o controle do jogador 1 (nomes da tabela)
        self._paint_table_btns()
        self._show_kb_menu_row()
        self.draw_icons_preview()                      # a tecla/botao novo aparece na previa
        rows = self._rows()
        per_col = -(-len(rows) // 2)                   # T-936 (L19): metade em cada coluna (era 12 + 4 no controle)
        self._ctrl_boxes, self._ctrl_one_col = [], None
        for col in range((len(rows) + per_col - 1) // per_col):
            box = tk.Frame(self.ctrl_list, bg=self.BG)
            box.grid(row=0, column=col, sticky="new", padx=(0, S(14)))
            box.columnconfigure(0, weight=1)
            box.columnconfigure(1, minsize=S(150))     # T-932: a coluna do botao no mesmo lugar de antes
            self._ctrl_boxes.append(box)
            tk.Label(box, text=t("FUNÇÃO NO JOGO"), bg=self.BG, fg=self.MUTE_C,
                     font=ui_deck.ui_font(10, "semibold", root=self),
                     anchor="w").grid(row=0, column=0, sticky="w", padx=(S(10), 0), pady=(0, 4))
            tk.Label(box, text=t("BOTÃO") if self._show_kind() != "teclado" else t("TECLA"), bg=self.BG,
                     fg=self.MUTE_C, font=ui_deck.ui_font(10, "semibold", root=self), anchor="w").grid(
                row=0, column=1, sticky="w", padx=(S(12), 0), pady=(0, 4))
            for r, (key, name, val) in enumerate(rows[col * per_col:(col + 1) * per_col], start=1):
                bg = self.ROW_A if r % 2 else self.ROW_B
                # T-932: sem largura fixa (cortava o nome na janela estreita); a coluna se ajusta ao texto
                fl = tk.Label(box, text=name, bg=bg, fg=self.FG, font=ui_deck.ui_font(11, root=self), anchor="w",
                              padx=S(10), pady=S(3), cursor="hand2")
                vl = tk.Label(box, text=val, bg=bg, fg=self.FG, font=self.value_font(val), anchor="w",
                              padx=S(10), pady=S(3), cursor="hand2")
                fl.grid(row=r, column=0, sticky="nswe")       # T-936: a faixa da linha cheia, mesmo com o simbolo
                vl.grid(row=r, column=1, sticky="nswe")
                ui_deck.make_focusable_link(fl, lambda k=key: self.on_row_click(k), bg=bg)
                fl.bind("<FocusIn>", lambda _e, k=key: self._row_hover(k, True), add="+")
                fl.bind("<FocusOut>", lambda _e, k=key: self._row_hover(k, False), add="+")
                for w in (fl, vl):
                    w.bind("<Button-1>", lambda _e, k=key: self.on_row_click(k))
                    w.bind("<Enter>", lambda _e, k=key: self._row_hover(k, True))
                    w.bind("<Leave>", lambda _e, k=key: self._row_hover(k, False))
                self.ctrl_cells[key] = (fl, vl, bg)
        self._paint_rows()
        self._layout_ctrl_cols()

    PS_SYMBOLS = set("✕○□△")
