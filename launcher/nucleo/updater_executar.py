"""T-1001: explaining what an update does, the local network list and the top-level run().

Part of the launcher core that runs INSIDE the port's updater module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from updater.py, and test patches on updater.X keep working. Do not import this file."""

def explain_text(line):
    '''A parte 'frase' de uma linha de falha do teste (antes do parenteses tecnico).'''
    return line.split(" (", 1)[0] if " (" in line else line



# ------------------------------------------------------------------ rede local (desenvolvimento)
def parse_list(text):
    """Nomes de pacote de pacotes.txt, na ordem. So nomes simples .zip (nada de pasta ou caminho)."""
    out = []
    for line in text.splitlines():
        name = line.strip().split()[0] if line.strip() else ""
        if not name or name.startswith("#"):
            continue
        if not NAME_OK.fullmatch(name):
            raise ValueError(f"nome de pacote estranho no servidor: {name!r}")
        out.append(name)
    return out


def fetch_list(url, opener=urlopen, timeout=8):
    with opener(f"{url}/pacotes.txt", timeout=timeout) as r:
        return parse_list(r.read().decode("utf-8", errors="replace"))


def pending(names, root=core.ROOT):
    done = applied(root)
    return [n for n in names if n not in done]


def run_lan(url, root=core.ROOT, log=print, progress=None, opener=urlopen, ini=None):
    # T-1022 (A5): o modo de rede local nao tem assinatura; com a chave do autor no launcher so roda com o
    # [atualizacao] sem_assinatura = 1 do .ini local (desenvolvimento), que nao vem por atualizacao nenhuma
    if assinatura.CHAVES_PUBLICAS and not _ini(root, ini).getboolean("atualizacao", "sem_assinatura", fallback=False):
        raise CheckError(M_LAN_SIG, f"servidor {url} sem assinatura")
    log(f"Procurando atualizações em {url} ...")
    try:
        names = fetch_list(url, opener=opener)
    except (OSError, ValueError) as e:
        raise OSError(f"não achei o servidor de atualização da rede local ({url}): {e}.") from e
    todo = pending(names, root)
    if not todo:
        return [], "Já estava tudo atualizado.", False
    done, rebuild = [], False
    for i, name in enumerate(todo, 1):
        log(f"[{i}/{len(todo)}] Baixando {name} ...")
        z = Path(root) / "user" / name
        download(f"{url}/pacotes/{name}", z, opener=opener, gh=False,
                 progress=(lambda g, t, i=i: progress(i, len(todo), g, t)) if progress else None)
        log(f"[{i}/{len(todo)}] Aplicando {name} ...")
        try:
            files = apply_zip(z, root)
        finally:
            z.unlink(missing_ok=True)
        mark_applied(name, root)
        done.append(name)
        rebuild = worst_kind(rebuild, needs_rebuild(files))
        log(f"  {len(files)} arquivo(s).")
    return done, "Pronto: {n} atualização(ões) aplicada(s).", rebuild


def run(root=core.ROOT, log=print, progress=None, opener=urlopen, url=None, ini=None):
    """Procura e aplica. Devolve (aplicados, mensagem, precisa_recompilar). Levanta OSError/ValueError com texto para a tela."""
    if (Path(root) / ".git").exists():             # pasta de desenvolvimento: nunca extrai zip por cima do repositorio
        return [], "Esta é a pasta de desenvolvimento (git): atualize pelo git, não pelo launcher.", False
    lan = url or lan_server(root, ini)
    if lan:
        return run_lan(lan.rstrip("/"), root, log, progress, opener, ini)
    return run_github(root, log, progress, opener, ini)
