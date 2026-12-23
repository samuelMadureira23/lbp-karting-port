"""T-1001: preparation dialogs: shortcut done, stop, question, error, problem report, copy, ask, fail

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def _shortcut_done(self, made):
        self._shortcut_busy = False
        if not made:
            return
        self.st[core.PLAY_SHORTCUT_STATE] = made
        try:
            core.save_state(self.st)
        except OSError:
            pass
        msg = t("Atalho '{nome}' criado na área de trabalho e na pasta do port: abre o jogo direto.").format(nome=core.GAME_SHORTCUT["pt" if i18n.lang() == "pt" else "en"])
        self.log(msg)
        stage = self.__dict__.get("prep_stage")
        if stage is not None and not self._prep_busy:                       # aparece na pagina Preparar (sem janela)
            try:
                stage.configure(text="✔ " + msg)
            except tk.TclError:
                pass

    def prep_stop(self):
        """Parou (pergunta/erro): volta o botao, mantem a barra onde estava."""
        self.prep_btn.configure(state="normal")
        self.prep_show(self.prep_plan())

    def prep_question(self, step, msg, buttons):
        """Caixa com 1 pergunta e 1-2 botoes [(texto, funcao)]; o 1o e' o dourado."""
        if self._prep_asked == step and step in ("jogo", "decriptar", "update_elf"):
            msg = t("Ainda não achei. ") + msg
        self._prep_asked = step
        self.ask_msg.configure(text=msg)
        for w in self.ask_btns.winfo_children():
            w.destroy()
        for i, (txt, fn) in enumerate(buttons):
            ttk.Button(self.ask_btns, text=txt, style="CardGold.TButton" if i == 0 else "Card.TButton",
                       command=lambda fn=fn: (self.prep_ask.grid_remove(), self.prep_list.grid(), fn())).pack(side="left", padx=(0, 8))
        self.prep_ask.grid()
        self.prep_list.grid_remove()                                        # a pergunta e' o foco; a lista volta ao seguir
        self.prep_stage.configure(text=self.prep_stage.cget("text").rstrip(".") + " — " + t("esperando você"))
        self.prep_stop()
        self.prep_btn.configure(state="disabled")   # T-666 (item 9): a pergunta e' o foco; nada de 2 botoes dourados
        self.prep_opt.pack_forget()

    def prep_error(self, msg, details, extra=None, first=None, last=None):
        """Erro: 1 frase simples + Tentar de novo / Copiar detalhes (o detalhe tecnico vai para o log do Avancado).
        first: (texto, funcao) no lugar do Tentar de novo quando repetir nao resolve (T-666: pasta errada -> Escolher a pasta).
        last (T-980): Tentar de novo / Relatar problema / estes (sem o Copiar detalhes: o relatorio ja leva tudo)."""
        if details:
            self.log("  " + details.strip())
        # T-668 (absorve a T-660): as LINHAS DE ERRO do log inteiro do PREPARAR, nao o fim cru (11 mil avisos sem a causa)
        try:
            anon = diag.Anon(core.ROOT, dict(self.st))
        except Exception:
            anon = None
        self._prep_details = diag.copy_details(msg, details, core.logs_dir() / diag.PREP_LOG,
                                               self.out.get("end-60l", "end").splitlines(), anon)
        self._prep_asked = None
        again, report = first or (t("Tentar de novo"), self.prep_all), (t("Relatar problema"), lambda: self.report_problem(msg))
        buttons = ([again, report] + list(last) if last is not None else
                   [again, (t("Copiar detalhes"), self.prep_copy)] + list(extra or []) + [report])
        if not recursos.ligado("relatar"):                  # manifest "recursos": no report button
            buttons = [b for b in buttons if b is not report]
        self.prep_question("erro", "⚠ " + msg, buttons)
        self.prep_ask.configure(highlightbackground="#ff6b6b")

    # ------------------------------------------------------------ Relatar problema (T-668; T-966: formulario e revisao)
    def report_problem(self, problem="", tipo=None):
        """Abre a janela do relato (report_dialog.py): formulario, conferir/desmarcar cada item, arquivo na Area de Trabalho."""
        old = self.__dict__.get("report_dialog")
        if old is not None and old.winfo_exists():
            old.lift()
            return
        import report_dialog
        self.report_dialog = report_dialog.ReportDialog(self, S, problem, tipo or ("preparo" if problem else None))

    def offer_crash_report(self):
        """T-966 (R6): a ultima partida caiu ou travou: pergunta UMA vez se quer relatar. So com o launcher parado no Inicio."""
        if self.wiz is not None or self.heavy_busy() or self.__dict__.get("_launching") or not recursos.ligado("relatar"):
            return
        import sessao
        try:
            what = sessao.last_problem(core.ROOT, running=lambda: bool(core.running_games()))
            if what is None:
                return
            sessao.told(core.ROOT)
        except Exception:                                  # a oferta e um favor: nunca atrapalha a abertura
            return
        msg = (t("Na última partida o jogo parou com um erro. Quer relatar o problema? Você confere tudo antes, e nada é enviado sozinho.")
               if what == "crash" else
               t("Na última partida o jogo não fechou normalmente. Quer relatar o problema? Você confere tudo antes, e nada é enviado sozinho."))
        if self.confirm(t("Relatar problema"), msg, t("Relatar")):
            self.report_problem(tipo="fecha")

    def prep_copy(self):
        self.clipboard_clear()
        self.clipboard_append(getattr(self, "_prep_details", ""))
        self.prep_stage.configure(text=t("Detalhes copiados. Cole no relato (botão Relatar problema)."))
        self.prep_ask.grid()                                                # a caixa continua (ainda falta tentar de novo)

    def ask(self, step, msg, buttons):
        self.ui(lambda: (self.prep_ask.configure(highlightbackground=self.GOLD), self.prep_question(step, msg, buttons)))
        return False

    def fail(self, msg, lines, extra=None, first=None, last=None):
        # o prep_error ja poe as linhas no log (antes elas saiam 2 vezes: T-562)
        self.ui(self.prep_error, msg, "\n".join(lines), extra, first, last)
        return False

    def rpcs3_dirs(self):
        if self._prep_rpcs3 is None:
            self._prep_rpcs3 = prep.find_rpcs3()
        return self._prep_rpcs3
