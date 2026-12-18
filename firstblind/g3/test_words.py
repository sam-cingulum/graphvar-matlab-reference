"""Tests of firstblind/g3/words.py (fabricated trees only). Python 3 stdlib; python3 -I -B firstblind/g3/test_words.py"""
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
        files = {"g3_F1.jsonl": b"a" * 30, "blobs/J1__res.bin": b"b" * 50, "g3_F12-B.jsonl": b"c" * 70,
                 "g3_env.jsonl": b"d" * 20, "blobs/F12-B-J7__Result_1.bin": b"e" * 40}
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

    def test_smoke_file_plans(self):
        out = dict(line.split("=", 1) for line in words.plan(
            "smoke", self.kit_file("S", [("kit", "smoke"), ("seed", "20261219"), ("manifest", "a" * 64), ("draws", "6")])))
        self.assertEqual(out["kind"], "smoke")
        self.assertEqual(out["seed"], "20261219")
        self.assertEqual(out["title"], "G3 kit smoke (not a certification)")
        matrix = json.loads(out["matrix"])["include"]
        self.assertEqual(len(matrix), 2 * 6)
        self.assertEqual(matrix[0], {"os": "ubuntu-22.04", "draw": 1})
        self.assertEqual(matrix[-1], {"os": "ubuntu-24.04", "draw": 6})

    def test_holdout_plan_and_refusals(self):
        good = [("kit", "holdout"), ("seed", "123"), ("manifest", "a" * 64), ("draws", "60"), ("freeze", "b" * 40)]
        out = dict(l.split("=", 1) for l in words.plan("holdout", self.kit_file("H", good)))
        self.assertEqual(len(json.loads(out["matrix"])["include"]), 120)
        self.assertEqual(out["title"], "G3 whole-job firstblind")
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
        smoke = self.kit_file("S", [("kit", "smoke"), ("seed", "20261219"), ("manifest", digest), ("draws", "6")])
        words.kit_txt(smoke, kit, out)
        self.assertEqual(out.read_bytes(), f"kit\tsmoke\nseed\t20261219\nmanifest\t{digest}\n".encode())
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
        for i, rel in enumerate(("other/file.txt", "g3_.jsonl", "F1.jsonl", "env.jsonl", "g3_F1.json", "blobs/.hidden",
                                 "blobs/x.txt", "g3work/J1.mat", "n268/c/construct.jsonl", "blobs/sub/x.bin")):
            p = self.results / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x")
            with self.assertRaises(SystemExit, msg=rel):
                words.pack(self.results, self.dir / f"stage-{i}", self.dir / "m.tsv")
            with self.assertRaises(SystemExit, msg=rel):
                words.tree_files(self.results)
            p.unlink()
            for d in (p.parent,):
                if d != self.results and d.name != "blobs" and not any(d.iterdir()):
                    d.rmdir()
        link = self.results / "g3_link.jsonl"
        link.symlink_to(self.results / "g3_F1.jsonl")
        with self.assertRaises(SystemExit):
            words.tree_files(self.results)
        link.unlink()
        empty = self.dir / "empty"
        empty.mkdir()
        with self.assertRaises(SystemExit):
            words.tree_files(empty)
        with mock.patch.object(words, "PART_BYTES", 60):
            with self.assertRaises(SystemExit):      # g3_F12-B.jsonl is 70 bytes, more than a part holds
                words.pack(self.results, self.dir / "stage-big", self.dir / "m.tsv")
        with mock.patch.object(words, "PART_BYTES", 70), mock.patch.object(words, "MAX_PARTS", 2):
            with self.assertRaises(SystemExit):
                words.pack(self.results, self.dir / "stage-many", self.dir / "m.tsv")

    def test_words_names_match_the_scorers_pattern(self):
        for ok in ("g3_F1.jsonl", "g3_F10-268.jsonl", "g3_env.jsonl", "g3_fn.jsonl", "blobs/F1-J1__res.bin"):
            self.assertIsNotNone(words.WORDS_PATH.fullmatch(ok), ok)
        for bad in ("F1.jsonl", "g3_.jsonl", "g3_F1.jsonl.bak", "../g3_F1.jsonl", "blobs/../x.bin", "blobs/x.bin.txt"):
            self.assertIsNone(words.WORDS_PATH.fullmatch(bad), bad)

    def test_the_session_step_names_are_a_one_to_one_lower_case_mapping_of_the_parts(self):
        steps = list(words.STEPS) + [words.FN_STEP]
        names = [words.session_step(p) for p, _, _ in steps]
        self.assertEqual(names, [s for _, s, _ in steps])
        self.assertEqual(len(set(names)), len(names))
        for n in names:
            self.assertIsNotNone(words.SESSION_STEP.fullmatch(n), n)
        self.assertEqual(len(words.STEPS), 21)
        self.assertEqual(words.session_step("F10-268"), "f10_268")
        self.assertEqual(words.session_step("F12-B"), "f12_b")

    def test_check_parts_against_a_kit(self):
        def kit(parts):
            d = self.dir / f"kit{len(list(self.dir.glob('kit*')))}"
            d.mkdir()
            (d / "jobs.json").write_text(json.dumps({"parts": parts}))
            return d
        parts = []
        for n, _, m in words.STEPS:
            if n == "env":
                parts += [{"name": "env", "timeout_s": 60 * 30}, {"name": "inj", "timeout_s": 60 * 60}]
            else:
                parts.append({"name": n, "timeout_s": 60 * m})
        self.assertEqual(words.check_parts(kit(parts), "g3"), [])
        self.assertTrue(words.check_parts(kit(parts), "timing"))                  # fn missing
        self.assertEqual(words.check_parts(kit(parts + [{"name": "fn", "timeout_s": 1800}]), "timing"), [])
        self.assertTrue(words.check_parts(kit(parts + [{"name": "fn", "timeout_s": 1800}]), "g3"))
        slow = [dict(p) for p in parts]
        slow[5]["timeout_s"] += 1
        self.assertTrue(any("timeout_s" in x for x in words.check_parts(kit(slow), "g3")))
        slow = [dict(p) for p in parts]
        slow[1]["timeout_s"] += 1                                       # inj: the env step's timeout covers env and inj together
        self.assertTrue(any("step env" in x for x in words.check_parts(kit(slow), "g3")))
        self.assertTrue(words.check_parts(kit([p for p in parts if p["name"] != "inj"]), "g3"))     # inj missing from the kit
        self.assertTrue(words.check_parts(kit(list(reversed(parts))), "g3"))
        with self.assertRaises(SystemExit):
            words.check_parts(kit(parts), "other")

    def test_steps_tsv(self):
        pairs = [f"{p}=success" for p, _, _ in words.STEPS]
        text = words.steps_tsv("g3", pairs)
        lines = text.splitlines()
        self.assertEqual(lines[0], "g3-steps-v1")
        self.assertEqual(lines[1:], [f"{p}\tsuccess\t0" for p, _, _ in words.STEPS])
        pairs[3] = "F3=cancelled"
        self.assertIn("F3\tcancelled\t1\n", words.steps_tsv("g3", pairs))
        pairs[4] = "F4=skipped"
        self.assertIn("F4\tskipped\t0\n", words.steps_tsv("g3", pairs))
        for bad in (pairs[:-1], pairs + ["F1=success"], pairs + ["fn=success"], pairs[:-1] + ["F14p=maybe"], pairs + ["inj=success"],
                    pairs[:-1] + ["F14p"], pairs[:-1] + ["F99=success"]):
            with self.assertRaises(SystemExit, msg=str(bad)):
                words.steps_tsv("g3", bad)
        self.assertIn("fn\tsuccess\t0\n", words.steps_tsv("timing", pairs + ["fn=success"]))
        with self.assertRaises(SystemExit):
            words.steps_tsv("other", pairs)
        out = self.dir / "r" / "steps.tsv"
        self.assertEqual(words.main(["words.py", "steps", str(out), "g3"] + pairs), 0)
        self.assertEqual(out.read_text(), words.steps_tsv("g3", pairs))

    def test_the_steps_are_the_generators_parts(self):
        """The dev profile has the same parts as the g3 and timing profiles (only the timeouts differ)."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("g3_make_input", HERE / "make_input.py")
        mi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mi)
        kit = mi.build_kit(1, "timing", "dev1")
        parts = json.loads(kit["jobs.json"])["parts"]
        names = [s[0] for s in words.STEPS]
        names.insert(1, "inj")
        self.assertEqual([p["name"] for p in parts], names + [words.FN_STEP[0]])
        kit = mi.build_kit(1, "dev", "dev1")
        parts = json.loads(kit["jobs.json"])["parts"]
        self.assertEqual([p["name"] for p in parts][:len(names)], names)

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
