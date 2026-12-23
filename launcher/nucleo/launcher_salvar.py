"""T-1001: shader-wait actions, dirty flag, saving all settings, background colour.

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def shc_action(self, action):
        """Botao da janela de shaders: 'cancel' para o preparo e nao abre o jogo (o que ja ficou pronto fica no cache)."""
        if self._shc_running():                             # T-980: na etapa 6 (o resto e com a _shc_step_end)
            self.close_shc()
            self.bg(self._shc_cancel)
            return
        ctl = getattr(self, "shc_control", None)
        if ctl is not None and not ctl.get("action"):
            self.bg(lambda: core.stop_precompile(ctl, action))
        self.close_shc()
        if action == "cancel":
            self.play_msg.configure(text=t("Cancelado. Na próxima vez os shaders continuam de onde pararam."))

    def close_shc(self):
        if getattr(self, "shc_win", None):
            self.shc_win.destroy()
            self.shc_win = None

    def mark_dirty(self, *_):
        self.dirty = True
        self.save_msg.configure(text=t("Há mudanças não salvas."))
        if hasattr(self, "status_lbl"):
            self.refresh_status()

    def save_all(self):
        mine = dict(self.vals)                     # inclui o que nao tem campo na tela (ex. o arquivo de teclas)
        mine.update({k: core.stored_value(k[0], k[1], v.get(), t) for k, v in self.opt_vars.items()})
        extra = None
        try:                                       # T-678: o teclado tambem (antes ficava fora: OSError mudo no VOLTAR)
            if hasattr(self, "ctrl_map"):
                if self.kb_dirty:
                    controls.save_keyboard(self.kb_path, self.kb)
                    mine[("controles", "keymap")] = str(self.kb_path)
                    self.kb_dirty = False
                extra = {"controle": controls.map_section(self.ctrl_map)}
            self.vals = core.merge_settings(self._loaded, mine, core.load_settings())
            core.save_settings(self.vals, extra=extra)
            self._loaded = dict(self.vals)
            self.st.update(game_dir=self.game_var.get())
            core.save_state(self.st)
        except OSError as e:                       # T-514: pasta somente leitura/OneDrive/antivirus: antes era mudo
            messagebox.showerror(t("Salvar"), t("Não consegui salvar as configurações. A pasta do port está protegida (somente leitura, OneDrive ou antivírus)? Mova o port para uma pasta sua, como C:\\Jogos.") + f"\n\n{e}")
            return False
        self.dirty = False
        self.save_msg.configure(text=t("Salvo."))
        self.refresh_status()

    def bg(self, fn):
        threading.Thread(target=fn, daemon=True).start()
