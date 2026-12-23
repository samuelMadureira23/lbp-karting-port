"""T-1001: wizard: game from an ISO or a PKG + license, checking the folder, decrypting, mounting, installing.

Part of the launcher core that runs INSIDE the class Wizard of the port's wizard.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
wizard.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def pick_pkg(self):
        p = filedialog.askopenfilename(title=ui_deck.picker_title(t("PKG do jogo")),
                                       filetypes=[(t("Pacote do PS3"), "*.pkg"), (t("Todos os arquivos"), "*.*")])
        if p:
            self.set_path(str(Path(p)))

    def pick_iso(self):
        p = filedialog.askopenfilename(title=ui_deck.picker_title(t("ISO do disco")),
                                       filetypes=[(t("Imagem de disco"), "*.iso"), (t("Todos os arquivos"), "*.*")])
        if p:
            self.set_path(str(Path(p)))

    def set_path(self, p):
        self.iso_key, self.key_src = None, ""
        self.game_var.set(p)
        if self.digital():
            if self.rap is None:                       # o .rap da pessoa que ja esta perto do jogo (exdata do RPCS3, ao lado do PKG)
                k = digital.find_rap(p)
                if k is not None:
                    try:
                        self.rap, self.rap_src = digital.read_rap(k), k.name
                    except digital.DigitalError:
                        pass
        elif iso.is_iso_path(p):
            k = iso.find_key_file(p)                   # .dkey com o mesmo nome ao lado da ISO (como o redump entrega)
            if k is not None:
                try:
                    self.iso_key, self.key_src = iso.read_key_file(k), k.name
                except (OSError, iso.IsoError):
                    pass
        self.check_game()

    def pick_key(self):
        if self.digital():
            p = filedialog.askopenfilename(title=ui_deck.picker_title(t("Licença (.rap)")),
                                           filetypes=[(t("Licença do PS3"), "*.rap"), (t("Todos os arquivos"), "*.*")])
            if not p:
                return
            try:
                self.rap, self.rap_src = digital.read_rap(p), Path(p).name
            except digital.DigitalError as e:
                self.key_note(t("Não consegui ler a licença: {erro}").format(erro=e), error=True)
                return
            self.key_var.set("")
            self.key_note("")
            self.check_game()
            return
        p = filedialog.askopenfilename(title=ui_deck.picker_title(t("Chave do disco (.dkey)")),
                                       filetypes=[(t("Chave do disco"), "*.dkey *.key"), (t("Todos os arquivos"), "*.*")])
        if not p:
            return
        try:
            self.iso_key, self.key_src = iso.read_key_file(p), Path(p).name
        except (OSError, iso.IsoError) as e:
            self.key_note(t("Não consegui ler a chave: {erro}").format(erro=e), error=True)
            return
        self.key_var.set("")
        self.key_note("")
        self.check_game()

    TYPED = "\0digitado"                               # key_src/rap_src de chave/licenca digitada (nao e nome de arquivo)

    def key_note(self, text, error=False):
        """T-912: aviso da linha da licenca/chave. Nunca troca a conferencia do jogo nem esconde a linha."""
        if getattr(self, "key_msg", None) is not None and self.key_msg.winfo_exists():
            self.key_msg.configure(text=("✖ " + text) if (text and error) else text, fg="#ff8a8a" if error else self.app.MUTED)

    def on_key_text(self, *_):
        """Digitando: apaga o aviso antigo; com os 32 caracteres completos, usa o codigo sozinho (terminou de digitar)."""
        raw = self.key_var.get()
        if not raw.strip():
            return
        self.key_note("")
        clean = "".join(ch for ch in raw if ch not in " -\t")
        if len(clean) == 32 and all(ch in "0123456789abcdefABCDEF" for ch in clean):
            self.after_idle(lambda: self.key_var.get().strip() and self.use_typed_key())

    def use_typed_key(self, advance=False):
        """Usa o codigo/chave digitado. Caixa vazia: so lembra o que fazer (sem erro). Devolve True se aceitou."""
        dig = self.digital()
        raw = self.key_var.get()
        if not raw.strip():
            self.key_note(t("Digite o código de 32 caracteres ou escolha o arquivo .rap.") if dig
                          else t("Digite a chave de 32 caracteres ou escolha o arquivo .dkey."))
            return False
        try:
            if dig:
                self.rap, self.rap_src = digital.parse_rap_code(raw), self.TYPED
            else:
                self.iso_key, self.key_src = iso.parse_key(raw), self.TYPED
        except (digital.DigitalError, iso.IsoError):
            self.key_note(t("O código da licença tem 32 caracteres (0-9 e A-F).") if dig
                          else t("A chave tem 32 caracteres (0-9 e A-F)."), error=True)
            return False
        self.key_var.set("")
        self.key_note("")
        self.pending_advance = self.pending_advance or advance
        self.check_game()
        return True

    def on_game_text(self, *_):
        """Texto do caminho mudou: o ✔ da conferencia anterior deixa de valer."""
        self.ans["game_dir"] = ui_deck.normalize_wine_path(self.game_var.get())
        if self.check_state and self.check_state[0] != self.ans["game_dir"]:
            self.check_state, self.checked_dir, self.pending_advance = None, None, False
            self.iso_key, self.key_src = None, ""
            self.show_current_check()

    def check_game(self):
        d = ui_deck.normalize_wine_path(self.game_var.get())
        if d != self.game_var.get().strip():
            self.game_var.set(d)
        self.ans["game_dir"] = d
        if not d:
            self.pending_advance = False
            self.set_check(d, False, [(False, self.empty_msg())])
            return
        self.set_check(d, None, [(None, t("Conferindo o jogo (lê o EBOOT.BIN, pode levar alguns segundos)..."))])
        key, dig, rap = self.iso_key, self.digital(), self.rap

        def run():
            try:
                if dig:
                    ok, rows, st = digital.check(d, rap)
                elif iso.is_iso_path(d):
                    ok, rows, st = core.check_iso(d, key=key)
                else:
                    (ok, rows), st = core.check_game_rows(d), None
            except Exception as e:                      # nunca deixa o passo preso em 'Conferindo...'
                ok, rows, st = False, [(False, "Não consegui ler o jogo nesta pasta: {erro}", {"erro": f"{type(e).__name__}: {e}"})], None
            self.check_q.put(("check", d, ok, rows, st))
        self.app.bg(run)

    def set_check(self, d, ok, lines, iso_state=None):
        self.check_state = (d, ok, lines, iso_state)
        self.show_current_check()

    def search(self):
        """'Procurar no PC': a mesma busca do Preparar (RPCS3 e pastas comuns) e, se nao achar a pasta, a ISO."""
        if self.busy:
            return
        self.busy = "procurar"
        self.set_check(self.ans["game_dir"], None, [(None, t("Procurando o seu jogo em Documentos, Downloads, Área de Trabalho e nos discos…"))])

        def run():
            found = None
            try:
                found = prep.find_game(self.app.rpcs3_dirs()) if hasattr(self.app, "rpcs3_dirs") else prep.find_game([])
                if found is None:
                    found = prep.find_game_iso()
            except Exception:
                found = None
            self.check_q.put(("found", found))
        self.app.bg(run)

    def poll(self):
        try:
            if not self.winfo_exists():
                return
            while not self.check_q.empty():
                msg = self.check_q.get()
                getattr(self, "on_" + msg[0])(*msg[1:])
        except tk.TclError:
            return
        self._poll_id = self.after(150, self.poll)

    def on_check(self, d, ok, rows, st):
        if d != self.ans["game_dir"]:                  # resposta de um caminho que ja foi trocado
            return
        lines = [(f, t(k).format(**kw)) for f, k, kw in rows]
        if st in (core.ISO_DECRYPT, core.ISO_OPEN) and self.key_src:
            lines.append((True, t("Chave do disco: a digitada.") if self.key_src == self.TYPED
                          else t("Chave lida de {arq}.").format(arq=self.key_src)))
        if st in (digital.OK, digital.INSTALL) and self.rap_src:
            lines.append((True, t("Licença: o código digitado.") if self.rap_src == self.TYPED
                          else t("Licença lida de {arq}.").format(arq=self.rap_src)))
        self.set_check(d, ok, lines, st)
        self.checked_dir = d if ok else None
        if self.pending_advance:
            self.pending_advance = False
            if ok:
                self.next()

    def on_found(self, found):
        self.busy = None
        if found:
            self.set_path(str(found))
        else:
            self.set_check(self.ans["game_dir"], False, [(False, t("Não achei o jogo sozinho. Escolha a pasta ou a ISO."))])

    def show_current_check(self):
        if self.result is None or not self.result.winfo_exists():
            return
        cs = self.check_state
        needs_key = bool(cs and cs[0] == self.ans["game_dir"]
                         and cs[3] in (core.ISO_NEEDS_KEY, core.ISO_BAD_KEY, digital.NEEDS_RAP, digital.BAD_RAP))
        if needs_key:
            self.key_shown_for = self.ans["game_dir"]
        # T-912: a linha nao some. Digital: sempre a mostra (a licenca e sempre pedida; da para trocar arquivo/codigo a
        # qualquer hora). Disco: depois que a ISO pediu a chave, fica enquanto o caminho for o mesmo.
        if needs_key or self.digital() or (self.key_shown_for and self.key_shown_for == self.ans["game_dir"]):
            self.key_row.pack(fill="x", pady=(8, 0), before=self.result)
        else:
            self.key_row.pack_forget()
        if not cs or cs[0] != self.ans["game_dir"]:
            self.result.configure(text="")
            return
        _d, ok, lines, _st = cs
        text = "\n".join(("✔ " if f else "✖ " if f is False else "… ") + s for f, s in lines)
        self.result.configure(text=text, fg=self.app.OK_C if ok else (self.app.FG if ok is None else "#ff8a8a"))

    # ------------------------------------------------------------ ISO: decifrar (se precisar) e montar
    def use_iso(self, path):
        st = self.check_state[3] if self.check_state else None
        if st == core.ISO_DECRYPT:
            size = Path(path).stat().st_size
            dest_dir = Path(path).parent
            try:
                free = shutil.disk_usage(dest_dir).free
            except OSError:
                free = 0
            if free < size + (1 << 30):
                d = filedialog.askdirectory(title=ui_deck.picker_title(t("Pasta para a cópia decifrada da ISO ({gb} GB)").format(gb=f"{size / 2**30:.1f}")))
                if not d:
                    return
                dest_dir = Path(d)
            dst = iso.decrypted_copy_path(path, dest_dir)
            if not messagebox.askyesno(t("Criar a cópia decifrada"), t(
                    "A sua ISO está criptografada. O launcher vai criar uma cópia decifrada ({gb} GB) em:\n{dest}\n\n"
                    "A ISO original não muda. Leva alguns minutos. Continuar?").format(gb=f"{size / 2**30:.1f}", dest=dst)):
                return
            self.start_decrypt(path, dst)
            return
        self.start_mount(path)

    def busy_ui(self, on, text=""):
        if on:
            self.progress.pack(fill="x", pady=(4, 0))
            self.cancel_btn.pack(anchor="w", pady=4)
            if getattr(self, "next_btn", None):
                self.next_btn.state(["disabled"])
        else:
            self.progress.pack_forget()
            self.cancel_btn.pack_forget()
            if getattr(self, "next_btn", None):
                self.next_btn.state(["!disabled"])
        if text:
            self.result.configure(text=text, fg=self.app.FG)

    def cancel_busy(self):
        self.cancel_flag = True

    def start_decrypt(self, path, dst):
        self.busy, self.cancel_flag = "decifrar", False
        self.busy_ui(True, "… " + t("Criando a cópia decifrada da ISO…"))
        key = self.iso_key

        def run():
            try:
                with iso.Iso(path, key=key) as im:
                    im.decrypt_to(dst, progress=lambda a, b: self.check_q.put(("progress", a, b)),
                                  cancel=lambda: self.cancel_flag)
                self.check_q.put(("decrypted", path, str(dst), None))
            except InterruptedError:
                self.check_q.put(("decrypted", path, None, t("Cancelado. Nada foi gravado.")))
            except Exception as e:
                self.check_q.put(("decrypted", path, None, f"{type(e).__name__}: {e}"))
        self.app.bg(run)

    def on_progress(self, a, b):
        if self.progress.winfo_exists():
            self.progress.configure(value=int(1000 * a / max(1, b)))
            msg = "Instalando o jogo do PKG… {pct}%" if self.busy == "instalar" else "Criando a cópia decifrada da ISO… {pct}%"
            self.result.configure(text="… " + t(msg).format(pct=100 * a // max(1, b)))

    def on_decrypted(self, src, dst, err):
        self.busy = None
        self.busy_ui(False)
        if err or not dst:
            self.set_check(self.ans["game_dir"], False, [(False, t("Não consegui criar a cópia decifrada: {erro}").format(erro=err))], core.ISO_DECRYPT)
            self.checked_dir = None
            return
        self.iso_key, self.key_src = None, ""          # a chave sai da memoria: a copia ja esta aberta
        self.start_mount(dst)

    def start_mount(self, path):
        self.busy = "montar"
        self.busy_ui(True, "… " + t("Montando a ISO no Windows (só leitura)…"))
        self.progress.configure(mode="indeterminate")
        self.progress.start(12)

        def run():
            try:
                root = iso.mount(path)
                self.check_q.put(("mounted", path, root, None if core.is_game_dir(root) else t("a unidade montada não tem o jogo")))
            except Exception as e:
                self.check_q.put(("mounted", path, None, str(e)))
        self.app.bg(run)

    def on_mounted(self, path, root, err):
        self.busy = None
        try:
            self.progress.stop()
            self.progress.configure(mode="determinate")
        except tk.TclError:
            pass
        self.busy_ui(False)
        if err or not root:
            self.set_check(self.ans["game_dir"], False, [(False, t("O Windows não montou a ISO: {erro}").format(erro=err))])
            self.checked_dir = None
            return
        self.ans["game_iso"], self.ans["mount_root"] = path, root
        self.go(1)

    # ------------------------------------------------------------ digital: instalar o PKG numa pasta
    def use_pkg(self, path):
        size = Path(path).stat().st_size
        d = filedialog.askdirectory(title=ui_deck.picker_title(t("Pasta onde instalar o jogo ({gb} GB)").format(gb=f"{size / 2**30:.1f}")))
        if not d:
            return
        dest = digital.install_target(d)
        try:
            free = shutil.disk_usage(d).free
        except OSError:
            free = 0
        if free < size + (1 << 30):
            messagebox.showwarning(t("Sem espaço"), t("Falta espaço nessa pasta: o jogo precisa de {gb} GB livres.").format(gb=f"{size / 2**30 + 1:.1f}"))
            return
        if dest.exists():
            messagebox.showwarning(t("Pasta ocupada"), t("Já existe {dest}. Escolha essa pasta com o botão Pasta… ou outra pasta.").format(dest=dest))
            return
        if not messagebox.askyesno(t("Instalar o jogo"), t(
                "O launcher vai instalar o jogo do PKG ({gb} GB) em:\n{dest}\n\nO PKG não muda. Leva alguns minutos. Continuar?").format(
                gb=f"{size / 2**30:.1f}", dest=dest)):
            return
        self.start_install(path, d)

    def start_install(self, path, dest_dir):
        self.busy, self.cancel_flag = "instalar", False
        self.busy_ui(True, "… " + t("Instalando o jogo do PKG… {pct}%").format(pct=0))

        def run():
            try:
                out = digital.install_pkg(path, dest_dir, progress=lambda a, b: self.check_q.put(("progress", a, b)),
                                          cancel=lambda: self.cancel_flag)
                self.check_q.put(("installed", path, str(out), None))
            except digital.DigitalError as e:
                self.check_q.put(("installed", path, None, t("Cancelado. Nada foi gravado.") if self.cancel_flag else str(e)))
            except Exception as e:
                self.check_q.put(("installed", path, None, f"{type(e).__name__}: {e}"))
        self.app.bg(run)

    def on_installed(self, src, out, err):
        self.busy = None
        self.busy_ui(False)
        if err or not out:
            self.set_check(self.ans["game_dir"], False, [(False, t("Não consegui instalar o jogo: {erro}").format(erro=err))], digital.INSTALL)
            self.checked_dir = None
            return
        self.ans["game_dir"], self.ans["game_iso"] = out, None
        self.checked_dir = out
        self.go(1)
