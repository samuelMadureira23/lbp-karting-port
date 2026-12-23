"""T-502: testes do download da atualização 1.20 pela Sony (launcher/sony_update.py), sem rede e sem nada do jogo.
python -m unittest launcher/test_sony_update.py

XML e PKG são sintéticos (make_xml/make_pkg cifram com a mesma chave pública dos PKG retail); o servidor é falso.
"""
import hashlib
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error
from pathlib import Path

os.environ["PORT_UPDATE_CHECK"] = "0"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402
import selfdec  # noqa: E402
import sony_update as su  # noqa: E402

BASE = "http://b0.ww.np.dl.playstation.net/tppkg/np/NPUA80848/NPUA80848_T5/x/"


def tmpdir(test):
    d = Path(tempfile.mkdtemp(prefix="t502_"))
    test.addCleanup(shutil.rmtree, d, True)
    return d


def update_files(ver="01.20", eboot=b"EBOOT-SINTETICO", extra=None):
    f = {"PARAM.SFO": su.make_sfo("NPUA80848", ver), "USRDIR": None, "USRDIR/EBOOT.BIN": eboot}
    f.update(extra or {})
    return f


class Xml(unittest.TestCase):
    def test_parse_orders_and_reads_fields(self):
        p12, p11 = su.make_pkg(update_files()), su.make_pkg(update_files("01.19"))
        xml = su.make_xml([("01.20", BASE + "b.pkg", p12), ("01.19", BASE + "a.pkg", p11)])
        pk = su.parse_ver_xml(xml)
        self.assertEqual([p.version for p in pk], ["01.19", "01.20"])
        self.assertEqual(pk[1].size, len(p12))
        self.assertEqual(pk[1].name, "b.pkg")
        self.assertEqual(pk[1].sha1, hashlib.sha1(p12[:-0x20]).hexdigest())

    def test_rejects_other_title_foreign_host_bad_sha_and_entities(self):
        p = su.make_pkg(update_files())
        with self.assertRaises(su.UpdateError):
            su.parse_ver_xml(su.make_xml([("01.20", BASE + "b.pkg", p)], title="BCES01234"), "NPUA80848")
        with self.assertRaises(su.UpdateError):
            su.parse_ver_xml(su.make_xml([("01.20", "http://evil.example.com/b.pkg", p)]))
        bad = su.make_xml([("01.20", BASE + "b.pkg", p)]).replace(b'sha1sum="', b'sha1sum="zz')
        with self.assertRaises(su.UpdateError):
            su.parse_ver_xml(bad)
        with self.assertRaises(su.UpdateError):
            su.parse_ver_xml(b'<!DOCTYPE x [<!ENTITY a "b">]><titlepatch titleid="NPUA80848"/>')
        with self.assertRaises(su.UpdateError):
            su.parse_ver_xml(b'<titlepatch titleid="NPUA80848"><tag/></titlepatch>')
        with self.assertRaises(su.UpdateError):
            su.parse_ver_xml(b"isto nao e xml")

    def test_chain_until_target(self):
        mk = lambda v: su.Package(v, BASE + v + ".pkg", 10, "0" * 40)
        chain = su.chain_to([mk("01.01"), mk("01.20"), mk("01.05"), mk("01.13")][::1], "01.20")
        self.assertEqual(sorted(p.version for p in chain), ["01.01", "01.05", "01.13", "01.20"])      # incremental: a cadeia inteira até o alvo
        with self.assertRaises(su.UpdateError):
            su.chain_to([mk("01.01")], "01.20")

    def test_fetch_network_error_is_clear(self):
        with self.assertRaises(su.UpdateError):
            su.fetch_ver_xml(opener=su.FakeServer({}))

    def test_fetch_with_opener(self):
        srv = su.simulated_server()
        text, verified = su.fetch_ver_xml(opener=srv)
        self.assertTrue(verified)
        self.assertIn(b"titlepatch", text)
        self.assertEqual(srv.requests, [su.XML_URL.format(tid="NPUA80848")])


class Ctr(unittest.TestCase):
    def test_offset_matches_full_stream_and_crosses_64bit_carry(self):
        data = os.urandom(16 * 50 + 7)
        for riv in (os.urandom(16), (2 ** 64 - 3).to_bytes(16, "big"), (2 ** 128 - 2).to_bytes(16, "big")):
            full = selfdec.ctr_crypt(su.PKG_KEY_PS3, riv, data)
            self.assertEqual(su._ctr_at(riv, 0, data), full)
            self.assertEqual(su._ctr_at(riv, 16 * 9, data[16 * 9:]), full[16 * 9:])
        with self.assertRaises(su.UpdateError):
            su._ctr_at(b"\0" * 16, 5, b"x")


class Pkg(unittest.TestCase):
    def test_round_trip_items_and_extract(self):
        d = tmpdir(self)
        files = update_files(extra={"USRDIR/patch.psarc": os.urandom(100003)})
        path = d / "u.pkg"
        path.write_bytes(su.make_pkg(files))
        pk = su.PkgFile(path)
        self.assertEqual(pk.item_count, len(files))
        self.assertEqual([n for n, *_ in pk.items()], list(files))
        out = d / "out"
        written = pk.extract(out)
        self.assertEqual(len(written), 3)
        self.assertEqual((out / "USRDIR" / "patch.psarc").read_bytes(), files["USRDIR/patch.psarc"])
        self.assertEqual(core.parse_sfo(out / "PARAM.SFO")["APP_VER"], "01.20")

    def test_rejects_debug_other_type_and_garbage(self):
        d = tmpdir(self)
        raw = bytearray(su.make_pkg(update_files()))
        for off, val in ((4, b"\x00\x00"), (6, b"\x00\x02")):
            b = bytearray(raw)
            b[off:off + 2] = val
            (d / "x.pkg").write_bytes(bytes(b))
            with self.assertRaises(su.UpdateError):
                su.PkgFile(d / "x.pkg")
        (d / "y.pkg").write_bytes(b"\x00" * 300)
        with self.assertRaises(su.UpdateError):
            su.PkgFile(d / "y.pkg")

    def test_path_traversal_is_refused(self):
        d = tmpdir(self)
        for bad in ("../fora.txt", "USRDIR/../../fora.txt", "C:/Windows/x.dll", "/abs.txt", "\\abs.txt"):
            p = d / "t.pkg"
            p.write_bytes(su.make_pkg({bad: b"x"}))
            with self.assertRaises(su.UpdateError, msg=bad):
                su.PkgFile(p).extract(d / "out")
        self.assertFalse((d / "fora.txt").exists())


class Verify(unittest.TestCase):
    def setUp(self):
        self.d = tmpdir(self)
        self.body = su.make_pkg(update_files())
        self.path = self.d / "u.pkg"
        self.path.write_bytes(self.body)

    def pkg(self, sha=None, size=None):
        return su.Package("01.20", BASE + "u.pkg", size or len(self.body), sha or hashlib.sha1(self.body[:-0x20]).hexdigest())

    def test_ok_with_both_sha_conventions(self):
        su.verify_pkg_file(self.path, self.pkg())
        su.verify_pkg_file(self.path, self.pkg(sha=hashlib.sha1(self.body).hexdigest()))

    def test_size_sha_footer_and_pin(self):
        with self.assertRaises(su.UpdateError):
            su.verify_pkg_file(self.path, self.pkg(size=len(self.body) + 1))
        with self.assertRaises(su.UpdateError):
            su.verify_pkg_file(self.path, self.pkg(sha="1" * 40))
        b = bytearray(self.body)
        b[-0x20] ^= 1                                               # rodapé corrompido, lista "certa"
        self.path.write_bytes(bytes(b))
        with self.assertRaises(su.UpdateError):
            su.verify_pkg_file(self.path, self.pkg(sha=hashlib.sha1(bytes(b)).hexdigest()))
        self.path.write_bytes(self.body)
        with self.assertRaises(su.UpdateError):
            su.verify_pkg_file(self.path, self.pkg(), pinned={"size": len(self.body), "sha1": "2" * 40})
        self.assertIn("fixado", su.verify_pkg_file(self.path, self.pkg(), pinned={
            "size": len(self.body), "sha1": hashlib.sha1(self.body[:-0x20]).hexdigest()}))


class Download(unittest.TestCase):
    def setUp(self):
        self.d = tmpdir(self)
        self.body = su.make_pkg(update_files(extra={"USRDIR/p.psarc": os.urandom(3 << 20)}))
        self.p = su.Package("01.20", BASE + "u.pkg", len(self.body), hashlib.sha1(self.body[:-0x20]).hexdigest())

    def test_resume_with_range(self):
        (self.d / "u.pkg.part").write_bytes(self.body[:1000])
        srv = su.FakeServer({self.p.url: self.body})
        seen = []
        path = su.download(self.p, self.d, progress=lambda g, t: seen.append(g), opener=srv)
        self.assertEqual(path.read_bytes(), self.body)
        self.assertGreater(seen[0], 1000)

    def test_server_ignoring_range_restarts(self):
        (self.d / "u.pkg.part").write_bytes(b"lixo" * 100)

        class NoRange(su.FakeServer):
            def __call__(self, req, timeout=None, **kw):
                return su._FakeResp(self.files[req.full_url], 200)
        path = su.download(self.p, self.d, opener=NoRange({self.p.url: self.body}))
        self.assertEqual(path.read_bytes(), self.body)

    def test_incomplete_and_oversize_and_network(self):
        with self.assertRaises(su.UpdateError):
            su.download(self.p, self.d, opener=su.FakeServer({self.p.url: self.body[:-5]}))
        with self.assertRaises(su.UpdateError):
            su.download(self.p, self.d / "b", opener=su.FakeServer({self.p.url: self.body + b"x"}))
        with self.assertRaises(su.UpdateError):
            su.download(self.p, self.d / "c", opener=su.FakeServer({}))


class Install(unittest.TestCase):
    def test_end_to_end_chain_later_wins_and_cleans(self):
        d = tmpdir(self)
        srv = su.simulated_server(eboot=b"EBOOT-112")
        chain, total, _v = su.plan(opener=srv, log=lambda *_: None)
        self.assertEqual([p.version for p in chain], ["01.19", "01.20"])
        steps = []
        final = su.install(chain, root=d, opener=srv, log=lambda *_: None,
                           progress=lambda fase, f, txt: steps.append((fase, f)))
        self.assertEqual(final, d / "NPUA80848")
        ok, _lines = core.check_update(final)
        self.assertTrue(ok)
        self.assertEqual((final / "USRDIR" / "EBOOT.BIN").read_bytes(), b"EBOOT-112")      # 01.20 sobrescreve
        self.assertTrue((final / "USRDIR" / "patch_a.psarc").is_file())                   # 01.11 fica
        self.assertFalse(list((d / "pkg").glob("*.pkg")))                                 # PKGs apagados
        self.assertFalse((d / "NPUA80848.novo").exists())
        self.assertEqual(max(f for fase, f in steps if fase == "baixar"), 1.0)

    def test_cumulative_flag_takes_only_target(self):
        chain, _t, _v = su.plan(opener=su.simulated_server(), log=lambda *_: None, ref={"update_cumulativo": True})
        self.assertEqual([p.version for p in chain], ["01.20"])

    def test_replace_retries_while_the_folder_is_held(self):
        calls = []

        def flaky(a, b):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError(5, "Acesso negado")
        with mock.patch.object(su.os, "replace", flaky):
            su._replace_retry("a", "b", sleep=lambda s: None)
        self.assertEqual(len(calls), 3)
        with mock.patch.object(su.os, "replace", side_effect=PermissionError(5, "x")):
            with self.assertRaises(PermissionError):
                su._replace_retry("a", "b", tries=2, sleep=lambda s: None)

    def test_real_reference_pins(self):
        """referencia.json: 13 PKG incrementais (01.01..01.20) fixados; sem update_cumulativo => cadeia inteira em ordem;
        um PKG que não é o conhecido é recusado."""
        import core
        ref = core.reference()
        self.assertFalse(ref.get("update_cumulativo"))
        pins = {p["version"]: p for p in ref["update_pkgs"]}
        self.assertEqual(len(pins), 13)
        self.assertEqual((pins["01.20"]["size"], len(pins["01.20"]["sha1"])), (101636816, 40))
        chain, _t, _v = su.plan(opener=su.simulated_server(), log=lambda *_: None, ref=ref)
        self.assertEqual([p.version for p in chain], ["01.19", "01.20"])      # o servidor falso só tem 2: ambos, em ordem
        d = tmpdir(self)
        with self.assertRaises(su.UpdateError):
            su.install(chain, root=d, log=lambda *_: None, opener=su.simulated_server(), ref=ref)

    def test_space_check_and_corrupt_pkg_is_deleted(self):
        d = tmpdir(self)
        srv = su.simulated_server()
        chain, _t, _v = su.plan(opener=srv, log=lambda *_: None)
        with self.assertRaises(su.UpdateError):
            su.install(chain, root=d, opener=srv, log=lambda *_: None, free_bytes=10)
        url = chain[-1].url
        srv.files[url] = srv.files[url][:-40] + b"\x01" * 40                           # mesmo tamanho, sha errado
        with self.assertRaises(su.UpdateError):
            su.install(chain, root=d, opener=srv, log=lambda *_: None)
        self.assertFalse((d / "pkg" / chain[-1].name).exists())
        self.assertFalse((d / "NPUA80848").exists())

    def test_wrong_version_inside_is_refused(self):
        d = tmpdir(self)
        p = su.make_pkg(update_files("01.19"))
        srv = su.FakeServer({su.XML_URL.format(tid="NPUA80848"): su.make_xml([("01.20", BASE + "u.pkg", p)]),
                             BASE + "u.pkg": p})
        chain, _t, _v = su.plan(opener=srv, log=lambda *_: None)
        with self.assertRaises(su.UpdateError):
            su.install(chain, root=d, opener=srv, log=lambda *_: None)
        self.assertFalse((d / "NPUA80848").exists())

    def test_cli_simulation(self):
        d = tmpdir(self)
        self.assertEqual(su.main(["--simular", "--pasta", str(d)]), 0)
        self.assertEqual(su.main([]), 2)


if __name__ == "__main__":
    unittest.main()
