"""Shape of .github/workflows/ref-g3-firstblind.yml and ref-g3-timing.yml against drivers/g3/g3_step.m, words.py and the private
scorer's contract (cingulum-cpm tests/parity/g3_graph_firstblind/score_run.py). Python 3 stdlib; python3 -I -B
firstblind/g3/test_workflow.py"""
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
FIRSTBLIND = (REPO / ".github" / "workflows" / "ref-g3-firstblind.yml").read_text()
TIMING = (REPO / ".github" / "workflows" / "ref-g3-timing.yml").read_text()
sys.path.insert(0, str(HERE))
import words  # noqa: E402
import g3_outcomes  # noqa: E402

LOG = "results/session/timing/matlab_orphans.tsv"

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
            self.assertTrue(line.endswith(f" --orphans {LOG}"), line)       # the reaper's record marks a clean step that left MATLAB
            line = line[:-len(f" --orphans {LOG}")]
            self.assertEqual(re.findall(r"([A-Za-z0-9-]+)=\$\{\{ steps\.(c_[a-z0-9_]+)\.outcome \}\}", line),
                             [(p, f"c_{s}") for p, s, _ in steps])
            self.assertEqual(re.sub(r"[A-Za-z0-9-]+=\$\{\{ steps\.c_[a-z0-9_]+\.outcome \}\}", "", line).strip(), "")

    def test_no_matlab_process_outlives_its_step(self):
        """Every MATLAB step, clean and probed, is bracketed by gate/matlab_reaper.py: a check before (the step runs only if it
        passed) and a reap after, even after a failure or a timeout; the record is a member of the draw record."""
        for text, steps in ((FIRSTBLIND, ALL), (TIMING, TIMING_STEPS)):
            for role in ("clean", "probed"):
                begin = "begin_" + role
                n = 0
                for step, part, minutes, sid in role_steps(text, role):
                    n += 1
                    blocks = re.search(
                        r"      - id: pre_" + sid + r"\n        name: \"No MATLAB process running before: [^\n]*\"\n        if: \$\{\{ ([^\n]*) \}\}\n"
                        r"        run: python3 -I -B gate/matlab_reaper\.py check " + re.escape(LOG) + " " + role + " " + step + r"\n"
                        r"      - id: " + sid + r"\n        name: \"[^\n]*\"\n        if: \$\{\{ ([^\n]*) \}\}\n        timeout-minutes: " + str(minutes) + r"\n"
                        r"        uses: matlab-actions/run-command@[0-9a-f]{40}\n        with:\n          command: [^\n]*\n"
                        r"      - id: post_" + sid + r"\n        name: \"No MATLAB process left after: [^\n]*\"\n        if: \$\{\{ ([^\n]*) \}\}\n"
                        r"        run: python3 -I -B gate/matlab_reaper\.py reap " + re.escape(LOG) + " " + role + " " + step + r"\n", text)
                    self.assertIsNotNone(blocks, (role, sid))
                    pre_if, step_if, post_if = blocks.groups()
                    self.assertEqual(step_if, pre_if + f" && steps.pre_{sid}.outcome == 'success'")      # the step runs only after a clear check
                    self.assertIn("!cancelled()", pre_if)                     # a failed earlier step does not stop the check (or the next step)
                    self.assertIn(f"steps.{begin}.outcome == 'success'", pre_if)
                    self.assertEqual(post_if, f"always() && steps.cpu.outputs.approved == 'true' && steps.{begin}.outcome == 'success'")
                self.assertEqual(n, len(steps))
                self.assertEqual(text.count(f"gate/matlab_reaper.py check {LOG} {role} "), len(steps))
                self.assertEqual(text.count(f"gate/matlab_reaper.py reap {LOG} {role} "), len(steps))
            # the last reap is before the pair gate reopens the sealed run and the gate closes: no MATLAB runs while they judge
            self.assertLess(text.rindex("gate/matlab_reaper.py reap"), text.index('name: "Pair: reopen the sealed clean run'))
            self.assertLess(text.index("- id: post_c_" + ALL[-1][1] + "\n") if text is FIRSTBLIND else text.index("- id: post_c_fn\n"),
                            text.index("- id: tree\n"))
            self.assertLess(text.index("- id: begin_probed"), text.index("- id: pre_p_env\n"))
            # the reaper's record is kept: uploaded with the timing folder, a member of the draw record and of the verdict
            self.assertIn("            results/session/timing/\n", text)
            self.assertIn("            results/session/timing/matlab_orphans.tsv\n", text.split("- name: Draw record", 1)[1])
            self.assertIn("--member timing/matlab_orphans.tsv", text.split("  verdict:\n", 1)[1])
            self.assertIn("python3 -I -B gate/matlab_reaper.py", text)
            self.assertNotIn("pkill", text)
            self.assertNotIn("killall", text)
        self.assertIn("timing/matlab_orphans.tsv", g3_outcomes.TIMING_MEMBERS)

    def test_the_gate_census_runs_after_gate_open_and_fails_only_when_a_process_survives_kill(self):
        """After gate/open (step id setup) a reap with role gate and step open records and kills what the gate's probes left; it runs
        if always() && approved, exit 1 (found, gone) does not fail the step, exit 2 (survived KILL) does."""
        for text in (FIRSTBLIND, TIMING):
            census = re.search(
                r"      - id: setup\n(?:        [^\n]*\n)+?          out: results/session/gate\n"
                r"      - id: gate_open\n        name: \"[^\n]*\"\n        if: \$\{\{ always\(\) && steps\.cpu\.outputs\.approved == 'true' \}\}\n"
                r"        run: python3 -I -B gate/matlab_reaper\.py reap " + re.escape(LOG) + r" gate open \|\| \[ \$\? -eq 1 \]\n"
                r"      - id: begin_clean\n", text)
            self.assertIsNotNone(census)
            self.assertEqual(text.count("matlab_reaper.py reap " + LOG + " gate open"), 1)
            self.assertEqual(text.count("matlab_reaper.py check " + LOG + " gate"), 0)       # check never takes the gate role
            self.assertIn("A draw that hits the job's 360-minute cap is a measured result, not a harness fault.", text)

    def test_the_gate_open_line_accepts_exit_1_only_and_fails_on_2_and_3(self):
        """The shell line of gate_open (run by bash -e, as GitHub runs a step): exit 0 and 1 pass, 2 (survived KILL) and 3 (usage,
        refusal, an exception in the tool) fail; and the real tool refusing its arguments fails the line."""
        import subprocess
        import tempfile
        for text in (FIRSTBLIND, TIMING):
            line = re.search(r"      - id: gate_open\n(?:        [^\n]*\n)*?        run: ([^\n]*)\n", text)[1]
            tool = "python3 -I -B gate/matlab_reaper.py"
            self.assertTrue(line.startswith(tool + " reap "), line)
            for code, ok in ((0, True), (1, True), (2, False), (3, False)):
                stub = line.replace(tool, f"sh -c 'exit {code}' --", 1)
                got = subprocess.run(["bash", "-e", "-c", stub], capture_output=True, text=True).returncode
                self.assertEqual(got == 0, ok, (code, got))
            with tempfile.TemporaryDirectory(dir=str(pathlib.Path(__file__).resolve().parent)) as d:
                bad = line.replace(" gate open", " nogate open").replace(LOG, d + "/x.tsv")
                real = subprocess.run(["bash", "-e", "-c", bad], capture_output=True, text=True,
                                      cwd=str(pathlib.Path(__file__).resolve().parents[2]))
                self.assertNotEqual(real.returncode, 0, real.stdout + real.stderr)           # the step fails (bash's own status of the || test)
                self.assertIn("ROLE is clean or probed or gate", real.stderr)

    def test_the_env_step_has_150_minutes_and_the_job_360(self):
        for text, kind in ((FIRSTBLIND, "g3"), (TIMING, "timing")):
            for role in ("clean", "probed"):
                self.assertEqual([m for p, s, m, sid in role_steps(text, role) if p == "env"], [150])
            jobs = re.findall(r"\n  reference:\n(?:    [^\n]*\n|\n)*?    timeout-minutes: ([0-9]+)\n", text)
            self.assertEqual(jobs, ["360"])
            self.assertLessEqual(int(jobs[0]), 360)                            # GitHub-hosted runners allow at most 360 minutes
            self.assertEqual(int(jobs[0]), words.JOB_MINUTES)
            self.assertIn(f"run: python3 -I -B firstblind/g3/words.py budget {kind} 360 | tee results/session/budget.txt\n", text)
            # the arithmetic, from the workflow's own steps: it is words.py's, and it is recorded in the job
            steps = ALL + ([words.FN_STEP] if kind == "timing" else [])
            per_run = sum(m for _, _, m in steps)
            for role in ("clean", "probed"):
                self.assertEqual(sum(m for _, _, m, _ in role_steps(text, role)), per_run)
            sums = words.budget_text(kind, int(jobs[0]))
            self.assertIn(f"step timeouts sum to {per_run} min", sums)
            self.assertIn(f"2 x {per_run} = {2 * per_run} min", sums)
            if type(self) is Both:                                           # once, not once per profile class
                print(f"\n{kind}: " + sums.replace("\n", "\n    "), file=sys.stderr)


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

    def test_sixty_draws_per_os_and_the_records_are_kept(self):
        # Run 50319345983 refused 9 of 24 draws for their CPU; run 50356364567 approved 14 of 40 on 24.04 (a yield of about 35%), and 40 draws
        # at that yield fall under the 12 `register` needs about once in five runs. The registration needs g3_outcomes.MIN_DRAWS approved
        # draws on each OS, so the matrix has 60 per OS, numbered 1..60 with no gap.
        self.assertEqual(g3_outcomes.MIN_DRAWS, 12)
        for os_ in words.OSES:
            self.assertEqual([int(d) for d in re.findall(r"- \{os: " + re.escape(os_) + r", draw: ([0-9]+)\}", TIMING)], list(range(1, 61)))
        self.assertEqual(len(re.findall(r"- \{os: [^,]+, draw: [0-9]+\}", TIMING)), 120)
        self.assertGreaterEqual(60 * 0.20, g3_outcomes.MIN_DRAWS)             # 12 approved even at a 20% yield
        # the chance of fewer than MIN_DRAWS approved draws at a 35% yield, binomial, exact
        below = sum(math.comb(60, k) * 0.35 ** k * 0.65 ** (60 - k) for k in range(g3_outcomes.MIN_DRAWS))
        self.assertLess(below, 0.01)
        self.assertGreater(sum(math.comb(40, k) * 0.35 ** k * 0.65 ** (40 - k) for k in range(g3_outcomes.MIN_DRAWS)), 0.1)   # 40 draws were too few
        # the kit smoke and G3's own draws are not the timing smoke's: they keep their rulings
        self.assertEqual((words.SMOKE_MAX_DRAWS, words.HOLDOUT_DRAWS), (12, 60))
        self.assertIn("name: records-${{ matrix.os }}-${{ matrix.draw }}", TIMING)
        self.assertIn("name: draw-${{ matrix.os }}-${{ matrix.draw }}-a${{ github.run_attempt }}", TIMING)
        verdict = TIMING.split("  verdict:\n", 1)[1]
        self.assertIn("--member timing/observed.tsv --member timing/steps.tsv --member timing/matlab_orphans.tsv --outcomes timing/outcomes.tsv", verdict)
        # the run's draw record for g3_outcomes.py register, written from the same fetched listings and archives the verdict judged
        tail = verdict.split("--outcomes timing/outcomes.tsv", 1)[1]
        self.assertIn('g3_outcomes.py plan "$RUNNER_TEMP/verdict/jobs.jsonl" "$RUNNER_TEMP/verdict/artifacts.jsonl"', tail)
        self.assertIn('"$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" "$GITHUB_SHA" "$RUNNER_TEMP/verdict/plan.json"', tail)
        self.assertEqual(tail.count("if: ${{ always() }}"), 2)
        self.assertIn("name: timing-plan-a${{ github.run_attempt }}", tail)
        self.assertNotRegex(tail, r"name: (draw|words)-")
        record = TIMING.split("- name: Draw record", 1)[1].split("if-no-files-found", 1)[0]
        self.assertIn("results/session/timing/observed.tsv", record)
        # the plan reads exactly the members the timing workflow's draw record holds (g3_outcomes.TIMING_MEMBERS)
        members = {"cpu.txt", "refused.txt", "gate/gate_open.txt", "gate/gate_close.txt", "pair/pair_verdict.txt", "pair/side_effects.txt"}
        self.assertEqual(set(g3_outcomes.TIMING_MEMBERS), {m[len("results/session/"):] for m in re.findall(r"results/session/[a-z_/]+\.(?:txt|tsv)", record)})
        self.assertNotIn("words/manifest.tsv", record)


FETCH_STEP = "      - name: Fetch this attempt's jobs, artifact listing and draw-record archives"


def run_block(text, marker):
    """The `run: |` script of the step that starts with `marker`, de-indented as YAML would."""
    start = text.index(marker)
    start = text.index("        run: |\n", start) + len("        run: |\n")
    lines = []
    for line in text[start:].split("\n"):
        if line.strip() and not line.startswith("          "):
            break
        lines.append(line[10:])
    return "\n".join(lines).rstrip() + "\n"


STUB_GH = r"""#!/bin/bash
# a stand-in for gh: one answer per API path, a scripted failure (partial output, then exit 1) for the first N tries of a path
url=""
for a in "$@"; do case "$a" in repos/*) url="$a";; esac; done
echo "$url" >> "$STUB/calls"
n=$(grep -c -x -F -e "$url" "$STUB/calls")
if [ -f "$STUB/fails" ]; then
  while read -r pattern count; do
    case "$url" in *"$pattern"*) if [ "$n" -le "$count" ]; then echo "PARTIAL"; echo "gh: HTTP 504" >&2; exit 1; fi;; esac
  done < "$STUB/fails"
fi
case "$url" in
  */jobs\?*) cat "$STUB/jobs.jsonl";;
  */artifacts\?*) cat "$STUB/artifacts.jsonl";;
  */artifacts/*/zip) id="${url#*/artifacts/}"; cat "$STUB/zip-${id%/zip}";;
  *) echo "unexpected $url" >&2; exit 9;;
esac
"""
STUB_SLEEP = """#!/bin/bash
echo "$1" >> "$STUB/sleeps"
"""


class VerdictFetchRetry(unittest.TestCase):
    """The verdict job's fetch step of ref-g3-timing.yml and ref-g3-firstblind.yml, run as written against a stand-in gh: each API call
    is tried 3 times with pauses of 10 s and 30 s, a failed try leaves no partial file, and the retry asks for the same thing.
    (Run 50442457964's verdict job died on one HTTP 504 in this step; its draws had all succeeded.)"""

    def setUp(self):
        base = pathlib.Path(os.environ.get("TMPDIR") or HERE)
        self.dir = pathlib.Path(tempfile.mkdtemp(dir=base))
        self.stub, self.temp = self.dir / "stub", self.dir / "runner"
        self.stub.mkdir()
        self.temp.mkdir()
        bin_ = self.dir / "bin"
        bin_.mkdir()
        for name, text in (("gh", STUB_GH), ("sleep", STUB_SLEEP)):
            (bin_ / name).write_text(text)
            (bin_ / name).chmod(0o755)
        self.bin = bin_
        (self.stub / "jobs.jsonl").write_text('{"conclusion":"success","name":"reference (ubuntu-22.04, 1)"}\n')
        arts = [{"id": 11, "name": "draw-ubuntu-22.04-1-a1", "workflow_run": {"id": 5}},
                {"id": 12, "name": "draw-ubuntu-24.04-2-a1", "workflow_run": {"id": 5}},
                {"id": 13, "name": "draw-ubuntu-22.04-3-a2", "workflow_run": {"id": 5}},      # another attempt: never fetched
                {"id": 14, "name": "records-ubuntu-22.04-1", "workflow_run": {"id": 5}}]
        (self.stub / "artifacts.jsonl").write_text("".join(json.dumps(a) + "\n" for a in arts))
        (self.stub / "zip-11").write_bytes(b"PK-eleven\x00\xff")
        (self.stub / "zip-12").write_bytes(b"PK-twelve\x00\xfe")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def fresh(self):
        self.tearDown()
        self.setUp()

    def run_step(self, text, fails=()):
        if fails:
            (self.stub / "fails").write_text("".join(f"{p} {n}\n" for p, n in fails))
        env = dict(os.environ, PATH=f"{self.bin}:/usr/bin:/bin", STUB=str(self.stub), RUNNER_TEMP=str(self.temp), GH_TOKEN="x",
                   REPO="o/r", RUN="5", ATTEMPT="1")
        script = run_block(text, FETCH_STEP)
        return subprocess.run(["bash", "-e", "-c", script], cwd=REPO, env=env, capture_output=True, text=True)

    def read(self, name):
        path = self.stub / name
        return path.read_text().split() if path.exists() else []

    def verdict_dir(self):
        return self.temp / "verdict"

    def test_the_two_workflows_have_the_same_step(self):
        self.assertEqual(run_block(TIMING, FETCH_STEP), run_block(FIRSTBLIND, FETCH_STEP))
        for text in (TIMING, FIRSTBLIND):
            block = run_block(text, FETCH_STEP)
            self.assertEqual(len(re.findall(r"\bgh api\b", block)), 3)
            self.assertEqual(len(re.findall(r"\bfetch_retry \"\$v/", block)), 3)      # the three calls, and no gh call outside it
            self.assertIn("for delay in 10 30 0; do", block)                          # 3 tries, 10 s and 30 s apart
            self.assertIn('mv -f "$dest.part" "$dest"', block)                        # moved into place only on success

    def test_a_clean_fetch_makes_each_call_once_and_never_sleeps(self):
        for text in (TIMING, FIRSTBLIND):
            self.fresh()
            r = self.run_step(text)
            self.assertEqual(r.returncode, 0, r.stderr)
            v = self.verdict_dir()
            self.assertEqual((v / "jobs.jsonl").read_bytes(), (self.stub / "jobs.jsonl").read_bytes())
            self.assertEqual((v / "zips" / "draw-ubuntu-22.04-1-a1.zip").read_bytes(), b"PK-eleven\x00\xff")
            self.assertEqual((v / "zips" / "draw-ubuntu-24.04-2-a1.zip").read_bytes(), b"PK-twelve\x00\xfe")
            self.assertEqual(sorted(p.name for p in (v / "zips").iterdir()), ["draw-ubuntu-22.04-1-a1.zip", "draw-ubuntu-24.04-2-a1.zip"])
            self.assertEqual(self.read("sleeps"), [])
            self.assertEqual(len(self.read("calls")), 4)
            self.assertEqual(sorted(p.name for p in v.iterdir()), ["artifacts.jsonl", "fetch.txt", "jobs.jsonl", "zips"])

    def test_each_call_is_retried_after_10_s_and_then_30_s_and_the_result_is_the_same(self):
        self.run_step(TIMING)
        clean = {p.relative_to(self.verdict_dir()): p.read_bytes() for p in self.verdict_dir().rglob("*") if p.is_file()}
        for text in (TIMING, FIRSTBLIND):
            for pattern in ("/jobs?", "/artifacts?", "/artifacts/11/zip", "/artifacts/12/zip"):
                for fails, sleeps in ((1, ["10"]), (2, ["10", "30"])):
                    self.fresh()
                    r = self.run_step(text, [(pattern, fails)])
                    where = (pattern, fails)
                    self.assertEqual(r.returncode, 0, (where, r.stderr))
                    self.assertEqual(self.read("sleeps"), sleeps, where)
                    got = {p.relative_to(self.verdict_dir()): p.read_bytes() for p in self.verdict_dir().rglob("*") if p.is_file()}
                    self.assertEqual(got, clean, where)                                       # no partial content, no .part left over
                    calls = self.read("calls")
                    self.assertEqual(sum(1 for c in calls if pattern in c), fails + 1, where)
                    self.assertEqual(len(set(calls)), 4, where)                              # the same four requests, none other

    def test_three_failures_fail_the_step_and_leave_nothing_under_the_files_name(self):
        for text in (TIMING, FIRSTBLIND):
            for pattern, later in (("/jobs?", ("/artifacts?", "/zip")), ("/artifacts?", ("/zip",)), ("/artifacts/12/zip", ())):
                self.fresh()
                r = self.run_step(text, [(pattern, 3)])
                self.assertNotEqual(r.returncode, 0, pattern)
                self.assertEqual(self.read("sleeps"), ["10", "30"], pattern)                 # no pause after the last try
                calls = self.read("calls")
                self.assertEqual(sum(1 for c in calls if pattern in c), 3, pattern)
                for call in calls:
                    for l in later:
                        self.assertNotIn(l, call, (pattern, call))                           # a failed fetch stops the step before the next
                v = self.verdict_dir()
                self.assertFalse(list(v.rglob("*.part")), pattern)
                for p in v.rglob("*"):
                    if p.is_file():
                        self.assertNotIn(b"PARTIAL", p.read_bytes(), (pattern, p))
                self.assertIn("failed 3 times", r.stderr)
                self.assertFalse((v / "jobs.jsonl").exists() and pattern == "/jobs?")

    def test_a_failed_try_never_replaces_a_good_file(self):
        # the second archive fails 3 times: the first stays complete, the second does not exist
        r = self.run_step(TIMING, [("/artifacts/12/zip", 3)])
        self.assertNotEqual(r.returncode, 0)
        zips = self.verdict_dir() / "zips"
        self.assertEqual((zips / "draw-ubuntu-22.04-1-a1.zip").read_bytes(), b"PK-eleven\x00\xff")
        self.assertFalse((zips / "draw-ubuntu-24.04-2-a1.zip").exists())
        self.assertFalse(list(zips.glob("*.part")))


if __name__ == "__main__":
    unittest.main()
