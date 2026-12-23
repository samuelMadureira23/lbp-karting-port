"""T-1001: preparation: wait for programs, lift start/check/end, build step

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def _wait_programas(self, n=None, frac=0.0):
        """Espera os programas da thread (True = instalados). Sem thread: True na hora."""
        par = self.__dict__.get("_par")
        if not par:
            return True
        n = prep.STEPS.index("programas") if n is None else n
        while not par["done"].wait(1.0):
            self.ui(self.prep_progress, n, frac, t("Esperando os programas para compilar: {o_que}...").format(o_que=par["status"]))
        self._par = None
        ok, msg, lines = par["res"]
        return True if ok else self.fail(msg, lines)

    def _lifts_inicio(self, steps):
        """T-735 (P1+P2): o que os passos de geracao refazem e o disco de antes. None no --simular ou se algo der errado
        (aí roda tudo, como antes: nunca para o Preparar)."""
        if self.simular:
            return None
        try:
            lf = lift_estavel.Lifts(core.ROOT, steps, pipeline=core.load_json(core.PIPELINE_FILE))
            plano = lf.inicio()
        except Exception as e:                                              # nunca para o Preparar
            self.log(f"  [lifts] {type(e).__name__}: {e}")
            return None
        if lf.force:
            self.log(t("  PORT_FORCAR_LIFT=1: todos os passos de geração serão refeitos."))
        elif plano and not any(plano.values()):
            self.log(t("  O código do jogo não mudou desde a última montagem: os passos de geração serão pulados."))
        return lf

    def _lifts_precisa(self, lf, st):
        """(rodar?, motivo) do passo; sem lf, ou se a conta falhar, roda (na dúvida, refaz)."""
        if lf is None:
            return True, None
        try:
            return lf.precisa(st)
        except Exception as e:
            self.log(f"  [lifts] {type(e).__name__}: {e}")
            return True, None

    def _lifts_fim(self, lf, ok):
        """P1: arquivo gerado igual volta à data antiga (o ninja não o recompila); com ok, grava os carimbos (P2)."""
        if lf is None or not lf.ativo:
            return
        try:
            res = lf.fim(ok)
        except Exception as e:                                              # sem estado gravado a proxima refaz: seguro
            self.log(f"  [lifts] {type(e).__name__}: {e}")
            return
        self.log(t(lift_estavel.RESUMO).format(**res))

    def _prep_montar(self, s):
        steps = core.pipeline_steps(versions=tuple(s["versoes"]))
        lf = self._lifts_inicio(steps)
        try:
            return self._prep_montar_passos(s, steps, lf)
        finally:
            self._lifts_fim(lf, False)                                      # so faz algo se um lift parou no meio
