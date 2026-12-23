"""T-1001: update failure details, connection test, relaunch, opening folders, files and the last log.

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def _update_failed(self, err):
        """T-532: o erro fica guardado e o botao 'Copiar detalhes' aparece ao lado da mensagem."""
        self._upd_error = err
        self.log_q.put(("ui", lambda: (self.update_copy.pack(side="left", padx=(0, 6)),
                                       self._place_update_copy())))

    def copy_update_details(self):
        """Copia versao, Python/OpenSSL, proxy, relogio, o erro e o fim de user\\logs\\atualizador.log (sem senhas)."""
        self.clipboard_clear()
        self.clipboard_append(updater.details_text(core.ROOT, getattr(self, "_upd_error", None)))
        self.update_msg.configure(text=t("Detalhes copiados. Cole no relato (botão Relatar problema)."))

    def test_connection(self):
        """T-532: mostra POR QUE a atualizacao nao chega (DNS, proxy, HTTPS, relogio, download) numa janela."""
        self.test_btn.state(["disabled"])
        self.update_msg.configure(text=t("Testando a conexão..."))

        def run():
            try:
                ok, lines, verdict = updater.test_connection(core.ROOT)
            except Exception as e:                  # o teste nunca derruba o launcher
                ok, lines, verdict = False, [f"{type(e).__name__}: {e}"], f"{type(e).__name__}: {e}"
            text = "\n".join(lines)
            self.log_q.put(("ui", lambda: (self.test_btn.state(["!disabled"]),
                                           self.update_msg.configure(text=t(verdict)),
                                           self._show_text(t("Resultado do teste de conexão"), t(verdict), text))))
        self.bg(run)

    def _show_text(self, title, head, body):
        d = tk.Toplevel(self)
        d.title(title)
        d.configure(bg=self.BG)
        d.transient(self)
        d.resizable(True, True)
        d.bind("<Escape>", lambda _e: d.destroy())
        head_lbl = tk.Label(d, text=head, font=ui_deck.ui_font(11, "semibold", root=self), bg=self.BG, fg=self.GOLD,
                            wraplength=S(620), justify="left", anchor="w")
        head_lbl.pack(anchor="w", fill="x", padx=S(16), pady=(S(14), S(6)))
        row = tk.Frame(d, bg=self.BG)
        row.pack(side="bottom", fill="x", padx=S(16), pady=S(12))
        frame = tk.Frame(d, bg=self.BG)
        frame.pack(padx=S(16), fill="both", expand=True)
        vsb = ttk.Scrollbar(frame, orient="vertical")
        box = tk.Text(frame, width=80, height=16, font=ui_deck.mono_font(10, root=self), bg=self.BG2, fg=self.FG, wrap="word",
                      yscrollcommand=vsb.set)
        vsb.configure(command=box.yview)
        vsb.pack(side="right", fill="y")
        box.insert("1.0", body)
        box.configure(state="disabled")
        box.pack(side="left", fill="both", expand=True)
        d.bind("<Configure>", lambda e: head_lbl.configure(wraplength=max(S(240), e.width - S(36))), add="+")

        def copy():
            self.clipboard_clear()
            self.clipboard_append(head + "\n\n" + body)
            self.update_msg.configure(text=t("Detalhes copiados. Cole no relato (botão Relatar problema)."))
        ttk.Button(row, text=t("Copiar detalhes"), command=copy).pack(side="left")
        close_btn = ttk.Button(row, text=t("Fechar"), command=d.destroy)
        close_btn.pack(side="right")
        ui_deck.fit_dialog(d, self, req_w=S(760), req_h=S(480), min_w=520, min_h=320, scale=S)
        d.lift()
        d.after_idle(lambda: d.winfo_exists() and close_btn.focus_set())

    def _needs_rebuild(self):
        cmd, _which = core.play_command(state=dict(self.st))
        return bool(cmd) and core.exe_stale(cmd[0], state=self.st)

    def relaunch(self):
        """Abre um launcher novo (processo novo, que carrega os .py atualizados) e fecha este."""
        try:
            self.save_all()
        except Exception:
            pass
        try:
            subprocess.Popen([sys.executable, str(Path(__file__).resolve())] + sys.argv[1:], cwd=str(core.ROOT),
                             env=dict(os.environ, PORT_LAUNCHER_RELAUNCH="1"))    # T-671: espera este fechar
        except OSError as e:
            self.update_msg.configure(text=f"{t('Feche e abra o launcher de novo para usar o que mudou.')} ({e})")
            return
        self.restart = False
        self.destroy()

    def open_dir(self, d):
        Path(d).mkdir(parents=True, exist_ok=True)
        os.startfile(str(d))

    def open_file(self, p):
        if Path(p).exists():
            try:
                os.startfile(str(p))
            except OSError:                        # T-514: .md/.log sem programa associado (Windows limpo): Bloco de Notas
                subprocess.Popen(["notepad.exe", str(p)])
        else:
            messagebox.showinfo(t("Avançado"), f"{t('Ainda não existe:')} {p}")

    def open_last_log(self):
        self.open_file(core.last_log())
