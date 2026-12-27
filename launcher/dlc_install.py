"""T-513/T-015: "Adicionar DLC" -- instala as DLCs do próprio jogador na pasta do jogo 1.20, sem o RPCS3.

Karting (T-010): o DRMManager do jogo varre USRDIR/DRM-*.EDAT e monta o cache de itens liberados; cada DLC comprada
traz um DRM-<n>.EDAT, e a loja baixa o conteúdo dentro do jogo [I]. Um .pkg de DLC (retail ou de depuração, revisão 0)
traz esses .edat (e conteúdo) dentro de USRDIR/. Só se grava o que fica dentro de USRDIR/ (fora EBOOT.BIN): a raiz da
pasta (PARAM.SFO, ícones) não é tocada e nada é apagado.
- .rap: um .edat de licença livre (tipo 3) abre sem ele. Um de licença paga (tipo 1/2) precisa da chave RIF do
  comprador, gravada em <arquivo>.edat.rifkey a partir do .rap da conta (launcher/rap.py; o .rap se chama
  <content id>.rap). Mesma mecânica do All-Stars, provada lá com .edat pagos reais; no Karting o runtime do port
  ainda não existe: a CONFIRMAR quando o 1º build ler o .edat.
- Bug T-540 do All-Stars (corrigido aqui desde o início): um .edat solto vai para a pasta onde o jogo o procura
  (USRDIR/, ou a pasta do homônimo já instalado), nunca para uma subpasta inventada (entitlements/).

Aceita: .pkg (um ou vários), .edat soltos e .rap. Recusa: PKG de outro jogo, update/jogo inteiro (traz
USRDIR/EBOOT.BIN), PKG corrompido, caminho fora da pasta, falta de espaço.

Teste sem nada do jogo:  python -m unittest test_dlc_install   (de dentro de launcher/)
"""
import os
import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pathnorm  # noqa: E402
import rap as rapmod  # noqa: E402
import sony_update  # noqa: E402

TITLE = sony_update.TITLE
UpdateError = sony_update.UpdateError
NEED_UPDATE = "Prepare o jogo 1.20 primeiro (botão PREPARAR O JOGO): a DLC é instalada dentro dele."


class DlcError(UpdateError):
    """Erro com mensagem pronta para a pessoa (já traduzível: o texto base é em português com {campos})."""

    def __init__(self, msg, **fields):
        super().__init__(msg.format(**fields))
        self.base, self.fields = msg, fields


def content_title(content_id):
    """'UP9000-NPUA80848_00-XXXX' -> 'NPUA80848' ('' se não tiver a forma de content id)."""
    parts = content_id.split("-")
    return parts[1][:9] if len(parts) >= 3 and len(parts[1]) >= 9 else ""


def _norm(name):
    return name.replace("\\", "/").strip("/")


# Só estes tipos são gravados de um .pkg de DLC (T-539): os direitos (.edat) e conteúdo .psarc dentro de USRDIR/.
# O .rifkey é gerado pelo launcher a partir do .rap (T-533), nunca vem do pacote.
DLC_EXTS = (".edat", ".bin", ".pck")           # conteúdo de DLC do Karting: a CONFIRMAR com um .pkg de DLC real


def _wanted(name):
    """Só USRDIR/<...>.edat|.bin|.pck é gravado. Compara a forma que o Windows grava (sony_update.norm_name: sem
    ponto/espaço no fim, casefold), para 'USRDIR/EBOOT.BIN.' não passar por outro arquivo (achado T-538)."""
    n = sony_update.norm_name(name)
    return n.startswith("usrdir/") and n.endswith(DLC_EXTS) and n not in ("usrdir/eboot.bin", "usrdir/param.sfo")


def describe(edats):
    """O que os .edat ativam: {'direitos': [nomes dos DRM-*.EDAT], 'outros': n}."""
    out = {"direitos": [], "outros": 0}
    for e in edats:
        n = Path(_norm(str(e))).name
        if n.upper().startswith("DRM-"):
            out["direitos"].append(n)
        else:
            out["outros"] += 1
    out["direitos"] = sorted(set(out["direitos"]))
    return out


def edat_license(path):
    """Tipo de licença de um .edat (NPD: magic, versão, licença) ou None se não for NPD."""
    try:
        with open(path, "rb") as f:
            h = f.read(12)
    except OSError:
        return None
    if len(h) < 12 or h[:4] != b"NPD\0":
        return None
    return struct.unpack(">I", h[8:12])[0]


class DlcPkg:
    """Um .pkg conferido: content id, itens a gravar (USRDIR/) e o que fica de fora."""

    def __init__(self, path, title=TITLE):
        self.path = Path(path)
        try:
            self.pkg = sony_update.PkgFile(self.path, allow_debug=True)
            items = self.pkg.items()
        except UpdateError as e:
            raise DlcError("{arquivo}: o pacote está corrompido ou não é um .pkg do PS3 ({motivo}).",
                           arquivo=self.path.name, motivo=e)
        except OSError as e:
            raise DlcError("{arquivo}: não consegui ler o arquivo ({motivo}).", arquivo=self.path.name, motivo=e)
        self.content_id = self.pkg.content_id
        tid = content_title(self.content_id)
        if tid != title:
            raise DlcError("{arquivo} é de outro jogo ({codigo}); este port é do {titulo}.",
                           arquivo=self.path.name, codigo=tid or self.content_id or "?", titulo=title)
        for n, _o, _s, _d in items:                     # nome perigoso: recusa antes de gravar qualquer coisa
            try:
                sony_update.safe_target(Path("dlc"), n)
            except UpdateError:
                raise DlcError("{arquivo}: o pacote tem um nome de arquivo inválido ou fora da pasta ({nome}); nada foi instalado.",
                               arquivo=self.path.name, nome=n)
        clash = pathnorm.find_conflicts([n for n, _o, _s, d in items if not d], [n for n, _o, _s, d in items if d])
        if clash:                                       # dois itens que o Windows grava no mesmo lugar
            raise DlcError("{arquivo}: o pacote tem um nome de arquivo inválido ou fora da pasta ({nome}); nada foi instalado.",
                           arquivo=self.path.name, nome=" = ".join(clash))
        names = {sony_update.norm_name(n) for n, _o, _s, _d in items}
        if "usrdir/eboot.bin" in names:
            raise DlcError("{arquivo} é uma atualização ou o jogo inteiro, não DLC. Use o botão PREPARAR O JOGO.",
                           arquivo=self.path.name)
        self.files = [(n, s) for n, _o, s, d in items if not d and _wanted(n)]
        self.skipped = [n for n, _o, _s, d in items if not d and not _wanted(n)]
        if not self.files:
            raise DlcError("{arquivo} não tem conteúdo de DLC (nada dentro de USRDIR).", arquivo=self.path.name)
        self.size = sum(s for _n, s in self.files)
        self.edats = [n for n, _s in self.files if n.lower().endswith(".edat")]


def classify(paths, title=TITLE):
    """Separa e confere a seleção: (pkgs conferidos, .edat soltos, .rap, outros). Erro no 1º .pkg inválido."""
    pkgs, edats, raps, other = [], [], [], []
    for p in map(Path, paths):
        ext = p.suffix.lower()
        if ext == ".pkg":
            pkgs.append(DlcPkg(p, title))
        elif ext == ".edat":
            if sony_update.bad_component(p.name):
                raise DlcError("{arquivo}: o pacote tem um nome de arquivo inválido ou fora da pasta ({nome}); nada foi instalado.",
                               arquivo=p.name, nome=p.name)
            if edat_license(p) is None:
                raise DlcError("{arquivo} não é um .edat válido (cabeçalho NPD ausente).", arquivo=p.name)
            edats.append(p)
        elif ext == ".rap":
            try:
                rapmod.read_rap(p)
            except (rapmod.RapError, OSError):
                raise DlcError("{arquivo} não é um .rap válido (um .rap tem 16 bytes).", arquivo=p.name)
            raps.append(p)
        else:
            other.append(p)
    return pkgs, edats, raps, other


def _edat_dest(update_dir, edat):
    """Onde vai um .edat solto (T-540 corrigido): a mesma pasta de um .edat de mesmo nome já instalado; senão
    USRDIR/, onde o DRMManager do jogo procura os DRM-*.EDAT. Nunca uma subpasta inventada."""
    usr = Path(update_dir) / "USRDIR"
    key = edat.name.casefold()
    for old in usr.rglob("*.edat"):
        if old.name.casefold() == key:
            return old
    return usr / edat.name


def apply_raps(update_dir, raps, log=print):
    """T-533: grava <edat>.rifkey (chave RIF do .rap) ao lado de cada .edat pago da pasta do update cujo content id
    tem um .rap na seleção. Devolve {'liberadas': [nomes], 'sem_rap': [.edat pagos sem chave], 'sobrando': [.rap]}."""
    keys = {}
    for r in raps:
        try:
            keys[rapmod.rap_content_id(r)] = rapmod.rap_to_rif(rapmod.read_rap(r))
        except (rapmod.RapError, OSError):
            raise DlcError("{arquivo} não é um .rap válido (um .rap tem 16 bytes).", arquivo=Path(r).name)
    usr = Path(update_dir) / "USRDIR"
    used, freed, missing = set(), [], []
    for e in sorted(usr.rglob("*.edat")):
        if (edat_license(e) or 3) & 3 == 3:
            continue
        cid = rapmod.edat_content_id(e)
        side = e.with_name(e.name + ".rifkey")
        if cid in keys:
            tmp = side.with_name(side.name + ".tmp")
            tmp.write_bytes(keys[cid])
            os.replace(tmp, side)
            used.add(cid)
            freed.append(e.name)
        elif not side.is_file():
            missing.append(e.name)
    sobra = [Path(r).name for r in raps if rapmod.rap_content_id(r) not in used]
    if freed:
        log(f"{len(freed)} DLC(s) comprada(s) liberada(s) com o .rap: {', '.join(freed[:5])}")
    if sobra:
        log(f"{len(sobra)} .rap sem DLC correspondente na pasta do update: {', '.join(sobra[:5])}")
    return {"liberadas": freed, "sem_rap": missing, "sobrando": sobra}


def free_bytes(path):
    return sony_update.free_gb(path) * 2 ** 30


def install(paths, update_dir, log=print, progress=None, free=None, title=None):
    """Instala a seleção na pasta do update (a forma de dev_hdd0/game/NPUA80848). Devolve o resumo:
    {'arquivos': n gravados, 'edat': n, 'pagos': [.edat pagos ainda sem .rap], 'rap': n .rap escolhidos,
     'liberadas': [.edat pagos liberados por um .rap], 'rap_sobrando': [.rap sem .edat], 'ignorados': [...],
     'linhas': linhas do core.check_update, 'ativadas': describe() dos .edat gravados}.
    progress(feito, total) em bytes. Nada é gravado se algum .pkg da seleção for inválido."""
    import core
    upd = Path(update_dir).resolve() if update_dir else Path("")
    title = title or (core.folder_title(upd) if update_dir else TITLE)      # T-484: a DLC tem de ser da edição da pasta
    ok, lines = core.check_update(upd, title) if update_dir else (False, [])
    if not ok:
        raise DlcError(NEED_UPDATE)
    pkgs, edats, raps, other = classify(paths, title)
    if not (pkgs or edats):
        if not raps:
            raise DlcError("Nenhum .pkg ou .edat na seleção.")
    need = sum(p.size for p in pkgs) + sum(e.stat().st_size for e in edats) + (64 << 20)
    have = free if free is not None else free_bytes(upd)
    if have < need:
        raise DlcError("Falta espaço no disco: precisa de {mb:.0f} MB, tem {livre:.0f} MB.",
                       mb=need / 2 ** 20, livre=have / 2 ** 20)
    total = sum(p.size for p in pkgs) + sum(e.stat().st_size for e in edats) or 1
    done, written = 0, []
    for p in pkgs:
        log(f"DLC {p.path.name}: {p.content_id}, {len(p.files)} arquivo(s), {len(p.edats)} .edat"
            + (f" ({len(p.skipped)} arquivo(s) da raiz do pacote não são gravados)" if p.skipped else ""))
        base = done
        try:
            written += p.pkg.extract(upd, only=_wanted,
                                     progress=lambda d, _t, base=base: progress and progress(base + d, total))
        except OSError as e:
            raise DlcError("{arquivo}: não consegui gravar na pasta do update ({motivo}).", arquivo=p.path.name, motivo=e)
        done += p.size
    for e in edats:
        dst = _edat_dest(upd, e)
        try:                                                               # nunca fora da pasta do update
            sony_update.safe_target(upd, dst.relative_to(upd).as_posix())
        except UpdateError:
            raise DlcError("{arquivo}: o pacote tem um nome de arquivo inválido ou fora da pasta ({nome}); nada foi instalado.",
                           arquivo=e.name, nome=e.name)
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(dst.name + ".tmp")
        shutil.copyfile(e, tmp)
        os.replace(tmp, dst)
        written.append(dst)
        done += e.stat().st_size
        if progress:
            progress(done, total)
    edat_paths = [w for w in written if w.suffix.lower() == ".edat"]
    keys = apply_raps(upd, raps, log)
    if raps and not (pkgs or edats) and not keys["liberadas"]:
        raise DlcError("Nenhuma DLC comprada na pasta do update para este .rap ({nomes}). Escolha também o .pkg da DLC.",
                       nomes=", ".join(p.name for p in raps[:3]))
    ok, lines = core.check_update(upd, title)
    return {"arquivos": len(written), "edat": len(edat_paths), "pagos": keys["sem_rap"], "rap": len(raps),
            "liberadas": keys["liberadas"], "rap_sobrando": keys["sobrando"],
            "ignorados": [o.name for o in other], "linhas": lines,
            "ativadas": describe(edat_paths)}
