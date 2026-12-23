"""T-1001: scrolling page, help tooltip and game-text widgets of the launcher window.

Part of the launcher core that runs INSIDE the port's launcher module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from launcher.py, and test patches on launcher.X keep working. Do not import this file."""

class _ScrollPage(ttk.Frame):
    """T-709: pagina de opcoes com rolagem vertical (roda do mouse e barra, so quando o conteudo passa da janela). Os
    campos sao filhos desta moldura; pack/pack_forget/winfo_manager vao para o quadro de fora, entao o resto do launcher
    trata como uma pagina normal. Sem isso o fim das paginas Graficos e Avancado ficava cortado em janela pequena."""

    def __init__(self, master, bg):
        self.outer = ttk.Frame(master)
        self.canvas = tk.Canvas(self.outer, highlightthickness=0, bd=0, bg=bg)
        self.bar = ttk.Scrollbar(self.outer, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._sb)
        self.canvas.pack(side="left", fill="both", expand=True)
        super().__init__(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self, anchor="nw")
        self.bind("<Configure>", lambda _e: self._fit())
        self.canvas.bind("<Configure>", lambda e: (self.canvas.itemconfigure(self._win, width=e.width), self._fit()))
        self.outer.bind("<Enter>", lambda _e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.outer.bind("<Leave>", lambda _e: self.canvas.unbind_all("<MouseWheel>"))

    def _sb(self, lo, hi):
        self.bar.set(lo, hi)
        if float(lo) <= 0.0 and float(hi) >= 1.0:
            self.bar.pack_forget()
        elif not self.bar.winfo_manager():
            self.bar.pack(side="right", fill="y", before=self.canvas)

    def _content_h(self):
        """Altura do que rola: a moldura e, na aba Troféus (T-749), as linhas desenhadas no Canvas abaixo dela."""
        box = self.canvas.bbox("all")
        return max(self.winfo_reqheight(), box[3] if box else 0)

    def _fit(self):
        self._wrap_texts()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        if self._content_h() <= self.canvas.winfo_height():
            self.canvas.yview_moveto(0)

    def _wrap_texts(self):
        """T-932: na janela estreita os textos longos (wraplength fixo de ~650 px) passavam da aba e o fim sumia: eles
        quebram na largura que a aba tem (nunca mais largo que o original). Textos curtos e as dicas ficam como estao."""
        width = self.canvas.winfo_width()
        if width <= 1 or not self.winfo_ismapped():
            return
        orig = self.__dict__.setdefault("_wrap_orig", {})
        base, stack = self.winfo_rootx(), list(self.winfo_children())
        while stack:
            w = stack.pop()
            if isinstance(w, tk.Toplevel):
                continue
            stack.extend(w.winfo_children())
            try:
                cur = int(w.winfo_fpixels(w.cget("wraplength")))
            except (tk.TclError, ValueError):
                continue
            key = str(w)
            if key not in orig:
                if cur < S(400):
                    continue
                orig[key] = cur
            want = max(S(240), min(orig[key], width - (w.winfo_rootx() - base) - S(16)))
            if want != cur:
                w.configure(wraplength=want)

    def _wheel(self, e):
        if self._content_h() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def pack(self, **kw):
        self.outer.pack(**kw)

    def pack_forget(self):
        self.outer.pack_forget()

    def winfo_manager(self):
        return self.outer.winfo_manager()


class _HelpTip:
    """T-932 (Dono 26/11: a aba Controles tinha texto demais): um '?' redondo ao lado do nome da opcao; a explicacao
    aparece ao passar o mouse (ou ao clicar, e some ao clicar de novo ou sair)."""
    BG, FG, EDGE, TIP_BG = "#1a4a8f", "#e8f0ff", "#9db3d6", "#0d2a5c"

    def __init__(self, parent, text, bg="#071a3d"):
        self.text, self.win = text, None
        size = S(18)
        try:
            self.img = tk.PhotoImage(master=parent, data=key_preview.help_badge(size, self.BG, self.EDGE))
        except tk.TclError:
            self.img = None
        self.btn = tk.Label(parent, text="?", image=self.img, compound="center", bg=bg, fg=self.FG, bd=0,
                            font=ui_deck.ui_font(-max(10, size * 2 // 3), "semibold", root=parent), cursor="question_arrow",
                            takefocus=True)
        ui_deck.focus_style(self.btn, bg, thickness=1)
        self.btn.bind("<Enter>", lambda _e: self.show())
        self.btn.bind("<Leave>", lambda _e: self.hide())
        self.btn.bind("<Button-1>", lambda _e: self.hide() if self.win else self.show())
        self.btn.bind("<Return>", lambda _e: (self.hide() if self.win else self.show(), "break")[1])
        self.btn.bind("<space>", lambda _e: (self.hide() if self.win else self.show(), "break")[1])
        self.btn.bind("<FocusOut>", lambda _e: self.hide())

    def show(self):
        if self.win is not None or not self.text:
            return
        w = tk.Toplevel(self.btn)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        tk.Label(w, text=self.text, justify="left", wraplength=S(380), bg=self.TIP_BG, fg=self.FG,
                 font=ui_deck.ui_font(10, root=self.btn), padx=S(10), pady=S(7), bd=1, relief="solid",
                 highlightthickness=0).pack()
        w.update_idletasks()
        x = self.btn.winfo_rootx() + self.btn.winfo_width() + S(6)
        y = self.btn.winfo_rooty() - S(4)
        sw = self.btn.winfo_screenwidth()
        if x + w.winfo_reqwidth() > sw:                # sem sair da tela: abre para a esquerda
            x = max(0, self.btn.winfo_rootx() - w.winfo_reqwidth() - S(6))
        w.geometry(f"+{x}+{y}")
        self.win = w

    def hide(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None


class _GameText:
    """Linha de texto da tela inicial na fonte do jogo (normalfont); sem ela, texto do sistema sobre uma faixa escura.
    Mesma interface de um Label (configure(text=, foreground=), cget('text')) para o resto do launcher."""

    MAX_LINES = 3

    def __init__(self, app, name, x, y, height, max_w=640):
        self.app, self.tag, self.x, self.y, self.height = app, f"gt_{name}", S(x), S(y), height
        self.max_w = S(max_w)           # T-703: o texto fica DENTRO do painel escuro (antes vazava por cima da arte)
        self.text, self.color = "", "#ffffff"
        self.dy = 0                     # quanto o texto de cima empurrou este para baixo
        self.push = None                # o texto logo abaixo: desce quando este quebra em mais linhas

    def configure(self, text=None, foreground=None):
        if text is not None:
            self.text = text
        if foreground is not None:
            self.color = foreground
        self.draw()

    def cget(self, key):
        return self.text if key == "text" else self.color

    def _lines(self, gf):
        """Quebra por palavra na largura do painel, medindo na fonte do jogo (T-514: frase longa quebra em linhas)."""
        lines, cur = [], ""
        for word in self.text.split():
            new = f"{cur} {word}".strip()
            if cur and gf.width(new, self.height * UI) > self.max_w:
                lines.append(cur)
                cur = word
            else:
                cur = new
        return lines + [cur] if cur else lines

    def draw(self):
        c = self.app.canvas
        c.delete(self.tag)
        extra = 0
        if self.text:
            y = self.y + self.dy
            gf = self.app.fonts.get("normalfont")
            if gf is not None and not gf.covers(self.text):     # T-954: russo na fonte do sistema
                gf = None
            lines = self._lines(gf) if gf is not None else []
            if lines and len(lines) <= self.MAX_LINES:
                rgb = tuple(int(self.color[k:k + 2], 16) for k in (1, 3, 5))
                pitch = S(self.height * 1.1)
                for i, line in enumerate(lines):
                    img = self.app._text_img(line, self.height, (rgb, rgb), font="normalfont", outline=(5, 20, 52))
                    c.create_image(self.x, y + i * pitch, image=img, anchor="w", tags=("ui", self.tag))
                extra = (len(lines) - 1) * pitch
            else:                       # sem a fonte do jogo, ou frase longa demais: fonte do sistema, na mesma largura
                one = S(20)
                it = c.create_text(self.x, y - one // 2, text=self.text, anchor="nw",
                                   font=ui_deck.ui_font(10, "semibold", root=c),
                                   fill=self.color, width=self.max_w, tags=("ui", self.tag))
                box = c.bbox(it)
                extra = max(0, box[3] - box[1] - one) if box else 0
        if self.push is not None and self.push.dy != extra:
            self.push.dy = extra
            self.push.draw()
