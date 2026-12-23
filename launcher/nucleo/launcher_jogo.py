"""T-1001: game folder: missing files ok, forget the game, decrypt step

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def _missing_ok(self, game):
        """T-1263: antes de jogar, avisa (uma vez por abertura do launcher) se faltam arquivos do disco. True = segue."""
        if self.__dict__.get("_missing_told"):
            return True
        missing = core.missing_disc_files(game)
        if not missing:
            return True
        if self._offer_rename(game):                         # T-1267: nomes cortados consertados -> confere de novo
            missing = core.missing_disc_files(game)
            if not missing:
                return True
        self._missing_told = True
        return self.confirm(t("Jogar"), self._missing_msg(missing, game), t("Jogar mesmo assim"))

    def _prep_forget_game(self):
        self._game = ""
        self.ui(lambda: (self.game_var.set(""), self.save_all()))
        self.st.pop("game_dir", None)
        self.st.pop("jogo_ok", None)
        core.save_state(self.st)

    def _prep_decriptar(self, s):
        game = self._game
        own = core.eboot_bin_for(game)
        lines = []
        if own:                                          # T-437: sem RPCS3 e sem firmware
            self.log(t("Lendo o EBOOT.BIN do seu disco..."))
            ok, lines = core.decrypt_eboot(own)
            for ln in lines:
                self.log("  " + ln)
            if ok:
                return True
        if s.get("elf"):                                 # atalho 'ja tenho': um EBOOT.elf que ja estava ao lado do jogo
            self.log(t("Conferindo o EBOOT.elf que já estava ao lado do jogo..."))
            ok, more = core.check_and_copy_elf(s["elf"])
            for ln in more:
                self.log("  " + ln)
            if ok:
                return True
            lines += more
        # T-529: sem plano B no RPCS3 (Dono: nada que dependa dele). Erro curto + Copiar detalhes.
        return self.fail(t("Não consegui ler o EBOOT.BIN do seu disco. Clique em Tentar de novo; se repetir, clique em Relatar problema."),
                         lines or [t("A pasta do jogo não tem PS3_GAME/USRDIR/EBOOT.BIN.")])
