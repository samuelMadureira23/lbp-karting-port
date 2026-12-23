"""T-1001: release signature check: key id, signature file, verify

Part of the launcher core that runs INSIDE the port's assinatura module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from assinatura.py, and test patches on assinatura.X keep working. Do not import this file."""

def id_chave(pub):
    return hashlib.sha256(pub).hexdigest()[:16]


def montar_sig(tag, sums_bytes, seed):
    pub = publica(seed)
    sig = assinar_bytes(seed, mensagem(tag, sums_bytes))
    return f"{CABECALHO}\ntag: {tag}\nchave: {id_chave(pub)}\nassinatura: {base64.b64encode(sig).decode()}\n"


def _ler_sig(sig_text):
    campos = {}
    linhas = [x.strip() for x in str(sig_text).strip().splitlines() if x.strip()]
    if not linhas or linhas[0] != CABECALHO:
        raise AssinaturaInvalida("arquivo de assinatura em formato desconhecido")
    for x in linhas[1:]:
        k, sep, v = x.partition(":")
        if sep:
            campos[k.strip()] = v.strip()
    try:
        sig = base64.b64decode(campos.get("assinatura", ""), validate=True)
    except (ValueError, TypeError):
        raise AssinaturaInvalida("assinatura ilegivel") from None
    return campos, sig


def verificar(tag, sums_bytes, sig_text, chaves=None):
    """Confere o SHA256SUMS.txt da release 'tag' com o .sig. Devolve o nome da chave que assinou; senao AssinaturaInvalida."""
    chaves = CHAVES_PUBLICAS if chaves is None else chaves
    if not chaves:
        raise AssinaturaInvalida("este launcher nao tem chave do autor para conferir")
    campos, sig = _ler_sig(sig_text)
    if campos.get("tag") != tag:
        raise AssinaturaInvalida(f"a assinatura e da release {campos.get('tag')!r}, nao da {tag!r}")
    msg = mensagem(tag, sums_bytes)
    for nome, pub_hex in chaves.items():
        try:
            pub = bytes.fromhex(pub_hex)
        except ValueError:
            continue
        if confere_bytes(pub, msg, sig):
            return nome
    raise AssinaturaInvalida("a assinatura nao bate com nenhuma chave do autor")


# ---------------------------------------------------------------- chave privada cifrada com senha (lado do autor)
_SCRYPT = dict(n=2 ** 15, r=8, p=1, maxmem=64 << 20)
