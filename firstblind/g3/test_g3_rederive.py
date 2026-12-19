"""Tests of firstblind/g3/g3_rederive.py on a fabricated timing run (the run API's answers as fixtures, never the network), the committed
registered pair, and gh_fetch's retry. Python 3 stdlib; python3 -I -B firstblind/g3/test_g3_rederive.py"""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
import g3_outcomes as go  # noqa: E402
import g3_rederive as rd  # noqa: E402

SEED_FILE = REPO / "firstblind" / "g3-timing" / "SEED"
MANIFEST = REPO / "firstblind" / "g3-timing" / "MANIFEST.txt"
RUN, ATTEMPT, SHA = "900", "1", "d" * 40
REPO_NAME = rd.DEFAULT_REPO


def scratch():
    return pathlib.Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR") or HERE))


class FakeApi:
    """The answers of the run API for one fabricated timing run: draws is {(os, n): kind} with kind approved, refused or norecord."""

    def __init__(self, base, kit, draws, sha=SHA, path=rd.WORKFLOW_PATH, repo=REPO_NAME):
        self.calls, self.fail_next = [], {}
        self.run_doc = {"id": int(RUN), "run_attempt": int(ATTEMPT), "path": path, "head_sha": sha, "head_branch": "main",
                        "event": "workflow_dispatch", "conclusion": "failure", "repository": repo}
        jobs = json.loads((kit / "jobs.json").read_text())["jobs"]
        expect = json.loads((kit / "expect.json").read_text())
        targets = [j for j in jobs if go.job_mode(j) == "matlab"
                   and (expect[j["id"]]["class"] == "open" or (expect[j["id"]]["class"] == "prefix" and not expect[j["id"]].get("identifier")))]
        rows = [[str(t["part"]), t["id"], "RETURNED", "", "[1, 2]", "", "", ""] for t in targets]
        rows[0][2:4] = ["REFUSED", "GV:x:y"]
        self.observed = ("\t".join(go.OBSERVED) + "\n" + "".join("\t".join(r) + "\n" for r in rows)).encode()
        self.jobs, self.arts, self.zips = [], [], {}
        for i, ((o, n), kind) in enumerate(sorted(draws.items()), 1):
            self.jobs.append({"name": f"reference ({o}, {n})", "conclusion": "success"})
            if kind == "norecord":
                continue
            members = ({"cpu.txt": b"CPU approved: AMD EPYC 7763 64-Core Processor\n", "gate/gate_close.txt": b"GRAPH_GATE_PASS\n",
                        "timing/observed.tsv": self.observed} if kind in ("approved", "baddigest")
                       else {"cpu.txt": b"CPU approved: AMD EPYC 7763 64-Core Processor\n", "gate/gate_close.txt": b"GRAPH_GATE_PASS\n"}
                       if kind == "noobserved"           # an approved draw whose archive has no timing/observed.tsv
                       else {"cpu.txt": b"", "refused.txt": b"REFUSED\tx\tCPU rejected: Xeon\n"})
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                for m, data in members.items():
                    zf.writestr(m, data)
            raw = buf.getvalue()
            name = f"draw-{o}-{n}-a{ATTEMPT}"
            self.zips[1000 + i] = raw
            digest = hashlib.sha256(raw if kind != "baddigest" else raw + b"x").hexdigest()      # baddigest: the API's digest is not the bytes'
            self.arts.append({"id": 1000 + i, "name": name, "digest": "sha256:" + digest, "expired": False,
                              "workflow_run": {"id": int(RUN), "head_sha": sha}})
        self.jobs.append({"name": "verdict", "conclusion": "failure"})

    def fetch(self, dest, api_args):
        url = [a for a in api_args if a.startswith("repos/")][-1]
        self.calls.append(url)
        if self.fail_next.get(url):
            self.fail_next[url] -= 1
            raise rd.RederiveError(f"gh api {url} failed 3 times: HTTP 504")
        dest = pathlib.Path(dest)
        if url.endswith(f"/attempts/{ATTEMPT}"):
            dest.write_text(json.dumps(self.run_doc))
        elif "/jobs?" in url:
            dest.write_text("".join(json.dumps(j) + "\n" for j in self.jobs))
        elif "/artifacts?" in url:
            dest.write_text("".join(json.dumps(a) + "\n" for a in self.arts))
        elif url.endswith("/zip"):
            dest.write_bytes(self.zips[int(url.split("/")[-2])])
        else:
            raise AssertionError(url)


def all_approved(n=12, extra_refused=2):
    d = {(o, i): "approved" for o in go.OSES for i in range(1, n + 1)}
    d.update({(o, n + j): "refused" for o in go.OSES for j in range(1, extra_refused + 1)})
    return d


class RederiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = scratch()
        cls.kit = cls.base / "kit"
        rd.build_kit(SEED_FILE, cls.kit)                                    # the very code path a re-derivation runs, once (about 30 s)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, ignore_errors=True)

    def setUp(self):
        self.dir = scratch()
        self.said = []

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def copy_kit(self, seed_file, out):
        shutil.copytree(self.kit, out)

    def judge_ok(self, *args):
        return [], ""

    def run_rederive(self, api, registered, judge=None, manifest=MANIFEST, builder=None, name="work"):
        work = self.dir / name
        return rd.rederive(RUN, ATTEMPT, api.fetch, registered, work, manifest_file=manifest, say=self.said.append,
                           kit_builder=builder or self.copy_kit, judge=judge or self.judge_ok)

    def run_real_judge(self, api, registered, name):
        """The same, with gate/run_verdict.py's own judge (run_rederive substitutes a stand-in that passes when none is given)."""
        return rd.rederive(RUN, ATTEMPT, api.fetch, registered, self.dir / name, manifest_file=MANIFEST, say=self.said.append,
                           kit_builder=self.copy_kit)

    def registered_of(self, api, name="reg"):
        """The folder of the TIMING_OUTCOMES.json and TIMING_RUN.json that register writes for this run (what a lead would commit)."""
        folder = self.dir / name
        folder.mkdir()
        (folder / "TIMING_OUTCOMES.json").write_text("{}")
        (folder / "TIMING_RUN.json").write_text("{}")
        with self.assertRaises(rd.RederiveError):
            self.run_rederive(api, folder, name="probe-" + name)
        out = self.dir / ("probe-" + name) / "out"
        for f in ("TIMING_OUTCOMES.json", "TIMING_RUN.json"):
            shutil.copy(out / f, folder / f)
        return folder

    def test_the_committed_pair_is_the_leads_and_validates_against_the_committed_kit(self):
        want = {"TIMING_OUTCOMES.json": "07e634af9279cea285ab8e1a8d9fee14e539b12b42959b5141e3705caa22dd67",
                "TIMING_RUN.json": "6789d9946058a97fbc4cab496be09161584d96984cf462471d21b0b93d1c5459"}
        for name, sha in want.items():
            self.assertEqual(hashlib.sha256((HERE / name).read_bytes()).hexdigest(), sha, name)
        self.assertEqual((self.kit / "MANIFEST.txt").read_bytes(), MANIFEST.read_bytes())
        modes = {j["id"]: go.job_mode(j) for j in json.loads((self.kit / "jobs.json").read_text())["jobs"]}
        outcomes = go.read_registered(HERE / "TIMING_OUTCOMES.json", modes)
        self.assertEqual(len(outcomes), 133)
        run = json.loads((HERE / "TIMING_RUN.json").read_text())
        self.assertEqual((run["run"], run["head_sha"], len(run["draws"])), (50442457964, "b153b212a8cc908629eb00043aaf769c3e8a948a", 37))

    def test_a_run_rederives_byte_identical_files_and_says_the_shas(self):
        api = FakeApi(self.dir, self.kit, all_approved())
        reg = self.registered_of(api)
        api2 = FakeApi(self.dir, self.kit, all_approved())
        self.said.clear()
        lines = self.run_rederive(api2, reg, name="again")
        text = "\n".join(lines)
        for name in ("TIMING_OUTCOMES.json", "TIMING_RUN.json"):
            sha = hashlib.sha256((reg / name).read_bytes()).hexdigest()
            self.assertIn(f"{name}: re-derived sha256 {sha}, committed {sha}: byte-identical", text)
        self.assertIn(f"head sha: plan {SHA}, committed TIMING_RUN.json {SHA}", text)
        self.assertIn("run verdict: RUN_VERDICT_PASS", text)
        self.assertIn("plan sha256 ", text)
        self.assertEqual(self.said, lines)
        # everything came from the run API: the run, the jobs, the listing and one archive per draw record (28 + 24 + ...)
        self.assertEqual(sum(1 for c in api2.calls if c.endswith("/zip")), len(all_approved()))
        self.assertEqual(sum(1 for c in api2.calls if "/artifacts?" in c), 1)

    def test_a_hand_edited_copy_of_either_file_fails(self):
        api = FakeApi(self.dir, self.kit, all_approved())
        reg = self.registered_of(api)
        edits = (("TIMING_OUTCOMES.json", lambda t: t.replace('"class": "finish"', '"class": "prefix"', 1)),
                 ("TIMING_OUTCOMES.json", lambda t: t.rstrip("\n")),                    # one byte
                 ("TIMING_RUN.json", lambda t: t.replace('"cpu": "7763"', '"cpu": "9V45"', 1)),
                 ("TIMING_RUN.json", lambda t: t + "\n"))
        for i, (name, edit) in enumerate(edits):
            copy = self.dir / f"edit-{i}"
            shutil.copytree(reg, copy)
            text = (copy / name).read_text()
            new = edit(text)
            self.assertNotEqual(new, text, name)
            (copy / name).write_text(new)
            with self.assertRaises(rd.RederiveError) as cm:
                self.run_rederive(FakeApi(self.dir, self.kit, all_approved()), copy, name="w-" + copy.name)
            self.assertIn(name, str(cm.exception))

    def test_the_plans_head_sha_must_be_the_committed_runs(self):
        reg = self.registered_of(FakeApi(self.dir, self.kit, all_approved()))
        other = "e" * 40
        with self.assertRaises(rd.RederiveError) as cm:
            self.run_rederive(FakeApi(self.dir, self.kit, all_approved(), sha=other), reg)
        self.assertIn("head sha", str(cm.exception))
        self.assertIn("TIMING_RUN.json is not byte-identical", str(cm.exception))

    def test_a_missing_or_foreign_run_is_refused_before_anything_is_fetched_beyond_its_record(self):
        reg = self.registered_of(FakeApi(self.dir, self.kit, all_approved()))
        for kwargs in ({"path": ".github/workflows/ref-g3-firstblind.yml"}, {"repo": "someone/else"}):
            api = FakeApi(self.dir, self.kit, all_approved(), **kwargs)
            with self.assertRaises(rd.RederiveError):
                self.run_rederive(api, reg, name="w" + str(len(api.calls)) + str(kwargs)[-6:])
            self.assertEqual(len(api.calls), 1)                                   # only the run's own record
        with self.assertRaises(rd.RederiveError):
            rd.rederive("x1", ATTEMPT, FakeApi(self.dir, self.kit, all_approved()).fetch, reg, self.dir / "w-bad", say=self.said.append)

    def test_a_failed_fetch_stops_the_re_derivation(self):
        reg = self.registered_of(FakeApi(self.dir, self.kit, all_approved()))
        api = FakeApi(self.dir, self.kit, all_approved())
        api.fail_next = {f"repos/{REPO_NAME}/actions/artifacts/1003/zip": 1}
        with self.assertRaises(rd.RederiveError) as cm:
            self.run_rederive(api, reg, name="w-fail")
        self.assertIn("failed 3 times", str(cm.exception))

    def test_a_failed_run_verdict_refuses(self):
        reg = self.registered_of(FakeApi(self.dir, self.kit, all_approved()))
        with self.assertRaises(rd.RederiveError) as cm:
            self.run_rederive(FakeApi(self.dir, self.kit, all_approved()), reg, judge=lambda *a: (["1 draw has no pair verdict"], ""), name="w-j")
        self.assertIn("RUN_VERDICT_FAIL", str(cm.exception))
        # the real verdict on these small fixture archives (no pair verdict, no timing tables) fails too
        with self.assertRaises(rd.RederiveError) as cm:
            rd.rederive(RUN, ATTEMPT, FakeApi(self.dir, self.kit, all_approved()).fetch, reg, self.dir / "w-real", say=self.said.append,
                        kit_builder=self.copy_kit)
        self.assertIn("run verdict", str(cm.exception))

    def test_a_lost_draw_or_too_few_approved_draws_refuse_and_write_nothing(self):
        reg = self.registered_of(FakeApi(self.dir, self.kit, all_approved()))
        lost = all_approved()
        lost[("ubuntu-22.04", 3)] = "norecord"
        for i, draws in enumerate((lost, all_approved(n=11))):
            with self.assertRaises(rd.RederiveError) as cm:
                self.run_rederive(FakeApi(self.dir, self.kit, draws), reg, name=f"w-{i}")
            self.assertIn("register refused", str(cm.exception))
            self.assertFalse((self.dir / f"w-{i}" / "out").exists())                # nothing registered

    def test_a_kit_that_is_not_the_committed_one_is_refused(self):
        reg = self.registered_of(FakeApi(self.dir, self.kit, all_approved()))
        wrong = self.dir / "MANIFEST.txt"
        wrong.write_bytes(MANIFEST.read_bytes() + b"0" * 64 + b"  extra\n")
        with self.assertRaises(rd.RederiveError) as cm:
            self.run_rederive(FakeApi(self.dir, self.kit, all_approved()), reg, manifest=wrong, name="w-m")
        self.assertIn("MANIFEST", str(cm.exception))

        def tampered(seed_file, out):
            shutil.copytree(self.kit, out)
            (out / "expect.json").write_bytes((out / "expect.json").read_bytes() + b" ")      # a file that is not what its MANIFEST names
        with self.assertRaises(rd.RederiveError) as cm:
            self.run_rederive(FakeApi(self.dir, self.kit, all_approved()), reg, builder=tampered, name="w-t")
        self.assertIn("expect.json", str(cm.exception))

    def test_a_kit_file_the_registration_cannot_read_is_a_rederive_failure_never_a_traceback(self):
        """Lead ruling E3 B3a: go.OutcomeError from register is re-raised as RederiveError, so main prints REDERIVE_FAIL."""
        reg = self.registered_of(FakeApi(self.dir, self.kit, all_approved()))

        def corrupt(seed_file, out):                    # a jobs.json the kit's MANIFEST names, with a job that has no mode
            shutil.copytree(self.kit, out)
            doc = json.loads((out / "jobs.json").read_text())
            del doc["jobs"][0]["mode"]
            (out / "jobs.json").write_text(json.dumps(doc))
            lines = []
            for line in (out / "MANIFEST.txt").read_text().splitlines():
                digest, _, rel = line.partition("  ")
                lines.append((hashlib.sha256((out / rel).read_bytes()).hexdigest() if rel == "jobs.json" else digest) + "  " + rel)
            (out / "MANIFEST.txt").write_text("\n".join(lines) + "\n")
        manifest = self.dir / "corrupt-MANIFEST.txt"
        corrupt(None, self.dir / "corrupt-kit")
        shutil.copy(self.dir / "corrupt-kit" / "MANIFEST.txt", manifest)
        with self.assertRaises(rd.RederiveError) as cm:
            self.run_rederive(FakeApi(self.dir, self.kit, all_approved()), reg, manifest=manifest, builder=corrupt, name="w-corrupt")
        self.assertIn("register could not read the kit", str(cm.exception))
        self.assertIn("mode", str(cm.exception))
        self.assertFalse((self.dir / "w-corrupt" / "out").exists())

    def test_main_prints_rederive_fail_for_every_rederive_error(self):
        saved = rd.rederive
        try:
            def boom(*a, **k):
                raise rd.RederiveError("the draw record could not be built: plan: no reference draws in this attempt")
            rd.rederive = boom
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(rd.main(["1", "1", "--work", str(self.dir / "w-main")]), 1)
            self.assertTrue(out.getvalue().startswith("REDERIVE_FAIL: the draw record could not be built"))
        finally:
            rd.rederive = saved

    def test_a_run_with_no_draws_is_refused(self):
        reg = self.registered_of(FakeApi(self.dir, self.kit, all_approved()))
        with self.assertRaises(rd.RederiveError) as cm:                                   # the stand-in judge passes: the plan refuses
            self.run_rederive(FakeApi(self.dir, self.kit, {}), reg, name="w-zero-stub")
        self.assertIn("the draw record could not be built: plan: no reference draws in this attempt", str(cm.exception))
        with self.assertRaises(rd.RederiveError) as cm:                                   # the real judge refuses first
            self.run_real_judge(FakeApi(self.dir, self.kit, {}), reg, "w-zero-real")
        self.assertIn("no reference draws", str(cm.exception))

    def test_an_archive_whose_bytes_are_not_the_api_digest_is_refused(self):
        reg = self.registered_of(FakeApi(self.dir, self.kit, all_approved()))
        draws = all_approved()
        draws[("ubuntu-24.04", 4)] = "baddigest"
        with self.assertRaises(rd.RederiveError) as cm:
            self.run_rederive(FakeApi(self.dir, self.kit, draws), reg, judge=self.judge_ok, name="w-digest")
        self.assertIn("BAD RECORD", str(cm.exception))                                    # the draw record marks it; nothing is registered
        self.assertFalse((self.dir / "w-digest" / "out").exists())
        with self.assertRaises(rd.RederiveError) as cm:                                   # and the real judge refuses it too
            self.run_real_judge(FakeApi(self.dir, self.kit, draws), reg, "w-digest-real")
        self.assertIn("RUN_VERDICT_FAIL", str(cm.exception))
        self.assertIn("provider digest", str(cm.exception))

    def test_an_approved_draw_without_an_observed_tsv_is_refused(self):
        reg = self.registered_of(FakeApi(self.dir, self.kit, all_approved()))
        draws = all_approved()
        draws[("ubuntu-22.04", 2)] = "noobserved"
        with self.assertRaises(rd.RederiveError) as cm:
            self.run_rederive(FakeApi(self.dir, self.kit, draws), reg, name="w-noobs")
        self.assertIn("draw-ubuntu-22.04-2-a1: no timing/observed.tsv", str(cm.exception))
        with self.assertRaises(rd.RederiveError) as cm:
            self.run_real_judge(FakeApi(self.dir, self.kit, draws), reg, "w-noobs-real")
        self.assertIn("RUN_VERDICT_FAIL", str(cm.exception))
        self.assertFalse((self.dir / "w-noobs" / "out").exists())

    def test_the_default_work_folder_is_under_the_current_directory_never_tmpdir(self):
        src = (HERE / "g3_rederive.py").read_text()
        self.assertIn("dir=pathlib.Path.cwd()", src)
        self.assertNotIn("TMPDIR", src.split("def main")[1])
        here, saved = os.getcwd(), os.environ.get("TMPDIR")
        seen = []
        saved_fn = rd.rederive
        try:
            os.chdir(self.dir)
            os.environ["TMPDIR"] = "/nonexistent-tmpdir-must-not-be-used"
            rd.rederive = lambda run, attempt, fetch, registered, work, **k: seen.append(pathlib.Path(work)) or []
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(rd.main(["1", "1"]), 0)
        finally:
            rd.rederive = saved_fn
            os.chdir(here)
            if saved is None:
                os.environ.pop("TMPDIR", None)
            else:
                os.environ["TMPDIR"] = saved
        self.assertEqual(seen[0].parent, self.dir)
        self.assertFalse(seen[0].exists())                                                # deleted afterwards

    def test_the_judge_flags_are_the_timing_workflows(self):
        text = (REPO / ".github" / "workflows" / "ref-g3-timing.yml").read_text()
        step = text.split("      - name: Verdict (each archive's bytes", 1)[1].split("      - name:", 1)[0]
        words = re.sub(r"\s+", " ", step).strip()
        self.assertIn(f'"{rd.TITLE}" ' + " ".join(rd.JUDGE_FLAGS), words)
        self.assertTrue((REPO / rd.WORKFLOW_PATH).is_file())

    def test_main_takes_a_run_and_an_attempt_only(self):
        for argv in ([], ["1"], ["1", "2", "3"], ["1", "1", "--nope"]):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(rd.main(argv), 2, argv)
        work = self.dir / "w-full"
        work.mkdir()
        (work / "x").write_text("x")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(rd.main(["1", "1", "--work", str(work)]), 2)                  # an existing folder with content is never reused


class FetchRetryTests(unittest.TestCase):
    """gh_fetch: 3 tries with 10 s and 30 s between them; a failed try leaves nothing under the file's name."""

    def setUp(self):
        self.dir = scratch()
        self.sleeps, self.calls = [], []

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def runner(self, script):
        """script: one (returncode, stdout bytes) per call; the last repeats."""
        def run(cmd, stdout, stderr, timeout):
            self.calls.append(cmd)
            rc, out = script[min(len(self.calls), len(script)) - 1]
            stdout.write(out)
            return subprocess.CompletedProcess(cmd, rc, b"", b"gh: HTTP 504" if rc else b"")
        return run

    def fetch(self, script, dest=None):
        dest = dest or self.dir / "out.jsonl"
        with contextlib.redirect_stderr(io.StringIO()):                                  # the "trying again" lines
            rd.gh_fetch(dest, ["--paginate", "repos/o/r/actions/runs/1/artifacts?per_page=100"], run=self.runner(script), sleep=self.sleeps.append)
        return dest

    def test_a_good_first_try_never_sleeps(self):
        dest = self.fetch([(0, b"A\n")])
        self.assertEqual((dest.read_bytes(), self.sleeps, len(self.calls)), (b"A\n", [], 1))
        self.assertEqual(self.calls[0][:3], ["gh", "api", "--paginate"])

    def test_it_retries_after_10_s_then_30_s_with_the_same_request_and_keeps_no_partial_content(self):
        for script, sleeps in (([(1, b"PART"), (0, b"A\n")], [10]), ([(1, b"PART"), (1, b"PARTIAL"), (0, b"A\n")], [10, 30])):
            self.sleeps.clear()
            self.calls.clear()
            dest = self.fetch(script, self.dir / f"o{len(sleeps)}")
            self.assertEqual(dest.read_bytes(), b"A\n")
            self.assertEqual(self.sleeps, sleeps)
            self.assertEqual(len({tuple(c) for c in self.calls}), 1)
            self.assertEqual(list(self.dir.glob("*.part")), [])                                               # no .part left

    def test_three_failures_raise_and_leave_nothing(self):
        with self.assertRaises(rd.RederiveError) as cm:
            self.fetch([(1, b"PARTIAL")])
        self.assertEqual((self.sleeps, len(self.calls)), ([10, 30], 3))
        self.assertIn("failed 3 times", str(cm.exception))
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_a_good_file_is_never_replaced_by_a_failed_try(self):
        dest = self.dir / "keep"
        dest.write_bytes(b"GOOD")
        with self.assertRaises(rd.RederiveError):
            self.fetch([(1, b"PARTIAL")], dest)
        self.assertEqual(dest.read_bytes(), b"GOOD")

    def test_a_missing_gh_is_not_retried(self):
        def run(*a, **k):
            raise FileNotFoundError(2, "No such file or directory", "gh")
        with self.assertRaises(rd.RederiveError) as cm:
            rd.gh_fetch(self.dir / "o", ["repos/o/r"], run=run, sleep=self.sleeps.append)
        self.assertEqual(self.sleeps, [])
        self.assertIn("cannot run gh", str(cm.exception))
        self.assertEqual(list(self.dir.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
