"""T-1001: shader compile window

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def show_shc(self, n, m, step=False):
        """Janela 'Compilando shaders... N/M' (T-266), como nos jogos atuais; fecha quando o jogo abre ou da erro.
        step=True (T-980, Dono 30/11): a da etapa 6 do Preparar, igual a de antes da T-955 ('Jogar mesmo assim' e 'Cancelar';
        sem o 'Jogar agora' em segundo plano). O 'Jogar mesmo assim' so abre o aviso: quem abre o jogo e o botao do aviso."""
        if step and (not self._shc_running() or self._shc_pause):
            return self._shc_notice_update()
        if getattr(self, "shc_win", None) and self.__dict__.get("_play_after_shc"):
            try:
                self.shc_win.deiconify(); self.shc_win.lift()               # T-1237: o JOGAR traz a janela para a frente
            except tk.TclError:
                pass
        if not getattr(self, "shc_win", None):
            self.shc_win = w = tk.Toplevel(self)
            w.title(t("Preparando os shaders"))
            w.resizable(True, True)
            w.transient(self)
            w.configure(bg=self.BG)                     # o tema escuro do launcher (o Toplevel nasce cinza)
            w.protocol("WM_DELETE_WINDOW", lambda: self.shc_action("cancel"))
            w.bind("<Escape>", lambda _e: self.shc_action("cancel"))
            # T-1237: 2 linhas (a fase + a contagem) ja na medida da janela; com 1 os botoes ficavam cortados embaixo
            self.shc_lbl = ttk.Label(w, text="\n", font=ui_deck.ui_font(11, root=self), justify="center")
            self.shc_lbl.pack(padx=S(24), pady=(S(18), S(8)))
            self.shc_bar = ttk.Progressbar(w, mode="determinate", length=S(420))
            self.shc_bar.pack(padx=S(24), pady=(0, S(6)), fill="x")
            self.shc_eta = ttk.Label(w, text="", style="Muted.TLabel")
            self.shc_eta.pack(padx=S(24), pady=(0, S(8)))
            ttk.Label(w, text=t("Só na 1ª vez (ou depois de atualizar o port ou o driver). Assim a partida não trava "
                                "compilando.\nSe parar no meio, na próxima vez continua de onde parou."),
                      style="Muted.TLabel", justify="center", wraplength=S(460)).pack(padx=S(24), pady=(0, S(10)))
            row = tk.Frame(w, bg=self.BG); row.pack(pady=(0, S(16)))
            if step:
                ttk.Button(row, text=t("Jogar mesmo assim"), command=self.play_anyway).pack(side="left", padx=S(6))
            ttk.Button(row, text=t("Cancelar"), command=lambda: self.shc_action("cancel")).pack(side="left", padx=S(6))
            ui_deck.fit_dialog(w, self, min_w=420, min_h=190, scale=S)
            self.shc_est = core.ShcEta(time.monotonic())
        self.shc_bar.configure(maximum=max(m, 1), value=n)
        if step:
            label = getattr(self, "_shc_phase_label", "")                 # T-1237: "Fase 2 de 2: Vulkan (pipelines)"
        else:                                                              # T-1237: o JOGAR preparando a API que falta
            ctl = getattr(self, "shc_control", None) or {}
            lab = core.shc_phase_label(ctl.get("phase"), ctl.get("apis")) if ctl.get("apis") else ""
            label = t(lab) if lab else ""
        txt = f"{t('Preparando os shaders...')} {n} {t('de')} {m}" if m else t("Conferindo os gráficos do jogo...")
        self.shc_lbl.configure(text=f"{label}\n{txt}" if label else txt)
        now = time.monotonic()
        if label != getattr(self, "_shc_est_label", ""):                 # fase nova: a estimativa recomeca
            self._shc_est_label = label
            self.shc_est = core.ShcEta(now)
        est = self.shc_est
        if not m:                                                          # T-1237: ainda conferindo (veio do JOGAR)
            self.shc_eta.configure(text="")
            return self._shc_notice_update()
        # T-955: sem 'pode jogar em...' (tier1): o jogo so abre no fim, entao a estimativa e do total
        est.update(n, m, now)
        self.shc_eta.configure(text=shc_eta_text(*(self._shc_now[2:] if step and self._shc_now else est.estimate(now))))
        self._shc_notice_update()
