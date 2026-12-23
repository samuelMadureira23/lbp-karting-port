"""T-1001: progress bar and the log pump.

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def set_prog(self, n):
        self.log_q.put(("prog", n))

    LOG_MAX_LINES = 3000          # o log do Avancado guarda so o fim (a compilacao solta ~580 mil linhas: T-401)
    PUMP_MAX = 2000               # itens por volta: a janela nunca fica presa esvaziando a fila

    def pump(self):
        """Esvazia a fila em lotes: as linhas de log vao num insert so por volta e o resto da fila fica para a proxima
        (T-401: com uma linha por insert a montagem real deixou a janela congelada ~23 min)."""
        lines = []

        def flush():
            if lines:
                self.out.configure(state="normal")
                self.out.insert("end", "\n".join(lines) + "\n")
                del lines[:]
                extra = int(self.out.index("end-1c").split(".")[0]) - self.LOG_MAX_LINES
                if extra > 0:
                    self.out.delete("1.0", f"{extra + 1}.0")
                self.out.see("end")
                self.out.configure(state="disabled")
        for _ in range(self.PUMP_MAX):
            if self.log_q.empty():
                break
            kind, val = self.log_q.get()
            if kind == "log":
                lines.append(val)
                continue
            flush()                                        # a ordem log -> tela se mantem (o erro le o fim do log)
            if kind == "play":
                self.close_shc()
                self.play_msg.configure(text=val)
            elif kind == "shc":
                if not (getattr(self, "shc_control", None) or {}).get("action"):   # depois de 'jogar'/'cancelar' nao reabre
                    self.show_shc(*val)
            elif kind == "ui":                             # T-401: atualizacao de tela vinda de uma etapa em segundo plano
                try:
                    val()
                except Exception as e:                     # T-514: um erro aqui nao pode parar a fila da tela
                    lines.append(f"[erro na tela] {type(e).__name__}: {e}")
            elif kind == "prog":
                self.prog["value"] = max(self.prog["value"], val)
                self.refresh_status()
        flush()
        self._pump_id = self.after(50 if not self.log_q.empty() else 150, self.pump)
