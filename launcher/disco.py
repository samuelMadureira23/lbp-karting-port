"""T-484: a edição americana de disco (BCUS98254): lê a ISO já aberta ou a pasta com PS3_GAME e abre o BIGINSTALL.BIN.

O disco traz 1.482 arquivos soltos e 5.845 dentro de USRDIR/DATA/SCEA/BIGINSTALL.BIN; o índice é o INSTALLFILE.DESC. No PS3,
o jogo os copia para o HD na primeira partida. Aqui o PREPARAR faz o mesmo e a pasta fica como a da edição digital.
Nada de criptografia de disco: se a ISO ainda está criptografada, só avisa. Formatos descritos em docs/T484_DISCO.md.

python launcher/disco.py <ISO ou pasta>     lista e confere o índice, sem gravar nada
"""
import os
import struct
from pathlib import Path

from i18n import Msg

DISC = "BCUS98254"
SEC = 2048
DESC_MAGIC, FILE_MAGIC, BLOCK_MAGIC = 0xDF4E62F5, 0x735E16F4, 0x5F00C96E
BIG, DESC = "BIGINSTALL.BIN", "INSTALLFILE.DESC"
CHUNK = 1 << 22


class DiscError(Exception):
    pass


def candidates(path):
    """O que pode ser o disco no que a pessoa escolheu: a ISO, a pasta que tem PS3_GAME, a própria PS3_GAME, a pasta com a ISO."""
    p = Path(path)
    if p.is_file():
        return [p] if p.suffix.lower() == ".iso" else []
    if (p / "PS3_GAME" / "PARAM.SFO").is_file():
        return [p]
    if p.name.upper() == "PS3_GAME" and (p / "PARAM.SFO").is_file():
        return [p.parent]
    return sorted(q for q in p.iterdir() if q.suffix.lower() == ".iso" and q.is_file()) if p.is_dir() else []


# ------------------------------------------------------------------ de onde se lê: ISO ou pasta
class Iso:
    """Arquivos de uma ISO9660 (nomes inteiros pela árvore Joliet). files = {caminho: [(posição, tamanho)]}, só leitura."""
    def __init__(self, path):
        self.path = Path(path)
        self.f = open(path, "rb")
        try:
            self.size = os.fstat(self.f.fileno()).st_size
            self.files = self._tree()
        except (struct.error, IndexError, UnicodeDecodeError):
            self.close()
            raise DiscError(Msg("{nome}: a ISO está incompleta ou estragada", nome=self.path.name)) from None
        except DiscError:
            self.close()
            raise

    def _at(self, off, n):
        self.f.seek(off)
        return self.f.read(n)

    def _tree(self):
        best = None
        for s in range(16, 32):
            v = self._at(s * SEC, SEC)
            if len(v) < SEC or v[1:6] != b"CD001" or v[0] == 255:
                break
            if v[0] == 1 and best is None:
                best = (v, "latin-1")
            elif v[0] == 2 and v[88:91] in (b"%/@", b"%/C", b"%/E"):
                best = (v, "utf-16-be")
        if best is None:
            raise DiscError(Msg("{nome} não é uma ISO de disco", nome=self.path.name))
        v, enc = best
        out, todo, seen = {}, [(*struct.unpack("<I4xI", v[158:170]), "")], set()
        while todo:
            lba, size, pre = todo.pop()
            if lba in seen or size > 1 << 26:
                continue
            seen.add(lba)
            b, i = self._at(lba * SEC, size), 0
            while i < len(b):
                n = b[i]
                if not n:
                    i = (i // SEC + 1) * SEC
                    continue
                e = b[i:i + n]
                i += n
                raw = e[33:33 + e[32]]
                if raw in (b"\0", b"\1"):
                    continue
                pos, sz = struct.unpack("<I4xI", e[2:14])
                name = pre + raw.decode(enc).split(";")[0]
                if e[25] & 2:
                    todo.append((pos, sz, name + "/"))
                else:
                    out.setdefault(name, []).append((pos * SEC, sz))      # arquivo de mais de 1 GiB vem em pedaços
        return out

    def length(self, name):
        return sum(z for _p, z in self.files[name])

    def read(self, name, off, n):
        out = []
        for p, z in self.files[name]:
            if off < z and n > 0:
                b = self._at(p + off, min(n, z - off))
                out.append(b)
                if len(b) < min(n, z - off):
                    raise DiscError(Msg("{nome}: a ISO está incompleta ou estragada", nome=self.path.name))
                n -= len(b)
                off = 0
            else:
                off -= z if off >= z else 0
        return b"".join(out)

    def close(self):
        self.f.close()


class Pasta:
    """O mesmo para a pasta que tem PS3_GAME dentro."""
    def __init__(self, path):
        self.path = Path(path)
        self.files = {p.relative_to(self.path).as_posix(): p for p in (self.path / "PS3_GAME").rglob("*") if p.is_file()}
        self._h = (None, None)

    def length(self, name):
        return self.files[name].stat().st_size

    def read(self, name, off, n):
        if self._h[0] != name:
            self.close()
            self._h = (name, open(self.files[name], "rb"))
        self._h[1].seek(off)
        return self._h[1].read(n)

    def close(self):
        if self._h[1]:
            self._h[1].close()
        self._h = (None, None)


# ------------------------------------------------------------------ BIGINSTALL.BIN
def unpack(d, n):
    """Dados de um bloco PMCQ (sem o cabeçalho) -> n bytes. LZ de bytes:
    000lllll = l+1 bytes soltos; lllhhhhh bbbbbbbb = copia l+1 bytes de h:b bytes atrás (l = 7: o comprimento vem no byte seguinte);
    001iiiii = repete o par (distância, comprimento) da posição i do anel com as últimas 32 cópias normais."""
    o, p, ring, w = bytearray(), 0, [(0, 0)] * 32, 0
    try:
        while len(o) < n:
            c = d[p]
            p += 1
            if c < 32:
                o += d[p:p + c + 1]
                p += c + 1
                continue
            if c < 64:
                back, k = ring[c & 31]
            else:
                back, k = (c & 31) << 8 | d[p], c >> 5
                p += 1
                if k == 7:
                    k = d[p]
                    p += 1
                k += 1
                ring[w] = (back, k)
                w = (w + 1) & 31
            s = len(o) - back
            if back == 0 or s < 0:
                raise DiscError(Msg("bloco do {big} estragado", big=BIG))
            o += o[s:s + k] if back >= k else (bytes(o[s:]) * (k // back + 1))[:k]
    except IndexError:
        raise DiscError(Msg("bloco do {big} estragado", big=BIG)) from None
    if len(o) != n or p != len(d):
        raise DiscError(Msg("bloco do {big} estragado", big=BIG))
    return bytes(o)


def parse_desc(b):
    """INSTALLFILE.DESC -> (arquivos {hash: (nome, tamanho)}, blocos [(posição, aberto, comprimido, pedaços)], total aberto, total no disco).
    Pedaço = (tamanho, posição no bloco, posição no arquivo, hash do nome). Comprimido 0 = bloco guardado sem compressão."""
    try:
        magic, a = struct.unpack_from(">2I", b, 0)
        if magic != DESC_MAGIC:
            raise DiscError(Msg("{desc} não reconhecido", desc=DESC))
        total, packed = struct.unpack_from(">2Q", b, 16)
        q, files, blocks = 16 + a, {}, []
        while q < len(b):
            magic, a = struct.unpack_from(">2I", b, q)
            r = q + 16
            if magic == FILE_MAGIC:
                size, key, n = struct.unpack_from(">Q2I", b, r + 8)
                files[key] = (b[r + 24:r + 24 + n].split(b"\0")[0].decode("ascii").replace("\\", "/"), size)
            elif magic == BLOCK_MAGIC:
                pos, opened, comp, _x, _y, n = struct.unpack_from(">4Q2I", b, r)
                blocks.append((pos, opened, comp, [struct.unpack_from(">3QI", b, r + 40 + 28 * i) for i in range(n)]))
            else:
                raise DiscError(Msg("{desc} não reconhecido", desc=DESC))
            q = r + a
    except (struct.error, UnicodeDecodeError):
        raise DiscError(Msg("{desc} não reconhecido", desc=DESC)) from None
    have = dict.fromkeys(files, 0)
    for _p, opened, _c, parts in blocks:
        for n, at, _off, key in parts:
            if key not in have or at + n > opened:
                raise DiscError(Msg("{desc} não reconhecido", desc=DESC))
            have[key] += n
    if any(have[k] != files[k][1] for k in files):
        raise DiscError(Msg("{desc} não reconhecido", desc=DESC))
    for name, _s in files.values():                    # o nome vira caminho no PC: nada de sair da pasta
        if name.startswith("/") or ":" in name or ".." in name.split("/"):
            raise DiscError(Msg("{desc} não reconhecido", desc=DESC))
    return files, blocks, total, packed


class Disco:
    """O disco aberto: src (Iso ou Pasta), code, e o índice do BIGINSTALL.BIN."""
    def __init__(self, path):
        p = Path(path)
        self.src = Pasta(p) if p.is_dir() else Iso(p)
        try:
            self.by = {k.upper(): k for k in self.src.files}
            if "PS3_GAME/PARAM.SFO" not in self.by:
                raise DiscError(Msg("{nome} não tem PS3_GAME/PARAM.SFO: não é um disco de PS3", nome=p.name))
            eboot = self.by.get("PS3_GAME/USRDIR/EBOOT.BIN")
            if not eboot:
                raise DiscError(Msg("{nome}: falta o PS3_GAME/USRDIR/EBOOT.BIN", nome=p.name))
            if self.src.read(eboot, 0, 4) != b"SCE\0":
                raise DiscError(Msg("{nome} ainda está com a criptografia do disco: o launcher só lê a ISO já aberta ou a pasta com PS3_GAME.", nome=p.name))
            d = [k for u, k in self.by.items() if u.endswith("/" + DESC)]
            g = [k for u, k in self.by.items() if u.endswith("/" + BIG)]
            if len(d) != 1 or len(g) != 1:
                raise DiscError(Msg("{nome}: falta o {big} ou o {desc} do disco (PS3_GAME/USRDIR/DATA/SCEA)", nome=p.name, big=BIG, desc=DESC))
            self.desc, self.big = d[0], g[0]
            self.files, self.blocks, self.total, self.packed = parse_desc(self.src.read(self.desc, 0, self.src.length(self.desc)))
            if self.src.length(self.big) != self.packed:
                raise DiscError(Msg("{nome}: o {big} está incompleto", nome=p.name, big=BIG))
        except DiscError:
            self.close()
            raise

    def sfo(self):
        k = self.by["PS3_GAME/PARAM.SFO"]
        return self.src.read(k, 0, self.src.length(k))

    def loose(self):
        """[(nome no disco, caminho relativo à pasta do jogo, tamanho)] dos arquivos soltos que o jogo usa."""
        return [(k, k[9:], self.src.length(k)) for k in self.src.files
                if k.upper().startswith("PS3_GAME/") and k not in (self.big, self.desc) and not k.upper().startswith(("PS3_GAME/PKGDIR/", "PS3_GAME/LICDIR/"))]

    def pieces(self):
        """Percorre o BIGINSTALL.BIN: (nome relativo à pasta do jogo, tamanho do arquivo, posição no arquivo, bytes)."""
        for pos, opened, comp, parts in self.blocks:
            raw = self.src.read(self.big, pos, comp or opened)
            if comp:
                if len(raw) != comp or raw[:4] != b"PMCQ":
                    raise DiscError(Msg("bloco do {big} estragado", big=BIG))
                skip, full = struct.unpack_from("<I", raw, 8)[0], struct.unpack_from("<Q", raw, 24)[0]
                if not opened <= full <= 1 << 26:          # o último bloco abre em 10 MB cheios; o índice conta só o que serve
                    raise DiscError(Msg("bloco do {big} estragado", big=BIG))
                raw = unpack(raw[skip:], full)[:opened]
            if len(raw) != opened:
                raise DiscError(Msg("bloco do {big} estragado", big=BIG))
            for n, at, off, key in parts:
                name, size = self.files[key]
                yield "USRDIR/" + name, size, off, raw[at:at + n]

    def install(self, out, progress=None):
        """Grava em 'out' a pasta do jogo já instalada (a mesma forma da digital). progress(feito, total)."""
        from sony_update import safe_target
        out = Path(out).resolve()
        loose = self.loose()
        sizes = {rel: n for _k, rel, n in loose}
        total, done = sum(sizes.values()) + sum(s for _n, s in self.files.values()), 0
        for key, rel, n in loose:
            target = safe_target(out, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "wb") as w:
                for off in range(0, n, CHUNK):
                    b = self.src.read(key, off, min(CHUNK, n - off))
                    w.write(b)
                    done += len(b)
                    if progress:
                        progress(done, total)
        for rel, size, off, b in self.pieces():
            target = safe_target(out, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "r+b" if target.exists() else "wb") as w:
                w.seek(off)
                w.write(b)
            sizes[rel] = size
            done += len(b)
            if progress:
                progress(done, total)
        for name, size in self.files.values():             # arquivo vazio não tem pedaço nenhum
            if not size:
                target = safe_target(out, "USRDIR/" + name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch()
        for rel, size in sizes.items():
            if safe_target(out, rel).stat().st_size != size:
                raise DiscError(Msg("{nome} saiu com o tamanho errado: o disco está incompleto ou estragado", nome=rel))
        return len(sizes)

    def bytes(self):
        return sum(n for _k, _r, n in self.loose()) + self.total

    def close(self):
        self.src.close()

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        self.close()


if __name__ == "__main__":
    import sys
    with Disco(sys.argv[1]) as d:
        print(f"{len(d.loose())} soltos, {len(d.files)} no {BIG} em {len(d.blocks)} blocos ({d.total / 1e9:.2f} GB abertos)")
