"""T-1001: Visual Studio detection (installed versions, vcvars) and the decrypt-with-your-RPCS3 guide.

Part of the launcher core that runs INSIDE the port's core module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from core.py, and test patches on core.X keep working. Do not import this file."""

DECRYPT_GUIDE = (
    "Como decriptar o EBOOT com o SEU RPCS3 (o port nao faz isso por voce):\n"
    "  1. Abra o RPCS3 (com o firmware do PS3 instalado nele).\n"
    "  2. Menu Utilities > Decrypt PS3 Binaries.\n"
    "  3. Escolha o EBOOT.BIN da pasta do jogo (PS3_GAME\\USRDIR\\EBOOT.BIN).\n"
    "  4. O RPCS3 grava o EBOOT.elf na mesma pasta. Volte aqui e clique em 'Conferir ELF'."
)


VS_NEEDED = "18"      # T-519/T-527: scripts/build.bat aceita o VS 18 (2026) com C++, qualquer edicao; o 17 (2022) nao foi provado
VS_NOTE = ("Você já tem o Visual Studio {versao} neste PC, mas o port só foi testado com o Visual Studio 2026 "
           "(versão 18). O Build Tools 2026 é instalado ao lado, sem mexer no que você já tem.")


def installed_vs(run=subprocess.run, env=None):
    """T-519: [(versao_maior, pasta)] dos Visual Studio instalados (vswhere do proprio instalador da Microsoft)."""
    env = env or os.environ
    vswhere = Path(env.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    try:
        if not vswhere.is_file():
            return []
        r = run([str(vswhere), "-all", "-products", "*", "-format", "json", "-utf8"], capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        items = json.loads(r.stdout or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    return [(str(i.get("installationVersion", "")).split(".")[0], i.get("installationPath", "")) for i in items
            if isinstance(i, dict) and i.get("installationVersion")]


def vs_note(found=None):
    """A frase para quem tem outro Visual Studio (ex. o 2022) e nao o 18: por que o launcher instala outro. None se nao precisa."""
    found = installed_vs() if found is None else found
    vers = sorted({v for v, _p in found if v and v != VS_NEEDED}, reverse=True)
    if not vers or any(v == VS_NEEDED for v, _p in found):
        return None
    names = {"17": "2022 (17)", "16": "2019 (16)", "15": "2017 (15)"}
    return VS_NOTE, {"versao": ", ".join(names.get(v, v) for v in vers)}


VCVARS_DEFAULT = r"C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
VC_COMPONENT = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"


def vcvars_path(env=None, exists=os.path.exists, run=subprocess.run):
    """T-527: o vcvars64.bat que o scripts/build.bat vai usar, pelo MESMO criterio dele: PORT_VCVARS64; senao o vswhere
    (VS 18+ com C++, qualquer edicao: Build Tools, Community, Professional, Enterprise; PORT_VS_MIN muda o minimo);
    senao o Build Tools 18 no caminho padrao. None = nao tem."""
    env = env or os.environ
    own = env.get("PORT_VCVARS64")
    if own:
        return own if exists(own) else None
    vswhere = env.get("PORT_VSWHERE") or str(Path(env.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
                                              / "Microsoft Visual Studio" / "Installer" / "vswhere.exe")
    if exists(vswhere):
        try:
            r = run([vswhere, "-latest", "-products", "*", "-version", env.get("PORT_VS_MIN") or "18.0",
                     "-requires", VC_COMPONENT, "-property", "installationPath"], capture_output=True, text=True,
                    encoding="utf-8", errors="replace", timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for line in (r.stdout or "").splitlines():
                if line.strip():
                    vc = str(Path(line.strip()) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat")
                    if exists(vc):
                        return vc
                    break
        except (OSError, subprocess.SubprocessError):
            pass
    return VCVARS_DEFAULT if exists(VCVARS_DEFAULT) else None
