"""T-1001: which options the current exe supports, option states and rebuild.

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def _supported_now(self):
        """T-870 (issue #8): as variaveis que o exe instalado le, do MESMO executavel que o JOGAR abre (o estado da tela,
        nao o launcher.json do disco: a pasta do update pode ter sido escolhida agora). None = sem exe para conferir."""
        try:
            cmd, _which = core.play_command(state=dict(self.st))
        except Exception:                                  # tela nunca cai por causa do estado das opcoes
            return None
        return core.exe_reads(cmd[0], {s[5] for s in core.SETTINGS}) if cmd else None

    def refresh_opt_states(self, supported=None):
        """T-870 (issue #8): recalcula a coluna de estado das opcoes e o link 'Montar de novo'.

        A pagina e' montada uma vez, na abertura. Depois de um update do kit o usuario monta o jogo de novo no mesmo
        launcher; o exe muda, mas o texto ficaria 'depois de Montar de novo' (amarelo) para sempre. Aqui a conta e'
        refeita: verde quando o exe novo le a variavel, e o link so aparece quando ha mesmo uma montagem pendente.
        """
        labels = getattr(self, "opt_state_labels", None)
        if not labels or not isinstance(labels, dict):
            return
        if supported is None:
            supported = self._supported_now()
        links = getattr(self, "opt_links", {})
        can_build = None
        for (sec, key), lbl in labels.items():
            var = next((s[5] for s in core.SETTINGS if (s[0], s[1]) == (sec, key)), "")
            st = core.option_state(var, supported)
            palavra = self.STATE_WORDS.get(st, st)
            lbl.configure(text=t(palavra) if palavra else "", foreground=self.STATE_COLORS.get(st, self.MUTED))
            lnk = links.get((sec, key)) if isinstance(links, dict) else None
            if lnk is not None:
                if st == "próximo build":
                    if can_build is None:
                        can_build = self._can_rebuild()
                    (lnk.grid if can_build else lnk.grid_remove)()
                else:
                    lnk.grid_remove()

    def _can_rebuild(self):
        """T-870: a montagem esta mesmo pendente (exe de motor velho ou update pedindo MONTAR DE NOVO)? Sem isso o link
        cairia num Preparar que nao tem o que fazer (ex.: copia portatil, sem fontes para compilar)."""
        try:
            return bool(self._needs_rebuild())
        except Exception:
            return False

    def _refresh_opt_states_soon(self):
        """T-870: a montagem roda noutra thread e o refresh toca o Tk, entao ele vai pela fila da tela (self.ui). Se a
        fila nao existir (telas de teste montadas a mao), nao derruba o fim de uma montagem que ja deu certo."""
        try:
            self.ui(self.refresh_opt_states)
        except Exception:
            pass

    def opt_rebuild(self):
        """T-870 (issue #8): link 'Montar de novo' do aviso. Abre o Preparar e faz a mesma acao do botao de la; a
        confirmacao com o tempo e o espaco em disco aparece antes de compilar."""
        if getattr(self, "_prep_busy", False):
            return
        self.show_opts("Preparar")
        self.prep_all()

    # ------------------------------------------------------------ Controles (T-274)
    # Lista de duas colunas, como no emulador: 'funcao do jogo | botao' (20/10). No topo, so o tipo
    # de controle (muda os nomes dos botoes) ou o Teclado. Clicar na linha -> 'aperte o botao novo'. Grava
    # [controles] tipo e [controle] funcao=fisico (formato do claude-int) e o teclado no user\keymap.ini. Os desenhos
    # dos controles ficam em launcher/assets/controles (e no pad_layout.json do F3), fora desta pagina.
    # T-932 (Dono 26/11, print work/runs/t924/dono_aba_controles.png: "confusa, texto demais"): os paragrafos da
    # direita viraram um '?' com dica; a caixa 'Tipo de controle' saiu (desde a T-929 ela so dava nome aos botoes da
    # tabela): os nomes seguem os icones escolhidos (Xbox = A/B/X/Y, PS3 = os simbolos; Automatico/Teclado = o controle
    # ligado agora) e a tabela troca entre Controle e Teclado num seletor logo acima dela. O [controles] tipo do ini
    # fica como estava (o launcher nao grava mais). Ao lado da opcao dos icones, a previa de como fica no jogo.
    PREVIEW_FUNCS = ("cross", "circle", "triangle")     # os 3 botoes da previa (Pular, Ataque 3, Ataque 2)
