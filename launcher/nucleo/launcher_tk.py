"""T-1001: Tk helpers: screen size and DPI, window placement, dark title bar, skins and UI PNGs.

Part of the launcher core that runs INSIDE the port's launcher module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from launcher.py, and test patches on launcher.X keep working. Do not import this file."""

_app_id()                   # antes de qualquer tk.Tk() tambem


def S(v):
    """Tamanho logico (layout pensado a 96 DPI) -> pixels fisicos."""
    return int(round(v * UI))


def work_area(root):
    """(x, y, largura, altura) da area util da tela, sem a barra de tarefas (SPI_GETWORKAREA); fora do Windows, a tela."""
    try:
        r = ctypes.wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):
            return r.left, r.top, r.right - r.left, r.bottom - r.top
    except (AttributeError, OSError):
        pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def fit_geometry(w, h, area, title_h=None):
    """T-434: a janela cabe na area util (1280x720 com barra de tarefas = 680 px) e abre centrada nela.
    Em 720p o Windows abria a janela em y=31 e os botoes de baixo ficavam sob a barra de tarefas."""
    ax, ay, aw, ah = area
    title_h = S(32) if title_h is None else title_h               # barra de titulo + borda
    w = max(S(640), min(w, aw - S(8)))
    h = max(S(420), min(h, ah - title_h - S(4)))
    x = ax + max(0, (aw - w) // 2)
    y = ay + max(0, (ah - h - title_h) // 2)
    return f"{w}x{h}+{x}+{y}"


def windows_animations_enabled():
    """Segue a preferência de animação do Windows."""
    enabled = ctypes.wintypes.BOOL()
    try:
        ok = ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
        return not ok or bool(enabled.value)
    except (AttributeError, OSError):
        return True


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
        col = ctypes.c_int(0x003A1405)                           # COLORREF 0x00BBGGRR de #05143a
        dwm(hwnd, 35, ctypes.byref(col), 4)                      # DWMWA_CAPTION_COLOR (so no Windows 11)
        u = ctypes.windll.user32                                 # o Windows 10 so repinta a barra ao trocar o estado
        act = 1 if u.GetForegroundWindow() == hwnd else 0
        u.SendMessageW(ctypes.wintypes.HWND(hwnd), 0x0086, 1 - act, 0)      # WM_NCACTIVATE
        u.SendMessageW(ctypes.wintypes.HWND(hwnd), 0x0086, act, 0)
    except (AttributeError, OSError, ValueError, tk.TclError):
        pass


def _png_rgba(w, h, rgba):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\0" + bytes(rgba[y * w * 4:(y + 1) * w * 4]) for y in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def _rgb(color):
    return tuple(int(color[k:k + 2], 16) for k in (1, 3, 5))


def _photo_rgba(image):
    """T-749: pixels de um PhotoImage como RGBA (bytes) numa chamada so: o Tk escreve o PNG (filtro 0, RGB ou RGBA) e
    aqui so se descomprime. Antes eram 2 chamadas ao Tk por pixel (get + transparency get: ~0,4 s na capa). None se o
    PNG nao vier no formato esperado."""
    try:
        data = image.tk.call(image.name, "data", "-format", "png")
        if isinstance(data, str):
            import base64
            data = base64.b64decode(data)
        w, h, depth, ctype, _c, _f, inter = struct.unpack(">IIBBBBB", data[16:29])
        if depth != 8 or ctype not in (2, 6) or inter:
            return None
        pos, idat = 8, []
        while pos < len(data):
            n = struct.unpack(">I", data[pos:pos + 4])[0]
            if data[pos + 4:pos + 8] == b"IDAT":
                idat.append(data[pos + 8:pos + 8 + n])
            pos += 12 + n
        raw = zlib.decompress(b"".join(idat))
        bpp = 4 if ctype == 6 else 3
        stride = w * bpp + 1
        if len(raw) < stride * h or any(raw[y * stride] for y in range(h)):      # so filtro 0 (o que o Tk escreve)
            return None
        rows = (raw[y * stride + 1:(y + 1) * stride] for y in range(h))
        if bpp == 4:
            return b"".join(rows)
        out = bytearray(w * h * 4)                                                # RGB -> RGBA opaco
        px = b"".join(rows)
        out[0::4], out[1::4], out[2::4], out[3::4] = px[0::3], px[1::3], px[2::3], b"\xff" * (w * h)
        return bytes(out)
    except (tk.TclError, struct.error, zlib.error, ValueError, TypeError):
        return None


def feathered_cover(image):
    """Suaviza o fundo da capa local do jogo até ele se fundir ao painel."""
    w, h = image.width(), image.height()
    rgba = bytearray(w * h * 4)
    src = _photo_rgba(image)
    if src is None or len(src) != w * h * 4:              # caminho antigo, pixel a pixel (mesmo resultado, mais lento)
        for y in range(h):
            for x in range(w):
                edge = min(1.0, min(x, w - 1 - x) / (w * 0.15), min(y, h - 1 - y) / (h * 0.25))
                if edge <= 0 or image.transparency_get(x, y):
                    continue
                alpha = round(255 * edge * edge * (3 - 2 * edge))
                index = (y * w + x) * 4
                rgba[index:index + 4] = bytes((*image.get(x, y), alpha))
        return _png_rgba(w, h, rgba)
    # T-749: a mesma conta, com a borda por coluna e por linha calculada uma vez e os pixels lidos de uma vez
    ex = [min(x, w - 1 - x) / (w * 0.15) for x in range(w)]
    ey = [min(y, h - 1 - y) / (h * 0.25) for y in range(h)]
    for y in range(h):
        base = y * w * 4
        for x in range(w):
            edge = min(1.0, ex[x], ey[y])
            i = base + 4 * x
            if edge <= 0 or src[i + 3] == 0:
                continue
            rgba[i:i + 3] = src[i:i + 3]
            rgba[i + 3] = round(255 * edge * edge * (3 - 2 * edge))
    return _png_rgba(w, h, rgba)


SKIN_MID = 64     # T-738: largura (e altura) do meio da pele dos botoes; ver rrect_png(mid=)


def rrect_png(size, r, fill, border=None, ss=4, mid=1, border_w=1):
    """T-703: quadrado size x size com cantos de raio r (PNG RGBA, anti-serrilhado), opcionalmente com borda de 1 px.
    E a 'pele' dos botoes: o ttk estica o meio e mantem os cantos (9-slice), em qualquer tamanho e escala.
    T-738: o ttk nao estica o meio, ele LADRILHA (um Tk_RedrawImage por pedaco). Com meio de 1 px, um botao de
    650x37 eram ~20 mil desenhos com alfa (~1 s cada botao): os 9 botoes-linha do Avancado travavam a janela ~11 s.
    mid > 1 repete a coluna e a linha do meio (size impar: a do centro) mid vezes; a imagem fica igual esticada."""
    fill, border = _rgb(fill), (_rgb(border) if border else None)
    out = bytearray(size * size * 4)

    def inside(x, y, inset):
        lo, hi, rr = inset, size - inset, max(0.0, r - inset)
        if not (lo <= x <= hi and lo <= y <= hi):
            return False
        cx, cy = min(max(x, lo + rr), hi - rr), min(max(y, lo + rr), hi - rr)
        return (x - cx) ** 2 + (y - cy) ** 2 <= rr * rr
    for py in range(size):
        for px in range(size):
            a = b = 0
            for sy in range(ss):
                for sx in range(ss):
                    x, y = px + (sx + 0.5) / ss, py + (sy + 0.5) / ss
                    if inside(x, y, 0):
                        a += 1
                        b += bool(border) and not inside(x, y, border_w)
            if a:
                k = b / a
                col = tuple(int(fill[i] * (1 - k) + border[i] * k) for i in range(3)) if border else fill
                out[4 * (py * size + px):4 * (py * size + px) + 4] = bytes((*col, 255 * a // (ss * ss)))
    if mid > 1:
        c, row = size // 2, 4 * size
        rows = [bytes(out[y * row:(y + 1) * row]) for y in range(size)]
        rows = [rw[:4 * c] + rw[4 * c:4 * c + 4] * mid + rw[4 * c + 4:] for rw in rows]
        rows = rows[:c] + [rows[c]] * mid + rows[c + 1:]
        side = size - 1 + mid
        return _png_rgba(side, side, b"".join(rows))
    return _png_rgba(size, size, out)


_UI_PNG = {}                # T-749: (funcao, argumentos) -> PNG; em memoria e em user/cache/ui_png
UI_PNG_SUB = ("cache", "ui_png")     # dentro de core.USER_DIR (lido na hora: os testes trocam a pasta)
UI_PNG_MAX_AGE = 14 * 86400  # s: chave de codigo antigo (depois de atualizar) some do disco sozinha
_UI_PNG_CLEAN = []


def ui_png(fn, *args, **kw):
    """T-749: PNG sintetico do tema (pele dos botoes, paineis, barras) calculado em Python puro, guardado em memoria e em
    user/cache/ui_png. Na abertura eram ~0,6 s de contas por pixel refeitas toda vez. A chave leva a funcao, os
    argumentos e a data/tamanho do arquivo dela: codigo novo = chave nova. So imagens geradas aqui (nada do jogo)."""
    import hashlib
    try:
        src = Path(sys.modules[fn.__module__].__file__).stat()
        stamp = (src.st_mtime_ns, src.st_size)
    except (OSError, KeyError, AttributeError, TypeError):
        stamp = None
    key = hashlib.sha1(repr((fn.__module__, fn.__qualname__, args, sorted(kw.items()), stamp)).encode()).hexdigest()[:24]
    if key in _UI_PNG:
        return _UI_PNG[key]
    path = core.USER_DIR.joinpath(*UI_PNG_SUB, f"{key}.png")
    data = None
    if stamp is not None:
        try:
            data = path.read_bytes()
            if not data.startswith(b"\x89PNG\r\n\x1a\n") or not data.endswith(b"IEND\xaeB`\x82"):
                data = None                                     # arquivo cortado: refaz
        except OSError:
            data = None
    if data is None:
        data = fn(*args, **kw)
        if stamp is not None:
            _ui_png_save(path, data)
    _UI_PNG[key] = data
    return data


def _ui_png_save(path, data):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not _UI_PNG_CLEAN:                                   # 1x por processo: tira as chaves velhas
            _UI_PNG_CLEAN.append(True)
            old = time.time() - UI_PNG_MAX_AGE
            for p in path.parent.glob("*.png"):
                try:
                    if re.fullmatch(r"[0-9a-f]{24}\.png", p.name) and p.stat().st_mtime < old:
                        p.unlink()
                except OSError:
                    pass
        tmp = path.with_name(f"{path.stem}.{os.getpid()}.tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)
    except OSError:
        pass                                                    # pasta protegida: so fica em memoria
