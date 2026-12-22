"""Self-test of firstblind/g4/words.py: the kit file, the limits, the clock and the words, on made-up files. No MATLAB. Python 3 stdlib;
python3 -I -B firstblind/g4/test_words.py"""
import contextlib
import importlib.util
import io
import json
import math
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("g4_words", HERE / "words.py")
words = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(words)

GOOD = {"kit": "smoke", "seed": "7", "manifest": "a" * 64, "draws": "20", "archive": "b" * 64, "tag": "g4-1-smoke"}
STEPS = [(lane, s) for lane in words.LANES for s in ["env"] + [words.step_name(x) for x in words.LANES[lane]]]


def kit_text(**changed):
    return "".join(f"{k}\t{v}\n" for k, v in {**GOOD, **changed}.items())


def limits_text(smoke="4", holdout="PENDING", change=lambda rows: rows):
    rows = [[lane, s, smoke, holdout, "a reason"] for lane, s in STEPS]
    return "\n".join([words.LIMITS_HEADER] + ["\t".join(r) for r in change(rows)]) + "\n"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)

    def file(self, name, text):
        p = self.dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def refused(self, text, call, *args, **kwargs):
        with self.assertRaises(SystemExit) as caught:
            call(*args, **kwargs)
        self.assertIn(text, str(caught.exception))


class KitFile(Base):
    def test_a_good_file(self):
        self.assertEqual(words.read_kit_file("smoke", self.file("SMOKE", kit_text())), GOOD)
        holdout = {"kit": "holdout", "draws": "60", "tag": "g4-1-holdout", "freeze": "c" * 40}
        self.assertEqual(words.read_kit_file("holdout", self.file("HOLDOUT", kit_text(**holdout)))["freeze"], "c" * 40)

    def test_pending_in_any_value_stops_with_its_name(self):
        for key in ("seed", "manifest", "draws", "archive", "tag"):
            with self.subTest(key):
                self.refused(f"still says PENDING for {key}:", words.read_kit_file, "smoke", self.file("SMOKE", kit_text(**{key: "PENDING"})))

    def test_no_holdout_file_stops_with_a_plain_message(self):
        self.refused("is not committed, so there is no holdout run", words.read_kit_file, "holdout", self.dir / "HOLDOUT")

    def test_every_other_form_is_refused(self):
        for changed, why in (({"kit": "holdout"}, "kit is malformed"), ({"seed": "07"}, "seed is malformed"), ({"seed": str(1 << 63)}, "below 2^63"),
                             ({"manifest": "A" * 64}, "manifest is malformed"), ({"archive": "b" * 63}, "archive is malformed"),
                             ({"draws": "12"}, "20 draws per OS"), ({"tag": "g4-1-holdout"}, "tag is malformed")):
            with self.subTest(why):
                self.refused(why, words.read_kit_file, "smoke", self.file("SMOKE", kit_text(**changed)))
        for text in (kit_text() + "\n", kit_text()[:-1], kit_text() + "freeze\t" + "c" * 40 + "\n"):
            self.refused("must be exactly 6 lines", words.read_kit_file, "smoke", self.file("SMOKE", text))
        self.refused("expected the line", words.read_kit_file, "smoke", self.file("SMOKE", kit_text().replace("seed\t", "seed ")))

    def test_the_committed_files(self):
        lines = (HERE / "SMOKE").read_text().split("\n")
        self.assertEqual([x.split("\t")[0] for x in lines[:-1]], list(GOOD))
        if "PENDING" in "".join(lines):
            self.refused("still says PENDING", words.read_kit_file, "smoke", HERE / "SMOKE")
        else:
            words.read_kit_file("smoke", HERE / "SMOKE")

    def test_kit_txt_is_four_lines(self):
        out = self.dir / "a" / "kit.txt"
        words.kit_txt(self.file("SMOKE", kit_text()), "1R", out)
        self.assertEqual(out.read_bytes(), b"kit\tsmoke\nseed\t7\nmanifest\t" + b"a" * 64 + b"\nlane\t1R\n")


class Limits(Base):
    def test_the_lanes_have_their_steps(self):
        self.assertEqual({k: len(v) for k, v in words.LANES.items()}, {"1M": 26, "1R": 9})
        self.assertEqual(words.LANES["1M"][:6], ("text", "row", "big", "bare", "n268/c", "n268/ma"))
        self.assertEqual(words.LANES["1R"], ("few", "n268/nu", "n268/nd", "n268/nr", "n268/nm2", "n379/nu", "n379/nd", "n379/nr", "n379/nm2"))
        names = [words.session_name(x) for fs in words.LANES.values() for x in fs]
        self.assertEqual(len(set(names)), 35)
        for n in names:
            self.assertRegex(n, r"^[a-z][a-z0-9_]{0,31}$")

    def test_the_committed_smoke_limits_fit_both_runs(self):
        table = words.read_limits(HERE / "LIMITS.tsv")
        self.assertEqual({lane: words.total(words.limits_of("smoke", lane, table)) for lane in words.LANES}, {"1M": 349, "1R": 349})
        self.assertEqual((words.JOB_MINUTES, words.OUTSIDE_MINUTES), (350, 45))

    def test_every_step_needs_its_line(self):
        for change in (lambda r: r[:-1], lambda r: r + r[-1:], lambda r: [r[1], r[0]] + r[2:]):
            self.refused("each once and in their order", words.read_limits, self.file("L", limits_text(change=change)))
        self.refused("malformed line", words.read_limits, self.file("L", limits_text(smoke="0")))
        self.refused("malformed line", words.read_limits, self.file("L", limits_text(change=lambda r: [r[0][:4] + [""]] + r[1:])))

    def test_pending_limits_stop(self):
        self.refused("still say PENDING (10 steps)", words.checked_limits, "holdout", "1R", self.file("L", limits_text()))
        one = self.file("L", limits_text(change=lambda r: [r[0][:2] + ["PENDING"] + r[0][3:]] + r[1:]))
        self.refused("still say PENDING (1 steps)", words.checked_limits, "smoke", "1M", one)

    def test_a_sum_that_does_not_fit_stops(self):
        self.assertEqual(words.total(words.checked_limits("smoke", "1M", self.file("L", limits_text("5")))), 315)
        self.refused("don't fit: 369 minutes", words.checked_limits, "smoke", "1M", self.file("L", limits_text("6")))

    def test_holdout_limits_follow_from_the_smoke_times(self):
        table = self.file("LIMITS.tsv", limits_text(holdout="5"))
        self.refused("SMOKE_TIMES.tsv is not committed", words.checked_limits, "holdout", "1R", table)
        times = lambda slow: words.TIMES_HEADER + "\n" + "".join(f"{lane}\t{s}\t{slow if s == 'n379-nr' else 20}\n" for lane, s in STEPS)
        self.file("SMOKE_TIMES.tsv", times("150.0"))
        self.assertEqual(words.checked_limits("holdout", "1R", table)["n379-nr"], 5)
        self.file("SMOKE_TIMES.tsv", times("150.1"))
        self.refused("n379-nr: 5 minutes are less than twice 150.1 s", words.checked_limits, "holdout", "1R", table)
        self.file("SMOKE_TIMES.tsv", times("20").replace("1R\tfew\t20\n", ""))
        self.refused("few has no smoke time", words.checked_limits, "holdout", "1R", table)
        self.assertEqual(words.holdout_problems({"few": 3}, "1R", {("1R", "few"): 1.0}), [])
        self.assertEqual(words.holdout_problems({"few": 2}, "1R", {("1R", "few"): 1.0}),
                         ["few: 2 minutes are less than twice 1.0 s, or less than 3 minutes"])

    def test_the_committed_holdout_limits_are_the_rule(self):
        """Twice the slowest smoke time in whole minutes, at least 5; at least 3 only in a lane that doesn't fit with 5. A lane is filled in
        whole, with its times, or it is PENDING and has none."""
        table = words.read_limits(HERE / "LIMITS.tsv")
        filled = [lane for lane in words.LANES if any(v["holdout"] is not None for v in table[lane].values())]
        file = HERE / "SMOKE_TIMES.tsv"
        times = words.read_times(file) if file.is_file() else {}
        self.assertEqual(list(times), [(lane, s) for lane, s in STEPS if lane in filled])
        for lane in filled:
            with self.subTest(lane):
                rule = lambda least: {s: max(least, math.ceil(2 * times[lane, s] / 60)) for s in table[lane]}
                want = rule(5) if words.total(rule(5)) < words.JOB_MINUTES else rule(3)
                self.assertEqual(words.checked_limits("holdout", lane, HERE / "LIMITS.tsv"), want)

    def test_the_plan(self):
        got = dict(x.split("=", 1) for x in words.plan("smoke", "1R", self.file("SMOKE", kit_text()), self.file("L", limits_text())))
        self.assertEqual((got["first"], got["tag"], got["lane"]), ("few", "g4-1-smoke", "1R"))
        self.assertEqual(len(json.loads(got["matrix"])["include"]), 40)
        limits = json.loads(got["limits"])
        self.assertEqual(len(limits), 36)                                             # env and the 35 folders of both lanes: none is empty
        self.assertTrue(all(type(v) is int for v in limits.values()))
        self.refused("the lane must be one of", words.plan, "smoke", "2J", self.dir / "SMOKE", self.dir / "L")

    def test_the_committed_plan_waits_for_the_kit(self):
        r = subprocess.run([sys.executable, "-I", "-B", str(HERE / "words.py"), "plan", "holdout", "1M", str(self.dir / "HOLDOUT"), str(HERE / "LIMITS.tsv")],
                           capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertIn("there is no holdout run", r.stderr)


class Clock(Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.dir)
        old = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(old)))
        os.environ.update(RUNNER_TEMP=str(self.dir / "temp"), GITHUB_OUTPUT=str(self.dir / "out"), G4_JOB_START="1000",
                          G4_LIMITS=json.dumps({"env": 5, "n268_c": 5, "n379_ms": 10}))
        self.file("results/session/cpu.txt", "x\nCPU approved: AMD EPYC 7763 64-Core Processor\n")

    def start(self, *args):
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            go = words.start(*args)
        return go, text.getvalue()

    def test_seconds_of_both_runs_with_the_cpu(self):
        for role, step, begin, end, outcome in (("clean", "env", 2000, 2012.34, "success"), ("clean", "n268_c", 2020, 2320.5, "failure"),
                                                ("probed", "env", 3000, 3007, "success")):
            self.assertEqual(self.start(role, step, begin), (True, ""))
            words.stop(role, step, outcome, end)
        words.stop("probed", "n379_ms", "skipped", 9999)
        self.assertEqual(words.SECONDS.read_text(), "g4-step-seconds-v1\ncpu\tAMD EPYC 7763 64-Core Processor\nclean\tenv\t12.3\tsuccess\t5\n"
                         "clean\tn268-c\t300.5\tfailure\t5\nprobed\tenv\t7.0\tsuccess\t5\nprobed\tn379-ms\t-\tskipped\t10\n")
        self.assertEqual((self.dir / "out").read_text(), "go=true\n" * 3)

    def test_the_last_start_of_a_probed_step(self):
        end = 1000 + 350 * 60
        self.assertTrue(self.start("probed", "n379_ms", end - 600)[0])                 # its whole limit ends at minute 350
        go, text = self.start("probed", "n379_ms", end - 599)
        self.assertFalse(go)
        self.assertIn("probed run, step n379-ms: its limit of 10 minutes would end after minute 350", text)
        self.assertTrue(self.start("probed", "n268_c", end - 599)[0])                  # a shorter one still fits
        self.assertTrue(self.start("clean", "n379_ms", end - 1)[0])                    # the clean run has no such rule
        self.assertEqual((self.dir / "out").read_text(), "go=true\ngo=false\ngo=true\ngo=true\n")

    def test_names_are_checked(self):
        self.refused("no step", words.start, "clean", "n268-c")
        self.refused("no step", words.stop, "gate", "env", "success")
        self.refused("is no outcome", words.stop, "clean", "env", "")


class Words(Base):
    def tree(self, lane="1R", **more):
        root = self.dir / "results"
        for folder in words.LANES[lane]:
            self.file(f"results/{folder}/g4fn_{words.last_name(folder)}.jsonl", json.dumps({"case": "A.1", "o": [{"blob": "A_1__x.bin"}]}) + "\n")
            self.file(f"results/{folder}/blobs/A_1__x.bin", folder)
        self.file(f"results/{words.LANES[lane][0]}/g4fn_env.jsonl", '{"case": "env"}\n')
        for name, text in more.items():
            self.file(f"results/{name}", text)
        return root

    def test_pack_holds_every_file_once(self):
        root = self.tree()
        k, size, count = words.pack(root, self.dir / "stage", self.dir / "words" / "manifest.tsv", "1R")
        self.assertEqual((k, count), (1, 19))
        rows = [x.split("\t") for x in (self.dir / "words" / "manifest.tsv").read_text().splitlines()]
        self.assertEqual([r[2] for r in rows], sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()))
        for digest, bytes_, path in rows:
            p = self.dir / "stage" / "part-1" / path
            self.assertEqual((words.sha256_file(p), p.stat().st_size), (digest, int(bytes_)))
        self.refused("exists", words.pack, root, self.dir / "stage", self.dir / "m", "1R")

    def test_parts_have_a_bound_and_no_gap(self):
        root = self.tree()
        old = words.PART_BYTES
        self.addCleanup(setattr, words, "PART_BYTES", old)
        words.PART_BYTES = 120
        k, _, _ = words.pack(root, self.dir / "stage", self.dir / "m", "1R")
        self.assertGreater(k, 1)
        self.assertEqual(sorted(p.name for p in (self.dir / "stage").iterdir()), [f"part-{i}" for i in range(1, k + 1)])
        for part in (self.dir / "stage").iterdir():
            self.assertLessEqual(sum(p.stat().st_size for p in part.rglob("*") if p.is_file()), 120)
        words.PART_BYTES = 20
        self.refused("more than one part holds", words.pack, root, self.dir / "s2", self.dir / "m", "1R")

    def test_any_other_file_is_refused(self):
        for name in ("text/g4fn_text.jsonl", "g4fn_few.jsonl", "few/g4fn_nr.jsonl", "n268/nr/g4fn_env.jsonl", "few/x.txt", "few/blobs/a/b.bin", "few/blobs/a.txt", "blobs/a.bin"):
            with self.subTest(name):
                root = self.tree(**{name: "{}\n"})
                self.refused(f"{name} is not a file that a step of lane 1R writes", words.tree_files, root, "1R")
                (root / name).unlink()
        root = self.tree()
        (root / "few" / "blobs" / "z.bin").symlink_to(root / "few" / "g4fn_env.jsonl")
        self.refused("is a symbolic link", words.tree_files, root, "1R")
        (self.dir / "empty").mkdir()
        self.refused("is empty", words.tree_files, self.dir / "empty", "1R")

    def test_a_missing_record_file_stops_the_pack_only(self):
        root = self.tree()
        (root / "n268" / "nr" / "g4fn_nr.jsonl").unlink()
        (root / "few" / "g4fn_env.jsonl").unlink()
        words.tree_files(root, "1R")
        self.refused("no record file few/g4fn_env.jsonl, n268/nr/g4fn_nr.jsonl", words.pack, root, self.dir / "s", self.dir / "m", "1R")

    def test_blobs(self):
        f = "few/g4fn_few.jsonl"
        line = lambda case, *names: json.dumps({"case": case, "o": [{"blob": n} for n in names]}) + "\n"
        for text, why in ((line("B", "A_1__x.bin"), "does not begin with its case"), (line("A.1", "A_1__x.bin", "A_1__x.bin"), "already named by"),
                          (line("A.1", "A_1__y.bin"), "is not in the tree"), ('{"blob": \n', "is not JSON"), ('{"blob": "a.bin"}\n', "has no case")):
            with self.subTest(why):
                self.refused(why, words.tree_files, self.tree(**{f: text}), "1R")

    def test_steps(self):
        pairs = [f"{words.step_name(x)}=success" for x in words.LANES["1R"]]
        pairs[1], pairs[2] = "n268-nu=cancelled", "n268-nd=failure"
        text = words.steps_tsv("1R", pairs[::-1], {"n268-nr", "env"})
        self.assertEqual(text, "g3-steps-v1\nfew\tsuccess\t0\nn268-nu\tcancelled\t1\nn268-nd\tfailure\t0\nn268-nr\tfailure\t0\nn268-nm2\tsuccess\t0\n"
                         "n379-nu\tsuccess\t0\nn379-nd\tsuccess\t0\nn379-nr\tsuccess\t0\nn379-nm2\tsuccess\t0\n")
        for bad in (pairs + ["env=success"], pairs[1:] + ["few="], pairs + ["few=success"]):
            self.refused("is not a new STEP=OUTCOME", words.steps_tsv, "1R", bad)
        self.refused("missing few", words.steps_tsv, "1R", pairs[1:])

    def test_steps_reads_the_reapers_log(self):
        log = self.file("orphans.tsv", "matlab-orphans-v1\nafter\tclean\tn268_nr\t12\tMATLAB\t0\tterminated\nafter\tprobed\tfew\t13\tMATLAB\t0\tterminated\n")
        self.assertEqual(words.orphan_steps(log), {"n268-nr"})
        self.assertEqual(words.orphan_steps(self.dir / "none.tsv"), set())

    def test_sizes(self):
        art = lambda name, size=5, run=9: {"name": name, "size_in_bytes": size, "workflow_run": {"id": run}}
        good = [art("words-ubuntu-22.04-1-a1-1"), art("words-ubuntu-22.04-1-a1-2", words.MAX_ARCHIVE), art("words-ubuntu-22.04-1-a2-7"), art("draw-x", 1 << 40)]
        self.assertEqual(words.check_sizes(good, "9", "1")[1], [])
        self.assertIn("above the bound", words.check_sizes(good + [art("words-ubuntu-24.04-2-a1-1", words.MAX_ARCHIVE + 1)], "9", "1")[1][0])
        self.assertIn("are not 1..k", words.check_sizes([art("words-ubuntu-24.04-2-a1-2")], "9", "1")[1][0])


if __name__ == "__main__":
    unittest.main()
