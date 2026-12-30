"""Launcher do LBP Karting PC port (T-312: base do launcher do All-Stars, adaptada). Abra pelo 'Abrir Launcher.exe'.

python launcher/launcher.py [--lang pt|en] [--page Gráficos|Controles|...] [--print saida.png]
(--print: abre, espera, salva o print da janela e fecha)

Tela inicial no tema do jogo (fundo e logo lidos do jogo DO USUÁRIO: PIC1.PNG/ICON0.PNG) com JOGAR / OPÇÕES / PREPARAR.
Opções com barra lateral, como no All-Stars: Preparar | Gráficos | Controles | Áudio | Idioma | Relato e rede local |
Avançado. As opções gravam o port_settings.ini da raiz (o mesmo que o exe e o menu F3 leem; vale a última mudança) e
viram variáveis de ambiente do jogo (core.settings_env). No PC de desenvolvimento o JOGAR chama o scripts\\jogar_dono.ps1
(vaga DONO, save work\\saves\\dono, cache EDAT work\\edat_cache, chaves de desempenho do int atual); numa cópia de
amigo abre o LBPKarting.exe da raiz com as mesmas chaves (core.perf_env). A lógica fica em core.py (testada sem jogo).
Não baixa nem instala nada sozinho; nada do jogo vem neste pacote.
"""
import argparse
import ctypes
import ctypes.wintypes
import os
import queue
import re
import struct
import subprocess
import sys
import threading
import time
import zlib
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))
import controles_ui  # noqa: E402
import nucleo as _nucleo  # noqa: E402
import core  # noqa: E402
import i18n  # noqa: E402
import online_versao  # noqa: E402
import porque  # noqa: E402
import salas  # noqa: E402
import salas_ui  # noqa: E402
from nucleo import online, recursos, report_form
from i18n import t  # noqa: E402

APP_TITLE = "LittleBigPlanet Karting — port para PC"
STEP_LABELS = {"jogo": "Achar o jogo", "atualizacao": "Atualizar para a 1.20", "licenca": "Licença (.rap)",
               "elf": "Decriptar o EBOOT", "programas": "Programas para montar", "montar": "Montar o jogo (lift + compilar)",
               "shaders": "Shaders"}
GLYPH = {"": "○", "run": "…", "ok": "✓", "skip": "–", "fail": "✗"}


def _dpi_aware():
    """Pixels FISICOS (20/10: menu borrado). Sem isto, com escala de 125-150% o Windows estica a janela inteira
    como bitmap. Devolve o fator da tela (1.0 = 96 DPI)."""
    try:
        u = ctypes.windll.user32
        if not u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):      # per-monitor v2
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except OSError:
                u.SetProcessDPIAware()
        return max(1.0, u.GetDpiForSystem() / 96.0)
    except (AttributeError, OSError):
        return 1.0


UI = _dpi_aware()           # antes de qualquer tk.Tk()


def _app_id():
    """A barra de tarefas agrupa pelo AppUserModelID: sem ele o launcher entra no grupo do pythonw e mostra o simbolo do
    Python (20/10)."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (AttributeError, OSError):
        pass


APP_ID = "LBPKartingPort.Launcher"
_app_id()                   # antes de qualquer tk.Tk() tambem


# T-347: S, work_area, fit_geometry, windows_animations_enabled, os PNG (_png_rgba, _rgb, _photo_rgba, feathered_cover,
# rrect_png) e o cache ui_png vem do nucleo (parte launcher_tk). A dark_titlebar fica no port: a cor da barra e a do Karting.
_nucleo.carregar_em(globals(), "launcher_tk")


def dark_titlebar(win):
    """T-703: barra de titulo escura (Windows 10 2004+/11) e, no Windows 11, na cor do launcher. A barra branca do
    Windows em cima de uma janela azul-marinho era o que mais destoava. Sem suporte, fica como esta."""
    try:
        hwnd = int(win.wm_frame(), 16)
        dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute
        dwm.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.DWORD, ctypes.c_void_p, ctypes.wintypes.DWORD]
        on = ctypes.c_int(1)
        if dwm(hwnd, 20, ctypes.byref(on), 4) != 0:              # DWMWA_USE_IMMERSIVE_DARK_MODE
            dwm(hwnd, 19, ctypes.byref(on), 4)                   # o mesmo atributo antes do Windows 10 2004
        col = ctypes.c_int(0x000F1621)                           # COLORREF 0x00BBGGRR de #21160f
        dwm(hwnd, 35, ctypes.byref(col), 4)                      # DWMWA_CAPTION_COLOR (so no Windows 11)
        u = ctypes.windll.user32                                 # o Windows 10 so repinta a barra ao trocar o estado
        act = 1 if u.GetForegroundWindow() == hwnd else 0
        u.SendMessageW(ctypes.wintypes.HWND(hwnd), 0x0086, 1 - act, 0)      # WM_NCACTIVATE
        u.SendMessageW(ctypes.wintypes.HWND(hwnd), 0x0086, act, 0)
    except (AttributeError, OSError, ValueError, tk.TclError):
        pass


class _ScrollPage(ttk.Frame):
    """T-709: pagina de opcoes com rolagem vertical (roda do mouse e barra, so quando o conteudo passa da janela). Os
    campos sao filhos desta moldura; pack/pack_forget/winfo_manager vao para o quadro de fora, entao o resto do launcher
    trata como uma pagina normal. Sem isso o fim das paginas Graficos e Avancado ficava cortado em janela pequena."""

    def __init__(self, master, bg):
        self.outer = ttk.Frame(master)
        self.canvas = tk.Canvas(self.outer, highlightthickness=0, bd=0, bg=bg)
        self.bar = ttk.Scrollbar(self.outer, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._sb)
        self.canvas.pack(side="left", fill="both", expand=True)
        super().__init__(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self, anchor="nw")
        self.bind("<Configure>", lambda _e: self._fit())
        self.canvas.bind("<Configure>", lambda e: (self.canvas.itemconfigure(self._win, width=e.width), self._fit()))
        self.outer.bind("<Enter>", lambda _e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.outer.bind("<Leave>", lambda _e: self.canvas.unbind_all("<MouseWheel>"))

    def _sb(self, lo, hi):
        self.bar.set(lo, hi)
        if float(lo) <= 0.0 and float(hi) >= 1.0:
            self.bar.pack_forget()
        elif not self.bar.winfo_manager():
            self.bar.pack(side="right", fill="y", before=self.canvas)

    def _content_h(self):
        """Altura do que rola: a moldura e, na aba Troféus (T-749), as linhas desenhadas no Canvas abaixo dela."""
        box = self.canvas.bbox("all")
        return max(self.winfo_reqheight(), box[3] if box else 0)

    def _fit(self):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        if self._content_h() <= self.canvas.winfo_height():
            self.canvas.yview_moveto(0)

    def _wheel(self, e):
        if self._content_h() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def pack(self, **kw):
        self.outer.pack(**kw)

    def pack_forget(self):
        self.outer.pack_forget()

    def winfo_manager(self):
        return self.outer.winfo_manager()


class _GameText:
    """Linha de texto da tela inicial na fonte do jogo (normalfont); sem ela, texto do sistema sobre uma faixa escura.
    Mesma interface de um Label (configure(text=, foreground=), cget('text')) para o resto do launcher."""

    MAX_LINES = 3

    def __init__(self, app, name, x, y, height, max_w=640):
        self.name = name
        self.app, self.tag, self.x, self.y, self.height = app, f"gt_{name}", S(x), S(y), height
        self.max_w = S(max_w)           # T-703: o texto fica DENTRO do painel escuro (antes vazava por cima da arte)
        self.text, self.color = "", "#ffffff"
        self.dy = 0                     # quanto o texto de cima empurrou este para baixo
        self.push = None                # o texto logo abaixo: desce quando este quebra em mais linhas

    def configure(self, text=None, foreground=None):
        if text is not None:
            self.text = text
        if foreground is not None:
            self.color = foreground
        self.draw()

    def cget(self, key):
        return self.text if key == "text" else self.color

    def _lines(self, gf):
        """Quebra por palavra na largura do painel, medindo na fonte do jogo (T-514: frase longa quebra em linhas)."""
        lines, cur = [], ""
        for word in self.text.split():
            new = f"{cur} {word}".strip()
            if cur and gf.width(new, self.height * UI) > self.max_w:
                lines.append(cur)
                cur = word
            else:
                cur = new
        return lines + [cur] if cur else lines

    def draw(self):
        c = self.app.canvas
        c.delete(self.tag)
        extra = 0
        if self.text:
            y = self.y + self.dy
            gf = self.app.fonts.get("normalfont")
            lines = self._lines(gf) if gf is not None else []
            if lines and len(lines) <= self.MAX_LINES:
                rgb = tuple(int(self.color[k:k + 2], 16) for k in (1, 3, 5))
                pitch = S(self.height * 1.1)
                for i, line in enumerate(lines):
                    img = self.app._text_img(line, self.height, (rgb, rgb), font="normalfont", outline=(33, 22, 15))
                    c.create_image(self.x, y + i * pitch, image=img, anchor="w", tags=("ui", self.tag))
                extra = (len(lines) - 1) * pitch
            else:                       # sem a fonte do jogo, ou frase longa demais: fonte do sistema, na mesma largura
                one = S(20)
                it = c.create_text(self.x, y - one // 2, text=self.text, anchor="nw", font=("Segoe UI Semibold", 10),
                                   fill=self.color, width=self.max_w, tags=("ui", self.tag))
                box = c.bbox(it)
                extra = max(0, box[3] - box[1] - one) if box else 0
        if self.push is not None and self.push.dy != extra:
            self.push.dy = extra
            self.push.draw()
        if self.name in ("msg", "keys"):
            self.app.hint_room()



def panel_png(w, h, rgb=(33, 22, 15), a_left=0.88, a_right=0.55, edge=(246, 178, 27)):
    """Painel lateral do menu (nosso, não do jogo): madeira escura translúcida em degradê + filete dourado na borda."""
    row = bytearray()
    for x in range(w):
        if x >= w - 3:
            row += bytes((*edge, 230))
        else:
            k = x / max(1, w - 4)
            row += bytes((*rgb, int(255 * (a_left + (a_right - a_left) * k))))
    return _png_rgba(w, h, bytes(row) * h)


def bar_png(w, h, alpha=235):
    """Barra de seleção do menu (nossa): faixa vermelha (a do logo do Karting) que some para a direita."""
    out = bytearray()
    for y in range(h):
        edge = 1.0 - abs((y - (h - 1) / 2) / ((h - 1) / 2)) ** 3
        for x in range(w):
            k = x / max(1, w - 1)
            a = int(alpha * edge * (1 - k) ** 1.4)
            out += bytes((int(150 + 50 * (1 - k)), int(40 + 20 * (1 - k)), 30, a))   # T-312: vermelho do logo do Karting
    return _png_rgba(w, h, bytes(out))


GROUPS = {"Gráficos": ("video", "desempenho"), "Áudio": ("audio",), "Idioma": ("idioma",)}
PAGES = ("Preparar", "Gráficos", "Controles", "Áudio", "Idioma", "Online", "Avançado") + (("Relatar",) if recursos.ligado("relatar") else ())
game_font = None            # a tela usa a fonte do sistema (o leitor de fonte do Karting só dá o nome da família)


def ui_language(prefs_path=None):
    """Idioma do launcher: [interface] idioma do port_settings.ini (o mesmo do menu F3); sem ele, português."""
    import configparser
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read(prefs_path or core.SETTINGS_FILE, encoding="utf-8-sig")
    except (configparser.Error, OSError, UnicodeError):
        return "pt"
    v = cp.get("interface", "idioma", fallback="pt").strip().lower()
    return "en" if v == "en" else "pt"


def save_ui_language(code, path=None):
    import configparser
    import io
    path = Path(path or core.SETTINGS_FILE)
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    try:
        if path.is_file():
            cp.read(path, encoding="utf-8-sig")
        if not cp.has_section("interface"):
            cp.add_section("interface")
        cp.set("interface", "idioma", "pt" if code == "pt" else "en")
        buf = io.StringIO()
        cp.write(buf)
        core.atomic_write(path, buf.getvalue())
    except (OSError, configparser.Error, UnicodeError):
        return False
    return True


class Launcher(tk.Tk, controles_ui.ControlesPage):
    _nucleo.carregar_na_classe(globals(), locals(), "launcher_volume")

    def __init__(self, page=None):
        super().__init__()
        self.title(t(APP_TITLE))
        self.geometry(fit_geometry(S(990), S(650), work_area(self)))
        self.minsize(S(820), S(560))
        self.st = core.load_state()
        self.vals = core.load_settings()
        self._loaded = dict(self.vals)
        self.opt_vars = {}
        self.dirty = False
        self.restart = False
        self.busy = False
        self.proc = None
        self._room = None
        self.step_state = {}
        self.over = {"game_dir": None, "rap_path": None, "pkg_dir": None}
        self.found = None
        self._animate_ui = windows_animations_enabled()
        self._menu_motion = self._side_motion = self._pump_id = None
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.log_q = queue.Queue()
        self.apply_theme()
        for cls in ("Tk", "Toplevel"):
            self.bind_class(cls, "<Map>", self._dark_on_map, add="+")
        self.home = tk.Frame(self, bg="#2a1d14")
        self.opts = tk.Frame(self, bg=self.BG)
        self.side = tk.Canvas(self.opts, width=S(self.SIDE_W), highlightthickness=0, bg="#21160f")
        self.side.pack(side="left", fill="y")
        self._side_pos = None
        self.side.bind("<Configure>", lambda e: self.side.coords("ver", S(30), e.height - S(22)))
        right = tk.Frame(self.opts, bg=self.BG)
        right.pack(side="left", fill="both", expand=True)
        self.page_title = tk.Label(right, bg=self.BG, fg=self.GOLD, font=("Segoe UI Black", 20), anchor="w")
        self.page_title.pack(fill="x", padx=24, pady=(18, 6))
        tk.Frame(right, bg=self.LINE, height=1).pack(fill="x", padx=24)
        bottom = ttk.Frame(right)
        bottom.pack(side="bottom", fill="x", padx=24, pady=(10, 14))
        tk.Frame(right, bg=self.LINE, height=1).pack(side="bottom", fill="x", padx=24)
        self.page_area = tk.Frame(right, bg=self.BG)
        self.page_area.pack(fill="both", expand=True, padx=18, pady=(12, 6))
        self.pages, self.cur_page = {}, None
        for name in PAGES:
            self.pages[name] = (_ScrollPage(self.page_area, self.BG) if name in ("Gráficos", "Controles", "Avançado")
                                else ttk.Frame(self.page_area))
        ttk.Button(bottom, text=t("‹ VOLTAR"), command=lambda: self.save_all() and self.show_home()).pack(side="left")
        self.save_btn = ttk.Button(bottom, text=t("Salvar"), style="Gold.TButton", command=self.save_all)
        self.save_btn.pack(side="right")
        self.save_msg = ttk.Label(bottom, text="", style="Muted.TLabel")
        self.save_msg.pack(side="right", padx=8)
        self.wizard = ttk.Frame(self.page_area, padding=24)
        self.build_wizard()
        self.build_home()
        self.build_prep()
        for name in ("Gráficos", "Áudio", "Idioma"):
            self.build_settings_page(name)
        self.build_controls()
        self.build_online()
        self.build_adv()
        if "Relatar" in self.pages:
            self.build_report()
        self.dirty = False
        self.save_msg.configure(text="")
        self._pump_id = self.after(150, self.pump)
        self.refresh_status()
        if page in PAGES:
            self.show_opts(page)
        elif not core.play_mode() and not self.st.get("game_dir"):
            self.show_wizard()
        else:
            self.show_home()

    def _dark_on_map(self, e):
        w = e.widget
        if not getattr(w, "_dark_done", False):
            try:
                w._dark_done = True
            except AttributeError:
                pass
            dark_titlebar(w)

    # ------------------------------------------------------------ comum
    def log(self, text):
        self.log_q.put(("log", str(text)))

    def say(self, text):                       # o prepare() do core e a aba Controles falam por aqui
        self.log(t(text))

    def ui(self, fn, *a):
        self.log_q.put(("ui", lambda: fn(*a)))

    def bg(self, fn):
        threading.Thread(target=fn, daemon=True).start()

    LOG_MAX_LINES = 3000

    def pump(self):
        lines = []

        def flush():
            if lines and getattr(self, "out", None) is not None:
                self.out.configure(state="normal")
                self.out.insert("end", "\n".join(lines) + "\n")
                extra = int(self.out.index("end-1c").split(".")[0]) - self.LOG_MAX_LINES
                if extra > 0:
                    self.out.delete("1.0", f"{extra + 1}.0")
                self.out.see("end")
                self.out.configure(state="disabled")
            del lines[:]
        for _ in range(2000):
            if self.log_q.empty():
                break
            kind, val = self.log_q.get()
            if kind == "log":
                lines.append(val)
                continue
            flush()
            try:
                val()
            except Exception as e:                 # um erro de tela não pode parar a fila
                lines.append(f"[erro na tela] {type(e).__name__}: {e}")
        flush()
        self._pump_id = self.after(50 if not self.log_q.empty() else 150, self.pump)

    def destroy(self):
        for job in (getattr(self, "_pad_id", None), self._pump_id, self._menu_motion, self._side_motion, getattr(self, "_play_poll", None)):
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        super().destroy()

    def on_close(self):
        if self.busy and not messagebox.askyesno(t("Fechar"), t("Ainda está preparando o jogo. Fechar mesmo assim?")):
            return
        self.restart = False
        self.destroy()

    # aba Controles (controles_ui): mesmos ganchos do launcher antigo, no tema novo
    def label(self, parent, text, muted=False, **kw):
        return tk.Label(parent, text=text, bg=kw.pop("bg", self.BG), fg=self.MUTED if muted else self.FG,
                        font=kw.pop("font", ("Segoe UI", 10)), **kw)

    def button(self, parent, text, cmd, **kw):
        kw.pop("width", None)
        return ttk.Button(parent, text=text, command=cmd, **kw)

    def storage(self):
        return core.SETTINGS_FILE                  # o ini da raiz: o cellPad lê [controles] tipo e [controle] daqui

    def mark_dirty(self, *_):
        self.dirty = True
        self.save_msg.configure(text=t("Há mudanças não salvas."))

    def save_all(self):
        mine = dict(self.vals)
        mine.update({k: core.stored_value(k[0], k[1], v.get(), t) for k, v in self.opt_vars.items()})
        addr = mine["online", "servidor"].strip()
        if addr and not core.valid_lan_ip(addr):
            self.show_opts("Online")
            self.save_msg.configure(text=t("Use um IP da rede local ou do Radmin."))
            return False
        mine["online", "servidor"] = addr
        try:
            self.vals = core.merge_settings(self._loaded, mine, core.load_settings())
            core.save_settings(self.vals)
            self.save_controls(self.vals["controles", "tipo"])
            self._loaded = dict(self.vals)
            core.save_state(self.st)
        except OSError as e:
            messagebox.showerror(t("Salvar"), t("Não consegui salvar as configurações.") + f"\n\n{e}")
            return False
        self.dirty = False
        self.save_msg.configure(text=t("Salvo."))
        return True

    # ------------------------------------------------------------ Início (tema do jogo)
    HOME_W, HOME_H = 990, 650
    PANEL_W = 430
    MENU_X, MENU_H = 52, 36
    GOLD, GOLD_HI, INK = "#f6b21b", "#ffd25a", "#2a1a0e"
    WHITE_FILL = ((255, 255, 255), (198, 222, 255))
    GOLD_FILL = ((255, 236, 150), (242, 160, 18))
    CHIP_BG, CHIP_LINE = "#3d2b1e", "#a07a4a"

    def build_home(self):
        f = self.home
        self.canvas = c = tk.Canvas(f, width=S(self.HOME_W), height=S(self.HOME_H), highlightthickness=0, bg="#2a1d14",
                                    takefocus=True)
        c.pack(fill="both", expand=True)
        c.bind("<Configure>", self.place_art)
        c.bind("<FocusIn>", self._focus_home_menu)
        c.bind("<FocusOut>", self._focus_home_menu)
        c.bind("<Up>", self._focus_home_menu)
        c.bind("<Down>", self._focus_home_menu)
        c.bind("<Return>", self._invoke_home_menu)
        c.bind("<space>", self._invoke_home_menu)
        self._menu_index = None
        self._home_offset = 0
        self._menu_hover = None
        self._menu_rows = {}
        self._menu_marker = None
        self._menu_marker_pos = None
        self._menu_marker_alpha = 0
        self.art, self._art_dir, self.fonts, self._img, self._hover = {}, False, {}, {}, {}
        text_w = self.PANEL_W - self.MENU_X - 24
        self.status_lbl = _GameText(self, "status", self.MENU_X, 468, 23, max_w=text_w)
        self.play_msg = _GameText(self, "msg", self.MENU_X, 498, 19, max_w=text_w)
        self.status_lbl.push = self.play_msg
        self.keys_hint = _GameText(self, "keys", self.MENU_X, 606, 16, max_w=text_w)
        chip = dict(font=("Segoe UI Semibold", 9), relief="flat", bd=0, cursor="hand2", bg=self.CHIP_BG, fg="white",
                    activebackground=self.GOLD, activeforeground=self.INK, highlightthickness=1,
                    highlightbackground=self.CHIP_LINE)
        # Dono 22/12: o seletor Estável/Experimental fica como no launcher do LBP: barra no canto de cima à direita
        # (Combobox à esquerda do Atualizar) e a versão logo abaixo (y=60)
        self.top_bar = tk.Frame(f, bg=self.CHIP_BG)
        self.top_bar.place(in_=c, relx=1.0, x=-S(18), y=S(16), anchor="ne")
        self.home_upd_btn = tk.Button(self.top_bar, text="\u27f3  " + t("Atualizar"), command=self.check_updates,
                                      padx=S(14), pady=S(5), **dict(chip, font=("Segoe UI Semibold", 10)))
        self.home_upd_btn.pack(side="right")
        self.chan_cb = None
        if self.chan_visible():
            self.chan_names = {"normal": t("Estável"), "experimental": t("Experimental")}
            self.chan_var = tk.StringVar(value=self.chan_names[self.chan_value()])
            cc = ttk.Combobox(self.top_bar, textvariable=self.chan_var, values=list(self.chan_names.values()),
                              state="readonly", width=12, font=("Segoe UI", 10))
            cc.pack(side="right", padx=(0, S(8)), ipady=S(3))
            cc.bind("<<ComboboxSelected>>", self.change_channel)
            self.chan_cb = cc
        self.home_ver_lbl = tk.Label(f, text="", font=("Segoe UI", 9), bg=self.CHIP_BG, fg="#eadcc2",
                                     wraplength=S(420), justify="right", padx=S(8), pady=S(2))
        self.home_ver_lbl.place(in_=c, relx=1.0, x=-S(18), y=S(60), anchor="ne")
        self.refresh_canal()
        actions = tk.Frame(f, bg=self.CHIP_LINE)
        actions.place(relx=1, rely=1, x=-S(18), y=-S(16), anchor="se")
        def action(label, cmd):
            btn = tk.Button(actions, text=t(label), command=cmd, padx=S(9), pady=S(5), **chip)
            btn.pack(side="left", padx=1, pady=1)
            return btn
        if recursos.ligado("online"):
            self.nick_btn = action("Apelido", lambda: self.show_opts("Online"))
        if recursos.ligado("relatar"):
            action("Relatar problema", lambda: self.show_opts("Relatar"))
        action("Logs", self.open_logs)
        self.draw_art()

    def _text_img(self, text, height, fill, font="headerfont", outline=(40, 26, 16)):
        """PhotoImage do texto na fonte do jogo (cache por texto/estilo); None sem a fonte do jogo."""
        gf = self.fonts.get(font)
        if gf is None:
            return None
        key = (font, text, height, fill, outline)
        if key not in self._img:
            self._img[key] = tk.PhotoImage(data=gf.render(text, height * UI, fill=fill, outline=outline))
        return self._img[key]

    def _menu_item(self, label, y, cmd, primary=False):
        """A faixa do menu responde em toda a largura, inclusive sem a fonte do jogo."""
        c, tag = self.canvas, f"item_{label}"
        self._menu_rows[label] = y
        x, y = S(self.MENU_X), S(y)
        left, right = S(self.MENU_X - 16), S(self.PANEL_W - 26)
        half = S(23 if primary else 20)
        tags = ("menu", tag)
        rect = c.create_rectangle(left, y - half, right, y + half,
                                  fill="#3d2b1e", outline="#8a6a45", tags=tags,
                                  state="normal" if primary else "hidden")
        if primary:
            c.create_rectangle(left, y - half, left + S(3), y + half, fill=self.GOLD, width=0, tags=tags)
        c.create_image(left, y, image=self._img["menu_hit_large" if primary else "menu_hit"],
                       anchor="w", tags=tags)
        size = 43 if primary else self.MENU_H
        gf = self.fonts.get("headerfont")
        if gf is not None:
            room = self.PANEL_W - self.MENU_X - 38
            width = gf.width(label, size)
            if width > room:
                size = max(24, int(size * room / width))
        normal, highlighted = self._text_img(label, size, self.WHITE_FILL), self._text_img(label, size, self.GOLD_FILL)
        if normal is not None:
            txt = c.create_image(x, y, image=highlighted if primary else normal, anchor="w", tags=tags)
        else:
            txt = c.create_text(x, y, text=label, anchor="w",
                                font=("Segoe UI Black", 21 if primary else 17),
                                fill=self.GOLD_HI if primary else self.FG, tags=tags)

        def hover(on=False, focused=False):
            highlighted_now = on or focused
            c.itemconfigure(rect, state="normal" if focused or primary or (on and game_font is None) else "hidden",
                            fill="#5a3f2a" if highlighted_now else "#3d2b1e",
                            outline="#ffe0a0" if focused else (self.LINE_HI if on else "#8a6a45"))
            if normal is not None:
                c.itemconfigure(txt, image=highlighted if highlighted_now or primary else normal)
            else:
                c.itemconfigure(txt, fill=self.GOLD_HI if highlighted_now or primary else self.FG)

        self._hover[label] = hover

        def pointer(inside):
            hover(inside, self._menu_has_focus(label))
            if inside or self._menu_hover == label:
                self._menu_hover = label if inside else None
                self._animate_menu_marker()
            c.configure(cursor="hand2" if inside else "")

        c.tag_bind(tag, "<Enter>", lambda _e: pointer(True))
        c.tag_bind(tag, "<Leave>", lambda _e: pointer(False))
        c.tag_bind(tag, "<Button-1>", lambda _e: cmd())

    _nucleo.carregar_na_classe(globals(), locals(), "launcher_menu")

    def _invoke_home_menu(self, _event):
        if self._menu_index is not None:
            self._menu_commands[self._menu_index]()
        return "break"


    def draw_art(self):
        """(Re)desenha fundo, logo e menu quando a pasta do jogo muda. Arte lida do jogo do usuário (PIC1/ICON0)."""
        game = core.art_dir(dict(self.st, **{k: v for k, v in (("game_dir", self.over["game_dir"]),) if v}))
        if game == self._art_dir:
            return
        self._art_dir = game
        c = self.canvas
        c.delete("art", "menu")
        self.art, self._img = {}, {}
        try:
            for k, p in core.game_art(game).items():
                img = tk.PhotoImage(file=str(p))
                if k == "bg" and img.width() > S(1600):
                    img = img.subsample(max(1, round(img.width() / S(1280))))
                self.art[k] = img
        except tk.TclError:
            self.art = {}
        if "bg" in self.art:
            c.create_image(0, 0, image=self.art["bg"], anchor="center", tags=("art", "bg"))
            w, h = self.art["bg"].width(), S(220)
            rgba = b"".join(bytes((30, 20, 13, round(142 * (1 - y / (h - 1)) ** 2))) * w for y in range(h))
            self._img["art_shade"] = tk.PhotoImage(data=_png_rgba(w, h, rgba))
            c.create_image(0, 0, image=self._img["art_shade"], anchor="n", tags=("art", "shade"))
        else:                                       # visual neutro nosso: degradê azul
            top, bot = (42, 29, 20), (120, 82, 48)
            for i in range(0, S(1200), 6):
                k = min(i / S(self.HOME_H), 1.0)
                col = "#%02x%02x%02x" % tuple(int(a + (b - a) * k) for a, b in zip(top, bot))
                c.create_rectangle(0, i, 4000, i + 6, fill=col, outline=col, tags="art")
        self._img["panel"] = tk.PhotoImage(data=ui_png(panel_png, S(self.PANEL_W), S(1200), a_left=0.91, a_right=0.65))
        c.create_image(0, 0, image=self._img["panel"], anchor="nw", tags="art")
        hit_width = S(self.PANEL_W - self.MENU_X - 10)
        for key, height in (("menu_hit", 40), ("menu_hit_large", 46)):
            h = S(height)
            self._img[key] = tk.PhotoImage(data=_png_rgba(hit_width, h, bytes(4 * hit_width * h)))
        if "icon" in self.art:
            self._img["cover"] = tk.PhotoImage(data=feathered_cover(self.art["icon"]))
            c.create_image(S(self.MENU_X), S(28), image=self._img["cover"], anchor="nw", tags="art")
            try:
                self.iconphoto(True, self.art["icon"])
            except tk.TclError:
                pass
        else:
            c.create_text(S(self.MENU_X), S(80), anchor="w", text="LITTLEBIGPLANET", font=("Segoe UI Black", 19), fill="white", tags="art")
            c.create_text(S(self.MENU_X), S(116), anchor="w", text="KARTING", font=("Segoe UI Black", 17), fill=self.GOLD, tags="art")
        self._menu_key = None
        self.draw_menu()
        self.keys_hint.configure(text=t("No jogo · F3 menu do port · F9 fps"), foreground="#eadcc2")
        for gt in (self.status_lbl, self.play_msg):
            gt.draw()
        c.tag_raise("ui")
        self.place_art()

    def draw_menu(self, ready=None):
        """Pronto: JOGAR em primeiro; sem exe: PREPARAR O JOGO."""
        if ready is None:
            ready = core.status(self.st, t=t)[1]
        if ready:
            items = [(t("JOGAR"), self.play_solo)]
            if recursos.ligado("online"):
                items.append((t("ONLINE"), self.open_online))          # T-522: salas, sem digitar IP
            items += [(t("OPÇÕES"), lambda: self.show_opts("Gráficos")),
                      (t("PREPARAR"), lambda: self.show_opts("Preparar"))]
        else:
            items = [(t("PREPARAR O JOGO"), lambda: self.show_opts("Preparar")),
                     (t("OPÇÕES"), lambda: self.show_opts("Gráficos"))]
        items.append((t("SAIR"), self.on_close))
        key = tuple(lbl for lbl, _ in items)
        if key == getattr(self, "_menu_key", None):
            return
        self._menu_key = key
        if self._menu_index is not None:
            self._menu_index = min(self._menu_index, len(key) - 1)
        self._menu_commands = [cmd for _, cmd in items]
        if self._menu_motion is not None:
            self.canvas.after_cancel(self._menu_motion)
            self._menu_motion = None
        self.canvas.delete("menu")
        self._home_offset = 0
        self._menu_hover = None
        self._hover.clear()
        self._menu_rows.clear()
        self._menu_marker_pos = None
        self._menu_marker_alpha = 0
        if "menu_glow" not in self._img:
            w, h = S(self.PANEL_W - self.MENU_X - 10), S(36)
            self._img["menu_glow"] = [tk.PhotoImage(data=ui_png(bar_png, w, h, alpha=alpha))
                                      for alpha in (0, 35, 70, 105, 140, 175)]
        self._menu_marker = self.canvas.create_image(0, 0, image=self._img["menu_glow"][0], anchor="w", tags="menu")
        self.canvas.configure(cursor="")
        for i, (label, cmd) in enumerate(items):
            rows = (234, 285, 327, 369, 411) if len(items) > 4 else (240, 294, 343, 392)
            self._menu_item(label, rows[i], cmd, primary=i == 0)
        self.canvas.create_line(S(self.MENU_X), S(436), S(self.PANEL_W - 26), S(436), fill=self.CHIP_LINE, tags="menu")
        self.canvas.tag_raise("ui")
        if self._menu_index is not None and self.focus_get() is self.canvas:
            self._hover[key[self._menu_index]](focused=True)
        self.place_art()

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
        self.hint_room()

    def hint_room(self):
        """A linha das teclas só aparece se couber abaixo da mensagem (T-537: o texto da sala passava por cima dela)."""
        hint = getattr(self, "keys_hint", None)
        if hint is None:
            return
        box = self.canvas.bbox(self.play_msg.tag)
        fits = hint.y >= max(self.play_msg.y + S(40), box[3] + S(10) if box else 0)
        self.canvas.itemconfigure(hint.tag, state="normal" if fits else "hidden")

    # ---- T-391/T-392: canais Estável e Experimental (docs/VERSOES.md)
    def chan_visible(self):
        """No PC do Dono: com build-dono-exp\\LBPKarting.exe. Nas cópias: com repositório configurado e o canal liberado
        (a mesma regra do LBP)."""
        import updater
        return core.exp_disponivel() or (updater.has_repo() and updater.experimental_enabled())

    def chan_value(self):
        """'normal' ou 'experimental'. No PC do Dono vem do estado (qual exe o JOGAR abre); nas cópias, do ini."""
        import updater
        if core.exp_disponivel():
            return "experimental" if core.canal_atual(self.st) == "experimental" else "normal"
        return updater.channel()

    def refresh_canal(self):
        """Linha curta da versão do canal escolhido (y=60); o seletor já existe ou não desde o build_home."""
        import updater
        if core.play_mode() == "dono":
            canal = "experimental" if self.chan_value() == "experimental" else "estavel"
            ver = core.version_short(core.build_version_canal(canal))
            text = (t("Build") + ": " + ver) if ver else ""
        else:
            text = "v" + updater.installed_version(updater._release_path(core.ROOT))
        self.home_ver_lbl.configure(text=text)
        if text:
            self.home_ver_lbl.place(in_=self.canvas, relx=1.0, x=-S(18), y=S(60), anchor="ne")
        else:
            self.home_ver_lbl.place_forget()

    def change_channel(self, *_):
        import updater
        v = next(k for k, n in self.chan_names.items() if n == self.chan_var.get())
        if core.exp_disponivel():                  # PC do Dono: só troca o exe que o JOGAR abre, sem internet
            self.st["canal"] = "experimental" if v == "experimental" else "estavel"
            try:
                core.save_state(self.st)
            except OSError:
                pass
            self.refresh_canal()
            self.play_msg.configure(text=t("Versão experimental: traz a novidade logo, mas pode ter falhas. Seu save é copiado antes da primeira partida de cada versão nova.") if v == "experimental" else "")
            return
        if not updater.set_channel(v):             # sem gravar, volta ao canal que vale e não consulta
            self.chan_var.set(self.chan_names[updater.channel()])
            messagebox.showerror(t("Salvar"), t("Não consegui salvar as configurações.") )
            return
        self.refresh_canal()
        self.check_updates()

    def refresh_status(self):
        self.refresh_canal()
        text, ok = core.status(self.st, t=t)
        if getattr(self, "proc", None) is not None and self.proc.poll() is None:
            text = t("O jogo está aberto.")
        self.draw_art()
        self.draw_menu(ok)
        self.status_lbl.configure(text=text, foreground=("#c4ec6a" if ok else self.GOLD_HI))

    def show_home(self):
        self.cancel_wait()
        self.opts.pack_forget()
        self.home.pack(fill="both", expand=True)
        self.refresh_status()

    def build_wizard(self):
        f = self.wizard
        ttk.Label(f, text=t("De onde vem sua cópia do jogo?"), font=("Segoe UI Semibold", 15)).pack(anchor="w", pady=12)
        ttk.Label(f, text=t("Escolha a origem do jogo e depois selecione sua licença RAP na tela Preparar."),
                  style="Muted.TLabel", wraplength=S(465)).pack(anchor="w", pady=8)
        def start(pick):
            self.select_page("Preparar")
            if pick:
                pick()
        for label, pick in (("Procurar automaticamente", None), ("Pasta do RPCS3", self.pick_game),
                            ("Arquivos PKG", self.pick_pkg)):
            ttk.Button(f, text=t(label), command=lambda p=pick: start(p), width=30).pack(anchor="w", pady=5)

    def show_wizard(self):
        self.show_opts("Preparar")
        self.pages["Preparar"].pack_forget()
        self.page_title.configure(text=t("Primeiros passos").upper())
        self.wizard.pack(fill="both", expand=True)

    def show_opts(self, page=None):
        self.home.pack_forget()
        self.opts.pack(fill="both", expand=True)
        self.select_page(page or self.cur_page or PAGES[1])

    # ------------------------------------------------------------ Opções no tema do jogo
    BG, BG2, FG, MUTED = "#2a1d14", "#3d2b1e", "#fbf3e4", "#d9c6a5"
    OK_C = "#b6e35a"
    SIDE_W = 250
    STATE_COLORS = {"ativo": "#b6e35a", "próximo build": "#ffd25a", "em breve": "#d9c6a5"}
    STATE_WORDS = {"ativo": "", "próximo build": "ainda não neste build", "em breve": "ainda não"}
    ROW_A, ROW_B, HOVER_C, SEL_C, MUTE_C = "#3d2b1e", "#33241a", "#6b4a2f", "#7a5636", "#d9c6a5"
    LINE, LINE_HI, OFF_C = "#6e5236", "#c08a3e", "#8c7a62"

    def _btn_skin(self, st, style, radius, normal, hover, pressed, disabled, parent=None):
        """T-703: botao com cantos arredondados. Cada estado e uma imagem pequena (fundo, borda) que o ttk estica pelo
        meio (9-slice); os cantos sao transparentes, entao o 'background' do estilo e a cor de quem esta atras."""
        r = S(radius)
        focus = (normal[0], "#ffd27a")
        focus_hover = (hover[0], "#ffd27a")
        # T-738: meio largo (SKIN_MID) para o ttk ladrilhar poucos pedacos; width/height = o tamanho antigo (2r+3),
        # senao o tamanho da imagem vira o minimo do botao e todos cresceriam
        imgs = [tk.PhotoImage(master=self, data=ui_png(rrect_png, 2 * r + 3, r, *colors, mid=SKIN_MID))
                for colors in (normal, hover, pressed, disabled, focus, focus_hover)]
        self._skin += imgs                                  # o Tk so guarda o nome: sem referencia a imagem some
        elem = f"{style}.skin"
        if elem not in st.element_names():
            st.element_create(elem, "image", imgs[0], ("disabled", imgs[3]), ("pressed", imgs[2]),
                              ("focus", "active", imgs[5]), ("focus", imgs[4]), ("active", imgs[1]),
                              border=r + 1, padding=0, sticky="nsew",     # sem padding=0 a borda vira margem interna
                              width=2 * r + 3, height=2 * r + 3)
        st.layout(style, [(elem, {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
        st.configure(style, background=parent or self.BG, borderwidth=0, focusthickness=0)
        # o 'clam' troca o fundo para cinza-claro no estado ativo: atras dos cantos fica sempre a cor de quem esta atras
        st.map(style, background=[(s, parent or self.BG) for s in ("disabled", "pressed", "active")])

    def apply_theme(self):
        """ttk escuro, nas cores da UI do jogo (azul-marinho, dourado, azul de selecao)."""
        st = ttk.Style(self)
        st.theme_use("clam")
        bg, bg2, fg = self.BG, self.BG2, self.FG
        gold, off = (self.GOLD, None), ("#5a5030", None)
        self._skin = []
        st.configure(".", background=bg, foreground=fg, fieldbackground=bg2, bordercolor="#5a4330", lightcolor=bg2,
                     darkcolor=bg, troughcolor=bg2, font=("Segoe UI", 10))
        st.configure("TFrame", background=bg)
        st.configure("TLabel", background=bg, foreground=fg, font=("Segoe UI", 11))
        st.configure("Muted.TLabel", foreground=self.MUTED, font=("Segoe UI", 10))
        st.configure("Warning.TLabel", background="#4a2e1a", foreground="#f0d79f",
                     font=("Segoe UI", 10), padding=(S(9), S(6)))
        st.configure("Card.TFrame", background=bg2, borderwidth=1, relief="solid")
        st.configure("Card.TLabel", background=bg2)
        st.configure("Muted.Card.TLabel", background=bg2, foreground=self.MUTED, font=("Segoe UI", 10))
        # T-703: tres pesos de botao em vez de dois retangulos chapados: principal (dourado), comum (azul com borda) e
        # discreto (so texto, para 'Avancado: mostrar detalhes'); todos com passar-o-mouse, apertado e desligado
        self._btn_skin(st, "TButton", 5, ("#5a3f2a", self.LINE), ("#7a5636", self.LINE_HI), ("#4a3322", self.LINE),
                       ("#33241a", "#463324"))
        st.configure("TButton", foreground=fg, padding=(14, 7), font=("Segoe UI Semibold", 10))
        st.map("TButton", foreground=[("disabled", self.OFF_C), ("active", "white")])
        st.configure("Tool.TButton", padding=(6, 5))        # o mesmo botao com menos margem (grade de 4 no Preparar)
        self._btn_skin(st, "Gold.TButton", 5, gold, (self.GOLD_HI, None), ("#d9980f", None), off)
        st.configure("Gold.TButton", foreground=self.INK, font=("Segoe UI Black", 11), padding=(18, 7))
        st.map("Gold.TButton", foreground=[("disabled", "#2a2a2a"), ("active", self.INK)])
        self._btn_skin(st, "Big.TButton", 7, gold, (self.GOLD_HI, None), ("#d9980f", None), off)
        st.configure("Big.TButton", foreground=self.INK, font=("Segoe UI Black", 16), padding=(46, 9))
        st.map("Big.TButton", foreground=[("disabled", "#2a2a2a"), ("active", self.INK)])
        self._btn_skin(st, "Ghost.TButton", 5, (bg, None), (bg2, self.LINE), ("#33241a", self.LINE), (bg, None))
        st.configure("Ghost.TButton", foreground=self.MUTED, padding=(10, 6), font=("Segoe UI Semibold", 10))
        st.map("Ghost.TButton", foreground=[("disabled", self.OFF_C), ("active", "white")])
        # linha de lista (Avancado): retangulo chapado, texto a esquerda, dentro de um quadro com filetes
        self._btn_skin(st, "Row.TButton", 0, (bg2, None), (self.HOVER_C, None), (self.SEL_C, None), (bg2, None), parent=bg2)
        st.configure("Row.TButton", foreground=fg, anchor="w", padding=(14, 6), font=("Segoe UI", 10))
        st.map("Row.TButton", foreground=[("disabled", self.OFF_C), ("active", "white")])
        # os mesmos botoes dentro de uma caixa na cor BG2 (a pergunta do Preparar): so muda a cor atras dos cantos
        self._btn_skin(st, "Card.TButton", 5, ("#5a3f2a", self.LINE), ("#7a5636", self.LINE_HI), ("#4a3322", self.LINE),
                       ("#33241a", "#463324"), parent=bg2)
        st.configure("Card.TButton", foreground=fg, padding=(14, 7), font=("Segoe UI Semibold", 10))
        st.map("Card.TButton", foreground=[("disabled", self.OFF_C), ("active", "white")])
        self._btn_skin(st, "CardGold.TButton", 5, gold, (self.GOLD_HI, None), ("#d9980f", None), off, parent=bg2)
        st.configure("CardGold.TButton", foreground=self.INK, font=("Segoe UI Black", 11), padding=(18, 7))
        st.map("CardGold.TButton", foreground=[("disabled", "#2a2a2a"), ("active", self.INK)])
        # campos: borda de 1 px sem relevo (o 'clam' desenha um chanfro claro/escuro), seta maior, borda clara em foco
        st.configure("TCombobox", fieldbackground=bg2, background=bg2, foreground=fg, arrowcolor=self.GOLD,
                     bordercolor=self.LINE, lightcolor=bg2, darkcolor=bg2, arrowsize=S(14),
                     selectbackground=bg2, selectforeground=fg, padding=5)
        st.map("TCombobox", fieldbackground=[("readonly", bg2)], foreground=[("disabled", self.OFF_C), ("readonly", fg)],
               selectbackground=[("readonly", bg2)], selectforeground=[("readonly", fg)],
               background=[("disabled", bg2), ("active", "#5a3f2a")], arrowcolor=[("disabled", self.OFF_C)],
               bordercolor=[("focus", self.LINE_HI), ("active", self.LINE_HI)], lightcolor=[("focus", bg2)],
               darkcolor=[("focus", bg2)])
        st.configure("TEntry", fieldbackground=bg2, foreground=fg, insertcolor=fg, padding=5, bordercolor=self.LINE,
                     lightcolor=bg2, darkcolor=bg2)
        st.map("TEntry", bordercolor=[("focus", self.LINE_HI)], lightcolor=[("focus", bg2)], darkcolor=[("focus", bg2)])
        st.configure("Horizontal.TProgressbar", background=self.GOLD, troughcolor=bg2, bordercolor=bg2,
                     lightcolor=self.GOLD, darkcolor=self.GOLD, thickness=S(10))
        for k, v in (("background", bg2), ("foreground", fg), ("selectBackground", self.SEL_C), ("selectForeground", "white")):
            self.option_add(f"*TCombobox*Listbox.{k}", v)

    def select_page(self, name):
        self.cancel_wait()
        self.wizard.pack_forget()
        if self.cur_page and self.cur_page in self.pages:
            self.pages[self.cur_page].pack_forget()
        self.cur_page = name
        self.pages[name].pack(fill="both", expand=True)
        if name in ("Preparar", "Relatar"):
            self.save_btn.pack_forget()
            self.save_msg.configure(text="")
        elif not self.save_btn.winfo_manager():
            self.save_btn.pack(side="right", before=self.save_msg)
        if name == "Preparar":
            self.prep_refresh()
        self.page_title.configure(image="", text=t(name).upper())
        self.draw_sidebar()

    def draw_sidebar(self):
        """Menu lateral como o do jogo: o item ativo em dourado sobre a barra azul."""
        c = self.side
        if self._side_motion is not None:
            c.after_cancel(self._side_motion)
            self._side_motion = None
        c.delete("all")
        target = S(62 + PAGES.index(self.cur_page) * 54)
        start = self._side_pos if self._animate_ui and self._side_pos is not None and c.winfo_ismapped() else target
        if "side_panel" not in self._img:
            self._img["side_panel"] = tk.PhotoImage(data=ui_png(panel_png, S(self.SIDE_W), S(1200)))
            self._img["side_bar"] = tk.PhotoImage(data=ui_png(bar_png, S(self.SIDE_W - 24), S(46), alpha=190))
            w, h = S(self.SIDE_W - 24), S(50)
            self._img["side_hit"] = tk.PhotoImage(data=_png_rgba(w, h, bytes(4 * w * h)))
            self._img["side_hover"] = tk.PhotoImage(data=ui_png(bar_png, w, h, alpha=80))
        c.create_image(0, 0, image=self._img["side_panel"], anchor="nw")
        selection = c.create_image(S(10), start, image=self._img["side_bar"], anchor="w")
        for i, name in enumerate(PAGES):
            y, tag, on = S(62 + i * 54), f"pg_{i}", name == self.cur_page
            hover = None if on else c.create_image(S(10), y, image=self._img["side_hover"], anchor="w", state="hidden")
            c.create_image(S(10), y, image=self._img["side_hit"], anchor="w", tags=tag)
            c.create_text(S(30), y, text=t(name).upper(), anchor="w", font=("Segoe UI Black", 14),
                          fill=self.GOLD_HI if on else ("white" if name != "Online" else self.MUTE_C), tags=tag)

            def over(_e, on=True, hover=hover):
                c.configure(cursor="hand2" if on else "")
                if hover is not None:
                    c.itemconfigure(hover, state="normal" if on else "hidden")
            c.tag_bind(tag, "<Button-1>", lambda _e, n=name: self.select_page(n))
            c.tag_bind(tag, "<Enter>", over)
            c.tag_bind(tag, "<Leave>", lambda e, over=over: over(e, on=False))
        c.create_text(S(30), max(c.winfo_height(), S(120)) - S(22), anchor="w", text="LBP Karting PC port",
                      fill=self.OFF_C, font=("Segoe UI", 9), tags="ver")
        self._side_pos = target
        if self._animate_ui and start != target:
            begin = time.monotonic()

            def slide():
                fraction = min(1.0, (time.monotonic() - begin) / 0.12)
                self._side_pos = start + (target - start) * (1 - (1 - fraction) ** 3)
                c.coords(selection, S(10), self._side_pos)
                self._side_motion = c.after(15, slide) if fraction < 1 else None

            slide()

    # ------------------------------------------------------------ Gráficos / Áudio / Idioma
    def build_settings_page(self, page):
        f = self.pages[page]
        exe = core.play_exe()
        supported = core.exe_reads(exe, {s[5] for s in core.SETTINGS}) if exe else None
        f.columnconfigure(3, weight=1)
        r = 0
        for sec, key, label, opts, default, var in core.SETTINGS:
            if sec not in GROUPS[page]:
                continue
            cur = self.vals[(sec, key)]
            v = tk.StringVar(value=core.display_value(sec, key, cur, t))
            v.trace_add("write", self.mark_dirty)
            self.opt_vars[(sec, key)] = v
            ttk.Label(f, text=t(label)).grid(row=r, column=0, sticky="w", padx=8, pady=4)
            shown = [core.display_value(sec, key, o, t) for o in opts] if opts else None
            if (sec, key) == ("audio", "volume"):
                w = self.build_volume_bar(f, v)
            elif opts:
                w = ttk.Combobox(f, textvariable=v, values=shown, state="readonly", width=30 if page == "Idioma" else 24)
            else:
                w = ttk.Entry(f, textvariable=v, width=44)
            w.grid(row=r, column=1, sticky="w", padx=8)
            st = core.option_state(var, supported)
            palavra = self.STATE_WORDS.get(st, st)
            ttk.Label(f, text=t(palavra) if palavra else "", foreground=self.STATE_COLORS.get(st, self.MUTED),
                      font=("Segoe UI Semibold", 10)).grid(row=r, column=2, sticky="w", padx=8)
            r += 1
        if page == "Gráficos":
            tk.Frame(f, bg=self.LINE, height=1).grid(row=r, column=0, columnspan=4, sticky="we", padx=8, pady=(S(7), 0))
            r += 1
            for txt, style in (
                    ("Resolução interna e filtro: mais alto = mais nítido, exige uma placa de vídeo mais forte. "
                     "720p (1x) é o que os testes do port usam; 1440p e 4K ainda foram pouco testados no Karting.", "Muted.TLabel"),
                    ("Quadros por segundo: é um teto. Num PC mais fraco o jogo pode ficar abaixo dele.", "Muted.TLabel"),
                    ("Mostrar fps: o contador também aparece no título da janela. No jogo, F9 liga e desliga o painel "
                     "e F3 abre o menu do port (as mudanças de lá também ficam salvas aqui).", "Muted.TLabel"),
                    ("As opções de desempenho ficam em Avançado.", "Muted.TLabel")):
                ttk.Label(f, text=t(txt), style=style, wraplength=S(650), justify="left").grid(
                    row=r, column=0, columnspan=4, sticky="w", padx=8, pady=(8, 0))
                r += 1
        if page == "Áudio":
            ttk.Label(f, text=t("O volume vale na próxima partida; no jogo, o menu F3 também muda o volume."),
                      style="Muted.TLabel", wraplength=S(650)).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=10)
        if page == "Idioma":
            ttk.Label(f, text=t("Idioma do launcher")).grid(row=r, column=0, sticky="w", padx=8, pady=(14, 3))
            names = list(i18n.LANGS)
            cur = next(n for n in names if i18n.LANGS[n] == i18n.lang())
            self.ui_lang = tk.StringVar(value=cur)
            cb = ttk.Combobox(f, textvariable=self.ui_lang, values=names, state="readonly", width=24)
            cb.grid(row=r, column=1, sticky="w", padx=8, pady=(14, 3))
            cb.bind("<<ComboboxSelected>>", self.change_ui_lang)
            ttk.Label(f, text=t("O idioma do jogo vale na próxima partida (o jogo usa o idioma do sistema, se tiver esse texto). O do launcher troca na hora."),
                      style="Muted.TLabel", wraplength=S(650), justify="left").grid(row=r + 1, column=0, columnspan=4,
                                                                                    sticky="w", padx=8, pady=10)

    def change_ui_lang(self, *_):
        self.save_all()
        save_ui_language(i18n.LANGS[self.ui_lang.get()])
        self.restart = True
        self.destroy()

    # ------------------------------------------------------------ Controles (controles_ui do Karting)
    def build_controls(self):
        f = self.pages["Controles"]
        holder = tk.Frame(f, bg=self.BG)
        holder.pack(fill="both", expand=True, padx=6)
        self.page_controles(holder)

    # ------------------------------------------------------------ Relato e rede local
    def build_report(self):
        f = self.pages["Relatar"]
        ttk.Label(f, text=t("Relatar problema"), font=("Segoe UI Semibold", 14)).pack(anchor="w", pady=6)
        ttk.Label(f, text=t("Escolha uma categoria e descreva o que aconteceu. O arquivo fica no seu PC. Nenhum dado é enviado."),
                  wraplength=S(500), style="Muted.TLabel").pack(anchor="w", pady=6)
        types = report_form.TYPES
        category = ttk.Combobox(f, state="readonly", values=[t(label) for _, label, _ in types], width=34)
        category.pack(anchor="w", pady=6)
        questions = ttk.Frame(f)
        questions.pack(anchor="w")
        answers = {}
        def choose(*_):
            for child in questions.winfo_children():
                child.destroy()
            answers.clear()
            for row, (key, label, options) in enumerate(types[category.current()][2]):
                ttk.Label(questions, text=t(label)).grid(row=row, column=0, sticky="w", pady=3)
                cb = ttk.Combobox(questions, state="readonly", values=[t(x.replace("Na luta", "Na corrida").replace("Golpes e efeitos", "Itens e efeitos").replace("1.12", "1.20")) for x in options], width=32)
                cb.grid(row=row, column=1, sticky="w", padx=6)
                answers[key] = (cb, options)
        category.bind("<<ComboboxSelected>>", choose)
        category.current(len(types) - 1)
        choose()
        note = tk.Text(f, height=6, wrap="word", bg=self.BG2, fg=self.FG, insertbackground=self.FG)
        note.pack(fill="x", pady=8)
        def export():
            path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="Karting.txt")
            if not path:
                return
            data = {k: opts[cb.current()] for k, (cb, opts) in answers.items() if cb.current() >= 0}
            lines = report_form.report_lines(types[category.current()][0], data, "")
            lines = [line.replace("1.12", "1.20").replace("fight", "race").replace("attacks", "items") for line in lines[:-1]]
            lines.extend("> " + line for line in note.get("1.0", "end").strip()[:report_form.TEXT_MAX].splitlines())
            try:
                Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
            except OSError as exc:
                messagebox.showerror(t("Erro"), str(exc))
        ttk.Button(f, text=t("Salvar relato"), command=export).pack(anchor="w")

    def build_online(self):
        f = self.pages["Online"]
        ttk.Label(f, text=t("Para jogar com amigos, use ONLINE no menu inicial: a sala aparece sozinha, sem digitar IP."),
                  wraplength=S(510), justify="left").grid(row=0, columnspan=2, sticky="w", padx=8, pady=8)
        ttk.Label(f, text=t("Sem usar as salas"), font=("Segoe UI Semibold", 14)).grid(
            row=2, columnspan=2, sticky="w", padx=8, pady=(S(18), 8))
        for row, key, title in ((1, "nick", "Apelido"), (3, "servidor", "IP do amigo")):
            var = tk.StringVar(value=self.vals["online", key])
            self.opt_vars["online", key] = var
            var.trace_add("write", self.mark_dirty)
            ttk.Label(f, text=t(title)).grid(row=row, column=0, sticky="w", padx=8)
            ttk.Entry(f, textvariable=var, width=26).grid(row=row, column=1, sticky="w", padx=8, pady=6)
        host = tk.StringVar(value=self.vals["online", "hospedar"])
        host.trace_add("write", self.mark_dirty)
        self.opt_vars["online", "hospedar"] = host
        can_host = all((core.ROOT / path).is_file() for path in
                       ("net/server/lbpk_server/servidor_karting.py", "tools/online_dns_local.py"))
        ttk.Checkbutton(f, text=t("Hospedar neste PC"), variable=host, onvalue="sim", offvalue="nao",
                        state="normal" if can_host or host.get() == "sim" else "disabled").grid(
            row=4, column=1, sticky="w", padx=8, pady=8)
        if not can_host:
            ttk.Label(f, text=t("Este pacote não inclui o servidor para hospedar partidas."), style="Muted.TLabel").grid(
                row=7, columnspan=2, sticky="w", padx=8)
        ip = tk.StringVar(value="—")
        def detect():
            addr = online.pick_my_ip(online.local_ipv4s())
            self.ui(ip.set, addr or t("Não encontrado"))
        ttk.Button(f, text=t("Meu IP"), command=lambda: self.bg(detect)).grid(row=5, column=0, padx=8, sticky="w")
        ttk.Label(f, textvariable=ip).grid(row=5, column=1, padx=8, sticky="w")
        ttk.Label(f, text=t("Para receber amigos, ative a hospedagem e compartilhe seu IP do Radmin. Para entrar, desative a hospedagem e informe o IP do amigo. Para jogar offline, deixe o IP vazio e a hospedagem desligada."),
                  wraplength=S(510), style="Muted.TLabel").grid(row=6, columnspan=2, sticky="w", padx=8, pady=18)
        if hasattr(self, "nick_btn"):
            nick = self.opt_vars["online", "nick"]
            def update_name(*_):
                self.nick_btn.configure(text=nick.get().strip()[:16] or t("Apelido"))
            nick.trace_add("write", update_name)
            update_name()

    # ------------------------------------------------------------ Preparar (o fluxo do Karting: .pkg/.rap/RPCS3)
    def build_prep(self):
        f = self.pages["Preparar"]
        self.prep_head = ttk.Label(f, text="", font=("Segoe UI Semibold", 12), wraplength=S(640), justify="left")
        self.prep_head.pack(anchor="w", padx=8, pady=(0, 8))
        grid = ttk.Frame(f)
        grid.pack(fill="x", padx=8)
        self.rows = {}
        for i, (k, name) in enumerate((("game", "Jogo"), ("lic", "Licença"), ("pkgs", "Pacotes"))):
            ttk.Label(grid, text=t(name), style="Muted.TLabel", width=10).grid(row=i, column=0, sticky="w")
            v = ttk.Label(grid, text="…")
            v.grid(row=i, column=1, sticky="w", pady=1)
            self.rows[k] = v
        self.prep_why = ttk.Label(grid, text="", foreground="#ff7a6e", wraplength=S(640), justify="left")     # T-482: por que não serve
        self.prep_why.grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.prep_why.grid_remove()
        steps = tk.Frame(f, bg=self.BG2)
        steps.pack(fill="x", padx=8, pady=10)
        self.step_labels = {}
        for k in core.STEPS:
            row = tk.Frame(steps, bg=self.BG2)
            row.pack(fill="x", padx=10, pady=1)
            g = tk.Label(row, text=GLYPH[""], bg=self.BG2, fg=self.MUTED, font=("Segoe UI", 11, "bold"), width=2)
            g.pack(side="left")
            tk.Label(row, text=t(STEP_LABELS[k]), bg=self.BG2, fg=self.FG, font=("Segoe UI", 10)).pack(side="left")
            self.step_labels[k] = g
        btns = ttk.Frame(f)
        btns.pack(fill="x", padx=8)
        self.prep_btn = ttk.Button(btns, text=t("PREPARAR O JOGO"), style="Big.TButton", command=self.prep_go)
        ttk.Button(btns, text=t("Assistente"), command=self.show_wizard).pack(side="right")
        self.prep_btn.pack(side="left")
        for txt, cmd in (("Pasta do jogo…", self.pick_game), ("Licença .rap…", self.pick_rap), ("Pasta dos .pkg…", self.pick_pkg)):
            ttk.Button(btns, text=t(txt), style="Tool.TButton", command=cmd).pack(side="left", padx=(8, 0))
        self.prep_bar = ttk.Progressbar(f, mode="determinate", maximum=100)
        self.prep_bar.pack(fill="x", padx=8, pady=(10, 0))
        ttk.Label(f, text=t("Escolha a sua cópia do jogo no RPCS3 ou em arquivos PKG. O launcher confere a licença e monta o jogo neste PC. A primeira montagem leva de 30 a 60 minutos."),
                  style="Muted.TLabel", wraplength=S(640), justify="left").pack(anchor="w", padx=8, pady=(10, 0))
        self.prep_out = tk.Text(f, height=6, bg="#1b120c", fg="#eadcc2", relief="flat", font=("Consolas", 9),
                                state="disabled", highlightthickness=1, highlightbackground=self.LINE)
        self.prep_out.pack(fill="both", expand=True, padx=8, pady=(8, 0))

    def paint(self, k, state):
        lbl = getattr(self, "step_labels", {}).get(k)
        if lbl is not None and lbl.winfo_exists():
            lbl.config(text=GLYPH.get(state, "○"), fg={"ok": self.OK_C, "fail": "#ff7a6e", "run": self.GOLD}.get(state, self.MUTED))

    def on_step(self, k, state):
        self.step_state[k] = state
        self.ui(self.paint, k, state)

    def prep_ready(self):
        st = core.load_state()
        e = Path(st["elf"]) if st.get("elf") else None
        return bool(e and e.is_file() and core.known_elf(st.get("elf_sha256")))

    def prep_refresh(self):
        def work():
            try:
                found = core.discover(**self.over)
            except OSError:
                return
            self.ui(self._prep_show, found)
        self.bg(work)

    def _prep_show(self, found):
        self.found = found
        none = t("não encontrado")
        why = found.get("why") or {}
        bad = f"  ({t('não serve')})"
        if found.get("disc"):                          # T-484: a edição de disco (a ISO ou a pasta escolhida, ou a já montada)
            ver = core.game_info(found["games"][0])[1] if found["games"] else None
            self.rows["game"].config(text=f"{short(found['disc'])}  ({t('disco')}{', v' + ver if ver else ''})")
        elif found["games"]:
            _ok, ver, _l = core.game_info(found["games"][0])
            self.rows["game"].config(text=short(found["games"][0]) + (f"  (v{ver})" if ver else bad))
        else:
            self.rows["game"].config(text=none)
        self.rows["lic"].config(text=t("não precisa (disco)") if found.get("disc") else
                                short(found["raps"][0]) + (bad if "lic" in why else "") if found["raps"] else none)
        pk = found["pkgs"]
        only_ups = t("{u} atualizações").format(u=len(pk["updates"])) if found.get("disc") and pk["updates"] else None
        self.rows["pkgs"].config(text=only_ups or t("jogo {b} + {u} atualizações").format(b=len(pk["base"]), u=len(pk["updates"]))
                                 + (bad if "pkgs" in why else "") if (pk["base"] or pk["updates"]) else none)
        if why:                                        # cada motivo uma vez, na ordem das linhas
            self.prep_why.configure(text="\n".join(dict.fromkeys(t(why[k]) for k in ("game", "lic", "pkgs") if k in why)))
            self.prep_why.grid()
        else:
            self.prep_why.grid_remove()
        ready = self.prep_ready()
        if ready and not self.busy:
            for k in ("jogo", "atualizacao", "licenca", "elf"):
                self.paint(k, self.step_state.setdefault(k, "ok"))
        mode = core.play_mode()
        self.prep_head.configure(text=t("Pronto: o JOGAR usa o build do Dono.") if mode == "dono" else
                                 (t("Pronto para jogar.") if ready and mode else t("Falta preparar o jogo.")))
        self.prep_btn.configure(state="disabled" if self.busy else "normal")

    def pick_game(self):
        d = filedialog.askdirectory(title=t("Pasta do jogo…"))
        if d:
            self.over["game_dir"] = d
            self.prep_refresh()
            self.refresh_status()

    def pick_rap(self):
        p = filedialog.askopenfilename(filetypes=[("RAP", "*.rap")])
        if p:
            self.over["rap_path"] = p
            self.prep_refresh()

    def pick_pkg(self):
        d = filedialog.askdirectory()
        if d:
            self.over["pkg_dir"] = d
            self.prep_refresh()

    def ask_sony(self, chain, total):
        ev, ans = threading.Event(), []
        msg = t("O jogo não está na 1.20. Baixar {n} atualização(ões) da Sony ({mb:.0f} MB)?").format(
            n=len(chain), mb=total / 2 ** 20)
        self.ui(lambda: (ans.append(messagebox.askyesno(t(APP_TITLE), msg)), ev.set()))
        ev.wait()
        return ans[0]

    def ask_yes(self, msg):
        """Pergunta sim/não na thread da tela (T-317: instalar os programas do montar)."""
        ev, ans = threading.Event(), []
        self.ui(lambda: (ans.append(messagebox.askyesno(t(APP_TITLE), msg)), ev.set()))
        ev.wait()
        return ans[0]

    def prep_go(self):
        if self.busy or self.found is None:
            return
        self.busy = True
        self.step_state = {}
        for k in core.STEPS:
            self.paint(k, "")
        self.prep_btn.configure(text=t("Preparando…"), state="disabled")

        def prog(*a):
            v = a[0] if len(a) == 1 else (a[0] / (a[1] or 1))
            self.ui(lambda: self.prep_bar.config(value=max(0, min(100, v * 100))))

        def work():
            try:
                prepared = core.prepare(self.found, log=self.say, sony=self.ask_sony, step=self.on_step, progress=prog,
                             shader_progress=lambda n, m: prog(n, m), confirm=self.ask_yes)
                self.ui(self.st.update, prepared)
                self.say("Pronto para jogar.")
            except (core.LaunchError, OSError, ValueError) as e:
                msg = e.args[0] if isinstance(e, core.LaunchError) and e.args else str(e)       # str(e) perderia o molde do Msg
                self.say(f"{t('Erro')}: {t(msg)}")
            except Exception as e:                       # erro real na tela, nunca fechar calado
                self.say(f"{t('Erro')}: {type(e).__name__}: {e}")
            self.busy = False
            self.ui(lambda: (self.prep_btn.configure(text=t("PREPARAR O JOGO")), self.prep_refresh(), self.refresh_status()))
        self.bg(work)

    # ------------------------------------------------------------ Avançado
    def build_adv(self):
        f = self.pages["Avançado"]
        ttk.Label(f, text=t("Partida"), font=("Segoe UI Semibold", 12)).pack(anchor="w", padx=8, pady=(0, 4))
        self.adv_filmes = tk.BooleanVar(value=bool(self.st.get("com_filmes")))
        self.adv_save_novo = tk.BooleanVar(value=bool(self.st.get("save_novo")))
        for var, txt in ((self.adv_filmes, "Mostrar os filmes de abertura (padrão: pular)"),
                         (self.adv_save_novo, "Começar com save limpo na próxima partida (o save atual é guardado)")):
            if core.play_mode() != "dono":
                continue
            tk.Checkbutton(f, text=t(txt), variable=var, command=self.adv_changed, bg=self.BG, fg=self.FG,
                           selectcolor=self.BG2, activebackground=self.BG, activeforeground="white",
                           font=("Segoe UI", 10), anchor="w").pack(anchor="w", padx=8)
        row = ttk.Frame(f)
        row.pack(anchor="w", padx=8, pady=(6, 0))
        ttk.Label(row, text=t("Tempo máximo da partida (min)")).pack(side="left")
        self.adv_min = tk.StringVar(value=str(self.st.get("minutos", 240)))
        cb = ttk.Combobox(row, textvariable=self.adv_min, values=["60", "120", "240", "480"], state="readonly", width=6)
        cb.pack(side="left", padx=8)
        cb.bind("<<ComboboxSelected>>", lambda _e: self.adv_changed())
        mode = core.play_mode()
        if mode != "dono":
            row.pack_forget()
        info = {"dono": t("JOGAR abre o build-dono pelo scripts\\jogar_dono.ps1: vaga DONO da fila, save em work\\saves\\dono, cache EDAT em work\\edat_cache."),
                "direto": t("JOGAR abre o LBPKarting.exe desta pasta."),
                None: t("Nenhum exe do jogo nesta pasta ainda.")}[mode]
        ttk.Label(f, text=info, style="Muted.TLabel", wraplength=S(640), justify="left").pack(anchor="w", padx=8, pady=(6, 0))
        ver = core.build_version()
        if ver:
            ttk.Label(f, text=t("Build") + ": " + ver[:200], style="Muted.TLabel", wraplength=S(640),
                      justify="left").pack(anchor="w", padx=8, pady=(4, 0))
        perf = core.perf_env()
        ttk.Label(f, text=t("Chaves de desempenho que vão junto ({n}):").format(n=len(perf)) + " "
                  + ", ".join(f"{k}={v}" for k, v in sorted(perf.items())), style="Muted.TLabel", wraplength=S(640),
                  justify="left").pack(anchor="w", padx=8, pady=(4, 0))
        tk.Frame(f, bg=self.LINE, height=1).pack(fill="x", padx=8, pady=(10, 6))
        grid = ttk.Frame(f)
        grid.pack(anchor="w", padx=8)
        acts = (("Abrir a pasta de logs", self.open_logs), ("Abrir a pasta do port", lambda: self.open_dir(core.ROOT)),
                ("Adicionar DLC…", self.add_dlc), ("Procurar atualizações", self.check_updates),
                ("Refazer os shaders", self.redo_shaders), ("Abrir o port_settings.ini", lambda: self.open_dir(core.SETTINGS_FILE)))
        for i, (txt, cmd) in enumerate(acts):
            ttk.Button(grid, text=t(txt), command=cmd, width=28).grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 8), pady=3)
        ttk.Label(f, text=t("Mensagens"), style="Muted.TLabel").pack(anchor="w", padx=8, pady=(10, 2))
        self.out = tk.Text(f, height=8, bg="#1b120c", fg="#eadcc2", relief="flat", font=("Consolas", 9), state="disabled",
                           highlightthickness=1, highlightbackground=self.LINE)
        self.out.pack(fill="both", expand=True, padx=8, pady=(0, 6))

    def adv_changed(self):
        self.st["com_filmes"] = bool(self.adv_filmes.get())
        self.st["save_novo"] = bool(self.adv_save_novo.get())
        try:
            self.st["minutos"] = int(self.adv_min.get())
        except ValueError:
            pass
        self.mark_dirty()

    def open_dir(self, d):
        try:
            os.startfile(str(d))
        except (AttributeError, OSError) as e:
            self.log(f"{t('Erro')}: {e}")

    def open_logs(self):
        d = core.ROOT / "work" / "runs" if core.play_mode() == "dono" else core.logs_dir()
        d.mkdir(parents=True, exist_ok=True)
        self.open_dir(d)

    def add_dlc(self):
        import dlc_install
        paths = filedialog.askopenfilenames(filetypes=[("DLC", "*.pkg *.edat *.rap")])
        if not paths:
            return
        st = core.load_state()
        try:
            self.say(self.dlc_summary(dlc_install.install(paths, st.get("game_dir", ""), log=self.say)))
        except dlc_install.DlcError as e:
            self.say(f"{t('Erro')}: {t(e.base).format(**e.fields) if e.fields else t(e.base)}")

    @staticmethod
    def dlc_summary(res):
        n = len(res["ativadas"]["direitos"])
        txt = t("DLCs ativadas: {n} direito(s).").format(n=n) if n else t("Nenhum direito de DLC novo.")
        if res.get("pagos"):
            txt += " " + t("{n} comprada(s) sem .rap: escolha também o .rap.").format(n=len(res["pagos"]))
        return txt

    def check_updates(self):
        import updater

        if self.busy:
            return
        if not updater.assinatura.habilitada():
            messagebox.showinfo(t("Atualizar"), t("As atualizações assinadas ainda não estão disponíveis nesta versão."))
            return
        def work():
            try:
                info = updater.check_latest(core.ROOT, lang=i18n.lang())
                if not info:
                    self.ui(messagebox.showinfo, t("Atualizar"), t("Não foi possível consultar as atualizações."))
                elif not info["newer"]:
                    self.ui(messagebox.showinfo, t("Atualizar"), t("Você está na versão mais recente."))
                elif self.ask_yes(t("Instalar a atualização?") + " " + info["tag"] + "\n" + info["notes"]):
                    _, msg, rebuild = updater.run_github(core.ROOT, log=self.say)
                    self.ui(messagebox.showinfo, t("Atualizar"), t(msg) + "\n" + t("Reabra o launcher.") +
                            (" " + t("Prepare o jogo novamente.") if rebuild else ""))
            except (ValueError, OSError) as exc:
                self.ui(messagebox.showerror, t("Atualizar"), str(exc))
            finally:
                self.ui(setattr, self, "busy", False)
                self.ui(self._upd_idle)
        self.busy = True
        if self.chan_cb is not None:               # o canal não muda no meio de uma atualização
            self.chan_cb.state(["disabled"])
        self.home_upd_btn.configure(state="disabled")
        self.bg(work)

    def _upd_idle(self):
        if self.chan_cb is not None:
            self.chan_cb.state(["!disabled"])
        self.home_upd_btn.configure(state="normal")

    def redo_shaders(self):
        import shutil

        import shader_cache
        exe = core.play_exe() or core.exe_path()
        if core.play_mode() == "dono":
            self.say(t("O cache de shaders do build do Dono é cuidado pelos agentes (build-dono\\shadercache); nada foi apagado."))
            return
        shutil.rmtree(shader_cache.cache_dir(exe), ignore_errors=True)
        self.say("Biblioteca de shaders apagada; ela é refeita no próximo PREPARAR.")

    # ------------------------------------------------------------ JOGAR
    def open_online(self):
        """T-522: a janela das salas (procurar, criar, entrar por IP)."""
        old = getattr(self, "online_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return
        if self.proc is not None and self.proc.poll() is None:
            self.play_msg.configure(text=t("O jogo já está aberto (ou esperando a vaga)."))
            return
        w = self.online_win = salas_ui.JanelaOnline(self, t, S, self.play_room)
        w.update_idletasks()
        _ax, ay, _aw, ah = work_area(self)
        x = self.winfo_rootx() + (self.winfo_width() - w.winfo_reqwidth()) // 2
        y = max(ay, min(self.winfo_rooty(), ay + ah - w.winfo_reqheight() - S(36)))
        w.geometry(f"+{max(0, x)}+{y}")
        w.deiconify()

    def play_room(self, action, ip, nick, opcoes=None):
        self.opt_vars[salas.K_NICK].set(nick)
        self.show_home()
        self.play_solo((action, ip, opcoes or {}))

    def _room_settings(self, room):
        """Põe no ini a sala escolhida; no JOGAR do menu, devolve o que havia antes dela. False = não salvou."""
        st = dict(self.st)
        if room is None:
            new = salas.desfazer(self.vals, st)
        elif room[0] == "criar":
            new = salas.criar(self.vals, st)
        else:
            new = salas.entrar(self.vals, st, room[1])
        if st == self.st:
            return True
        self.st = st                                   # save_all grava os dois: o ini e o estado
        for k, v in new.items():
            self.opt_vars[k].set(core.display_value(k[0], k[1], v, t))
        return self.save_all()

    def play_solo(self, room=None):
        """JOGAR; com room = ("criar" | "entrar", IP, opções da sala), abre pela sala do ONLINE."""
        if self.proc is not None and self.proc.poll() is None:
            self.play_msg.configure(text=t("O jogo já está aberto (ou esperando a vaga)."))
            return
        # T-446: com o preparo ocupando os núcleos, o driver de vídeo pode deixar o jogo esperando (12 s numa corrida)
        if self.busy and not messagebox.askyesno(t("JOGAR"), t("O jogo ainda está sendo preparado. Se jogar agora, ele pode engasgar ou parar por alguns segundos. Jogar mesmo assim?")):
            return
        if self.dirty and not self.save_all():
            return
        if not self._room_settings(room):
            return
        self._room = room
        cmd = core.play_command(self.vals, self.st, keymap=controles_ui.keymap_path(core.USER_DIR), ui_lang=i18n.lang())
        if not cmd:
            self.play_msg.configure(text=t("Não achei o exe do jogo. Clique em PREPARAR O JOGO."))
            return
        if room and room[0] == "criar":
            cmd[1].update(salas.ambiente_da_sala(self.vals[salas.K_NICK], cmd[1], **room[2]))
        elif room:
            cmd[1].update(salas.ambiente_de_quem_entra(room[2].get("dono", "")))
        # T-467: quem entra na partida de um amigo confere antes se a versao dele combina (fora da janela: ate 2 s)
        addr = online_versao.endereco(self.vals)
        if addr:
            self.play_msg.configure(text=t("Conferindo a versão do seu amigo…"))
            nick = self.vals["online", "nick"].strip()
            self.proc = _Conferindo()                 # um segundo clique em JOGAR nao abre outro jogo
            self.bg(lambda: self.ui(self._play_checked, cmd, online_versao.pergunta(addr, nick)))
            return
        self._open_game(cmd)

    def _play_checked(self, cmd, answer):
        self.proc = None
        case, note = online_versao.aviso(answer, t)
        sala = answer.get("sala") or {}
        if sala.get("nome", "").lower() == self.vals[salas.K_NICK].strip().lower() != "":      # pela lista, a janela ja barrou
            self.play_msg.configure(text=t(salas_ui.NICK_IGUAL))
            return
        if self._room and not self._room[2] and sala.get("modo") == "pod":       # T-529: entrou pelo IP; so agora se sabe da sala
            porque = salas_ui.sem_pod(self.st)
            if porque:
                self.play_msg.configure(text=t(porque))
                return
            self._room = (*self._room[:2], {"dono": sala["nome"]})
            cmd[1].update(salas.ambiente_de_quem_entra(sala["nome"]))
        if case == "rede" and not messagebox.askyesno(t("Versões diferentes"), note + "\n\n" + t("Jogar mesmo assim?")):
            self.play_msg.configure(text=note)
            return
        self._open_game(cmd, note)

    def _open_game(self, cmd, note=""):
        argv, env, cwd = cmd
        logs = core.logs_dir()
        if self._room and salas.guarda_save(env=env) is False:
            note = f"{note}\n{t(salas_ui.SEM_COPIA)}" if note else t(salas_ui.SEM_COPIA)
        try:
            if core.play_mode() == "direto":            # T-317: /dev_hdd0 com a junção para o jogo e /dev_hdd1 limpo
                core.ready_dirs(env, dict(core.load_state(), **self.st).get("game_dir"))
            logs.mkdir(parents=True, exist_ok=True)
            out = open(logs / "last_run.log", "w", encoding="utf-8", errors="replace")
            self.proc = subprocess.Popen(argv, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT,
                                         stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            self.play_msg.configure(text=f"{t('Não deu para abrir o jogo')}: {e}")
            return
        if self.st.pop("save_novo", None):          # save limpo vale para UMA partida
            self.adv_save_novo.set(False)
            core.save_state(self.st)
        opening = t("Abrindo o jogo… Pode levar alguns segundos (a fila espera a vaga do Dono). Para sair, feche a janela do jogo.")
        if self._room:
            opening = t(salas_ui.no_jogo(self._room))
        self.play_msg.configure(text=f"{note}\n{opening}" if note else opening)
        self.refresh_status()
        self._host_poll = 0
        self._jogo, self._aberto, self._fw = porque.Jogo(logs / "last_run.log"), time.monotonic(), None
        self._play_poll = self.after(3000, self.poll_play)

    def _friends_versions(self):
        """Fora da janela: pergunta ao servidor deste PC quem entrou com outra versao e mostra."""
        if self._room:
            addr = self._room[1]
        else:
            addr = online.pick_my_ip(online.local_ipv4s())
            addr = addr if addr.startswith("26.") else "127.0.0.1"
        answer = online_versao.pergunta(addr)
        notes = online_versao.avisos_de_quem_hospeda(answer, t)
        if self._room and self._room[2].get("pod"):           # T-537: e por que o amigo ainda nao apareceu
            if self._fw is None:
                self._fw = porque.firewall()
            notes += porque.quem_cria(self._jogo.le(), answer, self._fw, time.monotonic() - self._aberto, t)
        if notes:
            self.ui(lambda: self.play_msg.configure(text="\n".join(notes)))

    def _why_not_joined(self):
        """T-537, fora da janela: quem entrou na sala de um amigo e ainda nao esta no pod dele le aqui o motivo."""
        answer = online_versao.pergunta(self._room[1], self.vals[salas.K_NICK].strip())
        notes = porque.quem_entra(self._jogo.le(), answer, time.monotonic() - self._aberto, t)
        if notes:
            self.ui(lambda: self.play_msg.configure(text="\n".join(notes)))

    def poll_play(self):
        self._play_poll = None
        if self.proc is None:
            return
        rc = self.proc.poll()
        if rc is None:
            self._play_poll = self.after(3000, self.poll_play)
            self._host_poll += 1
            if self._host_poll % 5 == 0 and self.vals["online", "hospedar"] == "sim":     # T-467: a cada 15 s, quem hospeda
                self.bg(self._friends_versions)
            elif self._host_poll % 5 == 0 and self._room and self._room[2].get("dono"):
                self.bg(self._why_not_joined)
            return
        self.proc = None
        self.play_msg.configure(text=t("O jogo fechou. Log: user\\logs\\last_run.log") if rc == 0 else
                                t("O jogo fechou com erro (código {c}). Veja user\\logs\\last_run.log.").format(c=rc))
        self.refresh_status()


class _Conferindo:
    """No lugar do processo do jogo enquanto a versao do amigo e conferida."""
    def poll(self):
        return None


def short(p, n=60):
    s = str(p).replace(str(Path.home()), "~")
    return s if len(s) <= n else s[:22] + "…" + s[-(n - 23):]


def snap(app, out):
    """Print SO da janela do launcher (PrintWindow: funciona com ela atras de outras; nunca captura a tela inteira)."""
    from PIL import Image
    app.update()
    hwnd = int(app.wm_frame(), 16)
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    r = ctypes.wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    hdc = u.GetWindowDC(hwnd)
    mdc = g.CreateCompatibleDC(hdc)
    bmp = g.CreateCompatibleBitmap(hdc, w, h)
    g.SelectObject(mdc, bmp)
    u.PrintWindow(hwnd, mdc, 2)                    # PW_RENDERFULLCONTENT
    buf = ctypes.create_string_buffer(w * h * 4)
    hdr = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    g.GetDIBits(mdc, bmp, 0, h, buf, hdr, 0)
    Image.frombuffer("RGBA", (w, h), buf.raw, "raw", "BGRA", 0, 1).convert("RGB").save(out)
    g.DeleteObject(bmp)
    g.DeleteDC(mdc)
    u.ReleaseDC(hwnd, hdc)
    app.destroy()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", choices=("pt", "en"))
    ap.add_argument("--page", choices=PAGES)
    ap.add_argument("--print", dest="shot")
    a = ap.parse_args(argv)
    lock = core.single_instance()
    if lock is None and not a.shot:
        return 0                                   # já há um launcher desta pasta aberto
    page = a.page
    while True:
        i18n.set_lang(a.lang or ui_language())
        app = Launcher(page)
        if a.shot:
            app.after(2500, lambda: snap(app, a.shot))
        app.mainloop()
        if not app.restart or a.shot:
            break
        page, a.lang = "Idioma", None
    return 0


if __name__ == "__main__":
    sys.exit(main())
