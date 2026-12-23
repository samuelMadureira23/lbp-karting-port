"""T-1001: signature and SHA256SUMS checks, download with retries.

Part of the launcher core that runs INSIDE the port's updater module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from updater.py, and test patches on updater.X keep working. Do not import this file."""

def pick_sig(rel, api, repo):
    """O anexo SHA256SUMS.txt.sig da release (T-1022), ou None. ValueError se vier de fora do repositorio."""
    for a in rel.get("assets", []):
        if isinstance(a, dict) and a.get("name") == assinatura.SIG_NAME:
            url = str(a.get("browser_download_url", ""))
            if not _allowed_download(url, api, repo):
                raise ValueError(f"anexo fora do repositório: {url!r}")
            return a
    return None


def check_sig(tag, sums_bytes, sig_text, log=print, chaves=None):
    """T-1022: confere o SHA256SUMS da release com a assinatura do autor. Sem chave publica no launcher (antes do
    Dono gerar as chaves) so avisa no registro; com chave, assinatura que falta ou nao bate = CheckError(M_SIG)."""
    chaves = assinatura.CHAVES_PUBLICAS if chaves is None else chaves
    if not chaves:
        log("assinatura: este launcher ainda não tem a chave do autor; SHA256SUMS não conferido por assinatura")
        return None
    if sig_text is None:
        raise CheckError(M_SIG, f"a release {tag} não tem {assinatura.SIG_NAME}")
    try:
        nome = assinatura.verificar(tag, sums_bytes, sig_text, chaves)
    except assinatura.AssinaturaInvalida as e:
        raise CheckError(M_SIG, f"{tag}: {e}") from e
    log(f"assinatura do autor conferida (chave {nome})")
    return nome


def parse_sums(text):
    """{nome: sha256} de linhas '<64 hex>  <nome>' (formato do sha256sum; '*' de modo binario aceito)."""
    out = {}
    for line in text.splitlines():
        m = re.fullmatch(r"\s*([0-9a-fA-F]{64})\s+\*?(\S.*?)\s*", line)
        if m:
            out[m.group(2)] = m.group(1).lower()
    return out


DOWNLOAD_TIMEOUT = 30                # s sem receber nada = tempo esgotado (e tenta de novo)
RETRY_WAITS = (2, 5)                 # espera antes da 2a e da 3a tentativa (s)
RETRY_HTTP = {408, 425, 429, 500, 502, 503, 504}


def _retryable(e):
    '''So o que pode passar sozinho: queda, tempo esgotado, erro 5xx/429. Disco cheio, certificado, 403/404: nao.'''
    if getattr(e, "errno", None) == errno.ENOSPC:
        return False
    if isinstance(e, urllib.error.HTTPError):
        return e.code in RETRY_HTTP
    if _clock_error(e) or isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
        return False
    return isinstance(e, (OSError, http.client.HTTPException))


def download(url, dest, progress=None, opener=urlopen, timeout=30, expect_size=None, gh=True,
             retries=3, sleep=None, on_retry=None):
    '''Baixa url para dest (via .part). progress(baixado, total|None). Devolve o SHA-256 do que veio.
    T-532: ate 'retries' tentativas com espera (RETRY_WAITS); depois de uma queda continua de onde parou (Range)
    e o .part fica no disco se acabar em erro de rede (o proximo clique continua).'''
    sleep = sleep or time.sleep
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    for attempt in range(1, retries + 1):
        try:
            return _download_once(url, dest, part, progress, opener, timeout, expect_size, gh, on_retry)
        except (OSError, http.client.HTTPException) as e:
            if attempt >= retries or not _retryable(e):
                raise
            wait = RETRY_WAITS[min(attempt - 1, len(RETRY_WAITS) - 1)]
            if on_retry:
                on_retry(attempt + 1, retries, wait, e)
            sleep(wait)


def _download_once(url, dest, part, progress, opener, timeout, expect_size, gh, on_retry=None):
    got = part.stat().st_size if part.is_file() else 0
    resume = got > 0
    try:
        cm = opener(_request(url, got, gh), timeout=timeout) if resume else _open(opener, url, timeout, gh)
    except urllib.error.HTTPError as e:
        if resume and e.code == 416:                 # a parte nao serve (ja tinha tudo ou o servidor mudou): recomeca limpo
            part.unlink(missing_ok=True)
            raise IncompleteDownload("parte guardada inválida; recomeçando") from e
        raise
    h = hashlib.sha256()
    with cm as r:
        status = getattr(r, "status", None) or 200
        hdr = r.headers if getattr(r, "headers", None) is not None else {}
        clen = hdr.get("Content-Length")
        clen = int(clen) if clen and str(clen).isdigit() else None
        mode = "wb"
        if resume and status == 206:
            m = re.match(r"bytes (\d+)-(\d+)/(\d+|\*)", str(hdr.get("Content-Range") or ""))
            if not m or int(m.group(1)) != got:
                part.unlink(missing_ok=True)
                raise IncompleteDownload("o servidor respondeu um trecho que não é o pedido")
            total = int(m.group(3)) if m.group(3) != "*" else (got + clen if clen is not None else expect_size)
            with open(part, "rb") as old:
                for chunk in iter(lambda: old.read(1 << 20), b""):
                    h.update(chunk)
            mode = "ab"
            if on_retry is not None and hasattr(on_retry, "resumed"):
                on_retry.resumed(got)
        else:
            if resume:                               # o servidor ignorou o Range (200): recomeca do zero
                got = 0
                if on_retry is not None and hasattr(on_retry, "restarted"):
                    on_retry.restarted()
            got = 0
            total = clen if clen is not None else expect_size
        # read1 devolve o que ja chegou (ate 64 KB): se a conexao travar, so se perde o pedaco em transito, nao 1 MB
        rd = r.read1 if isinstance(r, http.client.HTTPResponse) else (lambda n: r.read(n))
        with open(part, mode) as f:
            while True:
                b = rd(1 << 16)
                if not b:
                    break
                f.write(b)
                h.update(b)
                got += len(b)
                if got > MAX_ZIP:
                    f.close()
                    part.unlink(missing_ok=True)
                    raise OSError(f"{dest.name}: maior que o esperado")
                if progress:
                    progress(got, total)
    if total is not None and got != total:
        if got > total:
            part.unlink(missing_ok=True)
        raise IncompleteDownload(f"{dest.name}: download incompleto ({got} de {total} bytes)")
    _replace(part, dest)
    return h.hexdigest()
