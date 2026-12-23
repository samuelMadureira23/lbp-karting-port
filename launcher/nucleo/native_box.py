"""T-980: a caixa de aviso do Windows (a mesma do aviso dos 120 Hz: messagebox.showwarning), so que com os botoes escritos pelo
launcher. O Windows nao deixa escolher o texto dos botoes: um gancho WH_CBT, so na thread da caixa e so ate ela abrir, troca os
nomes e ajusta a largura. Roda numa thread propria (o launcher continua vivo; chamar a caixa pela thread do Tk derruba o Python)."""
import ctypes
import os
import threading
from ctypes import wintypes as W

IDCANCEL, IDYES, IDNO, IDTEXT = 2, 6, 7, 0xFFFF
YESNOCANCEL, WARNING, DEF2 = 3, 0x30, 0x100
WM_CLOSE, WM_GETFONT, BM_CLICK = 0x10, 0x31, 0xF5
TIMER = ctypes.WINFUNCTYPE(None, ctypes.c_void_p, W.UINT, ctypes.c_size_t, W.DWORD) if os.name == "nt" else None
PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, W.WPARAM, W.LPARAM) if os.name == "nt" else None


def _api():
    u, g = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("gdi32")
    u.SetWindowsHookExW.restype = u.GetDlgItem.restype = u.GetDC.restype = g.SelectObject.restype = ctypes.c_void_p
    u.SetWindowsHookExW.argtypes = [ctypes.c_int, PROC, ctypes.c_void_p, W.DWORD]
    u.CallNextHookEx.restype = u.SendMessageW.restype = ctypes.c_ssize_t
    u.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, W.WPARAM, W.LPARAM]
    u.SendMessageW.argtypes = u.PostMessageW.argtypes = [ctypes.c_void_p, W.UINT, W.WPARAM, W.LPARAM]
    u.UnhookWindowsHookEx.argtypes = u.IsWindow.argtypes = u.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    u.GetDlgItem.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u.SetWindowTextW.argtypes = [ctypes.c_void_p, W.LPCWSTR]
    u.GetClassNameW.argtypes = [ctypes.c_void_p, W.LPWSTR, ctypes.c_int]
    u.GetWindowRect.argtypes = u.GetClientRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(W.RECT)]
    u.ScreenToClient.argtypes = [ctypes.c_void_p, ctypes.POINTER(W.POINT)]
    u.MoveWindow.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * 4 + [W.BOOL]
    u.SetTimer.argtypes = [ctypes.c_void_p, ctypes.c_size_t, W.UINT, TIMER]
    u.SendMessageTimeoutW.argtypes = [ctypes.c_void_p, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, ctypes.POINTER(ctypes.c_size_t)]
    u.GetClassLongPtrW.argtypes, u.GetClassLongPtrW.restype = [ctypes.c_void_p, ctypes.c_int], ctypes.c_size_t
    u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u.GetDC.argtypes = [ctypes.c_void_p]
    u.ReleaseDC.argtypes = g.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    g.GetTextExtentPoint32W.argtypes = [ctypes.c_void_p, W.LPCWSTR, ctypes.c_int, ctypes.POINTER(W.SIZE)]
    u.MessageBoxW.argtypes = [ctypes.c_void_p, W.LPCWSTR, W.LPCWSTR, W.UINT]
    return u, g


class AskBox:
    """done(resposta) e chamado na thread da caixa: 'sim' (o botao yes), 'nao' (o botao no, o padrao) ou 'x' (X, Esc, close())."""

    def __init__(self, owner, title, text, yes, no, done):
        self.owner, self.title, self.text, self.yes, self.no, self.done = owner, title, text, yes, no, done
        self.hwnd = None
        self._closing, self._shown = False, text
        self._thread = threading.Thread(target=self._run, daemon=True)

    def open(self):
        self._thread.start()
        return self

    def _run(self):
        ans = "x"
        try:
            u, g = self._u, self._g = _api()
            hook = [None]

            def cbt(code, wp, lp):
                if code == 5 and self.hwnd is None:                         # HCBT_ACTIVATE: a caixa ja tem os botoes
                    name = ctypes.create_unicode_buffer(16)
                    u.GetClassNameW(wp, name, 16)
                    if name.value == "#32770":
                        self.hwnd = wp
                        try:
                            self._icon(wp)
                            self._layout(wp)
                        except Exception:                                   # no pior caso ficam Sim/Nao do Windows
                            pass
                        u.SetTimer(wp, 1, 500, self._tick)
                        if self._closing:
                            u.PostMessageW(wp, WM_CLOSE, 0, 0)
                return u.CallNextHookEx(hook[0], code, wp, lp)

            def tick(w, *_a):                                               # texto novo: na thread da caixa, nunca na do Tk
                if self._shown != self.text:
                    self._shown = self.text
                    u.SetWindowTextW(u.GetDlgItem(w, IDTEXT), self._shown)
            proc, self._tick = PROC(cbt), TIMER(tick)
            hook[0] = u.SetWindowsHookExW(5, proc, None, ctypes.WinDLL("kernel32").GetCurrentThreadId())
            try:
                r = u.MessageBoxW(self.owner, self.text, self.title, YESNOCANCEL | WARNING | DEF2)
            finally:
                if hook[0]:
                    u.UnhookWindowsHookEx(hook[0])
            ans = {IDYES: "sim", IDNO: "nao"}.get(r, "x")
        finally:
            self._closing = True
            self.done(ans)

    def _icon(self, w):
        """O icone do launcher no titulo (o Tk faz isto nas caixas dele)."""
        if self.owner:
            r = ctypes.c_size_t()
            self._u.SendMessageTimeoutW(self.owner, 0x7F, 0, 0, 2, 500, ctypes.byref(r))       # WM_GETICON, ICON_SMALL
            icon = r.value or self._u.GetClassLongPtrW(self.owner, -34) or self._u.GetClassLongPtrW(self.owner, -14)
            if icon:
                self._u.SendMessageW(w, 0x80, 0, icon)                                         # WM_SETICON

    def _layout(self, w):
        """Os dois botoes com o texto do launcher, encostados na direita como o OK da caixa comum; o Cancelar some."""
        u, g = self._u, self._g
        by, bn, bc = (u.GetDlgItem(w, i) for i in (IDYES, IDNO, IDCANCEL))

        def rect(b):
            r, p = W.RECT(), W.POINT()
            u.GetWindowRect(b, ctypes.byref(r))
            p.x, p.y = r.left, r.top
            u.ScreenToClient(w, ctypes.byref(p))
            return p.x, p.y, r.right - r.left, r.bottom - r.top
        (x1, y, bw, bh), (x2, _y, _w, _h), (x3, *_r) = rect(by), rect(bn), rect(bc)
        gap = max(4, x2 - x1 - bw)
        dc = u.GetDC(w)
        old = g.SelectObject(dc, u.SendMessageW(by, WM_GETFONT, 0, 0))

        def width(s):
            z = W.SIZE()
            g.GetTextExtentPoint32W(dc, s, len(s), ctypes.byref(z))
            return max(bw, z.cx + bh)
        wy, wn = width(self.yes), width(self.no)
        g.SelectObject(dc, old)
        u.ReleaseDC(w, dc)
        right = x3 + bw
        for b, s, x, ww in ((bn, self.no, right - wn, wn), (by, self.yes, right - wn - gap - wy, wy)):
            u.SetWindowTextW(b, s)
            u.MoveWindow(b, x, y, ww, bh, True)
        u.ShowWindow(bc, 0)

    # ------------------------------------------------------------ de fora (thread do Tk)
    def update(self, text):
        self.text = text

    def lift(self):
        if self.hwnd and not self._closing:
            self._u.SetForegroundWindow(self.hwnd)

    def close(self):
        self._closing = True
        if self.hwnd:
            self._u.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
