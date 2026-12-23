"""T-1001: build tools (VC++ runtime, Visual Studio, winget, CMake/Ninja) and Wine/Proton detection.

Part of the launcher core that runs INSIDE the port's core module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from core.py, and test patches on core.X keep working. Do not import this file."""

# T-434: o RPCS3 (passo de decriptar) precisa do runtime C++ da Microsoft; num Windows novo ele nao abre
# ("CONCRT140.dll / MSVCP140.dll nao foi encontrado", visto na VM limpa em 02/11). Pacote oficial, so pelo winget.
VCREDIST_ID = "Microsoft.VCRedist.2015+.x64"
VCREDIST_DLLS = ("msvcp140.dll", "concrt140.dll", "vcruntime140.dll", "vcruntime140_1.dll")


def vcredist_ok(sysdir=None, exists=os.path.exists):
    """Confere as DLLs x64 que o RPCS3 usa. No Wine, aceita as DLLs internas se carregarem."""
    sysdir = sysdir or os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    paths = [os.path.join(sysdir, dll) for dll in VCREDIST_DLLS]
    if not all(exists(path) for path in paths):
        return False
    if running_under_wine():
        import ctypes
        from _ctypes import FreeLibrary

        try:
            for path in paths:
                FreeLibrary(ctypes.WinDLL(path)._handle)
        except OSError:
            return False
    return True


def vcredist_command(winget):
    return [winget, "install", "--id", VCREDIST_ID, "--exact", "--source", "winget",
            "--accept-package-agreements", "--accept-source-agreements", "--silent"]


def running_under_wine():
    """Proton usa a ntdll.dll do Wine, que exporta wine_get_version."""
    if os.name != "nt":
        return False
    import ctypes
    try:
        return hasattr(ctypes.WinDLL("ntdll.dll"), "wine_get_version")
    except OSError:
        return False


def winget_path(which=shutil.which):
    """Caminho do winget no Windows nativo, ou None."""
    return None if running_under_wine() else which("winget")


def missing_tools(tools=None, state=None):
    """Nomes (de TOOL_PACKAGES) que o check_tools marcou como faltando."""
    tools = check_tools(state=state) if tools is None else tools
    return [name for name, ok, _tip in tools if not ok and name in TOOL_PACKAGES]


LLVM_PORTABLE_SCRIPT = str(Path(__file__).resolve().parent / "llvm_portable.py")
MSVC_PORTABLE_SCRIPT = str(Path(__file__).resolve().parent / "msvc_portable.py")
PROTON_TOOLS_SCRIPT = str(Path(__file__).resolve().parent / "proton_tools.py")
# tipo de pacote portatil -> (script deste launcher, variavel que volta ao winget, linha do plano B, aviso quando falha)
PORTABLE = {
    "llvm": (LLVM_PORTABLE_SCRIPT, "PORT_LLVM_WINGET",
             "(se o LLVM portátil falhar: o pacote completo do LLVM pelo winget, ~4 GB)",
             "     O LLVM portátil não deu certo; tentando o pacote completo do LLVM pelo winget."),
    "msvc": (MSVC_PORTABLE_SCRIPT, "PORT_MSVC_WINGET",
             "(se as peças portáteis falharem: o Visual Studio Build Tools pelo winget, ~3 GB)",
             "     As peças portáteis do MSVC não deram certo; tentando o Visual Studio Build Tools pelo winget."),
}


# T-1171: plano B de um pacote do winget que nao e portatil por padrao. Ninja: se o winget nem abre (VM limpa da 0.7.6 #7,
# WinError 1920) ou falha, o Ninja oficial do GitHub (proton_tools.py ninja, o mesmo do Wine/Proton) em vez de parar.
WINGET_FALLBACK = {
    "Ninja": ("ninja", 0.1,
              "(se o winget falhar: o Ninja portátil oficial do GitHub, ~0,3 MB, SHA-256 conferido)",
              "     O winget não instalou o Ninja; baixando o Ninja portátil oficial do GitHub (SHA-256 conferido)."),
}


def _portable(p, env=None):
    """O pacote usa a versao portatil (T-552 LLVM, T-569 MSVC/SDK)? PORT_LLVM_WINGET=1 / PORT_MSVC_WINGET=1 voltam ao
    pacote completo do winget."""
    env = os.environ if env is None else env
    kind = p.get("portable")
    return bool(kind) and env.get(PORTABLE[kind][1]) != "1"


def winget_command(pkg_id, winget, override=None):
    """Comando do winget: id exato, fonte 'winget', nada alem do pacote oficial."""
    cmd = [winget, "install", "--id", pkg_id, "--exact", "--source", "winget",
           "--accept-package-agreements", "--accept-source-agreements"]
    return cmd + (["--override", override] if override else ["--silent"])


def install_command(name, winget, env=None):
    """Comando de um componente: o winget ou, para o LLVM, o llvm_portable.py deste launcher (que so baixa do release
    oficial no GitHub e confere o SHA-256 publicado antes de extrair)."""
    p = TOOL_PACKAGES[name]
    if _portable(p, env):
        return [console_python(), "-u", "-X", "utf8", PORTABLE[p["portable"]][0], "instalar"]
    return winget_command(p.get("winget_id", p["id"]), winget, p.get("override"))


def install_plan(missing, winget, env=None):
    """[{nome, id, origem, tamanho, url, need_gb, cmd, fallback}] na ordem do TOOL_PACKAGES.
    No Wine, Ninja e runtime usam os pacotes oficiais diretamente.
    fallback: o comando do winget (pacote completo do LLVM) que entra se o LLVM portatil falhar."""
    packages = {name: package for name, package in TOOL_PACKAGES.items() if name in missing}
    portable_only = not winget and running_under_wine()
    direct = {
        "Ninja": ("ninja", "Ninja portátil 1.13.2", "Ninja (release oficial no GitHub)"),
        VCREDIST_NAME: ("redist", "Microsoft Visual C++ Redistributable 14.51 (x64)", "Microsoft (instalador oficial)"),
    } if portable_only else {}
    plan = []
    for name, p in packages.items():
        port = _portable(p, env)
        if p.get("portable") and not port:
            pid, origin, size, need = p["winget_id"], p["winget_origin"], p["winget_size"], p["winget_need_gb"]
        else:
            pid, origin, size, need = p["id"], p["origin"], p["size"], p.get("need_gb", 0)
        cmd = None
        if name in direct:
            action, pid, origin = direct[name]
            cmd = [console_python(), "-u", "-X", "utf8", PROTON_TOOLS_SCRIPT, action]
        elif winget or (portable_only and port):
            cmd = install_command(name, winget, env)
        fb_wg = WINGET_FALLBACK.get(name) if (winget and not port and name not in direct) else None
        plan.append({"nome": name, "id": pid, "origem": origin, "tamanho": size, "url": p["url"], "need_gb": need,
                     "cmd": cmd,
                     "fallback": (winget_command(p["winget_id"], winget, p.get("override")) if winget and port else
                                  [console_python(), "-u", "-X", "utf8", PROTON_TOOLS_SCRIPT, fb_wg[0]] if fb_wg else None),
                     "fallback_gb": p["winget_need_gb"] if port and winget else (fb_wg[1] if fb_wg else 0),
                     "fallback_nome": name if fb_wg else None,
                     "tipo": p["portable"] if port else None, "licenca": p.get("license") if port else None,
                     "versao": llvm_portable.VERSION if port and p["portable"] == "llvm" else None})
    return plan


def _fallback_text(step, k):
    """Frase do plano B (k=2: na confirmacao; k=3: no log quando entra)."""
    if step.get("fallback_nome") in WINGET_FALLBACK:
        return WINGET_FALLBACK[step["fallback_nome"]][k]
    return PORTABLE[step.get("tipo") or "llvm"][k]


def format_plan(plan, t=lambda s: s, note=None):
    """Linhas da confirmacao: o que sera instalado, de onde vem e quanto baixa."""
    out = []
    for s in plan:
        shown = dict(s, origem=t(s["origem"]), tamanho=t(s["tamanho"]))
        if s.get("versao"):
            shown["id"] = t("LLVM portátil {versao}").format(versao=s["versao"])
        elif s.get("tipo"):
            shown["id"] = t(s["id"])
        out.append(t("  - {nome}: {id}  [origem: {origem}; tamanho: {tamanho}]").format(**shown))
        if s.get("licenca"):                              # T-569: a licenca da Microsoft na tela, antes do aceite
            out.append("    " + t("licença (aceita ao instalar): {url}").format(url=s["licenca"]))
        if s.get("fallback"):                             # T-552: o plano B aparece ANTES da confirmacao
            out.append("    " + t(_fallback_text(s, 2)))
    if any(s["nome"].startswith("Visual Studio") for s in plan):
        note = vs_note() if note is None else note
        if note:                                          # T-519: quem tem o VS 2022 entende por que vem outro
            out.append("    " + t(note[0]).format(**note[1]))
    return out


def refresh_path_from_registry(environ=None, reader=None):
    """Depois de instalar programas, o PATH deste processo esta velho (o winget grava no registro, nao aqui): junta ao PATH
    as pastas novas de HKLM e HKCU, sem repetir nem tirar nada. Visto na VM limpa (T-366): o CMake instalado aparecia como 'ainda falta'.
    reader() devolve a lista de valores Path do registro (so para teste); fora do Windows nao faz nada."""
    environ = os.environ if environ is None else environ
    if reader is None:
        if sys.platform != "win32":
            return environ.get("PATH", "")
        def reader():
            import winreg
            vals = []
            for root, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                              (winreg.HKEY_CURRENT_USER, "Environment")):
                try:
                    with winreg.OpenKey(root, sub) as k:
                        vals.append(winreg.QueryValueEx(k, "Path")[0])
                except OSError:
                    pass
            return vals
    atual = [x for x in environ.get("PATH", "").split(os.pathsep) if x]
    vistos = {x.lower().rstrip("\\") for x in atual}
    for val in reader():
        for pasta in os.path.expandvars(val).split(os.pathsep):
            if pasta and pasta.lower().rstrip("\\") not in vistos:
                atual.append(pasta)
                vistos.add(pasta.lower().rstrip("\\"))
    environ["PATH"] = os.pathsep.join(atual)
    return environ["PATH"]


def _free_gb(disk_usage=shutil.disk_usage):
    """(disco, GB livres) do disco onde o winget instala (o do sistema); None se nao der para medir."""
    disco = os.environ.get("SystemDrive", "C:") + "\\"
    try:
        return disco, disk_usage(disco).free / 1e9
    except OSError:
        return None


INSTALL_TIMEOUT_MIN = {"Visual Studio Build Tools (C++ x64)": 120, "LLVM (clang-cl)": 90}   # T-521; os outros: 15
# T-552: o LLVM portatil baixa ~1 GB (um segundo clique continua de onde parou); 90 min cabe ~1,5 Mbit/s.
_SPIN = re.compile(r"^[\s\-\\|/]*$")                   # o giro - \ | / do winget
_BAR = re.compile("[▀-▟]" r"|\d+(\.\d+)?\s*[KMG]B\s*/\s*\d")    # blocos da barra ou "12 MB / 300"


def run_live(cmd, log, name="", t=lambda s: s, timeout_min=15, popen=subprocess.Popen, clock=time.monotonic,
             beat_s=60, bar_s=15):
    """T-521: roda o winget mostrando a saida AO VIVO (antes so aparecia no fim, e o VS leva dezenas de minutos),
    um 'ainda instalando X... N min' a cada beat_s e para depois de timeout_min. Devolve o codigo de saida
    (-3 = passou do tempo). As barras de progresso do winget (redesenhadas com CR) saem no maximo a cada bar_s."""
    import queue
    p = popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    q = queue.Queue()

    def reader():
        try:
            for line in p.stdout:
                q.put(line)
        finally:
            q.put(None)
    threading.Thread(target=reader, daemon=True).start()
    start = last_beat = clock()
    last_bar = -1e9
    done_reading = False
    while True:
        try:
            line = q.get(timeout=1)
        except queue.Empty:
            line = ""
        if line is None:
            done_reading = True
        elif line:
            ln = line.rstrip()
            now = clock()
            if ln.strip() and not _SPIN.match(ln):
                if _BAR.search(ln):
                    if now - last_bar >= bar_s:
                        log("     " + ln.strip())
                        last_bar = now
                else:
                    log("     " + ln)
        now = clock()
        if done_reading and p.poll() is not None:
            return p.returncode
        if done_reading:
            try:
                return p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        if now - start > timeout_min * 60:
            p.kill()
            log(t("     {nome}: passou de {m} min sem terminar; parei. Clique de novo para tentar outra vez.").format(
                nome=name, m=timeout_min))
            return -3
        if now - last_beat >= beat_s:
            last_beat = now
            log(t("     ainda instalando {nome}... {m} min").format(nome=name, m=int((now - start) // 60)))


# T-1171: o Windows recusa ABRIR o winget.exe (atalho em WindowsApps) por instantes, tipicamente num Windows novo enquanto o
# App Installer se atualiza sozinho: WinError 1920 (VM limpa da 0.7.6 #7, 10/12: o Ninja falhou assim logo depois de o mesmo
# winget instalar o VC++ redist). Esses erros tentam de novo; winget ausente (2, FileNotFoundError) nao.
WINGET_RETRY_WINERRORS = (5, 32, 1920)
WINGET_RETRY_WAITS = (10, 20)


def _run_install_cmd(cmd, name, run, log, t, sleep=None):
    """Roda um comando de instalacao e devolve o codigo (-1 = nem abriu). run None = ao vivo (run_live). Se o Windows
    recusa abrir o programa por instantes (WINGET_RETRY_WINERRORS), espera e tenta de novo (T-1171)."""
    for wait in WINGET_RETRY_WAITS + (None,):
        try:
            return _run_install_cmd_once(cmd, name, run, log, t)
        except OSError as e:
            if wait is None or getattr(e, "winerror", None) not in WINGET_RETRY_WINERRORS:
                log(t("     erro ao rodar o winget: {erro}").format(erro=e))
                return -1
            log(t("     erro ao rodar o winget: {erro}").format(erro=e))
            (sleep or time.sleep)(wait)
    return -1


def _run_install_cmd_once(cmd, name, run, log, t):
    if run is None:                                         # T-521: ao vivo, com aviso a cada minuto e tempo limite
        return run_live(cmd, log, name, t, INSTALL_TIMEOUT_MIN.get(name, 15))
    # T-434: sem janela de console (do pythonw saia uma janela preta vazia por cima do launcher, escondendo o UAC)
    p = run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for line in (p.stdout or "").splitlines():
        if line.strip():
            log("     " + line.rstrip())
    return p.returncode


def install_missing(plan, simulate=True, run=None, log=print, progress=None, recheck=None, t=lambda s: s,
                    disk_usage=shutil.disk_usage, replan=None):
    """Roda (ou, com simulate=True, so MOSTRA) os comandos do plano, um por componente, e confere de novo no fim.

    log(texto) recebe cada linha (t traduz os textos fixos); progress(i, n, nome) avisa o passo atual. Devolve {resultados: [(nome, rc|None)], faltando: [...]}.
    Falha de um componente nao impede os outros (o resumo diz quais falharam). simulate: nada e executado (rc None).
    Antes de instalar confere o espaco livre no disco do sistema (need_gb de cada componente): sem espaco, para com a mensagem
    (quanto falta e onde) e devolve sem_espaco=True; nada e' instalado pela metade (v0.3, a VM de 28/10 ficou sem disco no LLVM).
    replan(nomes) -> plano (T-1162): se no fim falta algo que NAO estava no plano, instala isso na mesma rodada (uma vez). Caso da
    VM limpa da 0.7.6: as pecas portateis do MSVC falharam, o plano B pos o VS completo do winget e com o VS o CMake passa a ser
    preciso (cmake_optional); o plano tinha sido feito sem o CMake e o PREPARAR parava em 'Ainda falta: CMake'."""
    res = _install_missing(plan, simulate, run, log, progress, recheck, t, disk_usage)
    if simulate or not replan or res.get("sem_espaco"):
        return res
    tried = {step["nome"] for step in plan}
    novos = [m for m in res["faltando"] if m not in tried]
    if not novos:
        return res
    extra = [step for step in replan(novos) if step["nome"] in novos]
    if not extra:
        return res
    log("  + " + ", ".join(step["nome"] for step in extra))
    res2 = _install_missing(extra, simulate, run, log, progress, recheck, t, disk_usage)
    out = {"resultados": res["resultados"] + res2["resultados"], "faltando": res2["faltando"]}
    if res2.get("sem_espaco"):
        out["sem_espaco"] = True
    return out


def _install_missing(plan, simulate, run, log, progress, recheck, t, disk_usage):
    recheck = recheck or check_tools
    results = []
    n = len(plan)
    free = None if simulate else _free_gb(disk_usage)
    if free:
        todo = [st for st in plan if st["cmd"]]
        total = sum(st.get("need_gb", 0) for st in todo)
        if total > free[1]:
            log(t("  Pouco espaço livre em {disco}: instalar tudo precisa de ~{precisa} GB e há só {livre} GB "
                  "(faltam ~{falta} GB). Libere espaço e clique de novo; nada foi instalado.").format(
                disco=free[0], precisa=f"{total:.1f}", livre=f"{free[1]:.1f}", falta=f"{total - free[1]:.1f}"))
            return {"resultados": [(st["nome"], -2) for st in todo], "faltando": [st["nome"] for st in todo], "sem_espaco": True}
    for i, step in enumerate(plan, 1):
        if progress:
            progress(i, n, step["nome"])
        if not step["cmd"]:
            log(t("  {nome}: sem winget; baixe do site oficial: {url}").format(nome=step["nome"], url=step["url"]))
            results.append((step["nome"], None))
            continue
        shown = " ".join(f'"{c}"' if " " in c else c for c in step["cmd"])
        if simulate:
            log(t("  SIMULAR ({i}/{n}) {cmd}").format(i=i, n=n, cmd=shown))
            results.append((step["nome"], None))
            continue
        free = _free_gb(disk_usage)
        if free and step.get("need_gb", 0) > free[1]:        # o disco encheu no meio (o instalador anterior comeu o espaco)
            log(t("  Pouco espaço livre em {disco}: {nome} precisa de ~{precisa} GB e há só {livre} GB "
                  "(faltam ~{falta} GB). Libere espaço e clique de novo; o resto não foi instalado.").format(
                disco=free[0], nome=step["nome"], precisa=f"{step['need_gb']:.1f}", livre=f"{free[1]:.1f}",
                falta=f"{step['need_gb'] - free[1]:.1f}"))
            results.append((step["nome"], -2))
            refresh_path_from_registry()
            return {"resultados": results, "faltando": missing_tools(recheck()), "sem_espaco": True}
        log(f"  ({i}/{n}) {step['nome']}: {shown}")
        rc = _run_install_cmd(step["cmd"], step["nome"], run, log, t)
        if rc != 0 and step.get("fallback"):                # T-552/T-569: o portatil falhou -> o pacote completo do winget
            log(t(_fallback_text(step, 3)))
            free = _free_gb(disk_usage)
            if free and step.get("fallback_gb", 0) > free[1]:
                log(t("  Pouco espaço livre em {disco}: {nome} precisa de ~{precisa} GB e há só {livre} GB "
                      "(faltam ~{falta} GB). Libere espaço e clique de novo; o resto não foi instalado.").format(
                    disco=free[0], nome=step["nome"], precisa=f"{step['fallback_gb']:.1f}", livre=f"{free[1]:.1f}",
                    falta=f"{step['fallback_gb'] - free[1]:.1f}"))
            else:
                log("  " + " ".join(f'"{c}"' if " " in c else c for c in step["fallback"]))
                rc = _run_install_cmd(step["fallback"], step["nome"], run, log, t)
        results.append((step["nome"], rc))
    if not simulate:
        refresh_path_from_registry()
    missing = [] if simulate else missing_tools(recheck())
    return {"resultados": results, "faltando": missing}


def install_main(argv=None, which=shutil.which, tools=None, out=print, run=subprocess.run, recheck=None):
    """python launcher/core.py instalar [--simular | --confirmo]
    --simular: mostra o plano e os comandos, sem instalar. --confirmo: instala DE VERDADE (so para o teste em Windows limpo,
    T-366; o aviso de baixar/instalar/aceitar licencas e' o proprio argumento). Sem nenhum dos dois, so mostra o plano e sai com 2.
    Codigo de saida: 0 = nada falta (ou simulado), 1 = ainda falta algo depois de instalar, 2 = nada foi feito."""
    argv = list(sys.argv[2:] if argv is None else argv)
    simulate = "--simular" in argv
    missing = missing_tools(tools)
    if not missing:
        out("Nada falta: todas as ferramentas ja estao no PC.")
        return 0
    winget = winget_path(which)
    plan = install_plan(missing, winget)
    out("Vai instalar (so fontes oficiais, via winget):" if winget else "Ferramentas em falta (so fontes oficiais):")
    for ln in format_plan(plan):
        out(ln)
    if "--confirmo" in argv and not simulate:
        res = install_missing(plan, simulate=False, run=run, log=out, recheck=recheck,
                              replan=lambda nomes: install_plan(nomes, winget))   # T-1162
        if res["faltando"]:
            out("Ainda falta: " + ", ".join(res["faltando"]))
            return 1
        out("Tudo pronto para compilar.")
        return 0
    if not simulate:
        out("Isto baixa e instala programas e aceita os termos de licenca de cada um. Rode com --simular para so ver os comandos "
            "(ou --confirmo para instalar de verdade).")
        return 2
    install_missing(plan, simulate=True, log=out)
    return 0


if __name__ == "__main__" and sys.argv[1:2] == ["instalar"]:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(install_main())
