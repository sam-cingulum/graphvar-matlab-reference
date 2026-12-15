"""Shape of .github/workflows/ref-g2-firstblind.yml against g2_step.m, words.py and the private scorer's contract.
Python 3 stdlib; python3 -I -B firstblind/g2/test_workflow.py"""
import pathlib
import re
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "ref-g2-firstblind.yml"
sys.path.insert(0, str(HERE))
import words  # noqa: E402

FAMILIES = ("c", "mb", "mw", "mwd", "cm", "nm", "nm4", "nm2")


class WorkflowShape(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = WORKFLOW.read_text()

    def test_every_step_of_g2_step_runs_once_per_role_in_the_same_order(self):
        source = (HERE / "g2_step.m").read_text()
        families = re.search(r"\^\(([a-z0-9|]+)\)_\(268\|379\)\$", source)[1].split("|")
        self.assertEqual(sorted(families), sorted(FAMILIES))
        clean = re.findall(r"graph_session_clean\('results/session/pair/clean', '([a-z0-9_]+)', "
                           r"@\(\) g2_step\('clean', '\1'\)\)", self.text)
        probed = re.findall(r"graph_session_probed\('results/session/pair/probed', '([a-z0-9_]+)', "
                            r"@\(\) g2_step\('probed', '\1'\)\)", self.text)
        self.assertEqual(clean, probed)
        self.assertEqual(sorted(clean), sorted(f"{f}_{n}" for f in FAMILIES for n in (268, 379)))
        self.assertEqual(self.text.count("graph_session_clean("), 16)
        self.assertEqual(self.text.count("graph_session_probed("), 16)
        self.assertEqual(self.text.count("addpath('firstblind/g2'); "), 32)
        self.assertNotIn("firstblind/g2-timing'", self.text)          # the timing smoke's g2_step must not shadow it
        self.assertNotIn("results/g2t", self.text)

    def test_the_job_names_and_artifact_names_are_the_scorers(self):
        self.assertIn("    name: reference (${{ matrix.os }}, ${{ matrix.draw }})\n", self.text)
        self.assertIn("name: draw-${{ matrix.os }}-${{ matrix.draw }}-a${{ github.run_attempt }}\n", self.text)
        ks = re.findall(r"name: words-\$\{\{ matrix\.os \}\}-\$\{\{ matrix\.draw \}\}-a\$\{\{ github\.run_attempt \}\}"
                        r"-([0-9]+)\n          path: \$\{\{ runner\.temp \}\}/words/part-\1/\n", self.text)
        self.assertEqual([int(k) for k in ks], list(range(1, words.MAX_PARTS + 1)))
        for k in ks:
            self.assertIn(f"fromJSON(steps.pack.outputs.parts) >= {k} }}}}", self.text)
        self.assertNotRegex(self.text, r"name: (draw|words)-[^\n]*\n[^\n]*\n[^\n]*retention-days: [0-8]?[0-9]\n")

    def test_the_reference_job_refuses_a_rerun_before_anything_else(self):
        steps = self.text.split("    name: reference (${{ matrix.os }}, ${{ matrix.draw }})\n", 1)[1].split("    steps:\n", 1)[1]
        first = re.search(r"      - (name|uses|id): ([^\n]*)\n(?:        [^\n]*\n)*", steps)[0]
        self.assertIn('name: Attempt 1 only (never a rerun)', first)
        self.assertIn('run: test "$GITHUB_RUN_ATTEMPT" = 1\n', first)
        self.assertNotIn("if:", first)
        self.assertLess(steps.index("GITHUB_RUN_ATTEMPT"), steps.index("name: Approved CPU only"))

    def test_the_draw_record_holds_only_what_the_verdict_and_the_scorer_read(self):
        record = self.text.split("- name: Draw record", 1)[1].split("if-no-files-found", 1)[0]
        paths = re.findall(r"results/session/([a-z0-9_/]+\.(?:txt|tsv))\n", record)
        verdict = self.text.split("  verdict:\n", 1)[1]
        allowed = {"cpu.txt", "refused.txt", "gate/gate_open.txt"}
        allowed |= set(re.findall(r"--(?:member|outcomes) ([a-z0-9_/]+\.(?:txt|tsv))", verdict))
        allowed |= set(re.findall(r"--require ([a-z0-9_/]+\.txt)=", verdict))
        self.assertEqual(set(paths), allowed)
        for need in ("kit.txt", "words/manifest.tsv", "gate/gate_close.txt", "pair/pair_verdict.txt"):
            self.assertIn(need, paths)
        self.assertIn("--outcomes timing/outcomes.tsv", verdict)

    def test_the_words_are_the_clean_run_after_the_pair_gate_passed(self):
        pack = self.text.split("- id: pack", 1)[1].split("\n      - ", 1)[0]
        self.assertIn("steps.finish.outcome == 'success'", pack)
        self.assertIn("words.py pack results/session/pair/clean_run ", pack)
        self.assertIn('"$RUNNER_TEMP/words" results/session/words/manifest.tsv', pack)
        session = self.text.split("- name: Upload (gate, pair and timing records", 1)[1].split("\n      - ", 1)[0]
        self.assertIn("!results/session/pair/clean_run/", session)

    def test_the_kit_is_the_committed_one_and_runs_only_on_main(self):
        self.assertIn('[ "$REF" = refs/heads/main ]', self.text)
        self.assertIn("file=firstblind/g2/SMOKE", self.text)
        self.assertIn("file=firstblind/g2/HOLDOUT", self.text)
        self.assertIn('words.py kit-txt "$file" "$kit" results/session/kit.txt', self.text)
        self.assertIn("--profile g2 --out", self.text)
        self.assertNotIn("--profile smoke", self.text)
        self.assertIn("matrix: ${{ fromJSON(needs.plan.outputs.matrix) }}", self.text)

    def test_the_verdict_checks_sizes_and_judges_and_hooks_the_vault(self):
        verdict = self.text.split("  verdict:\n", 1)[1]
        self.assertIn("words.py check-sizes", verdict)
        self.assertIn("gate/run_verdict.py judge", verdict)
        self.assertIn("name: run-summary-a${{ github.run_attempt }}", verdict)
        self.assertIn('[ "$SIZES" = success ] && [ "$JUDGE" = success ]', verdict)


if __name__ == "__main__":
    unittest.main()
