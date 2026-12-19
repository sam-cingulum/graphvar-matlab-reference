"""A G3 firstblind draw's words: what the draw uploads for scoring, and the bound on it. Python 3 stdlib; python3 -I -B.

usage:
  words.py plan KIND FILE
      read the committed kit file FILE (firstblind/g3/SMOKE for the kit smoke, firstblind/g3/HOLDOUT, the lead's
      commitment, for G3) and print the run's plan as GitHub step outputs: kind, seed, manifest, title and the draw
      matrix. FILE is exactly these lines, tab-separated, in this order:
          kit <KIND>   seed <decimal>   manifest <sha256 of the kit's MANIFEST.txt>   draws <per OS>
      and for holdout a fifth, freeze <the private freeze commit, 40 hex>. Smoke draws 1..SMOKE_MAX_DRAWS per OS;
      holdout exactly HOLDOUT_DRAWS (lead ruling, 15 Dec). Refuses anything else.
  words.py kit-txt FILE KIT OUT
      check that KIT (built from FILE's seed) has FILE's MANIFEST.txt digest, and write OUT (the draw record's
      kit.txt): exactly "kit\t<KIND>\nseed\t<SEED>\nmanifest\t<sha256>\n", what the private scorer expects
  words.py pack RESULTS STAGE MANIFEST [KIT]
      the clean run's results tree RESULTS (g3_<part>.jsonl, blobs/<name>.bin: exactly what the driver wrote): write MANIFEST
      (the draw record's words/manifest.tsv: "<sha256>\\t<bytes>\\t<path>" per file, sorted by path) and hard-link
      every file, bytes unchanged, into STAGE/part-<k>/<path>, k = 1, 2, ..., each part at most PART_BYTES raw bytes (first fit, largest
      file first, then by path). Prints the number of parts. Refuses a file name outside the words pattern, an empty
      tree, a file larger than PART_BYTES, or more than MAX_PARTS parts.
  words.py check-tree RESULTS [KIT]
      refuse anything in the driver's results tree RESULTS that is not g3_<part>.jsonl or blobs/<name>.bin, a symbolic
      link, or an empty tree (the work folder belongs outside it: G3_WORK); with KIT (pack takes it too), also a
      g3_<part>.jsonl of a part the kit does not run (all its jobs are engine-only), and any g3_ file but g3_env.jsonl for env/inj
  words.py check-parts KIT KIND
      check the kit's runnable parts (jobs.json "parts" with at least one matlab job, plus env, inj and fn) against this file's
      STEPS (names, with the part inj run by the step env, and every part's timeout_s equal to its step's timeout-minutes);
      KIND is g3 or timing (the timing profile adds the part fn). A part of engine-only jobs has no step.
  words.py steps OUT KIND PART=OUTCOME... [--orphans LOG]
      write OUT, the draw record's timing/steps.tsv: the first line "g3-steps-v1", then one line "<part><TAB><outcome><TAB>
      <timed_out>" per part of STEPS (and fn for the timing profile) in STEPS order, the outcome of that part's CLEAN step
      (GitHub's steps.<id>.outcome: success, failure, cancelled or skipped; timed_out is 1 when it is cancelled, which is
      what a step's timeout-minutes makes of it). Refuses a part missing, repeated or unknown and any other outcome.
      With --orphans LOG (gate/matlab_reaper.py's timing/matlab_orphans.tsv): a clean step that GitHub reports as success
      but that left a MATLAB process behind (an "after" line of the clean role) is written as failure, because a step that
      did not end alone is not a success (its later steps' times and outputs are suspect). The columns and the four values
      are the ones the private scorer reads; nothing else in the file changes, and LOG names the process.
  words.py budget KIND JOB_MINUTES
      print the timeout arithmetic of KIND's workflow (g3 or timing): the sum of the steps' timeout-minutes per run, for the
      clean and the probed run together, against the job's timeout-minutes JOB_MINUTES (which GitHub-hosted runners cap at
      360). Always exits 0: the workflow records it, the jobs' own timeouts judge.
  words.py check-sizes ARTIFACTS.jsonl RUN ATTEMPT
      the run's words archives (words-<os>-<draw>-a<attempt>-<k>) in the provider's listing: every one at most
      MAX_ARCHIVE bytes, parts 1..k with no gap per draw. Exit 0 only if all hold.

The private scorer (cingulum-cpm tests/parity/g3_graph_firstblind/score_run.py) checks the same: each archive's
provider digest and size, the bound, and that the archives unpack to exactly the words manifest. A part of at most
PART_BYTES raw bytes zips to at most PART_BYTES plus a little deflate and header overhead, well under MAX_ARCHIVE.
"""
import hashlib
import json
import os
import pathlib
import re
import sys

PART_BYTES = 1_400_000_000
MAX_ARCHIVE = 1_500_000_000      # 1.5 GB per archive (lead ruling, 15 Dec)
MAX_PARTS = 9
BLOB_CASE_CHARS = re.compile(r"[^A-Za-z0-9_-]")    # g3_record.m enc_plain: regexprep(caseId, '[^A-Za-z0-9_-]', '_')
WORDS_PATH = re.compile(r"g3_[A-Za-z0-9][A-Za-z0-9_-]*\.jsonl|blobs/[A-Za-z0-9_][A-Za-z0-9_.-]*\.bin")
WORDS_ARCHIVE = re.compile(r"words-(ubuntu-[0-9]{2}\.[0-9]{2})-([1-9][0-9]{0,2})-a([1-9][0-9]*)-([1-9])")
KINDS = ("holdout", "smoke")
OSES = ("ubuntu-22.04", "ubuntu-24.04")
HOLDOUT_DRAWS = 60                # per OS (lead ruling, 15 Dec)
SMOKE_MAX_DRAWS = 12
JOB_MINUTES = 360                          # the job's timeout-minutes: the most GitHub-hosted runners allow
ENV_STEP_MINUTES = 150                     # the step env (the parts env and inj together): run 50319345983's env took 110 minutes
# The kit (make_input.py, pinned by the private repository: PUBLIC.sha256) gives env and inj 30 + 60 minutes. The step env is
# allowed more than the kit's budget, nothing else is: check_parts requires every other step's timeout to equal the kit's.
KIT_STEP_MINUTES = {"env": 90}
# The workflow's steps, one per RUNNABLE part of the kit's jobs.json except inj: (part, paired-session step name, timeout-minutes).
# A part is runnable when the driver writes a file for it: it has at least one job of mode matlab (or it is env, inj or fn). A part
# whose jobs are all engine-only (F14 today: the forecast and the engine CI assert them, MATLAB never runs them) has NO step:
# ref_g3.m writes no file for it and a step would fail G3:nothing_returned. runnable_parts() derives that from the generated kit,
# and check-parts refuses a kit whose runnable parts are not these steps. The driver writes the env and the inj records in one run
# of the part env (part_env.m: g3_env.jsonl), so the step env stands for the kit's two parts env and inj (ref_g3.m has no code for a
# part inj: a step for it would write no record and fail G3:nothing_returned), and its timeout is the two parts' timeout_s together (KIT_STEP_MINUTES), or ENV_STEP_MINUTES: the one step whose timeout is more than the kit's.
# The session
# step name is lower-case with '-' as '_' (gate/session/graph_session_entry.m: ^[a-z][a-z0-9_]{0,31}$); the driver gets the
# part name itself. A part's timeout-minutes is the kit's timeout_s / 60 (firstblind/g3/make_input.py parts()).
STEPS = (("env", "env", ENV_STEP_MINUTES), ("F1", "f1", 15), ("F2", "f2", 10), ("F3", "f3", 10), ("F4", "f4", 50),
         ("F4u", "f4u", 15), ("F5", "f5", 60), ("F5u", "f5u", 10), ("F6", "f6", 35), ("F7", "f7", 10), ("F8", "f8", 35),
         ("F9", "f9", 10), ("F9b", "f9b", 10), ("F10-268", "f10_268", 30), ("F10-64", "f10_64", 10), ("F11", "f11", 10),
         ("F12-B", "f12_b", 15), ("F12-W", "f12_w", 20), ("F13", "f13", 10), ("F14p", "f14p", 10))
SHARED_STEPS = {"inj": "env"}              # a kit part that has no step of its own: the step that runs it
FN_STEP = ("fn", "fn", 30)                  # the timing profile's part fn (function-level calls), timing smoke only
SESSION_STEP = re.compile(r"[a-z][a-z0-9_]{0,31}")
TITLES = {"smoke": "G3 kit smoke (not a certification)", "holdout": "G3 whole-job firstblind"}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def read_kit_file(kind, path):
    """{kit, seed, manifest, draws[, freeze]} of a committed kit file, refusing anything but the exact format."""
    if kind not in KINDS:
        raise SystemExit(f"words.py: kind must be one of {KINDS}")
    keys = ["kit", "seed", "manifest", "draws"] + (["freeze"] if kind == "holdout" else [])
    text = pathlib.Path(path).read_text()
    lines = text.split("\n")
    if lines[-1] != "" or len(lines) != len(keys) + 1:
        raise SystemExit(f"words.py: {path} must be exactly {len(keys)} lines, each ending in a newline")
    out = {}
    for key, line in zip(keys, lines):
        parts = line.split("\t")
        if len(parts) != 2 or parts[0] != key:
            raise SystemExit(f"words.py: {path}: expected a line '{key}<TAB>value', got {line[:80]!r}")
        out[key] = parts[1]
    if out["kit"] != kind:
        raise SystemExit(f"words.py: {path} is the {out['kit']!r} kit file, not {kind!r}")
    if not re.fullmatch(r"0|[1-9][0-9]{0,18}", out["seed"]) or int(out["seed"]) >= 1 << 63:
        raise SystemExit("words.py: seed must be a decimal integer in [0, 2^63)")
    if not re.fullmatch(r"[0-9a-f]{64}", out["manifest"]):
        raise SystemExit("words.py: manifest must be 64 lower-case hex digits")
    if not re.fullmatch(r"[1-9][0-9]{0,2}", out["draws"]):
        raise SystemExit("words.py: draws must be a positive decimal integer")
    draws = int(out["draws"])
    if kind == "holdout" and draws != HOLDOUT_DRAWS:
        raise SystemExit(f"words.py: holdout draws must be {HOLDOUT_DRAWS} per OS")
    if kind == "smoke" and draws > SMOKE_MAX_DRAWS:
        raise SystemExit(f"words.py: smoke draws must be at most {SMOKE_MAX_DRAWS} per OS")
    if kind == "holdout" and not re.fullmatch(r"[0-9a-f]{40}", out["freeze"]):
        raise SystemExit("words.py: freeze must be a 40-hex commit")
    return out


def session_step(part):
    """The paired session's step name of a part: lower-case, '-' as '_'."""
    return part.lower().replace("-", "_")


def tree_files(results, kit=None):
    """[(relative path, size, path)] of a results tree, refusing a symbolic link, a name outside the words pattern and an
    empty tree. With a KIT directory, also a part file (g3_<part>.jsonl) the kit has no runnable part for, with the reason."""
    results = pathlib.Path(results)
    files = []
    for p in sorted(results.rglob("*")):
        if p.is_symlink():
            raise SystemExit(f"words.py: {p} is a symbolic link")
        if p.is_dir():
            continue
        rel = p.relative_to(results).as_posix()
        if not WORDS_PATH.fullmatch(rel):
            raise SystemExit(f"words.py: {rel} is not a words file name (g3_<part>.jsonl or blobs/<name>.bin)")
        if kit is not None and rel.startswith("g3_"):
            why = file_refusal(kit, rel)
            if why:
                raise SystemExit(f"words.py: {rel} is not a file the driver writes for this kit: {why}")
        files.append((rel, p.stat().st_size, p))
    if not files:
        raise SystemExit("words.py: the results tree is empty")
    check_blob_refs(results, files)
    return files


def blob_refs(node):
    """Every blob name a decoded record names, in document order ({"size": ..., "blob": "<name>"} anywhere in it)."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "blob" and isinstance(v, str):
                yield v
            else:
                yield from blob_refs(v)
    elif isinstance(node, list):
        for v in node:
            yield from blob_refs(v)


def check_blob_refs(results, files):
    """The blob names the records of a results tree carry (kit smoke, 20 Dec: g3_record collect() named a blob after the
    stored file alone, so F10-D268-var, F10-D268-sd and F6-random-268 wrote 40 names in common and the last writer won; 64 items
    of the first two or the last lost their MATLAB words). Refused: a name that does not begin with the record's own case (the job
    id) and "__", a name two records (or one record twice) carry, and a name whose file is not in the tree. A record that
    names no blob (nearly all) is not parsed."""
    present = {rel for rel, _, _ in files}
    seen = {}
    for rel, _, p in files:
        if not rel.startswith("g3_"):
            continue
        with open(p, "r", encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if '"blob"' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError as exc:
                    raise SystemExit(f"words.py: {rel} line {n} is not JSON: {exc}")
                case = rec.get("case") if isinstance(rec, dict) else None
                if not isinstance(case, str) or not case:
                    raise SystemExit(f"words.py: {rel} line {n} names a blob and has no case")
                stem = BLOB_CASE_CHARS.sub("_", case) + "__"
                for name in blob_refs(rec):
                    where = f"{rel} line {n} (case {case})"
                    if not name.startswith(stem):
                        raise SystemExit(f"words.py: {where}: blob {name} does not begin with the case {stem!r}")
                    if name in seen:
                        raise SystemExit(f"words.py: {where}: blob {name} is already named by {seen[name]}")
                    if f"blobs/{name}" not in present:
                        raise SystemExit(f"words.py: {where}: blob {name} is not in the tree")
                    seen[name] = where


MODES = ("matlab", "engine-only")


def job_modes(doc):
    """{job id: mode} of a kit's jobs.json. A job with no mode, or a mode that is neither matlab nor engine-only, is refused:
    every real kit carries one, and neither is a safe default (the scorer's strict_audit.job_mode and g3_outcomes.py agree)."""
    modes = {}
    for j in doc.get("jobs", []):
        if not isinstance(j, dict) or j.get("mode") not in MODES:
            raise SystemExit(f"words.py: job {j.get('id') if isinstance(j, dict) else str(j)[:40]}: mode "
                             f"{j.get('mode') if isinstance(j, dict) else None!r} is not one of {MODES}")
        modes[j["id"]] = j["mode"]
    return modes


def load_parts(kit):
    """(parts, runnable names) of a kit directory: the parts of jobs.json in order, and the names of those the driver writes a
    file for. A part with jobs, none of mode matlab, is not runnable (its jobs are engine-only); env, inj and fn (no jobs of
    their own) are."""
    doc = json.loads((pathlib.Path(kit) / "jobs.json").read_text())
    mode = job_modes(doc)
    parts = doc["parts"]
    return parts, [p["name"] for p in parts if not p.get("jobs") or any(mode.get(j) == "matlab" for j in p["jobs"])]


def runnable_files(kit):
    """The part files a draw's results tree may hold: g3_env.jsonl for env and inj, g3_<part>.jsonl for every other
    runnable part. A file for a part that is not runnable (all engine-only) is unexpected."""
    _, names = load_parts(kit)
    return {"g3_env.jsonl" if n in SHARED_STEPS or n == "env" else f"g3_{n}.jsonl" for n in names}


def file_refusal(kit, rel):
    """Why a part file g3_<name>.jsonl is not one the driver writes for the kit, or None when it is. The files are g3_env.jsonl
    (the parts env and inj together) and g3_<part>.jsonl for every other runnable part."""
    name = rel[len("g3_"):-len(".jsonl")]
    doc = json.loads((pathlib.Path(kit) / "jobs.json").read_text())
    parts, runnable = load_parts(kit)
    names = [p["name"] for p in parts]
    if name == "inj":
        return "the part inj is run by env: its 76 records are in g3_env.jsonl, it has no file of its own"
    if name == "fn" and "fn" not in names:
        return f"the part fn is the timing profile's; this kit's profile is {doc.get('profile')!r} and has no part fn"
    if name not in names:
        return f"{name} is not a part of this kit (parts: {', '.join(names)})"
    if name not in runnable:
        return f"the part {name} has only engine-only jobs: MATLAB never runs it and the driver writes no file for it"
    return None


def check_parts(kit, kind):
    """Problems (a list of text) between the kit's runnable parts and STEPS: the runnable parts' names are STEPS' (and fn for
    the timing profile) with the part inj after env, and each step's timeout equals the timeout_s of the kit parts it runs."""
    if kind not in ("g3", "timing"):
        raise SystemExit("words.py: check-parts KIND is g3 or timing")
    want = list(STEPS) + ([FN_STEP] if kind == "timing" else [])
    names = []
    for w in want:
        names.append(w[0])
        names += [part for part, step in SHARED_STEPS.items() if step == w[0]]
    parts, runnable = load_parts(kit)
    problems = []
    if runnable != names:
        problems.append(f"the kit's runnable parts {runnable} are not the workflow's {names}")
        return problems
    timeout = {p["name"]: p.get("timeout_s", 1 << 30) for p in parts}
    for name, step, minutes in want:
        total = timeout[name] + sum(timeout[part] for part, s in SHARED_STEPS.items() if s == name)
        kit_minutes = KIT_STEP_MINUTES.get(name, minutes)
        if total != 60 * kit_minutes or minutes < kit_minutes:
            problems.append(f"step {name}: the kit's timeout_s {total} is not the {kit_minutes} minutes the workflow's {minutes}-minute step is checked against")
    steps = [w[1] for w in want]
    if any(session_step(w[0]) != w[1] or not SESSION_STEP.fullmatch(w[1]) for w in want) or len(set(steps)) != len(steps):
        problems.append("the session step names are not a one-to-one lower-case mapping of the part names")
    return problems


STEP_OUTCOMES = ("success", "failure", "cancelled", "skipped")


def orphan_parts(log):
    """The parts whose CLEAN step left a MATLAB process behind, from gate/matlab_reaper.py's LOG ([] for a missing LOG)."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "gate"))
    try:
        import matlab_reaper
    finally:
        sys.path.pop(0)
    by_session = {w[1]: w[0] for w in list(STEPS) + [FN_STEP]}
    parts = set()
    for phase, role, step, _pid, _comm, _kill, _result in matlab_reaper.read_log(log):
        if phase == "after" and role == "clean":
            if step not in by_session:
                raise SystemExit(f"words.py: {log}: {step!r} is not a session step of this workflow")
            parts.add(by_session[step])
    return parts


def steps_tsv(kind, pairs, orphans=()):
    """The text of timing/steps.tsv from PART=OUTCOME pairs (the contract the cingulum-cpm scorer reads). A part in ORPHANS
    (its clean step left a MATLAB process) whose outcome is success is written as failure: no new column, no new value."""
    if kind not in ("g3", "timing"):
        raise SystemExit("words.py: steps KIND is g3 or timing")
    want = [w[0] for w in STEPS] + ([FN_STEP[0]] if kind == "timing" else [])
    got = {}
    for pair in pairs:
        part, sep, outcome = pair.partition("=")
        if not sep or part not in want or part in got or outcome not in STEP_OUTCOMES:
            raise SystemExit(f"words.py: steps: {pair!r} is not a new PART=OUTCOME of this profile")
        got[part] = outcome
    if sorted(got) != sorted(want):
        raise SystemExit(f"words.py: steps: missing {sorted(set(want) - set(got))}")
    if not set(orphans) <= set(want):
        raise SystemExit(f"words.py: steps: orphans of {sorted(set(orphans) - set(want))} are not parts of this profile")
    for part in orphans:
        if got[part] == "success":
            got[part] = "failure"
    return "g3-steps-v1\n" + "".join(f"{p}\t{got[p]}\t{int(got[p] == 'cancelled')}\n" for p in want)


def budget_text(kind, job_minutes):
    """The timeout arithmetic of a workflow's job: the sum of the steps' timeout-minutes, per run and for both runs."""
    if kind not in ("g3", "timing"):
        raise SystemExit("words.py: budget KIND is g3 or timing")
    steps = list(STEPS) + ([FN_STEP] if kind == "timing" else [])
    run = sum(m for _, _, m in steps)
    both = 2 * run
    lines = [f"timeout budget ({kind}): {len(steps)} MATLAB steps per run, step timeouts sum to {run} min "
             f"(env {ENV_STEP_MINUTES}, others {run - ENV_STEP_MINUTES})",
             f"clean + probed: 2 x {run} = {both} min of step timeouts against the job's timeout-minutes {job_minutes} "
             f"(GitHub-hosted runners allow at most {JOB_MINUTES})"]
    if both > job_minutes:
        lines.append(f"worst case does NOT fit: the step timeouts exceed the job's by {both - job_minutes} min; the job fits only "
                     f"if the steps' actual times stay below their timeouts (both runs together under {job_minutes} min, setup included)")
    else:
        lines.append(f"worst case fits with {job_minutes - both} min to spare")
    return "\n".join(lines) + "\n"


def plan(kind, path):
    k = read_kit_file(kind, path)
    matrix = {"include": [{"os": o, "draw": d} for o in OSES for d in range(1, int(k["draws"]) + 1)]}
    return [f"kind={kind}", f"seed={k['seed']}", f"manifest={k['manifest']}", f"title={TITLES[kind]}",
            "matrix=" + json.dumps(matrix, separators=(",", ":"))]


def kit_txt(path, kit, out):
    kind = pathlib.Path(path).read_text().split("\n", 1)[0].partition("\t")[2]
    k = read_kit_file(kind, path)
    manifest = sha256_file(pathlib.Path(kit) / "MANIFEST.txt")
    if manifest != k["manifest"]:
        raise SystemExit(f"words.py: the kit's MANIFEST.txt is {manifest}, {path} commits {k['manifest']}")
    pathlib.Path(out).write_text(f"kit\t{kind}\nseed\t{k['seed']}\nmanifest\t{manifest}\n")


def pack(results, stage, manifest, kit=None):
    results, stage = pathlib.Path(results), pathlib.Path(stage)
    if stage.exists():
        raise SystemExit(f"words.py: {stage} exists")
    files = tree_files(results, kit)
    for rel, size, _ in files:
        if size > PART_BYTES:
            raise SystemExit(f"words.py: {rel} is {size} bytes, more than one part holds")
    lines = [f"{sha256_file(p)}\t{size}\t{rel}" for rel, size, p in files]
    pathlib.Path(manifest).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(manifest).write_text("\n".join(lines) + "\n")
    parts = []                                       # [bytes, [files]]
    for rel, size, p in sorted(files, key=lambda f: (-f[1], f[0])):
        for part in parts:
            if part[0] + size <= PART_BYTES:
                part[0] += size
                part[1].append((rel, p))
                break
        else:
            parts.append([size, [(rel, p)]])
    if len(parts) > MAX_PARTS:
        raise SystemExit(f"words.py: {len(parts)} parts, more than {MAX_PARTS}")
    for k, (_, members) in enumerate(parts, 1):
        for rel, p in members:
            target = stage / f"part-{k}" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            os.link(p, target)
    return len(parts), [b for b, _ in parts]


def check_sizes(artifacts, run, attempt):
    parts, problems = {}, []
    for a in artifacts:
        m = WORDS_ARCHIVE.fullmatch(a.get("name", "")) if isinstance(a, dict) else None
        if not m:
            continue
        wr = a.get("workflow_run") or {}
        if str(wr.get("id")) != run or m[3] != attempt:
            continue
        size = a.get("size_in_bytes")
        if not isinstance(size, int) or size > MAX_ARCHIVE:
            problems.append(f"{a['name']} is {size} bytes, above the {MAX_ARCHIVE}-byte bound")
        parts.setdefault((m[1], int(m[2])), []).append(int(m[4]))
    for (os_, d), ks in sorted(parts.items()):
        if sorted(ks) != list(range(1, len(ks) + 1)):
            problems.append(f"{os_} draw {d}: words archives {sorted(ks)} are not 1..k")
    return parts, problems


def main(argv):
    cmd, args = (argv[1], argv[2:]) if len(argv) > 1 else (None, [])
    if cmd == "plan" and len(args) == 2:
        print("\n".join(plan(*args)))
        return 0
    if cmd == "kit-txt" and len(args) == 3:
        kit_txt(*args)
        return 0
    if cmd == "pack" and len(args) in (3, 4):
        k, sizes = pack(*args)
        print(k)
        print(f"words.py: {k} part(s), raw bytes {sizes}", file=sys.stderr)
        return 0
    if cmd == "check-tree" and len(args) in (1, 2):
        files = tree_files(*args)
        print(f"words.py: {len(files)} file(s), {sum(f[1] for f in files)} bytes, all words files")
        return 0
    if cmd == "check-parts" and len(args) == 2:
        problems = check_parts(*args)
        for p in problems:
            print(f"  FAIL {p}")
        print(f"words.py: the kit's parts {'match' if not problems else 'DO NOT match'} the workflow's steps")
        return 0 if not problems else 1
    if cmd == "steps" and len(args) >= 3:
        pairs, orphans = args[2:], ()
        if "--orphans" in pairs:
            i = pairs.index("--orphans")
            if i != len(pairs) - 2:
                raise SystemExit("words.py: steps: --orphans LOG comes last")
            orphans = orphan_parts(pairs[i + 1])
            pairs = pairs[:i]
        pathlib.Path(args[0]).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(args[0]).write_text(steps_tsv(args[1], pairs, orphans))
        return 0
    if cmd == "budget" and len(args) == 2 and args[1].isdigit():
        print(budget_text(args[0], int(args[1])), end="")
        return 0
    if cmd == "check-sizes" and len(args) == 3:
        artifacts = [json.loads(l) for l in pathlib.Path(args[0]).read_text().splitlines() if l.strip()]
        parts, problems = check_sizes(artifacts, args[1], args[2])
        print(f"words archives: {sum(len(v) for v in parts.values())} for {len(parts)} draw(s), bound {MAX_ARCHIVE} bytes")
        for p in problems:
            print(f"  FAIL {p}")
        return 0 if not problems else 1
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
