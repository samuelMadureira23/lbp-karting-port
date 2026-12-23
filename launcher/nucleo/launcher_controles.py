"""T-1001: controls page: rows, hover, waiting for a pad button or key, reset, UI language.

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def _layout_ctrl_cols(self, *_):
        """T-932: duas colunas lado a lado quando cabem; na janela estreita, uma embaixo da outra (a aba rola)."""
        boxes = getattr(self, "_ctrl_boxes", [])
        if not boxes:
            return
        self.ctrl_list.update_idletasks()
        avail = self.ctrl_list.winfo_width()
        need = sum(b.winfo_reqwidth() for b in boxes) + S(14) * len(boxes)
        one = len(boxes) > 1 and 1 < avail < need
        if one == getattr(self, "_ctrl_one_col", None) and all(b.grid_info() for b in boxes):
            return
        self._ctrl_one_col = one
        self.ctrl_list.columnconfigure(1, weight=0 if one else 1, uniform="" if one else "controls")
        for i, b in enumerate(boxes):
            b.grid_configure(row=i if one else 0, column=0 if one else i, sticky="nw" if one else "new",   # T-936 (L20)
                             pady=(0, S(12)) if one and i < len(boxes) - 1 else 0)

    def _row_hover(self, key, on):
        if key == self.ctrl_wait:
            return
        fl, vl, bg = self.ctrl_cells[key]
        for w in (fl, vl):
            w.configure(bg=self.HOVER_C if on else bg)

    def _paint_rows(self):
        kb = self._show_kind() == "teclado"
        for key, (fl, vl, bg) in self.ctrl_cells.items():
            on = key == self.ctrl_wait
            for w in (fl, vl):
                w.configure(bg=self.SEL_C if on else bg, fg=self.GOLD_HI if on else self.FG)
            if on:
                vl.configure(text=t("aperte a tecla…") if kb else t("aperte o botão…"))
        if self.ctrl_wait:
            self.ctrl_hint.configure(text=t("Aperte o botão novo (ou a tecla, no Teclado). Esc ou clicar de novo na "
                                            "linha cancela."))
        elif kb:
            self.ctrl_hint.configure(text=t("Clique numa linha e aperte a tecla nova."))   # T-932: 1 linha curta
        else:
            self.ctrl_hint.configure(text=t("Clique numa linha e aperte o botão novo no controle. Se o botão já tinha "
                                            "outra função, as duas trocam de lugar."))

    def on_row_click(self, key):
        if self.ctrl_wait == key:
            self.cancel_wait()
            return
        self.cancel_wait()
        self.stop_player_detect()                      # T-913: um Detectar de jogador por vez com o remapear
        self.ctrl_wait = key
        self.bind("<KeyPress>", self.on_key)
        if self.pad_reader:
            self.pad_reader.pressed()                  # descarta o que ja estava apertado
        self._paint_rows()

    def cancel_wait(self):
        if self.ctrl_wait is not None:
            self.ctrl_wait = None
            self.unbind("<KeyPress>")
            if hasattr(self, "ctrl_cells"):
                self.build_ctrl_list()

    def poll_pad(self):
        """'Aperte o botao novo': le o controle (XInput e DS4/DualSense por HID) enquanto uma linha espera."""
        try:
            if self.ctrl_wait and self._show_kind() != "teclado":
                got = self.pad_reader.pressed()
                if got:
                    self.ctrl_map = controls.assign(self.ctrl_map, self.ctrl_wait, got[0])
                    self.mark_dirty()
                    self.cancel_wait()
        finally:
            self._pad_id = self.after(40, self.poll_pad)

    def on_key(self, ev):
        if not self.ctrl_wait:
            return None
        if ev.keysym == "Escape":
            self.cancel_wait()
            return "break"
        if self._show_kind() != "teclado":
            return "break"
        name = controls.tk_key_name(ev.keysym)
        if not name:
            return "break"
        self.kb = controls.set_key(self.kb, self.ctrl_wait, name)
        self.kb_dirty = True
        self.mark_dirty()
        self.cancel_wait()
        return "break"

    def reset_controls(self):
        self.cancel_wait()
        if self._show_kind() == "teclado":
            cmd, _w = core.play_command()
            ref = Path(cmd[0]).parent / "keymap.ini" if cmd else None
            if ref and ref.is_file():                  # o keymap.ini que vem com o exe = padrao do port
                self.kb, self.kb_dirty = controls.load_keyboard(ref), True
        else:
            self.ctrl_map = dict(controls.DEFAULT_MAP)
        self.mark_dirty()
        self.build_ctrl_list()

    def change_ui_lang(self, *_):
        """Troca o idioma do launcher: salva tudo e remonta a janela (mesmo processo)."""
        if self.refuse_if_busy(t("Idioma")):                # T-671: remontar a janela largava a montagem sem dono
            self.ui_lang.set(next(n for n in i18n.LANGS if i18n.LANGS[n] == i18n.lang()))
            return
        self.save_all()
        self.st["idioma_launcher"] = i18n.LANGS[self.ui_lang.get()]
        core.save_ui_language(self.st["idioma_launcher"])
        core.save_state(self.st)
        self.restart = True
        self.destroy()
