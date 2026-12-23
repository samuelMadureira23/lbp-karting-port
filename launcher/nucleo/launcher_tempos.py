"""T-1001: preparation times and progress/finish

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def _tempos(self):
        """T-575: o registro de tempos do preparo (um por launcher aberto)."""
        tp = self.__dict__.get("_tp")
        if tp is None:
            tp = self._tp = prep_tempos.Tempos(core.logs_dir() / prep_tempos.ARQUIVO)
        return tp

    @staticmethod
    def _low(name):
        """'EBOOT decriptado' fica; 'Pasta do jogo' vira 'pasta do jogo' (so a 1a letra, e so se a 2a for minuscula)."""
        return name[0].lower() + name[1:] if len(name) > 1 and name[1].islower() else name

    def prep_progress(self, n, frac, text):
        self.prep_bar["value"] = 100 * (n + max(0.0, min(1.0, frac))) / len(prep.STEPS)
        par = self.__dict__.get("_par")
        if par and not par["done"].is_set() and par["status"] and not text.startswith(par["status"]):
            text += "\n" + t("Ao mesmo tempo: {o_que}").format(o_que=par["status"])   # T-568
        es = self.__dict__.get("_early_shc")
        if es is not None and not es.done.is_set() and n != prep.STEPS.index("shaders"):
            text += "\n" + t("Ao mesmo tempo: {o_que}").format(o_que=es.status())       # T-570
        self.prep_stage.configure(text=text)

    def prep_finish(self):
        self.prep_bar["value"] = 100
        self.prep_stage.configure(text="")
        self.prep_bar.grid_remove()
        self.prep_show(self.prep_plan())
        self.refresh_status()
        self.auto_shortcut_later()                                          # T-904: o atalho so quando os shaders acabarem
        if self.__dict__.pop("_play_after_shc", False):                     # T-1237 (#14186): o JOGAR esperou o preparo
            self._launch(None)
