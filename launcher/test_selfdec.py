"""T-359: testes do decriptador de EBOOT (launcher/selfdec.py) e do .rap (launcher/rap.py), no desenho do All-Stars (T-437).
python -m unittest launcher/test_selfdec.py

Sem o jogo no repositório: os testes montam um SELF sintético (ELF minúsculo, cifrado com as mesmas chaves públicas de
plataforma) e fazem o caminho de volta. NENHUMA chave de pessoa entra aqui: a klicensee/RIF dos testes é inventada.
O teste com o disco real só roda se KARTING_GAME_DIR (ou KARTING_EBOOT_BIN) apontar para um EBOOT.BIN do próprio usuário
e PULA se não houver; o EBOOT decriptado nunca é gravado.
"""
import hashlib
import json
import os
import re
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import core  # noqa: E402
import rap  # noqa: E402
import selfdec  # noqa: E402

REF = json.loads((HERE / "referencia.json").read_text(encoding="utf-8"))


def _eboot_do_usuario():
    """EBOOT.BIN do próprio usuário: KARTING_EBOOT_BIN, ou KARTING_GAME_DIR\\PS3_GAME\\USRDIR\\EBOOT.BIN. Sem nome fixo."""
    if os.environ.get("KARTING_EBOOT_BIN"):
        return Path(os.environ["KARTING_EBOOT_BIN"])
    if os.environ.get("KARTING_GAME_DIR"):
        return Path(os.environ["KARTING_GAME_DIR"]) / "PS3_GAME" / "USRDIR" / "EBOOT.BIN"
    return Path.home() / "_sem_eboot_"


def cbc_encrypt(key, iv, data):
    a, out, prev = selfdec.aes(key), [], bytes(iv)
    for i in range(0, len(data), 16):
        prev = a.encrypt(selfdec._xor(data[i:i + 16], prev))
        out.append(prev)
    return b"".join(out)


def build_elf(segments):
    """ELF64 big-endian minúsculo: cabeçalho, 1 program header por segmento, os segmentos e 1 section header."""
    n = len(segments)
    phoff, off = 0x40, 0x40 + 0x38 * n
    off = (off + 0xFF) & ~0xFF
    phdrs, body = b"", b""
    for seg in segments:
        phdrs += struct.pack(">IIQQQQQQ", 1, 5, off + len(body), 0x10000 + off + len(body), 0, len(seg), len(seg), 0x100)
        body += seg
    shoff = off + len(body)
    shdr = bytes(range(64))
    ehdr = (b"\x7fELF\x02\x02\x01\x66" + bytes(8) + struct.pack(">HHIQQQIHHHHHH", 2, 0x15, 1, 0x10000 + off, phoff, shoff,
                                                                  0, 0x40, 0x38, n, 0x40, 1, 0))
    elf = bytearray(shoff + len(shdr))
    elf[0:len(ehdr)] = ehdr
    elf[phoff:phoff + len(phdrs)] = phdrs
    elf[off:off + len(body)] = body
    elf[shoff:] = shdr
    return bytes(elf), phdrs, shdr


def build_self(segments, npdrm=False, license_type=selfdec.LICENSE_FREE, compress=True, key_rev=0x1C, klic=None,
               content_id=b"UP9000-TEST_00-0000000000000000"):
    """SELF sintético na mesma estrutura do formato real (cabeçalho SCE, estendido, app info, controle, metadata)."""
    elf, phdrs, shdr = build_elf(segments)
    ctrl = struct.pack(">IIQ", 1, 0x30, 1) + bytes(0x20) + struct.pack(">IIQ", 2, 0x40, 1 if npdrm else 0) + bytes(0x30)
    if npdrm:
        ctrl += (struct.pack(">IIQ", 3, 0x90, 0) + b"NPD\x00" + struct.pack(">III", 1, license_type, 0x21)
                 + content_id.ljust(0x30, b"\x00") + bytes(0x40))
    app_off, elf_off, phdr_off, ctrl_off = 0x70, 0x90, 0xD0, 0x1C0
    meta_off = ctrl_off + len(ctrl) - 0x20
    data_key, data_iv = bytes(range(1, 17)), bytes(range(101, 117))
    n = len(segments)
    hdr_len = 0x20 + meta_off + 0x40 + 0x20 + 0x30 * n + 0x20
    hdr_len = (hdr_len + 0xF) & ~0xF
    pos, sec_hdrs, sec_data = hdr_len, b"", b""
    for i, seg in enumerate(segments):
        raw = zlib.compress(seg) if compress else seg
        enc = selfdec.ctr_crypt(data_key, data_iv, raw)
        sec_hdrs += struct.pack(">QQIIIIIIII", pos + len(sec_data), len(enc), 2, i, 0, 0, 3, 0, 1, 2 if compress else 1)
        sec_data += enc
    shdr_off = pos + len(sec_data)
    mhdr = struct.pack(">QIIIIQ", 0x80, 0, n, 2, 0, 0) + sec_hdrs + data_key + data_iv
    mhdr = mhdr.ljust(hdr_len - (0x20 + meta_off + 0x40), b"\x00")
    key, iv = bytes(range(201, 217)), bytes(range(51, 67))
    info = key + bytes(16) + iv + bytes(16)
    name = "NPDRM" if npdrm else "APP"
    erk, riv = (bytes.fromhex(x) for x in selfdec.KEYSETS[(name, 0x1C)])
    blob = cbc_encrypt(erk, riv, info)
    if npdrm:
        blob = cbc_encrypt(selfdec.aes(selfdec.NP_KLIC_KEY).decrypt(klic or selfdec.NP_KLIC_FREE), bytes(16), blob)
    out = bytearray(shdr_off + len(shdr))
    out[0:0x20] = b"SCE\x00" + struct.pack(">IHHIQQ", 2, key_rev, 1, meta_off, hdr_len, len(out))
    out[0x20:0x68] = struct.pack(">9Q", 3, app_off, elf_off, phdr_off, shdr_off, 0x140, 0x1A0, ctrl_off, len(ctrl))
    out[app_off:app_off + 0x20] = struct.pack(">QIIQ", 0x1010000001000003, 0x01000002, 8 if npdrm else 4, 0)
    out[elf_off:elf_off + 0x40] = elf[:0x40]
    out[phdr_off:phdr_off + len(phdrs)] = phdrs
    out[ctrl_off:ctrl_off + len(ctrl)] = ctrl
    out[0x20 + meta_off:0x20 + meta_off + 0x40] = blob
    out[0x20 + meta_off + 0x40:hdr_len] = selfdec.ctr_crypt(key, iv, mhdr)
    out[hdr_len:hdr_len + len(sec_data)] = sec_data
    out[shdr_off:] = shdr
    return bytes(out), elf


SEGS = [bytes((i * 7) & 0xFF for i in range(5000)), b"\x00" * 3000 + b"Karting" * 100]
RIF_TESTE = bytes(range(0x30, 0x40))                      # chave inventada para o teste (não é de ninguém)


class AesTests(unittest.TestCase):
    VECTORS = (("000102030405060708090a0b0c0d0e0f", "69c4e0d86a7b0430d8cdb78070b4c55a"),        # FIPS-197 C.1
               ("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f", "8ea2b7ca516745bfeafc49904b496089"))  # C.3
    PT = bytes.fromhex("00112233445566778899aabbccddeeff")

    def test_every_backend_matches_fips197(self):
        for key, ct in self.VECTORS:
            for name, _cls in selfdec.BACKENDS:
                try:
                    a = selfdec.aes(bytes.fromhex(key), name)
                except Exception:
                    if name == "python":
                        raise                      # o de reserva TEM de funcionar em qualquer PC
                    continue
                self.assertEqual(a.encrypt(self.PT).hex(), ct, name)
                self.assertEqual(a.decrypt(bytes.fromhex(ct)), self.PT, name)

    def test_ctr_and_cbc_agree_across_backends(self):
        key, iv, data = bytes(range(16)), bytes(range(16, 32)), bytes(range(256)) * 9 + b"xyz"
        ref = selfdec.ctr_crypt(key, iv, data, "python")
        for name, _cls in selfdec.BACKENDS:
            try:
                self.assertEqual(selfdec.ctr_crypt(key, iv, data, name), ref, name)
            except (OSError, ImportError):          # backend ausente neste Python (sem pycryptodome / fora do Windows)
                continue
        self.assertEqual(selfdec.ctr_crypt(key, iv, ref), data)             # CTR cifra e decifra com a mesma função
        enc = cbc_encrypt(bytes(range(32)), iv, data[:256])
        self.assertEqual(selfdec.cbc_decrypt(bytes(range(32)), iv, enc, "python"), data[:256])

    def test_ctr_counter_wraps_at_128_bits(self):
        iv = b"\xff" * 16
        ks = selfdec.ctr_crypt(bytes(16), iv, bytes(32))
        a = selfdec.aes(bytes(16))
        self.assertEqual(ks, a.encrypt(iv) + a.encrypt(bytes(16)))


class SyntheticSelfTests(unittest.TestCase):
    def test_app_self_roundtrip(self):
        blob, elf = build_self(SEGS)
        self.assertEqual(selfdec.decrypt_self(blob), elf)

    def test_npdrm_free_roundtrip(self):
        blob, elf = build_self(SEGS, npdrm=True)
        self.assertEqual(selfdec.decrypt_self(blob), elf)

    def test_uncompressed_sections(self):
        blob, elf = build_self(SEGS, compress=False)
        self.assertEqual(selfdec.decrypt_self(blob), elf)

    def test_paid_license_without_rap_is_refused_clearly(self):
        blob, _ = build_self(SEGS, npdrm=True, license_type=1)
        with self.assertRaisesRegex(selfdec.SelfError, "licenca"):
            selfdec.decrypt_self(blob)

    def test_paid_license_opens_only_with_the_right_rap(self):
        """EBOOT digital (licença 2) abre com a chave RIF do .rap da pessoa; outra chave não abre o cabeçalho."""
        cid = b"UP9000-NPUA80848_00-UFGLBPKARTING001"
        blob, elf = build_self(SEGS, npdrm=True, license_type=2, klic=RIF_TESTE, content_id=cid)
        self.assertEqual(selfdec.npd_info(selfdec.parse_header(blob)["controls"]), (2, cid.decode()))
        self.assertIsNone(selfdec.npd_info(selfdec.parse_header(build_self(SEGS)[0])["controls"]))
        good = rap.rap_to_rif(rap.rif_to_rap(RIF_TESTE))
        self.assertEqual(selfdec.decrypt_self(blob, klicensee=good), elf)
        with self.assertRaisesRegex(selfdec.SelfError, "cabecalho"):
            selfdec.decrypt_self(blob, klicensee=bytes(16))
        free, elf2 = build_self(SEGS, npdrm=True)
        self.assertEqual(selfdec.decrypt_self(free, klicensee=good), elf2)         # licença livre ignora o rap

    def test_unknown_key_revision(self):
        blob, _ = build_self(SEGS, key_rev=0x99)
        with self.assertRaisesRegex(selfdec.SelfError, "0x99"):
            selfdec.decrypt_self(blob)

    def test_not_a_self(self):
        with self.assertRaisesRegex(selfdec.SelfError, "SCE"):
            selfdec.decrypt_self(b"MZ" + bytes(200))
        with self.assertRaises(selfdec.SelfError):
            selfdec.decrypt_self(b"")

    def test_truncated_file_is_a_clear_error_not_a_traceback(self):
        blob, _ = build_self(SEGS)
        for cut in (0x30, 0x100, 0x300):
            with self.assertRaises(selfdec.SelfError):
                selfdec.decrypt_self(blob[:cut])

    def test_corrupted_metadata_fails_the_padding_check(self):
        blob, _ = build_self(SEGS)
        b = bytearray(blob)
        meta = 0x20 + struct.unpack_from(">I", b, 12)[0]
        b[meta + 5] ^= 0xFF
        with self.assertRaisesRegex(selfdec.SelfError, "cabecalho"):
            selfdec.decrypt_self(bytes(b))

    def test_decrypt_file_checks_sha_before_writing(self):
        blob, elf = build_self(SEGS)
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d) / "EBOOT.BIN", Path(d) / "out.elf"
            src.write_bytes(blob)
            with self.assertRaisesRegex(selfdec.SelfError, "confere"):
                selfdec.decrypt_file(src, dst, expected_sha256="0" * 64)
            self.assertFalse(dst.exists())
            self.assertFalse(Path(str(dst) + ".part").exists())
            sha = selfdec.decrypt_file(src, dst, expected_sha256=hashlib.sha256(elf).hexdigest())
            self.assertEqual(dst.read_bytes(), elf)
            self.assertEqual(sha, hashlib.sha256(elf).hexdigest())

    def test_progress_reaches_one(self):
        blob, _ = build_self(SEGS)
        seen = []
        selfdec.decrypt_self(blob, seen.append)
        self.assertEqual(seen[-1], 1.0)


class CoreIntegrationTests(unittest.TestCase):
    """core.decrypt_eboot: o que o PREPARAR O JOGO chama (SHA conferido, .rap do conteúdo certo, nada sobra em erro)."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.cid = core.CONTENT_ID
        self.blob, self.elf = build_self(SEGS, npdrm=True, license_type=2, klic=RIF_TESTE, content_id=self.cid.encode())
        self.eboot = self.dir / "EBOOT.BIN"
        self.eboot.write_bytes(self.blob)
        self.rap = self.dir / (self.cid + ".rap")
        self.rap.write_bytes(rap.rif_to_rap(RIF_TESTE))
        self.dest = self.dir / "eboot" / "EBOOT_01.20.elf"
        self.ref = {"elf_sha256": hashlib.sha256(self.elf).hexdigest()}

    def test_success_writes_elf_and_returns_sha(self):
        sha = core.decrypt_eboot(self.eboot, self.rap, self.dest, ref=self.ref)
        self.assertEqual(sha, self.ref["elf_sha256"])
        self.assertEqual(self.dest.read_bytes(), self.elf)

    def test_wrong_sha_keeps_nothing(self):
        with self.assertRaises(core.LaunchError):
            core.decrypt_eboot(self.eboot, self.rap, self.dest, ref={"elf_sha256": "0" * 64})
        self.assertFalse(self.dest.exists())
        self.assertFalse(self.dest.with_suffix(".tmp").exists())

    def test_paid_eboot_without_rap_asks_for_it(self):
        with self.assertRaisesRegex(core.LaunchError, "rap"):
            core.decrypt_eboot(self.eboot, None, self.dest, ref=self.ref)

    def test_rap_of_another_content_is_refused(self):
        outro = self.dir / "UP9000-OUTRO_00-0000000000000000.rap"
        outro.write_bytes(rap.rif_to_rap(RIF_TESTE))
        with self.assertRaisesRegex(core.LaunchError, "outro conte"):
            core.decrypt_eboot(self.eboot, outro, self.dest, ref=self.ref)

    def test_eboot_of_another_content_is_refused(self):
        blob, _ = build_self(SEGS, npdrm=True, license_type=2, klic=RIF_TESTE)
        self.eboot.write_bytes(blob)
        with self.assertRaisesRegex(core.LaunchError, "outro conte"):
            core.decrypt_eboot(self.eboot, self.rap, self.dest, ref=self.ref)

    def test_non_npdrm_eboot_is_refused(self):
        self.eboot.write_bytes(build_self(SEGS)[0])
        with self.assertRaisesRegex(core.LaunchError, "NPDRM"):
            core.decrypt_eboot(self.eboot, self.rap, self.dest, ref=self.ref)


class NoUserKeyInSourceTests(unittest.TestCase):
    """O repositório só pode ter constantes PÚBLICAS DA PLATAFORMA (iguais para todo mundo). Chave de pessoa
    (klicensee/RIF/.rap/act.dat/idps) nunca: o usuário traz o .rap dele e a chave só existe na memória."""
    PUBLICAS = {"KEYSETS", "NP_KLIC_FREE", "NP_KLIC_KEY", "RAP_KEY", "RAP_PBOX", "RAP_E1", "RAP_E2"}

    def test_hex_constants_are_only_the_documented_platform_ones(self):
        for nome in ("selfdec.py", "rap.py"):
            src = (HERE / nome).read_text(encoding="utf-8")
            atual = None
            for lin in src.splitlines():
                m = re.match(r"^([A-Z_0-9]+)\s*=", lin)
                if m:
                    atual = m.group(1)
                elif lin and not lin[0].isspace() and not lin.startswith((")", "}", "]", '"""', "#")):
                    atual = None
                if re.search(r"[0-9A-Fa-f]{32}", lin):
                    self.assertIn(atual, self.PUBLICAS, f"{nome}: hex de 32+ fora das constantes públicas: {lin.strip()[:50]}")

    def test_no_rap_or_rif_file_is_versioned(self):
        for ext in ("*.rap", "*.rif", "*.rifkey", "act.dat", "idps"):
            self.assertEqual(list(HERE.glob(ext)), [], ext)


@unittest.skipUnless(_eboot_do_usuario().is_file(), "EBOOT.BIN do usuario nao informado (KARTING_GAME_DIR / KARTING_EBOOT_BIN)")
class RealEbootTests(unittest.TestCase):
    def test_disc_eboot_matches_reference_sha_when_free(self):
        data = _eboot_do_usuario().read_bytes()
        h = selfdec.parse_header(data)
        npd = selfdec.npd_info(h["controls"])
        if npd is None or npd[0] != selfdec.LICENSE_FREE:
            self.skipTest("EBOOT de licenca paga: precisa do .rap do usuario (core.decrypt_eboot)")
        elf = selfdec.decrypt_self(data)
        self.assertEqual(hashlib.sha256(elf).hexdigest(), REF["elf_sha256"])


if __name__ == "__main__":
    unittest.main()
