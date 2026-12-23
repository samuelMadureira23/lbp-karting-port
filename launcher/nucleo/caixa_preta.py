"""T-966 (R3): lê a caixa-preta que o jogo mantém (PORT_BLACKBOX, ps3recomp libs/video/rsx_blackbox.h): os tempos de quadro e os
eventos dos últimos minutos. Vira dois pedaços do relatório: um resumo curto (quantos engasgos, de quanto em quanto tempo,
onde o tempo foi gasto) e a lista dos quadros em .csv. Só números e nomes fixos: nada da pessoa, nada do jogo.

O arquivo é gravado pelo Windows a partir da memória do jogo: sobrevive a queda, travamento e 'Finalizar tarefa'."""
import statistics
import struct
from pathlib import Path

NAME = "caixa_preta.bin"
PREV = "caixa_preta.prev.bin"
PHOTO, PHOTO_PREV = "momento.png", "momento.prev.png"   # R4: a foto da marca, só se a pessoa ligou no F3 (rsx_mark.h)
MAGIC, VERSION = 0x58424250, 1
HEADER = struct.Struct("<IIIIIIQII24x")
FRAME = struct.Struct("<II10HBBH")
EVENT = struct.Struct("<IHHii16s")
MAX_BYTES = 16 << 20
SECONDS = 120
PARTS = ("work", "park_fam", "park_oth", "idle", "fxc", "pso", "tex", "gpu_wait", "flip", "present")
# o que cada coluna quer dizer, para quem lê o relatório
CAUSES = {"work": "port rendering thread busy", "park_fam": "waiting for the game's renderer", "park_oth": "waiting for an SPU job",
          "idle": "waiting for the game logic", "fxc": "compiling shaders", "pso": "creating pipelines", "tex": "textures",
          "gpu_wait": "waiting for the GPU", "flip": "inside the flip", "present": "inside Present (VSync / Windows compositor)"}
EVENTS = {1: "game started", 2: "window focus", 3: "F3 menu", 4: "window mode changed", 5: "VSync changed", 6: "internal resolution changed",
          7: "GRAPHICS DEVICE LOST", 8: "MARKED BY THE PERSON", 9: "window closed"}
WINDOW_MODES = {0: "window", 1: "borderless", 2: "fullscreen"}


def read(path):
    """{'start', 'closed', 'frames': [...], 'events': [...]} ou None. Tolera arquivo cortado, de outra versão ou sendo escrito."""
    try:
        p = Path(path)
        if p.stat().st_size > MAX_BYTES:
            return None
        data = p.read_bytes()
        magic, ver, nf, ne, wf, we, start, _pid, closed = HEADER.unpack_from(data, 0)
        if magic != MAGIC or ver != VERSION or not 0 < nf <= 1 << 18 or not 0 < ne <= 1 << 16:
            return None
        f0, e0 = HEADER.size, HEADER.size + nf * FRAME.size
        if len(data) < e0 + ne * EVENT.size:
            return None
        frames = []
        for n in range(max(0, wf - nf + 1), wf):                # o mais antigo pode estar sendo reescrito agora: fica fora
            r = FRAME.unpack_from(data, f0 + (n % nf) * FRAME.size)
            if r[-1] != (((n + 1) & 0xFFFF) or 1):              # gravação pela metade
                continue
            frames.append(dict(zip(PARTS, (x / 10 for x in r[2:12])), t=r[0], ms=r[1] / 1000, cpu=r[12], flags=r[13]))
        events = []
        for n in range(max(0, we - ne), we):
            t, typ, seq, a, b, txt = EVENT.unpack_from(data, e0 + (n % ne) * EVENT.size)
            if seq == (((n + 1) & 0xFFFF) or 1) and typ in EVENTS:
                events.append(dict(t=t, type=typ, a=a, b=b))
        return dict(start=start, closed=bool(closed), frames=frames, events=events, path=p)
    except (OSError, struct.error, ValueError):
        return None


def event_text(e):
    s = EVENTS[e["type"]]
    if e["type"] == 2:
        s += " gained" if e["a"] else " LOST (another window in front)"
    elif e["type"] == 3:
        s += " opened" if e["a"] else " closed"
    elif e["type"] == 4:
        s += f": {WINDOW_MODES.get(e['a'], e['a'])}, {(e['b'] >> 16) & 0xFFFF}x{e['b'] & 0xFFFF}"
    elif e["type"] == 5:
        s += ": on" if e["a"] else ": off"
    elif e["type"] == 6:
        s += f": {e['a']}x"
    elif e["type"] == 7:
        s += f" (0x{e['a'] & 0xFFFFFFFF:08X})"
    return s


def dominant(f, usual):
    """(nome, ms) da parte que mais passou do normal dela neste quadro; ('unknown', 0) se nenhuma explica."""
    # 'flip' e 'fxc/pso/tex/gpu_wait' ficam dentro de 'work': ganham dele quando explicam a maior parte
    over = {k: f[k] - usual[k] for k in PARTS}
    inner = max(("fxc", "pso", "tex", "gpu_wait", "flip"), key=lambda k: over[k])
    best = max(PARTS, key=lambda k: over[k])
    if best == "work" and over[inner] >= 0.6 * over["work"]:
        best = inner
    return (best, over[best]) if over[best] >= 0.3 * max(0.1, f["ms"]) else ("unknown", 0.0)


def rhythm(times):
    """Período (ms) se os engasgos vêm em ritmo regular: os intervalos quase iguais entre 4 ou mais. Senão None."""
    gaps = [b - a for a, b in zip(times, times[1:]) if b - a > 100]
    if len(gaps) < 4:
        return None
    med = statistics.median(gaps)
    near = [g for g in gaps if abs(g - med) <= 0.15 * med]
    return med if len(near) >= 0.6 * len(gaps) else None


def window(box, seconds=SECONDS):
    """Os últimos `seconds` antes do fim, ou em volta da última marca da pessoa (o fim pode ser ela saindo pelo menu)."""
    if not box or not box["frames"]:
        return [], []
    end = box["frames"][-1]["t"]
    marks = [e["t"] for e in box["events"] if e["type"] == 8]
    if marks and end - marks[-1] > seconds * 500:
        end = marks[-1] + seconds * 250
    ini = end - seconds * 1000
    return [f for f in box["frames"] if ini <= f["t"] <= end], [e for e in box["events"] if ini <= e["t"] <= end]


def summary_lines(box):
    frames, events = window(box)
    if not frames:
        return ["No frame was recorded."]
    ms = sorted(f["ms"] for f in frames)
    q = lambda p: ms[min(len(ms) - 1, int(len(ms) * p))]
    total = sum(ms) / 1000
    out = [f"Last {total:.0f} s of the game: {len(ms)} frames, {len(ms) / total if total else 0:.1f} fps on average",
           f"Frame time: median {q(.5):.1f} ms, 1% worst {q(.99):.1f} ms, 0.1% worst {q(.999):.1f} ms, worst {ms[-1]:.1f} ms",
           f"Closed the normal way: {'yes' if box['closed'] else 'NO (crashed, froze, was killed, or is still open)'}"]
    cpu = [f["cpu"] for f in frames if f["cpu"] != 255]
    if cpu:
        out.append(f"CPU use of the game (whole PC): average {sum(cpu) / len(cpu):.0f}%, highest {max(cpu)}%")
    usual = {k: statistics.median(f[k] for f in frames) for k in PARTS}
    base = q(.5)
    limit = max(1.5 * base, base + 4)                           # engasgo = bem acima do quadro normal DESTA partida (60 ou 120)
    bad = [f for f in frames if f["ms"] >= limit]
    out.append(f"Hitches (frames over {limit:.1f} ms): {len(bad)}; over 33 ms: {sum(m > 33.4 for m in ms)}, over 50 ms: "
               f"{sum(m > 50 for m in ms)}, over 100 ms: {sum(m > 100 for m in ms)}")
    per = rhythm([f["t"] for f in bad])
    if per:
        out.append(f"The hitches come in a steady rhythm: one every {per / 1000:.2f} s")
    by = {}
    for f in bad:
        k, _v = dominant(f, usual)
        by.setdefault(k, []).append(f["ms"])
    for k, v in sorted(by.items(), key=lambda x: -sum(x[1])):
        out.append(f"  {len(v)} of them: {CAUSES.get(k, 'cause not seen by the recorder')}")
    out.append("Without focus (another window in front): " + f"{sum(not f['flags'] & 1 for f in frames)} frames; with the F3 menu open: "
               + f"{sum(bool(f['flags'] & 2) for f in frames)} frames")
    if bad:
        out.append("Worst frames:")
        for f in sorted(bad, key=lambda f: -f["ms"])[:10]:
            k, v = dominant(f, usual)
            out.append(f"  {f['t'] / 1000:8.2f} s: {f['ms']:7.1f} ms  {CAUSES.get(k, 'unknown')}" + (f" ({v:.1f} ms over its usual)" if v else ""))
    if events:
        out += ["Events:"] + [f"  {e['t'] / 1000:8.2f} s: {event_text(e)}" for e in events[-40:]]
    return out


def csv_text(box):
    frames, events = window(box)
    out = ["t_s,frame_ms," + ",".join(p + "_ms" for p in PARTS) + ",cpu_percent,focus,menu"]
    ev = sorted(events, key=lambda e: e["t"])
    k = 0
    for f in frames:
        while k < len(ev) and ev[k]["t"] <= f["t"]:
            out.append(f"# {ev[k]['t'] / 1000:.3f} {event_text(ev[k])}")
            k += 1
        out.append(f"{f['t'] / 1000:.3f},{f['ms']:.2f}," + ",".join(f"{f[p]:.1f}" for p in PARTS)
                   + f",{'' if f['cpu'] == 255 else f['cpu']},{f['flags'] & 1},{f['flags'] >> 1 & 1}")
    out += [f"# {e['t'] / 1000:.3f} {event_text(e)}" for e in ev[k:]]
    return "\n".join(out) + "\n"


def photo(box):
    """(PNG em bytes, largura, altura) da última marca desta partida, se a pessoa pediu foto; senão None."""
    if not box or not any(e["type"] == 8 and e["a"] for e in box["events"]):
        return None
    try:
        p = box["path"].with_name(PHOTO if box["path"].name == NAME else PHOTO_PREV)
        if p.stat().st_size > MAX_BYTES:
            return None
        data = p.read_bytes()
        w, h = struct.unpack(">II", data[16:24])
        if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR" or not (0 < w <= 4096 and 0 < h <= 4096):
            return None
        return data, w, h
    except (OSError, struct.error, ValueError):
        return None


def rotate(logs):
    """Antes de uma partida: a caixa anterior vira .prev (quem relata pode já ter aberto o jogo de novo)."""
    p = Path(logs) / NAME
    for now, old in ((PHOTO, PHOTO_PREV), (NAME, PREV)):
        try:
            if p.is_file() and not p.with_name(now).is_file():
                p.with_name(old).unlink(missing_ok=True)      # a foto velha não pode virar a da caixa anterior
            elif p.with_name(now).is_file():
                p.with_name(now).replace(p.with_name(old))
        except OSError:
            pass
    return p
