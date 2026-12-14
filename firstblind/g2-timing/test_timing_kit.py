"""Checks of the G2 timing smoke kit (no MATLAB). Run: python3 -I -B firstblind/g2-timing/test_timing_kit.py

- The committed MANIFEST.txt is what make_input.py writes for the committed SEED, so the dispatched run can't be the
  first place a generator change shows up.
- The workflow runs every step g2_step.m knows, once per run, in the same order in both runs, and nothing else.
"""
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
WORKFLOW = REPO / ".github" / "workflows" / "ref-g2-timing.yml"
FAMILIES = ("c", "mb", "mw", "cm", "nm", "nm4", "mwd")


class TimingKit(unittest.TestCase):
    def test_committed_manifest_is_what_the_seed_generates(self):
        seed = (HERE / "SEED").read_text()
        self.assertRegex(seed, r"\A[0-9]{1,19}\n\Z")
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "kit"
            proc = subprocess.run([sys.executable, "-I", "-B", str(REPO / "firstblind" / "g2" / "make_input.py"),
                                   "--seed", seed.strip(), "--profile", "smoke", "--out", str(out)],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual((out / "MANIFEST.txt").read_bytes(), (HERE / "MANIFEST.txt").read_bytes())

    def test_workflow_steps_match_g2_step(self):
        source = (HERE / "g2_step.m").read_text()
        families = re.search(r"\^\(([a-z0-9|]+)\)_\(268\|379\)\$", source)[1].split("|")
        self.assertEqual(sorted(families), sorted(FAMILIES))
        text = WORKFLOW.read_text()
        clean = re.findall(r"graph_session_clean\('results/session/pair/clean', '([a-z0-9_]+)', @\(\) g2_step\('clean', '\1'\)\)", text)
        probed = re.findall(r"graph_session_probed\('results/session/pair/probed', '([a-z0-9_]+)', @\(\) g2_step\('probed', '\1'\)\)", text)
        self.assertEqual(clean, probed)
        self.assertEqual(sorted(clean), sorted(f"{f}_{n}" for f in FAMILIES for n in (268, 379)))
        self.assertEqual(clean[-2:], ["mwd_268", "mwd_379"])  # the likely slowest steps run last
        self.assertEqual(text.count("graph_session_clean("), 14)
        self.assertEqual(text.count("graph_session_probed("), 14)
        self.assertEqual(len(re.findall(r"- \{os: ubuntu-2[24]\.04, draw: [0-9]+\}", text)), 48)


if __name__ == "__main__":
    unittest.main()
