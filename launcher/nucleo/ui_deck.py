"""T-1062: helpers de legibilidade, diálogos redimensionáveis, dica Z:\\ no Wine e navegação por teclado/controle.

Mantém o visual original no Windows (Segoe UI / Consolas) e resolve o que quebra no Steam Deck (7" 1280x800, Wine/Proton):
- fontes mínimas >= 10 pt com fallback real (mantendo negrito em Semibold/Black e monoespaçada em Consolas);
- diálogos que sempre cabem na área útil (ex. 1280x800) e podem redimensionar, com rolagem quando necessário;
- dica curta de caminhos Linux/Deck (Z:\\home\\deck e Z:\\run\\media) nos seletores de arquivo sob Wine;
- foco visível e navegação básica por setas/Tab/Enter/Esc (Steam Input) sem alterar o comportamento do mouse.
"""
import ctypes
import ctypes.wintypes
import os
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import core
from i18n import t

MIN_FONT_PT = 10
FOCUS_COLOR = "#8bbcff"
FOCUS_GOLD = "#ffffff"

UI_FALLBACKS = ("Segoe UI", "Liberation Sans", "DejaVu Sans", "Noto Sans", "Ubuntu", "Tahoma", "Arial")
MONO_FALLBACKS = ("Consolas", "Cascadia Mono", "Liberation Mono", "DejaVu Sans Mono", "Noto Sans Mono", "Courier New")
SYMBOL_FALLBACKS = ("Segoe UI Symbol", "DejaVu Sans", "Liberation Sans", "Symbol")

WINE_HINT_TEXT = "Steam Deck / Linux: sua pasta pessoal aparece em Z:\\home\\deck e o cartão SD em Z:\\run\\media."
WINE_TITLE_HINT = "Deck/Linux: Z:\\home\\deck · SD: Z:\\run\\media"

_FAM_CACHE = {}


def clear_font_cache():
    _FAM_CACHE.clear()


def available_families(root=None):
    """Mapa {nome_minúsculo: nome_exato} das fontes disponíveis no Tk (vazio sem Tk ativo)."""
    key = None
    if root is not None:
        try:
            key = str(root.tk)
        except Exception:
            key = id(root)
    else:
        default = tk._default_root
        if default is not None:
            try:
                key = str(default.tk)
                root = default
            except Exception:
                key = id(default)
    if key is not None and key in _FAM_CACHE:
        return _FAM_CACHE[key]
    try:
        names = tkfont.families(root)
    except (tk.TclError, RuntimeError, AttributeError):
        return {}
    mapping = {}
    for name in names:
        low = name.lower()
        if low not in mapping:
            mapping[low] = name
    if key is not None and mapping:
        _FAM_CACHE[key] = mapping
    return mapping


def _pick_family(candidates, avail, named_fallback, default_name, root=None):
    for cand in candidates:
        found = avail.get(cand.lower())
        if found:
            return found
    try:
        fam = tkfont.nametofont(named_fallback, root=root).actual("family")
        if fam:
            return fam
    except (tk.TclError, RuntimeError, AttributeError):
        pass
    return default_name


def ui_font(size, weight="normal", *, mono=False, symbol=False, underline=False,
            min_pt=MIN_FONT_PT, families=None, root=None):
    """Devolve tupla de fonte do Tk respeitando tamanho mínimo (>= 10 pt) e fallback quando Segoe UI/Consolas não existe."""
    if size > 0:
        size = max(int(min_pt), int(size))
    else:
        size = int(size)
    if families is None:
        avail = available_families(root)
    else:
        avail = {f.lower(): f for f in families}
    styles = []
    if mono:
        family = _pick_family(MONO_FALLBACKS, avail, "TkFixedFont", "Courier", root=root)
        if weight in ("bold", "semibold", "black"):
            styles.append("bold")
    elif symbol:
        family = _pick_family(SYMBOL_FALLBACKS, avail, "TkDefaultFont", "TkDefaultFont", root=root)
        if weight in ("bold", "semibold", "black"):
            styles.append("bold")
    else:
        if weight == "black" and "segoe ui black" in avail:
            family = avail["segoe ui black"]
        elif weight == "semibold" and "segoe ui semibold" in avail:
            family = avail["segoe ui semibold"]
        else:
            family = _pick_family(UI_FALLBACKS, avail, "TkDefaultFont", "TkDefaultFont", root=root)
            if weight in ("bold", "semibold", "black"):
                styles.append("bold")
    if underline:
        styles.append("underline")
    return (family, size, " ".join(styles)) if styles else (family, size)


def mono_font(size=10, weight="normal", **kw):
    return ui_font(size, weight, mono=True, **kw)


def symbol_font(size=11, **kw):
    return ui_font(size, symbol=True, **kw)


def apply_base_fonts(root, families=None):
    """Garante que as fontes padrão do Tk (que no Wine nascem em 8-9 pt) fiquem >= 10 pt com família disponível."""
    ui_fam = ui_font(MIN_FONT_PT, families=families, root=root)[0]
    mono_fam = mono_font(MIN_FONT_PT, families=families, root=root)[0]
    ui_names = ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                "TkCaptionFont", "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont")
    for name in ui_names:
        try:
            f = tkfont.nametofont(name, root=root)
            cur = int(f.cget("size"))
            new_size = max(MIN_FONT_PT, abs(cur)) if cur >= 0 else -max(MIN_FONT_PT, abs(cur))
            f.configure(family=ui_fam, size=new_size)
        except (tk.TclError, ValueError, RuntimeError):
            pass
    try:
        ff = tkfont.nametofont("TkFixedFont", root=root)
        cur = int(ff.cget("size"))
        new_size = max(MIN_FONT_PT, abs(cur)) if cur >= 0 else -max(MIN_FONT_PT, abs(cur))
        ff.configure(family=mono_fam, size=new_size)
    except (tk.TclError, ValueError, RuntimeError):
        pass


# ------------------------------------------------------------ dica de caminhos Linux / Steam Deck (Wine)
def show_wine_path_hint(wine=None):
    """True sob Wine/Proton ou quando PORT_SHOW_DECK_HINT=1 (útil para testes e capturas)."""
    if wine is not None:
        return bool(wine)
    flag = os.environ.get("PORT_SHOW_DECK_HINT", "").strip().lower()
    if flag in ("1", "true", "sim", "yes"):
        return True
    if flag in ("0", "false", "nao", "no"):
        return False
    return bool(core.running_under_wine())


def wine_path_hint():
    return t(WINE_HINT_TEXT)


def picker_title(title, wine=None):
    """Anexa a dica curta de Z:\\home\\deck e Z:\\run\\media ao título do seletor quando rodando sob Wine."""
    if not show_wine_path_hint(wine):
        return title
    hint = t(WINE_TITLE_HINT)
    if hint in title or "Z:\\home\\deck" in title:
        return title
    return f"{title} — {hint}"


def normalize_wine_path(path, wine=None):
    """Sob Wine, converte caminho POSIX colado (/home/deck/... ou /run/media/...) para Z:\\... sem tocar em UNC ou C:\\."""
    text = (path or "").strip()
    if not text or not show_wine_path_hint(wine):
        return text
    if text.startswith("/") and not text.startswith("//"):
        return "Z:" + text.replace("/", "\\")
    return text


def make_wine_hint_label(parent, bg, fg, *, wraplength=680, wine=None):
    """Cria um rótulo discreto com a dica Z:\\ quando rodando sob Wine; fora do Wine devolve None."""
    if not show_wine_path_hint(wine):
        return None
    return tk.Label(parent, text=wine_path_hint(), bg=bg, fg=fg, font=ui_font(10, root=parent),
                    justify="left", anchor="w", wraplength=wraplength)


# ------------------------------------------------------------ diálogos que cabem em 1280x800 e redimensionam
def work_area_for(widget):
    """(x, y, w, h) da área útil da tela (sem barra de tarefas no Windows)."""
    try:
        r = ctypes.wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):
            if r.right > r.left and r.bottom > r.top:
                return r.left, r.top, r.right - r.left, r.bottom - r.top
    except (AttributeError, OSError):
        pass
    return 0, 0, widget.winfo_screenwidth(), widget.winfo_screenheight()


def fit_dialog_geometry(req_w, req_h, parent_box, area, *, min_w=520, min_h=360, title_h=36, margin=16):
    """Calcula (w, h, x, y, mw, mh) garantindo que o diálogo caiba em `area` (ex. 1280x800) e fique visível."""
    ax, ay, aw, ah = area
    max_w = max(240, aw - margin)
    max_h = max(200, ah - title_h - margin)
    mw = min(max(240, int(min_w)), max_w)
    mh = min(max(200, int(min_h)), max_h)
    w = max(mw, min(int(req_w), max_w))
    h = max(mh, min(int(req_h), max_h))
    px, py, pw, ph = parent_box
    if pw > 1 and ph > 1:
        x = px + (pw - w) // 2
        y = py + (ph - h) // 3
    else:
        x = ax + (aw - w) // 2
        y = ay + (ah - h - title_h) // 2
    x = max(ax, min(x, ax + aw - w))
    y = max(ay, min(y, ay + ah - h - title_h))
    return w, h, x, y, mw, mh


def fit_dialog(win, parent, req_w=None, req_h=None, *, min_w=520, min_h=360, scale=lambda n: n,
               resizable=True, keep_user_size=False):
    """Ajusta tamanho, minsize e posição de um Toplevel para caber na tela (inclusive 1280x800) e redimensionar."""
    win.update_idletasks()
    area = work_area_for(parent if parent is not None else win)
    if keep_user_size and win.winfo_width() > 1 and win.winfo_height() > 1:
        rw = max(win.winfo_width(), req_w or win.winfo_reqwidth())
        rh = max(win.winfo_height(), req_h or win.winfo_reqheight())
    else:
        rw = req_w if req_w is not None else win.winfo_reqwidth()
        rh = req_h if req_h is not None else win.winfo_reqheight()
    try:
        pbox = (parent.winfo_rootx(), parent.winfo_rooty(), parent.winfo_width(), parent.winfo_height())
    except (AttributeError, tk.TclError):
        pbox = (0, 0, 0, 0)
    w, h, x, y, mw, mh = fit_dialog_geometry(
        rw, rh, pbox, area,
        min_w=scale(min_w), min_h=scale(min_h), title_h=scale(38), margin=scale(16),
    )
    if resizable:
        win.resizable(True, True)
    win.minsize(mw, mh)
    win.geometry(f"{w}x{h}+{x}+{y}")
    return w, h, x, y


class ScrollBox(tk.Frame):
    """Moldura com rolagem vertical automática (barra só aparece quando o conteúdo passa da altura)."""

    def __init__(self, master, bg, scale=lambda n: n):
        self.outer = tk.Frame(master, bg=bg)
        self.S = scale
        self.canvas = tk.Canvas(self.outer, highlightthickness=0, bd=0, bg=bg)
        self.bar = ttk.Scrollbar(self.outer, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._sb)
        self.canvas.pack(side="left", fill="both", expand=True)
        super().__init__(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self, anchor="nw")
        self.bind("<Configure>", lambda _e: self._fit())
        self.canvas.bind("<Configure>", lambda e: (self.canvas.itemconfigure(self._win, width=e.width), self._fit()))
        self.outer.bind("<Enter>", self._bind_wheel)
        self.outer.bind("<Leave>", self._unbind_wheel)

    def _bind_wheel(self, _e=None):
        top = self.outer.winfo_toplevel()
        top.bind("<MouseWheel>", self._wheel, add="+")

    def _unbind_wheel(self, _e=None):
        try:
            top = self.outer.winfo_toplevel()
            top.unbind("<MouseWheel>")
        except tk.TclError:
            pass

    def _sb(self, lo, hi):
        self.bar.set(lo, hi)
        if float(lo) <= 0.0 and float(hi) >= 1.0:
            self.bar.pack_forget()
        elif not self.bar.winfo_manager():
            self.bar.pack(side="right", fill="y", before=self.canvas)

    def _content_h(self):
        box = self.canvas.bbox("all")
        return max(self.winfo_reqheight(), box[3] if box else 0)

    def _fit(self):
        self._wrap_labels()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        if self._content_h() <= max(1, self.canvas.winfo_height()):
            self.canvas.yview_moveto(0)

    def _wrap_labels(self):
        width = self.canvas.winfo_width()
        if width <= 1 or not self.winfo_ismapped():
            return
        orig = self.__dict__.setdefault("_wrap_orig", {})
        base = self.winfo_rootx()
        stack = list(self.winfo_children())
        while stack:
            w = stack.pop()
            if isinstance(w, tk.Toplevel):
                continue
            stack.extend(w.winfo_children())
            try:
                cur = int(w.winfo_fpixels(w.cget("wraplength")))
            except (tk.TclError, ValueError):
                continue
            key = str(w)
            if key not in orig:
                if cur < self.S(260):
                    continue
                orig[key] = cur
            want = max(self.S(180), min(orig[key], width - max(0, w.winfo_rootx() - base) - self.S(16)))
            if want != cur:
                w.configure(wraplength=want)

    def _wheel(self, e):
        try:
            if not self.canvas.winfo_exists():
                return
            if self._content_h() > self.canvas.winfo_height():
                self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")
        except tk.TclError:
            pass

    def see_widget(self, widget):
        """Rola para manter `widget` visível ao navegar pelo teclado/controle."""
        try:
            total = self._content_h()
            view_h = self.canvas.winfo_height()
            if total <= view_h or view_h <= 1:
                return
            wy = widget.winfo_rooty() - self.winfo_rooty()
            wh = max(1, widget.winfo_height())
            top_frac, bot_frac = self.canvas.yview()
            vis_top, vis_bot = top_frac * total, bot_frac * total
            pad = self.S(16)
            if wy - pad < vis_top:
                self.canvas.yview_moveto(max(0.0, (wy - pad) / total))
            elif wy + wh + pad > vis_bot:
                self.canvas.yview_moveto(min(1.0, (wy + wh + pad - view_h) / total))
        except tk.TclError:
            pass

    def pack(self, **kw):
        self.outer.pack(**kw)

    def pack_forget(self):
        self.outer.pack_forget()

    def grid(self, **kw):
        self.outer.grid(**kw)

    def grid_remove(self):
        self.outer.grid_remove()

    def winfo_manager(self):
        return self.outer.winfo_manager()


# ------------------------------------------------------------ foco visível e navegação por teclado / controle
_ARROW_NAV_CLASSES = ("TButton", "Button", "Checkbutton", "Radiobutton")


def focus_style(widget, bg, color=FOCUS_COLOR, thickness=2):
    """Borda de foco visível sem alterar a aparência quando o widget não está focado."""
    try:
        widget.configure(highlightthickness=thickness, highlightbackground=bg, highlightcolor=color)
    except tk.TclError:
        pass
    return widget


def make_focusable_link(widget, command, *, bg=None, focus_color=FOCUS_COLOR):
    """Torna um rótulo clicável acessível via Tab/Enter/Espaço sem mexer no clique do mouse."""
    try:
        widget.configure(takefocus=True)
        if bg is not None:
            widget.configure(highlightthickness=1, highlightbackground=bg, highlightcolor=focus_color)
    except tk.TclError:
        pass

    def act(_e=None):
        command()
        return "break"

    widget.bind("<Return>", act, add="+")
    widget.bind("<space>", act, add="+")
    return widget


def _is_focusable(w):
    try:
        if not w.winfo_exists() or not w.winfo_ismapped() or not w.winfo_viewable():
            return False
    except tk.TclError:
        return False
    cls = w.winfo_class()
    if cls in ("Frame", "TFrame", "Label", "TLabel", "Scrollbar", "TScrollbar", "TProgressbar", "Toplevel", "Tk"):
        # Label só entra se takefocus estiver explicitamente ligado (ex. link)
        try:
            tf = str(w.cget("takefocus"))
            if cls not in ("Label", "TLabel") or tf not in ("1", "true", "True"):
                return False
        except tk.TclError:
            return False
    else:
        try:
            tf = str(w.cget("takefocus"))
            if tf in ("0", "false", "False"):
                return False
        except tk.TclError:
            pass
    try:
        if str(w.cget("state")) == "disabled":
            return False
    except tk.TclError:
        pass
    if isinstance(w, ttk.Widget):
        try:
            if w.instate(["disabled"]):
                return False
        except tk.TclError:
            pass
    return True


def focusable_widgets(container):
    """Lista ordenada dos widgets focáveis e visíveis dentro de `container` (sem entrar em Toplevels filhos)."""
    out = []

    def walk(node):
        for child in node.winfo_children():
            if isinstance(child, tk.Toplevel):
                continue
            if _is_focusable(child):
                out.append(child)
            walk(child)

    walk(container)
    return out


def scroll_into_view(widget):
    """Se `widget` está dentro de um ScrollBox ou _ScrollPage (Canvas com scrollregion), rola até ele ficar visível."""
    cur = widget
    while cur is not None:
        if isinstance(cur, ScrollBox):
            cur.see_widget(widget)
            return
        if hasattr(cur, "canvas") and hasattr(cur, "_content_h") and isinstance(cur.canvas, tk.Canvas):
            try:
                total = cur._content_h()
                view_h = cur.canvas.winfo_height()
                if total > view_h > 1:
                    wy = widget.winfo_rooty() - cur.winfo_rooty()
                    wh = max(1, widget.winfo_height())
                    top_frac, bot_frac = cur.canvas.yview()
                    vis_top, vis_bot = top_frac * total, bot_frac * total
                    if wy - 16 < vis_top:
                        cur.canvas.yview_moveto(max(0.0, (wy - 16) / total))
                    elif wy + wh + 16 > vis_bot:
                        cur.canvas.yview_moveto(min(1.0, (wy + wh + 16 - view_h) / total))
            except tk.TclError:
                pass
            return
        cur = getattr(cur, "master", None)


def move_focus(widget, direction):
    """Move o foco para o controle visível mais próximo em `direction` ('Left'|'Right'|'Up'|'Down'), com fallback sequencial."""
    try:
        top = widget.winfo_toplevel()
    except tk.TclError:
        return None
    items = focusable_widgets(top)
    if len(items) <= 1 or widget not in items:
        return None
    try:
        wx = widget.winfo_rootx() + widget.winfo_width() / 2.0
        wy = widget.winfo_rooty() + widget.winfo_height() / 2.0
    except tk.TclError:
        return None

    best, best_score = None, None
    for cand in items:
        if cand is widget:
            continue
        try:
            cx = cand.winfo_rootx() + cand.winfo_width() / 2.0
            cy = cand.winfo_rooty() + cand.winfo_height() / 2.0
        except tk.TclError:
            continue
        dx, dy = cx - wx, cy - wy
        if direction == "Right" and dx > 4:
            primary, perp = dx, abs(dy)
        elif direction == "Left" and dx < -4:
            primary, perp = -dx, abs(dy)
        elif direction == "Down" and dy > 4:
            primary, perp = dy, abs(dx)
        elif direction == "Up" and dy < -4:
            primary, perp = -dy, abs(dx)
        else:
            continue
        # Penaliza desalinhamento no eixo perpendicular para preferir itens na mesma linha/coluna
        score = primary + perp * 2.5
        if best is None or score < best_score:
            best, best_score = cand, score

    if best is None:
        idx = items.index(widget)
        step = 1 if direction in ("Right", "Down") else -1
        best = items[(idx + step) % len(items)]
    try:
        best.focus_set()
        scroll_into_view(best)
    except tk.TclError:
        return None
    return best


def _invoke_focused(event):
    w = event.widget
    try:
        if isinstance(w, ttk.Widget) and w.instate(["disabled"]):
            return "break"
        if str(w.cget("state")) == "disabled":
            return "break"
    except tk.TclError:
        pass
    try:
        w.invoke()
    except (tk.TclError, AttributeError):
        return None
    return "break"


def install_keyboard_nav(root):
    """Ativa Enter nos botões/checks/radios e navegação por setas entre controles, sem interferir em digitação ou mouse."""
    if getattr(root, "_deck_nav_installed", False):
        return
    root._deck_nav_installed = True
    for cls in _ARROW_NAV_CLASSES:
        root.bind_class(cls, "<Return>", _invoke_focused, add="+")
        for d in ("Left", "Right", "Up", "Down"):
            root.bind_class(cls, f"<{d}>", lambda e, d=d: (move_focus(e.widget, d), "break")[1], add="+")
    # Entry: setas esquerda/direita movem o cursor; cima/baixo mudam de campo
    for cls in ("TEntry", "Entry", "TScale"):
        for d in ("Up", "Down"):
            root.bind_class(cls, f"<{d}>", lambda e, d=d: (move_focus(e.widget, d), "break")[1], add="+")
    # Combobox: cima/baixo trocam a opção; esquerda/direita mudam de controle na linha
    for d in ("Left", "Right"):
        root.bind_class("TCombobox", f"<{d}>", lambda e, d=d: (move_focus(e.widget, d), "break")[1], add="+")
    root.bind_all("<FocusIn>", lambda e: scroll_into_view(e.widget), add="+")
