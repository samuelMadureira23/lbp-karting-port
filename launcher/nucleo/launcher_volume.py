"""T-1001: options pages: column alignment, volume bar, rate/IP note

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def align_option_columns(self):
        """T-936 (L22): a coluna das caixas no MESMO lugar em todas as abas de opcoes (antes 'pulava' a cada aba): a
        coluna dos nomes de todas tem a largura do nome mais largo de todas."""
        pages = [self.pages[p] for p in GROUPS if p in self.pages]
        if not pages:
            return
        pages[0].update_idletasks()
        need = max([w.winfo_reqwidth() for pg in pages for w in pg.grid_slaves(column=0)
                    if int(w.grid_info().get("columnspan", 1)) == 1] or [0])
        for pg in pages:
            pg.columnconfigure(0, minsize=need + 16)

    def build_volume_bar(self, f, v):
        """T-936 (L21): Volume como barra (0 a 100, de 5 em 5); 0 = mudo. v e a variavel da opcao (texto '0'..'100')."""
        box = ttk.Frame(f)
        try:
            n = max(0, min(100, int(v.get())))
        except ValueError:
            n = 100
        self.volume_num = tk.DoubleVar(value=n)
        val = ttk.Label(box, text="", width=10)

        def show(*_):
            k = int(round(self.volume_num.get() / 5.0) * 5)
            val.configure(text=t("0 (mudo)") if k == 0 else f"{k}%")
            if v.get() != str(k):
                v.set(str(k))
        self.volume_bar = ttk.Scale(box, from_=0, to=100, orient="horizontal", length=S(230),
                                    variable=self.volume_num, command=show)
        self.volume_bar.pack(side="left")
        val.pack(side="left", padx=(S(10), 0))
        self.volume_value = val
        self._volume_show = show                       # a barra chama ao arrastar; os testes chamam direto
        show()
        return box

    def refresh_taxa_ip_note(self):
        """T-936 (L27): o aviso 'IP do amigo = Taxa em 60' so aparece em Graficos quando o IP esta preenchido."""
        note = self.__dict__.get("taxa_ip_note")
        if note is not None and note.winfo_exists():
            (note.grid if self.opt_vars[("online", "amigo_ip")].get().strip() else note.grid_remove)()
