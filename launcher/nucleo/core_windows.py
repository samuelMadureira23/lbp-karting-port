"""T-1001: Windows known folders (desktop, documents, downloads) and fixed drives.

Part of the launcher core that runs INSIDE the port's core module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from core.py, and test patches on core.X keep working. Do not import this file."""

FOLDER_DESKTOP = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"
FOLDER_DOCUMENTS = "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}"
FOLDER_DOWNLOADS = "{374DE290-123F-4565-9164-39C4925E467B}"


def known_folder(guid):
    """Pasta conhecida de verdade (SHGetKnownFolderPath): com o OneDrive, Documentos e Area de Trabalho ficam dentro
    dele. None se o Windows nao disser ou a pasta nao existir."""
    try:
        import ctypes
        import uuid

        class _GUID(ctypes.Structure):
            _fields_ = [("b", ctypes.c_ubyte * 16)]
        g = _GUID()
        ctypes.memmove(ctypes.byref(g), uuid.UUID(guid).bytes_le, 16)
        p = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
            path = p.value
            ctypes.windll.ole32.CoTaskMemFree(p)
            if path and os.path.isdir(path):
                return path
    except (AttributeError, OSError, ValueError):
        pass
    return None


def desktop_dir():
    """Area de trabalho de verdade (T-514): com o OneDrive ela vira OneDrive/Desktop (ou Area de Trabalho) e
    ~/Desktop nem existe. Pergunta ao Windows (SHGetKnownFolderPath); sem isso, ~/Desktop."""
    return known_folder(FOLDER_DESKTOP) or os.path.join(os.path.expanduser("~"), "Desktop")


def fixed_drives():
    """T-518: as letras dos discos fixos (HD/SSD internos e externos USB que o Windows ve como fixos), sem CD e rede."""
    try:
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        out = []
        for i in range(26):
            if mask & (1 << i):
                letter = chr(65 + i)
                if ctypes.windll.kernel32.GetDriveTypeW(f"{letter}:\\") == 3:     # DRIVE_FIXED
                    out.append(letter)
        return out
    except (AttributeError, OSError):
        return list("CDEFG")
