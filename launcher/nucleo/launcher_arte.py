"""T-1001: home art placement and shader state

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def place_art(self, _event=None):
        """Fundo centralizado (cobre a area toda, ate 1920x1080) e elenco no canto de baixo, em qualquer tamanho/escala."""
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        if w < 10:
            w, h = S(self.HOME_W), S(self.HOME_H)
        c.coords("bg", w / 2, h / 2)
        c.coords("shade", w / 2, 0)
        c.coords("roster", w - S(17), h - S(42))
        shortage = max(0, S(self.HOME_H) - h)
        cover = self.art.get("icon")
        cover_bottom = S(28) + cover.height() if cover is not None else S(135)
        room_above_menu = max(0, S(204) - cover_bottom)
        offset = -min(shortage // 2, room_above_menu)
        c.move("menu", 0, offset - self._home_offset)
        self._home_offset = offset
        for text, y in ((self.status_lbl, S(468) + offset), (self.play_msg, S(498) + offset),
                        (self.keys_hint, h - S(35))):
            if text.y != y:
                text.y = y
                text.draw()
        c.itemconfigure(self.keys_hint.tag, state="normal" if h >= self.play_msg.y + S(75) else "hidden")

    def _shaders_ok(self, st=None):
        """T-955: o cache de shaders esta completo para o exe que o JOGAR abre (a etapa 6 do Preparar rodou ou a
        conferencia da abertura achou tudo pronto). Le so a marca core.SHC_CHECKED, sem abrir o exe."""
        if self.simular and "shaders" in self.__dict__.get("_prep_sim", set()):
            return True
        st = st or dict(self.st, game_dir=self.game_var.get())
        cmd = core.play_command(state=st)[0]
        return bool(cmd) and prep.shaders_state(cmd[0], st) == "feito"
