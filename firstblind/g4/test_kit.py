"""Self-test of firstblind/g4/kit.py on made-up small archives: a good one, and each refusal once. No MATLAB. Python 3 stdlib;
python3 -I -B firstblind/g4/test_kit.py"""
import hashlib
import importlib.util
import io
import pathlib
import subprocess
import sys
import tarfile
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("g4_kit", HERE / "kit.py")
kit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kit)
words = kit.words

FOLDERS = [x for fs in words.LANES.values() for x in fs]
sha = lambda data: hashlib.sha256(data).hexdigest()


def member(name, kind=tarfile.REGTYPE, link=""):
    m = tarfile.TarInfo(name)
    m.type, m.linkname = kind, link
    return m


class Take(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        self.files = {f"{x}/{n}": f"{x} {n}".encode() for x in FOLDERS for n in kit.PUBLIC}
        self.rows = {**{p: sha(d) for p, d in self.files.items()}, "few/expect.json": "e" * 64, "cases.json": "c" * 64}

    def archive(self, extra=(), text=None):
        """Writes the archive and its kit file; EXTRA: further members (TarInfo, bytes); TEXT: another MANIFEST.txt"""
        manifest = ("".join(f"{d}  {p}\n" for p, d in sorted(self.rows.items())) if text is None else text).encode()
        path = self.dir / "g4-1-smoke.tar.gz"
        with tarfile.open(path, "w:gz") as tar:
            for name, data in [("MANIFEST.txt", manifest), *self.files.items()]:
                m = member(name)
                m.size = len(data)
                tar.addfile(m, io.BytesIO(data))
            for m, data in extra:
                m.size = len(data)
                tar.addfile(m, io.BytesIO(data))
        self.commit(sha(manifest), sha(path.read_bytes()))
        return path

    def commit(self, manifest, archive):
        (self.dir / "SMOKE").write_text(f"kit\tsmoke\nseed\t7\nmanifest\t{manifest}\ndraws\t20\narchive\t{archive}\ntag\tg4-1-smoke\n")

    def take(self, path, lane="1R"):
        return kit.take(path, self.dir / "SMOKE", lane, self.dir / "work")

    def refused(self, why, path):
        with self.assertRaises(SystemExit) as caught:
            self.take(path)
        self.assertIn(why, str(caught.exception))
        self.assertFalse((self.dir / "work" / "lane").exists())               # nothing is ready for MATLAB
        self.assertFalse((self.dir / "outside").exists())

    def test_a_good_archive_leaves_the_lanes_folders_only(self):
        for lane in words.LANES:
            with self.subTest(lane):
                self.assertEqual(self.take(self.archive(), lane), 70)
                work = self.dir / "work"
                got = {p.relative_to(work).as_posix(): p.read_bytes() for p in work.rglob("*") if p.is_file()}
                self.assertEqual(got, {f"lane/{p}": d for p, d in self.files.items() if p.rsplit("/", 1)[0] in words.LANES[lane]})
                (self.dir / "work").rename(self.dir / f"done-{lane}")

    def test_folders_in_the_archive_are_fine_and_an_empty_one_is_not(self):
        self.assertEqual(self.take(self.archive([(member("n268", tarfile.DIRTYPE), b""), (member("n268/nr", tarfile.DIRTYPE), b"")])), 70)
        (self.dir / "work").rename(self.dir / "done")
        self.refused("an empty folder: n268/zz", self.archive([(member("n268/zz", tarfile.DIRTYPE), b"")]))

    def test_another_archive(self):
        path = self.archive()
        self.commit("a" * 64, "b" * 64)
        self.refused("the archive has the sha256", path)
        self.refused("there is no archive", self.dir / "none.tar.gz")

    def test_a_broken_archive(self):
        path = self.archive()
        data = path.read_bytes()
        path.write_bytes(data[:len(data) // 2])
        self.commit("a" * 64, sha(path.read_bytes()))
        self.refused("can't be unpacked", path)

    def test_an_absolute_path(self):
        self.refused("an absolute path", self.archive([(member(str(self.dir / "outside")), b"x")]))

    def test_a_path_with_two_dots(self):
        self.refused("a path with ..", self.archive([(member("few/../../../outside"), b"x")]))

    def test_links(self):
        self.refused("a link", self.archive([(member("few/a", tarfile.SYMTYPE, "../../outside"), b"")]))
        (self.dir / "work").rename(self.dir / "done")
        self.refused("a link", self.archive([(member("few/a", tarfile.LNKTYPE, "MANIFEST.txt"), b"")]))

    def test_devices(self):
        for i, form in enumerate((tarfile.CHRTYPE, tarfile.BLKTYPE, tarfile.FIFOTYPE)):
            self.refused("neither a file nor a folder", self.archive([(member("few/a", form), b"")]))
            (self.dir / "work").rename(self.dir / f"done{i}")

    def test_a_name_that_is_not_plain(self):
        for i, name in enumerate(("./few/a", "few/a b", "few//a")):
            self.refused("a name that is not plain", self.archive([(member(name), b"x")]))
            (self.dir / "work").rename(self.dir / f"done{i}")

    def test_a_name_twice(self):
        self.refused("holds few/g4fn.bin twice", self.archive([(member("few/g4fn.bin"), b"x")]))

    def test_too_large(self):
        self.addCleanup(setattr, kit, "MAX_BYTES", kit.MAX_BYTES)
        path = self.archive()
        kit.MAX_BYTES = 100
        self.refused("unpacks to more than 100 bytes", path)

    def test_another_manifest(self):
        path = self.archive()
        self.commit("a" * 64, sha(path.read_bytes()))
        self.refused("MANIFEST.txt has the sha256", path)

    def test_a_malformed_manifest(self):
        good = "".join(f"{d}  {p}\n" for p, d in sorted(self.rows.items()))
        for i, (text, why) in enumerate(((good[:-1], "newline"), ("", "is empty"), (good.replace("  few/", " few/"), "malformed"), (good + good, "repeats a path"),
                                         (good + "a" * 64 + "  ../x\n", "malformed"), (good + "a" * 64 + "  /x\n", "malformed"))):
            with self.subTest(why):
                self.refused(why, self.archive(text=text))
                (self.dir / "work").rename(self.dir / f"done{i}")

    def test_no_line_for_a_private_name(self):
        del self.rows["cases.json"]
        self.refused("has no line for cases.json", self.archive())

    def test_a_private_file_in_the_archive(self):
        self.refused("holds a private file: few/expect.json", self.archive([(member("few/expect.json"), b"x")]))
        (self.dir / "work").rename(self.dir / "done")
        self.refused("holds a private file: n268/nr/cases.json", self.archive([(member("n268/nr/cases.json"), b"x")]))

    def test_a_missing_file(self):
        del self.files["n379/cz/g4fn.bin"]                                    # a file of the other lane counts too
        self.refused("a file of the manifest is missing: n379/cz/g4fn.bin", self.archive())

    def test_a_further_file(self):
        self.refused("that the manifest doesn't list: few/notes.txt", self.archive([(member("few/notes.txt"), b"x")]))

    def test_a_changed_file(self):
        self.files["n379/cz/g4fn.bin"] += b"."
        self.refused("another sha256 than the manifest says: n379/cz/g4fn.bin", self.archive())

    def test_a_kit_with_other_folders(self):
        for p in ("few/more.json", "new/g4fn.json"):
            self.files[p] = b"x"
            self.rows[p] = sha(b"x")
            self.refused(f"of every step folder: {p}", self.archive())
            (self.dir / "work").rename(self.dir / p.replace("/", "-"))
            del self.files[p], self.rows[p]

    def test_pending_values_stop_it_too(self):
        path = self.archive()
        self.commit("PENDING", "b" * 64)
        self.refused("still says PENDING for manifest", path)

    def test_the_command_fails_with_one_line(self):
        path = self.archive()
        self.commit("a" * 64, "b" * 64)
        r = subprocess.run([sys.executable, "-I", "-B", str(HERE / "kit.py"), "take", str(path), str(self.dir / "SMOKE"), "1R", str(self.dir / "work")],
                           capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr.count("\n")), (1, "", 1))
        self.assertIn("not the committed", r.stderr)


if __name__ == "__main__":
    unittest.main()
