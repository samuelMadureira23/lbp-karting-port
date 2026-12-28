"""Núcleo do launcher do LBP Karting PC port (T-012). Sem interface: acha, confere, decripta e prepara.

Fluxo de um botão (prepare):
1. acha o jogo: a pasta do RPCS3 (dev_hdd0/game/NPUA80848) ou o .pkg do jogo + as atualizações (pasta updates/);
2. acha a licença .rap (exdata do RPCS3, ao lado do .pkg ou escolhida pela pessoa);
3. se o jogo não estiver na 01.20: atualizações da pasta do usuário; sem elas, a lista da Sony (só com confirmação);
4. decripta o EBOOT.BIN com a .rap e confere o SHA-256 do ELF 1.20 (referencia.json);
5. grava user/estado.json com a pasta do jogo e o ELF pronto. O exe lê esse estado (LBPK_GAME_DIR).

A chave nunca é impressa nem gravada: só o content id, o tipo de licença e o SHA-256 do ELF.
"""
import hashlib
import json
import os
import re
import shutil
import string
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))

import disco  # noqa: E402
from disco import DISC  # noqa: E402  (T-484: a edição americana de disco, BCUS98254)
from i18n import Msg  # noqa: E402

TITLE = "NPUA80848"
CONTENT_ID = "UP9000-NPUA80848_00-UFGLBPKARTING001"
TARGET = "01.20"
ROOT = Path(os.environ.get("LBPK_PORT_DIR") or HERE.parent)
USER_DIR = Path(os.environ.get("LBPK_USER_DIR") or ROOT / "user")
EXE_NAME = "LBPKarting.exe"          # a confirmar quando o 1º build (lbpk-boot) sair
GAME_EXE_NAMES = (EXE_NAME,)


class LaunchError(Exception):
    pass


def reference():
    return json.loads((HERE / "referencia.json").read_text(encoding="utf-8"))


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def parse_sfo(path):
    """PARAM.SFO -> dict (só leitura). {} se não for um SFO."""
    try:
        d = Path(path).read_bytes()
    except OSError:
        return {}
    return parse_sfo_bytes(d)


def parse_sfo_bytes(d):
    if d[:4] != b"\0PSF" or len(d) < 20:
        return {}
    _m, _v, kt, dt, n = struct.unpack_from("<4sIIII", d, 0)
    out = {}
    for i in range(min(n, 256)):
        ko, fmt, ln, _mx, do = struct.unpack_from("<HHIII", d, 20 + i * 16)
        k = d[kt + ko:d.index(b"\0", kt + ko)].decode("ascii", "replace")
        raw = d[dt + do:dt + do + ln]
        out[k] = struct.unpack("<I", raw[:4])[0] if fmt == 0x0404 else raw.split(b"\0", 1)[0].decode("utf-8", "replace")
    return out


def vkey(v):
    try:
        a, b = str(v).split(".")
        return int(a), int(b)
    except ValueError:
        return (0, 0)


# ------------------------------------------------------------------ achar as coisas
def search_roots(env=None, drives=None):
    """Onde procurar o RPCS3: Documentos, Área de trabalho, Downloads, AppData e a raiz de cada disco."""
    env = os.environ if env is None else env
    home = Path(env.get("USERPROFILE") or Path.home())
    roots = [home / "Documents", home / "Desktop", home / "Downloads", home, Path(env.get("APPDATA", home)) / "rpcs3"]
    if drives is None:
        drives = [f"{c}:/" for c in string.ascii_uppercase if os.path.exists(f"{c}:/")]
    roots += [Path(d) for d in drives]
    return roots


def is_rpcs3(p):
    p = Path(p)
    return (p / "dev_hdd0").is_dir() and ((p / "rpcs3.exe").is_file() or (p / "config").is_dir())


def find_rpcs3(roots=None):
    """Pastas do RPCS3 (o próprio root ou um filho com 'rpcs3' no nome)."""
    out = []
    for r in roots if roots is not None else search_roots():
        try:
            cands = [r] + [c for c in r.iterdir() if c.is_dir() and "rpcs3" in c.name.lower()]
        except OSError:
            continue
        for c in cands:
            if is_rpcs3(c) and c not in out:
                out.append(c)
    return out


DISC_MARK = "LBPK_DISCO.json"         # só existe na pasta que o install_from_disc terminou: a do RPCS3 traz só as atualizações


def folder_title(folder):
    """O código da edição de uma pasta do jogo: o do disco só quando install_from_disc a montou (T-484)."""
    g = Path(folder)
    return DISC if (g / DISC_MARK).is_file() and parse_sfo(g / "PARAM.SFO").get("TITLE_ID") == DISC else TITLE


def game_info(game_dir):
    """(ok, versão, linhas) de uma pasta com a forma de dev_hdd0/game/NPUA80848."""
    g = Path(game_dir)
    sfo = parse_sfo(g / "PARAM.SFO")
    title = folder_title(g)
    if sfo.get("TITLE_ID") != title:
        return False, None, [Msg("ERRO: {pasta} não é o LBP Karting digital americano ({certo})", pasta=g, certo=TITLE)]
    ver = sfo.get("APP_VER", "?")
    lines = [f"Jogo {title} versão {ver} em {g}"]
    if not (g / "USRDIR" / "EBOOT.BIN").is_file():
        return False, ver, lines + ["ERRO: falta USRDIR/EBOOT.BIN"]
    if not (g / "USRDIR" / "DATA").is_dir():
        return False, ver, lines + ["ERRO: falta USRDIR/DATA (dados do jogo)"]
    return True, ver, lines


def check_update(folder, title=TITLE):
    """Usado pelo sony_update: a pasta montada tem de ser a 01.20 com EBOOT (os dados vêm do jogo base)."""
    g = Path(folder)
    sfo = parse_sfo(g / "PARAM.SFO")
    if sfo.get("TITLE_ID") != title:
        return False, [f"ERRO: PARAM.SFO não é do {title}"]
    if sfo.get("APP_VER") != TARGET:
        return False, [f"ERRO: versão {sfo.get('APP_VER')} em vez de {TARGET}"]
    if not (g / "USRDIR" / "EBOOT.BIN").is_file():
        return False, ["ERRO: falta USRDIR/EBOOT.BIN"]
    lines = [f"Atualização {TARGET} conferida"]
    n = len(drm_files(g))
    if n:
        lines.append(f"{n} arquivo(s) de direito (DRM-*.EDAT)")
    return True, lines


def dlc_counts(folder):
    """{'edat': n} direitos (DRM-*.EDAT) na pasta do jogo; o .rifkey não conta."""
    return {"edat": len(drm_files(folder))}


def drm_files(folder):
    """Os DRM-*.EDAT de USRDIR: é o que o DRMManager do jogo varre (T-010). Cada DLC comprada traz um."""
    usr = Path(folder) / "USRDIR"
    return sorted({p.name.casefold(): p for p in usr.iterdir() if p.is_file() and p.name.upper().startswith("DRM-")
                   and p.suffix.lower() == ".edat"}.values()) if usr.is_dir() else []


def find_game_in_rpcs3(rpcs3_dirs):
    return [d / "dev_hdd0" / "game" / TITLE for d in rpcs3_dirs if (d / "dev_hdd0" / "game" / TITLE / "PARAM.SFO").is_file()]


RAP_NAME = CONTENT_ID + ".rap"


def find_rap(rpcs3_dirs=(), extra_dirs=()):
    """A .rap com o nome do content id: exdata do RPCS3 ou pastas extras (ao lado do .pkg)."""
    out = []
    for d in rpcs3_dirs:
        out += sorted((Path(d) / "dev_hdd0" / "home").glob(f"*/exdata/{RAP_NAME}"))
    for d in extra_dirs:
        out += sorted(Path(d).glob(RAP_NAME)) + sorted(Path(d).glob(RAP_NAME.lower()))
    return [p for p in out if p.is_file() and p.stat().st_size == 16]


# ------------------------------------------------------------------ por que não serve (T-482: só lê e explica)
CODE_RE = re.compile(r"[A-Z]{4}\d{5}")
REGIONS = {"U": Msg("Estados Unidos"), "E": Msg("Europa"), "J": Msg("Japão"), "A": Msg("Ásia"), "H": Msg("Ásia"), "K": Msg("Coreia")}


def edition_name(code):
    """'BCUS98254' -> 'BCUS98254 (disco, Estados Unidos)'. B... = disco, NP.. = digital; a 3ª letra é a região."""
    kind = Msg("disco") if code[0] == "B" else Msg("digital")
    region = REGIONS.get(code[2])
    return Msg("{codigo} ({tipo}, {regiao})", codigo=code, tipo=kind, regiao=region) if region else \
        Msg("{codigo} ({tipo})", codigo=code, tipo=kind)


def pkg_code(path):
    """O código (TITLE_ID) dentro do content id do cabeçalho de um .pkg; '' se não for um. Só lê os primeiros bytes."""
    try:
        with open(path, "rb") as f:
            h = f.read(0x54)
    except OSError:
        return ""
    if len(h) < 0x54 or h[:4] != b"\x7fPKG":
        return ""
    m = re.match(r"[A-Z]{2}\d{4}-([A-Z]{4}\d{5})_", h[0x30:0x54].split(b"\0", 1)[0].decode("ascii", "replace"))
    return m.group(1) if m else ""


def sfo_code(folder):
    try:
        code = str(parse_sfo(Path(folder) / "PARAM.SFO").get("TITLE_ID", ""))
    except (ValueError, struct.error):                # PARAM.SFO estragado: não diz edição nenhuma
        return ""
    return code if CODE_RE.fullmatch(code) else ""


def pkg_codes(folder):
    d = Path(folder)
    return [c for c in (pkg_code(p) for p in sorted(d.glob("*.pkg")) + sorted(d.glob("updates/*.pkg"))) if c]


def why_folder(folder, as_pkgs=False):
    """Por que a pasta escolhida não serve como jogo (ou, com as_pkgs, como pasta dos .pkg), pelo que há dentro dela."""
    d = Path(folder)
    where = d.name or str(d)
    pkgs = pkg_codes(d)
    if as_pkgs and sfo_code(d) == TITLE:
        return Msg('{onde} já é a pasta do jogo instalado: escolha essa pasta em "Pasta do jogo…", não em "Pasta dos .pkg…".', onde=where)
    if TITLE in pkgs and not as_pkgs:
        return Msg('Os .pkg do jogo estão em {onde}: escolha essa pasta em "Pasta dos .pkg…", não em "Pasta do jogo…".', onde=where)
    if sfo_code(d / "PS3_GAME") == TITLE:
        return Msg('O jogo está uma pasta para dentro: em "Pasta do jogo…", escolha {onde}.', onde=f"{where}\\PS3_GAME")
    codes = list(dict.fromkeys(c for c in [sfo_code(d), sfo_code(d / "PS3_GAME")] + pkgs if c and c != TITLE))
    if codes:
        return Msg("Achei {achados} em {onde}. Essa edição não serve: o port só funciona com as edições americanas do "
                   "LittleBigPlanet Karting, a digital ({certo}) e a de disco ({disco}).",
                   achados=Msg.junta([edition_name(c) for c in codes], ", "), onde=where, certo=TITLE, disco=DISC)
    return Msg('Não há jogo em {onde}. Em "Pasta do jogo…", escolha a pasta {certo}: ela tem PARAM.SFO e USRDIR dentro e, no '
               'RPCS3, fica em dev_hdd0\\game. Se o seu jogo é de disco, escolha a pasta que tem a ISO ou a PS3_GAME. Se está '
               'em .pkg, escolha a pasta dele em "Pasta dos .pkg…".', onde=where, certo=TITLE)


def why_rap(path):
    """Msg se o arquivo existe e não tem os 16 bytes de uma .rap; None = nada a dizer."""
    try:
        n = Path(path).stat().st_size
    except OSError:
        return None
    return None if n == 16 else Msg("{nome} tem {n} bytes e não é uma licença .rap: a licença tem exatamente 16 bytes e se chama "
                                    "{rap}. Mudar o nome de outro arquivo para .rap não funciona.", nome=Path(path).name, n=n, rap=RAP_NAME)


def why_not(game_dir, pkg_dir, pk, raps, rp, pkg_dirs):
    """{'game'|'pkgs'|'lic': Msg} só com o que não serve. O caminho certo devolve {}."""
    out = {}
    if game_dir and sfo_code(game_dir) != TITLE:
        out["game"] = why_folder(game_dir)
    files = pk["base"] + [p for _v, p in pk["updates"]]
    if any(c and c != TITLE for c in map(pkg_code, files)):
        d = files[0].parent
        out["pkgs"] = why_folder(d.parent if d.name.lower() == "updates" else d, as_pkgs=True)
    elif pkg_dir and not files and TITLE not in pkg_codes(pkg_dir):
        out["pkgs"] = why_folder(pkg_dir, as_pkgs=True)
    if raps:
        bad = [why_rap(raps[0])]
    else:                                              # nenhuma .rap boa: há uma com cara de licença e tamanho errado?
        dirs = list(pkg_dirs) + ([Path(game_dir), Path(game_dir).parent] if game_dir else [])
        bad = [why_rap(p) for d in rp for p in sorted((Path(d) / "dev_hdd0" / "home").glob(f"*/exdata/{RAP_NAME}"))]
        bad += [why_rap(p) for d in dirs for p in sorted(Path(d).glob("*.rap"))]
    bad = [b for b in bad if b]
    if bad:
        out["lic"] = bad[0]
    return out


UPDATE_RE = re.compile(r"-A(\d\d)(\d\d)-V\d{4}-PE\.pkg$", re.I)


def classify_pkgs(folder):
    """{'base': [pkg do jogo], 'updates': [(versão, pkg) em ordem]} numa pasta (e na subpasta updates/)."""
    folder = Path(folder)
    files = sorted(set(folder.glob("*.pkg")) | set(folder.glob("updates/*.pkg")), key=lambda p: p.name.lower())
    base, ups = [], []
    for p in files:
        m = UPDATE_RE.search(p.name)
        if m:
            ups.append((f"{m.group(1)}.{m.group(2)}", p))
        elif p.stat().st_size > 1 << 30:
            base.append(p)
    ups.sort(key=lambda x: vkey(x[0]))
    return {"base": base, "updates": ups}


def list_pkg(path):
    """Só a listagem (nada é extraído): content id, nº de itens, tamanho e se tem EBOOT e PARAM.SFO."""
    import sony_update
    pk = sony_update.PkgFile(path)
    items = pk.items()
    names = {n.replace("\\", "/").upper() for n, _o, _s, _d in items}
    return {"content_id": pk.content_id, "items": len(items), "bytes": sum(s for _n, _o, s, d in items if not d),
            "eboot": "USRDIR/EBOOT.BIN" in names, "sfo": "PARAM.SFO" in names,
            "data": any(n.startswith("USRDIR/DATA/") for n in names)}


# ------------------------------------------------------------------ edição de disco (T-484)
def find_disc(path):
    """(origem, None) se o que a pessoa escolheu é o disco americano; (None, Msg) se é um disco que não dá para usar; senão (None, None)."""
    why = None
    for p in disco.candidates(path):
        try:
            if p.is_dir():
                if sfo_code(p / "PS3_GAME") != DISC:
                    continue                                       # outra edição: quem explica é o why_folder
                with disco.Disco(p):
                    return p, None
            with disco.Disco(p) as d:
                code = str(parse_sfo_bytes(d.sfo()).get("TITLE_ID", ""))
            if code == DISC:
                return p, None
            why = why or Msg("Achei {achados} em {onde}. Essa edição não serve: o port só funciona com as edições americanas do "
                             "LittleBigPlanet Karting, a digital ({certo}) e a de disco ({disco}).",
                             achados=edition_name(code) if CODE_RE.fullmatch(code) else code, onde=p.name, certo=TITLE, disco=DISC)
        except disco.DiscError as e:
            why = why or e.args[0]
        except (OSError, ValueError, struct.error):
            why = why or Msg("{nome}: a ISO está incompleta ou estragada", nome=p.name)
    return None, why


def disc_dest():
    return USER_DIR / "jogo" / DISC


def disc_updates(dirs, target=None):
    """[(versão, .pkg)] das atualizações do DISCO até a 1.20 (a 1.21, que só o disco tem, é outra compilação)."""
    out = {}
    for d in dirs:
        for v, p in classify_pkgs(d)["updates"] if Path(d).is_dir() else []:
            if vkey(v) <= vkey(target or TARGET) and pkg_code(p) == DISC:
                out.setdefault(v, p)
    return sorted(out.items(), key=lambda x: vkey(x[0]))


def install_from_disc(src, dest=None, progress=None, log=print):
    """Monta em dest a pasta do jogo instalado: os arquivos soltos do disco e os 5.845 do BIGINSTALL.BIN (~7,5 GB)."""
    import sony_update
    final = Path(dest or disc_dest())
    stage = final.with_name(final.name + ".novo")
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    with disco.Disco(src) as d:
        need = d.bytes() / 2 ** 30 + 3                             # + as atualizações e folga
        free = sony_update.free_gb(stage)
        if free < need:
            raise LaunchError(Msg("espaço livre insuficiente: precisa de {n} GB, tem {tem} GB", n=f"{need:.0f}", tem=f"{free:.0f}"))
        n = d.install(stage, lambda a, b: progress and progress(a, b))
    (stage / DISC_MARK).write_text(json.dumps({"arquivos": n}), encoding="utf-8")
    ok, _v, lines = game_info(stage)
    if not ok:
        raise LaunchError(lines[-1])
    if final.exists():
        shutil.rmtree(final)
    sony_update._replace_retry(stage, final)
    log(Msg("Disco montado: {n} arquivos.", n=n))
    return final


def _update_disc(gdir, ver, ups, log, sony, ref, progress):
    """Leva a pasta montada do disco até a 1.20, com as atualizações da pessoa ou, se ela aceitar, com as da Sony."""
    import sony_update
    rd = ref["disco"]
    want = {p["version"]: p for p in rd["update_pkgs"] if vkey(p["version"]) > vkey(ver)}
    have = {v: p for v, p in ups if v in want}
    if set(have) == set(want):
        chain = [have[v] for v in sorted(want, key=vkey)]
        log(f"Aplicando {len(chain)} atualização(ões) da sua pasta...")
        for v, p in have.items():
            if p.stat().st_size != want[v]["size"] or want[v]["sha1"] not in sony_update._sha1_variants(p)[:2]:
                raise LaunchError(Msg("{nome} está incompleto ou estragado", nome=p.name))
        for i, p in enumerate(chain):                              # o PARAM.SFO por último: se parar no meio, a versão não mente
            pk, sfo = sony_update.PkgFile(p), lambda n: n.replace("\\", "/").upper() == "PARAM.SFO"
            pk.extract(gdir, only=lambda n: not sfo(n), progress=lambda a, b, i=i: progress and progress((i + a / b) / len(chain)))
            pk.extract(gdir, only=sfo)
    elif sony is not None:
        sref = dict(rd, version=TARGET)
        chain, total, _verified = sony_update.plan(log=log, ref=sref, title=DISC)
        if not sony(chain, total):
            raise LaunchError(f"o jogo está na {ver}; o port precisa da {TARGET}")
        got = sony_update.install(chain, root=USER_DIR / "sony_update", log=log, ref=sref, title=DISC)
        files = sorted((p for p in got.rglob("*") if p.is_file()), key=lambda p: p.name.upper() == "PARAM.SFO")
        for p in files:
            t = Path(gdir) / p.relative_to(got)
            t.parent.mkdir(parents=True, exist_ok=True)
            os.replace(p, t)
        shutil.rmtree(got, ignore_errors=True)
    else:
        raise LaunchError(f"o jogo está na {ver}; o port precisa da {TARGET}")
    ok, lines = check_update(gdir, DISC)
    if not ok:
        raise LaunchError(lines[-1])
    log(lines[0])


def known_elf(sha, ref=None):
    """O ELF 1.20 de uma das duas edições americanas? O código das duas é o mesmo (T-484)."""
    ref = ref or reference()
    return bool(sha) and sha in (ref["elf_sha256"], ref.get("disco", {}).get("elf_sha256"))


def install_from_pkgs(base, updates, dest, progress=None, log=print):
    """Extrai o jogo base e as atualizações em ordem (a mais nova sobrescreve) em dest/NPUA80848. Grande (~7,5 GB)."""
    import shutil
    import sony_update
    dest = Path(dest)
    stage, final = dest / (TITLE + ".novo"), dest / TITLE
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    seq = [base] + [p for _v, p in updates]
    for i, p in enumerate(seq):
        pk = sony_update.PkgFile(p)
        if not pk.content_id.startswith(CONTENT_ID[:19]):
            raise LaunchError(f"{Path(p).name} é de outro jogo ({pk.content_id})")
        log(f"Extraindo {Path(p).name} ({pk.item_count} itens)...")
        pk.extract(stage, progress=lambda d, t, i=i: progress and progress((i + d / t) / len(seq)))
    ok, _v, lines = game_info(stage)
    if not ok:
        raise LaunchError(lines[-1])
    if final.exists():
        shutil.rmtree(final)
    stage.rename(final)
    return final


# ------------------------------------------------------------------ decriptar
def decrypt_eboot(eboot, rap_path, dest, ref=None, progress=None):
    """EBOOT.BIN + .rap -> ELF 1.20 conferido pelo SHA-256. Devolve o SHA. O do disco não usa .rap."""
    import rap
    import selfdec
    ref = ref or reference()
    data = Path(eboot).read_bytes()
    h = selfdec.parse_header(data)
    npd = selfdec.npd_info(h["controls"])
    if npd is None:
        raise LaunchError("o EBOOT.BIN não é NPDRM (não é a versão digital)")
    lic, cid = npd
    want = ref["elf_sha256"]
    if cid.upper() == ref.get("disco", {}).get("content_id") and lic == selfdec.LICENSE_FREE:
        want = ref["disco"]["elf_sha256"]
    elif cid.upper() != CONTENT_ID:
        raise LaunchError(f"o EBOOT é de outro conteúdo ({cid})")
    klic = None
    if lic != selfdec.LICENSE_FREE:
        if not rap_path:
            raise LaunchError("falta a licença .rap do jogo")
        if rap.rap_content_id(rap_path) != CONTENT_ID:
            raise LaunchError("a .rap escolhida é de outro conteúdo")
        klic = rap.rap_to_rif(rap.read_rap(rap_path))
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp")
    sha = selfdec.decrypt_file(eboot, tmp, progress=progress, klicensee=klic)
    if sha != want:
        tmp.unlink(missing_ok=True)
        raise LaunchError(f"o ELF decriptado não é o da 1.20 (SHA {sha[:12]}…): EBOOT ou .rap errados")
    os.replace(tmp, dest)
    return sha


# ------------------------------------------------------------------ preparar
def elf_dest():
    return USER_DIR / "eboot" / f"EBOOT_{TARGET}.elf"


def guard_real_user_write(path):
    """T-347: nome que o nucleo chama antes de gravar (prep_tempos). No All-Stars ele recusa teste gravando no user\\ real
    (T-921); o Karting ainda nao tem essa trava, entao aqui nao faz nada (o comportamento de antes da troca)."""


def load_state():
    try:
        return json.loads((USER_DIR / "estado.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(st):
    USER_DIR.mkdir(parents=True, exist_ok=True)
    tmp = USER_DIR / "estado.json.tmp"
    tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, USER_DIR / "estado.json")


def discover(game_dir=None, rap_path=None, pkg_dir=None, roots=None):
    """O que existe na máquina, sem mudar nada. Devolve um dicionário para a tela e para prepare()."""
    rp = find_rpcs3(roots)
    games = [Path(game_dir)] if game_dir else find_game_in_rpcs3(rp)
    pkg_dirs = [Path(pkg_dir)] if pkg_dir else [ROOT / "jogo", ROOT]
    pk = {"base": [], "updates": []}
    for d in pkg_dirs:
        c = classify_pkgs(d) if d.is_dir() else pk
        if c["base"] or c["updates"]:
            pk = c
            break
    raps = [Path(rap_path)] if rap_path else find_rap(rp, pkg_dirs)
    disc, why = None, {}
    if game_dir and sfo_code(game_dir) != TITLE:                   # T-484: a edição de disco
        disc, bad = find_disc(game_dir)
        if bad:
            why = {"game": bad}
    if not games and not pk["base"] and not game_dir and game_info(disc_dest())[0]:
        games = [disc_dest()]                                      # montada numa vez anterior: não precisa mais do disco
    if disc or (games and sfo_code(games[0]) == DISC and game_info(games[0])[0]):
        folders = [Path(pkg_dir)] if pkg_dir else ([disc if disc.is_dir() else disc.parent] if disc else []) + pkg_dirs
        ups = disc_updates(folders)
        if disc:
            games = [disc_dest()] if game_info(disc_dest())[0] else []
        return {"rpcs3": rp, "games": games, "pkgs": {"base": [], "updates": ups}, "raps": [], "disc": disc or games[0], "why": {}}
    if why:
        return {"rpcs3": rp, "games": games, "pkgs": pk, "raps": raps,
                "why": dict({k: v for k, v in why_not(game_dir, pkg_dir, pk, raps, rp, pkg_dirs).items() if k == "pkgs"}, **why)}
    return {"rpcs3": rp, "games": games, "pkgs": pk, "raps": raps,
            "why": why_not(game_dir, pkg_dir, pk, raps, rp, pkg_dirs)}


STEPS = ("jogo", "atualizacao", "licenca", "elf", "programas", "montar", "shaders")


def prepare(found, log=print, progress=None, sony=None, ref=None, step=None, shader_progress=None, confirm=None):
    """Prepara a pasta do port. sony(chain, total) -> bool pergunta à pessoa antes de baixar da Sony (None = não baixa).
    step(nome, estado) com estado run|ok|skip|fail para a tela (STEPS). Erro = LaunchError com frase pronta.
    confirm(texto) -> bool pergunta antes de instalar programas (T-317; None = não instala, só diz o que falta)."""
    ref = ref or reference()
    step = step or (lambda *_: None)
    cur = ["jogo"]

    def at(name, state="run"):
        cur[0] = name
        step(name, state)
    try:
        at("jogo")
        game = None
        why = found.get("why") or {}
        for g in found["games"]:
            ok, ver, lines = game_info(g)
            for ln in lines if ok or ver or "game" not in why else [why["game"]]:
                log(ln)
            if ok:
                game = (g, ver)
                break
        disc = found.get("disc")
        if game is None and disc:
            log("Montando o jogo a partir do disco (pode levar alguns minutos)...")
            g = install_from_disc(disc, None, progress, log)
            game = (g, game_info(g)[1])
        if game is None and found["pkgs"]["base"] and "pkgs" not in why:
            log("Jogo não instalado: extraindo do .pkg (pode levar alguns minutos)...")
            g = install_from_pkgs(found["pkgs"]["base"][0], found["pkgs"]["updates"], USER_DIR / "jogo", progress, log)
            game = (g, game_info(g)[1])
        if game is None and why:                       # a do jogo já foi ao registro; aqui saem as outras, e a tela mostra todas
            for k in ("pkgs", "lic"):
                if k in why and why[k] != why.get("game"):
                    log(why[k])
        if game is None:
            raise LaunchError("não achei o jogo: instale no RPCS3 ou escolha a pasta com o .pkg")
        gdir, ver = game
        step("jogo", "ok")
        at("atualizacao")
        eboot = gdir / "USRDIR" / "EBOOT.BIN"
        if disc:
            if ver != TARGET:
                _update_disc(gdir, ver, found["pkgs"]["updates"], log, sony, ref, progress)
            step("atualizacao", "ok" if ver != TARGET else "skip")
        elif vkey(ver) < vkey(TARGET):
            ups = [p for v, p in found["pkgs"]["updates"] if vkey(v) > vkey(ver)]
            if ups:
                log(f"Aplicando {len(ups)} atualização(ões) da sua pasta...")
                eboot = _eboot_from_updates(ups, log)
            elif sony is not None:
                import sony_update
                chain, total, _verified = sony_update.plan(log=log, ref=ref)
                if not sony(chain, total):
                    raise LaunchError(f"o jogo está na {ver}; o port precisa da {TARGET}")
                eboot = sony_update.install(chain, root=USER_DIR / "sony_update", log=log, ref=ref) / "USRDIR" / "EBOOT.BIN"
            else:
                raise LaunchError(f"o jogo está na {ver}; o port precisa da {TARGET}")
            step("atualizacao", "ok")
        else:
            step("atualizacao", "skip")
        at("licenca")
        if "lic" in why:
            raise LaunchError(why["lic"])
        if not found["raps"] and not disc:
            raise LaunchError("não achei a licença .rap do jogo (exdata do RPCS3): escolha o arquivo")
        step("licenca", "skip" if disc else "ok")                  # o EBOOT do disco não tem licença por pessoa
        rap_path = None if disc else found["raps"][0]
        want = ref["disco"]["elf_sha256"] if disc else ref["elf_sha256"]
        at("elf")
        dest = elf_dest()
        if dest.is_file() and sha256_file(dest) == want:
            log("ELF 1.20 já pronto e conferido.")
            sha = want
        else:
            log("Decriptando o EBOOT do disco..." if disc else "Decriptando o EBOOT com a sua licença...")
            sha = decrypt_eboot(eboot, rap_path, dest, ref, progress)
            log(f"ELF 1.20 conferido (SHA-256 {sha[:8]}…).")
        step("elf", "ok")
        # Guarde apenas a localização da licença local. play_env a lê no JOGAR.
        st = dict(load_state(), game_dir=str(gdir), elf=str(dest), elf_sha256=sha,
                  version=TARGET, rap=str(rap_path or ""))
        save_state(st)
        _montar_steps(st, gdir, log, progress, step, at, confirm)
        at("shaders")
        _shaders_step(st, log, shader_progress, step)
    except LaunchError:
        step(cur[0], "fail")
        raise
    except Exception:
        step(cur[0], "fail")
        raise
    log(f"Pasta do port pronta: {USER_DIR}")
    return st


def kit_mode(root=None):
    """T-317: pasta de amigo (o pacote traz src/ e o ORIGEM_KIT.json): o PREPARAR também lifta e compila o exe.
    No PC de desenvolvimento (build-dono, .git) o montar fica de fora; LBPK_KIT_MONTAR=1 força (teste)."""
    root = Path(root or ROOT)
    if os.environ.get("LBPK_KIT_MONTAR") == "1":
        return True
    return (root / "ORIGEM_KIT.json").is_file() and (root / "src" / "ps3recomp").is_dir() and not is_dev(root)


def _montar_steps(st, gdir, log, progress, step, at, confirm):
    """T-317: programas que faltam (com confirmação) e o montar (lift PPU/SPU + compilar) do launcher/kit_montar.py."""
    if not kit_mode():
        step("programas", "skip")
        step("montar", "skip")
        return
    import kit_montar
    at("programas")
    falta = [k for k, ok in kit_montar.check_tools().items() if not ok]
    if falta:
        linhas = [f"  - {k}: {kit_montar.TOOLS[k][1]}, {kit_montar.TOOLS[k][2]}" for k in falta]
        txt = ("Para montar o jogo faltam estes programas (fontes oficiais; instalar aceita a licença de cada um):\n"
               + "\n".join(linhas) + "\n\nInstalar agora?")
        for ln in linhas:
            log(ln.strip())
        if confirm is None or not confirm(txt):
            raise LaunchError("faltam programas para montar o jogo: " + ", ".join(falta))
        for k in falta:
            log(f"Instalando {k}...")
            try:
                kit_montar.install_tool(k, log=log)
            except Exception as e:  # noqa: BLE001 - a frase vai para a tela
                raise LaunchError(f"não consegui instalar {k}: {e}")
        falta = [k for k, ok in kit_montar.check_tools().items() if not ok]
        if falta:
            raise LaunchError("ainda faltam: " + ", ".join(falta) + " (feche e abra o launcher e tente de novo)")
    step("programas", "ok")
    at("montar")
    icon = Path(gdir) / "ICON0.PNG"
    import prep_tempos                                   # tempo de cada etapa em user/logs/preparo_tempos.txt
    tempos = prep_tempos.Tempos(logs_dir() / prep_tempos.ARQUIVO)
    tempos.comeco("Montar")
    try:
        exe = kit_montar.montar(st["elf"], st.get("elf_sha256"), log=log, progress=progress,
                                icon=str(icon) if icon.is_file() else "", tempos=tempos)
    except kit_montar.MontarError as e:
        tempos.fim(ok=False)
        raise LaunchError(f"{e} (detalhes em user\\logs\\montar.log)")
    tempos.fim()
    log(f"Jogo montado: {exe}")
    step("montar", "ok")


def _shaders_step(st, log, progress, step):
    """Pré-compila o que der e, por fim, garante o arquivo único de shaders (T-421), que não depende do resultado do preparo."""
    import shader_pack
    _precompila(st, log, progress, step)
    if exe_path().is_file():
        shader_pack.garante(exe_path(), shader_env(st), log, logs=logs_dir())


def _precompila(st, log, progress, step):
    """Gancho dos shaders: com o exe do port e a opção --precompile-shaders pré-compila; senão pula sem erro."""
    import shader_cache
    exe = exe_path()
    if not exe.is_file():
        log("Shaders: o executável do port ainda não existe; pré-compilação fica para quando ele existir.")
        return step("shaders", "skip")
    if not shader_cache.supports_precompile(exe):
        log("Shaders: este executável não pré-compila; o jogo compila jogando.")
        return step("shaders", "skip")
    if not shader_cache.needs_precompile(exe, st["game_dir"], TARGET, env=shader_env(st)):
        log("Shaders: biblioteca já pronta para este executável e estes arquivos do jogo.")
        return step("shaders", "ok")
    if not st.get("elf") or not Path(st["elf"]).is_file():
        log("Shaders: falta o ELF do jogo decriptado; o jogo compila jogando.")
        return step("shaders", "skip")
    log("Shaders: pré-compilando em prioridade baixa (só na 1ª vez, ou ao trocar de executável). Pode levar alguns minutos; dá para usar o PC enquanto isso.")
    code = shader_cache.precompile(exe, st["elf"], shader_env(st), st["game_dir"], TARGET, progress=progress, logs=logs_dir())
    tabela = shader_cache.dado(exe, shader_cache.TABELA)
    if code == shader_cache.SO_VERTICES and not tabela:                    # T-440 e T-359: os shaders do disco estão prontos
        log("Shaders: prontos. O que faltar o jogo compila jogando.")
        return step("shaders", "ok")
    if code != 0 and not tabela:
        # T-425: sem a tabela o exe não sabe que combinações montar e sai com erro de cobertura. Não é motivo para barrar o jogo.
        log("Shaders: preparo incompleto (falta a tabela de combinações); o que faltar é compilado jogando.")
        return step("shaders", "skip")
    if code != 0:
        raise LaunchError(f"a pré-compilação de shaders falhou (código {code}); veja user/logs/shaders.log")
    step("shaders", "ok")


def _eboot_from_updates(ups, log):
    """Extrai só PARAM.SFO e USRDIR/EBOOT.BIN das atualizações (a mais nova vence). Os dados do jogo não mudam aqui."""
    import sony_update
    out = USER_DIR / "update"
    for p in ups:
        sony_update.PkgFile(p).extract(out, only=lambda n: n.replace("\\", "/").upper() in ("PARAM.SFO", "USRDIR/EBOOT.BIN"))
    ok, lines = check_update(out)
    for ln in lines:
        log(ln)
    if not ok:
        raise LaunchError(lines[-1])
    return out / "USRDIR" / "EBOOT.BIN"


def direct_exe(root=None):
    """O exe de uma cópia de amigo: build/LBPKarting.exe (o que o PREPARAR compila, T-317) ou o da raiz."""
    root = Path(root or ROOT)
    for p in (root / "build" / EXE_NAME, root / EXE_NAME):
        if p.is_file():
            return p
    return None


def exe_path():
    return direct_exe() or ROOT / "build" / EXE_NAME


# ------------------------------------------------------------------ utilidades do molde do All-Stars
def atomic_write(path, text):
    """Grava o texto inteiro ou nada: escreve num .tmp ao lado e troca (um ini/json pela metade quebra o launcher)."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def logs_dir(root=ROOT):
    return Path(root) / "user" / "logs"


def is_dev(root=ROOT):
    """Pasta de desenvolvimento (tem .git): o atualizador nunca baixa nela."""
    return (Path(root) / ".git").exists()


def running_games(root=ROOT):
    """[(pid, caminho)] dos exes do jogo abertos a partir desta pasta do port. Só Windows; fora dele, []."""
    if os.name != "nt":
        return []
    import ctypes
    import ctypes.wintypes as W
    k, ps = ctypes.windll.kernel32, ctypes.windll.psapi
    arr, need = (W.DWORD * 4096)(), W.DWORD()
    if not ps.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(need)):
        return []
    dirs = [str(Path(root) / d).lower() for d in ("", "build", "build-lbpk", "jogo")]
    dirs = [d.rstrip("\/") for d in dirs]
    names = {n.lower() for n in GAME_EXE_NAMES}
    out = []
    for pid in arr[:need.value // ctypes.sizeof(W.DWORD)]:
        h = k.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            continue
        try:
            buf, n = ctypes.create_unicode_buffer(1024), W.DWORD(1024)
            if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                path = Path(buf.value)
                if path.name.lower() in names and str(path.parent).lower().rstrip("\/") in dirs:
                    out.append((pid, str(path)))
        finally:
            k.CloseHandle(h)
    return out


# Variáveis que o exe lê (família ps3recomp: PS3_*; as LBPK_* são as do launcher). A CONFIRMAR com o lbpk-boot (hub fora do ar).
ENV_NAMES = ("PS3_VFS_ROOT", "PS3_SAVEDATA_PERSIST", "PS3_TITLE", "PS3_HDD1_ROOT", "PORT_UI_LANG",
             "LBPK_GAME_DIR", "LBPK_ELF", "LBPK_USER_DIR", "PS3_HDD0_ROOT", "PS3_EDAT_CACHE_DIR", "PS3_RIF_KEY")


def play_env(st, ui_lang="en", root=None, base=None):
    """Ambiente do jogo com a pasta do jogo DO usuário. st = estado.json (game_dir, elf). Devolve (env, tag)."""
    root = Path(root or ROOT)
    user = Path(os.environ.get("LBPK_USER_DIR") or USER_DIR)
    env = dict(os.environ if base is None else base)
    env.update({
        "PS3_VFS_ROOT": str(st.get("game_dir", "")), "PS3_SAVEDATA_PERSIST": "1",
        "PS3_TITLE": "LittleBigPlanet Karting", "PORT_UI_LANG": "pt" if ui_lang == "pt" else "en",
        "LBPK_GAME_DIR": str(st.get("game_dir", "")), "LBPK_ELF": str(st.get("elf", "")), "LBPK_USER_DIR": str(user),
        # cache do jogo limpo a cada partida (cache.idx truncado trava o boot no All-Stars, T-219); saves em user\saves
        "PS3_HDD1_ROOT": str(user / "cache" / "launcher-jogo"),
    })
    # T-317: o que o scripts\run.ps1 faz para o exe (478f102), na cópia do amigo: /dev_hdd0 próprio em user\hdd0 com
    # game\NPUA80848 = junção para a pasta do jogo (saves e caches nunca caem no RPCS3), cache EDAT em user\cache\edat e a
    # chave RIF tirada EM MEMÓRIA da .rap da pessoa (nada gravado nem impresso; tools/rif_env.py faz o mesmo no PC de dev).
    env.setdefault("PS3_HDD0_ROOT", str(user / "hdd0"))
    env.setdefault("PS3_EDAT_CACHE_DIR", str(user / "cache" / "edat"))
    if not env.get("PS3_RIF_KEY") and st.get("rap") and Path(st["rap"]).is_file():
        try:
            import rap
            env["PS3_RIF_KEY"] = rap.rap_to_rif(rap.read_rap(st["rap"])).hex()
        except Exception:  # noqa: BLE001 - sem a chave o jogo diz o que falta; o launcher não cai
            pass
    return env, "launcher-jogo"


def shader_env(st, root=None, vals=None, base=None):
    """Ambiente do preparo dos shaders = o do JOGAR direto (play_command): o texto dos shaders e a root signature dependem das
    chaves do jogo, e o que for preparado com outras não serve para ele."""
    root = Path(root or ROOT)
    env = dict(os.environ if base is None else base)
    env.update(settings_env(load_settings() if vals is None else vals))
    for k, v in perf_env(root).items():
        env.setdefault(k, v)
    env.update(play_env(st, root=root, base={})[0])
    return env


def ready_dirs(env, game_dir):
    """T-317: cria o /dev_hdd0 do port com a junção para o jogo e limpa o /dev_hdd1 (cache do jogo) antes de cada partida
    (run.ps1: cache.idx truncado de um jogo fechado no meio trava o boot seguinte)."""
    hdd1 = Path(env["PS3_HDD1_ROOT"])
    shutil.rmtree(hdd1, ignore_errors=True)
    hdd1.mkdir(parents=True, exist_ok=True)
    Path(env["PS3_EDAT_CACHE_DIR"]).mkdir(parents=True, exist_ok=True)
    link = Path(env["PS3_HDD0_ROOT"]) / "game" / ((game_dir and sfo_code(game_dir)) or TITLE)
    if game_dir and not link.exists():
        link.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(f'cmd /d /c mklink /J "{link}" "{game_dir}"', capture_output=True, creationflags=0x08000000)
    return link.exists()


# ================================================================== T-312: opções e JOGAR (base do launcher do All-Stars)
# O exe do Karting é do mesmo fork (ps3recomp allstars-port): lê as mesmas chaves de vídeo/áudio/controle e o mesmo
# port_settings.ini da raiz (o menu F3 grava nele; PORT_SETTINGS_INI, senão <pasta do exe>\..\port_settings.ini).
import configparser  # noqa: E402
import io  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

SETTINGS_FILE = ROOT / "port_settings.ini"

# idioma do sistema do PS3 (PS3_SYSTEM_LANG); o jogo usa o que tiver, senão cai no inglês
GAME_LANGS = {"Inglês (EUA)": "1", "Francês": "2", "Espanhol": "3", "Alemão": "4", "Italiano": "5",
              "Português (Brasil)": "17"}

# (secao, chave, rotulo, valores, padrao, variavel que o exe lê). Conferido em 16/11 no build-dono (int19): o exe tem
# RSX_RES_SCALE, PORT_WINDOW, RSX_VSYNC, RSX_OVERLAY(_POS), RSX_ANISO, RSX_FXAA, RSX_SHARPEN, PAD_TYPE, PAD_KEYMAP_FILE,
# PORT_AUDIO_MUTE/VOLUME, PS3_SYSTEM_LANG. Fora (o exe do Karting não lê): limite/taxa de fps, painel de rede, avisos
# de troféu, Vulkan. exe_reads() confere no exe instalado e a tela mostra 'ainda não' no que faltar.
def valid_lan_ip(value):
    """Mesmas redes que lbpk_online_from_settings no executável."""
    from ipaddress import IPv4Address
    try:
        a, b, _, _ = IPv4Address(value).packed
    except ValueError:
        return False
    return a in (10, 26, 127) or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)


SETTINGS = [
    ("online", "nick", "Apelido", None, "", None),
    ("online", "servidor", "IP do amigo", None, "", None),
    ("online", "hospedar", "Hospedar neste PC", ["nao", "sim"], "nao", None),
    ("video", "resolucao_interna", "Resolução interna", ["720p (1x)", "1440p (2x)", "4K (3x)"], "720p (1x)", "RSX_RES_SCALE"),
    ("video", "modo_janela", "Janela / sem borda / tela cheia", ["janela", "sem_borda", "tela_cheia"], "janela", "PORT_WINDOW"),
    ("desempenho", "limite_quadros", "Quadros por segundo", ["30", "60"], "60", "PORT_FPS_CAP"),    # T-523 (Dono 28/12): so 30 e 60; a chave do ini fica com o nome antigo porque o F3 do jogo grava nela
    ("video", "vsync", "VSync", ["0", "1"], "0", "RSX_VSYNC"),
    ("video", "mostrar_fps", "Mostrar fps", ["titulo", "so_fps", "fps_grafico", "completo"], "titulo", "RSX_OVERLAY"),
    ("video", "posicao_fps", "Canto do fps na tela", ["tl", "tr", "bl", "br"], "tl", "RSX_OVERLAY_POS"),
    ("video", "anisotropia", "Filtro anisotrópico", ["desligado", "4x", "8x", "16x"], "desligado", "RSX_ANISO"),
    ("video", "antisserrilhado", "Antisserrilhado", ["desligado", "FXAA"], "desligado", "RSX_FXAA"),
    ("video", "nitidez", "Nitidez", ["0", "25", "50", "75", "100"], "0", "RSX_SHARPEN"),
    ("controles", "tipo", "Tipo de controle", ["auto", "ds4", "ds5", "xbox"], "auto", "PAD_TYPE"),
    ("controles", "keymap", "Arquivo de teclas (teclado)", None, "", "PAD_KEYMAP_FILE"),
    ("audio", "som", "Som", ["ligado", "mudo"], "ligado", "PORT_AUDIO_MUTE"),
    ("audio", "volume", "Volume (%)", [str(n) for n in range(0, 101, 5)], "100", "PORT_AUDIO_VOLUME"),
    ("idioma", "jogo", "Idioma do jogo", list(GAME_LANGS), "Inglês (EUA)", "PS3_SYSTEM_LANG"),
]

OPT_LABELS = {
    ("desempenho", "limite_quadros"): {"30": "30 (igual ao PS3)", "60": "60 (travado em 60)"},
    ("video", "modo_janela"): {"janela": "Janela", "sem_borda": "Sem borda", "tela_cheia": "Tela cheia"},
    ("video", "vsync"): {"0": "Desligado", "1": "Ligado"},
    ("video", "mostrar_fps"): {"titulo": "Só no título da janela", "so_fps": "Na tela: só fps",
                               "fps_grafico": "Na tela: fps + gráfico", "completo": "Na tela: completo"},
    ("video", "posicao_fps"): {"tl": "Superior esquerdo", "tr": "Superior direito", "bl": "Inferior esquerdo",
                               "br": "Inferior direito"},
    ("video", "anisotropia"): {"desligado": "Desligado"},
    ("video", "antisserrilhado"): {"desligado": "Desligado"},
    ("video", "nitidez"): {"0": "Desligada"},
    ("audio", "som"): {"ligado": "Ligado", "mudo": "Mudo"},
    ("controles", "tipo"): {"auto": "Automático", "ds4": "DualShock 4", "ds5": "DualSense (PS5)", "xbox": "Xbox / XInput"},
    ("idioma", "jogo"): {n: n for n in GAME_LANGS},
}
RES_SCALE = {"720p (1x)": None, "1440p (2x)": "2", "4K (3x)": "3"}
# valores antigos do ini (versões velhas do F3 gravavam 'na_tela')
LEGACY = {("video", "mostrar_fps"): {"na_tela": "completo", "nao": "titulo"}, ("video", "antisserrilhado"): {"SMAA": "FXAA"},
          ("video", "resolucao_interna"): {"1080p (1,5x)": "720p (1x)"},
          ("desempenho", "limite_quadros"): {"sem_limite": "60"}}      # T-523: padrao antigo, e o que o F3 ainda grava
OVERLAY_MODES = {"so_fps": "1", "fps_grafico": "2", "completo": "3"}


def display_value(sec, key, value, t=lambda s: s):
    return t(OPT_LABELS.get((sec, key), {}).get(value, value))


def stored_value(sec, key, label, t=lambda s: s):
    for v, lbl in OPT_LABELS.get((sec, key), {}).items():
        if label in (lbl, t(lbl)):
            return v
    return label


def load_settings(path=None):
    path = path or SETTINGS_FILE
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read(path, encoding="utf-8-sig")
    except (configparser.Error, OSError, UnicodeError):
        cp = configparser.ConfigParser(interpolation=None)
    vals = {}
    for sec, key, _lbl, opts, default, _env in SETTINGS:
        v = cp.get(sec, key, fallback=default).strip()
        v = LEGACY.get((sec, key), {}).get(v, v)
        vals[(sec, key)] = v if opts is None or v in opts else default
    return vals


def merge_settings(loaded, mine, disk):
    """Vale a ÚLTIMA mudança: o menu F3 do jogo grava no mesmo ini. O launcher grava só o que a pessoa mudou nele desde
    que abriu (mine != loaded); o resto fica como está no disco."""
    return {k: (mine[k] if mine.get(k) != loaded.get(k) else disk.get(k, mine[k])) for k in mine}


def save_settings(vals, path=None):
    """Grava as opções PRESERVANDO o resto do ini (seções do F3 e do cellPad, ex. [controle], [online])."""
    path = path or SETTINGS_FILE
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    if Path(path).is_file():
        try:
            cp.read(path, encoding="utf-8-sig")
        except (configparser.Error, UnicodeError):
            cp = configparser.ConfigParser(interpolation=None)
            cp.optionxform = str
    for sec, key, _lbl, _opts, default, _env in SETTINGS:
        if not cp.has_section(sec):
            cp.add_section(sec)
        cp.set(sec, key, str(vals.get((sec, key), default)))
    buf = io.StringIO()
    buf.write("; Opcoes do port do LBP Karting (o launcher e o menu F3 do jogo gravam aqui).\n")
    cp.write(buf)
    atomic_write(path, buf.getvalue())


def settings_env(vals, keymap=None):
    """Traduz o ini para as variáveis que o exe lê (o padrão = sem a chave, como o exe já faz)."""
    env = {}
    for sec, key, _lbl, _opts, default, var in SETTINGS:
        v = str(vals.get((sec, key), default))
        if var == "RSX_RES_SCALE" and RES_SCALE.get(v):
            env[var] = RES_SCALE[v]
        elif var == "RSX_ANISO" and v.endswith("x"):
            env[var] = v[:-1]
        elif var == "PORT_FPS_CAP" and v in ("30", "60"):
            env[var] = v
        elif var == "RSX_VSYNC":
            env[var] = "1" if v == "1" else "0"
        elif var == "PORT_AUDIO_MUTE":
            env[var] = "1" if v == "mudo" else "0"
        elif var == "PAD_KEYMAP_FILE" and v:
            env[var] = v
        elif var == "PAD_TYPE" and v in ("ds4", "ds5", "xbox"):
            env[var] = v
        elif var == "PORT_AUDIO_VOLUME" and v.isdigit() and v != "100":
            env[var] = v
        elif var == "RSX_OVERLAY" and v in OVERLAY_MODES:
            env[var] = OVERLAY_MODES[v]
        elif var == "RSX_OVERLAY_POS" and v in ("tr", "bl", "br"):
            env[var] = v
        elif var == "RSX_FXAA" and v == "FXAA":
            env[var] = "1"
        elif var == "RSX_SHARPEN" and v.isdigit() and v != "0":
            env[var] = v
        elif var == "PS3_SYSTEM_LANG" and v in GAME_LANGS and v != default:
            env[var] = GAME_LANGS[v]
        elif var == "PORT_WINDOW" and v != "janela":
            env[var] = v
    if keymap and "PAD_KEYMAP_FILE" not in env and Path(keymap).is_file():
        env["PAD_KEYMAP_FILE"] = str(keymap)       # o teclado da aba Controles (user\keymap.ini)
    return env


def exe_reads(exe_path, names):
    """Quais variáveis o exe realmente lê: o nome aparece como texto nas seções de dados do exe."""
    try:
        with open(exe_path, "rb") as f:
            data = _pe_data_file(f)
    except OSError:
        return set()
    return {n for n in names if n and n.encode() + b"\0" in data}


def _pe_data_file(f):
    head = f.read(65536)
    try:
        pe = struct.unpack_from("<I", head, 0x3C)[0]
        if head[:2] != b"MZ" or head[pe:pe + 4] != b"PE\0\0":
            raise ValueError
        n, opt = struct.unpack_from("<H", head, pe + 6)[0], struct.unpack_from("<H", head, pe + 20)[0]
        base = pe + 24 + opt
        parts = []
        for i in range(n):
            _nm, _vs, _va, size, off = struct.unpack_from("<8sIIII", head, base + 40 * i)
            flags = struct.unpack_from("<I", head, base + 40 * i + 36)[0]
            if not flags & 0x20:                       # só dados (os textos ficam no .rdata)
                f.seek(off)
                parts.append(f.read(size))
        return b"\0".join(parts)
    except (struct.error, ValueError):
        return head + f.read()


def option_state(var, supported):
    """'ativo' | 'próximo build' (o port tem, o exe instalado não) | 'em breve'."""
    if not var:
        return "em breve"
    if supported is None or var in supported:
        return "ativo"
    return "próximo build"


# ------------------------------------------------------------------ chaves de desempenho (as do jogar_dono.ps1)
_SET_CHAVE = re.compile(r"Set-Chave\s+([A-Z][A-Z0-9_]+)\s+([^\s;#]+)")
_IF_NOT = re.compile(r'if\s*\(-not\s+\$env:([A-Z][A-Z0-9_]+)\)\s*\{\s*\$env:\1\s*=\s*"([^"]*)"')

PERF_INT19 = {"GCM_SEG_EVT": "1", "T147_RESET_JOIN": "2000", "PORT_LAST_VEH": "1", "PPU_VMX_NATIVE": "1", "RSX_T175": "1",
              "RSX_SRV_CACHE": "1", "GCM_ZSKIP": "1", "VP_MEMO_FAST": "1", "RSX_FPSNAP": "1", "RSX_PSO_WARM_USED": "1",
              "RSX_T182": "1", "SPU_E412_NATIVE": "1", "PORT_LOG_TASKATTR": "0", "PORT_LOG_BUF": "256", "RSX_T259": "7",
              "SPU_TASK_SLOTS_PRIO": "1", "T147_LOADS_PLAIN": "1", "PPU_FMA_HW": "1"}


def perf_env(root=ROOT):
    """As chaves que o scripts\\jogar_dono.ps1 liga hoje (ele + scripts\\pacote_desempenho.ps1), lidas dos próprios
    scripts: uma fonte só. Sem os scripts (cópia de amigo), a lista medida do int19 (16/11)."""
    env, found = {}, False
    for name, rx in (("pacote_desempenho.ps1", _SET_CHAVE), ("jogar_dono.ps1", _IF_NOT)):
        try:
            text = (Path(root) / "scripts" / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        found = True
        for line in text.splitlines():
            code = line.split("#", 1)[0]
            for k, v in rx.findall(code):
                env.setdefault(k, v)
    if found:
        return env
    try:                                           # T-317: cópia de amigo = as chaves congeladas pelo kit/montar_pacote.py
        return dict(json.loads((HERE / "chaves_jogo.json").read_text(encoding="utf-8"))["chaves"])
    except (OSError, ValueError, KeyError):
        return dict(PERF_INT19)


# ------------------------------------------------------------------ JOGAR
def dono_exe(root=ROOT):
    p = Path(root) / "build-dono" / EXE_NAME
    return p if p.is_file() else None


def build_version(root=ROOT):
    """Última linha do build-dono\\VERSAO.txt (o que o Dono está jogando)."""
    try:
        lines = [ln for ln in (Path(root) / "build-dono" / "VERSAO.txt").read_text(
            encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    except OSError:
        return ""
    return lines[-1] if lines else ""


# ---- T-391: canais Estável e Experimental (docs/VERSOES.md). A experimental vive em build-dono-exp (só no PC do Dono).
CANAIS = ("estavel", "experimental")


def exp_exe(root=ROOT):
    p = Path(root) / "build-dono-exp" / EXE_NAME
    return p if p.is_file() else None


def exp_disponivel(root=ROOT):
    """O seletor só aparece com o exe experimental no disco (e o modo 'dono', que é quem sabe abri-lo)."""
    return bool(exp_exe(root) and dono_exe(root) and (Path(root) / "scripts" / "jogar_dono.ps1").is_file())


def canal_atual(st=None, root=ROOT):
    """Canal efetivo: o escolhido em estado.json ('canal'), mas se o exe experimental sumiu cai na Estável, sem erro."""
    if (st or {}).get("canal") == "experimental" and exp_disponivel(root):
        return "experimental"
    return "estavel"


def build_version_canal(canal="estavel", root=ROOT):
    """Última linha do VERSAO.txt do canal (build-dono ou build-dono-exp)."""
    if canal != "experimental":
        return build_version(root)
    try:
        lines = [ln for ln in (Path(root) / "build-dono-exp" / "VERSAO.txt").read_text(
            encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    except OSError:
        return ""
    return lines[-1] if lines else ""


def version_short(line):
    """A linha curta que o launcher mostra: o texto do meio do VERSAO.txt, sem o parêntese."""
    return (line.split("|")[1] if line.count("|") >= 1 else line).split("(")[0].strip()[:40]


def play_mode(root=ROOT):
    """'dono' = PC de desenvolvimento com build-dono e o scripts\\jogar_dono.ps1 (vaga DONO, save e cache EDAT do
    Dono, chaves do int atual); 'direto' = cópia com o LBPKarting.exe na raiz (prepare()); None = sem exe."""
    if dono_exe(root) and (Path(root) / "scripts" / "jogar_dono.ps1").is_file():
        return "dono"
    if direct_exe(root):
        return "direto"
    return None


def play_exe(root=ROOT):
    """O exe que o JOGAR abre (para conferir quais opções ele lê)."""
    m = play_mode(root)
    return dono_exe(root) if m == "dono" else (direct_exe(root) if m == "direto" else None)


def play_command(vals, state=None, root=ROOT, base_env=None, keymap=None, ui_lang="en"):
    """(argv, env, cwd) do JOGAR, ou None sem exe. No modo 'dono' chama o jogar_dono.ps1, que põe as chaves de
    desempenho só quando a variável não existe: as opções do launcher vão pelo ambiente e as dele ficam."""
    st = state or {}
    root = Path(root)
    env = dict(os.environ if base_env is None else base_env)
    env.update(settings_env(vals, keymap))
    mode = play_mode(root)
    if mode == "dono":
        ps = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(root / "scripts" / "jogar_dono.ps1"),
              "-Minutos", str(int(st.get("minutos", 240)))]
        if st.get("com_filmes"):
            ps.append("-ComFilmes")
        if st.get("save_novo"):
            ps.append("-SaveNovo")
        if canal_atual(st, root) == "experimental":
            ps += ["-Canal", "experimental"]
        return ps, env, str(root)
    if mode == "direto":
        for k, v in perf_env(root).items():
            env.setdefault(k, v)
        full = dict(load_state(), **st)                  # game_dir/elf/rap do PREPARAR + as escolhas do Avançado
        penv, _tag = play_env(full, ui_lang=ui_lang, root=root, base={})
        for k, v in penv.items():
            env.setdefault(k, v) if k.startswith("PS3_HDD") else env.__setitem__(k, v)
        env["PORT_SETTINGS_INI"] = str(root / "port_settings.ini")
        env.setdefault("PORT_AUDIO_MUTE", "0")           # com som: o mudo prende o filme Bink no 1º quadro (run.ps1)
        argv = [str(direct_exe(root))] + ([full["elf"]] if full.get("elf") else [])   # o exe recebe o ELF (run.ps1)
        return argv, env, str(USER_DIR)
    return None


def status(state=None, root=ROOT, t=lambda s: s):
    """(texto, pronto) da tela inicial."""
    mode = play_mode(root)
    if mode == "dono":
        return t("Pronto para jogar (build do Dono)."), True
    if mode == "direto":
        return t("Pronto para jogar."), True
    return t("Falta preparar o jogo."), False


def art_dir(state=None):
    """Pasta do jogo para a arte da tela inicial: a do estado, senão a do RPCS3."""
    g = (state or {}).get("game_dir")
    if g and Path(g).is_dir():
        return Path(g)
    try:
        games = find_game_in_rpcs3(find_rpcs3())
    except OSError:
        games = []
    return games[0] if games else None


def game_art(game_dir):
    """Arte do launcher lida do JOGO DO USUÁRIO, na hora (nada disso vem no pacote): ICON0.PNG (logo) e PIC1.PNG
    (fundo). Sem pasta válida = {} e o launcher usa o visual neutro."""
    if not game_dir:
        return {}
    g = Path(game_dir)
    base = g / "PS3_GAME" if (g / "PS3_GAME").is_dir() else g
    names = {"icon": "ICON0.PNG", "roster": "PIC0.PNG", "bg": "PIC1.PNG"}
    return {k: base / n for k, n in names.items() if (base / n).is_file()}


def kill_tree(pid):
    try:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, timeout=30,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        pass


def single_instance(name=None, wait=1.5):
    """Um launcher por vez nesta pasta. Devolve o handle do mutex (guardar até o fim) ou None se já há outro aberto."""
    if os.name != "nt":
        return True
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    name = name or "LBPKartingPortLauncher_" + hashlib.sha1(str(ROOT).lower().encode("utf-8")).hexdigest()[:16]
    end = time.time() + wait
    while True:
        h = k.CreateMutexW(None, False, name)
        if h and ctypes.get_last_error() != 183:
            return h
        if h:
            k.CloseHandle(h)
        if time.time() >= end:
            return None
        time.sleep(0.25)
