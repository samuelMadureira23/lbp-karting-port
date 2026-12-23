"""Fonte do PROPRIO JOGO no launcher (T-016), lida do jogo do USUARIO em tempo de execucao.

Regra do projeto (AGENTS secao 6): nada do jogo entra no git. Este modulo abre os arquivos do jogo que ja estao na
maquina do Dono e devolve o que precisa; se nao achar, devolve None e o launcher segue com a fonte do sistema.

Onde a fonte do Karting mora [F, 07/11]:
  USRDIR/DATA/UI/FONTS/MEGAFONT.GFX   (379 392 B) -> as 4 fontes usadas pelas telas
  USRDIR/DATA/UI/GFXFONTLIB.GFX       (109 924 B) -> a biblioteca compartilhada (as mesmas 4)
  USRDIR/DATA/GLOBAL/FONTS.BIN        (7 280 B)   -> so a LISTA de nomes que o Scaleform resolve (ex. 'LucidaConsole')

Formato do .GFX (Scaleform GFx, conferido byte a byte nos dois arquivos):
  'CFX' + u8 versao (0x08) + u32 LE tamanho descomprimido + zlib
  descomprimido: corpo SWF sem assinatura FWS/CWS: RECT (nbits u5), frame rate u16 (8.8 fixo), frame count u16, tags.
  tag 75 aqui NAO e o DefineFontAlignZones do SWF: e o registro de fonte do GFx, e segue o DefineFont3 do SWF:
      u16 id | u8 flags | u8 idioma | u8 nomeLen | nome (com NUL) | u16 nGlifos | offsets[nGlifos] |
      u32 CodeTableOffset | corpo dos glifos | tabela de codigos
      flags: bit 0x08 = offsets u32 (MEGAFONT, 0x8c); sem ele, u16 (GFXFONTLIB, 0x84). bit 0x04 = codigos u32.
  Exemplo [F]: MEGAFONT.GFX 'KartTitle': 24 glifos -> 515 glifos, offsets u32 (2064, 2066, 2328, …), codigos em 152 960.

DESCOBERTA [F] (07/11): o **GFXFONTLIB.GFX nao segue esse leiaute** (offsets u16 crescentes, mas o u32 de
CodeTableOffset sai fora do registro: KartHeader 13 glifos, 28,30,521,…,5137 e 0x00101413); o MEGAFONT.GFX, que e o que as
telas usam, decodifica inteiro. [I] o GFXFONTLIB e do formato antigo de fonte do GFx (por textura), nao do DefineFont3.

O QUE FALTA (T-026): desenhar. Os corpos dos glifos sao pequenos (2 B o espaco, 34..693 B uma letra) e de entropia alta —
forma bit-packed do SWF (registros de estilo/arestas) ou compactado por glifo (nao e zlib). Falta decodificar a forma e
rasterizar (preenchimento par-impar + supersampling) para PNG do tkinter.
Ate la, `title_family()` devolve o nome da familia do jogo e o launcher so a usa se ela estiver instalada no Windows
(hoje nao esta) -> cai na fonte do sistema.
"""
import struct
import zlib
from pathlib import Path

UI = ("DATA/UI/FONTS/MEGAFONT.GFX", "DATA/UI/GFXFONTLIB.GFX")
FONTS_BIN = "DATA/GLOBAL/FONTS.BIN"
TAG_FONT = 75
# nome no GFx -> papel na interface (o mesmo papel que o jogo usa nas telas)
ROLES = {"KartTitle": "titulo", "KartHeader": "cabecalho", "KartSubHeader": "subcabecalho", "KartBody": "corpo"}


class GfxError(ValueError):
    """Arquivo nao e um .GFX do Karting (ou esta truncado)."""


def cfx_body(raw):
    """Corpo descomprimido de um '.GFX' (CFX + zlib). Levanta GfxError se nao for."""
    if raw[:3] != b"CFX" or len(raw) < 12:
        raise GfxError("nao e um .GFX (magia CFX)")
    try:
        body = zlib.decompress(raw[8:])
    except zlib.error as e:
        raise GfxError(f"zlib do .GFX nao abriu ({e})") from None
    want = struct.unpack_from("<I", raw, 4)[0]
    # o tamanho declarado inclui (as vezes) os 8 B do cabecalho do proprio .GFX: os dois arquivos do Karting diferem
    # em exatamente 8 (MEGAFONT 593 722 x 593 714 descomprimido). Tolerancia de 8 B e o resto e erro.
    if want and abs(want - len(body)) > 8:
        raise GfxError(f"tamanho do .GFX nao confere ({len(body)} != {want})")
    return body


def tags(body):
    """(codigo, inicio dos dados, tamanho) de cada tag do corpo; para no End (0)."""
    if not body:
        return
    nbits = body[0] >> 3
    i = (nbits * 4 + 7) // 8 + 1 + 4          # RECT + frame rate + frame count
    while i + 2 <= len(body):
        h = struct.unpack_from("<H", body, i)[0]
        code, size = h >> 6, h & 0x3F
        j = i + 2
        if size == 0x3F:
            if j + 4 > len(body):
                return
            size = struct.unpack_from("<I", body, j)[0]
            j += 4
        if j + size > len(body):
            return
        yield code, j, size
        if code == 0:
            return
        i = j + size


def offsets_of(rec):
    """Leiaute depois do nome no registro de fonte (medido em 07/11 nos 4 registros do Karting, T-026):
      u16 nGlifos | nGlifos offsets | u32 (offset da tabela de codigos) | corpo dos glifos ...
    Largura do offset e dos codigos vem das flags do registro, como no DefineFont3 do SWF: bit 0x08 = offsets u32,
    bit 0x04 = codigos u32. [F] MEGAFONT (flags 0x8c) tem offsets u32: KartTitle 2064, 2066, ... ; GFXFONTLIB (0x84)
    tem u16: KartHeader 28, 30, 521, ... Devolve {"offsets", "code_offset", "base"} ou None se nao casar.
    `rec` = corpo do registro da fonte (o mesmo que sai em font_records)."""
    flags = rec[2]
    nlen = rec[4]
    p = 5 + nlen
    n = struct.unpack_from("<H", rec, p)[0]
    p += 2
    largo = 4 if flags & 0x08 else 2
    if not 1 <= n <= 4096 or p + largo * n + 4 > len(rec):
        return None
    fmt = "<I" if largo == 4 else "<H"
    offs = [struct.unpack_from(fmt, rec, p + i * largo)[0] for i in range(n)]
    if not all(a <= b for a, b in zip(offs, offs[1:])) or offs[-1] >= len(rec):
        return None
    code_off = struct.unpack_from("<I", rec, p + largo * n)[0]
    return {"offsets": offs, "code_offset": code_off if 0 < code_off < len(rec) else None,
            "base": p + largo * n + 4}


def font_records(body):
    """[{id, flags, language, name, glyphs, size}] dos registros de fonte (tag 75) do corpo."""
    out = []
    for code, off, size in tags(body):
        if code != TAG_FONT or size < 16:
            continue
        rec = body[off:off + size]
        fid, flags, lang, nlen = struct.unpack_from("<HBBB", rec, 0)
        if not 1 <= nlen <= 64 or 5 + nlen + 2 > size:
            continue
        name = rec[5:5 + nlen].split(b"\0")[0].decode("latin-1")
        if not name or not name.replace(" ", "").isalnum():
            continue
        glyphs = struct.unpack_from("<H", rec, 5 + nlen)[0]
        if not 0 < glyphs <= 4096:
            continue
        out.append({"id": fid, "flags": flags, "language": lang, "name": name, "glyphs": glyphs, "size": size,
                    "offsets": offsets_of(rec)})
    return out


def find(game_dir):
    """Caminhos dos .GFX de fonte do jogo do usuario (lista vazia se nao achar). Aceita a pasta do jogo ou o USRDIR."""
    g = Path(game_dir)
    usr = (g / "PS3_GAME" if (g / "PS3_GAME").is_dir() else g)
    usr = usr / "USRDIR" if (usr / "USRDIR").is_dir() else usr
    return [usr / rel for rel in UI if (usr / rel).is_file()]


class GameFont:
    """As fontes do jogo do usuario: nomes e papeis. Desenho ainda nao (ver o TODO do modulo)."""

    def __init__(self, records, source=None):
        self.records = records
        self.source = source
        self.names = [r["name"] for r in records]

    def family(self, role="titulo"):
        """Nome da familia do jogo para um papel ('titulo', 'cabecalho', 'subcabecalho', 'corpo')."""
        for r in self.records:
            if ROLES.get(r["name"]) == role:
                return r["name"]
        return None

    def installed(self, role="titulo"):
        """True se a familia do jogo esta instalada no Windows (ai o tkinter consegue desenhar com ela)."""
        fam = self.family(role)
        if not fam:
            return False
        try:
            import tkinter.font as tkfont
            return fam.lower() in {f.lower() for f in tkfont.families()}
        except Exception:                        # sem Tk/sem display: nao da para conferir
            return False

    def __repr__(self):
        return f"GameFont({', '.join(self.names)})"


def load(game_dir):
    """GameFont do jogo do usuario, ou None (sem jogo, sem .GFX, arquivo estranho). Nunca levanta erro."""
    paths = find(game_dir)
    if not paths:
        return None
    try:
        seen, recs = set(), []
        for p in paths:
            for r in font_records(cfx_body(p.read_bytes())):
                if r["name"] not in seen:
                    seen.add(r["name"])
                    recs.append(r)
        return GameFont(recs, source=paths[0].parent.parent.parent) if recs else None
    except (OSError, GfxError, struct.error, zlib.error):
        return None


def font_names_bin(game_dir):
    """Nomes de fonte que o jogo lista em GLOBAL/FONTS.BIN (so a lista; os glifos estao nos .GFX)."""
    g = Path(game_dir)
    usr = g / "USRDIR" if (g / "USRDIR").is_dir() else g
    p = usr / FONTS_BIN
    if not p.is_file():
        return []
    data = p.read_bytes()
    out, i = [], 0
    while len(out) < 32:
        j = data.find(b"\0", i)
        if j < 0:
            break
        s = data[i:j]
        if 4 <= len(s) <= 40 and all(32 < b < 127 for b in s) and sum(c.isalpha() for c in s.decode("latin-1")) >= 4:
            out.append(s.decode("latin-1"))
        i = j + 1
    return out
