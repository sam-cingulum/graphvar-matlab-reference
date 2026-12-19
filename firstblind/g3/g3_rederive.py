"""Re-derive the G3 timing smoke's registration from the provider's own record of the run, by run id. Python 3 stdlib; python3 -I -B.

usage: g3_rederive.py RUN ATTEMPT [--repo OWNER/NAME] [--registered DIR] [--work DIR]
  RUN ATTEMPT  the timing smoke's run id and attempt (ref-g3-timing.yml), such as 50442457964 1
  --repo       the repository that ran it (default sam-cingulum/graphvar-matlab-reference); needs GH_TOKEN in the environment
  --registered the folder that holds the TIMING_OUTCOMES.json and TIMING_RUN.json to check (default: this folder, the committed
               pair). The private repository's copies are checked by naming their folder, with this script at the pinned
               harness commit.
  --work       an empty or new folder for the fetched listings, archives, the kit and the output (default: a new folder under the
               current directory, deleted afterwards; with --work it is kept). It never defaults to $TMPDIR or /tmp (RAM on
               the CI and development machines): run it from a folder on disk, or pass --work.

It never reads a plan, an outcome or a verdict from anywhere but the run's own API data:
  1. the run (it must be a run of .github/workflows/ref-g3-timing.yml), the jobs of the attempt, the artifact listing and every
     draw-record archive, all through `gh api` (each call tried 3 times, 10 s and 30 s apart; a try writes to a temporary name and is
     moved into place only if it succeeded, so a failed try leaves nothing);
  2. the run verdict, as ref-g3-timing.yml runs it (gate/run_verdict.py judge, each archive checked against the provider's SHA-256
     digest before its record is read), which must be RUN_VERDICT_PASS;
  3. the draw record (g3_outcomes.py plan), from the same listings and archives;
  4. the timing kit rebuilt from firstblind/g3-timing/SEED, whose MANIFEST must equal the committed firstblind/g3-timing/MANIFEST.txt;
  5. each approved draw's timing/observed.tsv, taken from its (digest-checked) archive;
  6. g3_outcomes.py register, into the work folder.
Then both outputs must be BYTE-IDENTICAL to the files under --registered, the plan's head sha must equal TIMING_RUN.json's, and the
committed pair must validate against the rebuilt kit (g3_outcomes.read_registered). It prints the sha256 of every file it compares.
Exit 0 and REDERIVE_PASS only if all of that held; anything else prints REDERIVE_FAIL: <why> and exits 1 (2 for a bad command line).
"""
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
DEFAULT_REPO = "sam-cingulum/graphvar-matlab-reference"
WORKFLOW_PATH = ".github/workflows/ref-g3-timing.yml"
TITLE = "G3 timing smoke (not scored)"
# The verdict step's flags in ref-g3-timing.yml, word for word (test_workflow.py compares them with the workflow's own text).
JUDGE_FLAGS = ("--require", "gate/gate_close.txt=GRAPH_GATE_PASS", "--require", "pair/side_effects.txt=NO_OBSERVED_WORD_EFFECT",
               "--member", "pair/pair_verdict.txt", "--member", "timing/clean.tsv", "--member", "timing/probed.tsv",
               "--member", "timing/outputs.tsv", "--member", "timing/observed.tsv", "--member", "timing/steps.tsv",
               "--member", "timing/matlab_orphans.tsv", "--outcomes", "timing/outcomes.tsv")
RETRY_DELAYS = (10, 30)                 # seconds before the 2nd and the 3rd try: 3 tries in all
CALL_TIMEOUT = 600


class RederiveError(Exception):
    pass


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha256_of(data):
    return hashlib.sha256(data).hexdigest()


def gh_fetch(dest, api_args, run=subprocess.run, sleep=time.sleep, delays=RETRY_DELAYS):
    """Run `gh api <api_args>` into DEST, trying 3 times (a pause of delays[i] seconds after the i-th failure). A try writes DEST.part and
    the file is moved to DEST only when gh exited 0, so a failed try (an HTTP 504 half way through a paginated listing) leaves no
    partial content under DEST's name. What is asked for is the same on every try."""
    dest = pathlib.Path(dest)
    part = dest.with_name(dest.name + ".part")
    why = ""
    for i in range(len(delays) + 1):
        try:
            with open(part, "wb") as fh:
                result = run(["gh", "api", *api_args], stdout=fh, stderr=subprocess.PIPE, timeout=CALL_TIMEOUT)
            if result.returncode == 0:
                os.replace(part, dest)
                return
            why = f"exit {result.returncode}: " + result.stderr.decode("utf-8", errors="replace").strip()[-300:]
        except subprocess.TimeoutExpired:
            why = f"no answer in {CALL_TIMEOUT} s"
        except OSError as exc:
            part.unlink(missing_ok=True)
            raise RederiveError(f"gh api {api_args[-1]}: cannot run gh ({type(exc).__name__}: {exc.strerror or exc})") from None
        part.unlink(missing_ok=True)
        if i < len(delays):
            print(f"  gh api {api_args[-1]} failed ({why}); trying again in {delays[i]} s", file=sys.stderr)
            sleep(delays[i])
    raise RederiveError(f"gh api {api_args[-1]} failed {len(delays) + 1} times: {why}")


def build_kit(seed_file, out):
    """The timing kit from SEED_FILE's seed, label TIMING_SEED, as ref-g3-timing.yml builds it (make_input.py, in its own process)."""
    make = subprocess.run([sys.executable, "-I", "-B", str(HERE / "make_input.py"), "--seed", pathlib.Path(seed_file).read_text().strip(),
                           "--profile", "timing", "--label", "TIMING_SEED", "--out", str(out)], capture_output=True, text=True)
    if make.returncode != 0:
        raise RederiveError("the timing kit could not be rebuilt: " + (make.stderr or make.stdout).strip()[-300:])


def read_expected(registered, name):
    path = pathlib.Path(registered) / name
    try:
        return path.read_bytes()
    except OSError as exc:
        raise RederiveError(f"{path}: cannot be read ({type(exc).__name__}: {exc.strerror or exc})") from None


def rederive(run, attempt, fetch, registered, work, repo=DEFAULT_REPO, seed_file=None, manifest_file=None, say=print,
             kit_builder=None, judge=None):
    """Re-derive and compare. fetch(dest, api_args) puts one `gh api` answer into the file dest (gh_fetch; tests give a fixture); kit_builder(seed_file, out) and judge (the run
    verdict's function) are only replaced by tests. Returns the
    lines of the report (also said), or raises RederiveError."""
    go = load("g3_outcomes", HERE / "g3_outcomes.py")
    rv = go.load_run_verdict()
    if not (re.fullmatch("[1-9][0-9]*", run) and re.fullmatch("[1-9][0-9]*", attempt)):
        raise RederiveError("RUN and ATTEMPT are positive integers")
    if not re.fullmatch("[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise RederiveError(f"--repo {repo!r} is not OWNER/NAME")
    seed_file = pathlib.Path(seed_file or REPO_ROOT / "firstblind" / "g3-timing" / "SEED")
    manifest_file = pathlib.Path(manifest_file or REPO_ROOT / "firstblind" / "g3-timing" / "MANIFEST.txt")
    work = pathlib.Path(work)
    zips = work / "zips"
    zips.mkdir(parents=True)
    report = []

    def note(text):
        report.append(text)
        say(text)

    # The committed pair first: what is compared against must itself be well formed, and is read only as bytes.
    want_outcomes, want_run = read_expected(registered, "TIMING_OUTCOMES.json"), read_expected(registered, go.RUN_FILE)

    # 1. the provider's record of the run
    meta = work / "run.json"
    fetch(meta, [f"repos/{repo}/actions/runs/{run}/attempts/{attempt}", "--jq",
                 "{id, run_attempt, path, head_sha, head_branch, event, conclusion, repository: .repository.full_name}"])
    try:
        info = json.loads(meta.read_text())
    except ValueError as exc:
        raise RederiveError(f"the run record is not JSON: {exc}") from None
    sha = info.get("head_sha")
    if info.get("id") != int(run) or info.get("run_attempt") != int(attempt) or info.get("path") != WORKFLOW_PATH \
            or info.get("repository") != repo or not (isinstance(sha, str) and go.HEX40.fullmatch(sha)):
        raise RederiveError(f"run {run} attempt {attempt} is not a run of {WORKFLOW_PATH} in {repo} with a head sha: {info}")
    note(f"run {run} attempt {attempt} of {repo}: {info['path']} on {info['head_branch']} ({info['event']}), head {sha}, "
         f"concluded {info['conclusion']}")
    jobs, arts, fetch_txt = work / "jobs.jsonl", work / "artifacts.jsonl", work / "fetch.txt"
    fetch(jobs, ["--paginate", f"repos/{repo}/actions/runs/{run}/attempts/{attempt}/jobs?per_page=100",
                 "--jq", ".jobs[] | {name, conclusion} | tojson"])
    fetch(arts, ["--paginate", f"repos/{repo}/actions/runs/{run}/artifacts?per_page=100", "--jq", ".artifacts[] | tojson"])
    try:
        names = []
        for artifact in rv.jsonl(arts):
            name = artifact.get("name") if isinstance(artifact, dict) else None
            match = rv.DRAW_RECORD.fullmatch(name) if isinstance(name, str) else None
            if match and match[3] == attempt and type(artifact.get("id")) is int and artifact["id"] > 0 \
                    and isinstance(artifact.get("workflow_run"), dict) and artifact["workflow_run"].get("id") == int(run):
                names.append((artifact["id"], name))
        jobs_rows = rv.jsonl(jobs)
    except (rv.VerdictError, OSError, ValueError, AttributeError) as exc:
        raise RederiveError(f"the listings are unreadable: {exc}") from None
    fetch_txt.write_text("".join(f"{i} {n}\n" for i, n in names))
    for i, n in names:
        fetch(zips / f"{n}.zip", [f"repos/{repo}/actions/artifacts/{i}/zip"])
    note(f"fetched {len(jobs_rows)} job row(s), the artifact listing and {len(names)} draw-record archive(s)")

    # 2. the run verdict, as the timing workflow's verdict job runs it
    reference = "success" if jobs_rows and all(j.get("conclusion") == "success" for j in jobs_rows if rv.JOB.fullmatch(j.get("name") or "")) \
        else "failure"
    try:
        positional, requires, members, outcomes = rv.parse_judge(
            [str(jobs), str(arts), str(zips), run, attempt, sha, reference, TITLE, *JUDGE_FLAGS])
        problems, _ = (judge or rv.judge)(*positional, requires, members, outcomes)
    except (rv.VerdictError, OSError, ValueError, KeyError) as exc:
        raise RederiveError(f"the run verdict could not be judged: {type(exc).__name__}: {exc}") from None
    if problems:
        raise RederiveError("the run verdict is RUN_VERDICT_FAIL: " + "; ".join(problems[:5]))
    note("run verdict: RUN_VERDICT_PASS")

    # 3. the draw record
    plan = work / "plan.json"
    try:
        doc = go.build_plan(str(jobs), str(arts), str(zips), run, attempt, sha)
    except go.OutcomeError as exc:
        raise RederiveError(f"the draw record could not be built: {exc}") from None
    plan_text = json.dumps(doc, indent=1, sort_keys=True) + "\n"
    plan.write_text(plan_text)
    states = {}
    for row in doc["draws"]:
        states[row["state"]] = states.get(row["state"], 0) + 1
    note("plan sha256 " + sha256_of(plan_text.encode()) + " (" + ", ".join(f"{n} {s}" for s, n in sorted(states.items())) + ")")

    # 4. the kit, rebuilt from the committed seed; its MANIFEST must be the committed one
    kit = work / "kit"
    (kit_builder or build_kit)(seed_file, kit)
    if (kit / "MANIFEST.txt").read_bytes() != manifest_file.read_bytes():
        raise RederiveError(f"the rebuilt kit's MANIFEST.txt differs from {manifest_file}")
    for line in (kit / "MANIFEST.txt").read_text().splitlines():
        digest, _, rel = line.partition("  ")
        if sha256_of((kit / rel).read_bytes()) != digest:
            raise RederiveError(f"the rebuilt kit's {rel} is not the sha256 its MANIFEST names")
    note("kit rebuilt from the committed seed: MANIFEST equals " + str(manifest_file.name) + " (sha256 " + sha256_of(manifest_file.read_bytes()) + ")")

    # 5. each approved draw's observed.tsv, out of its digest-checked archive
    listed = rv.this_attempt(rv.jsonl(arts), run, attempt, sha)
    obs_dir = work / "obs"
    obs_dir.mkdir()
    files = []
    for row in doc["draws"]:
        if row["state"] != "approved":
            continue
        name = f"draw-{row['os']}-{row['draw']}-a{attempt}"
        try:
            members = rv.read_archive(zips / f"{name}.zip", listed[name][1], set(go.TIMING_MEMBERS))
        except (rv.VerdictError, KeyError, OSError) as exc:
            raise RederiveError(f"{name}: {exc}") from None
        if "timing/observed.tsv" not in members:
            raise RederiveError(f"{name}: no timing/observed.tsv")
        path = obs_dir / f"{row['os']}-{row['draw']}.tsv"
        path.write_bytes(members["timing/observed.tsv"])
        files.append(((row["os"], row["draw"]), str(path)))

    # 6. register, into the work folder
    try:
        result, problems = go.register(str(kit), str(plan), files)
    except go.OutcomeError as exc:
        raise RederiveError(f"register could not read the kit: {exc}") from None
    if problems:
        raise RederiveError("register refused: " + "; ".join(problems[:5]))
    got_outcomes, got_run = (t.encode() for t in go.registered_texts(result))
    out = work / "out"
    out.mkdir()
    (out / "TIMING_OUTCOMES.json").write_bytes(got_outcomes)
    (out / go.RUN_FILE).write_bytes(got_run)
    note(f"register: {len(json.loads(result['outcomes']))} job(s) from {len(result['run']['draws'])} approved draw(s)")

    # the comparison
    failures = []
    for name, got, want in (("TIMING_OUTCOMES.json", got_outcomes, want_outcomes), (go.RUN_FILE, got_run, want_run)):
        same = got == want
        note(f"{name}: re-derived sha256 {sha256_of(got)}, committed {sha256_of(want)}: " + ("byte-identical" if same else "DIFFERENT"))
        if not same:
            failures.append(f"{name} is not byte-identical to the re-derived file")
    try:
        committed_head = json.loads(want_run).get("head_sha")
    except ValueError:
        committed_head = None
    note(f"head sha: plan {doc['head_sha']}, committed {go.RUN_FILE} {committed_head}")
    if committed_head != doc["head_sha"]:
        failures.append(f"the plan's head sha is not {go.RUN_FILE}'s")
    try:
        modes = {j["id"]: go.job_mode(j) for j in json.loads((kit / "jobs.json").read_text())["jobs"]}
        go.read_registered(pathlib.Path(registered) / "TIMING_OUTCOMES.json", modes)
        note("the committed pair validates against the rebuilt kit (read_registered)")
    except (go.OutcomeError, KeyError, ValueError) as exc:
        failures.append(f"the committed pair does not validate against the rebuilt kit: {exc}")
    if failures:
        raise RederiveError("; ".join(failures))
    return report


def main(argv):
    args = list(argv)
    opts = {"--repo": DEFAULT_REPO, "--registered": str(HERE), "--work": None}
    pos = []
    while args:
        a = args.pop(0)
        if a in opts and args:
            opts[a] = args.pop(0)
        elif a.startswith("--"):
            print(__doc__, file=sys.stderr)
            return 2
        else:
            pos.append(a)
    if len(pos) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    keep = opts["--work"] is not None
    work = pathlib.Path(opts["--work"]) if keep else pathlib.Path(tempfile.mkdtemp(prefix="g3-rederive-", dir=pathlib.Path.cwd()))
    if keep and work.exists() and any(work.iterdir()):
        print(f"REDERIVE_FAIL: --work {work} is not empty", file=sys.stderr)
        return 2
    try:
        rederive(pos[0], pos[1], gh_fetch, opts["--registered"], work, repo=opts["--repo"])
    except RederiveError as exc:
        print(f"REDERIVE_FAIL: {exc}")
        return 1
    finally:
        if not keep:
            shutil.rmtree(work, ignore_errors=True)
    print("REDERIVE_PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
