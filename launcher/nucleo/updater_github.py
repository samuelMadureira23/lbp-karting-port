"""T-1001: opening the GitHub API and finding the latest/newest release.

Part of the launcher core that runs INSIDE the port's updater module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from updater.py, and test patches on updater.X keep working. Do not import this file."""

def _open(opener, url, timeout, gh=True):
    """gh=True: pedido com os cabecalhos da API do GitHub; False: so a URL (servidor da rede local)."""
    return opener(_request(url) if gh else url, timeout=timeout)


# ------------------------------------------------------------------ GitHub Releases
def latest_release(api, repo, opener=urlopen, timeout=10, web=None, chan="normal"):
    """A ultima release pela API; se a API recusar (limite de consultas, erro do servidor), pelo github.com (plano B)."""
    if web is None and api == GITHUB_API:
        web = WEB
    if chan == "experimental":
        return _newest_release(api, repo, opener, timeout, web)
    try:
        with _open(opener, f"{api}/repos/{repo}/releases/latest", timeout) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        if not web or e.code not in (403, 429, 500, 502, 503, 504):
            raise
        try:
            return latest_release_web(repo, web, opener=opener, timeout=timeout)
        except (OSError, ValueError):
            raise e from None
    if not isinstance(data, dict) or "tag_name" not in data:
        raise ValueError("resposta estranha do GitHub (sem tag_name)")
    if data.get("prerelease") or data.get("draft"):
        raise ValueError("resposta estranha do GitHub (latest e pre-lancamento ou rascunho)")
    return data


def _newest_release(api, repo, opener, timeout, web):
    """T-656, canal Experimental: a mais nova (por versao) das ultimas 10 releases que nao sao rascunho, pre-lancamentos
    incluidos. Plano B: o feed releases.atom do github.com; se nem ele, a ultima publica (canal normal)."""
    try:
        with _open(opener, f"{api}/repos/{repo}/releases?per_page=10", timeout) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        if not web or e.code not in (403, 429, 500, 502, 503, 504):
            raise
        try:
            return latest_release_web(repo, web, opener=opener, timeout=timeout, atom=True)
        except (OSError, ValueError):
            try:
                return latest_release_web(repo, web, opener=opener, timeout=timeout)
            except (OSError, ValueError):
                raise e from None
    best = None
    for rel in data if isinstance(data, list) else []:
        if not isinstance(rel, dict) or rel.get("draft"):
            continue
        try:
            v = parse_version(rel.get("tag_name", ""))
        except ValueError:
            continue
        if best is None or v > best[0]:
            best = (v, rel)
    if best is None:
        raise ValueError("resposta estranha do GitHub (nenhuma release)")
    return best[1]
