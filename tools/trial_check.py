#!/usr/bin/env python3
"""Trial lane checks (.github/workflows/trial-*.yml). Python 3 stdlib; python3 -I.

usage:
  trial_check.py RESULTS_DIR TRIAL_EXPECT.json [--group G]
      Hold one trial job's records against the kit's TRIAL_EXPECT.json (written by tools/gen_<battery>_trial.py). Exit 0 only if
        - every part of the group (all parts without --group) has its p208_<part>.jsonl, every line a JSON record with a string `case`,
        - every expected case has exactly one record (a case marked optional_if_error_of may be absent when that other case carries an
          error), and no case appears that is not expected in that part,
        - each record's `part` field is the expected kind,
        - no record carries an `error` unless the case allows it (error_ok),
        - every job record has a non-empty `outputs`, and so has any other record whose case requires it and carries no error,
        - every blob file a record names (a `blob` field anywhere in it) starts with that record's case id (the driver's name rule:
          <case>__...bin, every character outside A-Za-z0-9_- of the case id written as _), is in RESULTS_DIR/blobs, and is named by no other
          record; every file in RESULTS_DIR/blobs is named by some record; a case marked `blobs` in TRIAL_EXPECT names at least one.
      Prints TRIAL_CHECK_PASS or TRIAL_CHECK_FAIL first, then a per-part table, then every reason. Exit 1 on failure, 2 on bad usage.
  trial_check.py overlap TRIAL_KIT_DIR REAL_KIT_DIR [REAL_KIT_DIR ...]
      The rule for every trial kit: no input of any kind is shared with a registered run's kit. Reads every kit file pair (X.json with X.bin
      beside it, the format of tools/gen_p208.py) in each folder and lists what the trial kit shares with the real ones: matrices, set names,
      case ids (jobs, cmp, rs), cmp pairs, partitions, rs (c, seed) pairs, seeds and the job seed J. Prints KIT_OVERLAP_NONE or
      KIT_OVERLAP_FOUND first and a table. Exit 0 only when nothing is shared.
  trial_check.py fetch-list ARTIFACTS.jsonl RUN ATTEMPT
      print "ID NAME" for each trial draw record (trial-draw-<os>-<draw>-<group>-a<attempt>) of this attempt in the provider's artifact
      listing (one JSON object a line, as `gh api .../artifacts --jq '.artifacts[] | tojson'` writes it), for the workflow to fetch by id
  trial_check.py verdict JOBS.jsonl ARTIFACTS.jsonl ZIPS RUN ATTEMPT SHA BATTERY_RESULT TRIAL_EXPECT.json
      The trial's verdict from this attempt's jobs and draw records. Exit 0 only on TRIAL_VERDICT_PASS. Writes the summary to
      $GITHUB_STEP_SUMMARY. Each battery draw (job `battery (<os>, <draw>, <group>)`) uploads a record `trial-draw-<os>-<draw>-<group>-a<attempt>`
      holding cpu.txt, refused.txt (a refused CPU), gate/gate_open.txt, gate/gate_close.txt, trial_check.txt and outputs_sha256.txt. Nothing in
      an archive is trusted until its bytes have the SHA-256 digest the provider lists for it and it belongs to this run and commit
      (gate/run_verdict.py read_archive, the same reader the G1 verdict uses). PASS only if
        - every group in TRIAL_EXPECT has at least one approved-CPU draw,
        - every approved draw's job ended success (so every MATLAB step passed), its gate closed with GRAPH_GATE_PASS and its
          trial_check.txt starts with TRIAL_CHECK_PASS,
        - the approved draws of one group have identical outputs_sha256.txt (a run-dependent field, such as a clock reading, in a record
          shows here),
        - a refused draw ended success, no draw has both a refusal and an approval, every draw has a record, the matrix ended success.
"""
import collections
import importlib.util
import json
import os
import pathlib
import re
import sys

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
DRAW_RECORD = re.compile(r"trial-draw-(ubuntu-[0-9]{2}\.[0-9]{2})-([1-9][0-9]{0,2})-([a-z])-a([1-9][0-9]*)")
JOB = re.compile(r"battery \((ubuntu-[0-9]{2}\.[0-9]{2}), ([1-9][0-9]{0,2}), ([a-z])\)")
HEX = re.compile(r"[0-9a-f]{64}")
RECORD_MEMBERS = ("cpu.txt", "refused.txt", "gate/gate_open.txt", "gate/gate_close.txt", "trial_check.txt", "outputs_sha256.txt")


# ------------------------------------------------------------------------------------------------ the records of one job
def read_part(path):
    """(records by case, problems): the records of one p208_<part>.jsonl"""
    records, problems = {}, []
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, [f"{pathlib.Path(path).name} is missing"]
    except (OSError, UnicodeDecodeError) as exc:
        return None, [f"{pathlib.Path(path).name} is unreadable: {exc}"]
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError as exc:
            problems.append(f"{pathlib.Path(path).name} line {number}: not JSON ({exc})")
            continue
        if not isinstance(r, dict) or not isinstance(r.get("case"), str):
            problems.append(f"{pathlib.Path(path).name} line {number}: not a record with a string `case`")
            continue
        if r["case"] in records:
            problems.append(f"{r['case']}: two records")
            continue
        records[r["case"]] = r
    return records, problems


def has_error(r):
    e = r.get("error")
    return e is not None and e != {} and e != []


def error_text(r):
    e = r.get("error")
    if isinstance(e, dict):
        ident, msg = str(e.get("identifier", "")), str(e.get("message", ""))
        return (ident + ": " + msg)[:200]
    return str(e)[:200]


def blob_names(node, found):
    """every `blob` string anywhere in a record (the driver writes {"size": ..., "blob": "<name>"} for an array of more than 4,096 words)"""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "blob" and isinstance(value, str):
                found.append(value)
            else:
                blob_names(value, found)
    elif isinstance(node, list):
        for value in node:
            blob_names(value, found)
    return found


def blob_prefix(case):
    """the start of every blob file of a case: the case id with each character outside A-Za-z0-9_- as _, then __ (drivers/ref_p208.m)"""
    return re.sub(r"[^A-Za-z0-9_-]", "_", case) + "__"


def check_blobs(results, named, problems):
    """named: {blob file: case that names it}; every file in RESULTS/blobs is named, every named file is there"""
    folder = pathlib.Path(results) / "blobs"
    have = {p.name for p in folder.iterdir()} if folder.is_dir() else set()
    for name in sorted(have - set(named)):
        problems.append(f"blobs/{name}: no record names this blob file")
    for name in sorted(set(named) - have):
        problems.append(f"{named[name]}: names blob {name}, which is not in blobs/")


def check(results, expect, group=None):
    """(problems, rows): problems is a list of reasons, rows is (part, expected, found, allowed errors, problems) per part"""
    problems, rows = [], []
    named = {}                                  # blob file -> the case that names it
    parts = expect["groups"][group] if group else list(expect["parts"])
    for part in parts:
        want = expect["parts"][part]
        records, bad = read_part(pathlib.Path(results) / f"p208_{part}.jsonl")
        mine = [f"{part}: {b}" for b in bad]
        found = allowed = 0
        if records is not None:
            for case, spec in want.items():
                r = records.get(case)
                if r is None:
                    dep = spec.get("optional_if_error_of")
                    if dep and dep in records and has_error(records[dep]):
                        continue                       # the test after a stopped job or threshold is not run
                    mine.append(f"{part}: {case}: no record")
                    continue
                found += 1
                if r.get("part") != spec["kind"]:
                    mine.append(f"{part}: {case}: record part is {r.get('part')!r}, expected {spec['kind']!r}")
                outputs = r.get("outputs")
                if has_error(r):
                    if spec["error_ok"]:
                        allowed += 1
                    else:
                        mine.append(f"{part}: {case}: error {error_text(r)}")
                if spec["kind"] == "job" or (spec["outputs"] and not has_error(r)):
                    if not isinstance(outputs, dict) or not outputs:
                        mine.append(f"{part}: {case}: `outputs` is empty")
            for case, r in records.items():
                if case not in want:
                    mine.append(f"{part}: {case}: not expected in this part")
                names = blob_names(r, [])
                for name in names:
                    if not name.startswith(blob_prefix(case)):
                        mine.append(f"{part}: {case}: blob {name} does not start with {blob_prefix(case)}")
                    if named.get(name, case) != case:
                        mine.append(f"{part}: {case}: blob {name} is also named by {named[name]}")
                    named.setdefault(name, case)
                spec = want.get(case)
                if spec and spec.get("blobs") and not has_error(r) and not names:
                    mine.append(f"{part}: {case}: names no blob file, but its arrays have more than 4,096 words")
        rows.append((part, len(want), found, allowed, len(mine)))
        problems += mine
    check_blobs(results, named, problems)
    return problems, rows


def render_check(group, problems, rows):
    head = "TRIAL_CHECK_PASS" if not problems else "TRIAL_CHECK_FAIL"
    out = [f"{head} group={group or 'all'}", "",
           f"{'part':<6} {'expected':>8} {'found':>6} {'errors ok':>9} {'problems':>8}"]
    for part, want, found, allowed, bad in rows:
        out.append(f"{part:<6} {want:>8} {found:>6} {allowed:>9} {bad:>8}")
    if problems:
        out += ["", f"{len(problems)} problem(s):"] + [f"- {p}" for p in problems[:200]]
        if len(problems) > 200:
            out.append(f"- ... {len(problems) - 200} more")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------------------ the kit rule: nothing shared with a real kit
OVERLAP_KINDS = ("matrices", "set names", "job ids", "cmp ids", "rs ids", "cmp pairs", "partitions", "rs (c, seed)", "seeds", "job seed J")


def kit_inputs(folder):
    """{kind: set} of every input of the kits in a folder (each X.json with an X.bin beside it, as written by tools/gen_p208*.py)"""
    out = {kind: set() for kind in OVERLAP_KINDS}
    found = 0
    for path in sorted(pathlib.Path(folder).glob("*.json")):
        binary = path.with_suffix(".bin")
        if not binary.is_file():
            continue
        q = json.loads(path.read_text())
        raw = binary.read_bytes()
        found += 1
        out["job seed J"].add(q["J"])
        for name, s in q["sets"].items():
            out["set names"].add(name)
            n = s["n"]
            for sub in s["subjects"]:
                for w in range(max(sub["nwin"], 1)):
                    if n > 0:                                  # the empty matrix is the same everywhere
                        off = (sub["off"] + w * n * n) * 8
                        out["matrices"].add((n, raw[off:off + 8 * n * n]))
        out["job ids"].update(j["id"] for j in q["jobs"])
        for c in q["cmp"]:
            out["cmp ids"].add(c["id"])
            out["cmp pairs"].add((tuple(c["a"]), tuple(c["b"])))
            out["partitions"].update(tuple(v) for v in (c["a"], c["b"]) if len(v) > 0)
        for c in q["rs"]:
            out["rs ids"].add(c["id"])
            out["rs (c, seed)"].add((c["c"], c["seed"]))
            out["seeds"].add(c["seed"])
    if not found:
        raise ValueError(f"{folder}: no kit file pair (X.json with X.bin) found")
    return out


def overlap(trial_dir, real_dirs):
    """(shared, table text): shared is {kind: [what both kits have]} for the kinds with something in common"""
    mine = kit_inputs(trial_dir)
    real = {kind: set() for kind in OVERLAP_KINDS}
    for folder in real_dirs:
        for kind, values in kit_inputs(folder).items():
            real[kind] |= values
    shared = {kind: sorted(mine[kind] & real[kind], key=repr) for kind in OVERLAP_KINDS if mine[kind] & real[kind]}
    lines = [f"{'input':<14} {'trial':>6} {'real':>6} {'shared':>6}"]
    for kind in OVERLAP_KINDS:
        lines.append(f"{kind:<14} {len(mine[kind]):>6} {len(real[kind]):>6} {len(mine[kind] & real[kind]):>6}")
    for kind, values in shared.items():
        shown = [v if kind != "matrices" else f"n={v[0]}" for v in values[:5]]
        lines.append(f"shared {kind}: " + ", ".join(map(str, shown)) + (f" ... ({len(values)})" if len(values) > 5 else ""))
    return shared, "\n".join(lines) + "\n"


# ------------------------------------------------------------------------------------------------ the verdict of a run
def run_verdict_module():
    spec = importlib.util.spec_from_file_location("graph_gate_run_verdict_for_trial", HERE.parent / "gate" / "run_verdict.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def jsonl(path):
    return [json.loads(line) for line in pathlib.Path(path).read_text().splitlines() if line.strip()]


def this_attempt(rv, artifacts, run, attempt, sha):
    """{name: (id, digest)} of this attempt's trial draw records; a trial-draw name of another shape is a problem"""
    found = {}
    for artifact in artifacts:
        rv.require(isinstance(artifact, dict) and isinstance(artifact.get("name"), str), "provider artifact identity")
        name = artifact["name"]
        if not name.startswith("trial-draw-"):
            continue
        match = DRAW_RECORD.fullmatch(name)
        rv.require(match is not None, f"unexpected trial draw artifact name {name[:80]!r}")
        if match[4] != attempt:
            continue                                   # another attempt's record, never read
        digest, run_info = artifact.get("digest"), artifact.get("workflow_run")
        rv.require(type(artifact.get("id")) is int and artifact["id"] > 0, f"{name}: provider artifact id")
        rv.require(artifact.get("expired") is False and isinstance(digest, str) and digest.startswith("sha256:")
                   and HEX.fullmatch(digest[7:]) is not None, f"{name}: provider digest")
        rv.require(isinstance(run_info, dict) and run_info.get("id") == int(run) and run_info.get("head_sha") == sha,
                   f"{name}: not an artifact of this run and commit")
        rv.require(name not in found, f"{name}: listed twice")
        found[name] = (artifact["id"], digest[7:])
    return found


def differing_files(a, b):
    """names of the files whose hash line differs between two outputs_sha256.txt"""
    def table(data):
        t = {}
        for line in data.decode("utf-8", errors="replace").splitlines():
            parts = line.split(None, 1)
            if len(parts) == 2:
                t[parts[1].strip()] = parts[0]
        return t
    ta, tb = table(a), table(b)
    return sorted(k for k in set(ta) | set(tb) if ta.get(k) != tb.get(k))


def judge(jobs_file, artifacts_file, zips, run, attempt, sha, battery_result, expect):
    rv = run_verdict_module()
    problems = []
    groups = sorted(expect["groups"])
    draws = {}
    for job in jsonl(jobs_file):
        match = JOB.fullmatch(job.get("name") or "")
        if not match:
            continue
        key = (match[1], int(match[2]), match[3])
        if key in draws:
            problems.append(f"two jobs for {key}")
        draws[key] = job.get("conclusion")
    if not draws:
        problems.append("no battery draws in this attempt")
    for key in sorted(draws):
        if key[2] not in groups:
            problems.append(f"{key[0]} draw {key[1]}: group {key[2]} is not in TRIAL_EXPECT")
    if battery_result != "success":
        problems.append(f"the battery draws ended '{battery_result}', not success")

    allowed = set(RECORD_MEMBERS)
    records = {}
    try:
        listed = this_attempt(rv, jsonl(artifacts_file), run, attempt, sha)
    except rv.VerdictError as exc:
        problems.append(str(exc))
        listed = {}
    known = {f"trial-draw-{o}-{d}-{g}-a{attempt}" for o, d, g in draws}
    for name in sorted(set(listed) - known):
        problems.append(f"draw record {name} matches no draw of this attempt")
    for name in sorted(set(listed) & known):
        try:
            records[name] = rv.read_archive(pathlib.Path(zips) / f"{name}.zip", listed[name][1], allowed)
        except (rv.VerdictError, OSError) as exc:
            problems.append(str(exc))
            records[name] = None
    extra = sorted(p.name for p in pathlib.Path(zips).iterdir()) if pathlib.Path(zips).is_dir() else []
    for name in extra:
        if name.removesuffix(".zip") not in listed:
            problems.append(f"fetched archive {name} is not a listed trial draw record of this attempt")

    rows = []
    approved_by_group = collections.defaultdict(list)       # group -> [(label, outputs bytes)] of approved draws that passed
    approved_n = collections.Counter()
    for o, d, g in sorted(draws, key=lambda k: (k[2], k[0], k[1])):
        label, conclusion = f"{o} draw {d} group {g}", draws[(o, d, g)]
        record = records.get(f"trial-draw-{o}-{d}-{g}-a{attempt}")
        if record is None:
            problems.append(f"{label}: no readable draw record (job ended '{conclusion}')")
            rows.append((g, o, d, "unknown", "NO RECORD", conclusion))
            continue
        refusal = rv.first_line(record.get("refused.txt"))
        cpu = None
        for line in record.get("cpu.txt", b"").decode("utf-8", errors="replace").splitlines():
            if line.startswith("CPU approved: "):
                cpu = line[len("CPU approved: "):].strip()
        refused = refusal is not None and refusal.startswith("REFUSED\t")
        gate_close = rv.first_line(record.get("gate/gate_close.txt"))
        check_line = rv.first_line(record.get("trial_check.txt"))
        evidence = gate_close is not None or check_line is not None or record.get("outputs_sha256.txt") is not None
        if refused and not cpu and not evidence:
            fields = refusal.split("\t")
            why = fields[2] if len(fields) > 2 else "?"
            cpu, state = (why[len("CPU rejected: "):] if why.startswith("CPU rejected: ") else why), "refused"
            if conclusion != "success":
                problems.append(f"{label}: refused draw ended '{conclusion}', not success")
        elif refused:
            state = "INCONSISTENT"
            problems.append(f"{label}: carries both a CPU refusal and an approval or verdict record")
        elif not cpu:
            state = "NO RECORD"
            problems.append(f"{label}: neither a refusal record nor an approved CPU (job ended '{conclusion}')")
        else:
            approved_n[g] += 1
            failed = []
            if conclusion != "success":
                failed.append(f"the job ended '{conclusion}', not success (a MATLAB step or the check failed)")
            if gate_close != "GRAPH_GATE_PASS":
                failed.append(f"gate/gate_close.txt is {gate_close or 'missing'!r}, not 'GRAPH_GATE_PASS'")
            if check_line is None or not check_line.startswith("TRIAL_CHECK_PASS"):
                failed.append(f"trial_check.txt is {check_line or 'missing'!r}, not TRIAL_CHECK_PASS")
            outputs = record.get("outputs_sha256.txt")
            if not outputs or b"p208_" not in outputs:
                failed.append("outputs_sha256.txt is missing or lists no record file")
            state = "pass" if not failed else "FAILED"
            for why in failed:
                problems.append(f"{label}: approved CPU but {why}")
            if not failed:
                approved_by_group[g].append((label, outputs))
        rows.append((g, o, d, cpu or "unknown", state, conclusion))

    same = {}
    for g in groups:
        if approved_n[g] == 0:
            problems.append(f"group {g}: no draw landed on an approved CPU, so the group was not checked")
        mine = approved_by_group[g]
        same[g] = "-" if not mine else "yes"
        for label, outputs in mine[1:]:
            if outputs != mine[0][1]:
                same[g] = "NO"
                problems.append(f"group {g}: outputs_sha256.txt of {label} differs from {mine[0][0]} in "
                                + ", ".join(differing_files(mine[0][1], outputs)[:8]))
                break
    out = [f"## P2-08 trial verdict", "",
           f"**{'PASS' if not problems else 'FAIL'}**: {sum(approved_n.values())} approved-CPU draw(s), "
           f"{sum(r[4] == 'refused' for r in rows)} refused, {len(rows)} draw(s) in attempt {attempt}.", "",
           "### Groups", "", "| Group | Parts | Approved | Passed | Identical outputs |", "|---|---|---|---|---|"]
    for g in groups:
        passed = len(approved_by_group[g])
        out.append(f"| {g} | {' '.join(expect['groups'][g])} | {approved_n[g]} | {passed} | {same[g]} |")
    out += ["", "### Draws", "", "| Group | OS | Draw | CPU | Result | Job |", "|---|---|---|---|---|---|"]
    out += [f"| {g} | {o} | {d} | {cpu} | {state} | {conclusion} |" for g, o, d, cpu, state, conclusion in rows]
    if problems:
        out += ["", "### Why it failed", ""] + [f"- {p}" for p in problems]
    return problems, "\n".join(out) + "\n"


def main(argv):
    if argv[:1] == ["fetch-list"] and len(argv) == 4:
        _, artifacts_file, run, attempt = argv
        for artifact in jsonl(artifacts_file):
            name = artifact.get("name") if isinstance(artifact, dict) else None
            match = DRAW_RECORD.fullmatch(name) if isinstance(name, str) else None
            if match and match[4] == attempt and type(artifact.get("id")) is int and artifact["id"] > 0 \
                    and isinstance(artifact.get("workflow_run"), dict) and artifact["workflow_run"].get("id") == int(run):
                print(artifact["id"], name)
        return 0
    if argv[:1] == ["overlap"] and len(argv) >= 3:
        shared, text = overlap(argv[1], argv[2:])
        print("KIT_OVERLAP_FOUND" if shared else "KIT_OVERLAP_NONE")
        sys.stdout.write(text)
        return 1 if shared else 0
    if argv[:1] == ["verdict"] and len(argv) == 9:
        _, jobs_file, artifacts_file, zips, run, attempt, sha, result, expect_file = argv
        if not (re.fullmatch("[1-9][0-9]*", run) and re.fullmatch("[1-9][0-9]*", attempt) and re.fullmatch("[0-9a-f]{40}", sha)):
            print("TRIAL_VERDICT_FAIL: run, attempt or sha malformed")
            return 1
        expect = json.loads(pathlib.Path(expect_file).read_text())
        problems, text = judge(jobs_file, artifacts_file, zips, run, attempt, sha, result, expect)
        print(text)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a") as fh:
                fh.write(text)
        for p in problems:
            print(f"::error title=P2-08 trial verdict::{p}")
        print("TRIAL_VERDICT_PASS" if not problems else "TRIAL_VERDICT_FAIL")
        return 1 if problems else 0
    args = argv[:]
    group = None
    if len(args) == 4 and args[2] == "--group":
        group = args[3]
        args = args[:2]
    if len(args) == 2 and args[0] not in ("fetch-list", "verdict", "overlap"):
        results, expect_file = args
        try:
            expect = json.loads(pathlib.Path(expect_file).read_text())
            if group is not None and group not in expect["groups"]:
                raise KeyError(f"group {group!r} is not in {expect_file}")
        except (OSError, ValueError, KeyError) as exc:
            print(f"TRIAL_CHECK_FAIL: {type(exc).__name__}: {exc}")
            return 1
        problems, rows = check(results, expect, group)
        text = render_check(group, problems, rows)
        sys.stdout.write(text)
        return 1 if problems else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as exc:     # a check or verdict that cannot be formed is a failure, never a pass
        kind = {"verdict": "VERDICT", "overlap": "OVERLAP"}.get(sys.argv[1] if sys.argv[1:] else "", "CHECK")
        print(f"TRIAL_{kind}_FAIL: {type(exc).__name__}: {exc}")
        sys.exit(1)
