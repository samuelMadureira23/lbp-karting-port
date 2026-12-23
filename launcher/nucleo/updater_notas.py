"""T-1001: what an update changes (rebuild kind), release notes, latest-release check and the details text.

Part of the launcher core that runs INSIDE the port's updater module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from updater.py, and test patches on updater.X keep working. Do not import this file."""

def rebuild_kind(written):
    """'jogo' | 'port' | '' (nada a montar) para a lista de arquivos escritos pelo update."""
    kind = ""
    for w in written:
        w = str(w).replace("\\", "/")
        name = w.rsplit("/", 1)[-1]
        if w in JOGO_ARQS or w.startswith(JOGO_PREFIXOS):
            return "jogo"
        if w in SEM_MONTAR or w.startswith("kit/python/") or (w.startswith("kit/") and name.startswith("test_")):
            continue
        if w.startswith(("src/", "kit/")) or w in PORT_EXTRA:
            kind = "port"
    return kind


def worst_kind(a, b):
    """O caso mais longo de dois updates seguidos ('jogo' > 'port' > '')."""
    order = {"": 0, "port": 1, "jogo": 2}
    a, b = a or "", b or ""
    a = a if a in order else "port"
    b = b if b in order else "port"
    return a if order[a] >= order[b] else b


def needs_rebuild(written):
    """O fonte do port ou o kit mudou: o executavel precisa ser montado de novo (aba Preparar). T-735: devolve o caso
    ('port' ou 'jogo', verdadeiro) ou '' (falso), ver rebuild_kind."""
    return rebuild_kind(written)


def notes_summary(body, lang="en", max_lines=6, max_chars=150):
    """Resumo curto das novidades a partir do corpo da release. O corpo tem o ingles primeiro e o portugues depois de
    uma linha '---'; pega a parte do idioma e as primeiras linhas de lista ('- ...'), sem markdown."""
    parts = [p.strip() for p in re.split(r"\n-{3,}\s*\n", str(body or "").replace("\r\n", "\n")) if p.strip()]
    if not parts:
        return ""
    text = parts[-1] if lang == "pt" and len(parts) > 1 else parts[0]
    items, open_item = [], False
    for raw in text.splitlines():
        ln = raw.strip()
        if ln.startswith(("- ", "* ")):
            items.append(ln[2:].strip())
            open_item = True
        elif open_item and ln and raw[:1].isspace():      # item quebrado em varias linhas no markdown
            items[-1] += " " + ln
        else:
            open_item = False
    if not items:
        items = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    out = []
    for it in items[:max_lines]:
        it = re.sub(r"[*_`]", "", it)
        if len(it) > max_chars:                            # corta no fim de uma frase; senao, com reticencias
            cut = it.rfind(". ", 0, max_chars)
            it = it[:cut + 1] if cut >= 20 else it[:max_chars - 1].rstrip() + "…"
        out.append("• " + it)
    return "\n".join(out)


def check_latest(root=core.ROOT, opener=urlopen, ini=None, timeout=15, lang="en"):
    """So OLHA a ultima release (nao baixa nada), para o aviso ao abrir e o botao do menu.
    Devolve {'tag', 'current', 'newer', 'notes'} ou None quando nao da para saber: pasta de desenvolvimento (git),
    servidor de rede local configurado, sem internet, limite da API do GitHub, resposta estranha. O motivo fica em
    last_error (frase, detalhe) para o launcher mostrar (T-511)."""
    global last_error
    if (Path(root) / ".git").exists() or lan_server(root, ini):
        return None
    try:
        chan = channel(root, ini)
        rel = latest_release(api_base(root, ini), repository(root, ini), opener=opener, timeout=timeout, chan=chan)
        new = parse_version(rel.get("tag_name", ""))
        cur = parse_version(installed_version(_release_path(root)))
    except (OSError, ValueError) as e:
        last_error = (explain(e), f"{type(e).__name__}: {e}")
        file_log(root, "consulta falhou: " + last_error[1])
        return None
    last_error = None
    return {"tag": "v" + ver_str(new), "current": "v" + ver_str(cur), "newer": is_newer(new, cur, chan), "channel": chan,
            "notes": notes_summary(rel.get("body"), lang)}


def wait_for_game(root, log, running=None, minutes=10, poll=2.0, sleep=None, clock=None):
    '''T-532: o jogo aberto trava a troca dos arquivos. Em vez de recusar, avisa e espera ele fechar (ate 'minutes').'''
    running = running or (lambda: core.running_games(root))
    sleep, clock = sleep or time.sleep, clock or time.monotonic
    t0, warned = clock(), False
    while running():
        if not warned:
            log(_t("O jogo está aberto: feche-o para terminar a atualização (espero até {m} min).").format(m=minutes))
            warned = True
        if clock() - t0 > minutes * 60:
            raise CheckError(M_GAME_OPEN, f"o jogo continuou aberto por {minutes} min")
        sleep(poll)


def free_space_ok(root, size):
    '''Espaco para o zip + a copia extraida + o backup da troca (3x o zip, no minimo 100 MB).'''
    need = max(3 * int(size or 0), 100 << 20)
    free = shutil.disk_usage(Path(root)).free
    if free < need:
        raise CheckError(M_NO_SPACE, f"livre {free >> 20} MB, preciso de ~{need >> 20} MB")


class _Retry:
    '''on_retry do download: escreve as linhas no log (e na tela).'''

    def __init__(self, log):
        self.log = log

    def __call__(self, n, m, wait, e):
        self.log(_t("Conexão falhou ({erro}). Nova tentativa {n} de {m} em {s} s...").format(
            erro=f"{type(e).__name__}: {e}"[:120], n=n, m=m, s=wait))

    def resumed(self, got):
        self.log(_t("Continuando o download de onde parou ({mb:.1f} MB já baixados)...").format(mb=got / 1048576))

    def restarted(self):
        self.log(_t("O servidor ignorou o pedido de continuar; baixando de novo do começo."))


def run_github(root=core.ROOT, log=print, progress=None, opener=urlopen, ini=None, game_running=None, sleep=None,
               game_wait_min=10, retries=3):
    '''Procura a ultima release no GitHub e aplica se for mais nova. Devolve (aplicados, mensagem, precisa_recompilar).
    Qualquer falha sai como CheckError (frase traduzivel + detalhe tecnico) e fica em user\\logs\\atualizador.log;
    o kit nunca fica pela metade (apply_zip e atomico).'''
    root = Path(root)
    log = _tee(root, log)
    api, repo = api_base(root, ini), repository(root, ini)
    log(_t("Procurando atualizações em github.com/{repo} ...").format(repo=repo))
    tmpdir = root / "user" / "atualizacao_tmp"
    keep = False
    try:
        try:
            chan = channel(root, ini)
            rel = latest_release(api, repo, opener=opener, chan=chan)
            new = parse_version(rel.get("tag_name", ""))
            cur = parse_version(installed_version(_release_path(root)))
            if not is_newer(new, cur, chan):
                log(f"versao instalada v{ver_str(cur)}; a mais nova e v{ver_str(new)} (canal {chan}): nada a fazer")
                return [], "Você está na versão mais recente.", False
            zasset, sasset = pick_assets(rel, api, repo)
            sigasset = pick_sig(rel, api, repo)
            name = zasset["name"]
            size = int(zasset.get("size") or 0)
            free_space_ok(root, size)
            sums_path, zpath = tmpdir / SUMS_NAME, tmpdir / name
            retry = _Retry(log)
            try:
                download(sasset["browser_download_url"], sums_path, opener=opener, timeout=DOWNLOAD_TIMEOUT, retries=retries, sleep=sleep, on_retry=retry)
                sig_text = None
                if sigasset and assinatura.CHAVES_PUBLICAS:
                    sig_path = tmpdir / assinatura.SIG_NAME
                    download(sigasset["browser_download_url"], sig_path, opener=opener, timeout=DOWNLOAD_TIMEOUT, retries=retries, sleep=sleep, on_retry=retry)
                    sig_text = sig_path.read_text(encoding="utf-8", errors="replace")
                check_sig(str(rel.get("tag_name", "")), sums_path.read_bytes(), sig_text, log)
                sums = parse_sums(sums_path.read_text(encoding="utf-8", errors="replace"))
                if name not in sums:
                    raise ValueError(f"{SUMS_NAME} da release não tem o hash de {name}")
                log(_t("Baixando {nome} ...").format(nome=name))
                got = download(zasset["browser_download_url"], zpath, opener=opener, timeout=DOWNLOAD_TIMEOUT, retries=retries, sleep=sleep, on_retry=retry,
                               progress=(lambda g, t: progress(1, 1, g, t)) if progress else None,
                               expect_size=size or None)
            except (OSError, http.client.HTTPException) as e:
                keep = _retryable(e) and (tmpdir / (SUMS_NAME)).exists()      # a parte baixada fica para o proximo clique continuar
                raise
            if got != sums[name]:
                zpath.unlink(missing_ok=True)
                raise CheckError(M_SHA, f"{name}: veio {got[:16]}..., a lista diz {sums[name][:16]}...")
            wait_for_game(root, log, game_running, minutes=game_wait_min, sleep=sleep)
            log(_t("Aplicando {nome} ...").format(nome=name))
            try:
                files = apply_zip(zpath, root, kit=True)
            except ValueError as e:
                raise CheckError(M_BADPKG, str(e)) from e
        except CheckError as e:
            file_log(root, "ERRO: " + e.detail)
            raise
        except (OSError, ValueError, zipfile.BadZipFile, http.client.HTTPException) as e:
            err = fail(e, f"github.com/{repo}")
            file_log(root, "ERRO: " + err.detail)
            raise err from e
    finally:
        if not keep:
            shutil.rmtree(tmpdir, ignore_errors=True)
    tag = "v" + ver_str(new)
    mark_applied(tag, root)
    log(_t("  {n} arquivo(s).").format(n=len(files)))
    return [tag], "Pronto: {n} atualização(ões) aplicada(s).", needs_rebuild(files)


# ------------------------------------------------------------------ detalhes e teste de conexao (T-532)
def _mask(url):
    return re.sub(r"//[^/@\s]+@", "//***@", str(url))


def proxies():
    '''Proxy que o urllib vai usar: variaveis http(s)_proxy ou o do Windows (registro); {} = direto. Sem PAC/WPAD.'''
    try:
        return {k: _mask(v) for k, v in urllib.request.getproxies().items()}
    except Exception:
        return {}


def system_info(root=core.ROOT, ini=None):
    '''Linhas com o que ajuda a entender uma falha: versao, Python/OpenSSL, proxy, relogio, repositorio.'''
    import platform
    try:
        repo = repository(root, ini)
    except ValueError as e:
        repo = f"inválido ({e})"
    px = proxies()
    return [f"Launcher {installed_version(_release_path(root))} | Python {sys.version.split()[0]} | {ssl.OPENSSL_VERSION}",
            f"Windows: {platform.platform()}",
            f"Relógio do PC: {datetime.datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %z')}",
            f"Repositório: {repo} | API: {api_base(root, ini)}",
            "Proxy: " + (", ".join(f"{k}={v}" for k, v in sorted(px.items())) if px else "nenhum (conexão direta)"),
            "Certificado extra (SSL_CERT_FILE): " + (os.environ.get("SSL_CERT_FILE") or "nenhum")] + list(ssl_log[-5:])


def details_text(root=core.ROOT, error=None, ini=None, tail=40):
    '''Texto do botao 'Copiar detalhes': o sistema, o erro e o fim de user\\logs\\atualizador.log. Sem senhas nem arquivos do jogo.'''
    out = system_info(root, ini)
    if error:
        out += ["", "Erro: " + str(getattr(error, "detail", error))]
    try:
        lines = log_path(root).read_text(encoding="utf-8", errors="replace").splitlines()[-tail:]
    except OSError:
        lines = []
    return "\n".join(out + ["", f"--- {LOG_NAME} (últimas {len(lines)} linhas) ---"] + lines)
