"""T-411: launcher como porta unica: Procurar atualizacoes, limpeza dos .bat velhos, copia portatil sem .bat e versao.
Sem rede (servidor falso) e sem jogo. Rodar: python -m unittest test_updater   (de dentro de launcher/)
"""
import configparser
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402
import updater  # noqa: E402


def make_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


class FakeServer:
    """opener(url, timeout) no lugar do urllib.request.urlopen; conta os pedidos."""

    def __init__(self, files):
        self.files, self.asked = files, []

    def __call__(self, url, timeout=None):
        self.asked.append(url)
        path = url.split("8790", 1)[1]
        if path not in self.files:
            raise OSError(f"404 {path}")
        data = self.files[path]
        r = mock.MagicMock()
        r.headers = {"Content-Length": str(len(data))}
        bio = io.BytesIO(data)
        r.read = bio.read
        r.__enter__ = lambda s: s
        r.__exit__ = lambda s, *a: False
        return r


def portable(root):
    root = Path(root)
    (root / "jogo").mkdir()
    (root / "jogo" / "LBPKarting.exe").write_bytes(b"exe")
    (root / "jogo" / "EBOOT_1.20_update.elf").write_bytes(b"elf112")
    (root / "jogo100").mkdir()
    (root / "jogo100" / "LBPKarting.exe").write_bytes(b"exe100")
    (root / "jogo100" / "EBOOT_1.00_disc.elf").write_bytes(b"elf100")
    (root / "disco" / "PS3_GAME").mkdir(parents=True)
    (root / "update" / "USRDIR").mkdir(parents=True)
    return root


def kit_zip(ver, extra=None, top="LBPKartingPort_kit"):
    files = {f"{top}/launcher/x.py": "novo", f"{top}/launcher/release.json": '{"version": "%s", "repo": "dono/port"}' % ver,
             f"{top}/src/ps3recomp/a.c": "int a;", f"{top}/README.md": "leia", f"{top}/Open Launcher.exe": "MZ"}
    files.update(extra or {})
    return make_zip(files)


class FakeGitHub:
    """opener(Request|url, timeout) que imita a API do GitHub Releases em http://127.0.0.1:9 (sem rede)."""
    API = "http://127.0.0.1:9"

    def __init__(self, tag, zdata, sums=None, zname=None, zurl=None):
        ver = tag.lstrip("v")
        self.zname = zname or f"LBPKartingPort_kit_v{ver}.zip"
        sums = sums if sums is not None else f"{hashlib.sha256(zdata).hexdigest()}  {self.zname}\n".encode()
        base = f"{self.API}/dono/port/releases/download/{tag}"
        self.files = {"/repos/dono/port/releases/latest": json.dumps({"tag_name": tag, "assets": [
                          {"name": self.zname, "size": len(zdata), "browser_download_url": zurl or f"{base}/{self.zname}"},
                          {"name": "SHA256SUMS.txt", "size": len(sums), "browser_download_url": f"{base}/SHA256SUMS.txt"}]}).encode(),
                      f"/dono/port/releases/download/{tag}/{self.zname}": zdata,
                      f"/dono/port/releases/download/{tag}/SHA256SUMS.txt": sums}
        self.asked = []

    def __call__(self, req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        self.asked.append(url)
        if not url.startswith(self.API):
            raise OSError(f"fora do servidor falso: {url}")
        path = url[len(self.API):]
        if path not in self.files:
            raise OSError(f"404 {path}")
        return FakeServer({path: self.files[path]})("8790" + path)


class AtualizarGitHubTests(unittest.TestCase):
    """Modo publico (T-432): ultima release do GitHub, SHA-256 conferido, so as pastas do kit."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "launcher").mkdir()
        (self.root / "launcher" / "release.json").write_text('{"version": "0.3.0", "repo": "dono/port"}', encoding="utf-8")
        (self.root / "port_settings.ini").write_text(f"[atualizacao]\napi = {FakeGitHub.API}\n", encoding="utf-8")
        (self.root / "user").mkdir()
        (self.root / "user" / "save.dat").write_text("meu save", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_up(self, gh):
        return updater.run(self.root, log=lambda s: None, opener=gh)

    def test_newer_release_is_downloaded_checked_and_applied(self):
        gh = FakeGitHub("v0.3.1", kit_zip("0.3.1"))
        done, msg, rebuild = self.run_up(gh)
        self.assertEqual(done, ["v0.3.1"])
        self.assertTrue(rebuild)                                              # src/ mudou: montar de novo
        self.assertEqual((self.root / "launcher" / "x.py").read_text(), "novo")
        self.assertEqual((self.root / "src" / "ps3recomp" / "a.c").read_text(), "int a;")
        self.assertEqual((self.root / "README.md").read_text(), "leia")
        self.assertFalse((self.root / "Open Launcher.exe").exists())          # atalho .exe nao e trocado
        self.assertEqual((self.root / "user" / "save.dat").read_text(), "meu save")
        self.assertEqual(updater.installed_version(self.root / "launcher" / "release.json"), "0.3.1")
        self.assertFalse((self.root / "user" / "atualizacao_tmp").exists())   # nada baixado fica
        done2, msg2, _ = self.run_up(gh)                                      # 2a vez: ja e a 0.3.1
        self.assertEqual((done2, msg2), ([], "Você está na versão mais recente."))

    def test_same_or_older_release_does_nothing(self):
        for tag in ("v0.3.0", "v0.2.1"):
            gh = FakeGitHub(tag, kit_zip(tag[1:]))
            self.assertEqual(self.run_up(gh)[0], [])
            self.assertFalse(any("download" in u for u in gh.asked))

    def test_hash_mismatch_writes_nothing(self):
        z = kit_zip("0.4.0")
        gh = FakeGitHub("v0.4.0", z, sums=b"0" * 64 + b"  LBPKartingPort_kit_v0.4.0.zip\n")
        with self.assertRaises(updater.CheckError) as e:
            self.run_up(gh)
        self.assertIn("SHA-256", str(e.exception))
        self.assertFalse((self.root / "launcher" / "x.py").exists())
        self.assertEqual(updater.applied(self.root), set())

    def test_game_files_or_other_folders_are_refused_before_writing(self):
        for extra in ({"LBPKartingPort_kit/work/eboot/EBOOT.elf": "x"}, {"LBPKartingPort_kit/launcher/data.psarc": "x"},
                      {"LBPKartingPort_kit/user/launcher.json": "{}"}, {"LBPKartingPort_kit/build/LBPKarting.exe": "MZ"},
                      {"LBPKartingPort_kit/../fora.txt": "x"}, {"LBPKartingPort_kit/virus.bat": "x"}):
            gh = FakeGitHub("v0.4.0", kit_zip("0.4.0", extra))
            with self.assertRaises(updater.CheckError, msg=str(extra)):
                self.run_up(gh)
            self.assertFalse((self.root / "launcher" / "x.py").exists(), extra)

    def test_asset_from_another_host_is_refused(self):
        z = kit_zip("0.4.0")
        gh = FakeGitHub("v0.4.0", z, zurl="https://exemplo.invalid/LBPKartingPort_kit_v0.4.0.zip")
        with self.assertRaises(updater.CheckError):
            self.run_up(gh)
        self.assertFalse(any("exemplo.invalid" in u for u in gh.asked))

    def test_real_github_urls_only_from_the_repo(self):
        ok = "https://github.com/dono/port/releases/download/v1.0.0/LBPKartingPort_kit_v1.0.0.zip"
        self.assertTrue(updater._allowed_download(ok, updater.GITHUB_API, "dono/port"))
        for bad in ("http://github.com/dono/port/releases/download/v1/x.zip",
                    "https://github.com/outro/port/releases/download/v1/x.zip",
                    "https://evil.example/dono/port/releases/download/v1/x.zip"):
            self.assertFalse(updater._allowed_download(bad, updater.GITHUB_API, "dono/port"), bad)

    def test_missing_assets_message(self):
        gh = FakeGitHub("v0.4.0", kit_zip("0.4.0"), zname="outro.zip")
        with self.assertRaises(updater.CheckError) as e:
            self.run_up(gh)
        self.assertIn("LBPKartingPort_kit_v0.4.0.zip", str(e.exception))

    def test_repository_comes_from_ini_or_release_json(self):
        self.assertEqual(updater.repository(self.root, info={"repo": "dono/port"}), "dono/port")
        ini = self.root / "port_settings.ini"
        ini.write_text("[atualizacao]\nrepositorio = fulano/fork\n", encoding="utf-8")
        self.assertEqual(updater.repository(self.root, info={"repo": "dono/port"}), "fulano/fork")
        ini.write_text("[atualizacao]\nrepositorio = ../x\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            updater.repository(self.root, info={})

    def test_no_internet_message(self):
        def opener(*a, **k):
            raise OSError("sem rede")
        with self.assertRaises(OSError) as e:
            self.run_up(opener)
        self.assertIn("github.com/dono/port", str(e.exception))

    def test_shipped_release_json(self):
        info = updater.release_info()
        self.assertGreaterEqual(updater.parse_version(info["version"]), updater.parse_version("0.1.1-exp3"))
        self.assertEqual(info["repo"], "samuelMadureira23/lbp-karting-port")      # nome aprovado em 23/12 (T-423)

    def test_root_files_of_the_kit_are_accepted(self):
        """T-423: o que o pacote poe na raiz tem de passar pelo proprio atualizador (o THIRD_PARTY_NOTICES.md era recusado)."""
        for n in ("LICENSE", "THIRD_PARTY_NOTICES.md", "README.md", "README_PT.md", "CHANGELOG.md", "LEIA-ME.txt", "ORIGEM_KIT.json"):
            self.assertIn(n, updater.RAIZ_OK)

    def test_dev_repo_never_downloads(self):
        (self.root / ".git").mkdir()
        def opener(*a, **k):
            raise AssertionError("nao deveria ir a rede")
        done, msg, _ = updater.run(root=self.root, log=lambda s: None, opener=opener)
        self.assertEqual(done, [])
        self.assertIn("desenvolvimento", msg)

    def test_sums_parser(self):
        h = "a" * 64
        self.assertEqual(updater.parse_sums(f"{h}  x.zip\n{h.upper()} *y.zip\nlixo\n"), {"x.zip": h, "y.zip": h})


BODY = ("PC port kit, version 0.3.1.\n\nWhat's new\n- **Tornado** drawn whole\n- Fewer hitches\n\n---\n\n"
        "Kit do port, versão 0.3.1.\n\nNovidades\n- **Tornado** inteiro\n- Menos engasgos\n")


class VerificarAoAbrirTests(unittest.TestCase):
    """T-432: o launcher ve sozinho se ha versao nova (aviso ao abrir + botao do menu) sem baixar nada."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "launcher").mkdir()
        (self.root / "launcher" / "release.json").write_text('{"version": "0.3.0", "repo": "dono/port"}', encoding="utf-8")
        (self.root / "port_settings.ini").write_text(f"[atualizacao]\napi = {FakeGitHub.API}\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def fake(self, tag):
        gh = FakeGitHub(tag, kit_zip(tag.lstrip("v")))
        rel = json.loads(gh.files["/repos/dono/port/releases/latest"])
        rel["body"] = BODY
        gh.files["/repos/dono/port/releases/latest"] = json.dumps(rel).encode()
        return gh

    def test_newer_release_is_reported_with_notes_and_nothing_downloaded(self):
        gh = self.fake("v0.3.1")
        info = updater.check_latest(self.root, opener=gh, lang="pt")
        self.assertEqual((info["tag"], info["current"], info["newer"]), ("v0.3.1", "v0.3.0", True))
        self.assertEqual(info["notes"], "• Tornado inteiro\n• Menos engasgos")
        self.assertEqual(gh.asked, [f"{FakeGitHub.API}/repos/dono/port/releases/latest"])   # so a API, nenhum anexo
        self.assertEqual(updater.installed_version(self.root / "launcher" / "release.json"), "0.3.0")

    def test_english_notes_come_from_the_first_part(self):
        info = updater.check_latest(self.root, opener=self.fake("v0.3.1"), lang="en")
        self.assertEqual(info["notes"], "• Tornado drawn whole\n• Fewer hitches")

    def test_same_or_older_is_not_newer(self):
        self.assertFalse(updater.check_latest(self.root, opener=self.fake("v0.3.0"))["newer"])
        self.assertFalse(updater.check_latest(self.root, opener=self.fake("v0.2.1"))["newer"])

    def test_failures_are_silent_none(self):
        def offline(req, timeout=None):
            raise OSError("sem internet")

        def limit(req, timeout=None):
            raise urllib_error()
        self.assertIsNone(updater.check_latest(self.root, opener=offline))
        self.assertIsNone(updater.check_latest(self.root, opener=limit))           # 403 do limite da API
        self.assertIsNone(updater.check_latest(self.root, opener=lambda r, timeout=None: FakeServer(
            {"/x": b"{}"})("8790/x")))                                             # resposta sem tag_name

    def test_dev_folder_and_lan_server_do_not_check(self):
        (self.root / ".git").mkdir()
        self.assertIsNone(updater.check_latest(self.root, opener=self.fake("v0.3.1")))
        (self.root / ".git").rmdir()
        (self.root / "port_settings.ini").write_text("[atualizacao]\nservidor = http://127.0.0.1:9\n", encoding="utf-8")
        self.assertIsNone(updater.check_latest(self.root, opener=self.fake("v0.3.1")))

    def test_summary_is_short(self):
        body = "\n".join(f"- item {i} " + "x" * 300 for i in range(20))
        s = updater.notes_summary(body)
        self.assertEqual(len(s.splitlines()), 6)
        self.assertTrue(all(len(ln) <= 152 for ln in s.splitlines()))
        self.assertEqual(updater.notes_summary(None), "")


def urllib_error():
    import urllib.error
    return urllib.error.HTTPError("https://api.github.com/x", 403, "rate limit exceeded", {}, None)


class SemInternetFalsoTests(unittest.TestCase):
    """T-511: o amigo tinha internet e o launcher dizia 'sem internet'. Antivírus com inspeção de HTTPS + modo estrito do
    Python 3.13, limite de 60 consultas/h da API do GitHub (internet compartilhada) e o erro real escondido."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "launcher").mkdir()
        (self.root / "launcher" / "release.json").write_text('{"version": "0.3.0", "repo": "dono/port"}', encoding="utf-8")
        (self.root / "port_settings.ini").write_text(f"[atualizacao]\napi = {FakeGitHub.API}\n", encoding="utf-8")
        updater.last_error = None

    def tearDown(self):
        self.tmp.cleanup()

    def test_ssl_still_verifies_but_not_strict(self):
        import ssl
        ctx = updater.ssl_context()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)
        self.assertFalse(ctx.verify_flags & getattr(ssl, "VERIFY_X509_STRICT", 0))
        self.assertIn(updater.urlopen, updater.latest_release.__defaults__)

    def test_each_failure_has_its_own_reason(self):
        import socket
        import ssl
        import urllib.error
        cases = [(urllib_error(), "limitou"),
                 (urllib.error.HTTPError("https://api.github.com/x", 404, "not found", {}, None), "Não achei"),
                 (urllib.error.URLError(ssl.SSLCertVerificationError("unable to get local issuer")), "antivírus"),
                 (urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed")), "github.com não foi encontrado"),
                 (TimeoutError("timed out"), "demorou"),
                 (urllib.error.URLError(ConnectionResetError(10054, "reset")), "caiu"),
                 (urllib.error.URLError(ConnectionRefusedError(10061, "refused")), "firewall"),
                 (ValueError("x"), "estranha")]
        for err, want in cases:
            self.assertIn(want, updater.explain(err), repr(err))
            import i18n
            self.assertIn(updater.explain(err), i18n.EN, "falta a tradução")

    def test_check_records_the_reason_and_clears_it(self):
        def limit(req, timeout=None):
            raise urllib_error()
        self.assertIsNone(updater.check_latest(self.root, opener=limit))
        self.assertIn("limitou", updater.last_error[0])
        self.assertIn("403", updater.last_error[1])
        gh = FakeGitHub("v0.3.1", b"zip")
        self.assertTrue(updater.check_latest(self.root, opener=gh)["newer"])
        self.assertIsNone(updater.last_error)

    def test_run_raises_a_translatable_error(self):
        def limit(req, timeout=None):
            raise urllib_error()
        with self.assertRaises(updater.CheckError) as cm:
            updater.run_github(self.root, log=lambda *_: None, opener=limit)
        self.assertIn("limitou", cm.exception.msg)
        self.assertIn("dono/port", cm.exception.detail)

    def test_api_limit_falls_back_to_the_release_page(self):
        """403 da API -> github.com/<repo>/releases/latest redireciona para a tag; os anexos saem do nome fixo."""
        zdata = b"conteudo do kit"
        gh = FakeGitHub("v0.4.1", zdata)
        asked = []

        def opener(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else req
            asked.append(url)
            if "/repos/" in url:
                raise urllib_error()
            if url.endswith("/dono/port/releases/latest"):
                r = mock.MagicMock()
                r.geturl.return_value = f"{FakeGitHub.API}/dono/port/releases/tag/v0.4.1"
                r.__enter__ = lambda s: s
                r.__exit__ = lambda s, *a: False
                return r
            return gh(req, timeout)
        rel = updater.latest_release(FakeGitHub.API, "dono/port", opener=opener, web=FakeGitHub.API)
        self.assertEqual(rel["tag_name"], "v0.4.1")
        z, s = updater.pick_assets(rel, FakeGitHub.API, "dono/port")
        self.assertEqual(z["name"], "LBPKartingPort_kit_v0.4.1.zip")
        sha = updater.download(s["browser_download_url"], self.root / "s.txt", opener=opener)
        self.assertTrue(sha)
        self.assertEqual(updater.download(z["browser_download_url"], self.root / "k.zip", opener=opener),
                         hashlib.sha256(zdata).hexdigest())
        with self.assertRaises(urllib.error.HTTPError):                              # página sem tag: o erro da API volta
            updater.latest_release(FakeGitHub.API, "dono/port", web=FakeGitHub.API,
                                   opener=lambda r, timeout=None: (_ for _ in ()).throw(urllib_error()))

    def test_public_api_uses_github_com_as_plan_b(self):
        seen = []

        def opener(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else req
            seen.append(url)
            raise urllib_error()
        with self.assertRaises(OSError):
            updater.latest_release(updater.GITHUB_API, "dono/port", opener=opener)
        self.assertEqual(seen, ["https://api.github.com/repos/dono/port/releases/latest",
                                "https://github.com/dono/port/releases/latest"])


class AtualizacaoAtomicaTests(unittest.TestCase):
    """T-517: a atualizacao extrai a parte, troca com diario e volta ao kit antigo se falhar no meio."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = portable(self.tmp.name)
        (self.root / "launcher").mkdir(exist_ok=True)
        (self.root / "launcher" / "a.py").write_text("velho a")
        (self.root / "launcher" / "b.py").write_text("velho b")
        self.zdir = tempfile.TemporaryDirectory()                      # o zip fora da pasta do kit (e fora de launcher/)
        self.zip = Path(self.zdir.name) / "kit.zip"
        self.zip.write_bytes(make_zip({"K/launcher/a.py": "novo a", "K/launcher/b.py": "novo b",
                                       "K/launcher/novo/c.py": "so no novo", "K/docs/d.md": "doc nova"}))

    def tearDown(self):
        self.tmp.cleanup()
        self.zdir.cleanup()

    def old_kit_intact(self):
        self.assertEqual((self.root / "launcher" / "a.py").read_text(), "velho a")
        self.assertEqual((self.root / "launcher" / "b.py").read_text(), "velho b")
        self.assertFalse((self.root / "launcher" / "novo").exists())
        self.assertFalse((self.root / "docs" / "d.md").exists())
        self.assertFalse((self.root / updater.STAGE_DIR).exists())
        self.assertFalse((self.root / updater.BACKUP_DIR).exists())

    def test_success_leaves_no_leftovers(self):
        got = updater.apply_zip(self.zip, self.root, kit=True)
        self.assertEqual(sorted(got), ["docs/d.md", "launcher/a.py", "launcher/b.py", "launcher/novo/c.py"])
        self.assertEqual((self.root / "launcher" / "a.py").read_text(), "novo a")
        self.assertEqual((self.root / "launcher" / "novo" / "c.py").read_text(), "so no novo")
        self.assertFalse((self.root / updater.STAGE_DIR).exists())
        self.assertFalse((self.root / updater.BACKUP_DIR).exists())

    def test_disk_full_while_extracting_touches_nothing(self):
        real, n = updater.shutil.copyfileobj, [0]

        def full(src, dst, *a):
            n[0] += 1
            if n[0] == 3:
                raise OSError(28, "No space left on device")
            return real(src, dst, *a)
        with mock.patch.object(updater.shutil, "copyfileobj", full), self.assertRaises(OSError):
            updater.apply_zip(self.zip, self.root, kit=True)
        self.old_kit_intact()

    def test_failure_in_the_middle_of_the_swap_goes_back(self):
        real = updater._replace

        def flaky(src, dst, *a, **k):
            if Path(dst).name == "b.py" and updater.STAGE_DIR.split("/")[-1] in str(src):
                raise PermissionError("antivirus segurando")
            return real(src, dst, *a, **k)
        with mock.patch.object(updater, "_replace", flaky), self.assertRaises(updater.CheckError) as e:
            updater.apply_zip(self.zip, self.root, kit=True)
        self.assertEqual(e.exception.msg, updater.ROLLED_BACK)
        self.assertIn("antivirus", e.exception.detail)
        self.old_kit_intact()

    def test_interrupted_swap_is_undone_when_the_launcher_opens(self):
        bdir = self.root / updater.BACKUP_DIR                        # luz caiu: a.py ja trocado, c.py ja criado
        (bdir / "launcher").mkdir(parents=True)
        (self.root / "launcher" / "a.py").replace(bdir / "launcher" / "a.py")
        (self.root / "launcher" / "a.py").write_text("novo a")
        (self.root / "launcher" / "novo").mkdir()
        (self.root / "launcher" / "novo" / "c.py").write_text("so no novo")
        (self.root / updater.STAGE_DIR / "launcher").mkdir(parents=True)
        (self.root / updater.STAGE_DIR / "launcher" / "b.py").write_text("novo b")
        (bdir / updater.JOURNAL).write_text(json.dumps({
            "files": [["launcher/a.py", True], ["launcher/novo/c.py", False], ["launcher/b.py", True],
                      ["docs/d.md", False]], "dirs": ["docs", "launcher/novo"]}))
        self.assertTrue(updater.recover(self.root))
        self.old_kit_intact()
        self.assertFalse(updater.recover(self.root))                  # de novo: nada a fazer

    def test_reserved_paths_are_refused(self):
        bad = Path(self.zdir.name) / "bad.zip"
        bad.write_bytes(make_zip({"K/user/atualizacao_velho/troca.json": "{}"}))
        with self.assertRaises(ValueError):
            updater.apply_zip(bad, self.root)
        self.old_kit_intact()


class FakeChannels(FakeGitHub):
    """T-656: release publica `stable` em /releases/latest + a lista /releases?per_page=10 com pre-lancamentos e um rascunho."""

    def __init__(self, stable, pres, draft="v9.9.9"):
        super().__init__(stable, kit_zip(stable[1:]))
        listing = [self._rel(draft, draft=True)]
        for tag in pres:
            z = kit_zip(tag[1:])
            name = f"LBPKartingPort_kit_v{tag[1:]}.zip"
            sums = f"{hashlib.sha256(z).hexdigest()}  {name}\n".encode()
            base = f"{self.API}/dono/port/releases/download/{tag}"
            self.files[f"/dono/port/releases/download/{tag}/{name}"] = z
            self.files[f"/dono/port/releases/download/{tag}/SHA256SUMS.txt"] = sums
            listing.append({"tag_name": tag, "prerelease": True, "draft": False, "assets": [
                {"name": name, "size": len(z), "browser_download_url": f"{base}/{name}"},
                {"name": "SHA256SUMS.txt", "size": len(sums), "browser_download_url": f"{base}/SHA256SUMS.txt"}]})
        listing.append(json.loads(self.files["/repos/dono/port/releases/latest"]))
        self.files["/repos/dono/port/releases?per_page=10"] = json.dumps(listing).encode()

    @staticmethod
    def _rel(tag, draft=False):
        return {"tag_name": tag, "prerelease": False, "draft": draft, "assets": []}


class CanalExperimentalTests(unittest.TestCase):
    """T-392: canal Normal (padrao, /releases/latest) x Experimental (so com launcher/experimental.on)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "launcher").mkdir()
        (self.root / "user").mkdir()
        self.ini = self.root / "port_settings.ini"
        self.version("0.1.1")
        self.ini.write_text(f"[atualizacao]\napi = {FakeGitHub.API}\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def version(self, v):
        (self.root / "launcher" / "release.json").write_text('{"version": "%s", "repo": "dono/port"}' % v, encoding="utf-8")

    def activate(self, canal="experimental", flag=True):
        if flag:
            (self.root / "launcher" / updater.EXPERIMENTAL_FLAG).write_text("", encoding="utf-8")
        self.assertTrue(updater.set_channel(canal, self.root))

    def check(self, gh):
        return updater.check_latest(self.root, opener=gh)

    def test_version_order(self):
        pv = updater.parse_version
        self.assertLess(pv("0.1.2-exp1"), pv("0.1.2"))
        self.assertLess(pv("0.1.2-exp1"), pv("0.1.2-exp2"))
        self.assertLess(pv("0.1.2-exp2"), pv("0.1.2"))
        self.assertLess(pv("0.1.1"), pv("0.1.2-exp1"))
        self.assertLess(pv("v0.1.2"), pv("0.4.7-exp1"))
        self.assertEqual(pv("0.1.1"), (0, 1, 1))
        self.assertEqual(updater.ver_str(pv("v0.1.2-exp12")), "0.1.2-exp12")
        for bad in ("0.1.2-beta", "0.1.2-exp1x", "0.4"):
            with self.assertRaises(ValueError):
                pv(bad)

    def test_normal_channel_rejects_wrong_latest(self):
        """codex #10454: se /releases/latest vier com pre-lancamento (resposta errada), o canal Normal nao oferece."""
        pv = updater.parse_version
        self.assertFalse(updater.is_newer(pv("0.1.2-exp2"), pv("0.1.1"), "normal"))
        self.assertTrue(updater.is_newer(pv("0.1.2-exp2"), pv("0.1.1"), "experimental"))
        self.assertTrue(updater.is_newer(pv("0.1.1"), pv("0.1.2-exp1"), "normal"))
        gh = FakeChannels("v0.1.1", ["v0.1.2-exp2"])
        lat = json.loads(gh.files["/repos/dono/port/releases/latest"])
        lat["prerelease"] = True
        gh.files["/repos/dono/port/releases/latest"] = json.dumps(lat).encode()
        with self.assertRaises(ValueError):                              # o normal recusa um /latest que venha como pre-lancamento
            updater.latest_release(gh.API, "dono/port", opener=gh, web="")
        self.assertEqual(updater.latest_release(gh.API, "dono/port", opener=gh, web="", chan="experimental")["tag_name"], "v0.1.2-exp2")

    def test_normal_channel_ignores_prereleases(self):
        gh = FakeChannels("v0.1.1", ["v0.1.2-exp2"])
        info = self.check(gh)
        self.assertEqual((info["tag"], info["newer"], info["channel"]), ("v0.1.1", False, "normal"))
        self.assertIn(f"{FakeGitHub.API}/repos/dono/port/releases/latest", gh.asked)   # Karting: o normal le so o /latest (o GitHub nunca poe pre-lancamento nele)

    def test_exp_channel_gets_newest_and_skips_drafts(self):
        self.activate("experimental")
        gh = FakeChannels("v0.1.1", ["v0.1.2-exp1", "v0.1.2-exp2"])
        info = self.check(gh)
        self.assertEqual((info["tag"], info["newer"], info["channel"]), ("v0.1.2-exp2", True, "experimental"))

    def test_exp_channel_applies_prerelease_zip(self):
        self.activate("experimental")
        done, msg, rebuild = updater.run(self.root, log=lambda s: None, opener=FakeChannels("v0.1.1", ["v0.1.2-exp2"]))
        self.assertEqual(done, ["v0.1.2-exp2"])
        self.assertEqual(updater.installed_version(self.root / "launcher" / "release.json"), "0.1.2-exp2")
        done2, msg2, _ = updater.run(self.root, log=lambda s: None, opener=FakeChannels("v0.1.1", ["v0.1.2-exp2"]))
        self.assertEqual(done2, [])

    def test_ini_says_exp_but_no_flag_file_means_normal(self):
        self.activate("experimental", flag=False)
        self.assertFalse(updater.experimental_enabled(self.root))
        self.assertEqual(updater.channel(self.root), "normal")
        gh = FakeChannels("v0.1.1", ["v0.1.2-exp2"])
        self.assertEqual(self.check(gh)["tag"], "v0.1.1")
        self.assertIn(f"{FakeGitHub.API}/repos/dono/port/releases/latest", gh.asked)   # Karting: o normal le so o /latest (o GitHub nunca poe pre-lancamento nele)

    def test_set_channel_keeps_the_rest_of_the_ini(self):
        self.activate("experimental")
        self.assertEqual(updater.channel(self.root), "experimental")
        self.assertIn("api = ", self.ini.read_text(encoding="utf-8"))
        updater.set_channel("normal", self.root)
        self.assertEqual(updater.channel(self.root), "normal")

    def test_back_to_normal_offers_the_older_public_release(self):
        self.version("0.1.2-exp1")
        self.activate("normal")
        info = self.check(FakeChannels("v0.1.1", ["v0.1.2-exp1"]))
        self.assertEqual((info["tag"], info["newer"]), ("v0.1.1", True))
        self.activate("experimental")                  # ja no experimental: a 0.1.1 nao e oferecida
        self.assertFalse(self.check(FakeChannels("v0.1.1", ["v0.1.2-exp1"]))["newer"])
        self.version("0.1.1")                          # quem esta na publica nao recebe "volta" nenhuma no canal normal
        self.activate("normal")
        self.assertFalse(self.check(FakeChannels("v0.1.1", ["v0.1.2-exp1"]))["newer"])
        self.version("0.1.2-exp1")
        done, _m, _r = updater.run(self.root, log=lambda s: None, opener=FakeChannels("v0.1.1", ["v0.1.2-exp1"]))
        self.assertEqual(done, ["v0.1.1"])             # reinstala a publica por cima
        self.assertEqual(updater.installed_version(self.root / "launcher" / "release.json"), "0.1.1")

    def test_exp_channel_web_plan_b_uses_the_atom_feed(self):
        self.activate("experimental")
        atom = ('<feed><entry><link href="https://github.com/dono/port/releases/tag/v0.1.2-exp2"/></entry>'
                '<entry><link href="https://github.com/dono/port/releases/tag/v0.1.1"/></entry></feed>').encode()

        def opener(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else req
            if "api.github.com" in url:
                raise urllib.error.HTTPError(url, 403, "limit", {}, None)
            self.assertTrue(url.endswith("/dono/port/releases.atom"), url)
            return FakeServer({"/x": atom})("8790/x")
        rel = updater.latest_release(updater.GITHUB_API, "dono/port", opener=opener, chan="experimental")
        self.assertEqual(rel["tag_name"], "v0.1.2-exp2")
        self.assertEqual(rel["assets"][0]["name"], "LBPKartingPort_kit_v0.1.2-exp2.zip")

    def test_karting_asset_name_and_no_repo_hides_selector(self):
        """Karting: release.json sem repo = sem seletor e sem atualizacao; versao -exp pede o anexo -exp."""
        self.assertFalse(updater.has_repo(self.root, self.root / "nao_existe.ini", {"repo": ""}))
        self.assertTrue(updater.has_repo(self.root, self.root / "nao_existe.ini", {"repo": "dono/port"}))
        rel = {"tag_name": "v0.1.2-exp1", "assets": [
            {"name": "LBPKartingPort_kit_v0.1.2-exp1.zip", "size": 1, "browser_download_url": f"{FakeGitHub.API}/dono/port/releases/download/v0.1.2-exp1/LBPKartingPort_kit_v0.1.2-exp1.zip"},
            {"name": "SHA256SUMS.txt", "size": 1, "browser_download_url": f"{FakeGitHub.API}/dono/port/releases/download/v0.1.2-exp1/SHA256SUMS.txt"}]}
        z, _ = updater.pick_assets(rel, FakeGitHub.API, "dono/port")
        self.assertEqual(z["name"], "LBPKartingPort_kit_v0.1.2-exp1.zip")

    def test_installed_exp_makes_the_selector_available_and_starts_experimental(self):
        self.version("0.1.2-exp1")
        self.assertTrue(updater.experimental_enabled(self.root))
        self.assertEqual(updater.channel(self.root), "experimental")


if __name__ == "__main__":
    unittest.main()
