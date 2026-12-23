"""T-1001: controls page: keyboard menu row, device kind per player, table and preview images

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def build_kb_menu_row(self, f):
        """T-924 (Dono 25/11): o teclado de menu ([controles] teclado_menu). Ligado: nos menus, na pausa e no resultado
        Enter confirma e Esc volta; na luta, as teclas de luta. O F3 (Controles > Jogadores) tem a mesma opcao."""
        key = ("controles", "teclado_menu")
        row = ttk.Frame(f)
        self.kb_menu_row = row
        ttk.Label(row, text=t("Teclado no menu")).pack(side="left")
        self.help_kb_menu = self._help(row, "Nos menus, na pausa e no resultado: setas/WASD navegam, Enter confirma, "
                                            "Esc volta, Tab é o START. Na luta, as teclas de luta.")
        self.help_kb_menu.btn.pack(side="left", padx=(S(5), 0))
        v = tk.StringVar(value=core.display_value(*key, self.vals.get(key, "liga"), t))
        v.trace_add("write", self.mark_dirty)
        self.opt_vars[key] = v
        opts = next(s[3] for s in core.SETTINGS if (s[0], s[1]) == key)
        self.kb_menu_combo = ttk.Combobox(row, textvariable=v, values=[core.display_value(*key, o, t) for o in opts],
                                          state="readonly", width=26)
        self.kb_menu_combo.pack(side="left", padx=8)

    # ------------------------------------------------------------ T-932: previa dos icones e nomes da tabela
    def icons_value(self):
        """O [controles] icones escolhido agora na tela (auto | teclado | xbox | playstation)."""
        key = ("controles", "icones")
        v = self.opt_vars.get(key)
        return core.stored_value(*key, v.get(), t) if v is not None else self.vals.get(key, "auto") or "auto"

    @staticmethod
    def kind_of_device(dev_id):
        """'xbox' | 'ds4' | 'ds5' pelo ID do controle (pad_devices): XInput = Xbox; Sony pelo PID; outro HID = os
        nomes do PS3 (o jogo mostra os icones do PS3 nele)."""
        if str(dev_id).startswith("xinput:"):
            return "xbox"
        vp = pad_devices.id_vid_pid(dev_id)
        if vp and vp[0] == controls.SONY_VID:
            return controls.SONY_PIDS.get(vp[1], "ds4")
        return "ds4"

    def _p1_kind(self):
        """O tipo do controle do jogador 1 (lido uma vez por montagem da tabela): o escolhido em Jogadores; no
        Automatico, o primeiro controle ligado (a ordem do jogo); Teclado ou nenhum ligado = None."""
        if "_p1_now" not in self.__dict__ or self._p1_now is False:
            key = ("controles", "jogador1")
            v = self.opt_vars[key].get() if key in self.opt_vars else self.vals.get(key, "auto")
            k = None
            if v and v not in ("auto", "teclado"):
                k = self.kind_of_device(v)
            elif v != "teclado":
                try:
                    devs = pad_devices.connected_devices()
                except (OSError, AttributeError, ValueError):
                    devs = []
                k = self.kind_of_device(devs[0].id) if devs else None
            self._p1_now = k
        return self._p1_now

    def names_kind(self):
        """De que controle sao os nomes da tabela (coordenador #11302/#11306): Xbox e PS3 seguem os icones;
        Automatico/Teclado = o controle do jogador 1, senao Xbox. T-936 (revisao T-933 L14): 'ps3' = os nomes do PS3
        (os simbolos, START, SELECT), os mesmos da previa e do jogo; antes um DualShock mostrava OPTIONS/SHARE na tabela
        e START/SELECT na coluna da funcao."""
        icon, p1 = self.icons_value(), self._p1_kind()
        if icon == "xbox":
            return "xbox"
        if icon == "playstation" or p1 in ("ds4", "ds5"):
            return "ps3"
        return "xbox"

    def on_p1_change(self, *_):
        """Trocou o jogador 1: os nomes da tabela acompanham (fora do meio de um 'aperte o botao')."""
        if hasattr(self, "ctrl_cells") and not getattr(self, "ctrl_wait", None):
            self.build_ctrl_list()

    def on_icons_change(self, *_):
        """Trocou os icones: a previa e os nomes da tabela acompanham; Teclado abre a tabela do teclado, Xbox/PS3 a do
        controle."""
        self.draw_icons_preview()
        if not hasattr(self, "ctrl_cells"):
            return
        icon = self.icons_value()
        want = "teclado" if icon == "teclado" else "controle" if icon in ("xbox", "playstation") else self.ctrl_table
        self.set_ctrl_table(want)

    def set_ctrl_table(self, which):
        self.ctrl_table = "teclado" if which == "teclado" else "controle"
        self.cancel_wait()
        self.build_ctrl_list()

    def _show_kb_menu_row(self):
        """T-936 (L17): a linha 'Teclado no menu' aparece so com a tabela do Teclado, logo abaixo do seletor."""
        row = self.__dict__.get("kb_menu_row")
        if row is None:
            return
        if self.ctrl_table == "teclado":
            if not row.winfo_manager():
                row.pack(fill="x", padx=8, pady=(0, 6), after=self._table_bar)
        elif row.winfo_manager():
            row.pack_forget()

    def _paint_table_btns(self):
        for k, b in getattr(self, "table_btns", {}).items():
            on = k == self.ctrl_table
            b.configure(bg=self.SEL_C if on else self.ROW_B, fg=self.FG if on else self.MUTED)

    def _preview_items(self, fam):
        """[(tipo, texto)] dos 3 botoes da previa numa familia de icones, como o jogo desenha."""
        out = []
        cmap = getattr(self, "ctrl_map", None) or controls.DEFAULT_MAP
        kb = getattr(self, "kb", None) or {}
        for fn in self.PREVIEW_FUNCS:
            if fam == "xbox":                          # o botao do Xbox que aperta a funcao ([controle] remapeado)
                out.append(("xbox", key_preview.XBOX_OF_PHYS.get(cmap.get(fn, controls.DEFAULT_MAP[fn]), "?")))
            elif fam == "playstation":                 # os icones do proprio jogo: sempre o simbolo da funcao
                out.append(("ps", fn))
            else:                                      # a tecla principal da funcao (keymap.ini)
                out.append(("key", key_preview.key_text((kb.get(fn) or [""])[0])))
        return out

    def _preview_img(self, kind, size, arg):
        cache = self.__dict__.setdefault("_kp_imgs", {})
        k = (kind, size, arg)
        if k not in cache:
            png = (key_preview.xbox_button(size, arg) if kind == "xbox" else key_preview.ps_button(size, arg)
                   if kind == "ps" else key_preview.key_cap(arg, size))
            cache[k] = tk.PhotoImage(master=self.icons_preview, data=png)
        return cache[k]
