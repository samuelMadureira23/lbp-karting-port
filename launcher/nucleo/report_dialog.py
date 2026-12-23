"""T-966 (v0.7): a janela do Relatar problema, em três telas: 1) o que aconteceu (formulário curto); 2) conferir e desmarcar
item por item; 3) o arquivo pronto na Área de Trabalho e o botão do GitHub. Nada sai do PC: o launcher grava o .zip e abre
a página; quem confere, anexa e envia é a pessoa. O .zip só é gravado quando ela clica em Criar o arquivo."""
import subprocess
import tkinter as tk
from tkinter import messagebox, ttk

import diag
import report_form
import ui_deck
from i18n import t

VIEW_MAX = 300_000               # caracteres mostrados de um log (metade do começo, metade do fim); no arquivo vai inteiro


def view_text(text, note):
    if len(text) <= VIEW_MAX:
        return text
    half = VIEW_MAX // 2
    return note + "\n\n" + text[:half] + "\n\n[...]\n\n" + text[-half:]


def size_text(n):
    return f"{max(1, n // 1024)} KB" if n < 1 << 20 else f"{n / (1 << 20):.1f} MB"


class ReportDialog(tk.Toplevel):
    def __init__(self, app, S, problem="", tipo=None, collect=None):
        super().__init__(app)
        self.app, self.S, self.problem = app, S, problem or ""
        self.report, self.failed, self.off = None, None, set()
        self.answers, self.boxes = {}, {}
        self.kind = tk.StringVar(master=self, value=tipo or "")
        self.story = ""
        self.title(t("Relatar problema"))
        self.configure(bg=app.BG)
        self.transient(app)
        self.resizable(True, True)
        self.body = None
        self._page_name = "form"
        ui_deck.install_keyboard_nav(self)
        self.bind("<Escape>", self._on_escape)
        self.page_form()
        self.lift()
        state = dict(app.st)                                # copiado aqui: a tela pode mudar o app.st durante a coleta
        collect = collect or (lambda: diag.collect(state=state, problem=self.problem))

        def run():                                          # o Defender leva alguns segundos: junta enquanto a pessoa responde
            try:
                rep, err = collect(), None
            except Exception as e:
                rep, err = None, f"{type(e).__name__}: {e}"
            app.ui(self._collected, rep, err)
        app.bg(run)

    # ------------------------------------------------------------ peças
    def _alive(self):
        try:
            return bool(self.winfo_exists())
        except tk.TclError:
            return False

    def _on_escape(self, _e=None):
        if getattr(self, "_page_name", "form") == "review":
            self._back()
        else:
            self.destroy()
        return "break"

    def _place(self, req_w=None, req_h=None):
        """No meio do launcher, cabendo na área útil (inclusive 1280x800) e redimensionável."""
        ui_deck.fit_dialog(self, self.app, req_w=req_w, req_h=req_h, min_w=580, min_h=400, scale=self.S)

    def _page(self, title, sub=None):
        if self.body is not None:
            self.body.destroy()
        S, a = self.S, self.app
        self.body = tk.Frame(self, bg=a.BG)
        self.body.pack(fill="both", expand=True, padx=S(22), pady=(S(16), S(16)))
        tk.Label(self.body, text=title, font=ui_deck.ui_font(16, "black", root=self), bg=a.BG, fg=a.GOLD).pack(anchor="w")
        if sub:
            sub_lbl = tk.Label(self.body, text=sub, justify="left", wraplength=S(660), font=ui_deck.ui_font(10, root=self),
                               bg=a.BG, fg=a.MUTED, anchor="w")
            sub_lbl.pack(fill="x", anchor="w", pady=(S(2), S(8)))
            self.body.bind("<Configure>", lambda e, lb=sub_lbl: lb.configure(wraplength=max(S(240), e.width - S(8))), add="+")
        return self.body

    def _row(self):
        r = tk.Frame(self.body, bg=self.app.BG)
        r.pack(side="bottom", fill="x", pady=(self.S(12), 0))
        return r

    # ------------------------------------------------------------ 1) formulário
    def page_form(self):
        S, a = self.S, self.app
        self._page_name = "form"
        outer = self._page(t("Que problema você teve?"),
                           t("Escolha o que mais parece. Responda só o que souber: tudo é opcional."))
        row = self._row()
        ttk.Button(row, text=t("Continuar"), style="Gold.TButton", command=self.go_review).pack(side="right")
        ttk.Button(row, text=t("Fechar"), command=self.destroy).pack(side="right", padx=S(8))
        f = ui_deck.ScrollBox(outer, a.BG, scale=S)
        f.pack(fill="both", expand=True)
        if self.problem:
            tk.Label(f, text="⚠ " + self.problem, justify="left", wraplength=S(640), font=ui_deck.ui_font(10, root=self),
                     bg=a.BG2, fg=a.FG, padx=S(10), pady=S(6), anchor="w").pack(fill="x", pady=(0, S(8)))
        grid = tk.Frame(f, bg=a.BG)
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)
        first_rb = None
        for n, (tid, label, _qs) in enumerate(report_form.TYPES):
            rb = tk.Radiobutton(grid, text=t(label), value=tid, variable=self.kind, tristatevalue="-",   # vazio = nenhuma marcada
                                command=self._draw_questions, bg=a.BG, fg=a.FG,
                                selectcolor=a.BG2, activebackground=a.BG, activeforeground=a.GOLD_HI,
                                font=ui_deck.ui_font(11, root=self), anchor="w")
            ui_deck.focus_style(rb, a.BG)
            rb.grid(row=n // 2, column=n % 2, sticky="w", padx=(0, S(24)), pady=S(1))
            if first_rb is None:
                first_rb = rb
        self.q_frame = tk.Frame(f, bg=a.BG)
        self.q_frame.pack(fill="x", pady=(S(8), S(6)))
        self.q_frame.columnconfigure(1, weight=1)
        tk.Label(f, text=t("Conte com suas palavras (personagem, cenário, o que você fez antes):"), bg=a.BG, fg=a.FG,
                 font=ui_deck.ui_font(10, root=self), wraplength=S(660), justify="left").pack(anchor="w")
        self.text = tk.Text(f, height=4, width=10, wrap="word", bg=a.BG2, fg=a.FG, insertbackground=a.FG, relief="flat",
                            font=ui_deck.ui_font(10, root=self), padx=S(8), pady=S(6), highlightthickness=1,
                            highlightbackground=a.LINE, highlightcolor=ui_deck.FOCUS_COLOR)
        self.text.pack(fill="x", pady=(S(4), 0))
        self.text.insert("1.0", self.story)
        tk.Label(f, text=t("Nada é enviado sozinho. Na próxima tela você vê tudo e tira o que não quiser mandar."), bg=a.BG,
                 fg=a.GOLD_HI, font=ui_deck.ui_font(10, "semibold", root=self), wraplength=S(660),
                 justify="left").pack(anchor="w", pady=(S(10), 0))
        self._draw_questions()
        self._place(req_w=S(760), req_h=S(580))
        if first_rb is not None:
            self.after_idle(lambda rb=first_rb: rb.winfo_exists() and rb.focus_set())

    def _keep_answers(self):
        for (tid, qid), (box, opts) in self.boxes.items():
            try:
                n = box.current()
            except tk.TclError:
                continue
            self.answers.setdefault(tid, {})[qid] = opts[n - 1] if n > 0 else None

    def _draw_questions(self):
        S, a = self.S, self.app
        self._keep_answers()
        for w in self.q_frame.winfo_children():
            w.destroy()
        self.boxes = {}
        tid = self.kind.get()
        for n, (qid, q, opts) in enumerate(report_form.BY_ID.get(tid, ("", ()))[1]):
            tk.Label(self.q_frame, text=t(q), bg=a.BG, fg=a.FG, font=ui_deck.ui_font(10, root=self), anchor="w").grid(
                row=n, column=0, sticky="w", padx=(0, S(12)), pady=S(4))
            b = ttk.Combobox(self.q_frame, state="readonly", width=36, values=[t("(sem resposta)")] + [t(o) for o in opts])
            old = self.answers.get(tid, {}).get(qid)
            b.current(opts.index(old) + 1 if old in opts else 0)
            b.grid(row=n, column=1, sticky="we", pady=S(4))
            self.boxes[(tid, qid)] = (b, opts)

    def story_lines(self):
        tid = self.kind.get()
        return report_form.report_lines(tid, self.answers.get(tid, {}), self.story)

    # ------------------------------------------------------------ 2) conferir
    def go_review(self):
        self._keep_answers()
        self.story = self.text.get("1.0", "end-1c")
        self.boxes = {}
        self.page_review()

    def _collected(self, rep, err):
        if not self._alive():
            return
        self.report, self.failed = rep, err
        self.off |= {i.id for i in rep.items if i.optin} if rep is not None else set()
        if getattr(self, "waiting", False):
            self.page_review()

    def page_review(self):
        S, a = self.S, self.app
        self._page_name = "review"
        self.waiting = self.report is None and self.failed is None
        if self.failed is not None:
            messagebox.showerror(t("Relatar problema"), t("Não consegui montar o pacote: {motivo}").format(motivo=self.failed),
                                 parent=self)
            self.destroy()
            return
        f = self._page(t("Confira antes de criar o arquivo"),
                       t("Clique num item para ler o que vai nele. Desmarque o que não quiser mandar.") + " "
                       + t("A sua descrição vai sempre: para mudar, clique em Voltar.") + " "
                       + t("Os textos do relatório ficam em inglês, para qualquer pessoa do projeto entender."))
        row = self._row()
        self.make_btn = ttk.Button(row, text=t("Criar o arquivo"), style="Gold.TButton", command=self.make)
        self.make_btn.pack(side="right")
        ttk.Button(row, text=t("Fechar"), command=self.destroy).pack(side="right", padx=S(8))
        ttk.Button(row, text=t("Voltar"), command=self._back).pack(side="left")
        box = tk.Frame(f, bg=a.BG)
        box.pack(fill="both", expand=True)
        if self.waiting:
            self.make_btn.configure(state="disabled")
            tk.Label(box, text=t("Juntando as informações do seu PC..."), bg=a.BG, fg=a.GOLD_HI,
                     font=ui_deck.ui_font(12, "semibold", root=self)).pack(expand=True)
            self._place(req_w=S(920), req_h=S(580))
            return
        self.report.set_story(self.story_lines())
        # a lista rola: um PC com todos os logs tem ~16 itens
        left = tk.Frame(box, bg=a.BG, width=S(310))
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        cv = tk.Canvas(left, bg=a.BG, highlightthickness=0)
        sb = ttk.Scrollbar(left, orient="vertical", command=cv.yview)

        def left_sb(lo, hi):
            sb.set(lo, hi)
            if float(lo) <= 0.0 and float(hi) >= 1.0:
                sb.pack_forget()
            elif not sb.winfo_manager():
                sb.pack(side="right", fill="y", before=cv)

        cv.configure(yscrollcommand=left_sb)
        inner = tk.Frame(cv, bg=a.BG)
        cv.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: cv.configure(scrollregion=cv.bbox("all")))
        right = tk.Frame(box, bg=a.BG)
        right.pack(side="left", fill="both", expand=True, padx=(S(10), 0))
        vsb = ttk.Scrollbar(right, orient="vertical")

        def moved(lo, hi):                                  # texto que cabe inteiro desliga a barra, e desligada ela fica branca
            vsb.set(lo, hi)
            vsb.state(["!disabled"])
        self.view = tk.Text(right, wrap="word", bg=a.BG2, fg=a.FG, relief="flat", font=ui_deck.mono_font(10, root=self),
                            padx=S(8), pady=S(6), state="disabled", yscrollcommand=moved, highlightthickness=1,
                            highlightbackground=a.LINE, highlightcolor=ui_deck.FOCUS_COLOR, width=10)
        vsb.configure(command=self.view.yview)
        vsb.pack(side="right", fill="y")
        self.view.pack(side="left", fill="both", expand=True)
        self.checks, self.item_labels = {}, {}
        ordered_labels = []
        for it in self.report.items:
            r = tk.Frame(inner, bg=a.BG)
            r.pack(fill="x", anchor="w")
            v = tk.BooleanVar(master=self, value=it.fixed or it.id not in self.off)
            cb = tk.Checkbutton(r, variable=v, bg=a.BG, fg=a.FG, selectcolor=a.BG2, activebackground=a.BG,
                                state="disabled" if it.fixed else "normal",
                                command=lambda i=it: self._toggled(i))
            ui_deck.focus_style(cb, a.BG, thickness=1)
            cb.pack(side="left")
            lb = tk.Label(r, text=f"{it.title(t)}  ({size_text(it.size)})", bg=a.BG, fg=a.FG,
                          font=ui_deck.ui_font(10, root=self), cursor="hand2", anchor="w", pady=S(3), takefocus=True)
            ui_deck.focus_style(lb, a.BG, thickness=1)
            lb.pack(side="left", fill="x", expand=True)
            lb.bind("<Button-1>", lambda _e, i=it, w=lb: (w.focus_set(), self.show_item(i)))
            lb.bind("<FocusIn>", lambda _e, i=it: self.show_item(i))

            def toggle_from_label(_e, i=it, var=v):
                if not i.fixed:
                    var.set(not var.get())
                    self._toggled(i)
                return "break"

            lb.bind("<Return>", toggle_from_label)
            lb.bind("<space>", toggle_from_label)
            ordered_labels.append(lb)
            self.checks[it.id], self.item_labels[it.id] = v, lb
        for idx, lb in enumerate(ordered_labels):
            lb.bind("<Up>", lambda _e, j=(idx - 1) % len(ordered_labels): (ordered_labels[j].focus_set(), "break")[1])
            lb.bind("<Down>", lambda _e, j=(idx + 1) % len(ordered_labels): (ordered_labels[j].focus_set(), "break")[1])
        wheel = lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, "units") if inner.winfo_reqheight() > cv.winfo_height() else None
        for w in [cv, inner] + [c for r in inner.winfo_children() for c in [r] + r.winfo_children()]:
            w.bind("<MouseWheel>", wheel)
        cv.pack(side="left", fill="both", expand=True)
        self._place(req_w=S(960), req_h=S(600))
        self.show_item(self.report.items[0])
        if ordered_labels:
            self.after_idle(lambda w=ordered_labels[0]: w.winfo_exists() and w.focus_set())

    def _toggled(self, it):
        (self.off.discard if self.checks[it.id].get() else self.off.add)(it.id)
        self.show_item(it)

    def show_item(self, it):
        a = self.app
        for iid, lb in self.item_labels.items():
            color = a.GOLD_HI if iid == it.id else (a.OFF_C if iid in self.off else a.FG)
            lb.configure(fg=color)
        self.view.configure(state="normal")
        self.view.delete("1.0", "end")
        if it.data is not None:
            self._show_picture(it)
        else:
            self.view.insert("1.0", view_text(it.text, t("(texto longo: aqui aparecem o começo e o fim; no arquivo vai inteiro)")))
        self.view.configure(state="disabled")

    def _show_picture(self, it):
        """A foto inteira, do tamanho da janela. Se não dá para mostrar, não dá para mandar."""
        self.view.insert("1.0", t("Esta é a foto que você pediu no menu F3. Ela só vai se você marcar o item.") + " "
                         + t("No online, o apelido dos jogadores pode aparecer nela.") + "\n\n")
        try:
            img = tk.PhotoImage(master=self, data=it.data)
            self.update_idletasks()
            room = max(self.S(200), self.view.winfo_width() - self.S(30))
            n = max(1, -(-img.width() // room))
            self.pic = img.subsample(n, n) if n > 1 else img
            self.view.image_create("end", image=self.pic)
        except tk.TclError:
            self.off.add(it.id)
            self.checks[it.id].set(False)
            self.item_labels[it.id].configure(fg=self.app.OFF_C)
            self.view.insert("end", t("Não consegui mostrar a foto, então ela não vai."))

    def _back(self):
        self.waiting = False
        self.page_form()

    def picked(self):
        return {i.id for i in self.report.items if i.fixed or i.id not in self.off}

    def make(self):
        ids = self.picked()
        try:
            zp, summ = diag.write_bundle(self.report, ids)
        except Exception as e:                              # Área de Trabalho sem permissão/cheia: a pessoa continua na tela
            messagebox.showerror(t("Relatar problema"),
                                 t("Não consegui montar o pacote: {motivo}").format(motivo=f"{type(e).__name__}: {e}"), parent=self)
            return
        self.page_done(zp, summ)

    # ------------------------------------------------------------ 3) pronto
    def issue(self, summ):
        import updater
        rep = self.report
        story = rep.anon("\n".join(self.story_lines()))
        erro = next((i.text for i in rep.items if i.id == "erro" and i.id not in self.off), "")
        version = updater.installed_version() if "versao" in self.picked() else ""
        title = report_form.issue_title(self.kind.get(), self.story, erro, rep.anon)
        return dict(summ=summ, problem="\n\n".join(x for x in (erro, story) if x), version=version,
                    title=(f"[v{version}] " if version else "") + title)

    def page_done(self, zp, summ):
        S, a = self.S, self.app
        self._page_name = "done"
        outer = self._page(t("Pacote de diagnóstico pronto"))
        row = self._row()
        f = ui_deck.ScrollBox(outer, a.BG, scale=S)
        f.pack(fill="both", expand=True)
        lab = lambda txt, **k: tk.Label(f, text=txt, justify="left", wraplength=S(660), bg=a.BG, **k)
        lab(t("Criei este arquivo na sua Área de Trabalho:"), font=ui_deck.ui_font(11, root=self), fg=a.FG).pack(anchor="w", pady=(S(6), 0))
        tk.Label(f, text=zp.name, font=ui_deck.mono_font(11, root=self), bg=a.BG2, fg=a.GOLD_HI, padx=S(12), pady=S(6),
                 anchor="w").pack(fill="x", pady=(S(6), S(10)))
        lab(t("Ele tem só o que você deixou marcado. Seu nome de usuário, o nome do PC, o apelido do online, as pastas e os "
              "IPs foram trocados por marcadores. Nenhum arquivo do jogo vai junto."), font=ui_deck.ui_font(10, root=self),
            fg=a.MUTED).pack(anchor="w")
        lab(t("Nada foi enviado. Para pedir ajuda: clique em Abrir o GitHub, confira o texto, ARRASTE o arquivo .zip para a "
              "página e clique em Submit."), font=ui_deck.ui_font(10, "semibold", root=self), fg=a.FG).pack(anchor="w", pady=(S(10), 0))
        lab(t("A página do GitHub é pública: qualquer pessoa pode ler e baixar o que você anexar. É preciso ter conta lá (grátis)."),
            font=ui_deck.ui_font(10, root=self), fg=a.GOLD_HI).pack(anchor="w", pady=(S(8), 0))

        def github():
            repo = ""
            try:
                import updater
                import webbrowser
                repo = updater.release_info(updater.RELEASE_FILE).get("repo", "")
                try:
                    repo = updater.repository()
                except Exception:
                    pass                                    # endereço inválido no ini: fica o do release.json
                if webbrowser.open(diag.issue_url(repo, **self.issue(summ))):
                    return
            except Exception:
                pass
            messagebox.showerror(t("Relatar problema"), t("Não consegui abrir o navegador. Abra esta página você mesmo: {url}")
                                 .format(url=f"https://github.com/{repo}/issues/new/choose"), parent=self)
        gh_btn = ttk.Button(row, text=t("Abrir o GitHub"), style="Gold.TButton", command=github)
        gh_btn.pack(side="right")
        ttk.Button(row, text=t("Mostrar o arquivo"),
                   command=lambda: subprocess.Popen(["explorer", "/select,", str(zp)])).pack(side="right", padx=S(8))
        ttk.Button(row, text=t("Fechar"), command=self.destroy).pack(side="right")
        self._place(req_w=S(740), req_h=S(440))
        self.after_idle(lambda: gh_btn.winfo_exists() and gh_btn.focus_set())
