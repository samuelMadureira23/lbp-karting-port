"""T-1001: how long BUILD AGAIN takes: dirty ninja objects, build seconds, on-screen and after-update estimates.

Part of the launcher core that runs INSIDE the port's prep module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from prep.py, and test patches on prep.X keep working. Do not import this file."""

_EST_CACHE = {}
EST_TTL = 120


def obj_kind(text):
    """'ppu' | 'spu' | 'outros' pelo nome do objeto na linha do ninja."""
    low = str(text).replace("\\", "/").lower()
    if "ppu_recomp_" in low:
        return "ppu"
    if any(d in low for d in SPU_OBJ_DIRS):
        return "spu"
    return "outros"


def find_ninja(env=None):
    env = env or os.environ
    portable = core.proton_tools.ninja_path(env)
    if portable and portable.is_file():
        return str(portable)
    w = shutil.which("ninja")
    if w:
        return w
    p = Path(env.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "ninja.exe"
    return str(p) if env.get("LOCALAPPDATA") and p.is_file() else None


def ninja_dirty(build_dir, ninja=None, run=None):
    """{'ppu', 'spu', 'outros'}: objetos que o ninja recompilaria agora (ninja -n, nada roda). None sem ninja/build.ninja
    ou se o ninja falhar.
    T-735 (medida do coordenador, 14/11): no build do CMake o 'build.ninja' tem a aresta que o refaz (RERUN_CMAKE) presa ao
    VerifyGlobs, que esta SEMPRE sujo; o 'ninja -n' para nessas 2 linhas ("Re-checking globbed directories", "Re-running
    CMake") e nunca mostra as compilacoes (contava 0 com 3 fontes mudados). Por isso le uma COPIA do manifesto com outro
    nome (-f): sem aresta que gere esse arquivo, o ninja nao tenta refazer o manifesto e simula o 'all' de verdade. Os
    'include' do manifesto sao relativos a pasta do -C e o .ninja_log/.ninja_deps sao os do build (o dry run nao grava)."""
    build_dir = Path(build_dir)
    if not (build_dir / "build.ninja").is_file():
        return None
    exe = ninja or find_ninja()
    if not exe:
        return None
    run = run or subprocess.run
    import tempfile
    try:
        with tempfile.TemporaryDirectory(prefix="t735_seco_") as tmp:
            copia = Path(tmp) / "seco.ninja"
            shutil.copyfile(build_dir / "build.ninja", copia)
            r = run([exe, "-n", "-C", str(build_dir), "-f", str(copia)], capture_output=True, text=True, errors="replace",
                    timeout=60, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    out = {"ppu": 0, "spu": 0, "outros": 0}
    for line in (r.stdout or "").splitlines():
        m = NINJA_LINE.match(line)
        if m and m.group(3).startswith("Building"):
            out[obj_kind(m.group(3))] += 1
    return out


def build_seconds(dirty, full=None):
    """Segundos de compilar pela contagem de objetos sujos (ver CPU_OBJ)."""
    full = full or STEP_SECONDS[BUILD_STEP]
    cpu = sum(CPU_OBJ[k] * dirty.get(k, 0) for k in CPU_OBJ)
    whole = sum(CPU_OBJ[k] * OBJ_TOTAL[k] for k in CPU_OBJ)
    return int(min(full, max(BUILD_MIN, full * cpu / whole + BUILD_MIN)))


_EST_RODANDO = set()


def estimar_na_tela(root, versoes, state):
    """O que o plan() usa: a conta inteira (hash das entradas dos lifts + ninja -n, 1-4 s) roda numa thread e fica no
    cache; enquanto isso, uma conta rapida sem ler nada (lifts: todos se nao ha carimbo ou se o jogo mudou)."""
    st = state or {}
    tipo = st.get("montagem_tipo") or ""
    key = (str(Path(root)), tuple(versoes), tipo)
    hit = _EST_CACHE.get(key)
    if hit and time.time() - hit[0] < EST_TTL:
        return hit[1]
    if key not in _EST_RODANDO:
        _EST_RODANDO.add(key)

        def job():
            try:
                estimar_atualizacao(root, versoes, st)
            except Exception:
                pass
            finally:
                _EST_RODANDO.discard(key)
        threading.Thread(target=job, daemon=True, name="estimar-montagem").start()
    steps = core.pipeline_steps(versions=tuple(versoes))
    gerar = [s["id"] for s in steps if not s["id"].startswith("build")]
    sem_carimbo = not (Path(root) / "work" / "lift_estado.json").is_file()
    plano = {sid: ("?" if (sem_carimbo or tipo == "jogo") else None) for sid in gerar}
    return dict(estimar_atualizacao(root, versoes, st, dirty={"ppu": 0, "spu": 0, "outros": OBJ_TOTAL["outros"]},
                                    lifts_plano=plano, cache=False), contado=False)


def estimar_atualizacao(root, versoes, state, dirty=None, lifts_plano=None, now=None, cache=True):
    """Montar DE NOVO depois de um update: {'segundos', 'caso' ('rapido'|'longo'), 'lifts' (os que refazem), 'sujos'}.
    caso 'longo' = o codigo do jogo muda (updater.rebuild_kind 'jogo', ou objetos PPU sujos): recompila o jogo inteiro."""
    root = Path(root)
    st = state or {}
    tipo = st.get("montagem_tipo") or ""
    key = (str(root), tuple(versoes), tipo)
    now = time.time() if now is None else now
    if cache and dirty is None and lifts_plano is None and key in _EST_CACHE and now - _EST_CACHE[key][0] < EST_TTL:
        return _EST_CACHE[key][1]
    steps = core.pipeline_steps(versions=tuple(versoes))
    if lifts_plano is None:
        try:
            import lift_estavel
            lifts_plano = lift_estavel.Lifts(root, steps, pipeline=core.load_json(core.PIPELINE_FILE)).plano()
        except Exception:                               # na duvida, todos os lifts
            lifts_plano = {s["id"]: "?" for s in steps if not s["id"].startswith("build")}
    lifts = [sid for sid, mot in lifts_plano.items() if mot]
    lift_secs = sum(STEP_SECONDS.get(sid, 5) for sid in lifts)
    build_id = next((s["id"] for s in steps if s["id"].startswith("build")), BUILD_STEP)
    full = STEP_SECONDS.get(build_id, STEP_SECONDS[BUILD_STEP])
    if dirty is None:
        dirty = ninja_dirty(root / BUILD_DIRS.get(build_id, BUILD_DIR_OTHER))
    sujos = dict(dirty) if dirty else None
    if tipo == "jogo":
        sujos = dict(sujos or {"outros": OBJ_TOTAL["outros"]}, ppu=OBJ_TOTAL["ppu"], spu=OBJ_TOTAL["spu"])
    elif sujos is None:                                 # sem ninja: so o port (o caso comum de um update de correcao)
        sujos = {"ppu": 0, "spu": 0, "outros": OBJ_TOTAL["outros"]}
    build = build_seconds(sujos, full)
    res = dict(segundos=lift_secs + build, caso="longo" if (tipo == "jogo" or sujos.get("ppu")) else "rapido",
               lifts=lifts, sujos=sujos, contado=dirty is not None)
    if cache:
        _EST_CACHE[key] = (now, res)
    return res
