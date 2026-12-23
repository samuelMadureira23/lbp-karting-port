"""T-1001: system summary lines and capped file reads

Part of the launcher core that runs INSIDE the port's diag module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from diag.py, and test patches on diag.X keep working. Do not import this file."""

# ------------------------------------------------------------------------------------------------ pacote
def system_lines(root, run=None, state=None):
    lines = [f"Windows: {windows_version()}", f"CPU: {cpu_info()}"]
    r = ram_gb()
    lines.append(f"RAM: {r[0]} GB (free {r[1]} GB, commit limit {r[2]} GB)" if r else "RAM: ?")
    for name, drv, date in ordered_gpus(gpus(), game_adapter(root)) or [("?", "?", "?")]:
        nv = f" (NVIDIA {nvidia_version(drv)})" if "NVIDIA" in name.upper() else ""
        lines.append(f"GPU: {name} | driver {drv}{nv} | {date}")
    d = disk_free_gb(root)
    lines.append(f"Disk free (port drive): {d[0]} GB of {d[1]} GB" if d else "Disk free: ?")
    st = state or {}
    lines += defender(run, keep=(str(root), st.get("game_dir"), st.get("update_dir")))
    return lines


def _read_settings(root):
    try:
        return core.load_settings(Path(root) / "port_settings.ini")
    except Exception:
        return {}


def _read_capped(path, cap=LOG_MAX, scan=True):
    """Texto do log; grande demais -> começo + linhas de erro + fim (o pacote fica pequeno e a causa não se perde)."""
    size = path.stat().st_size
    with open(path, "rb") as f:
        if size <= cap:
            return decode_log(f.read())
        head = f.read(HEAD_KEEP)
        head = decode_log(head[:head.rfind(b"\n") + 1])          # só linhas inteiras: um nome partido no corte escaparia
        f.seek(size - TAIL_KEEP)
        tail = f.read()
        tail = decode_log(tail[tail.find(b"\n") + 1:])
    errs = file_error_lines(path, 300, 4000) if scan else ["(not scanned: only the PREPARE logs are)"]
    return (head + f"\n\n=== [{size >> 20} MB: middle cut by the report; error lines from the whole file below] ===\n"
            + "\n".join(errs) + "\n=== [last 4 MB] ===\n" + tail)
