"""Shape of .github/workflows/ref-g3-firstblind.yml and ref-g3-timing.yml against drivers/g3/g3_step.m, words.py and the private
scorer's contract (cingulum-cpm tests/parity/g3_graph_firstblind/score_run.py). Python 3 stdlib; python3 -I -B
firstblind/g3/test_workflow.py"""
import pathlib
import re
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
FIRSTBLIND = (REPO / ".github" / "workflows" / "ref-g3-firstblind.yml").read_text()
TIMING = (REPO / ".github" / "workflows" / "ref-g3-timing.yml").read_text()
sys.path.insert(0, str(HERE))
import words  # noqa: E402

ALL = list(words.STEPS)
TIMING_STEPS = ALL + [words.FN_STEP]


def role_steps(text, role):
    """[(session step, part, timeout minutes, step id)] of a role's MATLAB steps, in file order."""
    fn = "graph_session_clean" if role == "clean" else "graph_session_probed"
    pre = "c" if role == "clean" else "p"
    out = []
    pat = (r"      - id: (" + pre + r"_[a-z0-9_]+)\n        name: \"[^\n]*\"\n        if: [^\n]*\n        timeout-minutes: ([0-9]+)\n"
           r"        uses: [^\n]*\n        with:\n          command: ([^\n]*)\n")
    for sid, minutes, command in re.findall(pat, text):
        m = re.fullmatch(r"addpath\('gate'\); graph_release_check\(\); rmpath\('gate'\); maxNumCompThreads\(1\); "
                         r"addpath\('gate/session'\); addpath\('drivers'\); addpath\('drivers/g3'\); " + fn +
                         r"\('results/session/pair/" + role + r"', '([a-z0-9_]+)', @\(\) g3_step\('" + role + r"', '([A-Za-z0-9-]+)'\)\)",
                         command)
        assert m, command
        out.append((m[1], m[2], int(minutes), sid))
    return out


class Both(unittest.TestCase):
    def check_steps(self, text, steps):
        clean, probed = role_steps(text, "clean"), role_steps(text, "probed")
        want = [(s, p, m) for p, s, m in steps]
        self.assertEqual([c[:3] for c in clean], want)
        self.assertEqual([c[:3] for c in probed], want)
        self.assertEqual([c[3] for c in clean], [f"c_{s}" for _, s, _ in steps])
        self.assertEqual([c[3] for c in probed], [f"p_{s}" for _, s, _ in steps])
        self.assertEqual(text.count("graph_session_clean("), len(steps))
        self.assertEqual(text.count("graph_session_probed("), len(steps))
        self.assertEqual(text.count("addpath('drivers/g3'); "), 2 * len(steps))
        for rec in (r"firstblind/g3-timing'", r"results/g2", r"g2_step"):
            self.assertNotRegex(text, rec)

    def check_common(self, text):
        # The paired session's rules: the first step is the rerun refusal, a refused CPU skips the rest.
        steps = text.split("    steps:\n", 1 if "plan:" not in text else 1)
        body = text.split("    name: reference (${{ matrix.os }}, ${{ matrix.draw }})\n", 1)[1].split("    steps:\n", 1)[1]
        first = re.search(r"      (?:#[^\n]*\n      )*- (name|uses|id): ([^\n]*)\n(?:        [^\n]*\n)*", body)[0]
        self.assertIn("Attempt 1 only (never a rerun)", first)
        self.assertIn('run: test "$GITHUB_RUN_ATTEMPT" = 1\n', first)
        self.assertLess(body.index("GITHUB_RUN_ATTEMPT"), body.index("name: Approved CPU only"))
        self.assertIn("python3 -I gate/pair_gate.py begin-clean results/session/pair results/g3 results/session/gate", text)
        self.assertIn("python3 -I gate/pair_gate.py begin-probed results/session/pair results/g3 results/session/gate", text)
        self.assertIn("python3 -I gate/pair_gate.py reopen results/session/pair results/g3 ", text)
        self.assertIn("python3 -I gate/pair_gate.py finish results/session/pair results/g3 results/session/gate", text)
        # The driver's scratch folder is outside the compared tree, and nothing but words files is in it before the probed run.
        self.assertIn('echo "G3_WORK=$RUNNER_TEMP/g3work" >> "$GITHUB_ENV"', text)
        self.assertIn('echo "G3_KIT=$kit" >> "$GITHUB_ENV"', text)
        tree = text.index("python3 -I -B firstblind/g3/words.py check-tree results/g3")
        self.assertLess(text.index("c_" + ALL[-1][1] + "\n"), tree)
        self.assertLess(tree, text.index("- id: begin_probed"))
        self.assertIn("steps.tree.outcome == 'success'", text.split("- id: begin_probed", 1)[1].split("\n      - ", 1)[0])
        self.assertLess(text.index("- id: begin_probed"), text.index("- id: p_" + ALL[0][1] + "\n"))
        # Every clean step's outcome is recorded for the scorer, in STEPS order.
        self.assertRegex(text, r"words\.py steps results/session/timing/steps\.tsv (g3|timing) ")
        self.assertIn("firstblind/g3/words.py check-parts \"$kit\" ", text)
        self.assertNotIn("--profile g2", text)
        self.assertNotIn("drivers/ref_nm2.m", text)

    def test_step_outcomes_are_listed_for_every_part_in_order(self):
        for text, steps, kind in ((FIRSTBLIND, ALL, "g3"), (TIMING, TIMING_STEPS, "timing")):
            line = re.search(r"words\.py steps results/session/timing/steps\.tsv " + kind + r" ([^\n]*)\n", text)[1]
            self.assertEqual(re.findall(r"([A-Za-z0-9-]+)=\$\{\{ steps\.(c_[a-z0-9_]+)\.outcome \}\}", line),
                             [(p, f"c_{s}") for p, s, _ in steps])
            self.assertEqual(re.sub(r"[A-Za-z0-9-]+=\$\{\{ steps\.c_[a-z0-9_]+\.outcome \}\}", "", line).strip(), "")


class FirstblindShape(Both):
    def test_steps(self):
        self.check_steps(FIRSTBLIND, ALL)
        self.assertEqual(len(ALL), 20)
        self.assertNotIn("'inj'", FIRSTBLIND.replace("'inj')", ""))

    def test_common(self):
        self.check_common(FIRSTBLIND)

    def test_the_job_names_and_artifact_names_are_the_scorers(self):
        text = FIRSTBLIND
        self.assertIn("    name: reference (${{ matrix.os }}, ${{ matrix.draw }})\n", text)
        self.assertIn("name: draw-${{ matrix.os }}-${{ matrix.draw }}-a${{ github.run_attempt }}\n", text)
        ks = re.findall(r"name: words-\$\{\{ matrix\.os \}\}-\$\{\{ matrix\.draw \}\}-a\$\{\{ github\.run_attempt \}\}"
                        r"-([0-9]+)\n          path: \$\{\{ runner\.temp \}\}/words/part-\1/\n", text)
        self.assertEqual([int(k) for k in ks], list(range(1, words.MAX_PARTS + 1)))
        for k in ks:
            self.assertIn(f"fromJSON(steps.pack.outputs.parts) >= {k} }}}}", text)
        self.assertNotRegex(text, r"name: (draw|words)-[^\n]*\n[^\n]*\n[^\n]*retention-days: [0-8]?[0-9]\n")

    def test_the_draw_record_holds_only_what_the_verdict_and_the_scorer_read(self):
        record = FIRSTBLIND.split("- name: Draw record", 1)[1].split("if-no-files-found", 1)[0]
        paths = re.findall(r"results/session/([a-z0-9_/]+\.(?:txt|tsv))\n", record)
        verdict = FIRSTBLIND.split("  verdict:\n", 1)[1]
        allowed = {"cpu.txt", "refused.txt", "gate/gate_open.txt"}
        allowed |= set(re.findall(r"--(?:member|outcomes) ([a-z0-9_/]+\.(?:txt|tsv))", verdict))
        allowed |= set(re.findall(r"--require ([a-z0-9_/]+\.txt)=", verdict))
        self.assertEqual(set(paths), allowed)
        for need in ("kit.txt", "words/manifest.tsv", "gate/gate_close.txt", "pair/pair_verdict.txt", "timing/steps.tsv"):
            self.assertIn(need, paths)
        self.assertIn("--outcomes timing/outcomes.tsv", verdict)

    def test_the_words_are_the_clean_run_after_the_pair_gate_passed_and_are_never_rewritten(self):
        pack = FIRSTBLIND.split("- id: pack", 1)[1].split("\n      # ", 1)[0]
        self.assertIn("steps.finish.outcome == 'success'", pack)
        self.assertIn("words.py pack results/session/pair/clean_run ", pack)
        self.assertIn('"$RUNNER_TEMP/words" results/session/words/manifest.tsv', pack)
        session = FIRSTBLIND.split("- name: Upload (gate, pair and timing records", 1)[1].split("\n      - ", 1)[0]
        self.assertIn("!results/session/pair/clean_run/", session)
        self.assertNotIn("sed ", pack)

    def test_the_kit_is_the_committed_one_built_the_way_the_private_side_builds_it(self):
        text = FIRSTBLIND
        self.assertIn('[ "$REF" = refs/heads/main ]', text)
        self.assertIn("file=firstblind/g3/SMOKE", text)
        self.assertIn("file=firstblind/g3/HOLDOUT", text)
        self.assertIn("label=SEED; else", text)
        self.assertIn("label=SMOKE_SEED", text)
        self.assertIn('words.py kit-txt "$file" "$kit" results/session/kit.txt', text)
        self.assertIn('--profile g3 --label "$label" --out "$kit" "${outcomes[@]}"', text)
        self.assertIn("outcomes=(--outcomes firstblind/g3/TIMING_OUTCOMES.json)", text)
        # the registered outcomes are REQUIRED (no ANY in the kit smoke or the holdout), checked before any MATLAB step
        self.assertIn("test -f firstblind/g3/TIMING_OUTCOMES.json || {", text)
        self.assertIn("test -f firstblind/g3/TIMING_RUN.json || {", text)
        self.assertIn('sha256sum "$file" firstblind/g3/TIMING_OUTCOMES.json firstblind/g3/TIMING_RUN.json >> results/session/inputs_sha256.txt', text)
        self.assertNotIn("if [ -f firstblind/g3/TIMING_OUTCOMES.json ]", text)
        self.assertIn('g3_outcomes.py check "$kit" --registered firstblind/g3/TIMING_OUTCOMES.json', text)
        self.assertIn('g3_outcomes.py "$G3_KIT" "$tree" results/session --registered firstblind/g3/TIMING_OUTCOMES.json', text)
        self.assertIn('words.py check-tree results/g3 "$G3_KIT"', text)
        self.assertIn('results/session/words/manifest.tsv "$G3_KIT")', text)
        self.assertLess(text.index("g3_outcomes.py check"), text.index("matlab-actions/run-command"))
        self.assertNotIn("--profile smoke", text)
        self.assertNotIn("--profile timing", text)
        self.assertIn("matrix: ${{ fromJSON(needs.plan.outputs.matrix) }}", text)
        self.assertIn("python3 -I -B firstblind/g3/test_words.py", text)

    def test_the_verdict_checks_sizes_and_judges_and_hooks_the_vault(self):
        verdict = FIRSTBLIND.split("  verdict:\n", 1)[1]
        self.assertIn("words.py check-sizes", verdict)
        self.assertIn("gate/run_verdict.py judge", verdict)
        self.assertIn("name: run-summary-a${{ github.run_attempt }}", verdict)
        self.assertIn('[ "$SIZES" = success ] && [ "$JUDGE" = success ]', verdict)

    def test_the_scorers_constants_are_these(self):
        """score_run.py names the workflow file, the job name pattern and the words pattern; they must be these."""
        self.assertEqual(words.OSES, ("ubuntu-22.04", "ubuntu-24.04"))
        for name in ("g3_F1.jsonl", "g3_F10-268.jsonl", "g3_env.jsonl", "blobs/J1__res.bin"):
            self.assertIsNotNone(words.WORDS_PATH.fullmatch(name))
        self.assertEqual(words.MAX_ARCHIVE, 1_500_000_000)


class TimingShape(Both):
    def test_steps(self):
        self.check_steps(TIMING, TIMING_STEPS)
        self.assertEqual(len(TIMING_STEPS), 21)

    def test_common(self):
        self.check_common(TIMING)

    def test_the_kit_is_the_committed_timing_kit_and_never_has_outcomes(self):
        self.assertIn('--seed "$(cat firstblind/g3-timing/SEED)" --profile timing --label TIMING_SEED --out "$kit"', TIMING)
        self.assertIn('cmp firstblind/g3-timing/MANIFEST.txt "$kit/MANIFEST.txt"', TIMING)
        self.assertNotIn("--outcomes firstblind", TIMING)
        self.assertIn('g3_outcomes.py check "$kit"\n', TIMING)
        self.assertNotIn("--registered", TIMING)
        self.assertNotIn("TIMING_OUTCOMES.json)", TIMING)
        self.assertRegex((HERE.parent / "g3-timing" / "SEED").read_text(), r"^[1-9][0-9]{0,18}\n$")
        manifest = (HERE.parent / "g3-timing" / "MANIFEST.txt").read_text().splitlines()
        self.assertTrue(manifest and all(re.fullmatch(r"[0-9a-f]{64}  \S+", l) for l in manifest))
        self.assertEqual([l.split("  ")[1] for l in manifest], sorted(l.split("  ")[1] for l in manifest))

    def test_twelve_draws_per_os_and_the_records_are_kept(self):
        for os_ in words.OSES:
            self.assertEqual(len(re.findall(r"- \{os: " + re.escape(os_) + r", draw: [0-9]+\}", TIMING)), 12)
        self.assertIn("name: records-${{ matrix.os }}-${{ matrix.draw }}", TIMING)
        self.assertIn("name: draw-${{ matrix.os }}-${{ matrix.draw }}-a${{ github.run_attempt }}", TIMING)
        verdict = TIMING.split("  verdict:\n", 1)[1]
        self.assertIn("--member timing/observed.tsv --member timing/steps.tsv --outcomes timing/outcomes.tsv", verdict)
        # the run's draw record for g3_outcomes.py register, written from the same fetched listings and archives the verdict judged
        tail = verdict.split("--outcomes timing/outcomes.tsv", 1)[1]
        self.assertIn('g3_outcomes.py plan "$RUNNER_TEMP/verdict/jobs.jsonl" "$RUNNER_TEMP/verdict/artifacts.jsonl"', tail)
        self.assertIn('"$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" "$GITHUB_SHA" "$RUNNER_TEMP/verdict/plan.json"', tail)
        self.assertEqual(tail.count("if: ${{ always() }}"), 2)
        self.assertIn("name: timing-plan-a${{ github.run_attempt }}", tail)
        self.assertNotRegex(tail, r"name: (draw|words)-")
        record = TIMING.split("- name: Draw record", 1)[1].split("if-no-files-found", 1)[0]
        self.assertIn("results/session/timing/observed.tsv", record)
        self.assertNotIn("words/manifest.tsv", record)


if __name__ == "__main__":
    unittest.main()
