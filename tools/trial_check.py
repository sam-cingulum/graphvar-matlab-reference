#!/usr/bin/env python3
"""Trial lane checks (.github/workflows/trial-*.yml). Python 3 stdlib; python3 -I.

usage:
  trial_check.py RESULTS_DIR TRIAL_EXPECT.json [--group G]
      Hold one trial job's records against the kit's TRIAL_EXPECT.json (written by tools/gen_<battery>_trial.py). Exit 0 only if
        - every part of the group (all parts without --group) has its p208_<part>.jsonl, every line a JSON record with a string `case`,
        - every expected case has exactly one record (a case marked optional_if_error_of may be absent when that other case carries an error),
          and no case appears that is not expected in that part,
        - each record's `part` field is the expected kind,
        - T1, the EXACT outcome of every record: a case whose `error` in TRIAL_EXPECT is null carries no error; a case with an expected error
          carries exactly that error (the same identifier and the same top stack frame; the message is not compared),
        - every job record has a non-empty `outputs`, and so has any other record whose case requires it and carries no error,
        - T2, every blob file a record names (a `blob` field anywhere in it) starts with that record's case id (the driver's name rule:
          <case>__...bin, every character outside A-Za-z0-9_- of the case id written as _), is in RESULTS_DIR/blobs, is named by no other
          record, and holds 8 bytes x prod(size) (binary64); every file in RESULTS_DIR/blobs is named by some record; a case marked `blobs`
          in TRIAL_EXPECT names at least one,
        - T3, no fault recorded below the top level of any record: notes.files_*[].error, notes.rp_error, notes.rs_scalar_error, load_error,
          openfig_error, a non-empty which_get.shadowed, eig.conflicts > 0,
          except the saved-file errors a record's `nested` list in TRIAL_EXPECT names (field, file name, identifier): each must appear in that
          record, and no other file may error,
        - T4, a job record marked with n >= 2 whose outputs.res is 1 shows notes.counts(2) > 0 (the wrappers were engaged).
      Run 4 (TRIAL_EXPECT_R4.json, battery p208-r4): a record marked `as_read` may carry a load_error or openfig_error (the env4 record's
      two routes); each is listed under "AS_READ" and is not a fault. A saved-file entry with raw_hex (a file that is not a MAT file,
      recorded as its raw bytes) and no error is not a fault; a raw_error (too large, cannot open) is one.
      Run 5 (TRIAL_EXPECT_RUN5.json, battery p208-run5), three marks no older TRIAL_EXPECT has:
        - `any_error` on a record also marked as_read (R80 (2)): its outcome is not known before the first trial, so an error GraphVar raises
          is allowed. An error of the harness stays a problem: an identifier starting with P208:, or a top stack frame in a function of
          TRIAL_EXPECT's `harness_code` files. Printed as ANY_ERROR_SPECS <n>, then per such record the identifier and top frame, or none.
        - `may_fail`, also on an as_read record (env5): a missing, unreadable or failed record does not decide the check; only a harness
          error does. Printed as <PART>_OK, <PART>_ERROR_RECORDED or <PART>_NO_RECORD, with the step's outcome and seconds from
          RESULTS_DIR/<part>_step.txt (one line, written by the workflow).
      Prints TRIAL_CHECK_PASS or TRIAL_CHECK_FAIL first, then a per-part table, then every reason, then the seconds of each part and the
      seconds and record bytes of the scale jobs (nperm 100 and 1000). Exit 1 on failure, 2 on bad usage.
  trial_check.py RESULTS_DIR TRIAL_EXPECT_P213.json --group a --late LATE_DIR
      The P2-13 trial (battery p213, TRIAL_EXPECT written by tools/gen_p213_trial.py): the two result folders of one job, the second holding
      the groups that run after the gate has closed. Exit 0 only if every case of all eight groups has started once and has exactly one
      record in its folder's p213_<part>.jsonl, in the format of drivers/ref_p213.m: its part, the places of the functions, every output with
      its number of words, every blob file and every line of hash_only_sha256.txt, and nothing else. An error is a result only in part bad,
      and there only if it is not the harness's own. No value is looked at. The verdict asks for the files in TRIAL_EXPECT's `record_files`
      in outputs_sha256.txt, and for the late groups' record files in outputs_sha256_p213-b-trial.txt: the second folder's outputs_sha256.txt with
      the folder's name in every line. Both are compared between the draws; a draw without the second one fails.
  trial_check.py RESULTS_DIR TRIAL_EXPECT_P207D.json --group a
      The P2-07d trial (battery p207d): RESULTS_DIR holds outputs/ and provenance/ of drivers/ref_p207d.m. Exit 0 only if
        - every case of the trial kit has exactly one record, in its part's p207d_<part>.jsonl, without the field failed, and there is no other,
        - its outputs and texts have the names in TRIAL_EXPECT, and V_re with V_im in the place of V; any other name is refused, also
          R_re, WR_re or Z_re. tools/test_trial_p207d.py holds those names to STAGES, DIAGNOSIS and TEXTS of tools/check_p207d_static.py,
        - an output or a text is there exactly when the record's own texts, or a routine's info, say that the driver came to it. TRIAL_EXPECT names
          that condition; what is not there because of it is printed under MAY_BE_MISSING and is no fault,
        - every array has the size that its case needs, as hex words up to 4,096 words and as a whole blob file above,
        - the probe's MEX was there: every record whose matrix is finite holds the probe's stages. A draw without the MEX fails,
        - outputs/ holds the seven record files and the blobs that the records name, nothing else, and provenance/outputs_sha256.txt lists each once
          with its digest; provenance/started.tsv and timing.tsv name every case once, in the kit's order.
      Values are read for two things only: whether an info is 0, and whether P and M are finite.
  trial_check.py overlap TRIAL_KIT_DIR REAL_KIT_DIR [REAL_KIT_DIR ...]
      The rule for every trial kit: no input of any kind is shared with a registered run's kit. Reads every kit file pair (X.json with X.bin
      beside it, the format of tools/gen_p208.py) in each folder and lists what the trial kit shares with the real ones: matrices, set names,
      case ids (jobs, cmp, rs), cmp pairs, partitions, rs (c, seed) pairs, seeds and the job seed J. Prints KIT_OVERLAP_NONE or
      KIT_OVERLAP_FOUND first and a table. Exit 0 only when nothing is shared.
  trial_check.py fetch-list ARTIFACTS.jsonl RUN ATTEMPT [BATTERY]
      print "ID NAME" for each trial draw record (trial-draw-<os>-<draw>-<group>-a<attempt>) of this attempt in the provider's artifact
      listing (one JSON object a line, as `gh api .../artifacts --jq '.artifacts[] | tojson'` writes it), for the workflow to fetch by id.
      BATTERY (default p208, the names above) other than p208 reads the names trial-draw-<BATTERY>-<os>-<draw>-<group>-a<attempt>
      (the run-4 lane: p208-r4, ruling R38). The verdict takes the battery from TRIAL_EXPECT's `battery` field (default p208), for the draw
      record names and for the step names `Trial <battery>, part <part> ...`.
  trial_check.py verdict JOBS.jsonl ARTIFACTS.jsonl ZIPS RUN ATTEMPT SHA BATTERY_RESULT TRIAL_EXPECT.json
      The trial's verdict from this attempt's jobs and draw records. Writes the summary to $GITHUB_STEP_SUMMARY. Each battery draw (job
      `battery (<os>, <draw>, <group>)`) uploads a record `trial-draw-<os>-<draw>-<group>-a<attempt>` holding cpu.txt, refused.txt (a
      refused CPU), gate/gate_open.txt, gate/gate_close.txt, trial_check.txt and outputs_sha256.txt. Nothing in an archive is trusted until
      its bytes have the SHA-256 digest the provider lists for it and it belongs to this run and commit (gate/run_verdict.py read_archive,
      the same reader the G1 verdict uses). The last line is one of
        TRIAL_VERDICT_PASS      exit 0: no problem, and every group has at least 2 approved-CPU draws
        TRIAL_VERDICT_FAIL      exit 1: a real failure (listed under "Why it failed")
        TRIAL_VERDICT_COVERAGE  exit 3: no failure, but a group has fewer than 2 approved-CPU draws (T5): a shortfall of the run, not of the
                                harness; the groups are listed under "COVERAGE (not a failure)" and the trial is dispatched again
      PASS needs
        - at least 2 approved-CPU draws in every group in TRIAL_EXPECT (else COVERAGE),
        - every approved draw's job ended success (so every MATLAB step passed), its gate closed with GRAPH_GATE_PASS and its
          trial_check.txt starts with TRIAL_CHECK_PASS,
        - the approved draws of one group have identical outputs_sha256.txt (a run-dependent field, such as a clock reading, in a record
          shows here); the record file of a part whose records are all `may_fail` (run 5's env5) is not compared,
        - a refused draw ended success, no draw has both a refusal and an approval, every draw has a record, the matrix ended success.
      For a kit with `harness_code` the summary also lists the number of any_error records in TRIAL_EXPECT and, per approved draw, the
      <PART>_OK, _ERROR_RECORDED or _NO_RECORD line of its may_fail part.
      The summary also lists the wall seconds of each MATLAB step (the provider's step times, `steps` of JOBS.jsonl) over the approved
      draws that passed, so that the run time of the real run can be estimated. Each part is timed only from the jobs of its own group
      (TRIAL_EXPECT `groups`; a step of another group's part, skipped in this job, is ignored), and every part is listed: a part with no
      approved draw that passed shows 0 draws and no min or max (ruling R27).
"""
import collections
import datetime
import hashlib
import importlib.util
import json
import math
import os
import pathlib
import re
import sys

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
DRAW_RECORD = re.compile(r"trial-draw-(ubuntu-[0-9]{2}\.[0-9]{2})-([1-9][0-9]{0,2})-([a-z])-a([1-9][0-9]*)")
JOB = re.compile(r"battery \((ubuntu-[0-9]{2}\.[0-9]{2}), ([1-9][0-9]{0,2}), ([a-z])\)")
HEX = re.compile(r"[0-9a-f]{64}")
P213_LATE_FOLDER = "p213-b-trial/"                                 # the P2-13 trial's second results folder, in every line of the member below
P213_LATE = "outputs_sha256_p213-b-trial.txt"                      # a member of the P2-13 draw records only
RECORD_MEMBERS = ("cpu.txt", "refused.txt", "gate/gate_open.txt", "gate/gate_close.txt", "trial_check.txt", "outputs_sha256.txt")
BATTERY = "p208"                    # the battery of a TRIAL_EXPECT without a `battery` field (the P2-08 run-3 lane): names as above


def battery_of(expect):
    b = expect.get("battery", BATTERY) if isinstance(expect, dict) else BATTERY
    if not isinstance(b, str) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", b):
        raise ValueError(f"TRIAL_EXPECT battery {b!r} is not a name of lower-case letters, digits and hyphens")
    return b


def draw_prefix(battery):
    """the start of a draw record name: trial-draw- for p208 (unchanged), trial-draw-<battery>- for any other battery (R38)"""
    return "trial-draw-" if battery == BATTERY else f"trial-draw-{battery}-"


def draw_record_re(battery):
    if battery == BATTERY:
        return DRAW_RECORD
    return re.compile(re.escape(draw_prefix(battery)) + r"(ubuntu-[0-9]{2}\.[0-9]{2})-([1-9][0-9]{0,2})-([a-z])-a([1-9][0-9]*)")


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


def error_object_text(e):
    if isinstance(e, dict):
        ident, msg = str(e.get("identifier", "")), str(e.get("message", ""))
        return (ident + ": " + msg)[:200]
    return str(e)[:200]


def error_text(r):
    return error_object_text(r.get("error"))


def blob_nodes(node, holder, found):
    """(blob node, the dict that holds it) for every {"size": ..., "blob": "<name>"} anywhere in a record (the driver writes that for an array
    of more than 4,096 words)"""
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, dict) and isinstance(value.get("blob"), str):
                found.append((value, node))
            else:
                blob_nodes(value, node, found)
    elif isinstance(node, list):
        for value in node:
            blob_nodes(value, holder, found)
    return found


def blob_names(node, found):
    """every `blob` string anywhere in a record"""
    found.extend(n["blob"] for n, _ in blob_nodes(node, None, []))
    return found


def blob_prefix(case):
    """the start of every blob file of a case: the case id with each character outside A-Za-z0-9_- as _, then __ (drivers/ref_p208.m)"""
    return re.sub(r"[^A-Za-z0-9_-]", "_", case) + "__"


BLOB_CLASSES = ("double", "single", "int8", "int16", "int32", "int64", "uint8", "uint16", "uint32", "uint64", "logical")


def blob_size_problems(results, node, holder):
    """T2: a blob file holds binary64 (the driver's enc_plain applies double() and fwrite(..., 'double')), so its length is 8 bytes x
    prod(size) whatever the class of the stored variable; where the holder gives a class and a size, the class must be a numeric or logical
    class and the size the blob's own"""
    name, size = node["blob"], node.get("size")
    if not (isinstance(size, list) and size and all(type(v) is int and v >= 0 for v in size)):
        return [f"blob {name}: `size` is {size!r}, not a list of non-negative integers"]
    out = []
    if "class" in holder and "size" in holder:
        if holder["class"] not in BLOB_CLASSES:
            out.append(f"blob {name}: the variable's class is {holder['class']!r}, which has no words")
        if holder["size"] != size:
            out.append(f"blob {name}: size {size} differs from the variable's size {holder['size']}")
    path = pathlib.Path(results) / "blobs" / name
    if path.is_file():
        want = 8 * math.prod(size)
        have = path.stat().st_size
        if have != want:
            out.append(f"blob {name}: {have} bytes, but 8 x prod({size}) = {want}")
    return out


FAULT_KEYS = ("rp_error", "rs_scalar_error", "load_error", "openfig_error", "raw_error")
AS_READ_KEYS = ("load_error", "openfig_error")     # allowed (listed, not a fault) in a record TRIAL_EXPECT marks as_read (run 4's env4)


def known_nested(allowed, path, key, item):
    """the index of the entry of `allowed` (the record's `nested` list in TRIAL_EXPECT) that this saved-file error is: the list notes.<field>
    with exactly that field name, that file name and that error identifier, or None"""
    if path != "notes" or not isinstance(item.get("error"), dict):
        return None
    for k, a in enumerate(allowed or []):
        if (a["field"], a["name"], a["identifier"]) == (key, item.get("name"), str(item["error"].get("identifier", ""))):
            return k
    return None


def nested_faults(node, path, found, allowed=None, matched=None, as_read=False, noted=None):
    """T3: faults recorded BELOW the top level of a record, none of which the trial may allow: a saved file that failed to load
    (notes.files_*[].error), notes.rp_error, notes.rs_scalar_error, the env record's load_error and openfig_error, a saved file's
    raw_error, a non-empty which_get.shadowed list, eig.conflicts > 0. The exceptions: a saved-file error that is exactly an entry of
    `allowed` (the record's `nested` list, a known recording gap, see ruling 7) is not listed; its index goes into the set `matched`. In
    a record marked as_read, a load_error or openfig_error goes into the list `noted` instead (AS_READ, not a fault). A saved-file entry
    with raw_hex and no error has no fault."""
    if isinstance(node, dict):
        for key, value in node.items():
            here = f"{path}.{key}" if path else key
            if key.startswith("files_") and isinstance(value, list):
                for i, item in enumerate(value):
                    if isinstance(item, dict) and item.get("error") not in (None, {}, []):
                        k = known_nested(allowed, path, key, item)
                        if k is not None and matched is not None and k not in matched:
                            matched.add(k)
                            continue
                        found.append(f"{here}[{i}] ({item.get('name')}): error {error_object_text(item['error'])}")
            elif key in FAULT_KEYS and value not in (None, {}, [], ""):
                if as_read and key in AS_READ_KEYS and noted is not None:
                    noted.append(f"{here}: {error_object_text(value)}")
                else:
                    found.append(f"{here}: {error_object_text(value)}")
            elif key == "shadowed" and isinstance(value, list) and value:
                found.append(f"{here}: shadowed {value}")
            elif key == "conflicts" and path.rsplit(".", 1)[-1] == "eig" and isinstance(value, (int, float)) and value > 0:
                found.append(f"{here}: {value} conflicts")
            nested_faults(value, here, found, allowed, matched, as_read, noted)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            nested_faults(value, f"{path}[{i}]", found, allowed, matched, as_read, noted)
    return found


ONE_HEX = "3ff0000000000000"


def wrapper_problem(r, spec):
    """T4: a job record whose group call returned res == 1 on a set of 2 or more nodes must show that the wrappers were engaged:
    notes.counts = [nets, meas] with counts(2) > 0 (MATLAB's 1-based second element)"""
    n = spec.get("n")
    res = (r.get("outputs") or {}).get("res") if isinstance(r.get("outputs"), dict) else None
    if spec["kind"] != "job" or not isinstance(n, int) or n < 2 or not isinstance(res, dict) or res.get("hex") != [ONE_HEX]:
        return None
    counts = (r.get("notes") or {}).get("counts") if isinstance(r.get("notes"), dict) else None
    if isinstance(counts, list) and len(counts) == 2 and all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in counts) \
            and counts[1] > 0:
        return None
    return f"res is 1 on {n} nodes, but notes.counts is {counts!r}: counts(2) must be above 0 (the wrappers were not engaged)"


def error_problem(r, spec):
    """T1: the record's error against its exact expected outcome (None: no error allowed). Returns (problem or None, matched an error)"""
    want = spec["error"]
    if want is None:
        return (f"error {error_text(r)}" if has_error(r) else None), False
    if not has_error(r):
        return f"expected error {want['identifier']!r} at {want['top']}, none recorded", False
    e = r["error"]
    got = (str(e.get("identifier", "")), str(e.get("top", ""))) if isinstance(e, dict) else (str(e), "")
    if got != (want["identifier"], want["top"]):
        return f"error {got[0]!r} at {got[1] or '?'}, expected {want['identifier']!r} at {want['top']}", False
    return None, True


def harness_functions(expect):
    """the names of every function defined in TRIAL_EXPECT's `harness_code` (files, or folders of .m files), read from this checkout"""
    names = set()
    for item in expect.get("harness_code") or []:
        path = HERE.parent / item
        files = sorted(path.glob("*.m")) if path.is_dir() else [path]
        found = set()
        for f in files:
            found |= set(re.findall(r"(?m)^\s*function\s+(?:\[[^\]]*\]\s*=\s*|\w+\s*=\s*)?(\w+)", f.read_text(encoding="utf-8")))
        if not found:
            raise ValueError(f"harness_code {item}: no MATLAB function found")
        names |= found
    return names


def harness_fault(e, names):
    """why an error object cannot be taken as GraphVar's own (R80 (2)), or None"""
    if not isinstance(e, dict) or not isinstance(e.get("top"), str) or not e["top"]:
        return "it has no top stack frame, so a harness error cannot be excluded"
    if str(e.get("identifier", "")).startswith("P208:"):
        return "its identifier is the harness's own"
    frame = e["top"].rsplit(":", 1)[0]                      # a local or anonymous function's frame can name its parent too
    mine = sorted(set(re.findall(r"[A-Za-z]\w*", frame)) & names)
    return f"it was raised in the harness function {mine[0]}" if mine else None


def recorded_errors(r):
    """the record's own error, and the start error the env5 record keeps in notes.fig (design section 5)"""
    out = [r["error"]] if has_error(r) else []
    notes = r.get("notes")
    fig = notes.get("fig") if isinstance(notes, dict) else None
    if isinstance(fig, dict) and fig.get("start_error") not in (None, {}, []):
        out.append(fig["start_error"])
    return out


def open_outcome(r, spec, names):
    """(problems, text) of a record marked any_error: text is `identifier at top` per error, or none"""
    if not spec.get("as_read") or spec["error"] is not None:
        return ["any_error is only for a record marked as_read without an exact expected error"], "not allowed here"
    problems, texts = [], []
    for e in recorded_errors(r):
        why = harness_fault(e, names)
        if why:
            problems.append(f"harness error {error_object_text(e)!r} at {e.get('top') if isinstance(e, dict) else '?'}: {why}")
        ident, top = (str(e.get("identifier", "")), str(e.get("top", ""))) if isinstance(e, dict) else (str(e), "")
        texts.append(f"{ident or '(no identifier)'} at {top or '?'}")
    return problems, "; ".join(texts) or "none"


def may_fail_part(specs):
    """a part whose records are all marked may_fail and as_read (run 5's env5)"""
    return bool(specs) and all(s.get("may_fail") and s.get("as_read") for s in specs.values())


def step_text(results, part):
    """the line the workflow wrote about the part's own step: its outcome and seconds"""
    try:
        text = (pathlib.Path(results) / f"{part}_step.txt").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        text = ""
    return text.splitlines()[0][:200] if text else "step outcome not recorded"


def check_blobs(results, named, problems):
    """named: {blob file: case that names it}; every file in RESULTS/blobs is named, every named file is there"""
    folder = pathlib.Path(results) / "blobs"
    have = {p.name for p in folder.iterdir()} if folder.is_dir() else set()
    for name in sorted(have - set(named)):
        problems.append(f"blobs/{name}: no record names this blob file")
    for name in sorted(set(named) - have):
        problems.append(f"{named[name]}: names blob {name}, which is not in blobs/")


def check(results, expect, group=None, noted=None, lines=None):
    """(problems, rows): problems is a list of reasons, rows is (part, expected, found, errors as expected, problems) per part; the
    AS_READ entries of records marked as_read go into the list `noted` (when given), the any_error and may_fail lines of a kit with
    `harness_code` into the list `lines` (when given)"""
    problems, rows = [], []
    harness = harness_functions(expect)
    open_lines, status = [], []
    named = {}                                  # blob file -> the case that names it
    parts = expect["groups"][group] if group else list(expect["parts"])
    for part in parts:
        want = expect["parts"][part]
        records, bad = read_part(pathlib.Path(results) / f"p208_{part}.jsonl")
        mine = [f"{part}: {b}" for b in bad]
        found = allowed = 0
        soft = may_fail_part(want)
        if soft and records is None:
            records = {}
        if records is not None:
            hard = []                              # what decides even in a may_fail part
            for case, spec in want.items():
                r = records.get(case)
                if spec.get("any_error"):
                    whys, text = open_outcome(r, spec, harness) if r is not None else ([], "no record")
                    open_lines.append(f"- {part}: {case}: {text}")
                    hard += [f"{part}: {case}: {w}" for w in whys]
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
                why, matched = (None, has_error(r)) if spec.get("any_error") else error_problem(r, spec)
                allowed += matched
                if why:
                    mine.append(f"{part}: {case}: {why}")
                if spec["kind"] == "job" or (spec["outputs"] and not has_error(r)):
                    if not isinstance(outputs, dict) or not outputs:
                        mine.append(f"{part}: {case}: `outputs` is empty")
                why = wrapper_problem(r, spec)
                if why:
                    mine.append(f"{part}: {case}: {why}")
            for case, r in records.items():
                if case not in want:
                    (hard if soft else mine).append(f"{part}: {case}: not expected in this part")
                nodes = blob_nodes(r, None, [])
                for node, holder in nodes:
                    name = node["blob"]
                    if not name.startswith(blob_prefix(case)):
                        mine.append(f"{part}: {case}: blob {name} does not start with {blob_prefix(case)}")
                    if named.get(name, case) != case:
                        mine.append(f"{part}: {case}: blob {name} is also named by {named[name]}")
                    named.setdefault(name, case)
                    mine += [f"{part}: {case}: {w}" for w in blob_size_problems(results, node, holder)]
                spec = want.get(case)
                if spec and spec.get("blobs") and not has_error(r) and not nodes:
                    mine.append(f"{part}: {case}: names no blob file, but its arrays have more than 4,096 words")
                matched, mine_noted = set(), []
                mine += [f"{part}: {case}: {w}" for w in nested_faults(r, "", [], (spec or {}).get("nested"), matched,
                                                                        bool((spec or {}).get("as_read")), mine_noted)]
                if noted is not None:
                    noted += [f"{part}: {case}: {w}" for w in mine_noted]
                for k, a in enumerate((spec or {}).get("nested") or []):
                    if k not in matched:
                        mine.append(f"{part}: {case}: notes.{a['field']} lacks the known error {a['identifier']} in {a['name']}")
            if soft:
                state = "NO_RECORD" if not found else \
                    "ERROR_RECORDED" if mine or any(recorded_errors(records[c]) for c in want if c in records) else "OK"
                status.append(f"{part.upper()}_{state} ({step_text(results, part)})")
                status += [f"- {m} (may_fail: listed, not a fault)" for m in mine]
                mine = []
            mine += hard
        rows.append((part, len(want), found, allowed, len(mine)))
        problems += mine
    check_blobs(results, named, problems)
    if lines is not None and expect.get("harness_code"):
        lines += [""] + status + [f"ANY_ERROR_SPECS {len(open_lines)}"] + open_lines
    return problems, rows


def seconds_lines(results, expect, group):
    """the run time and the record size of what the check read (timing_<part>.jsonl, the driver's clock around each job's group call): per
    part, and for each scale job (nperm 100 and 1000) the job's seconds and the bytes of its own record and of its permutation-test record"""
    parts = expect["groups"][group] if group else list(expect["parts"])
    per_part, seconds, sizes = [], {}, {}
    for part in parts:
        total, count = 0.0, 0
        timing = pathlib.Path(results) / f"timing_{part}.jsonl"
        if timing.is_file():
            for line in timing.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    t = json.loads(line)
                    seconds[t["case"]] = t["seconds_x1000"] / 1000
                except (ValueError, KeyError, TypeError):
                    continue
                total += seconds[t["case"]]
                count += 1
            per_part.append((part, count, total))
        records = pathlib.Path(results) / f"p208_{part}.jsonl"
        if records.is_file():
            for line in records.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    sizes[json.loads(line)["case"]] = len(line.encode("utf-8")) + 1
                except (ValueError, KeyError, TypeError):
                    continue
    if not per_part:
        return []
    out = ["", "seconds (timing_<part>.jsonl: the driver's clock around each job's group call; the permutation-test stage is not in it)",
           f"{'part':<6} {'jobs':>5} {'seconds':>9}"] + [f"{p:<6} {c:>5} {t:>9.3f}" for p, c, t in per_part]
    scale = [c for c in expect.get("scale", []) if any(c in expect["parts"][p] for p in parts)]
    if scale:
        out += ["", "scale jobs (the real run's nperm 100 and 1000): seconds of the job, bytes of its record and of its permutation-test record",
                f"{'case':<20} {'seconds':>9} {'job bytes':>10} {'np bytes':>10}"]
        for c in scale:
            sec = f"{seconds[c]:.3f}" if c in seconds else "-"
            out.append(f"{c:<20} {sec:>9} {sizes.get(c, '-'):>10} {sizes.get(c + '-np1', '-'):>10}")
    return out


def render_check(group, problems, rows, extra=()):
    head = "TRIAL_CHECK_PASS" if not problems else "TRIAL_CHECK_FAIL"
    out = [f"{head} group={group or 'all'}", "",
           f"{'part':<6} {'expected':>8} {'found':>6} {'errors ok':>9} {'problems':>8}"]
    for part, want, found, allowed, bad in rows:
        out.append(f"{part:<6} {want:>8} {found:>6} {allowed:>9} {bad:>8}")
    if problems:
        out += ["", f"{len(problems)} problem(s):"] + [f"- {p}" for p in problems[:200]]
        if len(problems) > 200:
            out.append(f"- ... {len(problems) - 200} more")
    out += list(extra)
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------------------ the P2-13 trial (battery p213)
P213_CALL = ("labels", "after", "forced")
P213_FIRST = ("m0_rows", "m0_counts", "m0_words", "nzmax", "nnz")
P213_HASHED = ("m0_rows", "m0_words")                       # kept as hashes where keep_b is 2 (drivers/ref_p213.m)
P213_HASH_LINE = re.compile(r"[0-9a-f]{64} [ *](?:\./)?([^/]+)")


def p213_words(folder, case, name, v, hashed, named):
    """(number of words or None, problems) of one output in the driver's format: hex, blob or hash_only"""
    size = v.get("size") if isinstance(v, dict) else None
    if not (isinstance(size, list) and len(size) >= 2 and all(type(n) is int and n >= 0 for n in size)):
        return None, [f"{name}: no size"]
    count, forms = math.prod(size), [k for k in ("hex", "blob", "hash_only") if k in v]
    if len(forms) != 1:
        return count, [f"{name}: {len(forms)} forms of its words, not one"]
    if (forms[0] == "hash_only") != hashed:
        return count, [f"{name}: kept as {forms[0]}"]
    if hashed:
        want = f"{case}_{name}.bin"
        named["hash_only"].append(v["hash_only"])
        return count, [] if v["hash_only"] == want else [f"{name}: hash_only names {v['hash_only']!r}, not {want}"]
    if forms[0] == "hex":
        good = isinstance(v["hex"], list) and len(v["hex"]) == count <= 4096 and all(
            isinstance(h, str) and re.fullmatch(r"[0-9a-f]{16}", h) for h in v["hex"])
        return count, [] if good else [f"{name}: its hex words do not fit size {size}"]
    want, bad = f"{case}__{name}.bin", []
    named["blob"].append(v["blob"])
    if v["blob"] != want:
        return count, [f"{name}: blob {v['blob']!r}, not {want}"]
    path = pathlib.Path(folder) / "blobs" / want
    if count <= 4096:
        bad.append(f"{name}: a blob of only {count} words")
    if not path.is_file() or path.stat().st_size != 8 * count:
        bad.append(f"{name}: blobs/{want} is missing or does not hold {count} words")
    return count, bad


def p213_record(folder, case, spec, r, harness, named):
    """problems of one record: its part, its error, its places, its outputs and their sizes; never a value"""
    out, notes = [], r.get("notes") if isinstance(r.get("notes"), dict) else {}
    call = "standin" in spec
    if r.get("part") != spec["part"]:
        out.append(f"part is {r.get('part')!r}, not {spec['part']!r}")
    where = notes.get("handler_which")
    front = "<GV>/" if spec.get("standin", "none") == "none" else f"<DRV>/p213/{spec['standin']}/"
    if not (isinstance(where, list) and where and str(where[0]).startswith(front)):
        out.append(f"the first group_handler on the path is not in {front}")
    for key in ("genlouvain_which", "multislice_which") if call else ():
        if not (isinstance(notes.get(key), list) and notes[key] and str(notes[key][0]).startswith("<GV>/")):
            out.append(f"notes.{key} does not begin in <GV>/")
    if call and notes.get("standin") != spec["standin"]:
        out.append(f"notes.standin is {notes.get('standin')!r}")
    if has_error(r):
        text = error_text(r)
        if spec["part"] != "bad":
            out.append(f"error {text}")
        elif text.startswith(("p213:", "MATLAB:UndefinedFunction")) or call and notes.get("error_in") in harness:
            out.append(f"an error of the harness, not a result: {text}")
        return out
    outputs = r.get("outputs") if isinstance(r.get("outputs"), dict) else {}
    want = {"numbering": spec["nodes"], "gains": spec["visits"]} if not call else dict(zip(P213_CALL, (spec["nodes"], 4, 1)))
    if call and spec["standin"] != "none":
        levels = notes.get("level_nodes")
        levels = levels if isinstance(levels, list) else [levels]
        if not levels or not all(type(n) is int and n > 0 for n in levels) or levels[0] != spec["nodes"]:
            return out + [f"notes.level_nodes is {notes.get('level_nodes')!r}"]
        for k, n in enumerate(levels):
            want[f"num{k + 1}"] = n
            if k:
                want[f"m{k}"] = n * n
        if spec["keep_b"]:
            want.update(m0_rows=None, m0_words=None, m0_counts=levels[0], nzmax=levels[0], nnz=levels[0])
    if set(outputs) != set(want):
        out.append(f"outputs missing {sorted(set(want) - set(outputs))}, not expected {sorted(set(outputs) - set(want))}")
    counts = {}
    for name in sorted(set(outputs) & set(want)):
        hashed = spec.get("keep_b") == 2 and name in P213_HASHED
        counts[name], bad = p213_words(folder, case, name, outputs[name], hashed, named)
        out += bad
        if want[name] is not None and counts[name] is not None and counts[name] != want[name]:
            out.append(f"{name}: {counts[name]} words, not {want[name]}")
    if counts.get("m0_rows") != counts.get("m0_words"):
        out.append("m0_rows and m0_words differ in length")
    if spec.get("blobs") and not any(isinstance(v, dict) and "blob" in v for v in outputs.values()):
        out.append("names no blob file, but its arrays have more than 4,096 words")
    return out


def check_p213(first, late, expect):
    """(problems, rows) of one P2-13 trial job: the records of all eight groups in the two result folders of drivers/ref_p213.m"""
    problems, rows = [], []
    harness = harness_functions({"harness_code": ["drivers/ref_p213.m"]})
    for label, folder in (("first", pathlib.Path(first)), ("late", pathlib.Path(late))):
        groups = [g for g, where in expect["folders"].items() if where == label]
        named = {"blob": [], "hash_only": []}
        specs = {c: (g, s) for g in groups for c, s in expect["parts"][g].items()}
        files = {f"p213_{s['part']}.jsonl" for _, s in specs.values()}
        for name in sorted({p.name for p in folder.glob("p213_*.jsonl")} - files):
            problems.append(f"{label}: {name} is not expected here")
        records = {}
        for name in sorted(files):
            got, bad = read_part(folder / name)
            problems += [f"{label}: {b}" for b in bad]
            for case, r in (got or {}).items():
                if case not in specs or f"p213_{specs[case][1]['part']}.jsonl" != name:
                    problems.append(f"{label}: {name}: {case}: not expected here")
                else:
                    records[case] = r
        try:
            started = [line.split("\t") for line in (folder / "started.tsv").read_text(encoding="utf-8").splitlines()]
        except (OSError, UnicodeDecodeError):
            started = []
        if started != [[s["part"], c] for c, (_, s) in specs.items()]:
            problems.append(f"{label}: started.tsv does not list every case once, in the order of the groups")
        for g in groups:
            mine, found, errors = [], 0, 0
            for case, spec in expect["parts"][g].items():
                if case not in records:
                    mine.append(f"{g}: {case}: no record")
                    continue
                found += 1
                errors += has_error(records[case])
                mine += [f"{g}: {case}: {w}" for w in p213_record(folder, case, spec, records[case], harness, named)]
            rows.append((g, len(expect["parts"][g]), found, errors, len(mine)))
            problems += mine
        have = sorted(p.name for p in (folder / "blobs").iterdir()) if (folder / "blobs").is_dir() else []
        if have != sorted(named["blob"]):
            problems.append(f"{label}: the files in blobs/ are not the ones that the records name")
        try:
            lines = (folder / "hash_only_sha256.txt").read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            lines = [""]
        match = [P213_HASH_LINE.fullmatch(line) for line in lines]
        if not all(match) or sorted(m[1] for m in match) != sorted(named["hash_only"]):
            problems.append(f"{label}: hash_only_sha256.txt does not hold one line for each array that is kept as a hash")
    return problems, rows


# ------------------------------------------------------------------------------------------------ the P2-07d trial (battery p207d)
P207D_NOT_FINITE = "not called: fewer than two rows, or an entry that is not finite"                                  # the driver's own texts
P207D_NO_MEX = "not called: the MEX is not there"
P207D_PROBED = {"graphs": {"probe_eig": "P", "probe_inv": "M"}, "mats": {}}      # the output whose words the probe got (transposed for P)


def p207d_ok(text):
    return isinstance(text, dict) and text.get("err", "") is None


def p207d_due(need, outputs, texts):
    """does the record itself say that the driver came to this output or text"""
    word, _, name = need.partition(":")
    if word == "always":
        return True
    if word == "text":
        return p207d_ok(texts.get(name))
    if word == "probe":
        return texts.get(name) == ""
    if word == "zero":
        return isinstance(outputs.get(name), dict) and outputs[name].get("hex") == ["0" * 16]
    if word == "chosen":                                             # one eigenvalue nearest to 1, within the limit: then v is there
        return p207d_ok(texts.get("step_eig")) and "v" in outputs
    raise ValueError(f"TRIAL_EXPECT: unknown condition {need!r}")


def p207d_array(folder, case, name, v, size, named):
    """what is wrong with one array, or None"""
    if not isinstance(v, dict) or set(v) not in ({"size", "hex"}, {"size", "blob"}):
        return f"{name}: not a size with hex words or a blob"
    if "blob" in v:
        named.append(v["blob"])
    if v["size"] != size:
        return f"{name}: size {v['size']}, not {size}"
    count, want = math.prod(size), f"{case}__{name}.bin"
    if ("blob" in v) != (count > 4096):
        return f"{name}: {count} words kept in the wrong form"
    if "hex" in v:
        good = isinstance(v["hex"], list) and len(v["hex"]) == count and all(isinstance(h, str) and re.fullmatch("[0-9a-f]{16}", h) for h in v["hex"])
        return None if good else f"{name}: its hex words do not fit size {size}"
    if v["blob"] != want:
        return f"{name}: blob {v['blob']!r}, not {want}"
    path = folder / "blobs" / want
    if not path.is_file():
        return f"{name}: blobs/{want} is missing"
    return None if path.stat().st_size == 8 * count else f"{name}: blobs/{want} holds {path.stat().st_size} bytes, not {8 * count}"


def p207d_finite(folder, v):
    """no word of a checked array has all bits of the exponent set"""
    data = (folder / "blobs" / v["blob"]).read_bytes() if "blob" in v else bytes.fromhex("".join(v["hex"]))
    return not any(a & 0x7f == 0x7f and b >= 0xf0 for a, b in zip(data[0::8], data[1::8]))


def p207d_record(folder, part, case, spec, r, expect, named):
    """(problems, what may be missing and is, errors, 1 if the MEX was not there) of one record"""
    if "failed" in r:
        return [f"filed as failed: {str(r['failed'])[:200]}"], [], 0, 0
    if set(r) != {"case", "part", "n", "outputs", "texts"} or not isinstance(r["outputs"], dict) or not isinstance(r["texts"], dict):
        return [f"not the fields of a record: {sorted(r)}"], [], 0, 0
    kind, n, outputs, texts, out, gone = spec["kind"], spec["n"], r["outputs"], r["texts"], [], []
    if r["part"] != part or r["n"] != n:
        out.append(f"part {r['part']!r} and n {r['n']!r}, not {part!r} and {n}")
    table = dict(expect["outputs"][kind])
    if "V" in table and "V" not in outputs and {"V_re", "V_im"} & set(outputs):
        v = table.pop("V")                                           # the one output that MATLAB may return as complex
        table.update(V_re=v, V_im=v)
    split = set()
    for name in sorted(set(outputs) - set(table)):
        base = name[:-3] if name.endswith(("_re", "_im")) else None
        if base in table:
            split.add(base)
        out.append(f"output {name}: " + ("filed as complex, and only V may be" if base in table else "not a name of this battery"))
        if isinstance(outputs[name], dict) and "blob" in outputs[name]:
            named.append(outputs[name]["blob"])
    good = set()
    for name, (rows, columns, need) in table.items():
        due = p207d_due(need, outputs, texts)
        if name not in outputs:
            if due and name not in split:
                out.append(f"output {name} is missing")
            elif not due:
                gone.append(name)
            continue
        bad = p207d_array(folder, case, name, outputs[name], [{"n": n, "n-1": n - 1}.get(x, x) for x in (rows, columns)], named)
        if bad:
            out.append(bad)
        elif not due:
            out.append(f"output {name} is there, but the record says that the driver did not come to it ({need})")
        else:
            good.add(name)
    errors = 0
    for name in sorted(set(texts) - set(expect["texts"][kind])):
        out.append(f"text {name}: not a name of this battery")
    probes = []
    for name, need in expect["texts"][kind].items():
        due = p207d_due(need, outputs, texts)
        if name not in texts:
            if due:
                out.append(f"text {name} is missing")
            else:
                gone.append(f"text {name}")
            continue
        t = texts[name]
        if not due:
            out.append(f"text {name} is there, but the record says that the driver did not come to it ({need})")
        elif name.startswith("probe_"):
            probes.append(name)
        elif not isinstance(t, dict) or set(t) != {"out", "warn_id", "err"} or not (
                t["err"] is None or isinstance(t["err"], dict) and set(t["err"]) == {"id", "msg"}):
            out.append(f"text {name}: not out, warn_id and err")
        elif t["err"] is not None:
            errors += 1
            gone.append(f"error in {name}: {t['err']['id']}")
            if str(t["err"]["id"]).startswith(("ref_p207d:", "MATLAB:UndefinedFunction")):
                out.append(f"text {name}: an error of the harness, not a result: {t['err']['id']}")
    no_mex = 0
    for name in probes:
        if texts[name] == P207D_NO_MEX:
            no_mex = 1
        elif texts[name] == P207D_NOT_FINITE:
            source = P207D_PROBED[kind].get(name)
            if spec["finite"] if source is None else source in good and n >= 2 and p207d_finite(folder, outputs[source]):
                out.append(f"text {name}: the probe was not called, but its matrix is finite")
        elif texts[name] != "":
            out.append(f"text {name}: the probe ended with {str(texts[name])[:200]!r}")
    return out, gone, errors, no_mex


def check_p207d(results, expect, group=None):
    """(problems, rows, lines to print) of one P2-07d trial job"""
    outputs, prov = pathlib.Path(results) / "outputs", pathlib.Path(results) / "provenance"
    problems, rows, missing, named, no_mex = [], [], [], [], []
    parts = expect["groups"][group] if group else list(expect["parts"])
    for part in parts:
        specs = expect["parts"][part]
        records, bad = read_part(outputs / f"p207d_{part}.jsonl")
        records, mine, errors = records or {}, list(bad), 0
        for case in records:
            if case not in specs:
                mine.append(f"{case}: a record that is not expected in this part")
        for case, spec in specs.items():
            if case not in records:
                mine.append(f"{case}: no record")
                continue
            out, gone, wrong, absent = p207d_record(outputs, part, case, spec, records[case], expect, named)
            mine += [f"{case}: {w}" for w in out]
            errors += wrong
            missing += [f"- {part}: {case}: " + ", ".join(gone)] if gone else []
            no_mex += [case] if absent else []
        rows.append((part, len(specs), len(set(records) & set(specs)), errors, len(mine)))
        problems += [f"{part}: {w}" for w in mine]
    if no_mex:
        problems.append(f"the probe's MEX was not there in {len(no_mex)} record(s): this draw has no diagnosis, and the real run needs it")
    files = {p.relative_to(outputs).as_posix(): p for p in outputs.rglob("*") if not p.is_dir()} if outputs.is_dir() else {}
    for name in sorted(set(files) - {f"p207d_{p}.jsonl" for p in parts} - {f"blobs/{b}" for b in named}):
        problems.append(f"outputs/{name}: no record names this file")
    try:
        lines = (prov / "outputs_sha256.txt").read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        lines = []
    listed = [(line[66:], line[:64]) for line in lines]
    if sorted(name for name, _ in listed) != sorted(files):
        problems.append("outputs_sha256.txt does not list every file of outputs/ once: "
                        + ", ".join(sorted({name for name, _ in listed} ^ set(files))[:8]))
    for name, digest in listed:
        if name in files and hashlib.sha256(files[name].read_bytes()).hexdigest() != digest:
            problems.append(f"outputs/{name}: not the bytes that outputs_sha256.txt lists")
    want = [[part, case, str(spec["n"])] for part in parts for case, spec in expect["parts"][part].items()]
    for name, columns in (("started.tsv", 3), ("timing.tsv", 4)):
        try:
            have = [line.split("\t") for line in (prov / name).read_text(encoding="utf-8").splitlines()]
        except (OSError, UnicodeDecodeError):
            have = []
        if [line[:3] for line in have] != want or any(len(line) != columns for line in have):
            problems.append(f"{name} does not name every case once, in the kit's order")
        elif columns == 4 and not all(re.fullmatch(r"[0-9]+\.[0-9]{3}", line[3]) for line in have):
            problems.append(f"{name} has a time that is not a number of seconds")
    return problems, rows, ["", f"MAY_BE_MISSING ({len(missing)} record(s) in which MATLAB's result decided what is there; no fault)"] + missing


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


def this_attempt(rv, artifacts, run, attempt, sha, pattern=DRAW_RECORD):
    """{name: (id, digest)} of this attempt's trial draw records; a trial-draw name of another shape is a problem"""
    found = {}
    for artifact in artifacts:
        rv.require(isinstance(artifact, dict) and isinstance(artifact.get("name"), str), "provider artifact identity")
        name = artifact["name"]
        if not name.startswith("trial-draw-"):
            continue
        match = pattern.fullmatch(name)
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


MIN_APPROVED = 2                                                   # T5: approved-CPU draws a group needs for the identical-outputs check
STEP = re.compile(r"Trial p208, part (\w+) ")


def step_re(battery):
    return STEP if battery == BATTERY else re.compile(r"Trial " + re.escape(battery) + r", part (\w+) ")


def step_seconds(steps, pattern=STEP):
    """{part: seconds} of the MATLAB steps of one job from the provider's step start and end times (the driver clocks only the group call of
    each job; the wall time of a part, the permutation-test stage included, is the step's)"""
    out = {}
    for step in steps if isinstance(steps, list) else []:
        match = pattern.match(step.get("name") or "") if isinstance(step, dict) else None
        if not match:
            continue
        try:
            t0, t1 = (datetime.datetime.strptime(step[k], "%Y-%m-%dT%H:%M:%SZ") for k in ("started_at", "completed_at"))
        except (KeyError, TypeError, ValueError):
            continue
        out[match[1]] = int((t1 - t0).total_seconds())
    return out


def without_parts(outputs, parts):
    """outputs_sha256.txt without the lines of these parts' record files (unchanged when there are none)"""
    if not outputs or not parts:
        return outputs
    names = tuple(f"p208_{p}.jsonl".encode() for p in parts)
    return b"".join(line for line in outputs.splitlines(keepends=True) if not line.rstrip().endswith(names))


def late_files(expect):
    """the record files of the groups that run after the gate, in the second results folder of the P2-13 trial; none for any other battery"""
    if battery_of(expect) != "p213":
        return []
    return sorted({f"p213_{s['part']}.jsonl" for g, where in expect["folders"].items() if where == "late" for s in expect["parts"][g].values()})


def late_problem(data, files):
    """what is wrong with the hash lines of the second results folder, or None"""
    if not data:
        return f"{P213_LATE} is missing"
    lines = data.decode("utf-8", errors="replace").splitlines()
    if not all(re.fullmatch(r"[0-9a-f]{64} [ *]" + re.escape(P213_LATE_FOLDER) + r"\S+", line) for line in lines):
        return f"{P213_LATE} has a line that is not a hash of a file in {P213_LATE_FOLDER}"
    missing = sorted({P213_LATE_FOLDER + f for f in files} - {line[66:] for line in lines})
    return f"{P213_LATE} does not list {', '.join(missing)}" if missing else None


def judge(jobs_file, artifacts_file, zips, run, attempt, sha, battery_result, expect):
    """(problems, coverage, summary text): problems are real failures; coverage lists the groups with fewer than MIN_APPROVED approved-CPU
    draws, which is a shortfall of the run (draw again), not a failure of the harness"""
    rv = run_verdict_module()
    problems, coverage = [], []
    battery = battery_of(expect)
    prefix = draw_prefix(battery)
    steps_of = {}                                                  # (os, draw, group) -> {part: seconds}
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
        steps_of[key] = step_seconds(job.get("steps"), step_re(battery))
    if not draws:
        problems.append("no battery draws in this attempt")
    for key in sorted(draws):
        if key[2] not in groups:
            problems.append(f"{key[0]} draw {key[1]}: group {key[2]} is not in TRIAL_EXPECT")
    if battery_result != "success":
        problems.append(f"the battery draws ended '{battery_result}', not success")

    late = late_files(expect)
    allowed = set(RECORD_MEMBERS) | ({P213_LATE} if late else set())
    records = {}
    try:
        listed = this_attempt(rv, jsonl(artifacts_file), run, attempt, sha, draw_record_re(battery))
    except rv.VerdictError as exc:
        problems.append(str(exc))
        listed = {}
    known = {f"{prefix}{o}-{d}-{g}-a{attempt}" for o, d, g in draws}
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

    soft = [p for g in groups for p in expect["groups"][g] if may_fail_part(expect["parts"][p])] if expect.get("harness_code") else []
    soft_lines = []
    rows = []
    approved_by_group = collections.defaultdict(list)       # group -> [(label, outputs bytes)] of approved draws that passed
    approved_n = collections.Counter()
    for o, d, g in sorted(draws, key=lambda k: (k[2], k[0], k[1])):
        label, conclusion = f"{o} draw {d} group {g}", draws[(o, d, g)]
        record = records.get(f"{prefix}{o}-{d}-{g}-a{attempt}")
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
        evidence = gate_close is not None or check_line is not None or record.get("outputs_sha256.txt") is not None \
            or record.get(P213_LATE) is not None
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
            outputs = without_parts(record.get("outputs_sha256.txt"), soft)
            for line in (record.get("trial_check.txt") or b"").decode("utf-8", errors="replace").splitlines():
                if line.startswith(tuple(f"{p.upper()}_" for p in soft if p in expect["groups"].get(g, []))):
                    soft_lines.append(f"- {label}: {line}")
            if not outputs or not all(name.encode() in outputs for name in expect.get("record_files", ["p208_"])):
                failed.append("outputs_sha256.txt is missing or lists no record file")
            if late:
                why = late_problem(record.get(P213_LATE), late)
                if why:
                    failed.append(why)
                else:
                    outputs = (outputs or b"") + record[P213_LATE]     # compared as one; the folder's name keeps the two apart
            state = "pass" if not failed else "FAILED"
            for why in failed:
                problems.append(f"{label}: approved CPU but {why}")
            if not failed:
                approved_by_group[g].append((label, outputs))
        rows.append((g, o, d, cpu or "unknown", state, conclusion))

    same = {}
    for g in groups:
        if approved_n[g] < MIN_APPROVED:
            coverage.append(f"group {g}: {approved_n[g]} approved-CPU draw(s), {MIN_APPROVED} needed ("
                            + ("no draw landed on an approved CPU, so the group was not checked" if approved_n[g] == 0
                               else "with one draw, 'identical outputs across draws' compares nothing") + ")")
        mine = approved_by_group[g]
        same[g] = "-" if not mine else "yes"
        for label, outputs in mine[1:]:
            if outputs != mine[0][1]:
                same[g] = "NO"
                problems.append(f"group {g}: outputs_sha256.txt of {label} differs from {mine[0][0]} in "
                                + ", ".join(differing_files(mine[0][1], outputs)[:8]))
                break
    word = "FAIL" if problems else "COVERAGE" if coverage else "PASS"
    out = ["## P2-08 trial verdict" + ("" if battery == BATTERY else f" ({battery})"), "",
           f"**{word}**: {sum(approved_n.values())} approved-CPU draw(s), "
           f"{sum(r[4] == 'refused' for r in rows)} refused, {len(rows)} draw(s) in attempt {attempt}.", ""]
    if word == "COVERAGE":
        out += ["COVERAGE is not a failure: no approved draw failed, but a group has fewer than "
                f"{MIN_APPROVED} approved-CPU draws. Dispatch the trial again.", ""]
    out += [
           "### Groups", "", "| Group | Parts | Approved | Passed | Identical outputs |", "|---|---|---|---|---|"]
    for g in groups:
        passed = len(approved_by_group[g])
        out.append(f"| {g} | {' '.join(expect['groups'][g])} | {approved_n[g]} | {passed} | {same[g]} |")
    out += ["", "### Draws", "", "| Group | OS | Draw | CPU | Result | Job |", "|---|---|---|---|---|---|"]
    out += [f"| {g} | {o} | {d} | {cpu} | {state} | {conclusion} |" for g, o, d, cpu, state, conclusion in rows]
    if expect.get("harness_code"):
        n = sum(bool(s.get("any_error")) for part in expect["parts"].values() for s in part.values())
        out += ["", f"### ANY_ERROR_SPECS {n} (records whose outcome TRIAL_EXPECT leaves open)", ""] + soft_lines
    # R27: a part is timed only from the approved draws that passed of its OWN group (a job of another group skips that part's step, and
    # the skipped step's times are ignored); every part of TRIAL_EXPECT is listed, one without such a draw with 0 draws and no min or max
    seconds = {p: [] for g in groups for p in expect["groups"][g]}  # part -> [(seconds, label)]
    for g in groups:
        own = set(expect["groups"][g])
        for (o, d, gg), parts in sorted(steps_of.items()):
            if gg == g and any(label == f"{o} draw {d} group {g}" for label, _ in approved_by_group[g]):
                for part, sec in parts.items():
                    if part in own:
                        seconds[part].append((sec, f"{o} draw {d}"))
    if any(seconds.values()):                                      # no step time at all (a listing without steps): no table
        out += ["", "### Seconds per MATLAB step (wall time of the whole part, from the provider's step times; approved draws that passed, "
                "of the part's own group)", "",
                "| Part | Draws | Min s | Max s | Slowest draw |", "|---|---|---|---|---|"]
        timed = [(p, v) for p, v in seconds.items() if v]
        for part, vals in sorted(timed, key=lambda kv: -max(v[0] for v in kv[1])):
            out.append(f"| {part} | {len(vals)} | {min(v[0] for v in vals)} | {max(v[0] for v in vals)} | {max(vals)[1]} |")
        for part in [p for p, v in seconds.items() if not v]:
            out.append(f"| {part} | 0 | - | - | - |")
    if coverage:
        out += ["", "### COVERAGE (not a failure)", ""] + [f"- COVERAGE: {c}" for c in coverage]
    if problems:
        out += ["", "### Why it failed", ""] + [f"- {p}" for p in problems]
    return problems, coverage, "\n".join(out) + "\n"


def main(argv):
    if argv[:1] == ["fetch-list"] and len(argv) in (4, 5):
        _, artifacts_file, run, attempt = argv[:4]
        pattern = draw_record_re(battery_of({"battery": argv[4]}) if len(argv) == 5 else BATTERY)
        for artifact in jsonl(artifacts_file):
            name = artifact.get("name") if isinstance(artifact, dict) else None
            match = pattern.fullmatch(name) if isinstance(name, str) else None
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
        problems, coverage, text = judge(jobs_file, artifacts_file, zips, run, attempt, sha, result, expect)
        print(text)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a") as fh:
                fh.write(text)
        for p in problems:
            print(f"::error title=P2-08 trial verdict::{p}")
        for c in coverage:
            print(f"::error title=P2-08 trial COVERAGE::{c}")
        print("TRIAL_VERDICT_FAIL" if problems else "TRIAL_VERDICT_COVERAGE" if coverage else "TRIAL_VERDICT_PASS")
        return 1 if problems else 3 if coverage else 0
    if len(argv) == 6 and argv[2] == "--group" and argv[4] == "--late":
        expect = json.loads(pathlib.Path(argv[1]).read_text())
        if battery_of(expect) != "p213" or argv[3] not in expect["groups"]:
            raise ValueError("--late is for group a of the battery p213")
        problems, rows = check_p213(argv[0], argv[5], expect)
        sys.stdout.write(render_check(argv[3], problems, rows))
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
        if battery_of(expect) == "p207d":
            problems, rows, lines = check_p207d(results, expect, group)
            sys.stdout.write(render_check(group, problems, rows, lines))
            return 1 if problems else 0
        noted, lines = [], []
        problems, rows = check(results, expect, group, noted, lines)
        as_read = ["", f"AS_READ ({len(noted)}: recorded as MATLAB wrote it, allowed in a record TRIAL_EXPECT marks as_read, not a fault)"] \
            + [f"- {n}" for n in noted] if noted else []
        text = render_check(group, problems, rows, lines + as_read + seconds_lines(results, expect, group))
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
