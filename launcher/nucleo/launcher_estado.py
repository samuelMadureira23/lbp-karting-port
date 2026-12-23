"""T-1001: status: shader check later, refresh status, pick game

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def verify_shaders_later(self):
        """T-955: quem ja tinha os shaders prontos (preparou antes desta versao, ou atualizou o kit sem mudar os shaders)
        nao precisa rodar a etapa: na abertura, com o jogo montado e sem a marca 'conferido', confere o cache em segundo
        plano (core.direct_play_ready: so le a identidade, sem jogo); completo = o menu mostra JOGAR."""
        if self.simular or self.heavy_busy():
            return
        st = dict(self.st, game_dir=self.game_var.get())
        try:
            if not core.status(st, t=t)[1] or self._shaders_ok(st):
                return
        except Exception:
            return

        def run():
            try:
                ok, why = core.direct_play_ready(state=st)
            except Exception:
                ok, why = False, None
            if ok:
                self.ui(self._after_shaders_checked)
            elif why == "shaders":                         # T-980: ficou pela metade: continua sozinho, de onde parou
                self.ui(self._resume_later, 500)
        self.bg(run)

    def _after_shaders_checked(self):
        self.refresh_status()
        if hasattr(self, "prep_rows") and not self.__dict__.get("_prep_busy"):
            self.prep_show(self.prep_plan())

    def refresh_status(self):
        st = dict(self.st, game_dir=self.game_var.get())
        text, ok = self._home_status(st)
        if hasattr(self, "canvas"):
            self.draw_art()
            self.draw_menu(ok)
        self.status_lbl.configure(text=text, foreground=("#9dff9d" if ok else self.GOLD_HI))

    def pick_game(self):
        d = core.normalize_game_dir(filedialog.askdirectory(title=ui_deck.picker_title(t("Pasta do jogo (com PS3_GAME)"))))
        if d:
            if not core.is_game_dir(d):            # T-677: antes aceitava qualquer pasta e o JOGAR morria ao abrir
                messagebox.showwarning(t("Pasta do jogo (com PS3_GAME)"), t(GAME_DIR_WRONG))
                return
            self.st.pop("jogo_ok", None)
            self.game_var.set(d)
            self.save_all()
