"""T-1136 (issue #30): modo portátil — as ferramentas do build (LLVM, MSVC/SDK, Ninja) dentro da pasta do port.

Sem o modo (padrão) elas ficam em %LOCALAPPDATA%\\<pasta_appdata>, compartilhadas entre cópias do port. Com o modo ligado
ficam em <pasta do port>\\ferramentas\\{LLVM,MSVC,Ninja}: dá para mover ou copiar a pasta inteira (outro disco, pendrive,
outro PC) e jogar ou preparar sem nada fora dela.

O interruptor é o arquivo ferramentas\\PORTATIL.txt: vai junto quando a pasta é movida, e o launcher, o PREPARAR e o
scripts\\build.bat leem o mesmo lugar. apply() só preenche PORT_LLVM / PORT_MSVC / PORT_NINJA que ainda não existem (quem
já definiu uma dessas à mão continua mandando). As três pastas são autocontidas: o env.bat do MSVC usa caminhos relativos
a ele mesmo (%~dp0, T-670), então a pasta pode mudar de lugar sem baixar nada de novo.
"""
import os
from manifesto import M as _M  # noqa: E402  (T-1001: game data)
import shutil
from pathlib import Path

DIRNAME = "ferramentas"
MARKER = "PORTATIL.txt"
# nome da pasta -> variável que o build.bat / llvm_portable / msvc_portable / proton_tools leem
TOOLS = (("LLVM", "PORT_LLVM"), ("MSVC", "PORT_MSVC"), ("Ninja", "PORT_NINJA"))


def tools_dir(root):
    return Path(root) / DIRNAME


def is_on(root):
    return (tools_dir(root) / MARKER).is_file()


def local_dir(env, name):
    """A pasta compartilhada de sempre (%LOCALAPPDATA%\\<pasta_appdata>\\<name>), ou None sem LOCALAPPDATA."""
    base = env.get("LOCALAPPDATA")
    return Path(base) / _M["identidade"]["pasta_appdata"] / name if base else None


def apply(env, root):
    """Com o modo ligado, aponta as variáveis das ferramentas para <root>\\ferramentas. Devolve True se ligado."""
    if not is_on(root):
        return False
    base = tools_dir(root)
    for name, var in TOOLS:
        if not env.get(var):
            env[var] = str(base / name)
    return True


def unapply(env, root):
    """Desfaz o apply() nesta sessão: tira as variáveis que ainda apontam para <root>\\ferramentas."""
    base = tools_dir(root)
    for name, var in TOOLS:
        if env.get(var) == str(base / name):
            del env[var]


def _ready(name, folder):
    """A pasta tem a ferramenta inteira? (mesmos testes do PREPARAR)."""
    if name == "LLVM":
        import llvm_portable
        return llvm_portable.is_ready(str(folder))
    if name == "MSVC":
        import msvc_portable
        return msvc_portable.is_ready(str(folder))
    return (Path(folder) / "ninja.exe").is_file()


def folder_size(path):
    total = 0
    for dirpath, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(dirpath, f))
            except OSError:
                pass
    return total


def plan(env, root):
    """O que ligar o modo faria: [(nome, origem ou None, bytes)] para cada ferramenta pronta em %LOCALAPPDATA% que ainda
    não está na pasta do port (essas são copiadas; o resto o PREPARAR baixa direto para lá quando precisar)."""
    out = []
    for name, _var in TOOLS:
        dst = tools_dir(root) / name
        src = local_dir(env, name)
        if _ready(name, dst) or not src or not src.is_dir() or not _ready(name, src):
            continue
        out.append((name, src, folder_size(src)))
    return out


def enable(env, root, copytree=shutil.copytree, log=print):
    """Liga o modo: copia para <root>\\ferramentas o que já está pronto em %LOCALAPPDATA% (nada é baixado nem apagado; a
    cópia vai para <nome>.copiando e só troca de nome no fim, então uma cópia pela metade nunca conta como pronta) e grava
    o PORTATIL.txt. Devolve a lista de nomes copiados. OSError sobe (disco cheio etc.) sem ligar o modo."""
    base = tools_dir(root)
    base.mkdir(parents=True, exist_ok=True)
    copied = []
    for name, src, size in plan(env, root):
        dst, tmp = base / name, base / (name + ".copiando")
        if tmp.exists():
            shutil.rmtree(tmp)
        log(f"[portátil] copiando {name} ({size / 2**30:.1f} GB) de {src}")
        copytree(src, tmp)
        if dst.exists():                      # pasta incompleta de antes: dá lugar à cópia pronta
            shutil.rmtree(dst)
        tmp.rename(dst)
        copied.append(name)
    (base / MARKER).write_text(
        f"Modo portátil do {_M['identidade']['nome_port']} (T-1136): as ferramentas do build ficam nesta pasta.\n"
        f"Apague este arquivo (ou desligue em Avançado) para voltar a usar %LOCALAPPDATA%\\{_M['identidade']['pasta_appdata']}.\n",
        encoding="utf-8")
    return copied


def disable(root):
    """Desliga o modo (só tira o PORTATIL.txt; as ferramentas ficam na pasta, para religar sem copiar).
    Devolve os bytes que ainda estão em <root>\\ferramentas (o usuário pode apagar a pasta se quiser)."""
    m = tools_dir(root) / MARKER
    if m.is_file():
        m.unlink()
    base = tools_dir(root)
    return folder_size(base) if base.is_dir() else 0
