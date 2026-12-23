"""T-1001: animated home menu marker and menu focus.

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def _animate_menu_marker(self):
        """Desliza a faixa do jogo quando o mouse muda de linha e apaga ao sair."""
        c = self.canvas
        if self._menu_motion is not None:
            c.after_cancel(self._menu_motion)
            self._menu_motion = None
        if self._menu_marker is None:
            return
        images = self._img["menu_glow"]
        target = self._menu_rows.get(self._menu_hover)
        start = self._menu_marker_pos
        if start is None:
            if target is None:
                return
            start = target - 4
        if target is None:
            target = start
        start_alpha = self._menu_marker_alpha
        target_alpha = len(images) - 1 if self._menu_hover is not None else 0
        if start == target and start_alpha == target_alpha:
            return
        begin = time.monotonic()

        def frame():
            fraction = min(1.0, (time.monotonic() - begin) / 0.15) if self._animate_ui else 1.0
            eased = 1 - (1 - fraction) ** 3
            self._menu_marker_pos = start + (target - start) * eased
            self._menu_marker_alpha = round(start_alpha + (target_alpha - start_alpha) * eased)
            c.coords(self._menu_marker, S(self.MENU_X - 16), S(self._menu_marker_pos) + self._home_offset)
            c.itemconfigure(self._menu_marker, image=images[self._menu_marker_alpha])
            if fraction < 1:
                self._menu_motion = c.after(15, frame)
            else:
                self._menu_motion = None
                if target_alpha == 0:
                    self._menu_marker_pos = None

        frame()

    def _menu_has_focus(self, label):
        return (self._menu_index is not None and self._menu_key and self._menu_index < len(self._menu_key)
                and self._menu_key[self._menu_index] == label and self.focus_get() is self.canvas)

    def _focus_home_menu(self, event):
        if not self._menu_key:
            return None
        index = self._menu_index
        if index is not None and index < len(self._menu_key):
            self._hover[self._menu_key[index]]()
        if event.type == tk.EventType.FocusOut:
            self._menu_index = None
            return None
        if event.type == tk.EventType.FocusIn:
            index = 0 if index is None or index >= len(self._menu_key) else index
        else:
            index = ((index or 0) + (1 if event.keysym == "Down" else -1)) % len(self._menu_key)
        self._menu_index = index
        label = self._menu_key[index]
        self._hover[label](focused=True)
        self._menu_hover = label
        self._animate_menu_marker()
        return "break"
