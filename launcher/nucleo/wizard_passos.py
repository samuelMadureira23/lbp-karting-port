"""T-1001: wizard: next/go between steps and step labels.

Part of the launcher core that runs INSIDE the class Wizard of the port's wizard.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
wizard.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    def next(self):
        name = core.WIZARD_STEPS[self.step]
        if name == "idioma":
            nick = self.ans["nick"].strip()
            if nick and not core.valid_nick(nick):
                self.nick_msg.configure(text=t("Apelido inválido: use de 3 a 16 letras, números, - ou _, começando por letra. "
                                               "Ou deixe vazio."), fg="#ff8a8a")
                return
        if name == "jogo":
            if self.busy:
                return
            d = self.ans["game_dir"].strip()
            if not d:
                self.set_check(d, False, [(False, self.empty_msg())])
                return
            kv = getattr(self, "key_var", None)
            if kv is not None and kv.get().strip():    # T-912: codigo digitado e nao usado: valida ao avancar
                self.use_typed_key(advance=True)       # aceito: confere e segue; errado: aviso embaixo da caixa
                return
            if d != self.checked_dir:                 # ainda nao conferido: confere e so segue se passar
                self.pending_advance = True
                self.check_game()
                return
            if self.digital():
                if digital.is_pkg_path(d):              # PKG: instala numa pasta e so entao segue
                    self.use_pkg(d)
                    return
            elif iso.is_iso_path(d):                   # ISO: monta (e decifra antes, se for cifrada) e so entao segue
                self.use_iso(d)
                return
            self.ans["game_iso"] = None
        self.go(1)

    def go(self, d):
        self.step = max(0, min(len(core.WIZARD_STEPS) - 1, self.step + d))
        self.render()

    def label(self, parent, text, muted=False, **kw):
        kw.setdefault("wraplength", self.app.px(780))
        kw.setdefault("justify", "left")
        return ttk.Label(parent, text=text, style="Muted.TLabel" if muted else "TLabel", **kw)
