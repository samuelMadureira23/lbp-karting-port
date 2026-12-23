"""T-1001: atomic file writes and killing a process tree.

Part of the launcher core that runs INSIDE the port's core module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from core.py, and test patches on core.X keep working. Do not import this file."""

OVERLAY_MODES = {"so_fps": "1", "fps_grafico": "2", "completo": "3"}


_WRITE_LOCK = threading.Lock()


def atomic_write(path, text, tries=10):
    """Grava o texto inteiro ou nada: escreve num .tmp ao lado e troca (um ini/json pela metade quebra o launcher).
    T-671: .tmp de nome unico (mkstemp) e uma gravacao por vez no processo: duas threads salvando o launcher.json se
    atropelavam no mesmo .tmp (PermissionError/FileNotFoundError); o replace espera o antivirus/indexador por instantes."""
    path = Path(path)
    guard_real_user_write(path)                         # T-921
    with _WRITE_LOCK:
        fd, name = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
        tmp = Path(name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            for i in range(tries):
                try:
                    os.replace(tmp, path)
                    break
                except PermissionError:
                    if i == tries - 1:
                        raise
                    time.sleep(0.05)
        except OSError:                             # T-514: sem permissao nao deixa o .tmp para tras
            try:
                tmp.unlink()
            except OSError:
                pass
            raise


def kill_tree(pid):
    """T-671: fecha um processo e os filhos dele (cmd -> ninja -> clang-cl) ao fechar o launcher no meio da montagem."""
    try:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, timeout=30,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        pass
