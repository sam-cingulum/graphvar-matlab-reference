"""The shell steps of .github/workflows/ref-g4-firstblind.yml, run as written against stand-ins for gh, curl, git and python3: the plan, the kit, the
steps around a MATLAB step, the gate's census and the verdict's fetch. The text of the workflow is held by tools/check_g4_firstblind.py. No MATLAB
and no network. Python 3 stdlib; python3 -I -B firstblind/g4/test_workflow.py"""
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
WORKFLOW = (REPO / ".github" / "workflows" / "ref-g4-firstblind.yml").read_text()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


kit = load("g4_kit", HERE / "kit.py")
g3 = load("g3_test_workflow", REPO / "firstblind" / "g3" / "test_workflow.py")          # its stand-in gh and its fetch tests
words = kit.words


def script(start):
    """The shell text of the one step whose text begins with START."""
    assert WORKFLOW.count("      - " + start) == 1, start
    step = re.split(r"\n      (?:- |#)|\n  [a-z#]", WORKFLOW.split("      - " + start, 1)[1])[0]
    if "        run: |\n" in step:
        return "".join(line[10:] + "\n" for line in step.split("        run: |\n", 1)[1].split("\n"))
    return re.search(r"\n        run: ([^\n]*)", step)[1] + "\n"


class Steps(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        self.bin, self.temp = self.dir / "bin", self.dir / "temp"
        self.bin.mkdir()
        self.temp.mkdir()

    def stand_in(self, name, text):
        (self.bin / name).write_text("#!/bin/bash\n" + text)
        (self.bin / name).chmod(0o755)

    def run_script(self, text, cwd=REPO, **env):
        full = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.dir), "TMPDIR": str(self.temp), "RUNNER_TEMP": str(self.temp),
                "GITHUB_OUTPUT": str(self.dir / "output"), "GITHUB_ENV": str(self.dir / "env"), **env}
        return subprocess.run(["bash", "-e", "-c", text], cwd=cwd, env=full, capture_output=True, text=True)

    def test_a_second_attempt_stops_in_the_first_step_of_every_job(self):
        jobs = re.split(r"(?m)^    steps:\n", WORKFLOW)[1:]
        self.assertEqual(len(jobs), 3)
        for job in jobs:
            line = re.match(r"      - name: Attempt 1 only \(never a rerun\)\n        run: ([^\n]*)\n", job)[1]
            self.assertEqual([self.run_script(line, GITHUB_RUN_ATTEMPT=a).returncode for a in ("1", "2")], [0, 1])

    def plan(self, root=REPO, **env):
        return self.run_script(script("id: plan\n"), cwd=root, **{"KIT_INPUT": "smoke", "LANE_INPUT": "1M", "REF": "refs/heads/main", **env})

    def test_the_plan_stops_off_main_and_without_a_kit(self):
        r = self.plan(REF="refs/heads/x")
        self.assertEqual(r.returncode, 1)
        self.assertIn("runs only on main", r.stderr)
        if not (HERE / "HOLDOUT").exists():
            r = self.plan(KIT_INPUT="holdout")
            self.assertEqual(r.returncode, 1)
            self.assertIn("firstblind/g4/HOLDOUT is not committed: no holdout run", r.stderr)
        self.assertFalse((self.dir / "output").exists())

    def checkout(self, smoke):
        """A small copy of this repository with another kit file."""
        root = self.dir / "checkout"
        for name in ("firstblind/g4", "tools", "gate", ".github/workflows", "firstblind/g3"):
            shutil.copytree(REPO / name, root / name, ignore=shutil.ignore_patterns("vendor", "tests", "testdata"))
        (root / "firstblind/g4/SMOKE").write_text(smoke)
        (root / "results" / "session").mkdir(parents=True)
        return root

    def smoke(self, **changed):
        values = {"kit": "smoke", "seed": "7", "manifest": "a" * 64, "draws": "20", "archive": "b" * 64, "tag": "g4-1-smoke", **changed}
        return "".join(f"{k}\t{v}\n" for k, v in values.items())

    def test_the_plan_with_a_filled_kit_file_and_with_pending(self):
        root = self.checkout(self.smoke())
        r = self.plan(root)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = dict(x.split("=", 1) for x in (self.dir / "output").read_text().splitlines())
        self.assertEqual((out["kind"], out["lane"], out["first"], out["tag"]), ("smoke", "1M", "text", "g4-1-smoke"))
        (self.dir / "output").unlink()
        (root / "firstblind/g4/SMOKE").write_text(self.smoke(tag="PENDING"))
        r = self.plan(root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("still says PENDING for tag", r.stderr)
        self.assertFalse((self.dir / "output").exists() and (self.dir / "output").read_text())

    def test_the_kit_step(self):
        folders = [x for fs in words.LANES.values() for x in fs]
        source = self.dir / "source"
        rows = []
        for path in [f"{x}/{n}" for x in folders for n in kit.PUBLIC]:
            (source / path).parent.mkdir(parents=True, exist_ok=True)
            (source / path).write_text(path)
            rows.append(f"{hashlib.sha256(path.encode()).hexdigest()}  {path}\n")
        (source / "MANIFEST.txt").write_text("".join(rows + ["e" * 64 + "  few/expect.json\n", "c" * 64 + "  few/cases.json\n"]))
        with tarfile.open(self.dir / "kit.tar.gz", "w:gz") as tar:
            for path in sorted(p for p in source.rglob("*") if p.is_file()):
                tar.add(path, path.relative_to(source).as_posix())
        good = {"manifest": words.sha256_file(source / "MANIFEST.txt"), "archive": words.sha256_file(self.dir / "kit.tar.gz")}
        self.stand_in("curl", f'''for a in "$@"; do last="$a"; done
echo "$last" >> "{self.dir}/urls"
while [ "$1" != -o ]; do shift; done
cp "{self.dir}/kit.tar.gz" "$2"
''')
        self.stand_in("git", "printf 'firstblind/g4/words.py\\0'\n")
        root = self.checkout(self.smoke(**good))
        text = script("name: Fetch the kit from its release")
        env = dict(KIT_KIND="smoke", LANE="1R", TAG="g4-1-smoke", GITHUB_REPOSITORY="o/r")
        r = self.run_script(text, cwd=root, **env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.dir / "urls").read_text(), "https://github.com/o/r/releases/download/g4-1-smoke/g4-1-smoke.tar.gz\n")
        self.assertEqual((root / "results/session/kit.txt").read_text(), f"kit\tsmoke\nseed\t7\nmanifest\t{good['manifest']}\nlane\t1R\n")
        self.assertEqual((self.dir / "env").read_text(), f"G4_KIT={self.temp}/g4/lane\n")
        self.assertEqual(sorted(p.name for p in (self.temp / "g4" / "lane").iterdir()), ["few", "n268", "n379"])
        self.assertEqual([p.name for p in self.temp.iterdir()], ["g4"])                    # the archive is gone
        # a wrong archive: a plain message, no kit.txt, and MATLAB would find no kit
        (self.dir / "env").unlink()
        (root / "results/session/kit.txt").unlink()
        shutil.rmtree(self.temp / "g4")
        (root / "firstblind/g4/SMOKE").write_text(self.smoke(manifest=good["manifest"]))
        r = self.run_script(text, cwd=root, **env)
        self.assertEqual(r.returncode, 1)
        self.assertIn("not the committed", r.stderr)
        self.assertFalse((self.dir / "env").exists() or (root / "results/session/kit.txt").exists())

    def test_the_clock_step_and_the_step_around_a_matlab_step(self):
        r = self.run_script(script("name: The job's clock"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex((self.dir / "env").read_text(), r"^G4_JOB_START=[0-9]{10}\n$")
        # python3 stands in: it notes its call and ends as told, so the order and the exit codes of the two commands show
        self.stand_in("python3", f'''echo "$*" >> "{self.dir}/calls"
case "$*" in *words.py*) exit "$W";; *matlab_reaper.py*) exit "$R";; esac
exit 9
''')
        after = script("id: post_c_n268_c\n").replace("${{ steps.c_n268_c.outcome }}", "failure")
        for w, reaper, code in ((0, 0, 0), (1, 0, 1), (0, 1, 1), (0, 2, 2), (1, 2, 2)):
            (self.dir / "calls").unlink(missing_ok=True)
            self.assertEqual(self.run_script(after, W=str(w), R=str(reaper)).returncode, code)
            calls = (self.dir / "calls").read_text().splitlines()
            self.assertEqual(calls, ["-I -B firstblind/g4/words.py stop clean n268_c failure",
                                     "-I -B gate/matlab_reaper.py reap results/session/timing/matlab_orphans.tsv clean n268_c"])     # the reaper always runs
        before = script("id: pre_p_n268_c\n")
        (self.dir / "calls").unlink()
        self.assertEqual(self.run_script(before, W="0", R="1").returncode, 1)
        self.assertEqual(len((self.dir / "calls").read_text().splitlines()), 1)            # a MATLAB still runs: the clock doesn't start
        self.assertEqual(self.run_script(before, W="0", R="0").returncode, 0)

    def test_the_census_accepts_exit_1_only(self):
        line = script("id: gate_open\n")
        self.stand_in("python3", 'exit "$R"\n')
        self.assertEqual([self.run_script(line, R=r).returncode == 0 for r in "0123"], [True, True, False, False])

    def test_an_archive_that_is_too_large_fails_its_step(self):
        """The step pipes into tee: without pipefail the failure would be lost."""
        (self.temp / "verdict").mkdir()
        text = script("id: sizes\n")
        for size, code in ((words.MAX_ARCHIVE, 0), (words.MAX_ARCHIVE + 1, 1)):
            row = {"name": "words-ubuntu-22.04-1-a1-1", "size_in_bytes": size, "workflow_run": {"id": 5}}
            (self.temp / "verdict" / "artifacts.jsonl").write_text(json.dumps(row) + "\n")
            self.assertEqual(self.run_script(text, GITHUB_RUN_ID="5", GITHUB_RUN_ATTEMPT="1").returncode, code)


class Fetch(g3.VerdictFetchRetry):
    """G3's tests of the verdict's fetch step, on this workflow: every call is tried 3 times and a failed try leaves nothing behind."""

    def setUp(self):
        self.addCleanup(setattr, g3, "FIRSTBLIND", g3.FIRSTBLIND)
        g3.FIRSTBLIND = WORKFLOW
        os.environ.setdefault("TMPDIR", tempfile.gettempdir())
        super().setUp()


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(loader.loadTestsFromTestCase(c) for c in (Steps, Fetch))


if __name__ == "__main__":
    unittest.main()
