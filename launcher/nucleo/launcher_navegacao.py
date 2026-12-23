"""T-1001: home/options navigation, keyboard focus, sidebar, state colours and theme.

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def show_home(self):
        self.opts.pack_forget()
        self.home.pack(fill="both", expand=True)
        self.after_idle(self._focus_home_default)

    def _focus_home_default(self):
        try:
            if self.winfo_exists() and self.wiz is None and self.home.winfo_ismapped():
                self.canvas.focus_set()
        except tk.TclError:
            pass

    def show_opts(self, page=None):
        self.home.pack_forget()
        self.opts.pack(fill="both", expand=True)
        self.select_page(page or self.cur_page or PAGES[0])
        self.after_idle(self._focus_opts_default)

    def _focus_opts_default(self):
        try:
            if self.winfo_exists() and self.wiz is None and self.opts.winfo_ismapped():
                self.side.focus_set()
        except tk.TclError:
            pass

    def _step_sidebar(self, delta):
        idx = PAGES.index(self.cur_page) if self.cur_page in PAGES else 0
        self.select_page(PAGES[(idx + delta) % len(PAGES)])
        self.side.focus_set()
        return "break"

    def _focus_page_content(self):
        page = self.pages.get(self.cur_page)
        if page is not None:
            items = ui_deck.focusable_widgets(page)
            if items:
                items[0].focus_set()
                ui_deck.scroll_into_view(items[0])
                return "break"
        return None

    def _on_root_escape(self, event=None):
        if event is not None and event.widget.winfo_toplevel() is not self:
            return None
        if getattr(self, "ctrl_wait", None) is not None or getattr(self, "player_detecting", None) is not None:
            return None
        if self.wiz is not None:
            self.wiz.on_escape()
            return "break"
        if self.opts.winfo_ismapped():
            self.save_all()
            self.show_home()
            return "break"
        return None

    # ------------------------------------------------------------ Opcoes no tema do jogo (T-267)
    BG, BG2, FG, MUTED = "#071a3d", "#0d2a5c", "#e8f0ff", "#9db3d6"
    OK_C = "#7dff8a"
    SIDE_W = 250
    STATE_COLORS = {"ativo": "#7dff8a", "próximo build": "#ffd25a", "em breve": "#9db3d6"}
    # T-666 (item 15): a coluna de estado em palavras de quem joga ('ativo' e o normal: nao mostra nada)
    STATE_WORDS = {"ativo": "", "próximo build": "depois de Montar de novo", "em breve": "ainda não"}
    ROW_A, ROW_B, HOVER_C, SEL_C, MUTE_C = "#0d2a5c", "#0a2250", "#1a4a8f", "#1e5bb5", "#9db3d6"
    LINE, LINE_HI, OFF_C = "#1f4a8c", "#3f7fd8", "#5f7399"     # T-703: filete/borda, borda em foco, texto desligado

    def _btn_skin(self, st, style, radius, normal, hover, pressed, disabled, parent=None, focus_color=None):
        """T-703: botao com cantos arredondados. Cada estado e uma imagem pequena (fundo, borda) que o ttk estica pelo
        meio (9-slice); os cantos sao transparentes, entao o 'background' do estilo e a cor de quem esta atras."""
        r = S(radius)
        fcol = focus_color or ui_deck.FOCUS_COLOR
        focus = (normal[0], fcol)
        focus_hover = (hover[0], fcol)
        # T-738: meio largo (SKIN_MID) para o ttk ladrilhar poucos pedacos; width/height = o tamanho antigo (2r+3),
        # senao o tamanho da imagem vira o minimo do botao e todos cresceriam
        imgs = [tk.PhotoImage(master=self, data=ui_png(rrect_png, 2 * r + 3, r, *colors, mid=SKIN_MID, border_w=bw))
                for colors, bw in ((normal, 1), (hover, 1), (pressed, 1), (disabled, 1), (focus, 2), (focus_hover, 2))]
        self._skin += imgs                                  # o Tk so guarda o nome: sem referencia a imagem some
        elem = f"{style}.skin"
        if elem not in st.element_names():
            st.element_create(elem, "image", imgs[0], ("disabled", imgs[3]), ("pressed", imgs[2]),
                              ("focus", "active", imgs[5]), ("focus", imgs[4]), ("active", imgs[1]),
                              border=r + 1, padding=0, sticky="nsew",     # sem padding=0 a borda vira margem interna
                              width=2 * r + 3, height=2 * r + 3)
        st.layout(style, [(elem, {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
        st.configure(style, background=parent or self.BG, borderwidth=0, focusthickness=0)
        # o 'clam' troca o fundo para cinza-claro no estado ativo: atras dos cantos fica sempre a cor de quem esta atras
        st.map(style, background=[(s, parent or self.BG) for s in ("disabled", "pressed", "active")])

    def apply_theme(self):
        """ttk escuro, nas cores da UI do jogo (azul-marinho, dourado, azul de selecao)."""
        ui_deck.apply_base_fonts(self)
        ui_deck.install_keyboard_nav(self)
        st = ttk.Style(self)
        st.theme_use("clam")
        bg, bg2, fg = self.BG, self.BG2, self.FG
        gold, off = (self.GOLD, None), ("#5a5030", None)
        self._skin = []
        st.configure(".", background=bg, foreground=fg, fieldbackground=bg2, bordercolor="#1d3f7a", lightcolor=bg2,
                     darkcolor=bg, troughcolor=bg2, font=ui_deck.ui_font(10, root=self))
        st.configure("TFrame", background=bg)
        st.configure("TLabel", background=bg, foreground=fg, font=ui_deck.ui_font(11, root=self))
        st.configure("Muted.TLabel", foreground=self.MUTED, font=ui_deck.ui_font(10, root=self))
        # T-870 (issue #8): o link 'Montar de novo' ao lado do aviso 'depois de Montar de novo', na coluna de estado
        st.configure("Link.TLabel", background=bg, foreground=self.GOLD_HI,
                     font=ui_deck.ui_font(10, "semibold", underline=True, root=self))
        st.configure("Warning.TLabel", background="#152849", foreground="#f0d79f",
                     font=ui_deck.ui_font(10, root=self), padding=(S(9), S(6)))
        st.configure("Card.TFrame", background=bg2, borderwidth=1, relief="solid")
        st.configure("Card.TLabel", background=bg2)
        st.configure("Muted.Card.TLabel", background=bg2, foreground=self.MUTED, font=ui_deck.ui_font(10, root=self))
        # T-703: tres pesos de botao em vez de dois retangulos chapados: principal (dourado), comum (azul com borda) e
        # discreto (so texto, para 'Avancado: mostrar detalhes'); todos com passar-o-mouse, apertado e desligado
        self._btn_skin(st, "TButton", 5, ("#123468", self.LINE), ("#1e5bb5", self.LINE_HI), ("#0e2a57", self.LINE),
                       ("#0c2247", "#16305c"))
        st.configure("TButton", foreground=fg, padding=(14, 7), font=ui_deck.ui_font(10, "semibold", root=self))
        st.map("TButton", foreground=[("disabled", self.OFF_C), ("active", "white")])
        st.configure("Tool.TButton", padding=(6, 5))        # o mesmo botao com menos margem (grade de 4 no Preparar)
        self._btn_skin(st, "Gold.TButton", 5, gold, (self.GOLD_HI, None), ("#d9980f", None), off, focus_color=ui_deck.FOCUS_GOLD)
        st.configure("Gold.TButton", foreground=self.INK, font=ui_deck.ui_font(11, "black", root=self), padding=(18, 7))
        st.map("Gold.TButton", foreground=[("disabled", "#2a2a2a"), ("active", self.INK)])
        self._btn_skin(st, "Big.TButton", 7, gold, (self.GOLD_HI, None), ("#d9980f", None), off, focus_color=ui_deck.FOCUS_GOLD)
        st.configure("Big.TButton", foreground=self.INK, font=ui_deck.ui_font(16, "black", root=self), padding=(46, 9))
        st.map("Big.TButton", foreground=[("disabled", "#2a2a2a"), ("active", self.INK)])
        self._btn_skin(st, "Ghost.TButton", 5, (bg, None), (bg2, self.LINE), ("#0a2250", self.LINE), (bg, None))
        st.configure("Ghost.TButton", foreground=self.MUTED, padding=(10, 6), font=ui_deck.ui_font(10, "semibold", root=self))
        st.map("Ghost.TButton", foreground=[("disabled", self.OFF_C), ("active", "white")])
        # linha de lista (Avancado): retangulo chapado, texto a esquerda, dentro de um quadro com filetes
        self._btn_skin(st, "Row.TButton", 0, (bg2, None), (self.HOVER_C, None), (self.SEL_C, None), (bg2, None), parent=bg2)
        st.configure("Row.TButton", foreground=fg, anchor="w", padding=(14, 6), font=ui_deck.ui_font(10, root=self))
        st.map("Row.TButton", foreground=[("disabled", self.OFF_C), ("active", "white")])
        # os mesmos botoes dentro de uma caixa na cor BG2 (a pergunta do Preparar): so muda a cor atras dos cantos
        self._btn_skin(st, "Card.TButton", 5, ("#123468", self.LINE), ("#1e5bb5", self.LINE_HI), ("#0e2a57", self.LINE),
                       ("#0c2247", "#16305c"), parent=bg2)
        st.configure("Card.TButton", foreground=fg, padding=(14, 7), font=ui_deck.ui_font(10, "semibold", root=self))
        st.map("Card.TButton", foreground=[("disabled", self.OFF_C), ("active", "white")])
        self._btn_skin(st, "CardGold.TButton", 5, gold, (self.GOLD_HI, None), ("#d9980f", None), off, parent=bg2,
                       focus_color=ui_deck.FOCUS_GOLD)
        st.configure("CardGold.TButton", foreground=self.INK, font=ui_deck.ui_font(11, "black", root=self), padding=(18, 7))
        st.map("CardGold.TButton", foreground=[("disabled", "#2a2a2a"), ("active", self.INK)])
        # campos: borda de 1 px sem relevo (o 'clam' desenha um chanfro claro/escuro), seta maior, borda clara em foco
        st.configure("TCombobox", fieldbackground=bg2, background=bg2, foreground=fg, arrowcolor=self.GOLD,
                     bordercolor=self.LINE, lightcolor=bg2, darkcolor=bg2, arrowsize=S(14),
                     selectbackground=bg2, selectforeground=fg, padding=5)
        st.map("TCombobox", fieldbackground=[("readonly", bg2)], foreground=[("disabled", self.OFF_C), ("readonly", fg)],
               selectbackground=[("readonly", bg2)], selectforeground=[("readonly", fg)],
               background=[("disabled", bg2), ("active", "#123468")], arrowcolor=[("disabled", self.OFF_C)],
               bordercolor=[("focus", self.LINE_HI), ("active", self.LINE_HI)], lightcolor=[("focus", bg2)],
               darkcolor=[("focus", bg2)])
        st.configure("TEntry", fieldbackground=bg2, foreground=fg, insertcolor=fg, padding=5, bordercolor=self.LINE,
                     lightcolor=bg2, darkcolor=bg2)
        st.map("TEntry", bordercolor=[("focus", self.LINE_HI)], lightcolor=[("focus", bg2)], darkcolor=[("focus", bg2)])
        st.configure("Horizontal.TProgressbar", background=self.GOLD, troughcolor=bg2, bordercolor=bg2,
                     lightcolor=self.GOLD, darkcolor=self.GOLD, thickness=S(10))
        # T-936 (L21): a barra do Volume (cabo dourado num trilho azul)
        st.configure("Horizontal.TScale", background=self.GOLD, troughcolor=bg2, bordercolor=self.LINE,
                     lightcolor=self.GOLD, darkcolor="#d9980f", gripcount=0)
        st.map("Horizontal.TScale", background=[("active", self.GOLD_HI)])
        for k, v in (("background", bg2), ("foreground", fg), ("selectBackground", self.SEL_C), ("selectForeground", "white")):
            self.option_add(f"*TCombobox*Listbox.{k}", v)
