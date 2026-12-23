"""T-1001: user folders, the guard against writing the real user folder from tests, JSON, SHA-256 and PARAM.SFO.

Part of the launcher core that runs INSIDE the port's core module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from core.py, and test patches on core.X keep working. Do not import this file."""

USER_DIR = ROOT / "user"            # como no port do GoW3: saves, cache e logs do usuario (manter ao atualizar)
STATE_FILE = USER_DIR / "launcher.json"

# T-921 (25/11, URGENTE v0.6): a bateria de testes gravava no user\ da pasta REAL onde roda. Na raiz do PC de
# desenvolvimento essa pasta e a do Dono: as 04:36 o user\launcher.json dele virou {assistente_feito, idioma_launcher,
# game_dir} (sem update_dir/versao: o JOGAR caiu no 1.00) e o preparar.log/preparo_tempos.txt viraram os de um Preparar
# simulado. Causa: threads do launcher (self.bg) que seguem depois do tearDown, quando os mock.patch de STATE_FILE/
# USER_DIR ja voltaram, e classes de teste que abrem o Preparar sem trocar a pasta dos logs. Trava: com o unittest
# carregado (o launcher de verdade nunca carrega; conferido), nada grava no user\ nem no port_settings.ini desta pasta.
# _PORT_ROOT nao e trocado pelos testes (eles trocam ROOT/STATE_FILE/USER_DIR). PORT_TESTS_WRITE_REAL=1 desliga.
_PORT_ROOT = ROOT


class RealUserWriteRefused(PermissionError):
    """T-921: teste tentando gravar no user\\ ou no port_settings.ini reais (OSError: quem ja trata disco cheio segue)."""


def guard_real_user_write(path):
    """T-921: recusa (RealUserWriteRefused) gravar no user\\ ou no port_settings.ini da pasta real durante os testes."""
    if "unittest" not in sys.modules or os.environ.get("PORT_TESTS_WRITE_REAL") == "1":
        return
    try:
        p = Path(path).resolve()
        user = (_PORT_ROOT / "user").resolve()
        ini = (_PORT_ROOT / "port_settings.ini").resolve()
    except (OSError, RuntimeError):
        return
    if p == user or user in p.parents or p == ini:
        raise RealUserWriteRefused(f"teste gravando no {p} real (T-921): troque STATE_FILE/USER_DIR/SETTINGS_FILE "
                                   "ou espere as threads do launcher antes do tearDown")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def reference():
    return load_json(REF_FILE)


# ---------------------------------------------------------------- aba (a): preparar com o seu jogo

def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def parse_sfo(path):
    """Le um PARAM.SFO do PS3 e devolve {chave: valor} (texto ou inteiro)."""
    return parse_sfo_bytes(Path(path).read_bytes())


def parse_sfo_bytes(data):
    """O mesmo que parse_sfo, a partir dos bytes (T-877: o PARAM.SFO lido de dentro da ISO)."""
    if len(data) < 20 or data[:4] != b"\x00PSF":
        raise ValueError("nao e um PARAM.SFO (assinatura \\0PSF ausente)")
    try:                                           # T-677/B3: SFO cortado (copia pela metade) = ValueError, nao struct.error
        _ver, key_start, data_start, count = struct.unpack_from("<IIII", data, 4)
        out = {}
        for i in range(count):
            key_off, fmt, length, _max_len, data_off = struct.unpack_from("<HHIII", data, 20 + 16 * i)
            k0 = key_start + key_off
            key = data[k0:data.index(b"\x00", k0)].decode("ascii", "replace")
            raw = data[data_start + data_off:data_start + data_off + length]
            if fmt == 0x0404:
                out[key] = struct.unpack("<I", raw[:4])[0]
            else:
                out[key] = raw.split(b"\x00", 1)[0].decode("utf-8", "replace")
    except struct.error as e:
        raise ValueError(f"PARAM.SFO cortado ou estragado ({e})") from None
    return out


def parse_sfo_safe(path):
    """PARAM.SFO como dict, ou {} se nao der para ler."""
    try:
        return parse_sfo(path)
    except (OSError, ValueError):
        return {}
