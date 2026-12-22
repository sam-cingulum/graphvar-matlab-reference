"""The run of the G4-1 firstblind (.github/workflows/ref-g4-firstblind.yml): its plan, its steps and their limits, the clock of
every step, and the words that a draw uploads. Python 3 stdlib; python3 -I -B. The kit itself is checked by kit.py.

usage:
  words.py plan KIND LANE FILE LIMITS
      read the committed kit file FILE (firstblind/g4/SMOKE or HOLDOUT) and the table LIMITS, and print the run's plan as GitHub
      step outputs: kind, lane, first (the lane's first folder), seed, manifest, archive, tag, title, limits (JSON, session step
      name -> minutes, for the steps of both lanes) and the draw matrix. FILE is exactly these lines, tab-separated, in this order:
          kit <KIND>   seed <decimal>   manifest <sha256 of MANIFEST.txt>   draws <per OS>   archive <sha256 of the archive>
          tag <the release that holds the archive: g4-1-<KIND>>
      and for holdout a seventh, freeze <40 hex>. A value PENDING, in FILE or among the limits of KIND, is refused.
  words.py budget KIND LANE LIMITS
      print the time sum of a job: the step limits of both runs and OUTSIDE_MINUTES against JOB_MINUTES. Exit 1 if it doesn't fit.
  words.py kit-txt FILE LANE OUT
      write the draw record's kit.txt: exactly four lines, kit, seed, manifest, lane. Run it after kit.py take has passed.
  words.py start ROLE STEP
      just before a MATLAB step: note the time, and print go=true to $GITHUB_OUTPUT. In the probed run a step starts only if its whole
      limit still ends before minute JOB_MINUTES of the job (G4_JOB_START); otherwise go=false and a warning, and it is skipped.
  words.py stop ROLE STEP OUTCOME
      just after it: append the step's seconds to results/session/timing/step_seconds.tsv. Its first line is "g4-step-seconds-v1", its
      second "cpu<TAB><model>", then per step "<role><TAB><step><TAB><seconds><TAB><outcome><TAB><limit in minutes>". A step that
      did not start has "-" for its seconds. The seconds hold the start of MATLAB.
  words.py check-tree RESULTS LANE
      refuse anything in the results tree but <folder>/g4fn_<step>.jsonl, g4fn_env.jsonl in the first folder, and
      <folder>/blobs/<name>.bin, for the folders of LANE; also a symbolic link, an empty tree, and a record whose blob is
      missing, named twice, or named after another case
  words.py pack RESULTS STAGE MANIFEST LANE
      check the tree as check-tree does, and that every record file of LANE is there; write MANIFEST ("<sha256><TAB><bytes><TAB><path>"
      per file, sorted by path) and hard-link every file, bytes unchanged, into STAGE/part-<k>/<path>, each part at most PART_BYTES raw
      bytes. Prints the number of parts.
  words.py steps OUT LANE STEP=OUTCOME... [--orphans LOG]
      write OUT, the draw record's timing/steps.tsv: the first line "g3-steps-v1", then "<step><TAB><outcome><TAB><1 if cancelled, else
      0>" per folder of LANE, in order; env is not in it. A clean step that left a MATLAB process behind (LOG, written by
      gate/matlab_reaper.py) and was reported as success is written as failure.
  words.py check-sizes ARTIFACTS.jsonl RUN ATTEMPT
      the run's words archives in the provider's listing: each at most MAX_ARCHIVE bytes, parts 1..k with no gap per draw

A step is named after its folder in the kit: n268/c is the step n268-c, and n268_c in the paired session and in the workflow's ids.
"""
import hashlib
import json
import os
import pathlib
import re
import sys
import time

sys.dont_write_bytecode = True

KINDS = ("smoke", "holdout")
OSES = ("ubuntu-22.04", "ubuntu-24.04")
HOLDOUT_DRAWS = 60                         # per OS, as in G3
SMOKE_DRAWS = 20                           # per OS
PENDING = "PENDING"
JOB_MINUTES = 350                          # below the 360 that GitHub-hosted runners allow, so that the last uploads still run
OUTSIDE_MINUTES = 45                       # everything in a job that is not a MATLAB step of the two runs
MIN_HOLDOUT_LIMIT = 3                      # minutes; 5 in a lane whose limits fit with it (test_words.py holds the committed table to that)
PART_BYTES = 1_400_000_000
MAX_ARCHIVE = 1_500_000_000
MAX_PARTS = 9

ATLASES = ("n268", "n379")
LANES = {
    "1M": ("text", "row", "big", "bare") + tuple(f"{a}/{s}" for a in ATLASES
                                                 for s in ("c", "ma", "p", "s", "ms", "mz", "dr", "cm", "cn", "ca", "cz")),
    "1R": ("few",) + tuple(f"{a}/{s}" for a in ATLASES for s in ("nu", "nd", "nr", "nm2")),
}
ENV = "env"                                # the driver's own part, first in both runs, in the lane's first folder
ROLES = ("clean", "probed")
OUTCOMES = ("success", "failure", "cancelled", "skipped")
TITLES = {"smoke": "G4-1 smoke, lane {} (not a certification)", "holdout": "G4-1 firstblind, lane {}"}

LIMITS_HEADER = "lane\tstep\tsmoke\tholdout\treason of the smoke limit"
TIMES_HEADER = "lane\tstep\tslowest"
SECONDS_HEADER = "g4-step-seconds-v1"
SECONDS = pathlib.Path("results/session/timing/step_seconds.tsv")
CPU = pathlib.Path("results/session/cpu.txt")
BLOB = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.bin")
BLOB_CASE_CHARS = re.compile(r"[^A-Za-z0-9_-]")             # drivers/g3/g3_record.m writes these as "_" in a blob's name
WORDS_ARCHIVE = re.compile(r"words-(ubuntu-[0-9]{2}\.[0-9]{2})-([1-9][0-9]{0,2})-a([1-9][0-9]*)-([1-9])")


def fail(text):
    raise SystemExit(f"words.py: {text}")


def step_name(folder):
    return folder.replace("/", "-")


def session_name(folder):
    return folder.replace("/", "_")


def last_name(folder):
    return folder.rsplit("/", 1)[-1]


def need_lane(lane):
    if lane not in LANES:
        fail(f"the lane must be one of {', '.join(LANES)}, not {lane!r}")
    return LANES[lane]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------------------------------------ the kit file and the limits
def read_kit_file(kind, path):
    if kind not in KINDS:
        fail(f"the kit must be one of {', '.join(KINDS)}, not {kind!r}")
    path = pathlib.Path(path)
    if not path.is_file():
        fail(f"{path} is not committed, so there is no {kind} run")
    forms = {"kit": kind, "seed": r"0|[1-9][0-9]{0,18}", "manifest": "[0-9a-f]{64}", "draws": "[1-9][0-9]{0,2}", "archive": "[0-9a-f]{64}",
             "tag": f"g4-1-{kind}"}
    if kind == "holdout":
        forms["freeze"] = "[0-9a-f]{40}"
    lines = path.read_text().split("\n")
    if lines[-1] != "" or len(lines) != len(forms) + 1:
        fail(f"{path} must be exactly {len(forms)} lines, each ending in a newline")
    out = {}
    for key, line in zip(forms, lines):
        parts = line.split("\t")
        if len(parts) != 2 or parts[0] != key:
            fail(f"{path}: expected the line {key}<TAB>value, got {line[:80]!r}")
        out[key] = parts[1]
    waiting = [key for key, value in out.items() if value == PENDING]
    if waiting:
        fail(f"{path} still says PENDING for {', '.join(waiting)}: the {kind} kit is not published yet, so nothing runs")
    for key, form in forms.items():
        if not re.fullmatch(form, out[key]):
            fail(f"{path}: {key} is malformed: {out[key][:80]!r}")
    if int(out["seed"]) >= 1 << 63:
        fail(f"{path}: the seed must be below 2^63")
    draws = {"smoke": SMOKE_DRAWS, "holdout": HOLDOUT_DRAWS}[kind]
    if int(out["draws"]) != draws:
        fail(f"{path}: the {kind} kit has {draws} draws per OS, not {out['draws']}")
    return out


def read_limits(path):
    """{lane: {step: {"smoke": minutes or None, "holdout": ...}}}; None stands for PENDING. The steps are the lane's, env first."""
    lines = pathlib.Path(path).read_text().split("\n")
    if lines[-1] != "" or lines[0] != LIMITS_HEADER:
        fail(f"{path} doesn't start with its header or doesn't end in a newline")
    table, order = {lane: {} for lane in LANES}, []
    for line in lines[1:-1]:
        f = line.split("\t")
        if len(f) != 5 or not f[4].strip() or any(not re.fullmatch(PENDING + "|[1-9][0-9]{0,2}", v) for v in f[2:4]):
            fail(f"{path}: malformed line {line[:80]!r}")
        order.append((f[0], f[1]))
        table.setdefault(f[0], {})[f[1]] = {k: None if v == PENDING else int(v) for k, v in zip(KINDS, f[2:4])}
    want = [(lane, s) for lane in LANES for s in [ENV] + [step_name(x) for x in LANES[lane]]]
    if order != want:
        fail(f"{path}: the lines are not the steps of both lanes, each once and in their order")
    return table


def limits_of(kind, lane, table):
    """{step: minutes} of a lane, refusing PENDING."""
    need_lane(lane)
    waiting = [s for s, v in table[lane].items() if v[kind] is None]
    if waiting:
        fail(f"the {kind} limits of lane {lane} still say PENDING ({len(waiting)} steps): they come from the times of the smoke run")
    return {s: v[kind] for s, v in table[lane].items()}


def read_times(path):
    """{(lane, step): slowest seconds of the smoke run, clean or probed}"""
    lines = pathlib.Path(path).read_text().split("\n")
    if lines[-1] != "" or lines[0] != TIMES_HEADER:
        fail(f"{path} doesn't start with its header or doesn't end in a newline")
    out = {}
    for line in lines[1:-1]:
        f = line.split("\t")
        if len(f) != 3 or not re.fullmatch(r"[0-9]+(\.[0-9]+)?", f[2]) or (f[0], f[1]) in out:
            fail(f"{path}: malformed line {line[:80]!r}")
        out[f[0], f[1]] = float(f[2])
    return out


def holdout_problems(limits, lane, times):
    """Why the holdout limits of a lane don't follow from the smoke's times: twice the slowest time, and MIN_HOLDOUT_LIMIT minutes."""
    out = []
    for step, minutes in limits.items():
        slowest = times.get((lane, step))
        if slowest is None:
            out.append(f"{step} has no smoke time")
        elif minutes * 60 < 2 * slowest or minutes < MIN_HOLDOUT_LIMIT:
            out.append(f"{step}: {minutes} minutes are less than twice {slowest} s, or less than {MIN_HOLDOUT_LIMIT} minutes")
    return out


def total(limits):
    return 2 * sum(limits.values()) + OUTSIDE_MINUTES


def budget_text(kind, lane, limits):
    one = sum(limits.values())
    return (f"{kind}, lane {lane}: {len(limits)} MATLAB steps per run, their limits sum to {one} minutes\n"
            f"both runs 2 x {one} = {2 * one}, everything outside the steps {OUTSIDE_MINUTES}: {total(limits)} of {JOB_MINUTES} minutes\n")


def checked_limits(kind, lane, path):
    table = read_limits(path)
    limits = limits_of(kind, lane, table)
    if total(limits) >= JOB_MINUTES:
        fail(f"the {kind} limits of lane {lane} don't fit: {total(limits)} minutes are not below the job's {JOB_MINUTES}")
    if kind == "holdout":
        times = pathlib.Path(path).with_name("SMOKE_TIMES.tsv")
        if not times.is_file():
            fail(f"{times} is not committed, and the holdout limits must follow from it")
        problems = holdout_problems(limits, lane, read_times(times))
        if problems:
            fail("the holdout limits don't follow from the smoke times: " + "; ".join(problems))
    return limits


def plan(kind, lane, path, limits_path):
    folders = need_lane(lane)
    k = read_kit_file(kind, path)
    limits = checked_limits(kind, lane, limits_path)
    matrix = {"include": [{"os": o, "draw": d} for o in OSES for d in range(1, int(k["draws"]) + 1)]}
    # A step of the other lane never runs. It gets this lane's largest limit, so that no expression in the workflow is empty.
    every = {session_name(x): limits.get(step_name(x), max(limits.values())) for fs in LANES.values() for x in fs}
    every = {ENV: limits[ENV], **every}
    tight = {"separators": (",", ":")}
    return [f"kind={kind}", f"lane={lane}", f"first={folders[0]}", f"seed={k['seed']}", f"manifest={k['manifest']}", f"archive={k['archive']}",
            f"tag={k['tag']}", f"title={TITLES[kind].format(lane)}", "limits=" + json.dumps(every, **tight), "matrix=" + json.dumps(matrix, **tight)]


def kit_txt(path, lane, out):
    need_lane(lane)
    kind = pathlib.Path(path).read_text().split("\n", 1)[0].partition("\t")[2]
    k = read_kit_file(kind, path)
    out = pathlib.Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"kit\t{kind}\nseed\t{k['seed']}\nmanifest\t{k['manifest']}\nlane\t{lane}\n")


# ------------------------------------------------------------------------------------------------ the clock
def clock_file(role, step):
    return pathlib.Path(os.environ["RUNNER_TEMP"]) / "g4-clock" / f"{role}-{step}"


def check_step(role, step):
    names = {ENV} | {session_name(x) for fs in LANES.values() for x in fs}
    if role not in ROLES or step not in names:
        fail(f"no step {step!r} of the run {role!r}")


def shown(step):
    """The name of a step in the records, from its session name."""
    return next((step_name(x) for fs in LANES.values() for x in fs if session_name(x) == step), step)


def start(role, step, now=None):
    check_step(role, step)
    now = time.time() if now is None else now
    minutes = json.loads(os.environ["G4_LIMITS"])[step]
    end = int(os.environ["G4_JOB_START"]) + 60 * JOB_MINUTES
    go = role == "clean" or now + 60 * minutes <= end
    if go:
        f = clock_file(role, step)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"{now:.3f}\n")
    else:
        print(f"::warning title=Not started, no time left::{role} run, step {shown(step)}: its limit of {minutes} minutes would end after minute "
              f"{JOB_MINUTES} of the job. It is skipped, and the draw fails its pair check. The times already measured stay in the record.")
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        f.write(f"go={'true' if go else 'false'}\n")
    return go


def cpu_model():
    if CPU.is_file():
        for line in CPU.read_text(errors="replace").splitlines():
            if line.startswith("CPU approved: "):
                return line[len("CPU approved: "):].strip().replace("\t", " ")
    return "unknown"


def stop(role, step, outcome, now=None):
    check_step(role, step)
    if outcome not in OUTCOMES:
        fail(f"{outcome!r} is no outcome of a step")
    now = time.time() if now is None else now
    f = clock_file(role, step)
    seconds = "-" if outcome == "skipped" or not f.is_file() else f"{now - float(f.read_text()):.1f}"
    SECONDS.parent.mkdir(parents=True, exist_ok=True)
    if not SECONDS.exists():
        SECONDS.write_text(f"{SECONDS_HEADER}\ncpu\t{cpu_model()}\n")
    with open(SECONDS, "a") as out:
        out.write(f"{role}\t{shown(step)}\t{seconds}\t{outcome}\t{json.loads(os.environ['G4_LIMITS'])[step]}\n")


# ------------------------------------------------------------------------------------------------ the words
def tree_files(results, lane, complete=False):
    """[(relative path, size, path)] of a results tree, sorted; see check-tree and, with COMPLETE, pack."""
    results, folders = pathlib.Path(results), need_lane(lane)
    records = {f"{x}/g4fn_{last_name(x)}.jsonl" for x in folders} | {f"{folders[0]}/g4fn_{ENV}.jsonl"}
    files = []
    for p in sorted(results.rglob("*")):
        rel = p.relative_to(results).as_posix()
        if p.is_symlink():
            fail(f"{rel} is a symbolic link")
        if p.is_dir():
            continue
        folder, _, name = rel.rpartition("/blobs/")
        if not p.is_file() or rel not in records and not (folder in folders and BLOB.fullmatch(name)):
            fail(f"{rel} is not a file that a step of lane {lane} writes")
        files.append((rel, p.stat().st_size, p))
    if not files:
        fail("the results tree is empty")
    missing = sorted(records - {rel for rel, _, _ in files})
    if complete and missing:
        fail(f"no record file {', '.join(missing)}")
    check_blobs(files)
    return files


def blob_refs(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "blob" and isinstance(v, str):
                yield v
            else:
                yield from blob_refs(v)
    elif isinstance(node, list):
        for v in node:
            yield from blob_refs(v)


def check_blobs(files):
    """Every blob that a record names is in the record's own folder, named once, and its name begins with the record's case."""
    present = {rel for rel, _, _ in files if "/blobs/" in rel}
    seen = {}
    for rel, _, p in files:
        if rel in present:
            continue
        folder = rel.rsplit("/", 1)[0]
        with open(p, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if '"blob"' not in line:
                    continue
                where = f"{rel} line {n}"
                try:
                    rec = json.loads(line)
                except ValueError:
                    fail(f"{where} is not JSON")
                case = rec.get("case") if isinstance(rec, dict) else None
                if not isinstance(case, str) or not case:
                    fail(f"{where} names a blob and has no case")
                stem = BLOB_CASE_CHARS.sub("_", case) + "__"
                for name in blob_refs(rec):
                    path = f"{folder}/blobs/{name}"
                    if not name.startswith(stem):
                        fail(f"{where}: the blob {name} does not begin with its case")
                    if path in seen:
                        fail(f"{where}: the blob {name} is already named by {seen[path]}")
                    if path not in present:
                        fail(f"{where}: the blob {name} is not in the tree")
                    seen[path] = where


def pack(results, stage, manifest, lane):
    stage, manifest = pathlib.Path(stage), pathlib.Path(manifest)
    if stage.exists():
        fail(f"{stage} exists")
    files = tree_files(results, lane, complete=True)
    for rel, size, _ in files:
        if size > PART_BYTES:
            fail(f"{rel} is {size} bytes, more than one part holds")
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text("".join(f"{sha256_file(p)}\t{size}\t{rel}\n" for rel, size, p in files))
    parts = []                                                 # [bytes, [(path, file)]]: first fit, the largest file first
    for rel, size, p in sorted(files, key=lambda f: (-f[1], f[0])):
        part = next((x for x in parts if x[0] + size <= PART_BYTES), None)
        if part is None:
            part = [0, []]
            parts.append(part)
        part[0] += size
        part[1].append((rel, p))
    if len(parts) > MAX_PARTS:
        fail(f"{len(parts)} parts, more than {MAX_PARTS}")
    for k, (_, members) in enumerate(parts, 1):
        for rel, p in members:
            target = stage / f"part-{k}" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            os.link(p, target)
    return len(parts), sum(size for _, size, _ in files), len(files)


def orphan_steps(log):
    """The clean steps that left a MATLAB process behind, from gate/matlab_reaper.py's LOG (none if there is no LOG)."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "gate"))
    try:
        import matlab_reaper
    finally:
        sys.path.pop(0)
    return {shown(row[2]) for row in matlab_reaper.read_log(log) if row[0] == "after" and row[1] == "clean"}


def steps_tsv(lane, pairs, orphans=()):
    want = [step_name(x) for x in need_lane(lane)]
    got = {}
    for pair in pairs:
        step, eq, outcome = pair.partition("=")
        if not eq or step not in want or step in got or outcome not in OUTCOMES:
            fail(f"steps: {pair!r} is not a new STEP=OUTCOME of lane {lane}")
        got[step] = outcome
    if set(got) != set(want):
        fail(f"steps: missing {', '.join(s for s in want if s not in got)}")
    for step in orphans:
        if got.get(step) == "success":
            got[step] = "failure"
    return "g3-steps-v1\n" + "".join(f"{s}\t{got[s]}\t{int(got[s] == 'cancelled')}\n" for s in want)


def check_sizes(artifacts, run, attempt):
    parts, problems = {}, []
    for a in artifacts:
        m = WORDS_ARCHIVE.fullmatch(str(a.get("name", ""))) if isinstance(a, dict) else None
        if not m or str((a.get("workflow_run") or {}).get("id")) != run or m[3] != attempt:
            continue
        size = a.get("size_in_bytes")
        if type(size) is not int or size > MAX_ARCHIVE:
            problems.append(f"{a['name']} is {size} bytes, above the bound of {MAX_ARCHIVE}")
        parts.setdefault((m[1], int(m[2])), []).append(int(m[4]))
    for (os_, d), ks in sorted(parts.items()):
        if sorted(ks) != list(range(1, len(ks) + 1)):
            problems.append(f"{os_} draw {d}: the words archives {sorted(ks)} are not 1..k")
    return parts, problems


def main(argv):
    cmd, args = (argv[1], argv[2:]) if len(argv) > 1 else (None, [])
    if cmd == "plan" and len(args) == 4:
        print("\n".join(plan(*args)))
    elif cmd == "budget" and len(args) == 3:
        print(budget_text(args[0], args[1], checked_limits(*args)), end="")
    elif cmd == "kit-txt" and len(args) == 3:
        kit_txt(*args)
    elif cmd == "start" and len(args) == 2:
        start(*args)
    elif cmd == "stop" and len(args) == 3:
        stop(*args)
    elif cmd == "check-tree" and len(args) == 2:
        files = tree_files(*args)
        print(f"words.py: {len(files)} files, {sum(f[1] for f in files)} bytes, all of lane {args[1]}")
    elif cmd == "pack" and len(args) == 4:
        k, size, count = pack(*args)
        print(k)
        print(f"words.py: {count} files, {size} bytes, in {k} part(s)", file=sys.stderr)
    elif cmd == "steps" and len(args) >= 2:
        pairs, orphans = args[2:], ()
        if "--orphans" in pairs:
            i = pairs.index("--orphans")
            if i != len(pairs) - 2:
                fail("steps: --orphans LOG comes last")
            orphans, pairs = orphan_steps(pairs[i + 1]), pairs[:i]
        text = steps_tsv(args[1], pairs, orphans)
        pathlib.Path(args[0]).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(args[0]).write_text(text)
    elif cmd == "check-sizes" and len(args) == 3:
        artifacts = [json.loads(x) for x in pathlib.Path(args[0]).read_text().splitlines() if x.strip()]
        parts, problems = check_sizes(artifacts, args[1], args[2])
        print(f"words archives: {sum(len(v) for v in parts.values())} for {len(parts)} draw(s), bound {MAX_ARCHIVE} bytes")
        for p in problems:
            print(f"  FAIL {p}")
        return 1 if problems else 0
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
