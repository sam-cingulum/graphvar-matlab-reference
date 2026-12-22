#!/usr/bin/env python3
"""The workflow of the G4-1 firstblind, .github/workflows/ref-g4-firstblind.yml, held to its rules, to the step folders of firstblind/g4/words.py and
to the limits of firstblind/g4/LIMITS.tsv. Python 3 stdlib; nothing of the workflow is executed.

usage: check_g4_firstblind.py [root]
exit 0 if every rule holds; a refusal is printed as "rule: what is wrong".

start    a dispatch with the inputs kit and lane starts it and nothing else, it may only read, and MATLAB's environment is the harness's
jobs     the jobs are plan, reference and verdict; the draws are named reference (<os>, <draw>) and don't stop one another
attempt  the first step of every job stops every later attempt
plan     main only; no kit file, or PENDING in it or in the limits, stops the run before a draw starts
order    the steps of a draw are those of order(), each once: the kit is checked before the gate opens and MATLAB starts
clock    the job's start is noted before anything else, and the last start of a probed step counts from it
kit      the archive comes from this repository's release and goes through kit.py; MATLAB gets the lane's folders, and kit.txt follows
same     the CPU guard, the toolboxes, gate/open, the end of what its probes leave behind, gate/close and the verdict's fetch are the text of
         ref-g3-firstblind.yml
budget   the time sum is recorded, and a sum that doesn't fit fails
steps    every step of a run is the text of matlab_text(): its check, its clock, its limit, its call, its seconds and its reaper
pair     the pair gate's commands, each on results/g4, and the probed run only after a clean run without a failure
limits   every step has a limit for both kits or PENDING; the job's limit is words.JOB_MINUTES, above both runs and everything outside them;
         a holdout limit is at least twice the slowest smoke time
record   the draw record goes up first, whatever failed, holds what the verdict reads, and stays 90 days
steps.tsv  lists exactly the lane's step folders, without env
words    the clean run's files go up unchanged after the pair gate, in parts 1 to MAX_PARTS, kept 90 days
verdict  gate, pair, archives and sizes are judged, and both checks must pass
quiet    no step prints a record, and the verdict has no table of outcomes
"""
import importlib.util
import pathlib
import re
import sys

sys.dont_write_bytecode = True
NAME, MODEL = "ref-g4-firstblind.yml", "ref-g3-firstblind.yml"
SAME = ("cpu", "disk", "gv", "bct", "open", "census", "close")
CHECKOUT = "uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683\n        with:\n          persist-credentials: false\n"
ATTEMPT = 'name: Attempt 1 only (never a rerun)\n        run: test "$GITHUB_RUN_ATTEMPT" = 1\n'
MATLAB = "matlab-actions/run-command@bfa857648f4895aa98a446fe41c85e0788421ed5"
UPLOAD = "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02"
OK = "steps.cpu.outputs.approved == 'true'"
LOG = "results/session/timing/matlab_orphans.tsv"
G4 = "python3 -I -B firstblind/g4/"
PAIR = "python3 -I gate/pair_gate.py"
RECORD = ["cpu.txt", "refused.txt", "kit.txt", "disk.txt", "inputs_sha256.txt", "gate/gate_open.txt", "gate/gate_close.txt", "pair/pair_verdict.txt",
          "pair/side_effects.txt", "words/manifest.tsv", "timing/clean.tsv", "timing/probed.tsv", "timing/outputs.tsv", "timing/steps.tsv",
          "timing/step_seconds.tsv", "timing/matlab_orphans.tsv"]
REQUIRED = ["gate/gate_close.txt=GRAPH_GATE_PASS", "pair/side_effects.txt=NO_OBSERVED_WORD_EFFECT"]
TOP = """
on:
  workflow_dispatch:
    inputs:
      kit:
        description: "smoke (firstblind/g4/SMOKE) or holdout (firstblind/g4/HOLDOUT)"
        required: true
        type: choice
        options: [smoke, holdout]
      lane:
        description: "the lane of this run"
        required: true
        type: choice
        options: [1M, 1R]
permissions:
  contents: read
env:
  MKL_CBWR: COMPATIBLE
  MKL_NUM_THREADS: "1"
  OMP_NUM_THREADS: "1\""""
# steps of a draw that are not a MATLAB step: start of the title -> name
KINDS = [("Attempt 1 only", "attempt"), ("The job's clock", "clock"), ("uses: actions/checkout@", "checkout"), ("Approved CPU only", "cpu"),
         ("Disk free", "disk"), ("Time sum of this job", "budget"), ("Fetch the kit from its release", "kit"), ("Fetch and verify GraphVar", "gv"),
         ("Fetch and verify BCT", "bct"), ("Genuine MATLAB R2026b, gated (exact", "open"), ("No MATLAB process left after: gate/open", "census"),
         ("Pair: start record of the clean", "begin_clean"), ("Clean run: results/g4 holds", "tree"), ("Pair: seal the clean run", "begin_probed"),
         ("Pair: reopen the sealed", "reopen"), ("Genuine MATLAB R2026b, gated (closing", "close"), ("Pair: verdict", "finish"),
         ("Words: manifest", "pack"), ("Sizes of the results files", "sizes"), ("Draw record", "record"), ("Upload (gate, pair", "session")]


def load_words(root):
    spec = importlib.util.spec_from_file_location("g4_words", pathlib.Path(root) / "firstblind" / "g4" / "words.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def split(text):
    """(text between the title's comments and the jobs, {job: (head, [step])}); a step has no comment lines"""
    top, body = text.split("\njobs:\n", 1)
    parts = re.split(r"(?m)^  ([A-Za-z0-9_-]+):\n", re.sub(r"(?m)^ *#.*\n", "", body))
    jobs = {}
    for name, job in zip(parts[1::2], parts[2::2]):
        head, _, steps = job.partition("    steps:\n")
        jobs[name] = (head, re.split(r"(?m)^      - ", steps)[1:])
    return top[top.index("\non:"):], jobs


def title(step):
    m = re.search(r'(?:^|\n        )name: "?([^"\n]*)', step)
    return m[1] if m and not step.startswith("uses:") else step.split("\n")[0]


def matlab_text(role, folder, lane, W):
    """The three steps of one MATLAB step, in order: {id: text}. FOLDER None is the driver's part env."""
    env = folder is None
    s = W.ENV if env else W.session_name(folder)
    shown, part = (W.ENV, W.ENV) if env else (W.step_name(folder), W.last_name(folder))
    where = "getenv('G4_FIRST')" if env else f"'{folder}'"
    p, name = role[0], f"{role.capitalize()} run: {shown}"
    begun = f"steps.begin_{role}.outcome == 'success'" + ("" if env else f" && inputs.lane == '{lane}'")
    temp = "fullfile(getenv('RUNNER_TEMP'),"
    return {
        f"pre_{p}_{s}": f'''id: pre_{p}_{s}
        name: "Before {name} (no MATLAB process is running; the clock starts)"
        if: ${{{{ !cancelled() && {OK} && {begun} }}}}
        run: |
          python3 -I -B gate/matlab_reaper.py check {LOG} {role} {s}
          {G4}words.py start {role} {s}
''',
        f"{p}_{s}": f'''id: {p}_{s}
        name: "{name}"
        if: ${{{{ !cancelled() && {OK} && {begun} && steps.pre_{p}_{s}.outcome == 'success' && steps.pre_{p}_{s}.outputs.go == 'true' }}}}
        timeout-minutes: ${{{{ fromJSON(needs.plan.outputs.limits).{s} }}}}
        uses: {MATLAB}
        with:
          command: addpath('gate'); graph_release_check(); rmpath('gate'); maxNumCompThreads(1); addpath('gate/session'); addpath('drivers'); '''
        f"graph_session_{role}('results/session/pair/{role}', '{s}', @() ref_g4fn({temp}'bct','2019_03_03_BCT'), {temp}'gv','GraphVar_2.03a'), "
        f"fullfile(getenv('G4_KIT'),{where}), fullfile('results','g4',{where}), '{part}', '{role}'))\n",
        f"post_{p}_{s}": f'''id: post_{p}_{s}
        name: "After {name} (its seconds; no MATLAB process left, any is killed and recorded)"
        if: ${{{{ always() && {OK} && {begun} }}}}
        run: |
          rc=0
          {G4}words.py stop {role} {s} "${{{{ steps.{p}_{s}.outcome }}}}" || rc=$?
          python3 -I -B gate/matlab_reaper.py reap {LOG} {role} {s}
          exit "$rc"
'''}


def run_texts(role, W):
    out = dict(matlab_text(role, None, None, W))
    for lane, folders in W.LANES.items():
        for folder in folders:
            out.update(matlab_text(role, folder, lane, W))
    return out


def order(W):
    lanes = [f"steps {lane}" for lane in W.LANES]
    return (["attempt", "clock", "checkout", "cpu", "disk", "budget", "kit", "gv", "bct", "open", "census", "begin_clean", *run_texts("clean", W), "tree",
             "begin_probed", *run_texts("probed", W), "reopen", "close", "finish", "pack", *lanes, "sizes", "record", "session"]
            + [f"words {k}" for k in range(1, W.MAX_PARTS + 1)])


def kind(step):
    m = re.match(r"id: ((?:pre_|post_)?[cp]_\w+)\n", step)
    if m:
        return m[1]
    t = title(step)
    m = re.match(r"Step outcomes of the clean run, lane (\w+) ", t) or re.match(r"Words archive ([0-9]+) ", t)
    if m:
        return ("steps " if t.startswith("Step") else "words ") + m[1]
    return next((k for start, k in KINDS if t.startswith(start)), None)


def once(text, *parts):
    return all(text.count(p) == 1 for p in parts)


def when(step):
    m = re.search(r"\n        if: \$\{\{ (.*) \}\}\n", step)
    return m[1] if m else None


def check_plan(head, steps, bad):
    if len(steps) != 3 or steps[1] != CHECKOUT:
        bad("plan", "it is not the attempt, a checkout without a token, and the plan")
        return
    p = steps[2]
    run = p.split("        run: |\n", 1)[-1]
    want = ["set -euo pipefail\n", '[ "$REF" = refs/heads/main ] || {', "smoke) file=firstblind/g4/SMOKE ;;\n", "holdout) file=firstblind/g4/HOLDOUT ;;\n",
            '[ -f "$file" ] || { echo "$file is not committed: no $KIT_INPUT run" >&2; exit 1; }\n', f"{G4}test_words.py\n", f"{G4}test_kit.py\n",
            "python3 -I -B tools/check_g4_firstblind.py\n",
            f'{G4}words.py plan "$KIT_INPUT" "$LANE_INPUT" "$file" firstblind/g4/LIMITS.tsv | tee -a "$GITHUB_OUTPUT"\n']
    places = [run.find(x) for x in want]
    if -1 in places or places != sorted(places) or "|| true" in run or not once(p, "KIT_INPUT: ${{ inputs.kit }}\n", "LANE_INPUT: ${{ inputs.lane }}\n",
                                                                             "REF: ${{ github.ref }}\n") or when(p) or "continue-on-error" in p:
        bad("plan", "the branch, the kit file or the limits are not checked, or not in this way")
    for key in ("kind", "lane", "first", "seed", "manifest", "archive", "tag", "title", "limits", "matrix"):
        if head.count(f"      {key}: ${{{{ steps.plan.outputs.{key} }}}}\n") != 1:
            bad("plan", f"it doesn't hand on {key}")


def check_draw(head, steps, model, W, bad):
    want = ("    needs: plan\n    name: reference (${{ matrix.os }}, ${{ matrix.draw }})\n    strategy:\n      fail-fast: false\n"
            "      matrix: ${{ fromJSON(needs.plan.outputs.matrix) }}\n    runs-on: ${{ matrix.os }}\n")
    if not head.startswith(want):
        bad("jobs", "the draws have another name, matrix or runner")
    if re.findall(r"timeout-minutes: (.*)\n", head) != [str(W.JOB_MINUTES)] or W.JOB_MINUTES >= 360:
        bad("limits", f"the limit of a draw is not {W.JOB_MINUTES} minutes")
    for name, key in (("KIT_KIND", "kind"), ("LANE", "lane"), ("G4_FIRST", "first"), ("G4_LIMITS", "limits")):
        if not once(head, f"      {name}: ${{{{ needs.plan.outputs.{key} }}}}\n"):
            bad("jobs", f"the draws don't get {name} from the plan")

    got, expected = [kind(s) for s in steps], order(W)
    if got != expected:
        i = next((i for i, (a, b) in enumerate(zip(got, expected)) if a != b), min(len(got), len(expected)))
        bad("order", f"step {i + 1} is {got[i] if i < len(got) else 'missing'}, not {expected[i] if i < len(expected) else 'the end'}")
        return
    S = dict(zip(expected, steps))
    for role in W.ROLES:
        for k, text in run_texts(role, W).items():
            if S[k] != text:
                bad("steps", f"{k} is not the text of matlab_text()")
    if S["clock"].split("\n", 1)[1] != '        run: echo "G4_JOB_START=$(( $(date +%s) - 60 ))" >> "$GITHUB_ENV"\n':
        bad("clock", "the job's start is noted in another way")
    if S["checkout"] != CHECKOUT:
        bad("kit", "the checkout is another one or keeps a token")

    kit = S["kit"]
    parts = ["set -euo pipefail\n", "if [ \"$KIT_KIND\" = holdout ]; then file=firstblind/g4/HOLDOUT; else file=firstblind/g4/SMOKE; fi\n",
             "curl -fsSL --proto '=https' ", '"https://github.com/$GITHUB_REPOSITORY/releases/download/$TAG/$TAG.tar.gz"\n',
             f'{G4}kit.py take "$archive" "$file" "$LANE" "$RUNNER_TEMP/g4"\n', f'{G4}words.py kit-txt "$file" "$LANE" results/session/kit.txt\n',
             'echo "G4_KIT=$RUNNER_TEMP/g4/lane" >> "$GITHUB_ENV"\n']
    places = [kit.find(x) for x in parts]
    if -1 in places or places != sorted(places) or when(kit) != OK or "|| true" in kit or "continue-on-error" in kit \
            or not once(kit, "          TAG: ${{ needs.plan.outputs.tag }}\n"):
        bad("kit", "the kit is not fetched from its release, checked by kit.py and then handed on")

    theirs = {kind(s): s for s in model}
    for k in SAME:
        if S[k] != theirs.get(k):
            bad("same", f"{k} is not the step of {MODEL}")
    if not S["budget"].endswith(f"""        run: |
          set -euo pipefail
          {G4}words.py budget "$KIT_KIND" "$LANE" firstblind/g4/LIMITS.tsv | tee results/session/budget.txt\n""") or when(S["budget"]) != OK:
        bad("budget", "the time sum is not recorded, or a failure is hidden")

    for k, cond, text in (
            ("begin_clean", OK, f"{PAIR} begin-clean results/session/pair results/g4 results/session/gate\n          \"${{{{ matrix.os }}}}\" "
             '"${{ matrix.draw }}" "$G4_KIT" drivers gate tools firstblind "$RUNNER_TEMP/bct" "$RUNNER_TEMP/gv"\n'),
            ("tree", f"!cancelled() && {OK} && steps.begin_clean.outcome == 'success'", f'        run: {G4}words.py check-tree results/g4 "$LANE"\n'),
            # no status function: the probed run starts only if every earlier step passed
            ("begin_probed", f"{OK} && steps.tree.outcome == 'success'",
             f'{PAIR} begin-probed results/session/pair results/g4 results/session/gate "$RUNNER_TEMP/clean_run_sealed"\n'),
            ("reopen", f"!cancelled() && {OK} && (steps.begin_probed.outcome == 'success' || steps.begin_probed.outcome == 'failure')",
             f'{PAIR} reopen results/session/pair results/g4 "$RUNNER_TEMP/clean_run_sealed"\n'),
            ("finish", OK, f"{PAIR} finish results/session/pair results/g4 results/session/gate\n")):
        if when(S[k]) != cond or not S[k].endswith(text) or "continue-on-error" in S[k]:
            bad("pair", f"{k} has another condition or command")

    pack = f'{G4}words.py pack results/session/pair/clean_run "$RUNNER_TEMP/words" results/session/words/manifest.tsv "$LANE")"\n'
    if when(S["pack"]) != f"{OK} && steps.finish.outcome == 'success'" or not once(S["pack"], "set -euo pipefail\n", pack, 'echo "parts=$parts" >> "$GITHUB_OUTPUT"\n'):
        bad("words", "they are not packed from the clean run after the pair gate")
    for k in range(1, W.MAX_PARTS + 1):
        s = S[f"words {k}"]
        if when(s) != f"always() && steps.pack.outcome == 'success' && fromJSON(steps.pack.outputs.parts) >= {k}" or not once(
                s, f"uses: {UPLOAD}\n", f"name: words-${{{{ matrix.os }}}}-${{{{ matrix.draw }}}}-a${{{{ github.run_attempt }}}}-{k}\n",
                f"path: ${{{{ runner.temp }}}}/words/part-{k}/\n", "if-no-files-found: error\n", "retention-days: 90\n"):
            bad("words", f"part {k} goes up under another name, condition or time")

    for lane, folders in W.LANES.items():
        pairs = " ".join(f"{W.step_name(f)}=${{{{ steps.c_{W.session_name(f)}.outcome }}}}" for f in folders)
        s = S[f"steps {lane}"]
        if when(s) != f"always() && {OK} && inputs.lane == '{lane}'" or not s.endswith(
                f"        run: {G4}words.py steps results/session/timing/steps.tsv {lane} {pairs} --orphans {LOG}\n"):
            bad("steps.tsv", f"lane {lane} doesn't list exactly its step folders with the outcome of their clean steps")

    s = S["record"]
    if when(s) != "always() && steps.cpu.outputs.approved != ''" or not once(
            s, f"uses: {UPLOAD}\n", "name: draw-${{ matrix.os }}-${{ matrix.draw }}-a${{ github.run_attempt }}\n", "if-no-files-found: error\n", "retention-days: 90\n"):
        bad("record", "it goes up under another name, condition or time")
    if re.findall(r"(?m)^            results/session/(\S+)$", s) != RECORD:
        bad("record", "it holds other files")
    if "            !results/session/pair/clean_run/\n" not in S["session"]:
        bad("quiet", "the session's upload holds the results too")

    # what a draw may print: never a file of results/g4 or of the clean run's copy
    for k, s in S.items():
        for line in re.findall(r"(?m)^ +(?:cat|head|tail|grep|sed|awk|jq)\b.*$", s):
            if re.search(r"results/g4|clean_run|clean\.tsv|probed\.tsv|manifest\.tsv", line):
                bad("quiet", f"{k} prints records: {line.strip()}")
        if "GITHUB_STEP_SUMMARY" in s:
            bad("quiet", f"{k} writes a summary")


def check_verdict(head, steps, model, bad):
    if "    needs: [plan, reference]\n    if: ${{ always() && needs.plan.result == 'success' }}\n" not in head \
            or "    permissions:\n      contents: read\n      actions: read\n" not in head:
        bad("verdict", "it needs other jobs or has other rights")
    whole = "".join(steps)
    if len(steps) < 2 or steps[1] != CHECKOUT:
        bad("verdict", "the checkout is another one or keeps a token")
    fetch = [s for s in steps if s.startswith("name: Fetch this attempt")]
    if len(fetch) != 1 or fetch[0] not in model:
        bad("same", f"the verdict's fetch is not the step of {MODEL}")
    by = {re.match(r"id: (\w+)\n", s)[1]: s for s in steps if s.startswith("id: ")}
    sizes, judge = by.get("sizes", ""), by.get("judge", "")
    if not once(sizes, "set -euo pipefail\n", f'{G4}words.py check-sizes "$RUNNER_TEMP/verdict/artifacts.jsonl" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT"'):
        bad("verdict", "the sizes of the archives are not checked, or a failure is hidden")
    if when(judge) != "always()" or "python3 -I gate/run_verdict.py judge " not in judge or re.findall(r"--require (\S+)", judge) != REQUIRED:
        bad("verdict", "the gate and the pair gate are not both required")
    judged = {"cpu.txt", "refused.txt", "gate/gate_open.txt"} | {r.split("=")[0] for r in REQUIRED} | set(re.findall(r"--member (\S+)", judge))
    if judged != set(RECORD):
        bad("record", f"the record and what the verdict reads differ in {sorted(judged ^ set(RECORD))}")
    if "--outcomes" in whole or "outcomes.tsv" in whole:
        bad("quiet", "the verdict reads outcomes")
    if not steps or not steps[-1].endswith("""        run: '[ "$SIZES" = success ] && [ "$JUDGE" = success ]'\n""") or when(steps[-1]) != "always()":
        bad("verdict", "the job can pass although a check failed")


def check_limits(root, W, bad):
    """The table itself. PENDING among the holdout limits is allowed here: the plan stops on it."""
    folder = pathlib.Path(root) / "firstblind" / "g4"
    try:
        table = W.read_limits(folder / "LIMITS.tsv")
        for lane in W.LANES:
            for kit in W.KINDS:
                values = [v[kit] for v in table[lane].values()]
                if None in values:
                    if kit == "smoke" or set(values) != {None}:
                        bad("limits", f"{kit}, lane {lane}: {values.count(None)} of {len(values)} steps have no limit")
                    continue
                W.checked_limits(kit, lane, folder / "LIMITS.tsv")
    except SystemExit as exc:
        bad("limits", str(exc))


def check(root):
    """[(rule, what is wrong)]"""
    root, found = pathlib.Path(root), []
    bad = lambda rule, what: found.append((rule, what))
    W = load_words(root)
    (top, jobs), (_, model) = (split((root / ".github" / "workflows" / n).read_text(encoding="utf-8")) for n in (NAME, MODEL))
    if top != TOP:
        bad("start", "trigger, inputs, permissions or environment are others")
    if list(jobs) != ["plan", "reference", "verdict"]:
        bad("jobs", f"the jobs are {list(jobs)}")
        return found
    for name, (_, steps) in jobs.items():
        if not steps or steps[0] != ATTEMPT:
            bad("attempt", f"the first step of {name} doesn't stop a later attempt")
    check_plan(*jobs["plan"], bad)
    check_draw(*jobs["reference"], model["reference"][1], W, bad)
    check_verdict(*jobs["verdict"], model["verdict"][1], bad)
    check_limits(root, W, bad)
    return found


if __name__ == "__main__":
    problems = check(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent)
    print("G4_FIRSTBLIND_" + ("FAIL" if problems else "OK"), *(": ".join(p) for p in problems), sep="\n- ")
    sys.exit(1 if problems else 0)
