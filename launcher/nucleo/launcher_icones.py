"""T-1001: help tips, Proton pad row and key icon rows.

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def _help(self, parent, text):
        """O '?' com a dica (T-932); devolve o _HelpTip (o botao e .btn)."""
        return _HelpTip(parent, t(text), bg=self.BG)

    def build_proton_pad_row(self, f):
        sec, key = "controles", "proton_pad"
        row = ttk.Frame(f)
        row.pack(fill="x", padx=8, pady=(4, 6))
        ttk.Label(row, text=t("Entrada no Wine/Proton")).pack(side="left")
        tip = self._help(row, "Automático usa XInput quando há um controle XInput conectado. Escolha Somente HID para usar controles HID.")
        tip.btn.pack(side="left", padx=(S(5), 0))
        value = tk.StringVar(value=core.display_value(sec, key, self.vals.get((sec, key), "auto"), t))
        value.trace_add("write", self.mark_dirty)
        self.opt_vars[(sec, key)] = value
        opts = next(s[3] for s in core.SETTINGS if s[:2] == (sec, key))
        ttk.Combobox(row, textvariable=value, state="readonly", width=26,
                     values=[core.display_value(sec, key, opt, t) for opt in opts]).pack(side="left", padx=8)

    def build_key_icons_row(self, f):
        """T-916 (Dono 25/11, pedido de um jogador) + T-926: no jogo, os icones de botao do PS3 viram as teclas do
        teclado ou os botoes do controle do Xbox 360 ([controles] icones). O F3 (Controles) tem a mesma opcao e troca na hora.
        T-932: ao lado, a previa com 3 botoes como ficam no jogo (no Automatico, as 3 familias pequenas)."""
        key = ("controles", "icones")
        row = ttk.Frame(f); row.pack(fill="x", padx=8, pady=(4, 6))
        ttk.Label(row, text=t("Ícones de botão no jogo")).grid(row=0, column=0, sticky="w")
        self.help_icons = self._help(row, "Automático: o jogo mostra os botões do que você usou por último: as teclas "
                                          "no teclado, os do Xbox 360 num controle Xbox, os do PS3 num DualShock ou DualSense.")
        self.help_icons.btn.grid(row=0, column=1, padx=(S(5), 0))
        v = tk.StringVar(value=core.display_value(*key, self.vals.get(key, "auto"), t))
        v.trace_add("write", self.mark_dirty)
        v.trace_add("write", self.on_icons_change)
        self.opt_vars[key] = v
        opts = next(s[3] for s in core.SETTINGS if (s[0], s[1]) == key)
        self.key_icons_combo = ttk.Combobox(row, textvariable=v, values=[core.display_value(*key, o, t) for o in opts],
                                            state="readonly", width=28)
        self.key_icons_combo.grid(row=0, column=2, padx=8, sticky="w")
        self.icons_preview = tk.Canvas(row, width=S(120), height=S(30), bg=self.BG, highlightthickness=0, bd=0)
        self.icons_preview.grid(row=0, column=3, padx=(S(4), 0), sticky="w")
        self._icons_row = row
        row.bind("<Configure>", self._layout_icons_row)
        self.draw_icons_preview()

    def _layout_icons_row(self, *_):
        """T-932: a previa ao lado da caixa; na janela estreita, logo abaixo dela (nada cortado)."""
        row, c = getattr(self, "_icons_row", None), getattr(self, "icons_preview", None)
        if row is None or c is None or not c.grid_info():
            return
        need = sum(w.winfo_reqwidth() for w in row.grid_slaves() if w is not c) + c.winfo_reqwidth() + S(30)
        below = 1 < row.winfo_width() < need
        if below != (int(c.grid_info().get("row", 0)) == 1):
            c.grid_configure(row=1 if below else 0, column=2 if below else 3, pady=(S(2), 0) if below else 0,
                             padx=8 if below else (S(4), 0))
