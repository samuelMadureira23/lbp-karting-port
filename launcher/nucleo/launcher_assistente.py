"""T-1001: first run: find the game early, search, start and close the wizard

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def _find_game_early(self):
        """T-529 (item 11): acha a pasta do jogo antes de perguntar (RPCS3 e pastas comuns, ~1-4 s)."""
        g = self._search_game()
        self.ui(self.prep_stage.configure, {"text": ""})
        if g and not self._game:
            self._set_game(str(g))
        self.ui(lambda: self.prep_show(self.prep_plan()) if not self._prep_busy else None)

    def _search_game(self):
        """T-666 (item 7): a busca diz onde procura e mostra 'Escolher pasta' ao lado do botao; a pasta escolhida
        vale na hora (a varredura num HD lento pode levar bem mais que os ~1-4 s). Devolve Path ou None."""
        self.ui(lambda: (self.prep_stage.configure(text=t("Procurando o seu jogo em Documentos, Downloads, Área de Trabalho e nos discos… Você também pode escolher.")),
                         self.prep_pick.pack(side="left", padx=(12, 0))))
        try:
            g = prep.find_game(self.rpcs3_dirs())
        except Exception:                                  # a busca e um favor: falhou, o PREPARAR pergunta
            g = None
        self.ui(self.prep_pick.pack_forget)
        return Path(self._game) if self._game else g      # escolheu durante a busca: vale o que a pessoa escolheu

    def _pick_during_search(self):
        d = filedialog.askdirectory(title=ui_deck.picker_title(t("Pasta do jogo (com PS3_GAME)")))
        if d:
            self._set_game(d)

    def _dark_on_map(self, e):
        w = e.widget
        if not getattr(w, "_dark_done", False):
            try:
                w._dark_done = True
            except AttributeError:                         # widget que o Tk devolve como texto: so nao guarda a marca
                pass
            dark_titlebar(w)

    # ------------------------------------------------------------ assistente (so 'Refazer configuracao inicial', T-365)
    def px(self, v):
        return S(v)

    def start_wizard(self, first=False):
        """Mostra o assistente no lugar das paginas; first=False e o 'Refazer configuracao inicial' de Avancado."""
        if self.wiz is not None:
            return
        self.home.pack_forget()
        self.opts.pack_forget()
        self.wiz = wizard.Wizard(self, first)
        self.wiz.pack(fill="both", expand=True)

    def wizard_closed(self, result):
        """result = None (pulou/cancelou) ou {vals, state, prepare}. Mudou o idioma: remonta a janela no idioma novo."""
        lang0 = self.wiz.lang0
        self.wiz.destroy()
        self.wiz = None
        if result and result["state"].get("idioma_launcher", "en") != lang0 and not self.heavy_busy():   # T-671
            if result["prepare"] or result.get("skipped"):
                self.st["abrir_em"] = "Preparar"
                if result["prepare"]:
                    self.st["preparar_ao_abrir"] = True
                core.save_state(self.st)
            self.restart = True
            self.destroy()
            return
        if result and result.get("skipped"):              # T-878: pulou na 1a vez = o caminho da T-529 (Preparar, busca do jogo)
            self.first_run()
            return
        self.refresh_status()
        if result and result["prepare"]:
            self.show_opts("Preparar")
            self.after(300, self.start_prepare_from_wizard)
        else:
            self.show_home()

    def start_prepare_from_wizard(self):
        """T-878 (Dono 24/11): 'Preparar jogo' fecha o assistente e o Preparar ja comeca, sem repetir o que o assistente
        perguntou (versao, pasta, idioma, preset: ja estao salvos). So aparece o que o assistente nao cobre: a confirmacao
        do que vai ser baixado/instalado (Sony, programas) e as perguntas de erro."""
        if self.wiz is not None or getattr(self, "_prep_busy", False) or self.heavy_busy():
            return
        self.prep_all()

    # ------------------------------------------------------------ comum
    def log(self, text):
        pl = self.__dict__.get("_plog")                 # T-668: durante o PREPARAR, tudo vai tambem para user\logs\preparar.log
        if pl is not None:
            pl.write(text)
        self.log_q.put(("log", text))
