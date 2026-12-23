"""T-1148 (opcao B da T-1111, Dono 09/12): a d3dcompiler_47.dll da Microsoft para o jogo rodar no Wine/Proton.

O jogo (e a pre-compilacao de shaders, que roda o mesmo exe) compila os shaders do RSX com D3DCompile (d3dcompiler_47.dll).
O d3dcompiler_47 embutido do Wine derruba nos shaders (T-380 de outro port, L1/L2: so ele derruba; a DLL da Microsoft passa; issues
#19/#23/#31 do primeiro port: tela azul no Proton/Steam Deck). Mesma peca e mesmo codigo de outro port (seu launcher/d3dcompiler_dll.py,
6b1db06): a DLL e baixada do Windows SDK no servidor da Microsoft (a mesma .cab que o msvc_portable ja baixa para o
build), conferida em DOIS SHA-256 (o da .cab, publicado no catalogo da Microsoft, e o da propria DLL) e fica em kit\d3d(fora do git e do zip do kit: nada da Microsoft redistribuido por nos). Nada muda no Windows de verdade. Na v0.7.6 so roda com PORT_D3DCOMPILER=1 (opcional; ver wanted()).

Peca: Redist\D3Dd\d3dcompiler_47.dll do "Windows SDK for Windows Store Apps Tools" 10.0.26100 (cab 61d57a7a...,
arquivo 'fil3585cb2ea5db13cc0838f8d06b5c9679' da tabela File da MSI). Sem dependencia de core.py (core chama este modulo).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DLL = "d3dcompiler_47.dll"
DLL_SHA256 = "1da540a0ddbc54de4142570c8ec4a4566ef610fce72c181efb55a9332c480790"      # 10.0.26100.9457, x64, assinada pela Microsoft
MARKER = "origem.json"                                 # {"cab": sha256 da .cab, "dll": sha256 da DLL gravada}
CAB_KEY = "fil3585cb2ea5db13cc0838f8d06b5c9679"      # chave do arquivo dentro da .cab (tabela File da MSI)
CAB_NAME = "61d57a7a82309cd161a854a6f4619e52.cab"
CAB_ITEM = {
    "url": ("https://download.visualstudio.microsoft.com/download/pr/8d9439fc-b60d-44e9-88b6-bae33b111f88/Win11Sdk/"
            "Sept2026Servicing26100/WindowsSDK261009457/Installers/" + CAB_NAME),
    "sha256": "6ef3e512e5cab49a3f5f0dff57408fb81d29ea591a194f6e5978f87750af21c2", "size": 9500215, "name": CAB_NAME}
OVERRIDE = "d3dcompiler_47=n,b"                       # nativa primeiro, embutida se faltar


def kit_dir(root):
    return Path(root) / "kit" / "d3d"


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def under_wine():
    """True dentro do Wine/Proton (o ntdll deles exporta wine_get_version). Fora do Windows: False."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        return hasattr(ctypes.windll.ntdll, "wine_get_version")
    except Exception:
        return False


def wanted(env=None):
    env = os.environ if env is None else env
    # v0.7.6 (coordenador #13181): so com PORT_D3DCOMPILER=1. No A/B do Wine 10 (pilha do Proton, vkd3d-proton + DXVK) a
    # DLL da Microsoft prendeu 2 de 3 boots na corrida do SCREAM (snd_StartSoundSystemEx -4) e o embutido passou 2/2; a
    # tela azul da #19 ja some sem ela (T-1111c/T-1115). Volta a ser automatico no Wine so depois de mais boots.
    return str(env.get("PORT_D3DCOMPILER", "")).strip() == "1"


def _marker(root):
    try:
        return json.loads((kit_dir(root) / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def have(root):
    """A DLL esta em kit\d3d e e a que foi gravada (SHA-256 do marcador; a fixada ou, se a URL fixada caiu, a do catalogo)."""
    p = kit_dir(root) / DLL
    want = str(_marker(root).get("dll", ""))
    return p.is_file() and len(want) == 64 and sha256_file(p) == want


def _resolve_item(opener, log):
    """O item da .cab pelo catalogo atual da Microsoft (se a URL fixada deixar de existir)."""
    import msvc_portable as m
    cat, _lic = m.catalog(opener, log)
    for p in m._payloads(cat, m.SDK_PACKAGE):
        if os.path.basename(str(p.get("fileName", "")).replace("\\", "/")) == CAB_NAME:
            return m._item(p)
    raise m.MsvcError(f"o catalogo do Windows SDK nao tem {CAB_NAME}")


def fetch(root, opener=None, log=print, run=subprocess.run):
    """Baixa a .cab (9,5 MB), confere o SHA-256 dela, abre so ela, confere o SHA-256 da DLL e grava em kit\d3d.
    Devolve o caminho da DLL. Levanta msvc_portable.MsvcError / OSError se algo nao confere (nada e gravado)."""
    import msvc_portable as m
    if have(root):
        return kit_dir(root) / DLL
    d = kit_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    log("d3dcompiler_47.dll (Microsoft): baixando do Windows SDK (9,5 MB, conferida pelo SHA-256 da Microsoft)...")
    with tempfile.TemporaryDirectory(dir=d, prefix="baixando_") as tmp:
        item, fixada = CAB_ITEM, True
        try:
            cab = m.download(item, tmp, opener)
        except m.MsvcError as e:
            if "não confere" in str(e) or "nao confere" in str(e):
                raise
            log(f"  endereco fixado falhou ({e}); procurando no catalogo da Microsoft...")
            item, fixada = _resolve_item(opener, log), False
            cab = m.download(item, tmp, opener)
        x = Path(tmp) / "x"
        m.extract_cab(cab, x, run=run)
        src = x / CAB_KEY
        if not src.is_file():
            raise m.MsvcError(f"{CAB_NAME} nao tem o arquivo {CAB_KEY}")
        dll_sha = sha256_file(src)
        if fixada and dll_sha != DLL_SHA256:       # .cab fixada: a DLL tem de ser exatamente a que conferi (10.0.26100.9457)
            raise m.MsvcError(f"{DLL} extraida nao confere com o SHA-256 fixado; nada foi gravado")
        novo = d / (DLL + ".novo")
        shutil.copyfile(src, novo)
        os.replace(novo, d / DLL)
        (d / MARKER).write_text(json.dumps({"cab": item["sha256"], "dll": dll_sha}), encoding="utf-8")
    log("d3dcompiler_47.dll (Microsoft): pronta em kit\d3d.")
    return d / DLL


def place(root, exe):
    """Copia a DLL do kit para o lado do exe (so se faltar ou for diferente). Devolve o caminho ou None."""
    src = kit_dir(root) / DLL
    if not src.is_file():
        return None
    dst = Path(exe).parent / DLL
    if not dst.is_file() or sha256_file(dst) != sha256_file(src):
        shutil.copyfile(src, dst)
    return dst


def unplace(root, exe):
    """Tira do lado do exe a DLL que o place() pos (so se for a mesma do kit): sem a chave o Wine nao deve achar uma
    d3dcompiler_47.dll nativa na pasta do jogo e carrega-la sozinho. Devolve True se tirou."""
    dst, src = Path(exe).parent / DLL, kit_dir(root) / DLL
    try:
        if dst.is_file() and src.is_file() and sha256_file(dst) == sha256_file(src):
            dst.unlink()
            return True
    except OSError:
        pass
    return False


def wine_env(env=None):
    """{'WINEDLLOVERRIDES': ...}: acrescenta d3dcompiler_47=n,b ao que ja houver (sem duplicar)."""
    env = os.environ if env is None else env
    cur = str(env.get("WINEDLLOVERRIDES", "")).strip(";")
    if "d3dcompiler_47" in cur:
        return {}
    return {"WINEDLLOVERRIDES": (cur + ";" if cur else "") + OVERRIDE}


def before_launch(root, exe, log=print, opener=None, env=None):
    """No Jogar: so com PORT_D3DCOMPILER=1 (v0.7.6). Baixa se preciso, poe ao lado do exe e devolve o ambiente a somar.
    Nunca levanta: com qualquer falha o jogo abre como antes (no Wine, o embutido derruba nos shaders)."""
    try:
        if not wanted(env):
            unplace(root, exe)
            return {}
        fetch(root, opener=opener, log=log)
        place(root, exe)
        return wine_env(env)
    except Exception as e:
        log(f"  [d3dcompiler] {type(e).__name__}: {e}")
        return {}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    root = Path(argv[0]) if argv else Path(__file__).resolve().parents[2]   # T-1001: launcher/nucleo/ -> port root
    print(fetch(root))


if __name__ == "__main__":
    sys.exit(main())
