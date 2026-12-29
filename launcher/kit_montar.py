"""T-317 (lbpk-preview): MONTAR o jogo na máquina do amigo, a partir do ELF 1.20 que o PREPARAR decriptou.

Molde: o `kit_pipeline.json` + `prep.py` do All-Stars, enxuto para o Karting. Etapas (cada uma pula se já foi feita com as
mesmas entradas; refazer uma apaga o carimbo das seguintes):
  loader     src/ps3recomp/tools/ppu_loader.py ELF            -> work/loader/EBOOT_1.20.{functions,imports}.json
  lift_ppu   ppu_lifter.py + inject_guest_sjlj.py             -> work/recompiled_1.20/ppu_recomp_*.cpp
  abi_flags  ppu_flags_abi.py --ca --so --cr (T-258/T-333 P1)  -> work/recompiled_1.20-rp/   (flags pela ABI + CR em locais;
             a tabela P1 é calculada aqui até ficar ESTÁVEL; nada vem pronto)
  mem_fold   ppu_mem_fold.py (T-279) sobre o -rp               -> work/recompiled_1.20-rpmf/   (o lift do int30 em diante)
  spu        os 14 jobs SPURS saem do PRÓPRIO ELF (spu_jobs_1.20.json: offset + FNV) e o scripts/lift_spu_jobs.py
             lifta os 12 que o jogo usa                        -> work/spu/lifted/
  spu_wwise  tools/wwise/lift_wwise.py (T-273: Vorbis/IMDCT nativo, lift tipado da cadeia Ak) -> work/spu/lifted_wwise/
  spu_tarefas scripts/lift_spu_tarefas.py (T-353: as 25 tarefas SPU do ELF, sem o SPU do RPCS3) -> work/spu/lifted_semrpcs3/
  compilar   cmake + ninja com clang-cl (as opções do int33 ao int44: FASTMEM2, VMX_NATIVE, FASTMEM3=3, NATIVE_HOT e, por padrão,
             PORT_NO_RPCS3=ON: o exe NÃO leva nada do RPCS3, gpl_check no fim; LBPK_KIT_RPCS3=1 volta ao do int22 com o RPCS3)
                                                              -> build/LBPKarting.exe
Nada aqui sai da máquina: tudo é gerado na pasta do amigo, com o jogo dele.

Programas (o que o build precisa e de onde vem; nada é instalado sem a confirmação da pessoa):
  clang-cl  LLVM instalado (C:\\Program Files\\LLVM) ou o portátil (launcher/llvm_portable.py, release oficial no GitHub)
  MSVC/SDK  Visual Studio 2022/2026 com C++ (vswhere) ou as peças portáteis (launcher/msvc_portable.py, servidor da MS)
  CMake, Ninja, runtime C++ da Microsoft: winget (fontes oficiais)

Linha de comando (teste e diagnóstico):
  python launcher/kit_montar.py programas          -> o que falta
  python launcher/kit_montar.py montar [--elf X]   -> roda as etapas (usa o ELF do user/estado.json se não houver --elf)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("LBPK_PORT_DIR") or HERE.parent)
VERSAO = "2"                                  # sobe quando mudar o que uma etapa faz (refaz tudo na máquina do amigo)
EXE_NAME = "LBPKarting.exe"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW: nada de janela preta por cima do jogo
BELOW_NORMAL = 0x00004000 if os.name == "nt" else 0


class MontarError(RuntimeError):
    pass


# ------------------------------------------------------------------ caminhos
def paths(root=ROOT):
    root = Path(root)
    w = root / "work"
    return {"root": root, "sdk": root / "src" / "ps3recomp", "port": root / "src" / "lbpk", "work": w,
            "loader": w / "loader", "lift": w / "recompiled_1.20", "rp": w / "recompiled_1.20-rp",
            "mf": w / "recompiled_1.20-rpmf", "abi": w / "abi",
            "spujobs": w / "spujobs", "spu": w / "spu" / "lifted", "wwise": w / "spu" / "lifted_wwise",
            "tarefas": w / "spu" / "lifted_semrpcs3", "build": root / "build",
            "estado": w / "kit_estado.json", "logs": root / "user" / "logs"}


def kit_info(root=ROOT):
    """O que este pacote compila (ORIGEM_KIT.json gravado pelo kit/montar_pacote.py; no repo, vazio)."""
    try:
        return json.loads((Path(root) / "ORIGEM_KIT.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def exe_path(root=ROOT):
    return paths(root)["build"] / EXE_NAME


# ------------------------------------------------------------------ programas
def _which(name, extra=()):
    for d in extra:
        p = Path(d) / name
        if p.is_file():
            return str(p)
    return shutil.which(name)


def _local(*parts):
    base = os.environ.get("LOCALAPPDATA", "")
    return [str(Path(base, sub, *parts)) for sub in ("LBPKartingPort", "AllStarsPort")] if base else []


def find_llvm():
    """Pasta bin do clang-cl: PORT_LLVM, o portátil (deste port ou do All-Stars), o LLVM instalado, o PATH."""
    import llvm_portable
    cands = ([os.environ["PORT_LLVM"]] if os.environ.get("PORT_LLVM") else []) + _local("LLVM")
    for c in cands:
        if llvm_portable.is_ready(c):
            return str(Path(c) / "bin")
    for c in (r"C:\Program Files\LLVM\bin",):
        if (Path(c) / "clang-cl.exe").is_file() and (Path(c) / "lld-link.exe").is_file():
            return c
    w = shutil.which("clang-cl")
    return str(Path(w).parent) if w and shutil.which("lld-link") else None


def find_vcvars():
    """vcvars64.bat de um Visual Studio 2022+ com C++ x64 (vswhere), ou None."""
    if os.environ.get("PORT_VCVARS64") and Path(os.environ["PORT_VCVARS64"]).is_file():
        return os.environ["PORT_VCVARS64"]
    vw = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vw.is_file():
        return None
    try:
        r = subprocess.run([str(vw), "-latest", "-products", "*", "-version", os.environ.get("PORT_VS_MIN", "17.0"),
                            "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                           capture_output=True, text=True, creationflags=NO_WINDOW, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    for ln in r.stdout.splitlines():
        p = Path(ln.strip()) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
        if p.is_file():
            return str(p)
    return None


def find_msvc_portable():
    import msvc_portable
    cands = ([os.environ["PORT_MSVC"]] if os.environ.get("PORT_MSVC") else []) + _local("MSVC")
    return next((c for c in cands if msvc_portable.is_ready(c)), None)


def find_cmake():
    return _which("cmake.exe", (r"C:\Program Files\CMake\bin",))


def find_ninja():
    links = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links"
    return _which("ninja.exe", (str(links),))


def vcredist_ok():
    s = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    return all((s / d).is_file() for d in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"))


TOOLS = {
    # nome: (como instalar, origem, tamanho). portable = launcher/<x>_portable.py; o resto pelo winget (id exato).
    "Runtime C++ da Microsoft": ("winget:Microsoft.VCRedist.2015+.x64", "Microsoft (winget)", "~25 MB"),
    "LLVM (clang-cl)": ("portable:llvm", "LLVM Project (release oficial no GitHub)", "baixa ~1 GB, fica ~0,25 GB"),
    "MSVC + Windows SDK": ("portable:msvc", "Microsoft (servidor do Visual Studio)", "baixa ~0,1 GB, fica ~0,4 GB"),
    "CMake": ("winget:Kitware.CMake", "Kitware (winget)", "~40 MB"),
    "Ninja": ("winget:Ninja-build.Ninja", "Ninja (winget)", "~1 MB"),
}


def check_tools():
    """{nome: ok}."""
    return {"Runtime C++ da Microsoft": vcredist_ok(), "LLVM (clang-cl)": bool(find_llvm()),
            "MSVC + Windows SDK": bool(find_vcvars() or find_msvc_portable()), "CMake": bool(find_cmake()),
            "Ninja": bool(find_ninja())}


def install_tool(name, log=print):
    how = TOOLS[name][0]
    kind, what = how.split(":", 1)
    if kind == "portable":
        mod = __import__(f"{what}_portable")
        mod.install(log=log)
        return
    winget = shutil.which("winget")
    if not winget:
        raise MontarError(f"sem o winget: instale {name} à mão ({TOOLS[name][1]})")
    cmd = [winget, "install", "--id", what, "--exact", "--source", "winget", "--silent",
           "--accept-package-agreements", "--accept-source-agreements"]
    log(f"winget install {what} ...")
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
    tail = (r.stdout or "")[-300:].strip()
    if r.returncode != 0 and not re.search(r"already installed|j[áa] est[áa] instalado", r.stdout or "", re.I):
        raise MontarError(f"winget não instalou {what} (código {r.returncode}): {tail}")
    _refresh_path()


def _refresh_path():
    """O winget grava o PATH no registro; junta as pastas novas ao PATH deste processo (lição do All-Stars, T-366)."""
    if os.name != "nt":
        return
    import winreg
    have = [p.lower() for p in os.environ.get("PATH", "").split(";") if p]
    add = []
    for root, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(root, sub) as k:
                for p in os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]).split(";"):
                    if p and p.lower() not in have:
                        add.append(p)
                        have.append(p.lower())
        except OSError:
            pass
    if add:
        os.environ["PATH"] = os.environ.get("PATH", "") + ";" + ";".join(add)


def build_env(log=print):
    """Ambiente do compilador: o do vcvars (VS) ou INCLUDE/LIB das peças portáteis + LLVM, CMake e Ninja no PATH."""
    env = dict(os.environ)
    vc = find_vcvars()
    if vc:
        r = subprocess.run(f'cmd /d /s /c ""{vc}" >nul && set"', capture_output=True, text=True, errors="replace",
                           creationflags=NO_WINDOW)
        if r.returncode != 0:
            raise MontarError(f"o vcvars64 do Visual Studio falhou: {vc}")
        for ln in r.stdout.splitlines():
            k, sep, v = ln.partition("=")
            if sep and k:
                # Windows ignora caixa. Duas entradas Path/PATH ocultam o LLVM no CMake.
                env[k.upper()] = v
        log(f"compilador: Visual Studio ({Path(vc).parents[3]})")
    else:
        port = find_msvc_portable()
        if not port:
            raise MontarError("falta o MSVC/Windows SDK: rode o PREPARAR de novo e aceite instalar os programas")
        import msvc_portable
        env.update({k.upper(): v for k, v in msvc_portable.env_lines(port).items()})
        env["LIBPATH"] = ""
        log(f"compilador: MSVC/SDK portáteis ({port})")
    llvm, cmake, ninja = find_llvm(), find_cmake(), find_ninja()
    miss = [n for n, v in (("LLVM (clang-cl)", llvm), ("CMake", cmake), ("Ninja", ninja)) if not v]
    if miss:
        raise MontarError("faltam programas: " + ", ".join(miss))
    env["PATH"] = ";".join([llvm, str(Path(cmake).parent), str(Path(ninja).parent), env.get("PATH", "")])
    try:
        v = subprocess.run([str(Path(llvm) / "clang-cl.exe"), "--version"], capture_output=True, text=True,
                           creationflags=NO_WINDOW).stdout.splitlines()[0]
        log(f"clang-cl: {v} ({llvm})")
    except (OSError, IndexError):
        pass
    return env


# ------------------------------------------------------------------ etapas
def _sha_file(p, chunk=1 << 22):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def fnv1a64(b):
    h = 1469598103934665603
    for x in b:
        h = ((h ^ x) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def jobs_lift(n_cpu=None):
    """Processos do lifter/mem_fold: núcleos, no máximo 8, ~1,5 GB de RAM livre por processo."""
    n = n_cpu or os.cpu_count() or 2
    free = _ram_free_gb()
    by_ram = int(free / 1.5) if free else n
    return max(1, min(n, 8, by_ram))


def jobs_build():
    """Compilações em paralelo: ~4 GB de RAM livre por arquivo grande do lift (o maior pede ~2,5 GB no clang-cl)."""
    if os.environ.get("BUILD_JOBS", "").isdigit():
        return int(os.environ["BUILD_JOBS"])
    n = os.cpu_count() or 2
    free = _ram_free_gb()
    return max(1, min(n, int(free / 4) if free else 2, 8))


def _ram_free_gb():
    if os.name != "nt":
        return None
    import ctypes

    class M(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong), ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong),
                    ("c", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong)]
    m = M()
    m.dwLength = ctypes.sizeof(M)
    return m.ullAvailPhys / 2 ** 30 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) else None


def _run(cmd, log, cwd, env=None, prog=None, logfile=None, total_re=None):
    """Roda um passo sem janela, em prioridade baixa; cada linha vai ao log do preparo e as últimas à tela."""
    env = dict(env or os.environ)
    env["PYTHONUTF8"] = "1"
    log("  $ " + " ".join(Path(c).name if i == 0 or "\\" in str(c) and i < 2 else str(c) for i, c in enumerate(cmd))[:220])
    tail = []
    with open(logfile, "a", encoding="utf-8", errors="replace") if logfile else open(os.devnull, "w") as lf:
        p = subprocess.Popen([str(c) for c in cmd], cwd=str(cwd), env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace",
                             creationflags=NO_WINDOW | BELOW_NORMAL)
        last = 0.0
        for ln in p.stdout:
            lf.write(ln)
            tail = (tail + [ln.rstrip()])[-25:]
            if total_re and prog:
                m = total_re.search(ln)
                if m:
                    prog(int(m.group(1)) / max(1, int(m.group(2))))
            if time.monotonic() - last > 20 and ln.strip():
                log("    " + ln.strip()[:160])
                last = time.monotonic()
        rc = p.wait()
    if rc != 0:
        for ln in tail[-12:]:
            log("    " + ln)
        raise MontarError(f"o passo {Path(str(cmd[1] if len(cmd) > 1 else cmd[0])).name} falhou (código {rc})")


def _py():
    """python.exe (não o pythonw: lição T-434 do All-Stars, o filho ficava sem stderr)."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").is_file():
        return str(exe.parent / "python.exe")
    return sys.executable


def step_loader(P, elf, log, prog, lf):
    _run([_py(), P["sdk"] / "tools" / "ppu_loader.py", elf, "-o", P["loader"]], log, P["root"], logfile=lf)
    for n in ("functions", "imports"):
        if not (P["loader"] / f"EBOOT_1.20.{n}.json").is_file():
            raise MontarError(f"o loader não gerou EBOOT_1.20.{n}.json")


# O lift do int22 (work/recompiled_1.20, 07/11): o código do ELF 1.20 acaba em 0x0115AAE4 (depois é pool de dados; sem o
# corte o link quebrava em 17 func_0127xxxx). 48.081 funções em 18 partes (coord/LOG.md, 07/11). Tabela da versão 1.20.
LIFT_EXTRA = ("--code-end", "0x115AAE4")


def lifter_tools(P):
    """O lifter fixo do pacote (kit/tools_ppu_<commit>/tools, o que gerou o lift do int22), senão o do SDK.
    O SDK do int22 (4d7c3b8d) já tem o 5f13618a (tw/td -> ps3_trap), que o lift do int22 (07/11) não tinha."""
    fixos = sorted((P["root"] / "kit").glob("tools_ppu_*/tools/ppu_lifter.py"))
    return fixos[-1].parent if fixos else P["sdk"] / "tools"


def step_lift_ppu(P, elf, log, prog, lf):
    shutil.rmtree(P["lift"], ignore_errors=True)
    rx = re.compile(r"lifted (\d+)/(\d+) functions")
    _run([_py(), lifter_tools(P) / "ppu_lifter.py", elf, "--functions", P["loader"] / "EBOOT_1.20.functions.json",
          "--hle-stubs", P["loader"] / "EBOOT_1.20.imports.json", "-j", str(jobs_lift()), *LIFT_EXTRA, "-o", P["lift"]],
         log, P["root"], prog=prog, logfile=lf, total_re=rx)
    log("  setjmp/longjmp do convidado (inject_guest_sjlj)...")
    _run([_py(), P["sdk"] / "tools" / "inject_guest_sjlj.py", P["lift"]], log, P["root"], logfile=lf)
    if not list(P["lift"].glob("ppu_recomp_*.cpp")):
        raise MontarError("o lift do PPU não gerou os ppu_recomp_*.cpp")


def step_abi_flags(P, elf, log, prog, lf):
    """T-258/T-333 P1 (o lift do int30 em diante): flags da ABI (CA, SO, CR volátil) viram locais da função. A tabela P1
    (funções que leem um campo do CR na entrada) sai de passes da própria ferramenta até o relatório dizer STABLE
    (no desenvolvimento são 2 a 4); nada dela é versionado: ela vem do lift desta máquina."""
    tool = P["sdk"] / "tools" / "ppu_flags_abi.py"
    if not tool.is_file():
        raise MontarError("o SDK deste pacote não tem tools/ppu_flags_abi.py")
    P["abi"].mkdir(parents=True, exist_ok=True)
    n = str(jobs_lift())
    p1, p1n = P["abi"] / "p1.txt", P["abi"] / "p1n.txt"
    p1.unlink(missing_ok=True)
    estavel = False
    for i in range(1, 9):
        rel = P["abi"] / f"p1_rel{i}.txt"
        cmd = [_py(), tool, P["lift"], "-", "--p1-out", p1n, "--report", rel, "--jobs", n]
        if p1.is_file():
            cmd[4:4] = ["--p1", p1]
        _run(cmd, log, P["root"], logfile=lf)
        if _p1_estavel(rel):
            estavel = True
            if not p1.is_file():
                shutil.copyfile(p1n, p1)
            break
        shutil.move(p1n, p1)
    if not estavel:
        raise MontarError("a tabela P1 do ppu_flags_abi não ficou estável em 8 passes")
    shutil.rmtree(P["rp"], ignore_errors=True)
    _run([_py(), tool, P["lift"], P["rp"], "--ca", "--so", "--cr", "--p1", p1, "--report", P["abi"] / "rp_rel.txt",
          "--jobs", n], log, P["root"], logfile=lf)
    _copia_se_falta(P["lift"], P["rp"], ("ppu_hle_nids.cpp",))
    if len(list(P["rp"].glob("ppu_recomp_*.cpp"))) != len(list(P["lift"].glob("ppu_recomp_*.cpp"))):
        raise MontarError("o ppu_flags_abi não gerou todos os arquivos")


def _p1_estavel(rel):
    """O relatório do ppu_flags_abi diz 'entry-live table ... STABLE' (ou 'NOT stable')."""
    try:
        for ln in Path(rel).read_text(encoding="utf-8", errors="replace").splitlines():
            if "entry-live table" in ln:
                return "STABLE" in ln and "NOT stable" not in ln
    except OSError:
        pass
    return False


def _copia_se_falta(src, dst, nomes):
    for nome in nomes:
        if (Path(src) / nome).is_file() and not (Path(dst) / nome).is_file():
            shutil.copyfile(Path(src) / nome, Path(dst) / nome)


def step_mem_fold(P, elf, log, prog, lf):
    shutil.rmtree(P["mf"], ignore_errors=True)
    _run([_py(), P["sdk"] / "tools" / "ppu_mem_fold.py", P["rp"], P["mf"], "--jobs", str(jobs_lift())],
         log, P["root"], logfile=lf)
    _copia_se_falta(P["lift"], P["mf"], ("ppu_hle_nids.cpp", "ppu_recomp.h"))
    if len(list(P["mf"].glob("ppu_recomp_*.cpp"))) != len(list(P["lift"].glob("ppu_recomp_*.cpp"))):
        raise MontarError("o ppu_mem_fold não gerou todos os arquivos")


def step_spu(P, elf, log, prog, lf):
    tab = json.loads((HERE / "spu_jobs_1.20.json").read_text(encoding="utf-8"))
    P["spujobs"].mkdir(parents=True, exist_ok=True)
    with open(elf, "rb") as f:
        for j in tab["jobs"]:
            f.seek(int(j["off"], 16))
            b = f.read(j["tam"])
            if len(b) != j["tam"] or "%016X" % fnv1a64(b) != j["fp"]:
                raise MontarError(f"o job SPU {j['fp']} não está onde devia no ELF (ELF diferente do 1.20?)")
            (P["spujobs"] / f"spujob_{j['fp']}_{j['tam']}.bin").write_bytes(b)
    log(f"  {len(tab['jobs'])} jobs SPU tirados do ELF e conferidos (FNV-1a-64)")
    shutil.rmtree(P["spu"], ignore_errors=True)
    _run([_py(), P["root"] / "scripts" / "lift_spu_jobs.py", "--ps3recomp", P["sdk"], "--dumps", P["spujobs"],
          "--saida", P["spu"], "--so", ",".join(tab["liftar"])], log, P["root"], logfile=lf)
    if not (P["spu"] / "jobmods_register.c").is_file():
        raise MontarError("o lift das SPU não gerou o jobmods_register.c")


def step_spu_wwise(P, elf, log, prog, lf):
    """T-273: o job Vorbis do Wwise (lift com --merge-chunks/--promote-gprs/--shufb-hoist, IMDCT nativo) e a cadeia Ak (lift
    tipado). Copia work/spu/lifted para <wwise>/lifted e põe os registros em <wwise>/lifted_rt (o CMake do jogo pega
    <SPU_DIR>/../lifted_rt sozinho). Os jobs vêm de work/spu/jobs/*.bin|elf, que o step_spu acabou de gravar."""
    script = P["root"] / "tools" / "wwise" / "lift_wwise.py"
    if not script.is_file():
        raise MontarError("este pacote não tem tools/wwise/lift_wwise.py")
    shutil.rmtree(P["wwise"], ignore_errors=True)
    env = dict(os.environ, PORT_ROOT=str(P["root"]))
    _run([_py(), script, "--ps3recomp", P["sdk"], "--saida", P["wwise"]], log, P["root"], env=env, logfile=lf)
    for f in (P["wwise"] / "lifted" / "jobmods_register.c", P["wwise"] / "lifted_rt" / "cadeia_register.c"):
        if not f.is_file():
            raise MontarError(f"o lift do Wwise não gerou {f.name}")


# T-423: tarefas que o build de referencia (int44) lifta tambem com a copia AVX-512 (--avx512-twin; so roda em CPU que a tem, mesmo resultado).
SPU_TWIN = "11,20"

# Ganchos: o SDK traz a peça nativa, mas é o código liftado que precisa chamá-la, e quem baixa refaz o lift. Sem o gancho o exe
# compila igual e a chave não faz nada (T-411 na exp4, T-432 na exp7). Peça nova com gancho = uma linha aqui e o script no HEAD_PATHS
# do kit/montar_pacote.py, que confere esta lista contra o SDK. (fonte no SDK, script do pacote, {função: em quantas tarefas})
GANCHOS = (
    ("ecc4_cull.c", "tools/spu60/ecc4_ganchos.py", {"t411_ecc4_cull_hook": 1, "t411_ecc4_lot_shadow": 1}),
    ("spline_search.c", "tools/semrpcs3b/t432/spline_ganchos.py", {"t432_spline_hook": 3}),
    ("ecc4_mapa.c", "tools/semrpcs3b/t432/mapa20_ganchos.py", {"t432_mapa_inicio": 1, "t432_mapa_desvia": 1, "t432_mapa_confere": 1}),
    ("morph17.c", "tools/semrpcs3b/t432/morph17_ganchos.py", {"t432_morph_hook": 1}),
    ("drive_hook.c", "tools/t511/drive_ganchos.py", {"t510_drive_hook": 1}),      # T-510: só com SPU_DRIVE_NATIVE=1 (desligada por padrão)
    ("semaforo_conta.c", "tools/t520/sem_ganchos.py", {"t520_nota": 1}),      # T-520: medidor, só com SPU_SEM_CONTA=1; vai para o lift ficar igual ao do exe do portão
)


def ganchos_do_sdk(sdk):
    """Os GANCHOS que o SDK deste pacote pede (a peça nativa existe nele)."""
    return [g for g in GANCHOS if (Path(sdk) / "runtime" / "spu" / "native" / g[0]).is_file()]


def tarefas_com_gancho(lifted_rt, funcao):
    """As tarefas cujo lift CHAMA a função (a linha da declaração não conta)."""
    rx = re.compile(r"(?m)^(?!extern\b).*\b" + re.escape(funcao) + r"\(ctx\b")
    return sorted(p.parent.name for p in Path(lifted_rt).glob("*/spu_recomp.c")
                  if rx.search(p.read_text(encoding="utf-8", errors="replace")))


def step_spu_tarefas(P, elf, log, prog, lf):
    """T-353: as 25 tarefas SPU do EBOOT (taskset) liftadas, para o exe rodá-las sem o SPU do RPCS3. Extrai os ELFs de SPU do
    próprio EBOOT do usuário (tools/extract_spu_images.py do SDK) e lifta cada um (spu_lifter.py --auto-functions)."""
    script = P["root"] / "scripts" / "lift_spu_tarefas.py"
    if not script.is_file():
        raise MontarError("este pacote não tem scripts/lift_spu_tarefas.py")
    shutil.rmtree(P["tarefas"], ignore_errors=True)
    env = dict(os.environ, PORT_ROOT=str(P["root"]))
    _run([_py(), script, "--ps3recomp", P["sdk"], "--eboot", elf, "--saida", P["tarefas"],
          "--twin", SPU_TWIN], log, P["root"], env=env, logfile=lf)
    if not list((P["tarefas"] / "lifted_rt").glob("t353_register.c")):
        raise MontarError("o lift das tarefas SPU não gerou o t353_register.c")
    for _nativa, rel, funcoes in ganchos_do_sdk(P["sdk"]):
        gancho = P["root"] / rel
        if not gancho.is_file():
            raise MontarError(f"este pacote não tem {rel}")
        _run([_py(), gancho, P["tarefas"] / "lifted_rt"], log, P["root"], logfile=lf)
        for f, n in funcoes.items():                      # confere o resultado: um gancho que não entrou não dá erro sozinho
            tem = tarefas_com_gancho(P["tarefas"] / "lifted_rt", f)
            if len(tem) != n:
                raise MontarError(f"o gancho {f} entrou em {len(tem)} de {n} tarefas SPU")


# as opções do build do Dono (int33 em diante: CMakeCache do build-dono / build-lbpk-semrpcs3b). O que o CMake do jogo liga
# por padrão (PORT_NATIVE_HOT, PORT_SPU_TWINS, PORT_SPU_LEAN, PORT_PPU_CACHE...) não precisa ser repetido aqui. T-423: conferido contra o
# CMakeCache do int44 e do int48; PORT_CLOCK_WRAP também é OFF aqui porque o lift se chama recompiled_1.20-rpmf (o CMake só o liga no recompiled_1.20).
BUILD_ENV = {"PORT_FASTMEM2": "ON", "PORT_VMX_NATIVE": "ON", "PORT_FASTMEM3": "3"}


def sem_rpcs3():
    """O padrão do pacote é o exe SEM o RPCS3 (PORT_NO_RPCS3=ON): ele não precisa de third_party_gpl nem do asmjit, e o
    scripts/gpl_check.py barra o link se achar qualquer símbolo do RPCS3. LBPK_KIT_RPCS3=1 compila o do int22 (com o RPCS3)."""
    return os.environ.get("LBPK_KIT_RPCS3") != "1"


def spu_extra_dirs(P):
    """Os lifted_rt que o CMake compila. Vazio = só o <SPU_DIR>/../lifted_rt (o do Wwise); com SPU_EXTRA_DIRS ele NÃO entra
    sozinho, então o exe sem RPCS3 lista os dois, como tools/semrpcs3b/build.ps1."""
    return [P["wwise"] / "lifted_rt", P["tarefas"] / "lifted_rt"] if sem_rpcs3() else []


def ops_v3(P):
    """T-479: o exe leva tambem a versao AVX2+FMA3 das tarefas SPU (chave SPU_OPS_V3). Sem a opcao o exe compila igual e a chave nao faz nada."""
    return sem_rpcs3() and (Path(P["sdk"]) / "tools" / "spu_ops_v3.py").is_file()


def step_compilar(P, elf, log, prog, lf, icon=""):
    env = build_env(log)
    env.update(BUILD_ENV)
    if sem_rpcs3():
        env["PORT_NO_RPCS3"] = "ON"          # o CMake do SDK lê a variável (e o do jogo roda o gpl_check no fim do link)
        env["PORT_FP_NOVO"] = "ON"           # T-403: tradutor de shaders limpo (o antigo não vem no pacote)
    else:
        env.pop("PORT_NO_RPCS3", None)
        env.pop("PORT_FP_NOVO", None)
    env["PYTHONUTF8"] = "1"
    P["build"].mkdir(parents=True, exist_ok=True)
    cmake = find_cmake()                     # caminho completo: o Popen do Windows procura no PATH do pai, não no env
    cfg = [cmake, "-B", P["build"], "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
           "-DCMAKE_C_COMPILER=clang-cl", "-DCMAKE_CXX_COMPILER=clang-cl", f"-DPS3RECOMP_DIR={P['sdk']}",
           f"-DRECOMP_DIR={P['mf']}", f"-DSPU_DIR={P['wwise'] / 'lifted'}", "-DPORT_HLE_NIDS_GENERATE=ON",
           "-DCMAKE_EXE_LINKER_FLAGS=/MAP /Brepro", f"-DPORT_ICON_PNG={icon}", f"-DPython3_EXECUTABLE={_py()}"]
    extra = ";".join(d.as_posix() for d in spu_extra_dirs(P))
    if extra:
        cfg.append(f"-DSPU_EXTRA_DIRS={extra}")
    if ops_v3(P):
        cfg.append("-DPORT_SPU_OPS_V3=ON")
    ext = P["root"] / "src" / "rpcs3_ext"                # o asmjit que o rpcs3_spu do SDK compila (só no exe com RPCS3)
    if not sem_rpcs3() and (ext / "3rdparty" / "asmjit" / "asmjit" / "src").is_dir():
        cfg.append(f"-DRPCS3_SRC={ext.as_posix()}")
    cfg.append(P["port"])
    _run(cfg, log, P["root"], env=env, logfile=lf)
    n = jobs_build()
    log(f"  compilando com {n} processo(s) em paralelo (prioridade baixa; o PC fica usável)")
    _run([cmake, "--build", P["build"], "-j", str(n)], log, P["root"], env=env, prog=prog, logfile=lf,
         total_re=re.compile(r"^\[(\d+)/(\d+)\]"))
    if not exe_path(P["root"]).is_file():
        raise MontarError("o build terminou sem o LBPKarting.exe")


STEPS = [  # (id, rótulo, segundos estimados numa máquina de 8 núcleos, função)
    ("loader", "Ler o EBOOT (loader)", 40, step_loader),
    ("lift_ppu", "Traduzir o código PPU (lift)", 120, step_lift_ppu),
    ("abi_flags", "Tirar os flags da ABI do código traduzido", 150, step_abi_flags),
    ("mem_fold", "Otimizar o código traduzido", 120, step_mem_fold),
    ("spu", "Traduzir os jobs das SPU", 30, step_spu),
    ("spu_wwise", "Traduzir o áudio (Wwise) das SPU", 60, step_spu_wwise),
    ("spu_tarefas", "Traduzir as tarefas das SPU", 120, step_spu_tarefas),
    ("compilar", "Compilar o LBPKarting.exe", 1800, step_compilar),
]


def _carimbo(sid, elf_sha, root):
    k = kit_info(root)
    P = paths(root)
    ganchos = [_sha_file(P["root"] / g[1]) for g in ganchos_do_sdk(P["sdk"]) if (P["root"] / g[1]).is_file()] if sid == "spu_tarefas" else []
    s = json.dumps([VERSAO, sid, elf_sha, k.get("ps3recomp_commit"), k.get("lbpk_commit"), k.get("lifter_commit"),
                    [BUILD_ENV, sem_rpcs3()] if sid == "compilar" else [SPU_TWIN, ganchos] if sid == "spu_tarefas" else None], sort_keys=True)
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def _outputs_ok(sid, P):
    return {"loader": (P["loader"] / "EBOOT_1.20.functions.json").is_file(),
            "lift_ppu": bool(list(P["lift"].glob("ppu_recomp_*.cpp"))) if P["lift"].is_dir() else False,
            "abi_flags": bool(list(P["rp"].glob("ppu_recomp_*.cpp"))) if P["rp"].is_dir() else False,
            "mem_fold": bool(list(P["mf"].glob("ppu_recomp_*.cpp"))) if P["mf"].is_dir() else False,
            "spu": (P["spu"] / "jobmods_register.c").is_file(),
            "spu_wwise": (P["wwise"] / "lifted_rt" / "cadeia_register.c").is_file(),
            "spu_tarefas": (P["tarefas"] / "lifted_rt" / "t353_register.c").is_file(),
            "compilar": exe_path(P["root"]).is_file()}[sid]


def plan(elf_sha, root=ROOT):
    """[(id, rótulo, segundos, precisa)]: o que falta fazer."""
    P = paths(root)
    try:
        est = json.loads(P["estado"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        est = {}
    out, sujo = [], False
    for sid, lab, sec, _fn in STEPS:
        precisa = sujo or est.get(sid) != _carimbo(sid, elf_sha, root) or not _outputs_ok(sid, P)
        sujo = sujo or precisa
        out.append((sid, lab, sec, precisa))
    return out


def montar(elf, elf_sha=None, root=ROOT, log=print, progress=None, step=None, icon="", tempos=None):
    """Roda as etapas que faltam. step(id, 'run'|'ok'|'skip'|'fail'). progress(fração 0..1 do montar inteiro)."""
    P = paths(root)
    elf = Path(elf)
    if not elf.is_file():
        raise MontarError(f"o ELF não existe: {elf}")
    elf_sha = elf_sha or _sha_file(elf)
    # Cópia com o nome do int22 (work/eboot/EBOOT_1.20.elf): o loader nomeia as saídas pelo nome do ELF e o PREPARAR grava
    # user/eboot/EBOOT_01.20.elf; com o mesmo nome o lift sai igual ao do int22 byte a byte.
    canon = P["work"] / "eboot" / "EBOOT_1.20.elf"
    if not canon.is_file() or canon.stat().st_size != elf.stat().st_size or _sha_file(canon) != elf_sha:
        canon.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(elf, canon)
    elf = canon
    step = step or (lambda *_: None)
    P["logs"].mkdir(parents=True, exist_ok=True)
    lf = P["logs"] / "montar.log"
    with open(lf, "a", encoding="utf-8") as f:
        f.write(f"\n=== montar {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
    todo = plan(elf_sha, root)
    total = sum(s for _i, _l, s, need in todo if need) or 1
    feito = [0.0]
    try:
        est = json.loads(P["estado"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        est = {}
    for (sid, lab, sec, need), (_s, _l, _sec, fn) in zip(todo, STEPS):
        if not need:
            step(sid, "skip")
            continue
        step(sid, "run")
        log(f"{lab}...")
        for later, *_ in STEPS[[s[0] for s in STEPS].index(sid):]:
            est.pop(later, None)
        P["estado"].parent.mkdir(parents=True, exist_ok=True)
        P["estado"].write_text(json.dumps(est, indent=1), encoding="utf-8")
        base = feito[0]
        sub = (lambda fr, b=base, s=sec: progress and progress(min(1.0, (b + s * max(0.0, min(1.0, fr))) / total)))
        t0 = time.monotonic()
        if tempos:
            tempos.abre(f"montar: {sid}")
        try:
            if sid == "compilar":
                fn(P, elf, log, sub, lf, icon=icon)
            else:
                fn(P, elf, log, sub, lf)
        except Exception:
            step(sid, "fail")
            if tempos:
                tempos.fecha(f"montar: {sid}", ok=False, nivel=1)
            raise
        if tempos:
            tempos.fecha(f"montar: {sid}", nivel=1)
        log(f"  ok ({time.monotonic() - t0:.0f} s)")
        est[sid] = _carimbo(sid, elf_sha, root)
        P["estado"].write_text(json.dumps(est, indent=1), encoding="utf-8")
        feito[0] += sec
        if progress:
            progress(feito[0] / total)
        step(sid, "ok")
    return exe_path(root)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    sys.path.insert(0, str(HERE))
    if argv[:1] == ["programas"]:
        ok = check_tools()
        for k, v in ok.items():
            print(f"{'ok   ' if v else 'FALTA'} {k}")
        print(f"clang-cl: {find_llvm()}\nvcvars: {find_vcvars()}\nmsvc portátil: {find_msvc_portable()}\n"
              f"cmake: {find_cmake()}\nninja: {find_ninja()}")
        return 0 if all(ok.values()) else 1
    if argv[:1] == ["montar"]:
        elf = argv[argv.index("--elf") + 1] if "--elf" in argv else None
        if not elf:
            st = json.loads((ROOT / "user" / "estado.json").read_text(encoding="utf-8"))
            elf = st["elf"]
        t0 = time.monotonic()
        try:
            exe = montar(elf, log=lambda s: print(s, flush=True))
        except MontarError as e:
            print(f"ERRO: {e}")
            return 1
        print(f"PRONTO: {exe} ({time.monotonic() - t0:.0f} s)")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    sys.exit(main())
