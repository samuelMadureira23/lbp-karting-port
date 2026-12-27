"""Testes da edição de disco (T-484), sem rede e sem nada do jogo: o disco, os pacotes e o EBOOT são de mentira.

python -I launcher/test_disco.py
LBPK_TEST_DISCO=<ISO ou pasta> python -I launcher/test_disco.py    (+ índice e 1º bloco do disco de verdade, só leitura)
"""
import hashlib
import os
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import core  # noqa: E402
import disco  # noqa: E402
import sony_update as su  # noqa: E402

SCEA = "PS3_GAME/USRDIR/DATA/SCEA/"


def sfo(code, ver, cat="DG"):
    return su.make_sfo(code, ver)


def make_iso(files):
    """ISO9660 mínima com Joliet; o BIGINSTALL.BIN sai em dois pedaços, como no disco de verdade."""
    sec = disco.SEC
    tree = {}
    for name, data in files.items():
        *dirs, leaf = name.split("/")
        d = tree
        for x in dirs:
            d = d.setdefault(x, {})
        d[leaf] = data
    dirs = []

    def walk(d):
        dirs.append(d)
        for v in d.values():
            if isinstance(v, dict):
                walk(v)
    walk(tree)
    at = {id(d): 20 + i for i, d in enumerate(dirs)}                  # um setor por pasta
    body, lba = b"", 20 + len(dirs)

    def rec(name, pos, size, flag):
        n = 33 + len(name)
        n += n % 2
        return (bytes([n, 0]) + struct.pack("<I", pos) + struct.pack(">I", pos) + struct.pack("<I", size) + struct.pack(">I", size)
                + b"\0" * 7 + bytes([flag]) + b"\0" * 6 + bytes([len(name)]) + name).ljust(n, b"\0")
    out = []
    for d in dirs:
        b = rec(b"\0", at[id(d)], sec, 2) + rec(b"\1", 20, sec, 2)
        for k, v in d.items():
            if isinstance(v, dict):
                b += rec(k.encode("utf-16-be"), at[id(v)], sec, 2)
                continue
            nm = (k + ";1").encode("utf-16-be")
            parts = [v[:sec], v[sec:]] if k == disco.BIG and len(v) > sec else [v]
            for i, p in enumerate(parts):
                b += rec(nm, lba, len(p), 0x80 if i + 1 < len(parts) else 0)
                body += p.ljust(-(-len(p) // sec) * sec, b"\0")
                lba += -(-len(p) // sec)
        assert len(b) <= sec
        out.append(b.ljust(sec, b"\0"))
    vd = bytes([2]) + b"CD001\1" + b"\0" * 81 + b"%/E"
    vd = vd.ljust(156, b"\0") + rec(b"\0", 20, sec, 2)
    end = b"\xffCD001\1"
    return b"\0" * 16 * sec + vd.ljust(sec, b"\0") + end.ljust(3 * sec, b"\0") + b"".join(out) + body


def pmcq(data, full):
    return struct.pack("<4sHHII2Q", b"PMCQ", 1, 1, 64, 1, 64 + len(data), full).ljust(64, b"\0") + data


def big_and_desc():
    """Três arquivos em dois blocos: o 1º comprimido (com sobra no fim, como o último do disco), o 2º guardado sem compressão."""
    a, b, c = b"abcdefgh" + b"cdefg" + b"X" + b"cdefg" + b"Y" * 9, b"arquivo que passa de um bloco", b""
    comp = bytes([7]) + b"abcdefgh" + bytes([4 << 5, 6]) + bytes([0]) + b"X" + bytes([0x20])       # repete o par 0 (6, 5): 'hcdef'
    z = b"abcdefgh" + b"cdefg" + b"X"
    z += z[-6:-1]
    a = z + b"Y" * 9
    comp += bytes([0]) + b"Y" + bytes([7 << 5, 1, 7])                                              # forma longa, distância 1
    comp += bytes([9]) + b[:10] + bytes([1]) + b"\0\0"
    full, used = len(a) + 12, len(a) + 10
    k1 = pmcq(comp, full)
    big = k1 + b[10:]
    fr = lambda name, size, key: (lambda n: struct.pack(">4I", disco.FILE_MAGIC, 24 + len(n), 24 + len(n), 0)
                                  + struct.pack(">2Q2I", 1, size, key, len(name) + 1) + n)((name.encode() + b"\0").ljust(-(-(len(name) + 1) // 4) * 4, b"\0"))
    br = lambda pos, op, co, parts: struct.pack(">4I", disco.BLOCK_MAGIC, 40 + 28 * len(parts), 0, 0) \
        + struct.pack(">4Q2I", pos, op, co, 0, 1, len(parts)) + b"".join(struct.pack(">3QI", *p) for p in parts)
    desc = struct.pack(">4I", disco.DESC_MAGIC, 56, 56, 0) + struct.pack(">2Q", used + len(b) - 10, len(big)) + b"\0" * 40
    desc += fr("DATA\\A.TXT", len(a), 11) + fr("DATA\\ROM\\B.BIN", len(b), 22) + fr("DATA\\VAZIO.DAT", 0, 33)
    desc += br(0, used, len(k1), [(len(a), 0, 0, 11), (10, len(a), 0, 22)]) + br(len(k1), len(b) - 10, 0, [(len(b) - 10, 0, 10, 22)])
    return big, desc, {"USRDIR/DATA/A.TXT": a, "USRDIR/DATA/ROM/B.BIN": b, "USRDIR/DATA/VAZIO.DAT": c}


def disc_files(code=core.DISC):
    big, desc, inside = big_and_desc()
    loose = {"PARAM.SFO": sfo(code, "01.00"), "ICON0.PNG": b"png", "USRDIR/EBOOT.BIN": b"SCE\0eboot 1.00", "USRDIR/DATA/SOLTO.DAT": b"s" * 5000}
    files = {"PS3_GAME/" + k: v for k, v in loose.items()}
    files.update({SCEA + disco.BIG: big, SCEA + disco.DESC: desc, "PS3_GAME/LICDIR/LIC.DAT": b"\0" * 65536, "PS3_DISC.SFB": b"x"})
    return files, dict(loose, **inside)


class Disco(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lbpk_d_"))
        self.user = self.tmp / "user"
        p = patch.object(core, "USER_DIR", self.user)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def iso(self, files, name="jogo.iso"):
        d = self.tmp / "isos"
        d.mkdir(exist_ok=True)
        (d / name).write_bytes(make_iso(files))
        return d / name

    def folder(self, files):
        d = self.tmp / "disco"
        for k, v in files.items():
            (d / k).parent.mkdir(parents=True, exist_ok=True)
            (d / k).write_bytes(v)
        return d

    def updates(self, folder, versions=("01.19", "01.20", "01.21")):
        """Pacotes de atualização de mentira + a referência que os conhece."""
        ref = {"elf_sha256": "0" * 64, "disco": {"title": core.DISC, "content_id": f"UP9000-{core.DISC}_00-UFGLBPKARTING001",
                                                "elf_sha256": "1" * 64, "update_pkgs": []}}
        folder.mkdir(parents=True, exist_ok=True)
        for v in versions:
            b = su.make_pkg({"PARAM.SFO": sfo(core.DISC, v), "USRDIR/EBOOT.BIN": b"SCE\0eboot " + v.encode(),
                             "USRDIR/DATA/A.TXT": b"da " + v.encode()}, content_id=ref["disco"]["content_id"])
            p = folder / f"UP9000-{core.DISC}_00-UFGLBPKARTING001-A{v.replace('.', '')}-V0100-PE.pkg"
            p.write_bytes(b)
            if v <= core.TARGET:
                ref["disco"]["update_pkgs"].append({"version": v, "size": len(b), "sha1": hashlib.sha1(b).hexdigest()})
        return ref

    def prepare(self, found, ref, **kw):
        steps, log = {}, []
        with patch.object(core, "decrypt_eboot", side_effect=lambda e, rap, dest, ref, prog: (Path(e).read_bytes(), rap)[0] and ref["disco"]["elf_sha256"]) as dec, \
                patch.object(core, "_montar_steps"), patch.object(core, "_shaders_step"), patch.object(su, "free_gb", return_value=99):
            st = core.prepare(found, log=log.append, ref=ref, step=steps.__setitem__, **kw)
        return st, steps, dec, log

    def test_unpack(self):
        """Cada forma do código: soltos, cópia curta, repetição do anel, forma longa e cópia que se sobrepõe."""
        self.assertEqual(disco.unpack(bytes([2]) + b"abc" + bytes([2 << 5, 3, 0x20, 7 << 5, 1, 5]), 3 + 3 + 3 + 6), b"abcabcabccccccc")
        for ruim, n in ((bytes([2]) + b"ab", 3), (bytes([0]) + b"a" + bytes([2 << 5, 9]), 4), (bytes([0x25]), 3), (bytes([0]) + b"ab", 1)):
            with self.assertRaises(disco.DiscError):
                disco.unpack(ruim, n)

    def test_iso_e_pasta_dao_a_mesma_pasta(self):
        files, want = disc_files()
        for i, src in enumerate((self.iso(files), self.folder(files))):
            out = self.tmp / f"saida{i}"
            with disco.Disco(src) as d:
                n = d.install(out)
            got = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}
            self.assertEqual(got, want)
            self.assertEqual(n, len(want) - 1)                       # o vazio não tem pedaço
            self.assertFalse((out / "LICDIR").exists())

    def test_o_que_a_pessoa_pode_escolher(self):
        files, _w = disc_files()
        iso, d = self.iso(files), self.folder(files)
        for escolha, origem in ((iso, iso), (iso.parent, iso), (d, d), (d / "PS3_GAME", d)):
            self.assertEqual(core.find_disc(escolha), (origem, None))
            found = core.discover(game_dir=escolha, rap_path=self.tmp / "LIC.rap", roots=[])
            self.assertEqual((found["disc"], found["games"], found["raps"], found["why"]), (origem, [], [], {}))

    def test_iso_criptografada_e_estragada(self):
        import i18n
        files, _w = disc_files()
        self.iso(dict(files, **{"PS3_GAME/USRDIR/EBOOT.BIN": os.urandom(64)}), "fechada.iso")
        found = core.discover(game_dir=self.tmp / "isos", roots=[])
        self.assertNotIn("disc", found)
        self.assertIn("criptografia do disco", found["why"]["game"])
        self.assertIn("disc encryption", i18n._t_motor(found["why"]["game"].molde))
        p = self.iso(files)
        b = p.read_bytes()
        for corte in (b[:len(b) // 2], b[:disco.SEC * 17], b"nada" * 9000):
            p.write_bytes(corte)
            disc, why = core.find_disc(p)
            self.assertIsNone(disc)
            self.assertTrue(why)

    def test_disco_de_outra_edicao(self):
        for src in (self.iso(disc_files("BCES01422")[0]), self.folder(disc_files("BCES01422")[0])):
            why = core.discover(game_dir=src, roots=[])["why"]["game"]
            self.assertIn("BCES01422 (disco, Europa)", why)
            self.assertIn(core.DISC, why)

    def test_nome_no_indice_nao_sai_da_pasta(self):
        _b, desc, _i = big_and_desc()
        with self.assertRaises(disco.DiscError):
            disco.parse_desc(desc.replace(b"DATA\\ROM\\B.BIN", b"..\\\\\\ROM\\B.BIN"))

    def test_preparar_do_disco(self):
        """Do disco à 1.20 sem .rap: a 1.21 fica de fora, o EBOOT decriptado é o da 1.20 e uma 2ª vez não monta de novo."""
        files, want = disc_files()
        iso = self.iso(files)
        ref = self.updates(iso.parent / "updates")
        found = core.discover(game_dir=iso, roots=[])
        self.assertEqual([v for v, _p in found["pkgs"]["updates"]], ["01.19", "01.20"])
        st, steps, dec, _log = self.prepare(found, ref)
        g = core.disc_dest()
        self.assertEqual((st["game_dir"], st["elf_sha256"], st["rap"], steps["licenca"]), (str(g), "1" * 64, "", "skip"))
        self.assertEqual(dec.call_args.args[:2], (g / "USRDIR" / "EBOOT.BIN", None))
        self.assertEqual((g / "USRDIR/EBOOT.BIN").read_bytes(), b"SCE\0eboot 01.20")
        self.assertEqual((g / "USRDIR/DATA/A.TXT").read_bytes(), b"da 01.20")
        self.assertEqual((g / "USRDIR/DATA/ROM/B.BIN").read_bytes(), want["USRDIR/DATA/ROM/B.BIN"])
        self.assertTrue(core.known_elf(st["elf_sha256"], ref))
        for again in (core.discover(game_dir=iso, roots=[]), core.discover(game_dir=g, roots=[])):
            with patch.object(core, "install_from_disc", side_effect=AssertionError("já estava montado")):
                self.assertEqual(self.prepare(again, ref)[0]["game_dir"], str(g))

    def test_atualizacao_que_falta_ou_estragada(self):
        files, _w = disc_files()
        iso = self.iso(files)
        ref = self.updates(iso.parent)
        ups = sorted(iso.parent.glob("*.pkg"))
        with open(ups[1], "r+b") as f:                               # 01.20 com um byte trocado
            f.seek(300)
            f.write(b"\xff\xfe")
        with self.assertRaises(core.LaunchError) as e:
            self.prepare(core.discover(game_dir=iso, roots=[]), ref)
        self.assertIn("incompleto ou estragado", str(e.exception))
        ups[1].unlink()
        with self.assertRaises(core.LaunchError):                    # falta a 01.20 e ninguém autorizou baixar
            self.prepare(core.discover(game_dir=iso, roots=[]), ref)
        calls = []
        with patch.object(su, "plan", side_effect=lambda **k: (calls.append(k["title"]), (["p"], 5, True))[1]), \
                patch.object(su, "install", side_effect=AssertionError("não pode baixar sem o sim")):
            with self.assertRaises(core.LaunchError):
                self.prepare(core.discover(game_dir=iso, roots=[]), ref, sony=lambda *_: False)
        self.assertEqual(calls, [core.DISC])

    def test_atualizacao_da_sony_simulada(self):
        """Com o 'sim', o que veio da Sony entra por cima da pasta montada."""
        files, _w = disc_files()
        ref = self.updates(self.tmp / "x")

        def fake(chain, root, log, ref, title):
            self.assertEqual(title, core.DISC)
            d = Path(root) / title
            (d / "USRDIR" / "DATA").mkdir(parents=True)
            (d / "PARAM.SFO").write_bytes(sfo(core.DISC, "01.20"))
            (d / "USRDIR/EBOOT.BIN").write_bytes(b"SCE\0sony")
            (d / "USRDIR/DATA/NOVO.DAT").write_bytes(b"n")
            return d
        with patch.object(su, "plan", return_value=(["p"], 5, True)), patch.object(su, "install", side_effect=fake):
            st = self.prepare(core.discover(game_dir=self.iso(files), roots=[]), ref, sony=lambda *_: True)[0]
        g = Path(st["game_dir"])
        self.assertEqual((g / "USRDIR/EBOOT.BIN").read_bytes(), b"SCE\0sony")
        self.assertTrue((g / "USRDIR/DATA/NOVO.DAT").is_file() and (g / "USRDIR/DATA/SOLTO.DAT").is_file())

    def test_pasta_de_atualizacao_do_rpcs3_nao_e_o_jogo(self):
        """dev_hdd0/game/BCUS98254 do RPCS3 só tem as atualizações: não pode passar por jogo inteiro."""
        g = self.tmp / core.DISC
        (g / "USRDIR" / "DATA").mkdir(parents=True)
        (g / "USRDIR" / "EBOOT.BIN").write_bytes(b"x")
        (g / "PARAM.SFO").write_bytes(sfo(core.DISC, "01.20"))
        self.assertFalse(core.game_info(g)[0])

    def test_edicao_digital_nao_muda(self):
        """Com a digital na pasta, o disco montado não entra no lugar dela."""
        g = self.tmp / core.TITLE
        (g / "USRDIR" / "DATA").mkdir(parents=True)
        (g / "USRDIR" / "EBOOT.BIN").write_bytes(b"x")
        (g / "PARAM.SFO").write_bytes(sfo(core.TITLE, core.TARGET))
        found = core.discover(game_dir=g, roots=[])
        self.assertEqual((found["games"], found["why"], "disc" in found), ([g], {}, False))

    def test_tela(self):
        from types import SimpleNamespace
        from unittest import mock
        import launcher
        me = SimpleNamespace(rows={k: mock.Mock() for k in ("game", "lic", "pkgs")}, prep_why=mock.Mock(), prep_head=mock.Mock(),
                             prep_btn=mock.Mock(), busy=False, step_state={}, prep_ready=lambda: False, paint=mock.Mock())
        iso = self.iso(disc_files()[0])
        self.updates(iso.parent)
        launcher.Launcher._prep_show(me, core.discover(game_dir=iso, roots=[]))
        txt = {k: me.rows[k].config.call_args.kwargs["text"] for k in me.rows}
        self.assertTrue(txt["game"].endswith(f"({launcher.t('disco')})"), txt)
        self.assertEqual((txt["lic"], txt["pkgs"]), (launcher.t("não precisa (disco)"), launcher.t("{u} atualizações").format(u=2)))
        me.prep_why.grid_remove.assert_called_once()


@unittest.skipUnless(os.environ.get("LBPK_TEST_DISCO"), "disco de verdade: LBPK_TEST_DISCO=<ISO ou pasta>")
class Real(unittest.TestCase):
    def test_indice_e_primeiro_bloco(self):
        with disco.Disco(os.environ["LBPK_TEST_DISCO"]) as d:
            self.assertEqual((len(d.files), len(d.blocks)), (5845, 212))
            self.assertEqual(len(next(d.pieces())[3]), 0x13DD)


if __name__ == "__main__":
    unittest.main(verbosity=1)
