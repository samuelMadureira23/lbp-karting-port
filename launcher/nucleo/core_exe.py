"""T-1001: reading the game exe (PE sections, which flags it understands).

Part of the launcher core that runs INSIDE the port's core module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from core.py, and test patches on core.X keep working. Do not import this file."""

def exe_reads(exe_path, names, reader=None):
    """Quais variaveis o exe realmente le: o nome aparece como texto no exe (getenv("RSX_ANISO")). Assim uma opcao
    so aparece 'ativo' quando o build instalado tem a chave (#4518: o ANISO aparecia ativo num exe sem ele).
    T-520: le so as secoes de dados do exe (os textos ficam no .rdata, ~2 MB), nao os ~190 MB de codigo: 0,01 s em vez
    de 0,9 s por chamada, e a janela abria com 4 chamadas."""
    try:
        if reader:
            data = _pe_data(reader(exe_path))
        else:
            with open(exe_path, "rb") as f:
                data = _pe_data_file(f)
    except OSError:
        return set()
    return {n for n in names if n and n.encode() + b"\0" in data}


_SCN_CODE = 0x20          # IMAGE_SCN_CNT_CODE


def _pe_sections(head):
    """[(inicio, tamanho, e_codigo)] das secoes de um PE (cabecalho em 'head'); None se nao for um PE."""
    if len(head) < 0x40 or head[:2] != b"MZ":
        return None
    pe = struct.unpack_from("<I", head, 0x3C)[0]
    if pe + 24 > len(head) or head[pe:pe + 4] != b"PE\0\0":
        return None
    n, opt = struct.unpack_from("<H", head, pe + 6)[0], struct.unpack_from("<H", head, pe + 20)[0]
    base = pe + 24 + opt
    if base + 40 * n > len(head):
        return None
    out = []
    for i in range(n):
        _nm, _vs, _va, size, off = struct.unpack_from("<8sIIII", head, base + 40 * i)
        flags = struct.unpack_from("<I", head, base + 40 * i + 36)[0]
        out.append((off, size, bool(flags & _SCN_CODE)))
    return out


def _pe_data(data):
    if not isinstance(data, (bytes, bytearray)):      # reader de teste que devolve um conjunto de nomes
        return data
    secs = _pe_sections(data[:65536])
    if not secs:
        return data                                   # nao e PE (ou e estranho): procura no arquivo inteiro
    return b"\0".join(data[o:o + s] for o, s, code in secs if not code)


def _pe_data_file(f):
    head = f.read(65536)
    secs = _pe_sections(head)
    if not secs:
        return head + f.read()
    parts = []
    for o, s, code in secs:
        if not code:
            f.seek(o)
            parts.append(f.read(s))
    return b"\0".join(parts)


def option_state(var, supported):
    """'ativo' | 'próximo build' (o port ja tem, o exe instalado nao) | 'em breve' (o port ainda nao le).
    supported=None = sem exe para conferir (PC do amigo antes de compilar): vale o que o port tem."""
    if not var:
        return "em breve"
    if supported is None or var in supported:
        return "ativo"
    return "próximo build"
