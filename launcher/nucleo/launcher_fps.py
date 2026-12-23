"""T-1001: fps limit and refresh rate warnings

Part of the launcher core that runs INSIDE the class Launcher of the port's launcher.py
(nucleo.carregar_na_classe(globals(), locals(), ...)): the members below land in the class at the same place, with
launcher.py's globals. The `if True:` keeps the class indentation, so the code is byte for byte what the class had.
Do not import this file."""

if True:
    # ------------------------------------------------------------ Graficos / Controles
    def warn_fps_limit(self, shown):
        """T-587: o limite de fps muda a velocidade da luta (a logica do jogo e por quadro), nao so a imagem."""
        if core.stored_value("video", "limite_fps", shown, t) != "60":
            messagebox.showwarning(t("Limite de fps"), t("Atenção: o jogo roda a lógica pelo quadro. Com o limite em 30, a luta inteira fica em câmera lenta, não só a imagem. No online vale o mesmo: com 30, a luta dos dois fica em câmera lenta."))

    def sync_limite_fps(self):
        """T-700: Taxa em 120 -> 'Limite de fps' acinzentado mostrando 120 (a Taxa vence o limite no env).

        So a exibicao muda: a variavel do campo (a escolha salva, 60 ou 30) nao e tocada, entao o env e o ini
        saem iguais e, voltando a Taxa para 60, o campo reaparece com o valor que o usuario tinha.
        """
        w, v = getattr(self, "limite_widget", None), self.opt_vars.get(("video", "limite_fps"))
        taxa = self.opt_vars.get(("video", "taxa"))
        if w is None or v is None or taxa is None:
            return
        if core.stored_value("video", "taxa", taxa.get(), t) in core.LOGIC_HZ:
            if getattr(self, "limite_shown", None) is None:
                self.limite_shown = tk.StringVar()
            self.limite_shown.set(t("120 (pela Taxa)"))
            w.configure(textvariable=self.limite_shown, state="disabled")
            off = True
        else:
            w.configure(textvariable=v, state="readonly")
            off = False
        nl = self.__dict__.get("opt_name_labels", {}).get(("video", "limite_fps"))
        if nl is not None:                             # T-936 (L8): o nome tambem fica cinza, como a caixa
            nl.configure(foreground=self.OFF_C if off else self.FG)

    def warn_taxa(self, shown):
        """O 120 deixa o jogo em camera lenta se o PC nao sustentar (Dono 26/11, T-949: nao e mais experimental).

        O aviso vem antes de jogar, em palavras de leigo e em tom normal, com a regra do online.
        """
        if core.stored_value("video", "taxa", shown, t) != "60":
            messagebox.showwarning(t("Taxa de atualização"), t("Com a Taxa em 120, o seu PC precisa manter 120 quadros por segundo. Se não conseguir, o jogo inteiro fica em câmera lenta — isso não é defeito; nesse caso, volte para 60. No online, os dois jogadores devem usar a mesma Taxa (com o IP do amigo preenchido, este PC joga em 60)."))
