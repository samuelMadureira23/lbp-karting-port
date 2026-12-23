"""Mapas do Karting e tabelas de remapeamento do núcleo compartilhado."""
import tkinter as tk
from tkinter import ttk
from pathlib import Path

import controls
import core
import nucleo
from nucleo import ui_deck
from i18n import t

PAGE = "controles"
SETTINGS_NAME = "port_settings.ini"
KEYMAP_NAME = "keymap.ini"
SHOW = ("auto", "ds4", "ds5", "xbox")


def settings_path(user_dir):
    return Path(user_dir) / SETTINGS_NAME


def keymap_path(user_dir):
    return Path(user_dir) / KEYMAP_NAME


def read_type(path):
    """`[controles] tipo` do ini (auto se faltar ou fora da lista)."""
    import configparser

    cp = configparser.ConfigParser()
    try:
        cp.read(path, encoding="utf-8")
    except configparser.Error:
        return "auto"
    if cp.has_section("controles"):
        v = (cp.get("controles", "tipo", fallback="auto") or "auto").strip().lower()
        if v in controls.TYPES:
            return v
    return "auto"


def write_settings(path, kind, mapping):
    """Grava [controles] tipo e [controle] (so o que difere do padrao) PRESERVANDO o resto do ini (T-312: agora e o
    port_settings.ini da raiz, o mesmo das opcoes de video e do menu F3; antes o arquivo inteiro era reescrito)."""
    import configparser

    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8-sig")
    except (configparser.Error, UnicodeError):
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
    if not cp.has_section("controles"):
        cp.add_section("controles")
    cp.set("controles", "tipo", kind)
    if cp.has_section("controle"):
        cp.remove_section("controle")
    sec = controls.map_section(mapping)
    if sec:
        cp.add_section("controle")
        for f, ph in sec.items():
            cp.set("controle", f, ph)
    import io
    buf = io.StringIO()
    cp.write(buf)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(buf.getvalue(), encoding="utf-8")
    tmp.replace(path)


def S(n):
    from launcher import S as scale
    return scale(n)


class _SharedControls:
    ROW_A, ROW_B, SEL_C = "#3d2b1e", "#342418", "#915313"
    HOVER_C, MUTE_C = "#654326", "#d9c6a5"

    nucleo.carregar_na_classe(globals(), locals(), "launcher_jogadores")
    nucleo.carregar_na_classe(globals(), locals(), "launcher_teclado")
    nucleo.carregar_na_classe(globals(), locals(), "launcher_controles")


class ControlesPage(_SharedControls):
    def page_controles(self, f):
        self.ctrl_map = controls.load_map(self.storage())
        self.original_map = dict(self.ctrl_map)
        self.kb_path = keymap_path(core.USER_DIR)
        exe = core.play_exe()
        ref = exe.parent / "keymap.ini" if exe else None
        if not ref or not ref.is_file():
            ref = core.ROOT / "src" / "lbpk" / "keymap.ini"
        self.kb_default = controls.load_keyboard(ref)
        self.kb = controls.load_keyboard(self.kb_path) if self.kb_path.is_file() else self.kb_default
        self.ctrl_table, self.ctrl_wait, self.kb_dirty = "controle", None, False
        self.player_detecting = self._player_det_id = self._player_det = None
        self.pad_reader = controls.PadReader()
        self.detected = controls.pick_pad_type(controls.detect_pads(self.pad_reader))
        top = ttk.Frame(f)
        top.pack(fill="x", padx=8, pady=4)
        ttk.Label(top, text=t("Tipo de controle")).pack(side="left")
        self.type_var = tk.StringVar(value=core.display_value("controles", "tipo", self.vals["controles", "tipo"], t))
        self.opt_vars["controles", "tipo"] = self.type_var
        self.type_var.trace_add("write", self.mark_dirty)
        kinds = [core.display_value("controles", "tipo", k, t) for k in SHOW]
        cb = ttk.Combobox(top, textvariable=self.type_var, values=kinds, state="readonly", width=19)
        cb.pack(side="left", padx=8)
        cb.bind("<<ComboboxSelected>>", lambda _: self.set_ctrl_table("controle"))
        ttk.Button(top, text=t("Detectar"), command=self.detect).pack(side="left")
        bar = self._table_bar = ttk.Frame(f)
        bar.pack(fill="x", padx=8, pady=(S(8), S(6)))
        ttk.Label(bar, text=t("Botões de")).pack(side="left")
        self.table_btns = {}
        for key, label in (("controle", "Controle"), ("teclado", "Teclado")):
            btn = tk.Label(bar, text=t(label), font=ui_deck.ui_font(10, "semibold", root=self),
                           padx=S(14), pady=S(3), cursor="hand2")
            btn.pack(side="left", padx=(S(10) if key == "controle" else S(2), 0))
            btn.bind("<Button-1>", lambda _, k=key: self.set_ctrl_table(k))
            ui_deck.make_focusable_link(btn, lambda k=key: self.set_ctrl_table(k), bg=self.BG)
            self.table_btns[key] = btn
        ttk.Button(bar, text=t("Padrão"), command=self.reset_controls).pack(side="right")
        self.ctrl_list = tk.Frame(f, bg=self.BG)
        self.ctrl_list.pack(fill="both", expand=True, padx=8)
        for col in (0, 1):
            self.ctrl_list.columnconfigure(col, weight=1, uniform="controls")
        self.ctrl_list.bind("<Configure>", self._layout_ctrl_cols)
        self.ctrl_hint = ttk.Label(f, style="Muted.TLabel", wraplength=S(510), justify="left")
        self.ctrl_hint.pack(fill="x", padx=8, pady=6)
        self.build_ctrl_list()
        self._pad_id = self.after(40, self.poll_pad)

    def names_kind(self):
        kind = core.stored_value("controles", "tipo", self.type_var.get(), t)
        return (self.detected if kind == "auto" else kind) or "xbox"

    def detect(self):
        self.pad_reader = controls.PadReader()
        self.detected = controls.pick_pad_type(controls.detect_pads(self.pad_reader))
        self.type_var.set(core.display_value("controles", "tipo", self.detected, t))
        self.set_ctrl_table("controle")
        if self.detected == "auto":
            self.ctrl_hint.configure(text=t("Nenhum controle detectado."))

    def _pad_name(self, kind, phys):
        name = super()._pad_name(kind, phys)
        return t(name) if name == "Exibir" else name

    @staticmethod
    def func_name(fn):
        if fn in controls.ARROWS:
            return t("Direcional") + " " + controls.ARROWS[fn]
        if fn in ("cross", "r2"):
            return t("Acelerar") + " · " + controls.PS3_NAMES[fn]
        if fn == "start":
            return t("Pausa")
        return controls.PS3_NAMES[fn]

    def value_font(self, text):
        if text in self.PS_SYMBOLS:
            return ui_deck.symbol_font(11, root=self)
        return ui_deck.ui_font(11, "semibold", root=self)

    def reset_controls(self):
        self.cancel_wait()
        if self.ctrl_table == "teclado":
            self.kb, self.kb_dirty = self.kb_default, True
        else:
            self.ctrl_map = dict(controls.DEFAULT_MAP)
        self.mark_dirty()
        self.build_ctrl_list()

    def save_controls(self, kind):
        if self.ctrl_map != self.original_map:
            write_settings(self.storage(), kind, self.ctrl_map)
            self.original_map = dict(self.ctrl_map)
        if self.kb_dirty:
            controls.save_keyboard(self.kb_path, self.kb)
            self.kb_dirty = False
