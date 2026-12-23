"""T-1001: report bundle: black box, collect, write and build the zip

Part of the launcher core that runs INSIDE the port's diag module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from diag.py, and test patches on diag.X keep working. Do not import this file."""

def black_box(logs):
    """A caixa-preta da última partida; se ela mal começou (menos de 20 s: a pessoa reabriu o jogo), a da anterior."""
    try:
        import caixa_preta
        a, b = (caixa_preta.read(Path(logs) / n) for n in (caixa_preta.NAME, caixa_preta.PREV))
    except Exception:
        return None
    dur = lambda x: x["frames"][-1]["t"] if x and x["frames"] else -1
    return max((a, b), key=dur) if dur(a) < 20000 and dur(b) >= 0 else a if dur(a) >= 0 else None


def collect(root=None, state=None, run=None, version=None, problem="", vals=None, config=None):
    """Junta e anonimiza tudo que PODE ir no pacote (nada é gravado ainda). config = função de teste no lugar do
    video_info.effective_lines."""
    root = Path(root or core.ROOT)
    state = dict(state if state is not None else core.load_state())
    if version is None:
        import updater
        version = updater.installed_version()
    vals = _read_settings(root) if vals is None else vals
    anon = Anon(root, state, nicks=[vals.get(("online", "nick"))], hosts=[vals.get(("online", "servidor_salas"))])
    logs, raw = core.logs_dir(root), []
    for n in LOG_NAMES:
        p = logs / n
        if p.is_file():
            try:
                raw.append((n, _read_capped(p, scan=n.startswith("preparar"))))
            except (OSError, ValueError):
                raw.append((n, "(could not read this log)"))
    for _n, txt in raw:                                  # 1o todos os apelidos, depois a troca: vale em todos os logs
        anon.learn(txt)
    yes = lambda b: "yes" if b else "NO"
    if config is None:
        import video_info
        config = video_info.effective_lines

    def mk(fn):                                          # cada item falha sozinho: um erro nunca derruba o relatório
        try:
            return anon("\n".join(fn()))
        except Exception as e:
            return f"(could not read: {type(e).__name__})"

    def engine():
        try:
            return core.engine_id()
        except Exception as e:
            return f"(could not read: {type(e).__name__})"
    items = []
    if problem:
        items.append(Item("erro", "Problema mostrado no launcher", mk(lambda: [problem]), heading="Problem shown in the launcher"))
    items += [Item("versao", "Versão do port", mk(lambda: [f"Kit version: {version}", f"Engine: {engine()}",
                                                  f"Launcher language: {state.get('idioma_launcher', '?')}"]), heading="Port"),
              Item("pc", "O seu PC", mk(lambda: system_lines(root, run, state)), heading="PC"),
              Item("config", "Opções do jogo e tela", mk(lambda: config(root, state, vals)), heading="Settings and screen"),
              Item("arquivos", "Arquivos que existem ou faltam",
                   mk(lambda: [f"{yes(v):3}  {k}" for k, v in key_files(root, state)]), heading="Key files"),
              Item("estado", "Estado do launcher", mk(lambda: [json.dumps(anon_state(state, anon), ensure_ascii=False, indent=1)]),
                   kind="arquivo", name="launcher.json")]
    box = black_box(logs)
    if box:
        import caixa_preta
        items += [Item("quadros", "Tempos de quadro: resumo", mk(lambda: caixa_preta.summary_lines(box)),
                       heading="Frame times (black box)"),
                  Item("quadros_csv", "Tempos de quadro: últimos 2 minutos", mk(lambda: [caixa_preta.csv_text(box)]),
                       kind="arquivo", name="quadros.csv")]
        pic = caixa_preta.photo(box)
        if pic:
            items.append(Item("foto", "Foto do jogo na hora marcada", "", kind="arquivo", name="momento.png", data=pic[0], optin=True))
    items += [Item("log:" + n, "Log: {nome}", anon(txt), kind="arquivo", name="logs/" + n, args={"nome": n}) for n, txt in raw]
    return Report(items, anon, version)


def write_bundle(report, ids=None, dest=None):
    """Grava o .zip na Área de Trabalho só com os itens marcados. Devolve (caminho, linhas do resumo)."""
    dest = Path(dest or core.desktop_dir())
    dest.mkdir(parents=True, exist_ok=True)
    zp = dest / bundle_name()
    tmp = zp.with_suffix(".tmp")
    summ = report.summary_lines(ids)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            z.writestr("resumo.txt", "\n".join(summ) + "\n")
            for i in report.chosen(ids):
                if i.kind == "arquivo":
                    z.writestr(i.name, i.text if i.data is None else i.data)
        os.replace(tmp, zp)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    return zp, summ


def build_bundle(root=None, state=None, dest=None, problem="", run=None, version=None, config=None):
    """O pacote inteiro de uma vez, sem revisão (testes e ferramentas). Devolve (caminho do zip, linhas do resumo)."""
    return write_bundle(collect(root, state, run, version, problem, config=config), None, dest)


# ------------------------------------------------------------------------------------------------ GitHub
URL_MAX = 7000                       # o GitHub corta URL longa; o resto vai no .zip
