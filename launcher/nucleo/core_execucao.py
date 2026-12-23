"""T-1001: running games, saves/logs folders, slot command; shader cache folders, markers and identity.

Part of the launcher core that runs INSIDE the port's core module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from core.py, and test patches on core.X keep working. Do not import this file."""

def close_games(games, wait_s=15, sleep=None):
    """Encerra os jogos [(pid, caminho)] e espera sumirem (o cmd da vaga devolve a vaga sozinho). True se sumiram."""
    import time
    sleep = sleep or time.sleep
    for pid, _p in games:
        subprocess.run(["taskkill", "/f", "/pid", str(pid)], capture_output=True)
    for _ in range(int(wait_s * 4)):
        alive = {g[0] for g in running_games()}
        if not any(pid in alive for pid, _p in games):
            return True
        sleep(0.25)
    return False


def saves_dir(root=ROOT):
    return Path(root) / "user" / "saves"


def logs_dir(root=ROOT):
    return Path(root) / "user" / "logs"


def last_log(root=ROOT):
    return logs_dir(root) / "last_run.log"


def slot_cmd(action, root=ROOT):
    """No PC de desenvolvimento (onde existe a fila de vagas dos agentes), o jogo pelo launcher pega a vaga 'dono' como o
    'Jogar port all star.bat' (prioridade dele, nunca 3 jogos ao mesmo tempo). No PC do amigo nao ha fila: None."""
    gpu = Path(root) / "scripts" / "gpu.py"
    py = Path(root) / ".venv" / "Scripts" / "python.exe"
    if not (gpu.is_file() and py.is_file()):
        return None
    if action == "acquire":
        return [str(py), str(gpu), "acquire", "dono", "--note", "Jogo pelo Launcher", "--minutes", "60", "--wait-min", "30"]
    return [str(py), str(gpu), "release", "dono"]


# ---------------------------------------------------------------- cache de shaders (T-266; interface do claude-gpu #4660)
# <pasta do exe>\shadercache\: shaderlist.bin (programas vistos neste PC), *.dxbc, pipelines.bin. Pronto = existe
# 'ready-<SHA do exe>.txt'. Pre-compilar: 'MyGameRecomp.exe --precompile-shaders <ELF>', stdout com
# '[shc] precompile N/M' a cada passo e '[shc] precompile done M/M (X s)' no fim, codigo 0. So exes que tem a opcao
# (o nome aparece no exe) pre-compilam; nos outros o JOGAR segue como antes.
SHC_FLAG = "--precompile-shaders"
SHC_SOURCE_FLAG = "--shader-source-id"
SHC_VK_FLAG = "RSX_VK_PRECOMPILE"       # T-1223: presente no exe que pre-compila tambem o cache Vulkan (SPIR-V + vkpc)
_SHC_RE = re.compile(r"\[shc\] precompile (?:done )?(\d+)/(\d+)")
# T-1237: a fase do Vulkan (depois da do D3D12) tem contagem propria: '[shc] vk spirv N/M' e '[shc] vk pipelines N/M'.
# A janela mostra a fase ("Fase 2 de 2: Vulkan (pipelines)") e reinicia a estimativa quando ela muda.
_SHC_VK_RE = re.compile(r"\[shc\] vk (spirv|pipelines) (\d+)/(\d+)")
SHC_PHASES = {"d3d12": "Fase 1 de 2: DirectX 12", "vulkan_spirv": "Fase 2 de 2: Vulkan (shaders)",
              "vulkan_pipelines": "Fase 2 de 2: Vulkan (pipelines)"}


# T-1237 (#14167): o Preparar prepara a API escolhida (e as duas com 'Preparar os graficos das duas APIs'). Cada API tem a
# sua marca 'api-<api>.json' (identidade do jogo/exe + driver da placa): trocar de API nao apaga a outra, e uma API ainda
# nao preparada (ou preparada com outro driver ou outro exe) e preparada sozinha antes do jogo abrir, uma vez.
SHC_D3D12_FLAG = "RSX_D3D12_PRECOMPILE"   # exe que pula a fase D3D12 com RSX_D3D12_PRECOMPILE=0
SHC_BOTH_KEY = ("video", "preparar_duas")
SHC_APIS = ("d3d12", "vulkan")
SHC_ONE_PHASE = {"d3d12": "Preparando para DirectX 12", "vulkan": "Preparando para Vulkan",
                 "vulkan_spirv": "Preparando para Vulkan (shaders)", "vulkan_pipelines": "Preparando para Vulkan (pipelines)"}


def shc_phase_label(phase, apis):
    """Texto da fase na janela (chave do i18n): com as 2 APIs 'Fase 2 de 2: Vulkan (pipelines)', com uma so
    'Preparando para Vulkan (pipelines)'. phase None (antes da 1a linha) = o nome da 1a API."""
    apis = list(apis or ())
    if len(apis) >= 2:
        return SHC_PHASES.get(phase or "d3d12", "")
    if phase is None:
        phase = apis[0] if apis else None
    return SHC_ONE_PHASE.get(phase, "")


def gpu_driver_id():
    """Placas de video e versao do driver (registro do Windows); muda quando o driver muda. '' fora do Windows."""
    try:
        import diag
        return ";".join(sorted("%s=%s" % (d, v) for d, v, _dt in diag.gpus()))
    except Exception:
        return ""


def prep_apis(exe, vals=None, reader=None):
    """As APIs que o Preparar/JOGAR deixam prontas para este exe: a escolhida no launcher (+ a outra com 'preparar as
    duas'). Exe sem o cache Vulkan = so D3D12; exe que nao pula a fase D3D12 = ela roda sempre (conta como preparada)."""
    if vals is None:
        try:
            vals = load_settings()
        except Exception:
            vals = {}
    chosen = vals.get(BACKEND_KEY) if vals.get(BACKEND_KEY) in SHC_APIS else "d3d12"
    apis = set(SHC_APIS) if str(vals.get(SHC_BOTH_KEY, "nao")) == "sim" else {chosen}
    try:
        has_vk = supports_vk_precompile(exe, reader) and os.environ.get("RSX_VK_PRECOMPILE") != "0"
        skip_d3d = SHC_D3D12_FLAG in exe_reads(exe, {SHC_D3D12_FLAG}, reader=reader)
    except Exception:
        has_vk, skip_d3d = False, False
    if not has_vk:
        apis.discard("vulkan")
    if not skip_d3d or not apis:
        apis.add("d3d12")
    return [a for a in SHC_APIS if a in apis]


def api_marker(exe, api):
    return shader_cache_dir(exe) / f"api-{api}.json"


def _api_value(identity, exe_hash):
    return {"id": identity if identity else {"exe": exe_hash}, "driver": gpu_driver_id()}


def write_api_ready(exe, apis, identity, exe_hash):
    for a in apis:
        try:
            api_marker(exe, a).write_text(json.dumps(_api_value(identity, exe_hash), ensure_ascii=False, sort_keys=True),
                                          encoding="utf-8")
        except OSError:
            pass


def api_ready(exe, api, identity, exe_hash):
    if api == "vulkan" and not vk_shader_cache_ready(exe):
        return False
    return _marker_matches(api_marker(exe, api), _api_value(identity, exe_hash))


def apis_missing(exe, apis, identity, hasher=None):
    """As APIs de 'apis' sem marca valida. Cache preparado antes da T-1237 (ready valido e nenhuma api-*.json) = as duas
    fases ja rodaram: vira marca das APIs que o cache tem, sem preparar de novo."""
    hasher = hasher or sha256_file
    exe_hash = None if identity else hasher(exe)
    d = shader_cache_dir(exe)
    try:
        legacy = not any(d.glob("api-*.json"))
    except OSError:
        legacy = False
    if legacy:
        write_api_ready(exe, [a for a in SHC_APIS if a != "vulkan" or vk_shader_cache_ready(exe)], identity, exe_hash)
    return [a for a in apis if not api_ready(exe, a, identity, exe_hash)]


def parse_shc_phase(line):
    """'[shc] precompile 12/80' -> ('d3d12', 12, 80); '[shc] vk pipelines 5/9' -> ('vulkan_pipelines', 5, 9); senao None."""
    m = _SHC_RE.search(line)
    if m:
        return "d3d12", int(m.group(1)), int(m.group(2))
    m = _SHC_VK_RE.search(line)
    if m:
        return "vulkan_" + m.group(1), int(m.group(2)), int(m.group(3))
    return None


def shader_cache_dir(exe):
    return Path(exe).parent / "shadercache"


def supports_vk_precompile(exe, reader=None):
    return SHC_VK_FLAG in exe_reads(exe, {SHC_VK_FLAG}, reader=reader)


def vk_shader_cache_ready(exe):
    """T-1223: confere que o cache SPIR-V do Vulkan existe em shadercache\\spirv\\ (opt-out: RSX_VK_PRECOMPILE=0)."""
    if os.environ.get("RSX_VK_PRECOMPILE") == "0":
        return True
    spv = shader_cache_dir(exe) / "spirv"
    try:
        return spv.is_dir() and any(spv.glob("*.spv"))
    except OSError:
        return False


def _identity_core(identity):
    return {k: v for k, v in identity.items() if k != "translator"}


def _marker_matches(marker, expected):
    try:
        return json.loads(marker.read_text(encoding="utf-8")) == expected
    except (OSError, ValueError):
        return False


def shader_ready_marker(exe, exe_hash, identity=None):
    """Marker name (T-557). With the translator id of the exe ('translator' in the source identity) = ready-<id>.txt:
    any exe whose translator makes the same HLSL/PSO names finds the cache ready. Without it = ready-<SHA do exe>.txt."""
    tid = (identity or {}).get("translator")
    return shader_cache_dir(exe) / (f"ready-{tid}.txt" if tid else f"ready-{exe_hash}.txt")


def shader_cache_ready(exe, hasher=sha256_file, identity=None, apis=None):
    """apis (T-1237): as APIs que precisam estar prontas (None = prep_apis do exe com as opcoes salvas)."""
    if not _ready_marker_ok(exe, hasher, identity):
        return False
    apis = prep_apis(exe) if apis is None else apis
    return not apis_missing(exe, apis, identity, hasher)


def _ready_marker_ok(exe, hasher, identity):
    if identity is None:
        return (shader_cache_dir(exe) / f"ready-{hasher(exe)}.txt").is_file()  # compatibility with exes predating the CFX reader
    marker = shader_ready_marker(exe, None, identity)
    if identity.get("translator"):
        if _marker_matches(marker, identity):
            return True
        # Older marker of THIS exe (ready-<SHA>, identity without 'translator'): this exe prepared the cache, so the
        # translator is the one reported now. Counts as ready and becomes the new marker. Other exes' old markers
        # say nothing about their translator: not ready, runs once.
        legacy = shader_cache_dir(exe) / f"ready-{hasher(exe)}.txt"
        if _marker_matches(legacy, _identity_core(identity)):
            try:
                marker.write_text(json.dumps(identity, ensure_ascii=False, sort_keys=True), encoding="utf-8")
            except OSError:
                pass
            return True
        return False
    return _marker_matches(shader_cache_dir(exe) / f"ready-{hasher(exe)}.txt", identity)   # exe without translator id: as before


_SHADER_PATH_ENV_KEYS = (
    "PS3_VFS_ROOT",
    "PORT_UPDATE_DIR",
    "RSX_SHADER_CACHE_DIR",
    "PORT_SETTINGS_INI",
    "PS3_HDD1_ROOT",
    "PS3_HDD1_CLEAN_MARK",
)


def win_short_path(value, _get_short=None):
    """T-1068: alias 8.3 do Windows SO quando o caminho tem caracteres nao-ASCII (plano B para exes antigos ou
    caminhos fora da codepage ANSI). Devolve o proprio caminho fora do Windows, se ja for ASCII, ou sem 8.3."""
    text = str(value)
    if not text or text.isascii():
        return text
    if _get_short is None:
        if os.name != "nt":
            return text
        import ctypes

        def _get_short(path_str):
            buf = ctypes.create_unicode_buffer(32768)
            n = ctypes.windll.kernel32.GetShortPathNameW(path_str, buf, len(buf))
            return buf.value if 0 < n < len(buf) else None

    short = _get_short(text)
    if short:
        return short
    p = Path(text)
    if p.parent != p:
        parent_short = win_short_path(str(p.parent), _get_short=_get_short)
        if parent_short != str(p.parent):
            return str(Path(parent_short) / p.name)
    return text


def shader_ascii_fallback(cmd, env, cwd, shortener=win_short_path):
    """T-1068: devolve (cmd2, env2, cwd2, changed) trocando caminhos nao-ASCII por aliases 8.3 apenas quando
    algum argumento/env/cwd realmente muda."""
    new_cmd = [str(a) if (i > 0 and str(a).startswith("--")) else shortener(str(a)) for i, a in enumerate(cmd)]
    new_cwd = shortener(str(cwd))
    new_env = dict(env) if env is not None else None
    changed = (new_cmd != [str(a) for a in cmd]) or (new_cwd != str(cwd))
    if new_env is not None:
        for key in _SHADER_PATH_ENV_KEYS:
            val = new_env.get(key)
            if val and not str(val).isascii():
                sval = shortener(str(val))
                if sval != str(val):
                    new_env[key] = sval
                    changed = True
    return new_cmd, new_env, new_cwd, changed


def _parse_shader_identity(result):
    prefix = "[shc] source identity: "
    for line in (result.stdout or "").splitlines() if result.returncode == 0 else ():
        if line.startswith(prefix):
            identity = json.loads(line[len(prefix):])
            if (identity.get("schema") == 1 and identity.get("table") and identity.get("elf_sha256")
                    and identity.get("sources") and "game_version" in identity):
                return identity
    return None
