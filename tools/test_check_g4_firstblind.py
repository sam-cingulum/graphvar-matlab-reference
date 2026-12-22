#!/usr/bin/env python3
"""Self-test of tools/check_g4_firstblind.py: the committed workflow passes, and every changed copy is refused by the rule that it breaks and by no
other. No MATLAB. Python 3 stdlib; PyYAML only where it is installed."""
import pathlib
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_g4_firstblind as C  # noqa: E402

ROOT = HERE.parent
FLOW, LIMITS, TIMES = f".github/workflows/{C.NAME}", "firstblind/g4/LIMITS.tsv", "firstblind/g4/SMOKE_TIMES.tsv"
FILES = {n: (ROOT / n).read_text(encoding="utf-8") for n in (FLOW, f".github/workflows/{C.MODEL}", LIMITS, TIMES, "firstblind/g4/words.py")}
LOG = C.LOG

# (rule, a text of the workflow, the text in its place, how often the text stands there)
CHANGES = [
    ("start", "  workflow_dispatch:\n", "  push:\n  workflow_dispatch:\n", 1),
    ("start", "        options: [1M, 1R]\n", "        options: [1M, 1R, 2J]\n", 1),
    ("start", "permissions:\n  contents: read\nenv:", "permissions:\n  contents: write\nenv:", 1),
    ("start", '  MKL_NUM_THREADS: "1"\n', '  MKL_NUM_THREADS: "4"\n', 1),
    ("jobs", "    name: reference (${{ matrix.os }}, ${{ matrix.draw }})\n", "    name: draw (${{ matrix.os }}, ${{ matrix.draw }})\n", 1),
    ("jobs", "      fail-fast: false\n", "      fail-fast: true\n", 1),
    ("jobs", "      LANE: ${{ needs.plan.outputs.lane }}\n      G4_FIRST", "      LANE: 1M\n      G4_FIRST", 1),
    ("attempt", 'test "$GITHUB_RUN_ATTEMPT" = 1\n', 'test "$GITHUB_RUN_ATTEMPT" -ge 1\n', 3),
    ("plan", '[ "$REF" = refs/heads/main ] || {', '[ "$REF" != refs/heads/x ] || {', 1),
    ("plan", '| tee -a "$GITHUB_OUTPUT"\n  reference:', '| tee -a "$GITHUB_OUTPUT" || true\n  reference:', 1),
    ("plan", "          python3 -I -B firstblind/g4/test_kit.py\n", "", 1),
    ("plan", "      tag: ${{ steps.plan.outputs.tag }}\n", "", 1),
    ("order", "      - id: tree\n", "      - name: Another MATLAB\n        uses: matlab-actions/run-command@x\n      - id: tree\n", 1),
    ("order", '      - name: "Words archive 9 (', '      - name: "Words archive 8 (', 1),
    ("clock", "date +%s) - 60 ))", "date +%s) + 600 ))", 1),
    ("budget", 'set -euo pipefail\n          python3 -I -B firstblind/g4/words.py budget', "python3 -I -B firstblind/g4/words.py budget", 1),
    ("kit", 'kit.py take "$archive" "$file" "$LANE"', 'kit.py take "$archive" "$file" 1M', 1),
    ("kit", "https://github.com/$GITHUB_REPOSITORY/releases", "https://example.org/$GITHUB_REPOSITORY/releases", 1),
    ("kit", 'echo "G4_KIT=$RUNNER_TEMP/g4/lane"', 'echo "G4_KIT=$RUNNER_TEMP/g4/kit"', 1),
    ("same", "        uses: ./gate/open\n", "        uses: ./gate/open\n        continue-on-error: true\n", 1),
    ("same", "gate open || [ $? -eq 1 ]\n", "gate open || true\n", 1),
    ("same", "gate/cpu_guard.sh results/session/cpu.txt", "true results/session/cpu.txt", 1),
    ("same", "for delay in 10 30 0; do", "for delay in 0; do", 1),
    ("steps", "@() ref_g4fn(", "@() ref_g4body(", 72),
    ("steps", "'c', 'clean'))", "'ma', 'clean'))", 2),
    ("steps", "timeout-minutes: ${{ fromJSON(needs.plan.outputs.limits).bare }}", "timeout-minutes: 60", 2),
    ("steps", " && steps.pre_p_n379_cz.outputs.go == 'true'", "", 1),
    ("steps", f"reap {LOG} probed few\n", f"reap {LOG} probed few || true\n", 1),
    ("steps", "words.py stop clean env ", "words.py stop probed env ", 1),
    ("steps", "steps.begin_clean.outcome == 'success' && inputs.lane == '1R'", "steps.begin_clean.outcome == 'success' && inputs.lane == '1M'", 27),
    ("pair", "&& steps.tree.outcome == 'success' }}", "&& steps.tree.outcome != 'skipped' }}", 1),
    ("pair", "&& steps.tree.outcome == 'success' }}", "&& !cancelled() && steps.tree.outcome == 'success' }}", 1),
    ("pair", 'words.py check-tree results/g4 "$LANE"', 'words.py check-tree results/g4 "$LANE" || true', 1),
    ("pair", '"$G4_KIT" drivers gate tools firstblind', "drivers gate tools firstblind", 1),
    ("limits", "    timeout-minutes: 350\n", "    timeout-minutes: 360\n", 1),
    ("record", "        if: ${{ always() && steps.cpu.outputs.approved != '' }}\n", "        if: ${{ steps.cpu.outputs.approved != '' }}\n", 1),
    ("record", "            results/session/timing/step_seconds.tsv\n", "", 1),
    ("record", " --member kit.txt", "", 1),
    ("record", "          retention-days: 90\n      - name: Upload (gate", "          retention-days: 5\n      - name: Upload (gate", 1),
    ("steps.tsv", "steps.tsv 1M text=", "steps.tsv 1M env=${{ steps.c_env.outcome }} text=", 1),
    ("steps.tsv", "n268-c=${{ steps.c_n268_c.outcome }}", "n268-c=${{ steps.p_n268_c.outcome }}", 1),
    ("words", "words.py pack results/session/pair/clean_run ", "words.py pack results/g4 ", 1),
    ("words", "&& steps.finish.outcome == 'success' }}", "&& steps.finish.outcome != 'cancelled' }}", 1),
    ("words", "/words/part-2/\n", "/words/part-1/\n", 1),
    ("verdict", "--require pair/side_effects.txt=NO_OBSERVED_WORD_EFFECT", "--member pair/side_effects.txt", 1),
    ("verdict", 'set -euo pipefail\n          python3 -I -B firstblind/g4/words.py check-sizes', "python3 -I -B firstblind/g4/words.py check-sizes", 1),
    ("verdict", '[ "$SIZES" = success ] && [ "$JUDGE" = success ]', '[ "$SIZES" = success ] || [ "$JUDGE" = success ]', 1),
    ("quiet", "          tree=results/session/pair/clean_run\n", "          cat results/session/timing/clean.tsv\n          tree=results/session/pair/clean_run\n", 1),
    ("quiet", "          tree=results/session/pair/clean_run\n", '          echo x >> "$GITHUB_STEP_SUMMARY"\n          tree=results/session/pair/clean_run\n', 1),
    ("quiet", "--member timing/step_seconds.tsv ", "--outcomes timing/outcomes.tsv --member timing/step_seconds.tsv ", 1),
    ("quiet", "            !results/session/pair/clean_run/\n", "", 1),
]
# the same for the table of limits
TABLE = [
    ("limits", "1M\tbare\t5\t", "1M\tbare\t15\t", 1),                          # both runs come to 355 minutes
    ("limits", "1M\ttext\t5\t", "1M\ttext\tPENDING\t", 1),
    ("limits", "1R\tfew\t5\t", "1R\tfew2\t5\t", 1),
    ("limits", "1M\ttext\t5\t3\t", "1M\ttext\t5\tPENDING\t", 1),              # some holdout limits, but not all
    ("limits", "1M\ttext\t5\t3\t", "1M\ttext\t5\t2\t", 1),                    # below the least limit
    ("limits", "1M\tn379-ma\t20\t21\t", "1M\tn379-ma\t20\t20\t", 1),          # below twice the slowest smoke time
    ("limits", "1R\tn379-nd\t50\t45\t", "1R\tn379-nd\t50\t44\t", 1),
]


class Check(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        for name, text in FILES.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text, encoding="utf-8")

    def rules(self):
        return sorted({rule for rule, _ in C.check(self.root)})

    def test_the_committed_workflow_passes(self):
        self.assertEqual(C.check(ROOT), [])
        self.assertEqual(self.rules(), [])

    def test_every_change_is_refused_by_its_rule_alone(self):
        for name, changes in ((FLOW, CHANGES), (LIMITS, TABLE)):
            for rule, old, new, count in changes:
                with self.subTest(rule=rule, new=new[:70]):
                    self.assertEqual(FILES[name].count(old), count)
                    (self.root / name).write_text(FILES[name].replace(old, new), encoding="utf-8")
                    self.assertEqual(self.rules(), [rule])
                    (self.root / name).write_text(FILES[name], encoding="utf-8")

    def test_every_rule_has_a_change(self):
        rules = {line.split()[0] for line in C.__doc__.split('is wrong".\n\n', 1)[1].splitlines() if line and not line.startswith(" ")}
        self.assertEqual(rules, {c[0] for c in CHANGES + TABLE})

    def test_the_workflow_is_yaml(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML is not installed")
        jobs = yaml.safe_load(FILES[FLOW])["jobs"]
        self.assertEqual(list(jobs), ["plan", "reference", "verdict"])
        steps = jobs["reference"]["steps"]
        W = C.load_words(ROOT)
        self.assertEqual(sum("run-command@" in s.get("uses", "") for s in steps), 72)
        self.assertTrue(all("timeout-minutes" in s for s in steps if "run-command@" in s.get("uses", "")))
        self.assertEqual(len(steps), len(C.order(W)))


if __name__ == "__main__":
    unittest.main()
