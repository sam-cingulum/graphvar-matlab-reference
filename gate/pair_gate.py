"""Paired clean and probed runs of one gated battery: start records, the seal, the comparison and the verdict.

The graph harness's port of the CPM pair gate (sam-cingulum/cpm-matlab-reference-validation @ 8848110b,
Cingulum_Yale_MATLAB_Online/direct_cpm_cv_v1433_effective/pair_gate.py; Sam's CPM ruling of 30 Nov 2026), for
gate/README.md "Required for every firstblind" 1 and 2. A battery has one or more steps; each step runs in its own
MATLAB process, as the ungated workflow ran it. The clean run calls gate/session/graph_session_clean.m for each
step (the battery alone: no warm-up, MEX compile, probe or probe folder). The probed run then calls
gate/session/graph_session_probed.m for the same steps with the same battery calls (warm-up, the CPM
effective-MKL probe and wrapper-target proof before and after the battery, in the battery's own process). Both
runs write the battery's outputs to the same folder RUN, so the battery commands are the same text. The workflow
calls this script outside MATLAB, in this order:

    pair_gate.py begin-clean  PAIR RUN GATE_OUT OS DRAW WATCHED...   before the clean run's first session
    pair_gate.py begin-probed PAIR RUN GATE_OUT SEALED               after the clean run's last session
    pair_gate.py reopen       PAIR RUN SEALED                        after the probed run, always
    pair_gate.py finish       PAIR RUN GATE_OUT                      only if every earlier step of the job passed

  begin-clean   refuses if PAIR or RUN exists or a session probe folder exists. It makes RUN (empty), PAIR/clean
                and writes PAIR/clean_begin.json: the machine (boot id, uptime, lscpu without clock speeds, an
                approved CPU model), the job environment, the pinned MATLAB files' SHA-256 and the SHA-256 of every
                file under WATCHED (the kit, drivers, gate, ...).
  begin-probed  refuses unless the clean run left a complete record for at least one step, no step is
                incomplete, and no session probe folder exists. It writes PAIR/seal.tsv (each clean file's path,
                size, SHA-256, inode and times), moves RUN to SEALED/run and PAIR/clean to SEALED/clean, outside the
                checkout, with SEALED at mode 000, then makes RUN (empty) and PAIR/probed and writes
                PAIR/probed_begin.json. The probed run can't read the clean run's files.
  reopen        never refuses: it writes PAIR/seal.txt (SEALED only if SEALED still had mode 000) and moves the
                clean run back to PAIR/clean_run (its outputs) and PAIR/clean (its session records).
  finish        refuses unless all of this holds: the clean files are the sealed files; the two start records
                describe one job on one machine and nothing watched or pinned changed since; each session ran in
                its own MATLAB process, started inside its own run and in the same step order in both runs; every
                session's entry record shows the job's 1/1/COMPATIBLE start, one thread and the same argv census;
                each run's sessions report the pinned release and one MATLAB root; the clean sessions show no probe
                (none loaded, mapped, on the path or in tempdir) and the probed ones show both probes mapped; each
                probed session's probes pass the gate's own judge (gate/pins.py: CPM validator, effective profile,
                backend rule WRAPPER_TO_PROVIDER) with equal warm-up words, equal to gate/open's; and every file the
                clean run's battery wrote is a file of the probed run's battery with the same bytes, and the other
                way round. Then it writes PAIR/clean_receipt.json and, last of all, PAIR/side_effects.txt.

When the two runs' files differ, the refusal (and PAIR/pair_verdict.txt) lists EVERY differing file by name (up to DIFF_FILE_CAP, then
"and N more"), with both sizes; for a .jsonl also the line number, the record's case and the JSON key paths that differ (up to DIFF_RECORD_CAP
records per file and DIFF_PATH_CAP paths per record, then "and N more"); never a value. The first line keeps the form
"WORD_EFFECT_OBSERVED: <file> differs between the clean and the probed run" (or "files in one run only: [...]"), which is all the run
verdict reads; the lines after it are the diagnosis.

It prints and records only verdicts, names, sizes and digests, never a battery word. No part computes a result. It
fails closed (PAIR_REFUSED, exit 1); PAIR/pair_verdict.txt says why. side_effects.txt says nothing about other
steps' checks, so a verdict must never rely on it alone.
"""
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import stat
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("graph_gate_pins_for_pair", HERE / "pins.py")
pins_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pins_module)

PAIR_OK = "PAIR_MATCH NO_OBSERVED_WORD_EFFECT"
SIDE_EFFECTS = "NO_OBSERVED_WORD_EFFECT"
REFUSED = "PAIR_REFUSED"
APPROVED_CPU = re.compile(r"AMD EPYC (7763|9V45)( [A-Za-z0-9-]+)*")   # gate/cpu_guard.sh's rule
STEP = re.compile(r"[a-z][a-z0-9_]{0,31}")
PROBE_FOLDER = re.compile(r"graph_session_[a-z][a-z0-9_]{0,31}_effective_mkl_probe")
CENSUS_FLAGS = ["-singleCompThread", "-batch", "-r", "-nodesktop", "-nosplash", "-noAppIcon", "-nojvm", "-nodisplay",
                "-logfile", "-sd", "-useStartupFolderPref", "-softwareopengl"]
JOB_ENV = {"MKL_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_CBWR": "COMPATIBLE"}
PROBES = ("effective_warmup", "check_effective_mkl", "mkl_probe", "wrapper_target")
CLEAN_FILES = ("entry.tsv", "session.json", "receipt.tsv")
PROBED_FILES = CLEAN_FILES + ("warmup_before.bin", "warmup_after.bin", "mkl_before.tsv", "mkl_after.tsv",
                              "wrapper_before.tsv", "wrapper_after.tsv")
PAIR_FILES = ("clean_begin.json", "probed_begin.json", "seal.tsv", "seal.txt")
PAIR_DIRS = ("clean", "probed", "clean_run")
# Every variable that could change MATLAB, MKL or the loader, and the job's identity. None is a secret.
ENVIRONMENT = ("GITHUB_SHA", "GITHUB_REF", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "GITHUB_JOB", "GITHUB_REPOSITORY",
               "RUNNER_OS", "RUNNER_ARCH", "RUNNER_NAME", "ImageOS", "ImageVersion", "KIT", "MKL_NUM_THREADS",
               "OMP_NUM_THREADS", "MKL_CBWR", "MKL_VERBOSE", "MKL_DYNAMIC", "MKL_DOMAIN_NUM_THREADS",
               "MKL_DEBUG_CPU_TYPE", "MKL_ENABLE_INSTRUCTIONS", "OMP_DYNAMIC", "KMP_AFFINITY", "BLAS_VERSION",
               "LAPACK_VERSION", "LD_LIBRARY_PATH", "LD_PRELOAD", "MATLABPATH", "MATLAB_PREFDIR", "PATH", "HOME",
               "TMPDIR", "LANG", "LC_ALL")
OWN_FIELDS = ("role", "uptime")          # the only fields of the two start records that may differ
SESSION_KEYS = {"role", "step", "release", "blas", "lapack", "matlabroot", "maxNumCompThreads", "run_id",
                "run_attempt", "commit", "job"}
PROBED_SESSION_KEYS = SESSION_KEYS | {"provider", "dynamic"}
# MATLAB may report the BLAS/LAPACK text before or after it maps mkl.so, so they are records only (as in CPM).
RECORD_ONLY = {"blas", "lapack", "role"}


DIFF_FILE_CAP = 40       # differing files listed in a refusal
DIFF_RECORD_CAP = 10     # differing records listed per .jsonl file
DIFF_PATH_CAP = 12       # differing key paths listed per record
ONLY_CAP = 20            # file names listed per side for files in one run only
PATH_SCAN_CAP = 10000    # most key paths found in one record before counting stops


class GateError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise GateError(message)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def lf_lines(path):
    data = pathlib.Path(path).read_bytes().decode("utf-8")
    require(data.endswith("\n") and "\r" not in data, f"{pathlib.Path(path).name} is not LF lines ending in LF")
    return data[:-1].split("\n")


def uptime():
    return pathlib.Path("/proc/uptime").read_text().split()[0]


def lscpu():
    return subprocess.run(["lscpu"], capture_output=True, text=True, check=True).stdout


def stable_cpu(text):
    """lscpu's fields without clock speeds, which change by the second."""
    fields = {}
    for line in text.split("\n"):
        key, colon, value = line.partition(":")
        if colon and not key.strip().endswith("MHz"):
            fields.setdefault(key.strip(), []).append(value.strip())
    return fields


def model_of(cpu):
    models = cpu.get("Model name", [])
    require(len(models) == 1 and APPROVED_CPU.fullmatch(models[0]) is not None, f"CPU model is not approved: {models}")
    return models[0]


def matlab_root(gate_out):
    """The MATLAB root gate/open enforced (OUT/matlab_root.txt, under the pinned toolcache)."""
    return pathlib.Path(str(pins_module.matlab_root(pathlib.Path(gate_out), pins_module.read_pins())))


def tree(folder):
    """{relative path: path} of every regular file under FOLDER; anything else (a link, a device) refuses."""
    folder = pathlib.Path(folder)
    found = {}
    for path in sorted(folder.rglob("*")):
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        rel = path.relative_to(folder).as_posix()
        require(stat.S_ISREG(info.st_mode), f"{folder.name}/{rel} is not a regular file")
        found[rel] = path
    return found


def safe_name(text, limit=60):
    """A key or case name for a refusal: word characters and . : - [ ] only, at most LIMIT characters. Names only, never values."""
    return re.sub(r"[^\w.:\-\[\]]", "?", str(text))[:limit]


def differing_paths(clean, probed, prefix, found):
    """Append to FOUND (at most PATH_SCAN_CAP + 1 items) the key paths where the two parsed JSON values differ. No value is kept."""
    if len(found) > PATH_SCAN_CAP:
        return
    here = prefix or "(record)"
    if isinstance(clean, dict) and isinstance(probed, dict):
        for key in sorted(clean.keys() | probed.keys(), key=str):
            path = f"{prefix}.{safe_name(key)}" if prefix else safe_name(key)
            if key not in probed:
                found.append(f"{path} (clean run only)")
            elif key not in clean:
                found.append(f"{path} (probed run only)")
            else:
                differing_paths(clean[key], probed[key], path, found)
    elif isinstance(clean, list) and isinstance(probed, list):
        if len(clean) != len(probed):
            found.append(f"{here} (list lengths {len(clean)} and {len(probed)})")
        common = min(len(clean), len(probed))
        nested = [i for i in range(common) if isinstance(clean[i], (dict, list)) or isinstance(probed[i], (dict, list))]
        flat = [i for i in range(common) if i not in set(nested) and (clean[i] != probed[i] or type(clean[i]) is not type(probed[i]))]
        if flat:
            found.append(f"{here}: {len(flat)} of {common} elements differ, the first at index {flat[0]}")
        for i in nested:
            differing_paths(clean[i], probed[i], f"{prefix}[{i}]", found)
    elif clean != probed or type(clean) is not type(probed):
        found.append(here)


def describe_jsonl(clean_path, probed_path):
    """Lines (names only) saying which records of two .jsonl files differ: line number, the record's case and the key paths."""
    lines, differ, listed, total_lines = [], 0, 0, 0
    with open(clean_path, "rb") as a, open(probed_path, "rb") as b:
        longer = 0
        while True:
            x, y = a.readline(), b.readline()
            if not x and not y:
                break
            total_lines += 1
            if not x or not y:
                longer = 1 if x else 2
                differ += 1
                continue
            if x == y:
                continue
            differ += 1
            if listed >= DIFF_RECORD_CAP:
                continue
            listed += 1
            head, paths = f"line {total_lines}", []
            try:
                left, right = json.loads(x.decode("utf-8")), json.loads(y.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                lines.append(f"{head}: not valid JSON in one of the two runs")
                continue
            if isinstance(left, dict) and isinstance(left.get("case"), str):
                head += f" case {safe_name(left['case'], 80)}"
            differing_paths(left, right, "", paths)
            if not paths:
                lines.append(f"{head}: the same JSON in different bytes (spacing or key order)")
                continue
            shown = ", ".join(paths[:DIFF_PATH_CAP])
            more = len(paths) - DIFF_PATH_CAP
            if more > 0:
                shown += f", and {more}{'+' if len(paths) > PATH_SCAN_CAP else ''} more"
            lines.append(f"{head}: {shown}")
    if longer:
        lines.append(f"one run has more lines: the {'clean' if longer == 1 else 'probed'} run's file is longer")
    if differ > listed:
        lines.append(f"... and {differ - listed} more differing line(s)")
    return differ, total_lines, lines


def refusal_text(only, differing, compared, clean_files, probed_files):
    """The refusal for files that differ: a first line in the form the run verdict reads, then every differing file by name."""
    if only:
        first = f"WORD_EFFECT_OBSERVED: files in one run only: {only[:ONLY_CAP]}"
    else:
        first = f"WORD_EFFECT_OBSERVED: {differing[0]} differs between the clean and the probed run"
    out = [first, f"differing files: {len(differing)} of {compared} compared, {len(only)} in one run only (names, sizes and key paths; no value)"]
    for side, files, other in (("clean", clean_files, probed_files), ("probed", probed_files, clean_files)):
        names = sorted(set(files) - set(other))
        if names:
            out.append(f"only in the {side} run: {', '.join(names[:ONLY_CAP])}" + (f", and {len(names) - ONLY_CAP} more" if len(names) > ONLY_CAP else ""))
    for rel in differing[:DIFF_FILE_CAP]:
        sizes = f"clean {clean_files[rel].stat().st_size} bytes, probed {probed_files[rel].stat().st_size} bytes"
        if rel.endswith(".jsonl"):
            try:
                count, total, detail = describe_jsonl(clean_files[rel], probed_files[rel])
                out.append(f"  {rel}: {sizes}, {count} of {total} lines differ")
            except OSError as exc:
                out.append(f"  {rel}: {sizes}, lines not read ({type(exc).__name__})")
                continue
            out += [f"    {line}" for line in detail]
        else:
            out.append(f"  {rel}: {sizes}")
    if len(differing) > DIFF_FILE_CAP:
        out.append(f"  ... and {len(differing) - DIFF_FILE_CAP} more differing file(s)")
    return "\n".join(out)


def watched_hashes(watched):
    hashes = {}
    for item in watched:
        path = pathlib.Path(item)
        require(not path.is_symlink() and (path.is_file() or path.is_dir()), f"watched path {item} is missing")
        if path.is_file():
            hashes[item] = sha256(path)
        else:
            for rel, file in tree(path).items():
                if "__pycache__" not in rel.split("/"):
                    hashes[f"{item}/{rel}"] = sha256(file)
    return hashes


def probe_folders():
    """Session probe folders where MATLAB's tempdir can be: TMPDIR, or /tmp."""
    found = []
    for base in sorted({os.environ.get("TMPDIR") or "/tmp", "/tmp"}):
        base = pathlib.Path(base)
        if base.is_dir():
            found += [p for p in base.iterdir() if PROBE_FOLDER.fullmatch(p.name)]
    return found


def start_record(role, gate_out, job_os, draw, watched):
    cpu = stable_cpu(lscpu())
    model_of(cpu)
    root = matlab_root(gate_out)
    pinned = pins_module.read_pins()["files"]
    return {
        "role": role,
        "uptime": uptime(),
        "clock_ticks": os.sysconf("SC_CLK_TCK"),
        "boot_id": pathlib.Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        "job_os": job_os,
        "draw": draw,
        "environment": {key: os.environ.get(key) for key in ENVIRONMENT},
        "cpu": cpu,
        "matlab_root": str(root),
        "matlab_sha256": {rel: sha256(root / rel) for rel in sorted(pinned)},
        "watched": list(watched),
        "watched_sha256": watched_hashes(watched),
    }


def write_json(path, value):
    with pathlib.Path(path).open("x") as handle:
        handle.write(json.dumps(value, indent=1, sort_keys=True) + "\n")


def begin_clean(pair, run, gate_out, job_os, draw, *watched):
    require(job_os in ("ubuntu-22.04", "ubuntu-24.04") and re.fullmatch("[1-9][0-9]{0,2}", draw), "job OS or draw")
    require(watched, "nothing to watch")
    for path in (pair, run):
        require(not os.path.lexists(path), f"{path} already exists")
    require(not probe_folders(), f"a session probe folder exists before the clean run: {probe_folders()}")
    record = start_record("clean", gate_out, job_os, draw, watched)
    run.mkdir(parents=True)
    (pair / "clean").mkdir(parents=True)
    write_json(pair / "clean_begin.json", record)


def steps_of(records, files):
    """The steps a run recorded; each step folder must hold exactly FILES, each a non-empty regular file."""
    require(records.is_dir() and not records.is_symlink(), f"{records.name} is missing")
    steps = sorted(p.name for p in records.iterdir())
    require(steps and all(STEP.fullmatch(s) for s in steps), f"{records.name}: steps {steps}")
    for step in steps:
        folder = records / step
        require(folder.is_dir() and not folder.is_symlink(), f"{records.name}/{step} is not a folder")
        names = {p.name for p in folder.iterdir()}
        missing, extra = sorted(set(files) - names), sorted(names - set(files))
        require(not missing and not extra, f"{records.name}/{step}: missing {missing}, extra {extra}")
        for name in names:
            info = (folder / name).lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size > 0,
                    f"{records.name}/{step}/{name} is not a non-empty regular file of its own")
    return steps


def seal_lines(areas):
    lines = []
    for area, folder in areas:
        for rel, path in tree(folder).items():
            info = path.lstat()
            lines.append(f"{area}/{rel}\t{info.st_size}\t{sha256(path)}\t{info.st_ino}\t{info.st_mtime_ns}\t"
                         f"{info.st_ctime_ns}\n")
    return "".join(lines)


def begin_probed(pair, run, gate_out, sealed):
    clean_record = json.loads((pair / "clean_begin.json").read_text())
    require(clean_record.get("role") == "clean", "the clean run has not started")
    steps_of(pair / "clean", CLEAN_FILES)
    require(run.is_dir() and not run.is_symlink() and tree(run), "the clean run's battery wrote nothing")
    require(not os.path.lexists(pair / "probed") and not os.path.lexists(pair / "probed_begin.json"),
            "the probed run has already started")
    require(not probe_folders(), f"a session probe folder exists before the probed run: {probe_folders()}")
    require(not os.path.lexists(sealed), f"{sealed} already exists")
    record = start_record("probed", gate_out, clean_record["job_os"], clean_record["draw"], clean_record["watched"])
    with (pair / "seal.tsv").open("x") as handle:
        handle.write(seal_lines((("run", run), ("clean", pair / "clean"))))
    sealed.mkdir(parents=True)
    run.rename(sealed / "run")
    (pair / "clean").rename(sealed / "clean")
    sealed.chmod(0)
    run.mkdir()
    (pair / "probed").mkdir()
    write_json(pair / "probed_begin.json", record)


def reopen(pair, run, sealed):
    """Evidence first: it never refuses, and finish reads what it wrote."""
    if not sealed.is_dir():
        print("Nothing was sealed")
        return
    closed = stat.S_IMODE(sealed.lstat().st_mode) == 0
    sealed.chmod(0o700)
    for name, back in (("run", pair / "clean_run"), ("clean", pair / "clean")):
        if os.path.lexists(back):
            closed, back = False, pair / f"{back.name}_sealed"
        if os.path.lexists(sealed / name):
            (sealed / name).rename(back)
    (pair / "seal.txt").write_text("SEALED\n" if closed else "NOT_SEALED\n")


def read_entry(path, role, step):
    rows = [line.split("\t") for line in lf_lines(path)]
    fixed = ["entry", "role", "step", "cmdline", "argc", *["flag"] * len(CENSUS_FLAGS), "other",
             *["initial"] * 3, *["current"] * 3, "threads", "entry_end"]
    require([r[0] for r in rows] == fixed, "entry rows")
    require(rows[0] == ["entry", "v1"] and rows[1] == ["role", role] and rows[2] == ["step", step] and
            rows[3] == ["cmdline", "OK"] and rows[-1] == ["entry_end"], "entry identity")
    flags = rows[5:5 + len(CENSUS_FLAGS)]
    require([r[1] for r in flags] == CENSUS_FLAGS and all(len(r) == 3 for r in flags), "entry argv flags")
    numbers = [rows[4][1], rows[5 + len(CENSUS_FLAGS)][1], rows[-2][1], *[r[2] for r in flags]]
    require(all(len(r) == 2 for r in rows[3:5]) and all(re.fullmatch("0|[1-9][0-9]*", x) for x in numbers),
            "entry numbers")
    census = {r[1]: int(r[2]) for r in flags}
    census["argc"], census["other"] = int(rows[4][1]), int(rows[5 + len(CENSUS_FLAGS)][1])
    require(census["argc"] - 1 == sum(int(r[2]) for r in flags) + census["other"], "entry argv arithmetic")
    require((census["-batch"], census["-r"]) == (1, 0), "entry argv startup route")
    env = rows[6 + len(CENSUS_FLAGS):12 + len(CENSUS_FLAGS)]
    require([(r[0], r[1]) for r in env] == [(w, k) for w in ("initial", "current") for k in JOB_ENV] and
            all(len(r) == 3 and re.fullmatch("([0-9a-f]{2})*", r[2]) for r in env), "entry environment rows")
    values = {(r[0], r[1]): bytes.fromhex(r[2]).decode("latin-1") for r in env}
    for key, value in JOB_ENV.items():
        require(values["initial", key] == value, f"entry: initial {key} is not {value}")
        if key != "MKL_NUM_THREADS":    # record only: MATLAB clears it (Sam, 29 Nov 2026)
            require(values["current", key] == value, f"entry: current {key} is not {value}")
    require(rows[-2] == ["threads", "1"], "entry: maxNumCompThreads is not 1")
    return census


def read_receipt(path, role, release):
    rows = [line.split("\t") for line in lf_lines(path)]
    fixed = ["receipt", "role", "stat", "release", "cmdline", "argc", *["flag"] * len(CENSUS_FLAGS), "other",
             "probe_dirs", "probe_on_path", "gate_probe_dirs"]
    n = len(fixed)
    require([r[0] for r in rows[:n]] == fixed and rows[-1] == ["receipt_end"], "receipt rows")
    require(all(len(r) == (3 if r[0] == "flag" else 2) for r in rows[:n]), "receipt columns")
    body = rows[n:-1]
    require(all(len(r) == 2 and r[0] in ("loaded_m", "loaded_mex", "mapped_mex") for r in body), "receipt lists")
    value = {r[0]: r[1] for r in rows[:n] if r[0] != "flag"}
    require(value["receipt"] == "v1" and value["role"] == role, f"receipt role is {value['role']}, not {role}")
    require(value["release"] == release, f"receipt release {value['release']!r} is not the pinned {release!r}")
    require(value["cmdline"] == "OK", "receipt argv")
    flags = [r for r in rows[:n] if r[0] == "flag"]
    require([r[1] for r in flags] == CENSUS_FLAGS, "receipt argv flags")
    numbers = [value["argc"], value["other"], value["probe_dirs"], value["probe_on_path"], value["gate_probe_dirs"],
               *[r[2] for r in flags]]
    require(all(re.fullmatch("0|[1-9][0-9]*", x) for x in numbers), "receipt numbers")
    census = {r[1]: int(r[2]) for r in flags}
    census["argc"], census["other"] = int(value["argc"]), int(value["other"])
    match = re.fullmatch(r"([1-9][0-9]*) \(.*\) (.*)", value["stat"])
    after = match[2].split() if match else []
    require(len(after) > 19 and after[19].isdigit(), "receipt process stat")   # field 22 of /proc/<pid>/stat
    return {"process": (int(match[1]), int(after[19])), "census": census,
            "probe_dirs": int(value["probe_dirs"]), "probe_on_path": int(value["probe_on_path"]),
            "lists": {kind: [r[1] for r in body if r[0] == kind] for kind in ("loaded_m", "loaded_mex", "mapped_mex")}}


def probe_traces(lists):
    return sorted({n for n in lists["loaded_m"] + lists["loaded_mex"] if n in PROBES}
                  | {n for n in lists["mapped_mex"] if n.split(".")[0] in PROBES})


def read_session(path, role, step, keys):
    session = json.loads(pathlib.Path(path).read_text())
    require(isinstance(session, dict) and set(session) == keys, f"session.json keys {sorted(session)}")
    require(session["role"] == role and session["step"] == step, "session.json identity")
    require(session["maxNumCompThreads"] == 1, "session.json: maxNumCompThreads is not 1")
    return session


def judge_probes(folder, judged, gate_out, pins):
    """One probed session's probe records, judged as gate/close judges its two sessions (gate/pins.py judge()):
    the CPM validator with the pins-file pin, the effective profile, and backend rule WRAPPER_TO_PROVIDER with
    equal chains before and after the battery. The warm-up words must equal gate/open's."""
    warm = [(folder / f"warmup_{p}.bin").read_bytes() for p in ("before", "after")]
    opening = (gate_out / "warmup_before.bin").read_bytes()
    require(len(warm[0]) == pins_module.WARMUP_BYTES and warm[0] == warm[1] == opening,
            "warm-up words differ between the session and gate/open, or before and after the battery")
    judged.mkdir(parents=True)
    for name in ("mkl_before.tsv", "mkl_after.tsv", "wrapper_before.tsv", "wrapper_after.tsv"):
        (judged / name).write_bytes((folder / name).read_bytes())
    (judged / "matlab_root.txt").write_bytes((gate_out / "matlab_root.txt").read_bytes())
    try:
        text, _ = pins_module.judge(judged, (("mkl_before.tsv", "wrapper_before.tsv"),
                                             ("mkl_after.tsv", "wrapper_after.tsv")), pins)
    except (ValueError, KeyError) as exc:
        raise GateError(f"probe judge: {exc}") from None
    return text


def check_order(begins, clean, probed):
    """Every session started inside its own run, one after another, in the same step order in both runs."""
    for label, sessions, low, high in (("clean", clean, begins[0], begins[1]), ("probed", probed, begins[1], None)):
        starts = [r["process"][1] for _, r in sessions]
        require(all(low <= s and (high is None or s <= high) for s in starts),
                f"a {label} MATLAB process did not start inside its own run")
        require(starts == sorted(set(starts)), f"the {label} sessions did not start one after another")
    require([s for s, _ in clean] == [s for s, _ in probed], "the two runs did not run their steps in the same order")
    processes = [r["process"] for _, r in clean + probed]
    require(len(set(processes)) == len(processes), "two sessions share one MATLAB process")


def finish(pair, run, gate_out):
    for name in ("side_effects.txt", "clean_receipt.json"):
        (pair / name).unlink(missing_ok=True)
    pins = pins_module.read_pins()
    release = pins["version"]
    names = {p.name for p in pair.iterdir()} - {"pair_verdict.txt", "judged"}
    require(names == set(PAIR_FILES) | set(PAIR_DIRS), f"pair folder holds {sorted(names)}")
    require((pair / "seal.txt").read_bytes() == b"SEALED\n", "the clean run's seal was opened during the probed run")
    require(seal_lines((("run", pair / "clean_run"), ("clean", pair / "clean"))) == (pair / "seal.tsv").read_text(),
            "the clean files are not the sealed clean run's files")
    records = [json.loads((pair / f"{role}_begin.json").read_text()) for role in ("clean", "probed")]
    require((records[0]["role"], records[1]["role"]) == ("clean", "probed"), "the start records' roles")
    differ = sorted(k for k in records[0].keys() | records[1].keys()
                    if k not in OWN_FIELDS and records[0].get(k) != records[1].get(k))
    require(not differ, f"the two runs' start records differ: {', '.join(differ)}")
    model = model_of(records[0]["cpu"])
    require(watched_hashes(records[0]["watched"]) == records[0]["watched_sha256"], "a watched file changed during the runs")
    root = matlab_root(gate_out)
    require(str(root) == records[0]["matlab_root"] and
            {rel: sha256(root / rel) for rel in sorted(pins["files"])} == records[0]["matlab_sha256"],
            "the MATLAB root or a pinned MATLAB file changed during the runs")
    steps = steps_of(pair / "clean", CLEAN_FILES)
    require(steps_of(pair / "probed", PROBED_FILES) == steps, "the two runs ran different steps")
    sessions = {}
    for role, keys in (("clean", SESSION_KEYS), ("probed", PROBED_SESSION_KEYS)):
        for step in steps:
            folder = pair / role / step
            census = read_entry(folder / "entry.tsv", role, step)
            receipt = read_receipt(folder / "receipt.tsv", role, release)
            require(receipt["census"] == census, f"{role}/{step}: argv differs between entry and receipt")
            session = read_session(folder / "session.json", role, step, keys)
            require(session["release"] == release and session["matlabroot"] == str(root),
                    f"{role}/{step}: not the pinned release or not the gated MATLAB root")
            sessions[role, step] = (census, receipt, session)
    censuses = {json.dumps(c, sort_keys=True) for c, _, _ in sessions.values()}
    require(len(censuses) == 1, "argv census differs between sessions")
    hz = records[0]["clock_ticks"]
    begins = [int(float(record["uptime"]) * hz) for record in records]
    order = {role: sorted(((step, sessions[role, step][1]) for step in steps), key=lambda x: x[1]["process"][1])
             for role in ("clean", "probed")}
    check_order(begins, order["clean"], order["probed"])
    probed_sessions = [sessions["probed", step][2] for step in steps]
    for key in ("provider", "dynamic"):
        require(len({s[key] for s in probed_sessions}) == 1, f"probed sessions differ in {key}")
    for step in steps:
        _, receipt, session = sessions["clean", step]
        require(not probe_traces(receipt["lists"]), f"clean/{step}: probe trace {probe_traces(receipt['lists'])}")
        require((receipt["probe_dirs"], receipt["probe_on_path"]) == (0, 0), f"clean/{step}: a probe folder")
        _, receipt, session = sessions["probed", step]
        mapped = {n.split(".")[0] for n in receipt["lists"]["mapped_mex"]}
        require({"mkl_probe", "wrapper_target"} <= mapped and receipt["probe_on_path"] == 1 and
                receipt["probe_dirs"] >= 1, f"probed/{step}: the probes were not in the battery's process")
        for key in SESSION_KEYS - RECORD_ONLY:
            require(session[key] == sessions["clean", step][2][key], f"{step}: sessions differ in {key}")
    judged = {}
    for step in steps:
        judged[step] = judge_probes(pair / "probed" / step, pair / "judged" / step, gate_out, pins)
        (pair / "judged" / step / "session_gate.txt").write_text("GRAPH_SESSION_PASS\n" + judged[step])
    clean_files, probed_files = tree(pair / "clean_run"), tree(run)
    require(clean_files, "the clean run's battery wrote nothing")
    only = sorted(set(clean_files) ^ set(probed_files))
    common = sorted(set(clean_files) & set(probed_files))
    for rel in common:
        for path in (clean_files[rel], probed_files[rel]):
            require(path.lstat().st_nlink == 1, f"{rel} shares its data with another file")
    differing = [rel for rel in common if clean_files[rel].stat().st_size != probed_files[rel].stat().st_size or
                 sha256(clean_files[rel]) != sha256(probed_files[rel])]
    if only or differing:
        raise GateError(refusal_text(only, differing, len(common), clean_files, probed_files))
    write_json(pair / "clean_receipt.json", {
        "effective_mkl_settings": "NOT_PROVEN_BY_THE_CLEAN_RUN", "release": release, "cpu_model": model,
        "steps": [s for s, _ in order["clean"]], "argv_census": json.loads(censuses.pop()),
        "processes": {f"{role}/{step}": sessions[role, step][1]["process"] for role, step in sorted(sessions)},
        "initial_environment": JOB_ENV, "matlab_root": str(root), "matlab_sha256": records[0]["matlab_sha256"],
        "watched_sha256": records[0]["watched_sha256"],
        "results_sha256": {rel: sha256(path) for rel, path in clean_files.items()}})
    # The last act: only a job whose every check above passed, in a step that runs only if every earlier step did.
    (pair / "side_effects.txt").write_text(SIDE_EFFECTS + "\n")
    return f"{PAIR_OK}\nsteps\t{' '.join(s for s, _ in order['clean'])}\nfiles\t{len(clean_files)}\n"


COMMANDS = {"begin-clean": (begin_clean, 6), "begin-probed": (begin_probed, 4), "reopen": (reopen, 3),
            "finish": (finish, 3)}
PATHS = {"begin-clean": (0, 1, 2), "begin-probed": (0, 1, 2, 3), "reopen": (0, 1, 2), "finish": (0, 1, 2)}


def main(argv):
    command, count = COMMANDS.get(argv[1] if len(argv) > 1 else "", (None, 0))
    variadic = argv[1:2] == ["begin-clean"]
    require(command is not None and (len(argv) >= 2 + count if variadic else len(argv) == 2 + count),
            "usage: pair_gate.py " + "|".join(COMMANDS) + " ...")
    args = list(argv[2:])
    for index in PATHS[argv[1]]:
        args[index] = pathlib.Path(args[index])
    if argv[1] != "finish":
        command(*args)
        print(f"{argv[1]} done")
        return
    verdict = args[0] / "pair_verdict.txt"
    verdict.write_text(f"{REFUSED}: not judged\n")
    try:
        text = finish(*args)
    except Exception as exc:
        verdict.write_text(f"{REFUSED}: {type(exc).__name__}: {exc}\n")
        raise
    verdict.write_text(text)
    print(text, end="")


if __name__ == "__main__":
    try:
        main(sys.argv)
    except (GateError, OSError, ValueError, IndexError, KeyError, TypeError, AttributeError, json.JSONDecodeError,
            subprocess.SubprocessError) as exc:
        print(f"{REFUSED}: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
