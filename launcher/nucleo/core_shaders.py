"""T-1001: shader pre-compilation and shader cache (start, progress, stop, priority).

Part of the launcher core that runs INSIDE the port's core module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from core.py, and test patches on core.X keep working. Do not import this file."""

def supports_precompile(exe, reader=None):
    return SHC_FLAG in exe_reads(exe, {SHC_FLAG}, reader=reader)


def parse_shc(line):
    """'[shc] precompile 12/80' -> (12, 80); outras linhas -> None."""
    m = _SHC_RE.search(line)
    return (int(m.group(1)), int(m.group(2))) if m else None


# T-567: estimativa da janela de shaders. O exe faz primeiro o tier1 (os PSO observados: 'PSO states observed=P' na linha
# '[shc] game coverage'; o contador vai de 0 a P e cada item e caro) e depois ~43 mil variantes baratas. A conta antiga
# (taxa desde o 1o numero x tudo o que falta) dizia "~40 min" na VM do teste e o jogo ficou jogavel em ~2 min e pronto
# em ~10 (LOG 08/11 19:15). Agora: taxa dos ultimos 60 s, so depois de 15 s de aquecimento da fase, e antes do tier1 so
# o que falta ATE o tier1 (o que o jogador espera de fato).
_SHC_COVER_RE = re.compile(r"PSO states observed=(\d+)")


def parse_shc_tier1_total(line):
    """'[shc] game coverage: ... PSO states observed=2279 ...' -> 2279; outras linhas -> None."""
    m = _SHC_COVER_RE.search(line)
    return int(m.group(1)) if m else None


class ShcEta:
    """Tempo que falta na janela 'Preparando os shaders'. update(n, m, agora) a cada '[shc] precompile N/M',
    tier1_done(agora) na linha '[shc] tier1 done'; estimate(agora) -> (tipo, segundos ou None):
    'tier1' (pode jogar em), 'resto' (depois do tier1), 'total' (exe sem a contagem do tier1), 'quase' (contador ja
    passou do tier1 e o exe ainda termina os kernels), 'calculando' (aquecendo) ou 'pronto'."""
    WARM_S = 15.0         # abrir o device, ler as receitas e os 1os PSO (drivers frios) nao entram na taxa
    WINDOW_S = 60.0       # taxa dos ultimos 60 s: segue as mudancas de ritmo
    MIN_SPAN_S = 5.0
    QUASE_MAX_S = 120.0   # passou do tier1 e o 'tier1 done' nao veio (exe no modo antigo): volta a contar o total

    def __init__(self, now, tier1_total=0):
        self.tier1_total = tier1_total or 0
        self.tier1 = False
        self.t_phase = now
        self.t_quase = None
        self.samples = []
        self.n = self.m = 0

    def update(self, n, m, now):
        self.n, self.m = n, m
        if self.tier1_total and not self.tier1 and n >= self.tier1_total and self.t_quase is None:
            self.t_quase = now
        if now - self.t_phase < self.WARM_S:
            return
        self.samples.append((now, n))
        while len(self.samples) > 2 and now - self.samples[1][0] >= self.WINDOW_S:
            self.samples.pop(0)

    def tier1_done(self, now):
        self.tier1, self.t_phase, self.samples = True, now, []

    def _rate(self):
        if len(self.samples) < 2:
            return 0.0
        (t0, n0), (t1, n1) = self.samples[0], self.samples[-1]
        return (n1 - n0) / (t1 - t0) if t1 - t0 >= self.MIN_SPAN_S and n1 > n0 else 0.0

    def estimate(self, now):
        if self.m and self.n >= self.m:
            return ("pronto", None)
        legacy = self.t_quase is not None and now - self.t_quase > self.QUASE_MAX_S
        if self.tier1 or not self.tier1_total or legacy:
            phase, target = ("resto" if self.tier1 else "total"), self.m
        elif self.n >= self.tier1_total:
            return ("quase", None)
        else:
            phase, target = "tier1", self.tier1_total
        r = self._rate()
        return (phase, (target - self.n) / r) if r > 0 else ("calculando", None)


# T-556: o exe imprime '[shc] tier1 done' quando os shaders e pipelines que o jogo usa de fato estao prontos (os ~2.300 PSO
# observados, ja gravados no pipelines.bin); o resto (as ~43 mil variantes) so evita compilar no meio da partida.
# O launcher guarda isso em 'tier1-<SHA do exe>.txt' (mesmo conteudo do ready-<sha>.txt). O exe grava
# 'precompile-complete.txt' ao acabar com 0 erros; se o launcher estava fechado, a proxima abertura transforma
# tier1 + complete em ready (promote_ready). 'precompile.pid' = o preparo em segundo plano ainda esta rodando.
_SHC_TIER1_RE = re.compile(r"\[shc\] tier1 done")
SHC_COMPLETE = "precompile-complete.txt"
SHC_PID = "precompile.pid"
# T-556 (medido): com o jogo aberto, o preparo com todos os nucleos (nproc-2 compiladores) travou a carga da luta por ~75 s
# (6 de 6 tentativas); com 2 compiladores o jogo nao sentiu nada. O launcher grava este arquivo ao mandar o preparo para
# segundo plano; o exe le (a cada 0,5 s) e passa a usar so esse numero de trabalhadores. Some quando o preparo acaba ou
# quando um preparo em primeiro plano comeca.
SHC_BG_FLAG = "precompile-background.txt"
SHC_BG_WORKERS = 2


def set_background_flag(exe, on):
    f = shader_cache_dir(exe) / SHC_BG_FLAG
    try:
        if on:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(str(SHC_BG_WORKERS), encoding="utf-8")
        elif f.exists():
            f.unlink()
    except OSError:
        pass


def _marker_text(identity):
    return json.dumps(identity, ensure_ascii=False, sort_keys=True) if identity is not None else "ok\n"


def _marker_ok(marker, identity):
    if identity is None:
        return marker.is_file()
    try:
        return json.loads(marker.read_text(encoding="utf-8")) == identity
    except (OSError, ValueError):
        return False


def tier1_marker(exe, hasher=sha256_file):
    return shader_cache_dir(exe) / f"tier1-{hasher(exe)}.txt"


def write_tier1(exe, identity, exe_hash):
    d = shader_cache_dir(exe)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"tier1-{exe_hash}.txt").write_text(_marker_text(identity), encoding="utf-8")


def tier1_ready(exe, hasher=sha256_file, identity=None):
    """Os shaders que o jogo usa ja foram preparados para este exe e estes arquivos do jogo (mesmo que falte o resto)."""
    return _marker_ok(tier1_marker(exe, hasher), identity)


def write_ready(exe, identity, exe_hash, apis=("d3d12",)):
    d = shader_cache_dir(exe)
    d.mkdir(parents=True, exist_ok=True)
    shader_ready_marker(exe, exe_hash, identity).write_text(_marker_text(identity), encoding="utf-8")   # T-557: ready-<id do tradutor>
    write_api_ready(exe, apis, identity, exe_hash)          # T-1237: a marca de cada API que este preparo deixou pronta
    try:
        (d / SHC_PID).unlink()
    except OSError:
        pass


def promote_ready(exe, hasher=sha256_file, identity=None):
    """Um preparo em segundo plano acabou com o launcher fechado: tier1 + 'precompile-complete.txt' (mais novo que o tier1)
    viram o ready-<sha>. True se promoveu."""
    d = shader_cache_dir(exe)
    t1, done = tier1_marker(exe, hasher), d / SHC_COMPLETE
    try:
        if not (t1.is_file() and done.is_file() and done.stat().st_mtime >= t1.stat().st_mtime):
            return False
    except OSError:
        return False
    if not _marker_ok(t1, identity):
        return False
    write_ready(exe, identity, hasher(exe))
    return True


# T-955: 'shadercache\\conferido.json' = o launcher ja conferiu (rodando o exe com --shader-source-id) que o cache esta
# completo para ESTE exe (tamanho + data) com ESTA pasta do jogo e ESTE update. O prep.plan (a etapa 'shaders') e o menu
# (JOGAR) leem so isto, sem abrir o exe. Exe novo (atualizacao do kit, montar de novo), outra pasta ou outro update =
# a marca nao vale e a etapa roda de novo (e so confere se o cache ja serve; o preparo so compila o que falta).
SHC_CHECKED = "conferido.json"


def _shaders_key(exe, state, root=ROOT):
    st = Path(exe).stat()
    upd = update_ready(state or {}, root)
    key = {"exe": str(Path(exe).resolve()), "size": st.st_size, "mtime_ns": st.st_mtime_ns,
           "game_dir": str((state or {}).get("game_dir") or ""), "update_dir": str(upd or "")}
    key["backends"] = prep_apis(exe)                    # T-1237: trocar de API (ou de driver) = conferir de novo
    key["driver"] = gpu_driver_id()
    return key


def write_shaders_checked(exe, state, root=ROOT):
    try:
        d = shader_cache_dir(exe)
        d.mkdir(parents=True, exist_ok=True)
        (d / SHC_CHECKED).write_text(json.dumps(_shaders_key(exe, state, root), ensure_ascii=False, sort_keys=True),
                                     encoding="utf-8")
        return True
    except OSError:
        return False


def shaders_checked(exe, state, root=ROOT):
    """True se a marca 'conferido.json' vale para este exe, jogo e update (e o ready + cache Vulkan continuam no cache)."""
    try:
        d = shader_cache_dir(exe)
        got = json.loads((d / SHC_CHECKED).read_text(encoding="utf-8"))
        if got != _shaders_key(exe, state, root) or not any(d.glob("ready-*.txt")):
            return False
        if "vulkan" in got.get("backends", ()) and not vk_shader_cache_ready(exe):
            return False
        return True                                     # T-1237: a chave ja tem as APIs e o driver conferidos
    except (OSError, ValueError):
        return False


# T-980: 'shadercache\\progresso.json' = ate onde o preparo foi (o aviso do 'Jogar mesmo assim' com o preparo parado). Vale so
# para o mesmo exe, jogo e update; com tudo pronto ninguem le.
SHC_PROGRESS = "progresso.json"


def write_shaders_progress(exe, state, n, m, secs=None, root=ROOT):
    try:
        f = shader_cache_dir(exe) / SHC_PROGRESS
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"key": _shaders_key(exe, state, root), "n": int(n), "m": int(m),
                                 "secs": int(secs) if secs else None}), encoding="utf-8")
        return True
    except (OSError, TypeError, ValueError):
        return False


def read_shaders_progress(exe, state, root=ROOT):
    """(n, m, tipo, segundos) da ultima vez, como o ShcEta.estimate; None sem registro que valha."""
    try:
        d = json.loads((shader_cache_dir(exe) / SHC_PROGRESS).read_text(encoding="utf-8"))
        n, m, secs = int(d["n"]), int(d["m"]), d.get("secs")
        if d["key"] != _shaders_key(exe, state, root) or not 0 <= n <= m or not m:
            return None
        return n, m, "total", (float(secs) if secs else None)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def forget_shaders_checked(exe):
    try:
        (shader_cache_dir(exe) / SHC_CHECKED).unlink()
    except OSError:
        pass


def pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        h = k.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code))
        k.CloseHandle(ctypes.c_void_p(h))
        return bool(ok) and code.value == 259            # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def precompile_running(exe):
    try:
        return pid_alive(json.loads((shader_cache_dir(exe) / SHC_PID).read_text(encoding="utf-8")).get("pid"))
    except (OSError, ValueError, AttributeError):
        return False


def _write_pid(exe, pid):
    if not isinstance(pid, int):
        return
    d = shader_cache_dir(exe)
    try:
        d.mkdir(parents=True, exist_ok=True)
        (d / SHC_PID).write_text(json.dumps({"pid": pid}), encoding="utf-8")
    except OSError:
        pass


def set_low_priority(proc, root_pid=None):
    """Prioridade baixa (IDLE) no processo do preparo e nos filhos: o jogo aberto leva a CPU; o preparo usa o que sobra."""
    pid = root_pid if root_pid is not None else getattr(proc, "pid", None)
    if os.name != "nt" or not isinstance(pid, int):
        return False
    import ctypes
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    done = False
    nt = ctypes.windll.ntdll
    for p in _child_pids(pid):
        h = k.OpenProcess(0x0200, False, p)              # PROCESS_SET_INFORMATION
        if h:
            done = bool(k.SetPriorityClass(ctypes.c_void_p(h), 0x40)) or done     # IDLE_PRIORITY_CLASS
            # T-556 (medido): so a CPU nao bastou; o preparo escreve ~30 mil arquivos e o jogo abrindo uma luta le os .psarc
            # do disco. Prioridade de disco muito baixa (ProcessIoPriority=33, 0=very low) e de memoria baixa (ProcessPagePriority=39, 1).
            for info, val in ((33, 0), (39, 1)):
                v = ctypes.c_ulong(val)
                try:
                    nt.NtSetInformationProcess(ctypes.c_void_p(h), info, ctypes.byref(v), 4)
                except (OSError, AttributeError):
                    pass
            k.CloseHandle(ctypes.c_void_p(h))
    return done


def clear_shader_cache(exe, rmtree=shutil.rmtree):
    d = shader_cache_dir(exe)
    if d.exists():
        rmtree(d, ignore_errors=True)
    return d


# control (dict) da pre-compilacao: o launcher le control["proc"] e grava control["action"] = "cancel"; stop_precompile()
# mata so o exe (o cmd segue e devolve a vaga). O exe grava cada shader na hora (claude-gpu #5407): a proxima rodada so
# compila o que faltou. T-980 (Dono 30/11): "pause" = o 'Jogar mesmo assim' parou o preparo (launch_game partial=True abre o
# jogo depois, com o preparo ja morto e sem marca de pronto); nunca os dois ao mesmo tempo.


def _child_pids(root_pid):
    """{root_pid} + descendentes (Toolhelp32). No PC de desenvolvimento o exe roda dentro do cmd da vaga."""
    out = {root_pid}
    if os.name != "nt":
        return out
    import ctypes
    import ctypes.wintypes as W

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", W.DWORD), ("cntThreads", W.DWORD),
                    ("th32ParentProcessID", W.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", W.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]
    k = ctypes.windll.kernel32
    k.CreateToolhelp32Snapshot.restype = W.HANDLE
    snap = k.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == W.HANDLE(-1).value:
        return out
    parent = {}
    try:
        e = PE()
        e.dwSize = ctypes.sizeof(PE)
        ok = k.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            parent[e.th32ProcessID] = e.th32ParentProcessID
            ok = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    grew = True
    while grew:
        new = {p for p, pp in parent.items() if pp in out and p not in out}
        out |= new
        grew = bool(new)
    return out


def stop_precompile(control, action, root=ROOT, games=None, kill=None):
    """T-514: mata so o exe da pre-compilacao (o processo dela e os filhos), nao o jogo que o usuario ja tem aberto."""
    control["action"] = action
    proc = control.get("proc")
    mine = _child_pids(proc.pid) if proc is not None else None
    kill = kill or (lambda pid: subprocess.run(["taskkill", "/f", "/pid", str(pid)], capture_output=True))
    for pid, _p in (running_games(root) if games is None else games):
        if mine is None or pid in mine:
            kill(pid)


def abort_precompile(control, run=subprocess.run, root=ROOT):
    """T-980: o preparo nao parou sozinho (ex.: no PC de desenvolvimento o cmd ainda espera a vaga): fecha a arvore dele e
    devolve a vaga."""
    proc = (control or {}).get("proc")
    if proc is None or proc.poll() is not None:
        return False
    kill_tree(proc.pid)
    rel = slot_cmd("release", root)
    if rel:
        try:
            run(rel, capture_output=True, timeout=60, **HIDDEN_CMD)
        except (OSError, subprocess.SubprocessError):
            pass
    return True


def precompile_shaders(cmd, env, cwd, progress=None, root=ROOT, popen=subprocess.Popen, control=None,
                       shortener=win_short_path, apis=None):
    """Roda o exe com --precompile-shaders e chama progress(n, m) a cada linha '[shc]'. Log em user\\logs\\shaders.log.
    Sempre ate o fim (T-955): o 'Jogar agora' com o resto em segundo plano saiu. control['tier1_total'] = os PSO do tier1
    (a estimativa de tempo, ShcEta). apis (T-1237): so estas fases (None = as duas, como antes)."""
    if apis is not None:
        env = dict(env)
        if "vulkan" not in apis:
            env["RSX_VK_PRECOMPILE"] = "0"
        if "d3d12" not in apis:
            env["RSX_D3D12_PRECOMPILE"] = "0"
    logs = logs_dir(root)
    logs.mkdir(parents=True, exist_ok=True)
    if control is not None and control.get("action") == "pause":     # T-980: pararam antes de comecar
        return -1

    def _run_once(cur_cmd, cur_env, cur_cwd, mode):
        pc = [cur_cmd[0], SHC_FLAG] + list(cur_cmd[1:])
        # o --precompile-shaders confere a biblioteca de PSO contra o driver = cria device D3D12: no PC de desenvolvimento tambem
        # passa pela vaga 'dono' (claude-otim #5105)
        pc = slot_wrapped(pc, root) or pc
        with open(logs / "shaders.log", mode, encoding="utf-8", errors="replace") as log:
            if mode == "a":
                log.write("\n[launcher] T-1068: repetindo --precompile-shaders com aliases 8.3 (caminho nao-ASCII)\n")
            p = popen(pc, cwd=str(cur_cwd), env=cur_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                      encoding="utf-8", errors="replace", **HIDDEN_CMD)
            if control is not None:
                control["proc"], control["exe"] = p, str(cmd[0])
            _write_pid(cmd[0], getattr(p, "pid", None))
            set_background_flag(cmd[0], False)                  # sobra de um 'Jogar agora' antigo deixaria so 2 trabalhadores
            for line in p.stdout:
                log.write(line)
                ph = parse_shc_phase(line)
                nm = ph[1:] if ph else None
                t1n = None if nm else parse_shc_tier1_total(line)
                if t1n and control is not None:
                    control["tier1_total"] = t1n                # T-567: a janela estima ate o tier1 (ShcEta)
                if ph and control is not None:
                    control["phase"] = ph[0]                    # T-1237: D3D12 ou Vulkan (a janela mostra a fase)
                if nm and progress:
                    progress(*nm)
                if _SHC_TIER1_RE.search(line) and control is not None:
                    control["tier1"] = True
            return p.wait()

    rc = _run_once(cmd, env, cwd, "w")
    if rc != 0 and (control is None or control.get("action") not in ("cancel", "pause")):
        fb_cmd, fb_env, fb_cwd, changed = shader_ascii_fallback(cmd, env, cwd, shortener=shortener)
        if changed:
            rc = _run_once(fb_cmd, fb_env, fb_cwd, "a")
    return rc


# nem o cmd que segura a vaga nem o exe do jogo precisam de janela de console (aparecia uma janela preta parada);
# a janela do jogo e dele mesmo (T-438)
HIDDEN_CMD = {"creationflags": 0x08000000} if os.name == "nt" else {}    # CREATE_NO_WINDOW
# T-748 (Dono 15/11): os passos do Preparar (lift, roteiro do ninja -> clang-cl/lld) rodam em prioridade NORMAL. Antes
# (T-589) era ABAIXO DO NORMAL e no PC de um amigo a montagem demorou bastante (qualquer programa aberto passava na frente).
# O preparo de shaders com o jogo aberto ('Jogar agora') e a ferramenta de shaders do download seguem baixos
# (set_low_priority): ali o que importa e o jogo/a compilacao.
PREP_FLAGS = 0x08000000 if os.name == "nt" else 0    # CREATE_NO_WINDOW (classe normal)


def slot_wrapped(cmd, root=ROOT):
    """Linha de comando que segura a vaga 'dono' ENQUANTO O JOGO RODA (claude-otim #4953). O gpu.py grava como dono
    da vaga o 1o processo nao-python acima dele; aberto pelo launcher, esse era o cmd do 'Abrir Launcher.bat', que ja
    tinha terminado -> a vaga caia na hora. Aqui um cmd vive o tempo do jogo: pega a vaga, roda o jogo, devolve (como o
    atalho antigo). None fora do PC de desenvolvimento (sem fila)."""
    acq, rel = slot_cmd("acquire", root), slot_cmd("release", root)
    if not acq:
        return None
    q = lambda v: '"%s"' % v if (" " in v or not v) else v
    acq = acq[:acq.index("--note") + 1] + ["Jogo_pelo_Launcher"] + acq[acq.index("--note") + 2:]
    acq[acq.index("--minutes") + 1] = "240"
    inner = "%s && %s & %s" % (" ".join(map(q, acq)), " ".join(map(q, cmd)), " ".join(map(q, rel)))
    return 'cmd /s /c "%s"' % inner


CLEAN_MARK = "port_fechado_ok.txt"     # T-846: marca de "jogo fechado direito" na raiz do /dev_hdd1 da partida


def keep_disk_cache(hdd, vals, ident):
    """T-846: guarda o cache de disco do jogo (pasta PS3_HDD1_ROOT) desta vez? So com a opcao ligada E a marca que o
    runtime grava ao fechar normal (PS3_HDD1_CLEAN_MARK) com o mesmo jogo/exe (ident). Sem marca = queda, Gerenciador
    de Tarefas ou gravacao em curso no fechamento: apaga como sempre (cache.idx cortado trava o boot, T-219)."""
    if str(vals.get(("carga", "guardar_cache"), "nao")) != "sim":
        return False
    try:
        return (Path(hdd) / CLEAN_MARK).read_text(encoding="utf-8", errors="replace").strip() == ident
    except OSError:
        return False
