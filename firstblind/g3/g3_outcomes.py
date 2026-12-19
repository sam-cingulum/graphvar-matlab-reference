"""Each job's outcome in a G3 firstblind (or kit smoke, or timing smoke) draw. Python 3 stdlib; python3 -I -B.

usage: g3_outcomes.py KIT RESULTS OUT [--registered FILE]
       g3_outcomes.py check KIT [--registered FILE]
       g3_outcomes.py plan JOBS.jsonl ARTIFACTS.jsonl ZIPS RUN ATTEMPT SHA OUT.json
       g3_outcomes.py register KIT PLAN.json OUT.json <os>/<draw>=OBSERVED.tsv [<os>/<draw>=OBSERVED.tsv ...]
  KIT      the generated g3 kit (jobs.json and expect.json are read)
  RESULTS  the clean run's tree (g3_<part>.jsonl, g3_env.jsonl, blobs/)
  OUT      results/session: writes OUT/timing/outcomes.tsv and OUT/timing/observed.tsv
  --registered FILE  firstblind/g3/TIMING_OUTCOMES.json, the outcomes the timing smoke registered (and TIMING_RUN.json beside it, which must name this very file by sha256). A kit of the
           profile g3 (the kit smoke and the holdout) REQUIRES it; the timing and dev profiles do not take it. An entry that is
           empty, has a class other than finish or prefix, or names a job that is not a matlab job of the kit is an error.
  check    compute every matlab job's expectation and stop on the first that cannot be exact (the workflow runs it right after
           the kit is built, before any MATLAB step)
  plan     write PLAN.json, the timing run's draw record: run id, attempt, head sha, and per draw its OS, number, job result, CPU
           (null for a refused CPU), gate close line and the sha256 of its timing/observed.tsv, all read from the draw record
           archives fetched through the run API (each archive is checked against the provider's digest by gate/run_verdict.py's
           own functions, which this loads from the repository)
  register write OUT.json from the timing run's PLAN.json and one observed.tsv for EACH approved draw, named <os>/<draw>=FILE
           (an approved draw: its CPU is 7763 or 9V45). Both OSes need at least 12 approved draws, each draw's job must have
           ended success and closed the gate GRAPH_GATE_PASS, and the files must be exactly the approved draws: a draw with no
           file (LOST), a file for a draw that is not approved or not in the plan, the same draw or the same file twice, a file
           whose sha256 is not the one the plan holds for that draw, or a path that cannot be read refuses to write OUT.json and
           says why; the lead decides, never a partial registration. (The draws run one kit, so a draw's observed.tsv may be
           byte-identical to another's: the files are told apart by draw and by path, not by their bytes.)
           OUT.json stays the bare {job id: {class, identifier, dialog, k, k_prime}} that make_input.py and the private scorer read
           (the jobs whose outcome the random networks decide, class open, and the prefix jobs without a registered identifier);
           the run that registered them goes to TIMING_RUN.json beside it: {format, run, head_sha, draws: [{os, draw, cpu,
           observed_sha256}], outcomes_sha256}. A job is registered only if its outcome, identifier and dialog are identical in
           every approved draw on both OSes; any disagreement (or a job missing, EMPTY or not RETURNED/REFUSED in a draw) refuses to
           write OUT.json and lists the jobs.

outcomes.tsv is the case-outcome table gate/run_verdict.py --outcomes judges (header atlas, step, file, case, expect,
outcome, words, identifier, message; atlas is "g3", step the part, file the part's record file, case the job id, words the
number of fields of the record's outputs). It is read from each record itself, never from a word:

  RETURNED    "error" is empty (absent, null, [] or "") and "outputs" is a non-empty object
  REFUSED     "error" is set; its identifier and message are kept
  EMPTY       "error" is empty and there are no outputs
  UNREADABLE  a line that is not a JSON object with a case, or a record whose part is not job (fn in the fn file)
  MISSING     an expected job has no record (a begin record with no record after it, a crash mid-job, is the same)
  DUPLICATE   a job with two records
  UNEXPECTED  a record the kit does not list for the file, a job of mode engine-only that the driver wrote, or a count
              of env or inj records that is not ENV_RECORDS and INJ_RECORDS

What each job is expected to do comes from the kit's expect.json (and, for the profile g3, TIMING_OUTCOMES.json):

  profile timing, dev   class finish: RETURNED; class prefix with an identifier: REFUSED:<identifier>; any other class
                        (open, a prefix without identifier): ANY, decided by the random networks' values; the timing smoke
                        shows it (never by words). ANY never accepts EMPTY (no error and no outputs): that row is UNEXPECTED.
  profile g3            NO ANY. A job with a registered outcome (TIMING_OUTCOMES.json): REFUSED:<identifier> when it names one,
                        otherwise RETURNED. A job without one: class finish RETURNED, class prefix with an identifier
                        REFUSED:<identifier>, and anything else (class open, a prefix without identifier) is an error. A job
                        missing from expect.json, a class that is not finish, prefix or open, or an identifier outside
                        [A-Za-z0-9_.:-] is an error in every profile, never ANY. R29 (a job whose exclusions hold it: M76 or M77
                        in it): an exact RETURNED, or an exact REFUSED:MATLAB:badsubscript, becomes RETURNED|REFUSED:MATLAB:badsubscript,
                        which the run verdict passes for a RETURNED case and for a case REFUSED with exactly MATLAB:badsubscript
                        (P2-11 section 8 ruling 3: value-dependent there, outside the claim), and nothing else. Only here.
  mode engine-only      no record at all (the driver skips it: no begin record and no job record)
  the timing profile's part fn: RETURNED for each call listed in the part's "calls"
  env and inj (g3_env.jsonl)  ANY for each record present; the scorer holds the ids and the proofs to the pinned list

The run verdict fails a draw with any MISSING, UNEXPECTED, DUPLICATE or UNREADABLE row and any RETURNED expectation that was
not met. observed.tsv (timing smoke use: what an open job did) holds, per job record: part, job, outcome, identifier, the
counts [k, k'] (record field counts, under notes or at the top level), the titles of the dialogs it stopped at, the job's
item-e totals (the record's item_e: wrapper name to number of entries, P2-11 section 3.6 item 4, for K8) and every
si1_nan_extra value found in the record's notes (section 3.6 item 7, for K7), all read from the record; blank where the
record has no such field. It carries no word.
"""
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import sys

sys.dont_write_bytecode = True
HEADER = ("atlas", "step", "file", "case", "expect", "outcome", "words", "identifier", "message")
OBSERVED = ("part", "job", "outcome", "identifier", "counts", "dialogs", "item_e", "si1_nan_extra")
OUTCOMES = ("RETURNED", "REFUSED", "EMPTY", "UNREADABLE", "MISSING", "UNEXPECTED", "DUPLICATE")
ENV_RECORDS, INJ_RECORDS = 3, 76        # drivers/g3/part_env.m: g3-env0, envB, envW; 42 cl + 11 swp + 23 h3
ATLAS = "g3"


def clean(text, n=160):
    return re.sub(r"[\t\r\n]+", " ", str(text)).strip()[:n]


def is_empty(x):
    return x is None or x == "" or x == [] or x == {}


def classify(rec):
    """(outcome, words, identifier, message) of one case record."""
    err = rec.get("error")
    if not is_empty(err):
        ident = err.get("identifier", "") if isinstance(err, dict) else ""
        msg = err.get("message", "") if isinstance(err, dict) else str(err)
        return "REFUSED", 0, clean(ident, 80), clean(msg)
    out = rec.get("outputs")
    if isinstance(out, dict) and out:
        return "RETURNED", len(out), "", ""
    return "EMPTY", 0, "", ""


def field(rec, key):
    """A record field: under "notes", else at the top level (the audit's rule)."""
    n = rec.get("notes")
    if isinstance(n, dict) and key in n:
        return n[key]
    return rec.get(key)


def find_key(x, key, found, depth=0):
    """Every value of `key` in nested dicts and lists (to a bounded depth): the SI1 NaN counts. Called on a record's notes only."""
    if depth > 6:
        return
    if isinstance(x, dict):
        for k, v in x.items():
            if k == key and isinstance(v, (int, float)) and not isinstance(v, bool):
                found.append(v)
            else:
                find_key(v, key, found, depth + 1)
    elif isinstance(x, list):
        for v in x:
            find_key(v, key, found, depth + 1)


def read_records(path):
    """(records in file order, unreadable line numbers); begin records are returned too. A file that is absent: None."""
    if not path.is_file():
        return None, []
    recs, bad = [], []
    for i, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            bad.append(i)
            continue
        if isinstance(r, dict) and isinstance(r.get("case"), str):
            recs.append(r)
        else:
            bad.append(i)
    return recs, bad


class OutcomeError(Exception):
    """A kit or registration that cannot give an exact expectation: never read as ANY."""


IDENTIFIER = re.compile(r"[A-Za-z0-9_.:-]+")
CLASSES = ("finish", "prefix", "open")
MODES = ("matlab", "engine-only")
OSES = ("ubuntu-22.04", "ubuntu-24.04")
REGISTERED_CLASSES = ("finish", "prefix")                   # what register writes: an exact outcome, never open
REGISTERED_KEYS = ("class", "identifier", "dialog", "k", "k_prime")
RUN_FORMAT = "g3-timing-run-v1"                             # TIMING_RUN.json, beside TIMING_OUTCOMES.json
RUN_FILE = "TIMING_RUN.json"
PLAN_FORMAT = "g3-timing-plan-v1"                           # the timing run's draw record (the plan subcommand)
MIN_DRAWS = 12                                              # approved draws per OS the registration needs
CPUS = ("7763", "9V45")
HEX40, HEX64 = re.compile(r"[0-9a-f]{40}"), re.compile(r"[0-9a-f]{64}")
APPROVED = re.compile(r"AMD EPYC (7763|9V45)( [A-Za-z0-9-]+)*")


def valid_identifier(x):
    return isinstance(x, str) and IDENTIFIER.fullmatch(x) is not None


def job_mode(j):
    """A job's mode of jobs.json: matlab or engine-only. A job with no mode, or another mode, raises: every real kit carries
    one and neither is a safe default (words.py and the scorer's strict_audit.job_mode read it the same way)."""
    mode = j.get("mode") if isinstance(j, dict) else None
    if mode not in MODES:
        raise OutcomeError(f"job {j.get('id') if isinstance(j, dict) else str(j)[:40]}: mode {mode!r} is not one of {MODES}")
    return mode


def check_registered_entry(job_id, reg):
    """A registered outcome must be a non-empty object with a class of finish or prefix, a valid identifier only on a prefix, and
    no other key than register writes. Never read an empty or unknown entry as RETURNED, never ignore it."""
    if not isinstance(reg, dict) or not reg:
        raise OutcomeError(f"{job_id}: its registered outcome is {'empty' if reg == {} else 'not an object'}")
    if reg.get("class") not in REGISTERED_CLASSES:
        raise OutcomeError(f"{job_id}: registered class {reg.get('class')!r} is not one of {REGISTERED_CLASSES}")
    extra = sorted(set(reg) - set(REGISTERED_KEYS))
    if extra:
        raise OutcomeError(f"{job_id}: registered outcome has unknown key(s) {extra}")
    rid = reg.get("identifier")
    if rid is not None and not valid_identifier(rid):
        raise OutcomeError(f"{job_id}: registered identifier {rid!r} is outside [A-Za-z0-9_.:-]")
    if rid is not None and reg["class"] != "prefix":
        raise OutcomeError(f"{job_id}: a registered identifier on class {reg['class']!r}")


R29_EITHER = "RETURNED|REFUSED:MATLAB:badsubscript"         # gate/run_verdict.py EITHER_R29: the token it accepts
R29_IDENTIFIER = "MATLAB:badsubscript"


def r29_widen(exact_expectation, exclusions):
    """P2-11 section 8 ruling 3: a job whose kit exclusions hold R29 (M76 or M77 in it) has a value-dependent
    MATLAB:badsubscript outside the claim. At the smoke and the holdout (exact) it accepts its exact RETURNED, or a
    REFUSED:MATLAB:badsubscript, and nothing else. A job without R29, and an exact expectation other than RETURNED or
    REFUSED:MATLAB:badsubscript (it would need a third accepted outcome), keeps the exact one."""
    if "R29" in (exclusions or ()) and exact_expectation in ("RETURNED", "REFUSED:" + R29_IDENTIFIER):
        return R29_EITHER
    return exact_expectation


def expectation(job_id, expect, registered=None, exact=False, exclusions=()):
    """The table's expect value for a matlab job: RETURNED, ANY (not when exact), REFUSED:<identifier> or, when exact and the
    job's exclusions hold R29, R29_EITHER (RETURNED|REFUSED:MATLAB:badsubscript). Raises OutcomeError for a job missing from
    expect.json, an unknown class, a bad identifier, a bad registered entry and (exact) a job with no exact outcome."""
    ex = expect.get(job_id)
    if not isinstance(ex, dict):
        raise OutcomeError(f"{job_id}: not in expect.json")
    cls, ident = ex.get("class"), ex.get("identifier")
    if cls not in CLASSES:
        raise OutcomeError(f"{job_id}: class {cls!r} is not one of {CLASSES}")
    if ident is not None and not valid_identifier(ident):
        raise OutcomeError(f"{job_id}: identifier {ident!r} is outside [A-Za-z0-9_.:-]")
    if exact:
        reg = (registered or {}).get(job_id)
        if job_id in (registered or {}):
            check_registered_entry(job_id, reg)
            rid = reg.get("identifier")
            return r29_widen("REFUSED:" + rid if rid else "RETURNED", exclusions)
        if cls == "finish":
            return r29_widen("RETURNED", exclusions)
        if cls == "prefix" and ident:
            return r29_widen("REFUSED:" + ident, exclusions)
        raise OutcomeError(f"{job_id}: class {cls}{'' if cls == 'open' else ' without an identifier'} has no registered outcome "
                           f"(TIMING_OUTCOMES.json); the kit smoke and the holdout have no ANY")
    if cls == "finish":
        return "RETURNED"
    if cls == "prefix" and ident:
        return "REFUSED:" + ident
    return "ANY"


def any_not_empty(expect, outcome, words, ident, msg):
    """(outcome, words, identifier, message): an ANY job that is EMPTY (no error and no outputs) is UNEXPECTED."""
    if expect == "ANY" and outcome == "EMPTY":
        return "UNEXPECTED", words, ident, "EMPTY: neither an error nor outputs, which an ANY job may not be"
    return outcome, words, ident, msg


def judge_part(part, cases, expect, recs, bad, file, kind):
    """Rows and observed lines of one part file. cases: the ids the part runs (in order); expect: {id: expectation};
    kind: the record part the file's records must carry ("job", "fn")."""
    rows, observed = [], []
    row = lambda case, exp, outcome, words=0, ident="", msg="": rows.append(  # noqa: E731
        (ATLAS, part, file, case, exp, outcome, words, ident, msg))
    if recs is None:
        for c in cases:
            row(c, expect[c], "MISSING", msg="no record file")
        return rows, observed
    for n in bad:
        row(f"line-{n}", "-", "UNREADABLE", msg="not a JSON object with a case")
    seen = {}
    for r in recs:
        if r.get("part") == "begin":
            continue
        c = r["case"]
        if r.get("part") != kind:
            row(clean(c, 80), "-", "UNREADABLE", msg=f"part {clean(r.get('part'), 20)!r}, not {kind!r}")
            continue
        if c not in expect:
            row(clean(c, 80), "-", "UNEXPECTED", msg="a record the kit does not list for this file")
            continue
        if c in seen:
            row(c, expect[c], "DUPLICATE", msg="a second record")
            continue
        seen[c] = r
    for c in cases:
        r = seen.get(c)
        if r is None:
            row(c, expect[c], "MISSING", msg="no record (a begin record alone is a crash)" if any(
                x.get("case") == c + "-begin" for x in recs) else "no record")
            continue
        outcome, words, ident, msg = any_not_empty(expect[c], *classify(r))
        row(c, expect[c], outcome, words, ident, msg)
        counts = field(r, "counts")
        dialogs = field(r, "dialogs")
        titles = [d.get("title", "") for d in dialogs if isinstance(d, dict)] if isinstance(dialogs, list) else []
        item_e = field(r, "item_e")
        si1 = []
        find_key(r.get("notes"), "si1_nan_extra", si1)
        observed.append((part, c, outcome, ident, json.dumps(counts, separators=(",", ":")) if counts is not None else "",
                         "|".join(clean(t, 80) for t in titles),
                         json.dumps(item_e, separators=(",", ":"), sort_keys=True) if isinstance(item_e, dict) else "",
                         json.dumps(si1, separators=(",", ":")) if si1 else ""))
    return rows, observed


def judge_env(results):
    rows = []
    file = "g3_env.jsonl"
    recs, bad = read_records(results / file)
    row = lambda case, exp, outcome, words=0, ident="", msg="": rows.append(  # noqa: E731
        (ATLAS, "env", file, case, exp, outcome, words, ident, msg))
    if recs is None:
        row("g3_env", "RETURNED", "MISSING", msg="no record file")
        return rows
    for n in bad:
        row(f"line-{n}", "-", "UNREADABLE", msg="not a JSON object with a case")
    counts = {"env": 0, "inj": 0}
    seen = set()
    for r in recs:
        kind = r.get("part")
        if kind not in counts:
            row(clean(r["case"], 80), "-", "UNEXPECTED", msg=f"part {clean(kind, 20)!r}, only env and inj belong here")
            continue
        if r["case"] in seen:
            row(clean(r["case"], 80), "ANY", "DUPLICATE", msg="a second record")
            continue
        seen.add(r["case"])
        counts[kind] += 1
        outcome, words, ident, msg = any_not_empty("ANY", *classify(r))
        row(clean(r["case"], 80), "ANY", outcome, words, ident, msg)
    for kind, want in (("env", ENV_RECORDS), ("inj", INJ_RECORDS)):
        if counts[kind] != want:
            row(f"{kind}-records", "-", "UNEXPECTED", counts[kind], msg=f"{counts[kind]} {kind} record(s), the driver writes {want}")
    return rows


def read_json(path, what):
    """The JSON of a file, or an OutcomeError that names it (a missing or unreadable path, or text that is not JSON)."""
    try:
        return json.loads(pathlib.Path(path).read_text())
    except (OSError, ValueError) as exc:
        raise OutcomeError(f"{what} {path}: cannot be read ({type(exc).__name__}: {str(exc)[:120]})") from None


STATES = ("approved", "refused CPU", "NO RECORD", "BAD RECORD")
PLAN_KEYS = ("os", "draw", "job", "state", "cpu", "gate_close", "observed_sha256")


def draw_key(d, what):
    if not isinstance(d, dict) or d.get("os") not in OSES or not isinstance(d.get("draw"), int) or isinstance(d.get("draw"), bool) \
            or d["draw"] < 1:
        raise OutcomeError(f"{what}: a draw row has no os and draw number: {str(d)[:100]}")
    return d["os"], d["draw"]


def read_registered_draws(doc):
    """[(os, draw, cpu, observed_sha256)] of TIMING_RUN.json: the approved draws, each with a CPU and the sha256 of its
    observed.tsv."""
    if not isinstance(doc.get("draws"), list):
        raise OutcomeError("TIMING_RUN.json: draws is not a list")
    out, seen = [], set()
    for d in doc["draws"]:
        key = draw_key(d, "TIMING_RUN.json")
        if sorted(d) != sorted(("os", "draw", "cpu", "observed_sha256")) or d["cpu"] not in CPUS \
                or not (isinstance(d["observed_sha256"], str) and HEX64.fullmatch(d["observed_sha256"])):
            raise OutcomeError(f"TIMING_RUN.json: draw {key[0]}/{key[1]} is not {{os, draw, cpu, observed_sha256}} of an approved draw")
        if key in seen:
            raise OutcomeError(f"TIMING_RUN.json: draw {key[0]}/{key[1]} twice")
        seen.add(key)
        out.append((*key, d["cpu"], d["observed_sha256"]))
    return out


def read_plan(path):
    """(plan doc, {(os, draw): row}) of the timing run's draw record (the plan subcommand writes it), validated."""
    doc = read_json(path, "plan")
    if not isinstance(doc, dict) or doc.get("format") != PLAN_FORMAT:
        raise OutcomeError(f"plan {path} is not an object of format {PLAN_FORMAT!r}")
    if not (isinstance(doc.get("run"), int) and not isinstance(doc.get("run"), bool) and doc["run"] > 0
            and isinstance(doc.get("attempt"), int) and not isinstance(doc.get("attempt"), bool) and doc["attempt"] > 0
            and isinstance(doc.get("head_sha"), str) and HEX40.fullmatch(doc["head_sha"])
            and isinstance(doc.get("draws"), list)):
        raise OutcomeError(f"plan {path}: run, attempt, head_sha or draws is malformed")
    rows = {}
    for d in doc["draws"]:
        key = draw_key(d, "plan")
        if sorted(d) != sorted(PLAN_KEYS) or d["state"] not in STATES:
            raise OutcomeError(f"plan: draw {key[0]}/{key[1]} is not {{{', '.join(PLAN_KEYS)}}} with a state of {STATES}")
        if (d["state"] == "approved") != (d["cpu"] in CPUS) or (d["cpu"] is not None and d["cpu"] not in CPUS):
            raise OutcomeError(f"plan: draw {key[0]}/{key[1]}: state {d['state']!r} with cpu {d['cpu']!r}")
        sha = d["observed_sha256"]
        if sha is not None and not (isinstance(sha, str) and HEX64.fullmatch(sha)):
            raise OutcomeError(f"plan: draw {key[0]}/{key[1]}: observed_sha256 is not a sha256")
        if key in rows:
            raise OutcomeError(f"plan: draw {key[0]}/{key[1]} twice")
        rows[key] = d
    return doc, rows


def read_registered(path, kit_jobs):
    """The registered outcomes {job id: entry} of TIMING_OUTCOMES.json, validated against kit_jobs ({job id: mode}), and the run
    that registered them: TIMING_RUN.json beside it (run id, head sha, at least MIN_DRAWS approved draws per OS each with its
    observed.tsv sha256, and the sha256 of TIMING_OUTCOMES.json itself). The outcomes file stays the bare {job id: entry} that
    make_input.py and the private scorer read, byte for byte the same in both repositories. An entry that is empty, of an unknown
    class or for a job that is not a matlab job of the kit is an OutcomeError."""
    path = pathlib.Path(path)
    outcomes = read_json(path, "TIMING_OUTCOMES.json")
    if not isinstance(outcomes, dict):
        raise OutcomeError("TIMING_OUTCOMES.json is not an object")
    for job_id, entry in outcomes.items():
        if job_id not in kit_jobs:
            raise OutcomeError(f"{job_id}: registered, but not a job of this kit")
        if kit_jobs[job_id] != "matlab":
            raise OutcomeError(f"{job_id}: registered, but it is an engine-only job (MATLAB never runs it)")
        check_registered_entry(job_id, entry)
    doc = read_json(path.with_name(RUN_FILE), RUN_FILE)
    if not isinstance(doc, dict) or doc.get("format") != RUN_FORMAT:
        raise OutcomeError(f"{RUN_FILE} is not an object of format {RUN_FORMAT!r}")
    if sorted(doc) != sorted(("format", "run", "head_sha", "draws", "outcomes_sha256")):
        raise OutcomeError(f"{RUN_FILE} has the keys {sorted(doc)}, not format, run, head_sha, draws, outcomes_sha256")
    if not (isinstance(doc["run"], int) and not isinstance(doc["run"], bool) and doc["run"] > 0
            and isinstance(doc["head_sha"], str) and HEX40.fullmatch(doc["head_sha"])):
        raise OutcomeError(f"{RUN_FILE}: run or head_sha is malformed")
    draws = read_registered_draws(doc)
    for os_ in OSES:
        n = sum(1 for o, *_ in draws if o == os_)
        if n < MIN_DRAWS:
            raise OutcomeError(f"{RUN_FILE}: {os_} has {n} approved draw(s), fewer than {MIN_DRAWS}")
    if doc["outcomes_sha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
        raise OutcomeError(f"TIMING_OUTCOMES.json is not the file {RUN_FILE} was written for (sha256 differs)")
    return outcomes


def load_kit(kit, registered_path):
    """(jobs doc, expect, registered, exact) of a kit. exact: the profile g3, which requires the registered outcomes."""
    kit = pathlib.Path(kit)
    jobs_doc = read_json(kit / "jobs.json", "kit")
    expect = read_json(kit / "expect.json", "kit")
    modes = {j["id"]: job_mode(j) for j in jobs_doc["jobs"]}
    exact = jobs_doc.get("profile") == "g3"
    registered = None
    if exact:
        if registered_path is None:
            raise OutcomeError("the kit is of the profile g3: it needs --registered firstblind/g3/TIMING_OUTCOMES.json "
                               "(the timing smoke's registered outcomes); there is no ANY here")
        registered = read_registered(registered_path, modes)
    elif registered_path is not None:
        raise OutcomeError(f"--registered is for the profile g3, not {jobs_doc.get('profile')!r}")
    return jobs_doc, expect, registered, exact


def kit_expectations(jobs_doc, expect, registered, exact):
    """{matlab job id: expectation}, OutcomeError on the first job that cannot have an exact one."""
    out = {}
    for j in jobs_doc["jobs"]:
        if job_mode(j) == "matlab":
            out[j["id"]] = expectation(j["id"], expect, registered, exact, j.get("exclusions") or ())
    return out


def run(kit, results, registered_path=None):
    kit, results = pathlib.Path(kit), pathlib.Path(results)
    jobs_doc, expect, registered, exact = load_kit(kit, registered_path)
    jobs = {j["id"]: j for j in jobs_doc["jobs"]}
    expectations = kit_expectations(jobs_doc, expect, registered, exact)
    rows, observed = [], []
    for part in jobs_doc["parts"]:
        name = part["name"]
        file = f"g3_{name}.jsonl"
        if name in ("env", "inj"):
            if name == "env":
                rows += judge_env(results)
            continue
        if name == "fn":
            calls = list(part.get("calls", []))
            recs, bad = read_records(results / file)
            r, o = judge_part(name, calls, {c: "RETURNED" for c in calls}, recs, bad, file, "fn")
            rows += r
            observed += o
            continue
        matlab = [j for j in part["jobs"] if job_mode(jobs[j]) == "matlab"]
        skipped = [j for j in part["jobs"] if j not in matlab]
        exp = {j: expectations[j] for j in matlab}
        recs, bad = read_records(results / file)
        if not matlab:
            if recs:                                    # every job engine-only: the driver wrote nothing for them
                for c in sorted({x["case"] for x in recs}):
                    rows.append((ATLAS, name, file, clean(c, 80), "-", "UNEXPECTED", 0, "",
                                 "the part has only engine-only jobs, the driver writes no record"))
            continue
        r, o = judge_part(name, matlab, exp, recs, bad, file, "job")
        for c in skipped:
            for x in recs or []:
                if x["case"] in (c, c + "-begin"):
                    r.append((ATLAS, name, file, c, "-", "UNEXPECTED", 0, "", "an engine-only job the driver wrote"))
                    break
        rows += r
        observed += o
    return rows, observed



TIMING_MEMBERS = ("cpu.txt", "refused.txt", "gate/gate_open.txt", "gate/gate_close.txt", "pair/pair_verdict.txt",
                  "pair/side_effects.txt", "timing/clean.tsv", "timing/probed.tsv", "timing/outputs.tsv", "timing/outcomes.tsv",
                  "timing/observed.tsv", "timing/steps.tsv", "timing/matlab_orphans.tsv")     # what ref-g3-timing.yml uploads in a draw record


def load_run_verdict():
    """gate/run_verdict.py of this repository (its archive and digest checks are the ones the run verdict uses)."""
    path = pathlib.Path(__file__).resolve().parents[2] / "gate" / "run_verdict.py"
    spec = importlib.util.spec_from_file_location("run_verdict", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_plan(jobs_file, artifacts_file, zips, run, attempt, sha):
    """The timing run's draw record: one row per draw job of the attempt, from the provider's job and artifact listings and the
    draw-record archives (each checked against the provider's digest, the run and the commit by gate/run_verdict.py)."""
    rv = load_run_verdict()
    if not (run.isdigit() and attempt.isdigit() and int(run) > 0 and int(attempt) > 0 and HEX40.fullmatch(sha)):
        raise OutcomeError("plan: RUN and ATTEMPT are positive integers and SHA is 40 lower-case hex digits")
    try:
        draws = {}
        for job in rv.jsonl(jobs_file):
            m = rv.JOB.fullmatch(job.get("name") or "")
            if m:
                if (m[1], int(m[2])) in draws:
                    raise OutcomeError(f"plan: two jobs for {m[1]} draw {m[2]}")
                draws[(m[1], int(m[2]))] = job.get("conclusion")
        listed = rv.this_attempt(rv.jsonl(artifacts_file), run, attempt, sha)
    except (rv.VerdictError, OSError, ValueError) as exc:
        raise OutcomeError(f"plan: {exc}") from None
    if not draws:
        raise OutcomeError("plan: no reference draws in this attempt")
    known = {f"draw-{o}-{d}-a{attempt}" for o, d in draws}
    if set(listed) - known:
        raise OutcomeError(f"plan: draw record(s) {sorted(set(listed) - known)} match no draw of this attempt")
    rows = []
    for (o, d), conclusion in sorted(draws.items()):
        name = f"draw-{o}-{d}-a{attempt}"
        row = {"os": o, "draw": d, "job": conclusion, "state": "NO RECORD", "cpu": None, "gate_close": None, "observed_sha256": None}
        rows.append(row)
        if name not in listed:
            continue
        try:
            rec = rv.read_archive(pathlib.Path(zips) / f"{name}.zip", listed[name][1], set(TIMING_MEMBERS))
        except (rv.VerdictError, OSError) as exc:
            row["state"] = "BAD RECORD"
            print(f"  {o}/{d}: {exc}", file=sys.stderr)
            continue
        cpu = None
        for line in rec.get("cpu.txt", b"").decode("utf-8", errors="replace").splitlines():
            if line.startswith("CPU approved: "):
                cpu = line[len("CPU approved: "):].strip()
        refused = (rv.first_line(rec.get("refused.txt")) or "").startswith("REFUSED\t")
        m = APPROVED.fullmatch(cpu or "")
        if refused and cpu is None:
            row["state"] = "refused CPU"
        elif refused or m is None:
            row["state"] = "BAD RECORD"
        else:
            row.update(state="approved", cpu=m[1], gate_close=rv.first_line(rec.get("gate/gate_close.txt")))
            if "timing/observed.tsv" in rec:
                row["observed_sha256"] = hashlib.sha256(rec["timing/observed.tsv"]).hexdigest()
    return {"format": PLAN_FORMAT, "run": int(run), "attempt": int(attempt), "head_sha": sha, "draws": rows}


def parse_draw_label(text):
    m = re.fullmatch(r"(ubuntu-[0-9]{2}\.[0-9]{2})/([1-9][0-9]{0,2})", text)
    if not m or m[1] not in OSES:
        raise OutcomeError(f"{text!r} is not <os>/<draw> with os one of {OSES}")
    return m[1], int(m[2])


def register(kit, plan_path, observed_files):
    """({outcomes: the text of TIMING_OUTCOMES.json, run: the TIMING_RUN.json document} or None, problems) from the timing run's plan record and the observed.tsv of every approved
    draw. observed_files: [((os, draw), path)]. The files must be exactly the approved draws of the plan; a job is registered
    only if its outcome, identifier and dialog are identical in every one of them, on both OSes."""
    kit = pathlib.Path(kit)
    jobs_doc = read_json(kit / "jobs.json", "kit")
    expect = read_json(kit / "expect.json", "kit")
    modes = {j["id"]: job_mode(j) for j in jobs_doc["jobs"]}
    plan, rows = read_plan(plan_path)
    problems = []
    approved = {k: r for k, r in rows.items() if r["state"] == "approved"}
    for (os_, d), r in sorted(rows.items()):
        if r["state"] in ("NO RECORD", "BAD RECORD"):
            problems.append(f"{os_}/{d}: {r['state']} (its job ended {r['job']}): a lost draw goes back to the lead, nothing is registered")
    for os_ in OSES:
        n = sum(1 for o, _ in approved if o == os_)
        if n < MIN_DRAWS:
            problems.append(f"{os_}: {n} approved draw(s), fewer than {MIN_DRAWS}")
    for (os_, d), r in sorted(approved.items()):
        if r["job"] != "success":
            problems.append(f"{os_}/{d}: approved CPU but its job ended {r['job']}, not success")
        if r["gate_close"] != "GRAPH_GATE_PASS":
            problems.append(f"{os_}/{d}: approved CPU but gate/gate_close.txt is {r['gate_close']!r}, not GRAPH_GATE_PASS")
        if r["observed_sha256"] is None:
            problems.append(f"{os_}/{d}: its record has no timing/observed.tsv")
    given, real = {}, {}
    for key, path in observed_files:
        label = f"{key[0]}/{key[1]}"
        if key in given:
            problems.append(f"{label}: given twice")
            continue
        if key not in rows:
            problems.append(f"{label}: not a draw of the plan (run {plan['run']})")
            continue
        if key not in approved:
            problems.append(f"{label}: not an approved draw ({rows[key]['state']}), a file for it is extra")
            continue
        try:
            data = pathlib.Path(path).read_bytes()
        except OSError as exc:
            problems.append(f"{label}: {path} cannot be read ({type(exc).__name__}: {exc.strerror or exc})")
            continue
        where = os.path.realpath(path)
        if where in real:
            problems.append(f"{label}: {path} is the same file as the one given for {real[where]}")
            continue
        real[where] = label
        given[key] = data
        if approved[key]["observed_sha256"] is not None and hashlib.sha256(data).hexdigest() != approved[key]["observed_sha256"]:
            problems.append(f"{label}: {path} is not the observed.tsv of this draw's record (sha256 differs from the plan's)")
    for os_, d in sorted(set(approved) - set(given)):
        problems.append(f"{os_}/{d}: approved draw with no observed.tsv given")
    if problems:
        return None, problems
    targets = [j["id"] for j in jobs_doc["jobs"] if modes[j["id"]] == "matlab"
               and (expect.get(j["id"], {}).get("class") == "open"
                    or (expect.get(j["id"], {}).get("class") == "prefix" and not expect[j["id"]].get("identifier")))]
    seen = {}                                   # job -> {(outcome, identifier, dialog): [draw labels]}
    counts = {}
    for (os_, d), data in sorted(given.items()):
        label = f"{os_}/{d}"
        lines = data.decode("utf-8", errors="replace").splitlines()
        if not lines or lines[0].split("\t") != list(OBSERVED):
            problems.append(f"{label}: not an observed.tsv")
            continue
        found = {}
        for line in lines[1:]:
            f = line.split("\t")
            if len(f) == len(OBSERVED):
                if f[1] in found:                      # the last row would silently win: never register on a table that says it twice
                    problems.append(f"{label}: job {clean(f[1], 80)} is on two lines of observed.tsv")
                    continue
                found[f[1]] = f
        for job in targets:
            f = found.get(job)
            if f is None:
                seen.setdefault(job, {}).setdefault(("MISSING", "", ""), []).append(label)
                continue
            outcome, ident, dialogs = f[2], f[3], sorted(set(x for x in f[5].split("|") if x))
            if outcome not in ("RETURNED", "REFUSED") or (outcome == "REFUSED" and not valid_identifier(ident)) or len(dialogs) > 1:
                outcome = f"{outcome} (not registerable)"
            seen.setdefault(job, {}).setdefault((outcome, ident, dialogs[0] if len(dialogs) == 1 else "|".join(dialogs)), []).append(label)
            try:
                counts.setdefault(job, set()).add(tuple(json.loads(f[4])) if f[4] else ())
            except ValueError:
                counts.setdefault(job, set()).add(("?",))
    out = {}
    for job in targets:
        variants = seen.get(job, {})
        if len(variants) != 1:
            problems.append(f"{job}: draws disagree: " + "; ".join(f"{o}{':' + i if i else ''}{' dialog ' + d if d else ''} in {len(w)} draw(s)"
                                                                    for (o, i, d), w in sorted(variants.items())))
            continue
        (outcome, ident, dialog), _ = next(iter(variants.items()))
        if outcome not in ("RETURNED", "REFUSED"):
            problems.append(f"{job}: {outcome} in every draw")
            continue
        entry = {"class": "prefix" if (outcome == "REFUSED" or dialog) else "finish"}
        if outcome == "REFUSED":
            entry["identifier"] = ident
        if dialog:
            entry["dialog"] = dialog
        ks = counts.get(job, set())
        if len(ks) == 1:
            k = next(iter(ks))
            if len(k) == 2 and all(isinstance(x, int) for x in k):
                entry["k"], entry["k_prime"] = k
        out[job] = entry
    if problems:
        return None, problems
    draws = [{"os": o, "draw": d, "cpu": approved[(o, d)]["cpu"], "observed_sha256": approved[(o, d)]["observed_sha256"]}
             for o, d in sorted(approved)]
    text = json.dumps(out, indent=1, sort_keys=True) + "\n"
    run_doc = {"format": RUN_FORMAT, "run": plan["run"], "head_sha": plan["head_sha"], "draws": draws,
               "outcomes_sha256": hashlib.sha256(text.encode()).hexdigest()}
    return {"outcomes": text, "run": run_doc}, []


def registered_texts(doc):
    """(the text of TIMING_OUTCOMES.json, the text of TIMING_RUN.json) of what register returned: the exact bytes it writes (and that
    g3_rederive.py compares with the committed files)."""
    return doc["outcomes"], json.dumps(doc["run"], indent=1, sort_keys=True) + "\n"


def main(argv):
    try:
        if argv[:1] == ["check"] and len(argv) in (2, 4) and (len(argv) == 2 or argv[2] == "--registered"):
            jobs_doc, expect, registered, exact = load_kit(argv[1], argv[3] if len(argv) == 4 else None)
            exps = kit_expectations(jobs_doc, expect, registered, exact)
            print(f"g3_outcomes: {len(exps)} matlab job(s), {'exact (no ANY)' if exact else 'ANY allowed'}: "
                  f"{sum(e == 'ANY' for e in exps.values())} ANY")
            return 0
        if argv[:1] == ["plan"] and len(argv) == 8:
            doc = build_plan(*argv[1:7])
            pathlib.Path(argv[7]).write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
            states = {}
            for r in doc["draws"]:
                states[r["state"]] = states.get(r["state"], 0) + 1
            print(f"g3_outcomes: plan of run {doc['run']} attempt {doc['attempt']}: " + ", ".join(f"{n} {s}" for s, n in sorted(states.items())))
            return 0
        if argv[:1] == ["register"] and len(argv) >= 5:
            files = []
            for a in argv[4:]:
                label, sep, path = a.partition("=")
                if not sep:
                    raise OutcomeError(f"{a!r} is not <os>/<draw>=<observed.tsv>")
                files.append((parse_draw_label(label), path))
            doc, problems = register(argv[1], argv[2], files)
            if problems:
                for p in problems:
                    print(f"  REFUSED {p}", file=sys.stderr)
                print(f"g3_outcomes: not registering: {len(problems)} problem(s); {argv[3]} not written", file=sys.stderr)
                return 1
            out = pathlib.Path(argv[3])
            outcomes_text, run_text = registered_texts(doc)
            out.write_text(outcomes_text)
            out.with_name(RUN_FILE).write_text(run_text)
            print(f"g3_outcomes: registered {len(json.loads(doc['outcomes']))} job(s) from {len(doc['run']['draws'])} approved "
                  f"draw(s) of run {doc['run']['run']} into {out} and {out.with_name(RUN_FILE)}")
            return 0
        registered = None
        if len(argv) == 5 and argv[3] == "--registered":
            registered, argv = argv[4], argv[:3]
        if len(argv) != 3:
            print(__doc__, file=sys.stderr)
            return 2
        kit, results, out = (pathlib.Path(a) for a in argv)
        rows, observed = run(kit, results, registered)
    except OutcomeError as exc:
        print(f"g3_outcomes: {exc}", file=sys.stderr)
        return 2
    (out / "timing").mkdir(parents=True, exist_ok=True)
    (out / "timing" / "outcomes.tsv").write_text(
        "\n".join(["\t".join(HEADER)] + ["\t".join(str(x) for x in r) for r in rows]) + "\n")
    (out / "timing" / "observed.tsv").write_text(
        "\n".join(["\t".join(OBSERVED)] + ["\t".join(str(x) for x in o) for o in observed]) + "\n")
    by = {}
    for r in rows:
        by.setdefault(r[1], {}).setdefault(r[5], 0)
        by[r[1]][r[5]] += 1
    for step, counts in by.items():
        print(f"G3O {step}: " + ", ".join(f"{c} {o}" for o, c in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
