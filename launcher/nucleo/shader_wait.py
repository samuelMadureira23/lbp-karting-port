"""T-980 (Dono 30/11, v0.7): a etapa 6 do Preparar ('Graficos do jogo (shaders)') com a janelinha do T-266 e o 'Jogar mesmo
assim', com aviso.

Regras decididas: a janelinha (igual a de antes da T-955) abre sozinha na etapa; o 'Jogar mesmo assim' dela abre um aviso (a
caixa do aviso dos 120 Hz) e so o botao do aviso abre o jogo; 'Cancelar' para o preparo e nao abre nada. Antes de abrir o
jogo o preparo PARA de verdade (o exe do jogo e a ferramenta da T-570: nunca compilam com o jogo aberto) e volta sozinho, de
onde parou, quando o jogo fecha ou quando o launcher abre de novo. O cache nunca e marcado como pronto pela metade (por isso o
atalho da area de trabalho so nasce com tudo pronto). Falta a pasta do jogo, o exe, o ELF ou o motor = o jogo nao abre: sem o
botao. So a conferencia falhou (issue #18) = o jogo abre: o botao aparece e o aviso vem sem numeros.

ShaderWait e misturada na classe Launcher (launcher.py); fica aqui para o launcher.py mudar pouco."""
import ctypes
import subprocess
import time
import tkinter as tk
from pathlib import Path

import core
import i18n
import native_box
import prep
from i18n import t


def shc_eta_text(kind, sec):
    """T-567: texto da estimativa na janela de shaders (ShcEta.estimate)."""
    mins = max(1, int(-(-(sec or 0) // 60)))          # para cima: "~3 min", nunca "~0 min"
    if kind == "pronto":
        return t("Pronto.")
    if kind == "quase":
        return t("Quase pronto para jogar...")
    if kind == "calculando":
        return t("Calculando o tempo...")
    if kind == "tier1":
        return t("Pode jogar em menos de 1 min") if sec < 60 else f"{t('Pode jogar em cerca de')} {mins} {i18n.unit_min()}"
    if kind == "resto":
        return f"{t('O resto termina em cerca de')} {mins} {i18n.unit_min()}"
    return f"{t('Falta cerca de')} {mins} {i18n.unit_min()}"


class ShaderWait:
    SHC_WHY = "Só na primeira vez (e depois de atualizar o port). Assim o jogo não engasga durante a partida."
    SHC_SAVE_S = 5.0            # de quanto em quanto tempo o progresso vai para o disco (aviso do JOGAR com o preparo parado)
    SHC_YIELD_S = 2.0           # de quanto em quanto tempo procura um jogo aberto por fora (atalho) durante o preparo
    RESUME_MS = 3000
    _shc_now = _shc_pause = None

    # ------------------------------------------------------------ a etapa 6 do Preparar (fora da thread do Tk)
    def _shc_state(self):
        game = self.__dict__["_game"] if "_game" in self.__dict__ else self.game_var.get()
        return dict(self.st, game_dir=game)

    def _shc_running(self):
        return bool(self.__dict__.get("_shc_step"))

    def _prep_shaders(self, s):
        """T-955: a ULTIMA etapa do Preparar. 1) espera a ferramenta do kit, se ela ja preparava junto com o Montar (T-570);
        2) confere o cache com o exe montado (core.direct_play_ready: so le a identidade, sem jogo); 3) se faltar algo,
        prepara agora com o exe montado e confere de novo. Quem ja tinha tudo pronto passa por aqui em segundos.
        T-980: a janelinha abre sozinha; 'Jogar mesmo assim' (ou um jogo aberto por fora) para o preparo aqui no meio."""
        self._shc_pause = self._shc_now = self._shc_ctl = None
        self._shc_failed = self._shc_cannot = False
        self._shc_unchecked = None
        self._shc_step = True
        r = None
        try:
            r = self._prep_shaders_run()
        finally:
            self._shc_step = False
            self._shc_ctl = None
            self.ui(self._shc_step_end, r)
        return r is True

    def _prep_shaders_run(self):
        """True = pronto; False = erro ja mostrado; 'pausa' = parou para o jogo abrir (nada a mostrar: volta sozinho)."""
        n = prep.STEPS.index("shaders")
        head = t("Etapa {n} de {m}: {nome}...").format(n=n + 1, m=len(prep.STEPS), nome=self._low(t(self.PREP_NAMES[n])))
        est = {"eta": core.ShcEta(time.monotonic()), "saved": 0.0, "look": 0.0, "phase": None}
        st = self._shc_state()
        cmd = core.play_command(state=st)[0] if not self.simular else None
        exe = Path(cmd[0]) if cmd else None
        try:                                            # T-1237: o exe prepara tambem o Vulkan? (a janela mostra as 2 fases)
            vk_on = bool(exe) and core.supports_vk_precompile(exe)
        except Exception:
            vk_on = False
        self._shc_phase_label = ""

        def show(k=0, total=0):
            now = time.monotonic()
            lines = [head]
            phase = (self.__dict__.get("_shc_ctl") or {}).get("phase")
            if phase != est["phase"]:                   # T-1237: fase nova (D3D12 -> Vulkan): estimativa do zero
                est["phase"], est["eta"] = phase, core.ShcEta(now)
            apis = (self.__dict__.get("_shc_ctl") or {}).get("apis") or (["d3d12", "vulkan"] if vk_on else [])
            lab = core.shc_phase_label(phase, apis) if apis else ""   # T-1237: so a API escolhida ou as duas
            label = t(lab) if lab else ""
            self._shc_phase_label = label
            if label:
                lines.append(label)
            if total:
                est["eta"].update(k, total, now)
                kind, sec = est["eta"].estimate(now)
                self._shc_now = (k, total, kind, sec)
                lines.append(t("Preparando os gráficos: {pct}% ({n} de {m})").format(pct=min(100, int(100 * k / total)), n=k, m=total))
                lines.append(shc_eta_text(kind, sec))
                if exe is not None and now - est["saved"] >= self.SHC_SAVE_S:
                    est["saved"] = now
                    core.write_shaders_progress(exe, st, k, total, sec)
                if not self._shc_pause:
                    self.ui(self.show_shc, k, total, True)
            else:
                lines.append(t("Conferindo os gráficos do jogo..."))
                if self.__dict__.get("_play_after_shc") and not self._shc_pause:
                    self.ui(self.show_shc, 0, 0, True)                      # T-1237 (#14186): veio do JOGAR: a janela na hora
            lines.append(t(self.SHC_WHY))
            self.ui(self.prep_progress, n, min(0.99, k / total) if total else 0.0, "\n".join(lines))
            if exe is not None and not self._shc_pause and now - est["look"] >= self.SHC_YIELD_S:
                est["look"] = now
                if self._foreign_games(exe):                                # abriram o jogo por fora (atalho): nunca junto
                    self._shc_request_pause("jogo")

        show()
        self.ui(self.refresh_status)                                        # o Inicio passa a mostrar JOGAR (leva ao aviso)
        if self.simular:
            time.sleep(self.sim_delay)
            self._prep_sim.add("shaders")
            return True
        es = self.__dict__.get("_early_shc")
        if es is not None:                                                  # T-570: a ferramenta do kit ja esta nisso
            while not es.done.wait(1.0):
                show(es.n, es.m)
        if self._shc_pause:
            return self._shc_paused(exe, st)
        ok, why = core.direct_play_ready(state=st)
        if ok:
            return True
        if self._shc_pause:
            return self._shc_paused(exe, st)
        if why != "shaders":                                                # nao deu nem para ler a identidade
            return self._shc_fail_identity(why, st)
        self.log(t("Preparando os gráficos do jogo (shaders) com o jogo montado..."))
        est["eta"] = core.ShcEta(time.monotonic())
        show()
        ctl = self._shc_ctl = {}
        if self._shc_pause:                                                 # pediram entre a conferencia e o controle
            return self._shc_paused(exe, st)
        tracked = []

        def popen(*a, **k):
            p = self.track_child(subprocess.Popen(*a, **k))                 # fechar o launcher fecha o preparo junto
            tracked.append(p)
            return p
        msg = None
        try:
            core.launch_game(st["game_dir"], core.load_settings(), None, only_shaders=True, state=st, progress=show, control=ctl,
                             popen=popen)
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"
        finally:
            for p in tracked:
                self.untrack_child(p)
        if self._shc_pause:
            return self._shc_paused(exe, st)
        ok, why = core.direct_play_ready(state=st)
        if ok and msg is None:
            return True
        if why not in (None, "shaders"):                                    # o exe sumiu ou nao diz mais a identidade
            if msg:
                self.log(msg)
            return self._shc_fail_identity(why, st)
        self._shc_failed = True
        return self.fail(t("A preparação dos gráficos (shaders) parou. Clique em Tentar de novo; se repetir, clique em Relatar problema."),
                         [str(msg or why), "user\\logs\\shaders.log"], last=[(t("Jogar mesmo assim"), self.play_anyway)])

    def _shc_paused(self, exe, st):
        if exe is not None and self._shc_now:                               # o aviso diz onde parou
            k, total, _kind, sec = self._shc_now
            core.write_shaders_progress(exe, st, k, total, sec)
        self.log(t("Cancelado. Na próxima vez os shaders continuam de onde pararam.") if self._shc_pause == "cancelar"
                 else t("Preparo dos gráficos parado para o jogo abrir."))
        return "pausa"

    def _shc_fail_identity(self, why, st):
        """O exe nao disse a identidade dos shaders. Com a pasta do jogo, o exe, o ELF e o motor no lugar (#18) o jogo abre:
        'Jogar mesmo assim'. Faltando um deles nao ha o que abrir: sem o botao."""
        self._shc_failed = True
        self._shc_unchecked = why
        self._shc_cannot = not core.can_open_game(state=st)
        self.log(f"direct_play_ready: {why}")                               # T-979: o motivo vai para o preparar.log do relatorio
        msg = t("Não consegui conferir os gráficos do jogo (shaders). Clique em Tentar de novo; se repetir, clique em Relatar problema.")
        try:                                                                # T-issue35 (#35): .psarc que o exe nao le
            bad = core.psarc_problems(st.get("game_dir"), core.update_ready(st))
        except Exception:
            bad = []
        if bad:
            msg = t("Alguns arquivos do jogo não podem ser lidos:\n{arquivos}\n\nSe o jogo é uma ISO, use a ISO decifrada (ou a cópia decifrada que o launcher cria com a chave .dkey) ou copie a pasta do disco de novo, e escolha de novo na página Início.").format(
                arquivos="\n".join(f"{p}: {m}" for p, m in bad[:6]) + (f"\n(+{len(bad) - 6})" if len(bad) > 6 else ""))
        return self.fail(msg,
                         [f"direct_play_ready: {why}"],
                         last=[] if self._shc_cannot else [(t("Jogar mesmo assim"), self.play_anyway)])

    def _shc_step_end(self, r):
        """Fim da etapa, na thread da janela. r = True (pronto), False (erro), 'pausa' ou None (excecao)."""
        self.close_shc()
        self.close_shc_notice()
        self.refresh_status()
        if r is not True:
            self._play_after_shc = False                                    # T-1237: parou ou deu erro: o jogo nao abre sozinho
        if r == "pausa" and self.__dict__.get("_shc_pause") == "cancelar":                  # o Cancelar da janelinha: so volta se pedirem
            self.prep_stop()
            self.prep_stage.configure(text=t("Cancelado. Na próxima vez os shaders continuam de onde pararam."))
        elif r == "pausa":
            self.prep_stop()
            self.prep_stage.configure(text=t("Preparo parado para o jogo abrir. Ele volta sozinho, de onde parou, quando o jogo fechar."))
            self._resume_later()
        elif not r and self.wiz is None and not self.opts.winfo_ismapped():
            self.show_opts("Preparar")                                      # o erro e os botoes dele moram na aba Preparar

    # ------------------------------------------------------------ parar de verdade
    def _shc_pids(self):
        """Os processos do proprio preparo (o --precompile-shaders e o mesmo exe do jogo)."""
        proc = (self.__dict__.get("_shc_ctl") or {}).get("proc")
        pid = getattr(proc, "pid", None)
        return core._child_pids(pid) if isinstance(pid, int) else set()

    def _foreign_games(self, exe):
        """Jogos abertos desta pasta que nao sao o proprio preparo."""
        try:
            games = core.running_games(build_dir=Path(exe).parent)
            if not games:
                return []
            mine = self._shc_pids()
            return [g for g in games if g[0] not in mine]
        except Exception:                                                   # na duvida nao para o preparo
            return []

    def _shc_request_pause(self, why):
        """Pede a parada: mata a ferramenta da T-570 e o exe do preparo (so eles; cada shader ja esta no disco)."""
        self._shc_pause = why
        es = self.__dict__.get("_early_shc")
        if es is not None and not es.done.is_set():
            es.stop()
        ctl = self.__dict__.get("_shc_ctl")
        if ctl is not None:
            ctl["action"] = "pause"
            if ctl.get("proc") is not None:                                 # sem proc o stop_precompile mataria um jogo aberto
                games = core.running_games(build_dir=Path(ctl["exe"]).parent) if ctl.get("exe") else None
                core.stop_precompile(ctl, "pause", games=games)

    def _shc_cancel(self, sleep=time.sleep):
        """O Cancelar da janelinha (fora da thread do Tk): para o preparo desta vez e nao abre o jogo."""
        ctl = self.__dict__.get("_shc_ctl")
        self._shc_request_pause("cancelar")
        for _ in range(24):                                                 # 6 s depois o exe ainda vive: fecha a arvore toda
            if not self._shc_running() or self.__dict__.get("_shc_ctl") is not ctl:
                return
            sleep(0.25)
        core.abort_precompile(ctl)

    def _stop_shaders_now(self, wait_s=40, sleep=time.sleep):
        """Para o preparo e ESPERA ele acabar. False = nao parou (o jogo nao abre: nunca os dois juntos)."""
        for i in range(int(wait_s * 4)):
            es = self.__dict__.get("_early_shc")
            if (es is None or es.done.is_set()) and not self._shc_running() and not self.__dict__.get("_prep_busy"):
                return True
            if i % 4 == 0:
                self._shc_request_pause("jogar")
            if i == 24:                                                     # 6 s depois o exe ainda vive: fecha a arvore toda
                core.abort_precompile(self.__dict__.get("_shc_ctl"))
            sleep(0.25)
        return False

    # ------------------------------------------------------------ voltar sozinho
    def _game_open(self):
        p = self.__dict__.get("game_proc")
        try:
            if p is not None and p.poll() is None:
                return True
            cmd = core.play_command(state=dict(self.st))[0]
            return bool(cmd) and bool(core.running_games(build_dir=Path(cmd[0]).parent))
        except Exception:
            return False

    def _asking(self):
        """Uma pergunta ou o relato abertos (a oferta da T-966 depois de uma queda): o preparo nao volta por cima deles."""
        try:
            d = self.__dict__.get("report_dialog")
            return bool(str(self.tk.call("grab", "current")) or (d is not None and d.winfo_exists()))
        except Exception:
            return False

    def _resume_later(self, ms=None):
        """Tenta retomar a etapa 6 daqui a pouco; com o jogo aberto, espera ele fechar."""
        if self.simular or self.__dict__.get("_resume_id"):
            return
        self._resume_id = self.after(ms or self.RESUME_MS, self._resume_tick)

    def _resume_tick(self):
        self._resume_id = None
        if self.__dict__.get("_shc_failed"):                                # deu erro: espera a pessoa (nao repete sozinho)
            return
        if self.heavy_busy() or self.__dict__.get("_launching") or self.wiz is not None or self._asking() or self._game_open():
            return self._resume_later()

        def work():
            try:
                nxt = prep.next_step(self.prep_plan())
            except Exception:                                               # um arquivo preso por um instante: tenta de novo
                self.ui(self._resume_later)
                return
            if nxt is not None and nxt["id"] == "shaders":
                self.ui(self._resume_go)
        self.bg(work)

    def _resume_go(self):
        if self.heavy_busy() or self.__dict__.get("_launching") or self._asking() or self._game_open():
            return self._resume_later()
        self.prep_all()

    # ------------------------------------------------------------ o aviso do 'Jogar mesmo assim'
    def play_anyway(self):
        self.show_shc_notice()

    def _shc_notice_text(self):
        """(titulo, quanto falta). Com o preparo rodando, os numeros dele; parado, os da ultima vez."""
        run = self._shc_running()
        now = self.__dict__.get("_shc_now") if run else None
        if not now and (run or not self.__dict__.get("_shc_unchecked")):    # a conferencia falhou: nao ha numero que valha
            st = self._shc_state()
            cmd = core.play_command(state=st)[0]
            now = core.read_shaders_progress(cmd[0], st) if cmd else None
        head = (t("O launcher ainda está preparando os gráficos do jogo (shaders).") if run
                else t("Falta terminar de preparar os gráficos do jogo (shaders)."))
        if not now:
            return head, ""
        k, total, kind, sec = now
        left = shc_eta_text(kind, sec) if (sec or kind in ("calculando", "pronto")) else ""
        return head, "  ".join(x for x in (t("Prontos: {n} de {m}.").format(n=k, m=total), left) if x)

    def _shc_notice_msg(self):
        head, left = self._shc_notice_text()
        return "\n\n".join(("\n".join(x for x in (head, left) if x),
                            t("Se jogar agora, o jogo pode travar por instantes durante as lutas.") + " "
                            + t("O recomendado é esperar terminar. É só uma vez: depois o jogo abre direto."),
                            t("Jogando agora, o preparo faz uma pausa e continua sozinho, de onde parou, quando você fechar o jogo.")))

    def show_shc_notice(self):
        """A mesma caixa do aviso dos 120 Hz (Dono 30/11). So o botao dela abre o jogo."""
        if self.__dict__.get("shc_notice"):
            self.shc_notice.lift()
            return
        box = self.shc_notice = native_box.AskBox(
            self._hwnd(), t("Jogar mesmo assim"), self._shc_notice_msg(), t("Jogar mesmo assim"), t("Esperar (recomendado)"),
            lambda ans: self.ui(self._shc_notice_done, box, ans))
        self._shc_win_enable(False)
        box.open()

    def _hwnd(self):
        return ctypes.windll.user32.GetParent(self.winfo_id()) or self.winfo_id()

    def _shc_win_enable(self, on):
        """Com o aviso aberto a janelinha nao responde (como a janela principal, que a propria caixa trava)."""
        if self.__dict__.get("shc_win"):
            try:
                self.shc_win.attributes("-disabled", not on)
            except tk.TclError:
                pass

    def _shc_notice_update(self):
        if self.__dict__.get("shc_notice"):
            self.shc_notice.update(self._shc_notice_msg())

    def close_shc_notice(self):
        box = self.__dict__.get("shc_notice")
        if box:
            self.shc_notice = None
            box.close()
            self._shc_win_enable(True)

    def _shc_notice_done(self, box, ans):
        """A resposta da caixa. Se ela ja nao era a atual (o preparo acabou e fechou a caixa), nao vale."""
        if self.__dict__.get("shc_notice") is not box:
            return
        {"sim": self._shc_notice_play, "nao": self._shc_notice_wait}.get(ans, self._shc_notice_close)()

    def _shc_notice_close(self):
        """X/Esc: nada muda (o preparo, se roda, segue). Veio da caixa de erro (ja escondida): o botao PREPARAR volta."""
        self.close_shc_notice()
        if not self._prep_busy:
            self.prep_stop()

    def _shc_notice_wait(self):
        self.close_shc_notice()
        if not self.heavy_busy() and not self.__dict__.get("_launching"):   # preparo parado: esperar = continuar o preparo
            if self._game_open():                                           # com o jogo aberto nada roda: volta quando ele fechar
                self._shc_failed = False
                return self._resume_later()
            self.prep_all()

    def _shc_notice_play(self):
        self.close_shc_notice()
        self.close_shc()
        if not self._prep_busy:
            self.prep_stop()
            self.prep_stage.configure(text=t("Preparo parado para o jogo abrir. Ele volta sozinho, de onde parou, quando o jogo fechar."))
        self._shc_failed = False                                            # depois do jogo o preparo tenta mais uma vez
        self._launch(None, partial=True)

    def shc_ask_play(self):
        """JOGAR com os shaders faltando. Com o preparo rodando, o aviso na hora. Parado, confere antes (o exe diz a
        identidade em segundos): ja esta pronto = abre; faltam shaders (ou so a conferencia falhou) = o aviso; o jogo nao
        abriria = a etapa diz o erro."""
        if self._shc_running() and not self.__dict__.get("_shc_pause"):
            # T-1237 (#14186, Dono 14/12): JOGAR com o preparo rodando = a janela de preparo na frente e o jogo abre
            # sozinho quando ele acabar (o 'Jogar mesmo assim' fica na propria janela)
            self._play_after_shc = True
            now = self.__dict__.get("_shc_now")
            self.show_shc(*(now[:2] if now else (0, 0)), True)
            return
        if self._shc_running() or self.simular:
            return self.show_shc_notice()
        if self.__dict__.get("_shc_asking"):
            return
        self._shc_asking = True
        self.play_msg.configure(text=t("Conferindo os gráficos do jogo..."))
        st = self._shc_state()

        def run():
            try:
                ok, why = core.direct_play_ready(state=st)
            except Exception as e:
                ok, why = False, f"erro: {e}"
            self.ui(self._shc_asked, ok, why)
        self.bg(run)

    def _shc_asked(self, ok, why):
        self._shc_asking = False
        self.play_msg.configure(text="")
        self.refresh_status()
        if ok:
            return self._launch(None)
        self._shc_unchecked = None if why == "shaders" else why
        if why == "shaders" and not self.heavy_busy() and not self._game_open():
            # T-1237 (#14186): falta preparar (API nova, port ou driver novo): prepara JA, com a janela, e abre o jogo no fim
            self._play_after_shc = True
            self._shc_failed = False
            return self.prep_all()
        if why == "shaders" or core.can_open_game(state=self._shc_state()):  # #18: so a conferencia falhou, o jogo abre
            return self.show_shc_notice()
        self._shc_cannot_open()

    def _shc_cannot_open(self):
        """O jogo nao abriria (identidade/motor/exe): o Preparar diz o que houve, sem 'Jogar mesmo assim'."""
        self.show_opts("Preparar")
        if not self.heavy_busy():
            self.prep_all()

    # ------------------------------------------------------------ a aba Preparar
    def _shc_prep_button(self, steps, running):
        """O 'Jogar mesmo assim' discreto ao lado do botao grande, quando so faltam os shaders. False = nao e o caso."""
        nxt = prep.next_step(steps)
        if nxt is None or nxt["id"] != "shaders" or self.__dict__.get("_shc_cannot"):
            self.prep_opt.pack_forget()
            return False
        self.prep_opt.configure(text=t("Jogar mesmo assim"), style="Ghost.TButton",
                                command=self.play_anyway if running else self.play_solo)
        self.prep_opt.pack(side="left", padx=(12, 0))
        return True

    def _center(self, w):
        w.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - w.winfo_reqwidth()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - w.winfo_reqheight()) // 3
        w.geometry(f"+{max(0, x)}+{max(0, y)}")
