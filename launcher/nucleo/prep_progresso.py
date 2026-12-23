"""T-1001: build progress: step weights from measured times and the ninja [n/total] lines.

Part of the launcher core that runs INSIDE the port's prep module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from prep.py, and test patches on prep.X keep working. Do not import this file."""

NINJA_LINE = re.compile(r"^\s*\[(\d+)/(\d+)\]\s+(.*)")
NINJA_CMAKE = ("Re-checking globbed directories", "Re-running CMake")     # o "[0/2]" do CMake antes da contagem de verdade


def step_weights(steps, lifts=None, total=None):
    """T-735 (P4): peso de cada passo nesta montagem. Passo de geracao que o carimbo vai pular pesa 0; com 'total' (a
    estimativa da tela), o compilar fica com o resto. Sem nada disso, os segundos medidos (STEP_SECONDS)."""
    w = [STEP_SECONDS.get(s.get("id"), 5) for s in steps]
    previsto = getattr(lifts, "previsto", None) or {}
    for i, s in enumerate(steps):
        if s.get("id") in previsto and not previsto[s["id"]]:
            w[i] = 0
    builds = [i for i, s in enumerate(steps) if str(s.get("id", "")).startswith("build")]
    if total and builds:
        rest = max(BUILD_MIN, int(total) - sum(x for i, x in enumerate(w) if i not in builds))
        for i in builds:
            w[i] = rest / len(builds)
    return w


class BuildProgress:
    """Progresso da montagem: start(i) ao comecar o passo i, line(texto) para cada linha da saida, frac() de 0 a 1,
    remaining() = segundos que faltam (None enquanto nao da para estimar) e files() = (n, total) do ninja.
    weights (T-735): o peso de cada passo nesta montagem (step_weights); skip(i) = passo pulado (peso 0)."""

    def __init__(self, steps, clock=time.time, weights=None):
        self.w = list(weights) if weights and len(weights) == len(steps) else [STEP_SECONDS.get(s.get("id"), 5) for s in steps]
        self.w = self.w or [1]
        self.total = sum(self.w) or 1
        self.clock = clock
        self.t0 = clock()
        self.i, self.step_t0, self.ninja, self.best = 0, self.t0, None, 0.0

    def skip(self, i):
        """Passo pulado: some da conta (a barra so anda para a frente: o total diminui, o feito fica)."""
        if 0 <= i < len(self.w) and self.w[i]:
            self.w[i] = 0
            self.total = sum(self.w) or 1

    def start(self, i):
        self.i, self.step_t0, self.ninja, self.best = i, self.clock(), None, 0.0

    def line(self, text):
        m = NINJA_LINE.match(text or "")
        if m and int(m.group(2)) > 0 and not m.group(3).startswith(NINJA_CMAKE):
            self.ninja = (int(m.group(1)), int(m.group(2)))
            return True
        return False

    def files(self):
        return self.ninja

    def step_frac(self):
        if self.ninja:
            f = min(1.0, self.ninja[0] / self.ninja[1])
        else:
            w = self.w[min(self.i, len(self.w) - 1)]
            # sem contagem: pelo tempo, sem passar de 90% do passo (passo de peso 0 = pulado)
            f = min(0.9, (self.clock() - self.step_t0) / w) if w > 0 else 1.0
        self.best = max(self.best, f)                           # nunca volta (o configure do CMake vem pelo tempo antes)
        return self.best

    def frac(self):
        i = min(self.i, len(self.w) - 1)
        return min(1.0, (sum(self.w[:i]) + self.w[i] * self.step_frac()) / self.total)

    def remaining(self):
        f, el = self.frac(), self.clock() - self.t0
        if f < 0.05 or el < 30:
            return None
        return el * (1 - f) / f


def minutes(secs):
    """'~10 min' (arredonda para cima; mínimo 1). T-954: em russo '~10 мин'."""
    import i18n
    return f"~{max(1, -(-int(secs) // 60))} {i18n.unit_min()}"
