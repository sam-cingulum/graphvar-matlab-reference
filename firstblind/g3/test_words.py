"""Tests of firstblind/g3/words.py (fabricated trees only). Python 3 stdlib; python3 -I -B firstblind/g3/test_words.py"""
import contextlib
import hashlib
import io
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
        self.assertEqual(len(words.STEPS), 20)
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

    def test_the_env_step_has_150_minutes_and_no_other_step_exceeds_the_kit(self):
        steps = {p: m for p, _, m in words.STEPS}
        self.assertEqual((words.ENV_STEP_MINUTES, steps["env"], words.FN_STEP[2]), (150, 150, 30))
        self.assertEqual(words.KIT_STEP_MINUTES, {"env": 90})                    # the kit (make_input.py, pinned) budgets 90
        self.assertLessEqual(words.JOB_MINUTES, 360)                             # what GitHub-hosted runners allow

        def kit(env, inj):
            d = self.dir / f"k{len(list(self.dir.glob('k*')))}"
            d.mkdir()
            parts = [{"name": "env", "timeout_s": env}, {"name": "inj", "timeout_s": inj}]
            parts += [{"name": n, "timeout_s": 60 * m} for n, _, m in words.STEPS if n != "env"]
            (d / "jobs.json").write_text(json.dumps({"parts": parts}))
            return d
        self.assertEqual(words.check_parts(kit(1800, 3600), "g3"), [])
        for env, inj in ((1800, 3600 + 60), (1800 - 60, 3600), (5400, 3600)):    # a kit that grows to the step's 150 minutes is refused too
            self.assertTrue(any("step env" in x for x in words.check_parts(kit(env, inj), "g3")), (env, inj))

    def test_the_timeout_arithmetic(self):
        self.assertEqual(sum(m for _, _, m in words.STEPS), 525)
        text = words.budget_text("g3", 360)
        self.assertIn("step timeouts sum to 525 min (env 150, others 375)", text)
        self.assertIn("2 x 525 = 1050 min", text)
        self.assertIn("exceed the job's by 690 min", text)
        timing = words.budget_text("timing", 360)
        self.assertIn("21 MATLAB steps per run, step timeouts sum to 555 min", timing)
        self.assertIn("2 x 555 = 1110 min", timing)
        self.assertIn("worst case fits with 90 min to spare", words.budget_text("g3", 1140))
        with self.assertRaises(SystemExit):
            words.budget_text("other", 360)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(words.main(["words.py", "budget", "timing", "360"]), 0)
        self.assertEqual(out.getvalue(), timing)

    def test_a_clean_step_that_left_a_matlab_process_is_not_a_success_and_nothing_else_changes(self):
        pairs = [f"{p}=success" for p, _, _ in words.STEPS] + ["fn=success"]
        base = words.steps_tsv("timing", pairs)
        self.assertEqual(words.steps_tsv("timing", pairs, ()), base)
        text = words.steps_tsv("timing", pairs, {"F10-268", "env"})
        self.assertEqual(text.splitlines()[0], "g3-steps-v1")
        changed = [(a, b) for a, b in zip(base.splitlines(), text.splitlines()) if a != b]
        self.assertEqual(changed, [("env\tsuccess\t0", "env\tfailure\t0"), ("F10-268\tsuccess\t0", "F10-268\tfailure\t0")])
        for line in text.splitlines()[1:]:                                       # the scorer's own format: 3 fields, its 4 outcomes
            f = line.split("\t")
            self.assertEqual(len(f), 3)
            self.assertIn(f[1], words.STEP_OUTCOMES)
            self.assertEqual(f[2], str(int(f[1] == "cancelled")))
        # a step that did not succeed keeps its own outcome (cancelled stays cancelled, timed_out 1; skipped stays skipped)
        pairs[0], pairs[5] = "env=cancelled", "F4u=skipped"
        text = words.steps_tsv("timing", pairs, {"env", "F4u"})
        self.assertIn("env\tcancelled\t1\n", text)
        self.assertIn("F4u\tskipped\t0\n", text)
        with self.assertRaises(SystemExit):
            words.steps_tsv("g3", pairs[:-1], {"fn"})                           # fn is not a part of the g3 profile

    def test_steps_reads_the_reapers_log(self):
        pairs = [f"{p}=success" for p, _, _ in words.STEPS] + ["fn=success"]
        out = self.dir / "s" / "steps.tsv"
        log = self.dir / "matlab_orphans.tsv"
        # no log (no MATLAB step ran): the file is the plain one
        self.assertEqual(words.main(["words.py", "steps", str(out), "timing"] + pairs + ["--orphans", str(log)]), 0)
        self.assertEqual(out.read_text(), words.steps_tsv("timing", pairs))
        # an "after" line of the clean role marks its part; "before" lines and the probed role do not
        log.write_text("matlab-orphans-v1\nafter\tclean\tf10_268\t4242\tMATLAB\t1\tkilled\n"
                       "after\tprobed\tf4\t4300\tMATLAB\t0\tterminated\nbefore\tclean\tf5\t4400\tMATLAB\t0\tpresent\n")
        self.assertEqual(words.main(["words.py", "steps", str(out), "timing"] + pairs + ["--orphans", str(log)]), 0)
        self.assertEqual(out.read_text(), words.steps_tsv("timing", pairs, {"F10-268"}))
        self.assertIn("F10-268\tfailure\t0\n", out.read_text())
        self.assertIn("F4\tsuccess\t0\n", out.read_text())
        self.assertIn("F5\tsuccess\t0\n", out.read_text())
        # a log that is not exactly the reaper's format, or names a step this workflow does not have, is refused
        for bad in ("matlab-orphans-v1\nafter\tclean\tf99\t1\tMATLAB\t0\tterminated\n", "other\n",
                    "matlab-orphans-v1\nafter\tclean\tf1\t1\tMATLAB\t0\n", "matlab-orphans-v1\nafter\tclean\tf1\t1\tMATLAB\t0\tterminated"):
            log.write_text(bad)
            with self.assertRaises(SystemExit, msg=bad):
                words.main(["words.py", "steps", str(out), "timing"] + pairs + ["--orphans", str(log)])
        with self.assertRaises(SystemExit):                                      # --orphans comes last
            words.main(["words.py", "steps", str(out), "timing", "--orphans", str(log)] + pairs)

    @staticmethod
    def generator():
        import importlib.util
        spec = importlib.util.spec_from_file_location("g3_make_input", HERE / "make_input.py")
        mi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mi)
        return mi

    def test_the_steps_are_the_generators_runnable_parts(self):
        """Every STEPS part has at least one matlab job in the generated kit, every part with a matlab job has a step, and a
        part whose jobs are all engine-only (F14) has none: the profiles timing and g3 (and dev, which has the same parts)."""
        mi = self.generator()
        for profile, seed in (("timing", 1), ("timing", 20261220), ("g3", 1), ("dev", 1)):
            jobs_json = mi.build_kit(seed, profile, "dev1")["jobs.json"]
            doc = json.loads(jobs_json)
            modes = {}
            for j in doc["jobs"]:
                modes.setdefault(j["part"], set()).add(j["mode"])
            step_parts = {w[0] for w in words.STEPS}
            for part in step_parts - {"env"}:
                self.assertIn("matlab", modes.get(part, set()), (profile, seed, part, "has a step but no matlab job"))
            for part, ms in modes.items():
                self.assertEqual("matlab" in ms, part in step_parts, (profile, seed, part, ms))
            self.assertEqual(modes["F14"], {"engine-only"})
            self.assertNotIn("F14", step_parts)
            names = [p["name"] for p in doc["parts"]]
            self.assertEqual(names[:2], ["env", "inj"])
            self.assertEqual(names[-1] == "fn", profile != "g3")                 # timing and dev have the part fn
            self.assertEqual(sorted(set(names) - {"env", "inj", "fn"}), sorted(modes))      # every job part is a kit part
            kit = self.dir / f"gen-{profile}-{seed}"
            kit.mkdir()
            (kit / "jobs.json").write_bytes(jobs_json)
            _, runnable = words.load_parts(kit)
            self.assertNotIn("F14", runnable)
            if profile != "dev":                                                 # dev's timeouts are its own
                self.assertEqual(words.check_parts(kit, "timing" if profile == "timing" else "g3"), [], (profile, seed))

    def test_a_part_of_engine_only_jobs_has_no_step_and_no_file(self):
        def kit(parts, jobs):
            d = self.dir / f"eo{len(list(self.dir.glob('eo*')))}"
            d.mkdir()
            (d / "jobs.json").write_text(json.dumps({"parts": parts, "jobs": jobs}))
            return d
        parts = [{"name": "env", "jobs": [], "timeout_s": 1800}, {"name": "inj", "jobs": [], "timeout_s": 3600}]
        jobs = []
        for n, _, m in words.STEPS[1:]:
            parts.append({"name": n, "jobs": [n + "-1"], "timeout_s": 60 * m})
            jobs.append({"id": n + "-1", "part": n, "mode": "matlab"})
        parts.insert(-1, {"name": "F14", "jobs": ["E1", "E2"], "timeout_s": 600})        # before F14p
        jobs += [{"id": "E1", "part": "F14", "mode": "engine-only"}, {"id": "E2", "part": "F14", "mode": "engine-only"}]
        k = kit(parts, jobs)
        self.assertEqual(words.check_parts(k, "g3"), [])
        self.assertNotIn("F14", words.load_parts(k)[1])
        self.assertIn("g3_F14p.jsonl", words.runnable_files(k))
        self.assertIn("g3_env.jsonl", words.runnable_files(k))
        self.assertNotIn("g3_F14.jsonl", words.runnable_files(k))
        self.assertNotIn("g3_inj.jsonl", words.runnable_files(k))
        # one matlab job in F14 makes it runnable, and then a kit without its step is refused
        jobs[-1]["mode"] = "matlab"
        self.assertTrue(any("F14" in x for x in words.check_parts(kit(parts, jobs), "g3")))
        # a step part that turns all engine-only is refused too
        jobs[-1]["mode"] = "engine-only"
        jobs[3]["mode"] = "engine-only"                                     # F3's only job
        self.assertTrue(words.check_parts(kit(parts, jobs), "g3"))

    def test_the_tree_and_the_pack_refuse_a_file_of_a_part_the_kit_does_not_run(self):
        kit = self.dir / "k"
        kit.mkdir()
        (kit / "jobs.json").write_text(json.dumps({
            "parts": [{"name": "env", "jobs": []}, {"name": "inj", "jobs": []}, {"name": "F1", "jobs": ["a"]},
                      {"name": "F14", "jobs": ["b"]}],
            "jobs": [{"id": "a", "part": "F1", "mode": "matlab"}, {"id": "b", "part": "F14", "mode": "engine-only"}]}))
        # (file, allowed, the reason the refusal must name)
        for name, ok, why in (("g3_F1.jsonl", True, ""), ("g3_env.jsonl", True, ""),
                              ("g3_F14.jsonl", False, "only engine-only jobs"), ("g3_inj.jsonl", False, "run by env"),
                              ("g3_fn.jsonl", False, "the timing profile's"), ("g3_F2.jsonl", False, "not a part of this kit")):
            tree = self.dir / f"t-{name}"
            tree.mkdir()
            (tree / name).write_text("x\n")
            (tree / "blobs").mkdir()
            (tree / "blobs" / "w__B.bin").write_bytes(b"\0" * 8)
            if ok:
                self.assertEqual(len(words.tree_files(tree, kit)), 2)
                words.pack(tree, self.dir / f"s-{name}", self.dir / f"m-{name}.tsv", kit)
            else:
                with self.assertRaises(SystemExit, msg=name) as c:
                    words.tree_files(tree, kit)
                self.assertIn(name, str(c.exception))
                self.assertIn(why, str(c.exception), name)
                with self.assertRaises(SystemExit, msg=name) as c:
                    words.pack(tree, self.dir / f"s-{name}", self.dir / f"m-{name}.tsv", kit)
                self.assertIn(why, str(c.exception), name)
            words.tree_files(tree)                                              # without a kit, the pattern alone
        # the timing profile has the part fn (no jobs of its own): its file is allowed there
        (kit / "jobs.json").write_text(json.dumps({
            "profile": "timing", "parts": [{"name": "env", "jobs": []}, {"name": "inj", "jobs": []}, {"name": "F1", "jobs": ["a"]},
                                           {"name": "fn", "calls": ["x"]}],
            "jobs": [{"id": "a", "part": "F1", "mode": "matlab"}]}))
        self.assertIsNone(words.file_refusal(kit, "g3_fn.jsonl"))
        self.assertIn("run by env", words.file_refusal(kit, "g3_inj.jsonl"))

    def test_a_job_without_a_known_mode_is_refused_by_the_kit_readers(self):
        kit = self.dir / "km"
        kit.mkdir()
        for bad in (None, "", "Matlab", "skip"):
            job = {"id": "a", "part": "F1"} | ({} if bad is None else {"mode": bad})
            (kit / "jobs.json").write_text(json.dumps({"parts": [{"name": "F1", "jobs": ["a"]}], "jobs": [job]}))
            for fn in (words.load_parts, words.runnable_files):
                with self.assertRaises(SystemExit, msg=(bad, fn.__name__)) as c:
                    fn(kit)
                self.assertIn("job a", str(c.exception))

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


    def blob_tree(self, records, blobs):
        """A results tree of the given {part file: [record dict]} and blob names (fabricated)."""
        root = self.dir / "blobtree"
        shutil.rmtree(root, ignore_errors=True)
        (root / "blobs").mkdir(parents=True)
        for rel, recs in records.items():
            (root / rel).write_text("".join(json.dumps(r) + "\n" for r in recs))
        for b in blobs:
            (root / "blobs" / b).write_bytes(b"x" * 8)
        return root

    def test_a_blob_name_carries_its_record_s_job_id_and_is_named_once(self):
        """Kit smoke, 20 Dec: collect() named a blob after the stored file alone, so three jobs shared 40 names and the last writer won."""
        out = lambda n: {"size": [1, 5000], "blob": n}
        job = lambda case, **notes: {"case": case, "part": "F10-268", "outputs": {"res": out(f"{case}__res.bin")}, "notes": notes}
        good = {"g3_F10-268.jsonl": [
            {"case": "F10-D268-var-begin", "part": "begin", "outputs": {}, "notes": {}},
            job("F10-D268-var", files=[{"name": "RES_x.mat", "v_Result": {"class": "double", "words": out("F10-D268-var__RES_x_mat__Result.bin")},
                                        "v_C": {"cells": [{"words": out("F10-D268-var__RES_x_mat__C_1.bin")}]}}],
                    settings={"words": out("F10-D268-var__loc.bin")}),
            job("F10-D268-sd", files=[{"name": "RES_x.mat", "v_Result": {"words": out("F10-D268-sd__RES_x_mat__Result.bin")}}])]}
        names = ["F10-D268-var__res.bin", "F10-D268-var__RES_x_mat__Result.bin", "F10-D268-var__RES_x_mat__C_1.bin",
                 "F10-D268-var__loc.bin", "F10-D268-sd__res.bin", "F10-D268-sd__RES_x_mat__Result.bin"]
        files = words.tree_files(self.blob_tree(good, names))
        self.assertEqual(len(files), 1 + len(names))
        # the old form: the blob named after the file alone, and the same name in two jobs of two parts
        old = {"g3_F10-268.jsonl": [job("F10-D268-var", files=[{"v_Result": {"words": out("RES_x_mat__Result_1.bin")}}])],
               "g3_F6.jsonl": [job("F6-random-268", files=[{"v_Result": {"words": out("RES_x_mat__Result_1.bin")}}])]}
        with self.assertRaisesRegex(SystemExit, "does not begin with the case"):
            words.tree_files(self.blob_tree(old, ["F10-D268-var__res.bin", "F6-random-268__res.bin", "RES_x_mat__Result_1.bin"]))
        # a record that names another job's blob
        twice = {"g3_F10-268.jsonl": [job("F10-D268-var"), job("F10-D268-sd")],
                 "g3_F6.jsonl": [dict(job("F6-random-268"), outputs={"res": out("F10-D268-var__res.bin")})]}
        with self.assertRaisesRegex(SystemExit, "does not begin with the case"):
            words.tree_files(self.blob_tree(twice, ["F10-D268-var__res.bin", "F10-D268-sd__res.bin"]))
        same = {"g3_F10-268.jsonl": [job("F10-D268-var"), job("F10-D268-var")]}      # one case, twice (a repeated job)
        with self.assertRaisesRegex(SystemExit, "already named by"):
            words.tree_files(self.blob_tree(same, ["F10-D268-var__res.bin"]))
        # a record that names a blob the tree does not hold, and a broken line
        with self.assertRaisesRegex(SystemExit, "is not in the tree"):
            words.tree_files(self.blob_tree({"g3_F10-268.jsonl": [job("F10-D268-var")]}, ["F10-D268-sd__res.bin"]))
        root = self.blob_tree({"g3_F10-268.jsonl": [job("F10-D268-var")]}, ["F10-D268-var__res.bin"])
        (root / "g3_F10-268.jsonl").write_text('{"case": "F10-D268-var", "blob": \n')
        with self.assertRaisesRegex(SystemExit, "not JSON"):
            words.tree_files(root)


if __name__ == "__main__":
    unittest.main()
