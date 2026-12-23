"""Portões de lançamento do launcher (T-015; molde de work/release/v0.4.2 do All-Stars). Não publica nada.

python launcher/release_gates.py [--saida work/runs/lbpk-release-gates]   (Python do sistema: precisa de Tk)

1. testes     todos os test_*.py do launcher (incluindo o atualizador "caos")
2. janela     abre a janela REAL (Início/Avançado/Online, EN e PT), aperta o botão e salva os prints
3. legal      nada do jogo no pacote: nenhum .pkg/.edat/.rap/.elf/EBOOT/SELF, nenhum binário grande, nenhuma chave
O 4º portão (revisão externa pelo Codex) e o 'usuário real cedo' não se automatizam: ficam na lista do LOG.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PKG_DIRS = ("launcher", "tools")                       # o que entraria no kit (o exe do port vem depois)
PKG_EXTS = {".py", ".json", ".png", ".txt", ".md", ".ini", ".bat", ".ps1"}
FORBIDDEN_EXT = {".pkg", ".edat", ".rap", ".rif", ".elf", ".self", ".sprx", ".prx", ".sdat", ".psarc", ".pck", ".bik", ".bnk"}
FORBIDDEN_NAMES = {"eboot.bin", "act.dat", "param.sfo"}
MAGICS = {b"\x7fELF": "ELF", b"SCE\0": "SELF", b"NPD\0": "EDAT/NPD", b"\x7fPKG": "PKG"}
MAX_BYTES = 8 << 20                                    # nada de launcher/ passa de 8 MB


def package_files():
    out = []
    for d in PKG_DIRS:
        for p in (ROOT / d).rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                out.append(p)
    return out


def legal(files=None):
    """Lista de problemas (vazia = ok). Confere nome, extensão, magia dos 4 primeiros bytes, tamanho e chave em texto."""
    bad = []
    for p in files if files is not None else package_files():
        rel = p.relative_to(ROOT).as_posix() if ROOT in p.parents else p.name
        if p.suffix.lower() in FORBIDDEN_EXT or p.name.lower() in FORBIDDEN_NAMES:
            bad.append(f"{rel}: tipo proibido")
            continue
        size = p.stat().st_size
        if size > MAX_BYTES:
            bad.append(f"{rel}: {size >> 20} MB (grande demais para um launcher)")
        try:
            with open(p, "rb") as f:
                head = f.read(4)
                body = f.read(2 << 20) if p.suffix.lower() in (".py", ".json", ".txt", ".md", ".ini") else b""
        except OSError as e:
            bad.append(f"{rel}: não consegui ler ({e})")
            continue
        if head in MAGICS:
            bad.append(f"{rel}: conteúdo {MAGICS[head]}")
        if re.search(rb"(klic|klicensee|rif|rap)[\"' :=_a-z]{0,12}[0-9a-fA-F]{32}\b", head + body, re.I):
            bad.append(f"{rel}: parece conter uma chave (32 hex perto de klic/rap/rif)")
    return bad


def run_tests(log):
    """Cada test_*.py em seu processo (o 'caos' sobe servidores e leva ~1 min)."""
    ok = True
    for f in sorted(HERE.glob("test_*.py")):
        r = subprocess.run([sys.executable, "-m", "unittest", f.stem], cwd=str(HERE), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=900)
        tail = [ln for ln in r.stderr.splitlines() if ln.startswith(("Ran ", "OK", "FAILED"))]
        log(f"  {f.name}: {' / '.join(tail) or 'sem resultado'}")
        ok &= r.returncode == 0
    return ok


def run_window(outdir, log):
    """Abre a janela real em cada página/idioma, com pasta de usuário temporária; o botão é apertado de verdade."""
    from PIL import Image
    outdir.mkdir(parents=True, exist_ok=True)
    ok = True
    cases = [("home-pt", ["--lang", "pt"]), ("home-en", ["--lang", "en"]), ("advanced-en", ["--lang", "en", "--page", "advanced"]),
             ("online-en", ["--lang", "en", "--page", "online"]), ("preparar-en", ["--lang", "en", "--clicar"])]
    for name, args in cases:
        png = outdir / f"janela-{name}.png"
        png.unlink(missing_ok=True)
        with tempfile.TemporaryDirectory(prefix="lbpk_gate_") as user:
            env = dict(os.environ, LBPK_USER_DIR=user)
            r = subprocess.run([sys.executable, "-I", str(HERE / "launcher.py"), "--print", str(png)] + args, env=env,
                               capture_output=True, text=True, timeout=120)
            good = r.returncode == 0 and png.is_file()
            if good:
                im = Image.open(png).convert("L")
                lo, hi = im.getextrema()
                good = im.width >= 500 and im.height >= 400 and hi - lo > 80          # janela inteira, com conteúdo
            log(f"  {name}: {'OK' if good else 'FALHOU ' + r.stderr[-200:]}")
            ok &= good
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", default=str(ROOT / "work" / "runs" / "lbpk-release-gates"))
    ap.add_argument("--sem-testes", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.saida)
    out.mkdir(parents=True, exist_ok=True)
    lines = []

    def log(s):
        print(s)
        lines.append(s)
    res = {}
    if not a.sem_testes:
        log("[1] testes")
        res["testes"] = run_tests(log)
    log("[2] janela real")
    res["janela"] = run_window(out, log)
    log("[3] checagem legal (nada do jogo no pacote)")
    files = package_files()
    bad = legal(files)
    log(f"  {len(files)} arquivos conferidos: " + ("OK" if not bad else f"{len(bad)} problema(s)"))
    for b in bad:
        log("  - " + b)
    res["legal"] = not bad
    log("RESULTADO: " + ", ".join(f"{k}={'OK' if v else 'FALHOU'}" for k, v in res.items()))
    (out / "resultado.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if all(res.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
