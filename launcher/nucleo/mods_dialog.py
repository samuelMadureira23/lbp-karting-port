"""Janela de mods no tema do launcher; I/O demorado fica fora da thread do Tk."""
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import zipfile

from code_mods import CodeConsentRequired, CodeToolsRequired
from script_mods import ScriptConsentRequired, ScriptPowerConsentRequired
from pathlib import Path

from i18n import t
import modstudio_kit
import updater
from mods_manager import AlreadyInstalled, ModError
import prep
import ui_deck
import recursos

NOTICE = "Estamos trabalhando na criação e instalação de mods. Aguarde novidades!"
# T-936 (revisao T-933 L32): enquanto for True, o botao do Inicio diz 'Mods (em breve)' e abre so o aviso acima (a janela
# inteira, com a tabela e os botoes apagados, dava a entender que ja funcionava). Quando os mods abrirem, False.
# T-1005 (Dono 02/12): aberto para ligar o Gun Game (todo mod do Studio passa pelo Mod Manager).
# T-1018 (Studio v0.8, 02/12): todo mod do Mod Studio liga e desliga aqui; a juncao dos personagens extras e
# cenarios novos vai no kit (kit/juntar_mods, kit/montar_pacote.JUNTAR_MODS_KIT).
UNDER_CONSTRUCTION = False
# T-1018: a frase de cima da janela diz de onde vem o mod (o Studio tem o botao 'Instalar no jogo'; mod baixado entra
# pelos dois botoes daqui)
HELP = ("Ligue ou desligue cada mod. No Mod Studio, use 'Instalar no jogo' e o mod aparece aqui; um mod baixado entra "
        "por 'Instalar pasta' ou 'Instalar .zip'.")
# T-1169: sem o Studio publico (modstudio_kit.STUDIO_PUBLICO) a frase nao fala dele
HELP_SEM_STUDIO = "Ligue ou desligue cada mod. Um mod baixado entra por 'Instalar pasta' ou 'Instalar .zip'."


def studio_on():
    """The Mod Studio is offered: published by the port and switched on in the manifest (\"recursos\": \"studio\")."""
    return modstudio_kit.STUDIO_PUBLICO and recursos.ligado("studio")


def help_text():
    return HELP if studio_on() else HELP_SEM_STUDIO


class ModSwitch(tk.Canvas):
    """Chavinha por mod; desenhada no próprio Tk, com mouse, Tab e Espaço."""
    def __init__(self, parent, scale, command):
        super().__init__(parent, highlightthickness=0, bd=0, takefocus=True)
        self.S, self.command = scale, command
        self.on, self.enabled, self.selected = False, True, False
        self.bind("<Button-1>", lambda _e: self.invoke())
        self.bind("<space>", lambda _e: self.invoke())
        self.bind("<Return>", lambda _e: self.invoke())
        self.bind("<Configure>", lambda _e: self.draw())
        self.bind("<FocusIn>", lambda _e: self.draw())
        self.bind("<FocusOut>", lambda _e: self.draw())

    def invoke(self):
        if self.enabled:
            self.focus_set()
            self.command()

    def update_state(self, on, enabled, selected):
        self.on, self.enabled, self.selected = on, enabled, selected
        self.configure(cursor="hand2" if enabled else "arrow", takefocus=enabled)
        self.draw()

    def draw(self):
        self.delete("all")
        bg = "#254d86" if self.selected else "#05143a"
        self.configure(bg=bg)
        x, h, w = self.S(9), self.S(20), self.S(40)
        y = max(self.S(3), (self.winfo_height() - h) // 2)
        color = ("#278457" if self.on else "#4d565e") if self.enabled else "#354552"
        self.create_oval(x, y, x + h, y + h, fill=color, outline=color)
        self.create_rectangle(x + h // 2, y, x + w - h // 2, y + h, fill=color, outline=color)
        self.create_oval(x + w - h, y, x + w, y + h, fill=color, outline=color)
        cx = x + w - h // 2 if self.on else x + h // 2
        radius = self.S(7)
        thumb = "#f2f6f4" if self.enabled else "#82929d"
        self.create_oval(cx - radius, y + h // 2 - radius, cx + radius, y + h // 2 + radius,
                         fill=thumb, outline=thumb)
        self.create_text(x + w + self.S(9), y + h // 2, anchor="w", text=t("Ligado") if self.on else t("Desligado"),
                         fill="#ffffff" if self.enabled else "#82929d", font=ui_deck.ui_font(10, root=self))
        if self.focus_get() == self:
            self.create_rectangle(1, 1, max(2, self.winfo_width() - 2), max(2, self.winfo_height() - 2),
                                  outline=ui_deck.FOCUS_COLOR, width=2)


class ModsDialog(tk.Toplevel):
    def __init__(self, parent, manager, scale=lambda n: n):
        super().__init__(parent)
        self.manager, self.S = manager, scale
        self.busy = False
        self.was_running = False
        self.results = queue.Queue()
        self.rows = {}
        self.switches = {}
        self.title(t("Mods"))
        self.configure(bg=parent.BG)
        self.transient(parent)
        self.resizable(True, True)
        ui_deck.install_keyboard_nav(self)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.close())
        box = ttk.Frame(self, padding=scale(20))
        box.pack(fill="both", expand=True)
        ttk.Label(box, text=t("Mods"), foreground=parent.GOLD, font=ui_deck.ui_font(20, "black", root=self)).pack(anchor="w")
        wrap_labels = []
        notice_lbl = ttk.Label(box, text=t(NOTICE if UNDER_CONSTRUCTION else help_text()), style="Muted.TLabel",
                               wraplength=scale(730))
        notice_lbl.pack(anchor="w", pady=(4, 12))
        wrap_labels.append(notice_lbl)
        bar = ttk.Frame(box)
        bar.pack(fill="x", pady=(0, 8))
        self.install_folder = ttk.Button(bar, text=t("Instalar pasta..."), command=self.choose_folder)
        self.install_zip = ttk.Button(bar, text=t("Instalar .zip..."), command=self.choose_zip)
        self.install_folder.pack(side="left")
        self.install_zip.pack(side="left", padx=6)
        self.studio_button = ttk.Button(bar, text=t("Abrir Mod Studio"), command=self.open_studio)   # T-1021
        if studio_on():                                                     # T-1169: v0.7.6 sem o Studio
            self.studio_button.pack(side="left", padx=(12, 0))
        self._studio_th = None
        self.refresh_button = ttk.Button(bar, text=t("Atualizar lista"), command=self.refresh)
        self.refresh_button.pack(side="right")
        muted = parent.__dict__.get("MUTED") or getattr(type(parent), "MUTED", "#9db3d6")
        self.wine_hint = ui_deck.make_wine_hint_label(box, parent.BG, muted, wraplength=scale(730))
        if self.wine_hint is not None:
            self.wine_hint.pack(anchor="w", fill="x", pady=(0, 8))
            wrap_labels.append(self.wine_hint)
        prio_lbl = ttk.Label(box, text=t("Prioridade: o primeiro mod ligado ganha quando há arquivos repetidos."),
                             style="Muted.TLabel", wraplength=scale(730))
        prio_lbl.pack(anchor="w", pady=(0, 8))
        wrap_labels.append(prio_lbl)
        table = ttk.Frame(box)
        table.pack(fill="both", expand=True)
        style = ttk.Style(self)
        style.configure("Mods.Treeview", background=parent.BG, fieldbackground=parent.BG, foreground=parent.FG,
                        rowheight=scale(32), font=ui_deck.ui_font(10, root=self), borderwidth=0)
        style.configure("Mods.Treeview.Heading", background=parent.CHIP_BG, foreground=parent.FG,
                        font=ui_deck.ui_font(10, "semibold", root=self))
        style.map("Mods.Treeview", background=[("selected", "#254d86")], foreground=[("selected", "white")])
        self.tree = ttk.Treeview(table, columns=("on", "name", "folder"), show="headings", selectmode="browse",
                                 style="Mods.Treeview", height=6)
        for col, label, width in (("on", "Estado", 160), ("name", "Nome", 265), ("folder", "Pasta", 190)):
            self.tree.heading(col, text=t(label))
            self.tree.column(col, width=scale(width), minwidth=scale(65), stretch=col != "on")
        self.tree.pack(side="left", fill="both", expand=True)
        self.scroll = ttk.Scrollbar(table, orient="vertical", command=self.scroll_tree)
        self.scroll.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=self.scrolled)
        self.tree.bind("<Configure>", lambda _e: self.after_idle(self.position_switches))
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.controls())
        self.tree.bind("<space>", lambda _e: self.toggle())
        self.tree.bind("<Return>", lambda _e: (self.toggle(), "break")[1])
        self.empty = ttk.Label(table, text=t("Nenhum mod instalado"), style="Muted.TLabel")
        actions = ttk.Frame(box)
        actions.pack(fill="x", pady=(12, 8))
        self.up = ttk.Button(actions, text=t("Subir"), command=lambda: self.move(-1))
        self.down = ttk.Button(actions, text=t("Descer"), command=lambda: self.move(1))
        self.remove_button = ttk.Button(actions, text=t("Remover..."), command=self.remove)
        for button in (self.up, self.down):
            button.pack(side="left", padx=(0, 6))
        self.original_button = ttk.Button(actions, text=t("Desligar todos (jogo original)"), command=self.disable_all)
        self.original_button.pack(side="left", padx=(6, 0))
        self.remove_button.pack(side="right")
        self.status = ttk.Label(box, text="", wraplength=scale(730), justify="left", style="Muted.TLabel")
        self.status.pack(fill="x", pady=(4, 6))
        wrap_labels.append(self.status)
        box.bind("<Configure>", lambda e: [lb.configure(wraplength=max(scale(260), e.width - scale(48))) for lb in wrap_labels])
        self.build_bar = ttk.Progressbar(box, mode="determinate")
        ttk.Button(box, text=t("Fechar"), command=self.close).pack(anchor="e")
        self.refresh()
        self.timer = self.after(600, self.poll_running)
        ui_deck.fit_dialog(self, parent, req_w=scale(800), req_h=scale(550), min_w=600, min_h=420, scale=scale)
        self.after_idle(lambda: self.winfo_exists() and (self.tree if self.rows else self.install_folder).focus_set())

    def selected(self):
        ids = self.tree.selection()
        return self.rows.get(ids[0]) if ids else None

    def scroll_tree(self, *args):
        self.tree.yview(*args)
        self.position_switches()

    def scrolled(self, first, last):
        self.scroll.set(first, last)
        self.after_idle(self.position_switches)

    def position_switches(self):
        for iid, switch in self.switches.items():
            bbox = self.tree.bbox(iid, "on")
            if bbox:
                x, y, width, height = bbox
                switch.place(x=x + 1, y=y + 1, width=width - 2, height=height - 2)
            else:
                switch.place_forget()

    def toggle_row(self, iid):
        self.tree.selection_set(iid)
        self.toggle()

    def refresh(self, selected=None):
        if self.busy:
            return
        selected = selected or (self.selected() or {}).get("id")
        for switch in self.switches.values():
            switch.destroy()
        self.switches = {}
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        try:
            rows = self.manager.list() if self.manager else []
            for i, row in enumerate(rows):
                iid = str(i)
                title = row["name"]
                if row["generated"]:
                    title += " · " + t("Automático")
                if row.get("codigo"):
                    title += " · " + t("Contém código")
                elif row.get("poder_total"):
                    title += " · " + t("Script com poder total")
                elif row.get("script"):
                    title += " · " + t("Script (só dentro do jogo)")
                state = "● " + t("Ligado") if row["enabled"] else "○ " + t("Desligado")
                self.tree.insert("", "end", iid=iid, values=(state, title, row["id"]))
                self.rows[iid] = row
                self.switches[iid] = ModSwitch(self.tree, self.S, lambda iid=iid: self.toggle_row(iid))
                if row["id"] == selected:
                    self.tree.selection_set(iid)
                    self.tree.see(iid)
            if rows:
                self.empty.place_forget()
            else:
                self.empty.place(relx=0.5, rely=0.5, anchor="center")
        except (OSError, ValueError) as error:
            self.status.configure(text=str(error))
        self.controls()
        self.after_idle(self.position_switches)

    def controls(self):
        running = bool(self.manager and self.manager.running())
        available = bool(self.manager and not self.busy and not running)
        row = self.selected()
        manual = bool(available and row and not row["generated"])
        for widget in (self.install_folder, self.install_zip):
            widget.configure(state="normal" if available else "disabled")
        self.remove_button.configure(state="normal" if manual else "disabled")
        for iid, switch in self.switches.items():
            item = self.rows[iid]
            switch.update_state(item["enabled"], available and not item["generated"], iid in self.tree.selection())
        self.original_button.configure(state="normal" if available and any(r["enabled"] for r in self.rows.values()) else "disabled")
        enabled = [r["id"] for r in self.rows.values() if r["enabled"] and not r["generated"]]
        idx = enabled.index(row["id"]) if row and row["id"] in enabled else -1
        self.up.configure(state="normal" if manual and idx > 0 else "disabled")
        self.down.configure(state="normal" if manual and 0 <= idx < len(enabled) - 1 else "disabled")
        self.refresh_button.configure(state="disabled" if self.busy else "normal")
        if not self.manager:
            self.status.configure(text=t("Prepare o jogo para instalar mods."))
        elif running and not self.busy:
            self.status.configure(text=t("Feche o jogo antes de alterar os mods."))
        elif row and row["generated"] and not self.busy:
            self.status.configure(text=t("Este mod é gerado automaticamente ao juntar os personagens extras e os cenários novos."))
        elif self.was_running and not running and not self.busy:
            self.status.configure(text="")
        self.was_running = running

    def poll_running(self):
        self.controls()
        self.timer = self.after(600, self.poll_running)

    def toggle(self):
        row = self.selected()
        if row and not row["generated"]:
            name = row["id"]
            self.toggle_with_consent(name, ())

    def toggle_with_consent(self, name, approved):
        self.run(lambda: self.manager.toggle(name, approved=approved),
                 authorize=lambda token: self.toggle_with_consent(name, (*approved, token)))

    def move(self, direction):
        row = self.selected()
        if row and not row["generated"]:
            self.run(lambda: self.manager.move(row["id"], direction))

    def disable_all(self):
        self.run(self.manager.disable_all)

    def remove(self):
        row = self.selected()
        if self.busy or not row or row["generated"]:
            return
        if self.master.confirm(t("Remover mod"), t("Enviar '{nome}' para a Lixeira?").format(nome=row["name"]),
                               t("Enviar para a Lixeira"), t("Cancelar")):
            self.run(lambda: self.manager.remove(row["id"]))

    def studio_root(self):
        return Path(getattr(self.manager, "root", None) or modstudio_kit.core.ROOT)

    def open_studio(self):
        """T-1021: abre o Mod Studio do kit. Na 1a vez (ou se o launcher se atualizou e o Studio ficou para tras) baixa o
        anexo desta versao antes, numa thread; o diálogo continua respondendo."""
        if self._studio_th is not None and self._studio_th.is_alive():
            return
        root = self.studio_root()
        try:
            repo = modstudio_kit.studio_repository(root)
        except ValueError:
            repo = ""
        dev = (root / ".git").exists()
        if repo:                                          # T-1192: release propria do Studio
            where = modstudio_kit.locate(root)
            if where:                                     # ja instalado (a atualizacao vem na abertura do launcher)
                self.launch_studio(root, where)
                return
            self.download_studio(root)
            return
        want = modstudio_kit.pinned_sha(root)
        if modstudio_kit.present(root) and (not want or modstudio_kit.up_to_date(root, want) or dev):
            self.launch_studio(root)
            return
        if not modstudio_kit.present(root) and (dev or not want):
            # T-1133: fora da pasta do kit (Studio instalado a parte, ou o codigo-fonte numa pasta de desenvolvimento)
            where = modstudio_kit.locate(root)
            if where:
                self.launch_studio(root, where)
                return
            if not want:
                self.not_found(root)
                return
        self.status.configure(text=t("Baixando o Mod Studio (só desta vez)..."))
        self.studio_button.state(["disabled"])
        box = {}

        def work():
            try:
                box["ok"] = modstudio_kit.fetch(root, force=True)
            except Exception as error:                  # o diálogo mostra; nada derruba o launcher
                box["error"] = error

        self._studio_th = threading.Thread(target=work, daemon=True, name="modstudio-baixar")
        self._studio_th.start()
        self.after(300, self.wait_studio, box, root)

    def download_studio(self, root):
        """T-1192: 1o clique: baixa e instala a release do Studio que serve para este port, com a porcentagem."""
        self.status.configure(text=t("Baixando o Mod Studio (só desta vez)..."))
        self.studio_button.state(["disabled"])
        box = {}

        def progress(done, total):
            box["pct"] = int(done * 100 / total) if total else None

        def work():
            try:
                box["ok"] = modstudio_kit.fetch(root, force=True, progress=progress)
            except Exception as error:                  # o diálogo mostra; nada derruba o launcher
                box["error"] = error

        self._studio_th = threading.Thread(target=work, daemon=True, name="modstudio-baixar")
        self._studio_th.start()
        self.after(300, self.wait_studio, box, root)

    def wait_studio(self, box, root):
        if not self.winfo_exists():
            return
        if self._studio_th is not None and self._studio_th.is_alive():
            if box.get("pct") is not None:
                self.status.configure(text=t("Baixando o Mod Studio (só desta vez)...") + f" {box['pct']}%")
            self.after(300, self.wait_studio, box, root)
            return
        self.studio_button.state(["!disabled"])
        error = box.get("error")
        if error is None:
            self.launch_studio(root)
        elif isinstance(error, modstudio_kit.StudioOpen):
            self.status.configure(text=t("Feche o Mod Studio e tente de novo."))
        elif isinstance(error, modstudio_kit.NoCompatibleStudio):
            self.status.configure(text=t("Ainda não há um Mod Studio para esta versão do port. Atualize o port em "
                                         "'Procurar atualizações' e tente de novo."))
            self._log_studio_error(error)
        else:
            reason = (t("a release desta versão não tem o Mod Studio") if getattr(error, "code", None) == 404
                      else t(updater.explain(error)))
            self.status.configure(text=t("Não deu para baixar o Mod Studio: {motivo}").format(motivo=reason))
            self._log_studio_error(error)

    def _log_studio_error(self, error):
        log = getattr(self.master, "log", None)          # o detalhe técnico vai para o registro, a frase simples fica aqui
        if callable(log):
            log(f"Mod Studio: {type(error).__name__}: {error}")

    def not_found(self, root):
        """T-1133: diz onde procurou (antes: 'esta versao nao traz o Mod Studio', mesmo com ele instalado em outro lugar)."""
        self.status.configure(text=t("Não achei o Mod Studio neste computador. Ele vem com as versões do launcher que trazem "
                                     "o Studio: use 'Procurar atualizações'."))
        log = getattr(self.master, "log", None)            # as pastas vao para o log (na janela, 3 linhas empurravam o Fechar)
        if callable(log):
            log("Mod Studio: " + "; ".join(modstudio_kit.searched(root)))

    def launch_studio(self, root, where=None):
        try:
            modstudio_kit.launch(root, where=where)
        except OSError as error:
            if not modstudio_kit.locate(root):
                self.not_found(root)
            else:
                self.status.configure(text=f"{type(error).__name__}: {error}")
            return
        self.status.configure(text=t("Mod Studio aberto. Use 'Instalar no jogo' lá e o mod aparece nesta lista."))

    def choose_folder(self):
        source = filedialog.askdirectory(parent=self, title=ui_deck.picker_title(t("Escolha a pasta do mod")))
        if source:
            self.install(source)

    def choose_zip(self):
        source = filedialog.askopenfilename(parent=self, title=ui_deck.picker_title(t("Escolha o arquivo .zip do mod")),
                                           filetypes=[("ZIP", "*.zip")])
        if source:
            self.install(source)

    def install(self, source, replace=False, approved=()):
        self.run(lambda: self.manager.install(source, replace, approved=approved), source=source,
                 authorize=lambda token: self.install(source, replace, approved=(*approved, token)))

    def show_build_progress(self, stage, files, remaining):
        bar = self.build_bar
        if not bar.winfo_manager():
            bar.pack(fill="x", before=self.status)
        if stage == "finish" or files:
            done, total = files or (1, 1)
            bar.stop()
            bar.configure(mode="determinate", maximum=total, value=done)
        elif str(bar["mode"]) != "indeterminate":
            bar.configure(mode="indeterminate", maximum=100, value=0)
            bar.start()

        if files:
            done, total = files
            text = t("Compilando o jogo com o mod: {feito}/{total}").format(feito=done, total=total)
            if remaining is not None:
                text += " · " + prep.minutes(remaining)
        else:
            text = {"sources": t("Montando os arquivos do mod..."),
                    "build": t("Compilando o jogo com o mod..."),
                    "finish": t("Ativando o mod...")}[stage]
        self.status.configure(text=text)

    def run(self, action, source=None, authorize=None):
        if self.busy or not self.manager:
            return
        try:
            self.manager.writable()
        except (ModError, OSError) as error:
            self.status.configure(text=str(error))
            return
        selected = (self.selected() or {}).get("id")
        self.busy = True
        self.status.configure(text=t("Instalando mod...") if source else t("Atualizando mods..."))
        self.controls()
        updates = queue.SimpleQueue()

        def work():
            self.manager.code_progress = lambda *update: updates.put(update)
            try:
                result = (action(), None)
            except Exception as error:
                result = (None, error)
            finally:
                self.manager.code_progress = None
            self.results.put(result)

        def poll():
            update = None
            while not updates.empty():
                update = updates.get_nowait()
            if update is not None:
                self.show_build_progress(*update)
            try:
                warning, error = self.results.get_nowait()
            except queue.Empty:
                self.after(50, poll)
                return
            self.busy = False
            self.build_bar.stop()
            self.build_bar.configure(mode="determinate", value=0)
            self.build_bar.pack_forget()
            self.refresh(selected)
            if isinstance(error, CodeToolsRequired):
                if self.master.confirm(t("Preparar"), str(error), t("Preparar"), t("Cancelar")):
                    self.close()
                    self.master.show_code_prerequisites()
            elif isinstance(error, ScriptPowerConsentRequired) and authorize:   # T-1196: aviso forte, foco no Cancelar
                if self.master.confirm(t("Script com poder total"),
                                       t("'{nome}' mexe na memória e nas funções do jogo. Ele não acessa seus arquivos nem a internet, mas pode travar o jogo ou estragar o save. Instale apenas mods de uma fonte confiável.").format(nome=error.name),
                                       t("Instalar"), t("Cancelar"), perigo=True):
                    authorize(error.digest)
                else:
                    self.status.configure(text=t("Instalação cancelada."))
            elif isinstance(error, ScriptConsentRequired) and authorize:
                if self.master.confirm(t("Script (só dentro do jogo)"),
                                       t("'{nome}': este mod muda as regras do jogo. Ele não acessa seus arquivos nem a internet.").format(nome=error.name),
                                       t("Instalar"), t("Cancelar")):
                    authorize(error.digest)
                else:
                    self.status.configure(text=t("Instalação cancelada."))
            elif isinstance(error, CodeConsentRequired) and authorize:
                if self.master.confirm(t("Contém código"),
                                       t("'{nome}' roda código no seu computador. Autorize apenas mods de uma fonte confiável.").format(nome=error.name),
                                       t("Autorizar"), t("Cancelar"), perigo=True):   # T-1127: foco no Cancelar
                    authorize(error.digest)
                else:
                    self.status.configure(text=t("Instalação cancelada."))
            elif isinstance(error, AlreadyInstalled):
                if self.master.confirm(t("Substituir mod"),
                                       t("'{nome}' já está instalado. Enviar a cópia anterior para a Lixeira e instalar esta?").format(nome=error.name),
                                       t("Substituir"), t("Cancelar")):
                    self.install(source, replace=True)
                else:
                    self.status.configure(text=t("Instalação cancelada."))
            elif error:
                text = t("O arquivo .zip está danificado ou não é compatível.") if isinstance(error, zipfile.BadZipFile) else str(error)
                self.status.configure(text=text)
                messagebox.showerror(t("Mods"), text, parent=self)
            else:
                self.status.configure(text=warning or t("Mods atualizados."))

        threading.Thread(target=work, daemon=True).start()
        self.after(50, poll)

    def close(self):
        if not self.busy:
            self.after_cancel(self.timer)
            self.destroy()
