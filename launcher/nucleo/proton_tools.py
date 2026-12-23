"""Install the official Ninja and VC++ runtime packages after Prepare consent."""
import hashlib
from manifesto import M as _M  # noqa: E402  (T-1001: game data)
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile


NINJA_URL = "https://github.com/ninja-build/ninja/releases/download/v1.13.2/ninja-win.zip"
NINJA_SHA = "07fc8261b42b20e71d1720b39068c2e14ffcee6396b76fb7a795fb460b78dc65"
# Microsoft winget-pkgs, Microsoft.VCRedist.2015+.x64 14.51.36231.0.
REDIST_SHA = "90e48ade404e4576d023abfa374f323555f233982a8805ea9ac63dca9491a16b"
REDIST_URL = ("https://download.visualstudio.microsoft.com/download/pr/"
              "c1bd4f2c-3672-468e-8480-7ed419dbb641/"
              f"{REDIST_SHA.upper()}/VC_redist.x64.exe")


def ninja_path(env):
    if env.get("PORT_NINJA"):                     # T-1136: modo portatil (launcher/portatil.py) ou a mao
        return Path(env["PORT_NINJA"]) / "ninja.exe"
    base = env.get("LOCALAPPDATA")
    return Path(base) / _M["identidade"]["pasta_appdata"] / "Ninja" / "ninja.exe" if base else None


def download(url, sha, file, limit, opener=None, tries=3, sleep=None):
    """_download_once com ate `tries` tentativas em queda de rede (T-1171; SHA ou tamanho errado nao tenta de novo)."""
    import http.client  # noqa: PLC0415
    for i in range(1, tries + 1):
        try:
            return _download_once(url, sha, file, limit, opener)
        except (OSError, http.client.HTTPException):
            if i == tries:
                raise
            (sleep or time.sleep)(3 * i)


def _download_once(url, sha, file, limit, opener=None):
    if opener is None:
        from updater import urlopen
        opener = urlopen
    digest = hashlib.sha256()
    size = 0
    with opener(url, timeout=30) as response, file.open("wb") as out:
        while block := response.read(1 << 20):
            size += len(block)
            if size > limit:
                raise ValueError("download excedeu o tamanho máximo esperado")
            digest.update(block)
            out.write(block)
    if digest.hexdigest() != sha:
        raise ValueError("SHA-256 diferente do esperado")


def install_ninja(env=None):
    target = ninja_path(os.environ if env is None else env)
    if target is None:
        raise ValueError("LOCALAPPDATA indisponível para instalar o Ninja")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        folder = Path(tmp)
        archive = folder / "ninja.zip"
        download(NINJA_URL, NINJA_SHA, archive, 8 << 20)
        staged = folder / target.name
        with zipfile.ZipFile(archive) as package, package.open(target.name) as src, staged.open("wb") as out:
            shutil.copyfileobj(src, out)
        os.replace(staged, target)
    return 0


def install_runtime(run=subprocess.run):
    with tempfile.TemporaryDirectory(prefix=_M["identidade"]["prefixo_temp"] + "redist-") as tmp:
        exe = Path(tmp) / "VC_redist.x64.exe"
        download(REDIST_URL, REDIST_SHA, exe, 64 << 20)
        result = run([str(exe), "/install", "/quiet", "/norestart"], timeout=600)
    return 0 if result.returncode in (0, 3010) else result.returncode


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        return {"ninja": install_ninja, "redist": install_runtime}[argv[0]]()
    except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as error:
        return str(error)


if __name__ == "__main__":
    sys.exit(main())
