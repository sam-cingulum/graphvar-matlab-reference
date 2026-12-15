"""Tests of firstblind/g2/words.py (fabricated trees only). Python 3 stdlib; python3 -I -B firstblind/g2/test_words.py"""
import hashlib
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import words  # noqa: E402


class WordsTests(unittest.TestCase):
    def setUp(self):
        base = pathlib.Path(os.environ.get("TMPDIR") or HERE)
        self.dir = pathlib.Path(tempfile.mkdtemp(dir=base))
        self.results = self.dir / "results"
        files = {"n268/c/construct.jsonl": b"a" * 30, "n268/c/blobs/g2-268-construct-0001__W.bin": b"b" * 50,
                 "n379/nm/nm.jsonl": b"c" * 70, "n379/mb/measures.jsonl": b"d" * 20,
                 "n379/mb/blobs/g2-379-measure-0001__M05.bin": b"e" * 40}
        for rel, data in files.items():
            p = self.results / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        self.files = files

    def tearDown(self):
        shutil.rmtree(self.dir)

    def kit_file(self, name, lines):
        path = self.dir / name
        path.write_text("".join(f"{k}\t{v}\n" for k, v in lines))
        return path

    def test_committed_smoke_file_plans(self):
        out = dict(line.split("=", 1) for line in words.plan("smoke", HERE / "SMOKE"))
        self.assertEqual(out["kind"], "smoke")
        self.assertEqual(out["seed"], "20261216")
        self.assertEqual(out["title"], "G2 kit smoke (not a certification)")
        matrix = json.loads(out["matrix"])["include"]
        self.assertEqual(len(matrix), 2 * 6)
        self.assertEqual(matrix[0], {"os": "ubuntu-22.04", "draw": 1})
        self.assertEqual(matrix[-1], {"os": "ubuntu-24.04", "draw": 6})

    def test_holdout_plan_and_refusals(self):
        good = [("kit", "holdout"), ("seed", "123"), ("manifest", "a" * 64), ("draws", "60"), ("freeze", "b" * 40)]
        out = dict(l.split("=", 1) for l in words.plan("holdout", self.kit_file("H", good)))
        self.assertEqual(len(json.loads(out["matrix"])["include"]), 120)
        self.assertEqual(out["title"], "G2 graph firstblind")
        bad = [
            good[:4],                                               # no freeze line
            good + [("extra", "1")],
            [("kit", "smoke")] + good[1:],                          # wrong kind
            [good[0], ("seed", "0123")] + good[2:],
            [good[0], ("seed", str(1 << 63))] + good[2:],
            good[:2] + [("manifest", "A" * 64)] + good[3:],
            good[:3] + [("draws", "59")] + good[4:],
            good[:4] + [("freeze", "b" * 39)],
            [good[1], good[0]] + good[2:],                          # order
        ]
        for i, lines in enumerate(bad):
            with self.assertRaises(SystemExit, msg=str(lines)):
                words.plan("holdout", self.kit_file(f"bad{i}", lines))
        path = self.kit_file("nonl", good)
        path.write_text(path.read_text()[:-1])
        with self.assertRaises(SystemExit):
            words.plan("holdout", path)
        smoke = [("kit", "smoke"), ("seed", "1"), ("manifest", "a" * 64), ("draws", "13")]
        with self.assertRaises(SystemExit):
            words.plan("smoke", self.kit_file("s13", smoke))
        with self.assertRaises(SystemExit):
            words.plan("other", self.kit_file("s1", smoke[:3] + [("draws", "1")]))

    def test_kit_txt(self):
        kit = self.dir / "kit"
        kit.mkdir()
        (kit / "MANIFEST.txt").write_bytes(b"x  y\n")
        digest = hashlib.sha256(b"x  y\n").hexdigest()
        out = self.dir / "kit.txt"
        smoke = self.kit_file("S", [("kit", "smoke"), ("seed", "20261216"), ("manifest", digest), ("draws", "6")])
        words.kit_txt(smoke, kit, out)
        self.assertEqual(out.read_bytes(), f"kit\tsmoke\nseed\t20261216\nmanifest\t{digest}\n".encode())
        hold = self.kit_file("H", [("kit", "holdout"), ("seed", "7"), ("manifest", digest), ("draws", "60"),
                                   ("freeze", "c" * 40)])
        words.kit_txt(hold, kit, out)
        self.assertEqual(out.read_bytes(), f"kit\tholdout\nseed\t7\nmanifest\t{digest}\n".encode())
        other = self.kit_file("O", [("kit", "smoke"), ("seed", "1"), ("manifest", "0" * 64), ("draws", "6")])
        with self.assertRaises(SystemExit):                     # the kit is not the committed one
            words.kit_txt(other, kit, out)

    def test_pack_partitions_within_the_bound_and_lists_every_file(self):
        with mock.patch.object(words, "PART_BYTES", 100):
            k, sizes = words.pack(self.results, self.dir / "stage", self.dir / "rec/words/manifest.tsv")
        self.assertEqual(k, 3)
        self.assertTrue(all(s <= 100 for s in sizes))
        lines = (self.dir / "rec/words/manifest.tsv").read_text().splitlines()
        listed = {l.split("\t")[2]: l.split("\t") for l in lines}
        self.assertEqual(set(listed), set(self.files))
        self.assertEqual(lines, sorted(lines, key=lambda l: l.split("\t")[2]))
        staged = {}
        for part in sorted((self.dir / "stage").iterdir()):
            for p in part.rglob("*"):
                if p.is_file():
                    rel = p.relative_to(part).as_posix()
                    self.assertNotIn(rel, staged)
                    staged[rel] = p.read_bytes()
        self.assertEqual(staged, self.files)
        for rel, (sha, size, _) in listed.items():
            self.assertEqual(sha, hashlib.sha256(self.files[rel]).hexdigest())
            self.assertEqual(int(size), len(self.files[rel]))

    def test_pack_is_deterministic(self):
        with mock.patch.object(words, "PART_BYTES", 100):
            words.pack(self.results, self.dir / "s1", self.dir / "m1.tsv")
            words.pack(self.results, self.dir / "s2", self.dir / "m2.tsv")
        layout = lambda s: sorted(p.relative_to(s).as_posix() for p in s.rglob("*") if p.is_file())
        self.assertEqual(layout(self.dir / "s1"), layout(self.dir / "s2"))

    def test_pack_refuses(self):
        cases = [("n268/c/../x", None), ("other/file.txt", b"x"), ("n268/c/blobs/.hidden", b"x")]
        for rel, data in cases[1:]:
            p = self.results / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            with self.assertRaises(SystemExit):
                words.pack(self.results, self.dir / f"stage-{len(rel)}", self.dir / "m.tsv")
            p.unlink()
        with mock.patch.object(words, "PART_BYTES", 60):
            with self.assertRaises(SystemExit):      # nm.jsonl is 70 bytes, more than a part holds
                words.pack(self.results, self.dir / "stage-big", self.dir / "m.tsv")
        with mock.patch.object(words, "PART_BYTES", 70), mock.patch.object(words, "MAX_PARTS", 2):
            with self.assertRaises(SystemExit):
                words.pack(self.results, self.dir / "stage-many", self.dir / "m.tsv")

    def test_check_sizes(self):
        def art(name, size, run=7):
            return {"name": name, "size_in_bytes": size, "workflow_run": {"id": run}}
        ok = [art("words-ubuntu-22.04-1-a1-1", 10), art("words-ubuntu-22.04-1-a1-2", words.MAX_ARCHIVE),
              art("draw-ubuntu-22.04-1-a1", 5), art("words-ubuntu-24.04-3-a1-1", 1)]
        self.assertEqual(words.check_sizes(ok, "7", "1")[1], [])
        big = ok + [art("words-ubuntu-24.04-3-a1-2", words.MAX_ARCHIVE + 1)]
        self.assertEqual(len(words.check_sizes(big, "7", "1")[1]), 1)
        gap = ok + [art("words-ubuntu-24.04-3-a1-3", 1)]
        self.assertEqual(len(words.check_sizes(gap, "7", "1")[1]), 1)
        other = ok + [art("words-ubuntu-24.04-3-a1-2", words.MAX_ARCHIVE + 1, run=8)]
        self.assertEqual(words.check_sizes(other, "7", "1")[1], [])


if __name__ == "__main__":
    unittest.main()
