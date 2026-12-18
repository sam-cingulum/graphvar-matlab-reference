"""Each job's outcome in a G3 firstblind (or kit smoke, or timing smoke) draw. Python 3 stdlib; python3 -I -B.

usage: g3_outcomes.py KIT RESULTS OUT [--registered FILE]
       g3_outcomes.py check KIT [--registered FILE]
       g3_outcomes.py register KIT OUT.json OS=OBSERVED.tsv [OS=OBSERVED.tsv ...]
  KIT      the generated g3 kit (jobs.json and expect.json are read)
  RESULTS  the clean run's tree (g3_<part>.jsonl, g3_env.jsonl, blobs/)
  OUT      results/session: writes OUT/timing/outcomes.tsv and OUT/timing/observed.tsv
  --registered FILE  firstblind/g3/TIMING_OUTCOMES.json, the outcomes the timing smoke registered. A kit of the profile g3 (the
           kit smoke and the holdout) REQUIRES it; the timing and dev profiles do not take it.
  check    compute every matlab job's expectation and stop on the first that cannot be exact (the workflow runs it right after
           the kit is built, before any MATLAB step)
  register write OUT.json, {job id: {class, identifier, dialog, k, k_prime}} for the jobs whose outcome the random networks
           decide (class open) and the prefix jobs without a registered identifier, from the observed.tsv of every approved
           timing draw (OS is ubuntu-22.04 or ubuntu-24.04; both must be given). A job is registered only if its outcome,
           identifier and dialog are identical in every draw on both OSes; any disagreement (or a job missing, EMPTY or not
           RETURNED/REFUSED in a draw) refuses to write OUT.json and lists the jobs: the lead decides, never a majority.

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
                        [A-Za-z0-9_.:-] is an error in every profile, never ANY.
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
import json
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


def valid_identifier(x):
    return isinstance(x, str) and IDENTIFIER.fullmatch(x) is not None


def expectation(job_id, expect, registered=None, exact=False):
    """The table's expect value for a matlab job: RETURNED, ANY (not when exact) or REFUSED:<identifier>. Raises OutcomeError
    for a job missing from expect.json, an unknown class, a bad identifier, and (exact) a job with no exact outcome."""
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
        if reg is not None:
            rid = reg.get("identifier") if isinstance(reg, dict) else None
            if isinstance(reg, dict) and rid is not None and not valid_identifier(rid):
                raise OutcomeError(f"{job_id}: registered identifier {rid!r} is outside [A-Za-z0-9_.:-]")
            if not isinstance(reg, dict):
                raise OutcomeError(f"{job_id}: its registered outcome is not an object")
            return "REFUSED:" + rid if rid else "RETURNED"
        if cls == "finish":
            return "RETURNED"
        if cls == "prefix" and ident:
            return "REFUSED:" + ident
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


def load_kit(kit, registered_path):
    """(jobs doc, expect, registered, exact) of a kit. exact: the profile g3, which requires the registered outcomes."""
    kit = pathlib.Path(kit)
    jobs_doc = json.loads((kit / "jobs.json").read_text())
    expect = json.loads((kit / "expect.json").read_text())
    exact = jobs_doc.get("profile") == "g3"
    registered = None
    if exact:
        if registered_path is None:
            raise OutcomeError("the kit is of the profile g3: it needs --registered firstblind/g3/TIMING_OUTCOMES.json "
                               "(the timing smoke's registered outcomes); there is no ANY here")
        registered = json.loads(pathlib.Path(registered_path).read_text())
        if not isinstance(registered, dict):
            raise OutcomeError("TIMING_OUTCOMES.json is not an object")
    elif registered_path is not None:
        raise OutcomeError(f"--registered is for the profile g3, not {jobs_doc.get('profile')!r}")
    return jobs_doc, expect, registered, exact


def kit_expectations(jobs_doc, expect, registered, exact):
    """{matlab job id: expectation}, OutcomeError on the first job that cannot have an exact one."""
    out = {}
    for j in jobs_doc["jobs"]:
        if j.get("mode", "matlab") != "engine-only":
            out[j["id"]] = expectation(j["id"], expect, registered, exact)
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
        matlab = [j for j in part["jobs"] if jobs[j].get("mode", "matlab") != "engine-only"]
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


OSES = ("ubuntu-22.04", "ubuntu-24.04")


def register(kit, observed_files):
    """({job id: registration}, problems) from the observed.tsv of every approved timing draw. observed_files: [(os, path)].
    A job is registered only if its outcome, identifier and dialog are identical in every draw on both OSes."""
    kit = pathlib.Path(kit)
    jobs_doc = json.loads((kit / "jobs.json").read_text())
    expect = json.loads((kit / "expect.json").read_text())
    problems = []
    if sorted({o for o, _ in observed_files}) != sorted(OSES):
        problems.append(f"draws of both {OSES} are needed, got {sorted({o for o, _ in observed_files})}")
    targets = [j["id"] for j in jobs_doc["jobs"] if j.get("mode", "matlab") != "engine-only"
               and (expect.get(j["id"], {}).get("class") == "open"
                    or (expect.get(j["id"], {}).get("class") == "prefix" and not expect[j["id"]].get("identifier")))]
    seen = {}                                   # job -> {(outcome, identifier, dialog): [draw labels]}
    counts = {}
    for n, (os_, path) in enumerate(observed_files, 1):
        label = f"{os_} #{n}"
        lines = pathlib.Path(path).read_text().splitlines()
        if not lines or lines[0].split("\t") != list(OBSERVED):
            problems.append(f"{label}: not an observed.tsv")
            continue
        rows = {}
        for line in lines[1:]:
            f = line.split("\t")
            if len(f) == len(OBSERVED):
                rows[f[1]] = f
        for job in targets:
            f = rows.get(job)
            if f is None:
                seen.setdefault(job, {}).setdefault(("MISSING", "", ""), []).append(label)
                continue
            outcome, ident, dialogs = f[2], f[3], sorted(set(d for d in f[5].split("|") if d))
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
    return out, problems


def main(argv):
    try:
        if argv[:1] == ["check"] and len(argv) in (2, 4) and (len(argv) == 2 or argv[2] == "--registered"):
            jobs_doc, expect, registered, exact = load_kit(argv[1], argv[3] if len(argv) == 4 else None)
            exps = kit_expectations(jobs_doc, expect, registered, exact)
            print(f"g3_outcomes: {len(exps)} matlab job(s), {'exact (no ANY)' if exact else 'ANY allowed'}: "
                  f"{sum(e == 'ANY' for e in exps.values())} ANY")
            return 0
        if argv[:1] == ["register"] and len(argv) >= 4:
            files = []
            for a in argv[3:]:
                os_, sep, path = a.partition("=")
                if not sep or os_ not in OSES:
                    raise OutcomeError(f"{a!r} is not <os>=<observed.tsv> with os one of {OSES}")
                files.append((os_, path))
            reg, problems = register(argv[1], files)
            if problems:
                for p in problems:
                    print(f"  REFUSED {p}", file=sys.stderr)
                print(f"g3_outcomes: not registering: {len(problems)} problem(s); {argv[2]} not written", file=sys.stderr)
                return 1
            pathlib.Path(argv[2]).write_text(json.dumps(reg, indent=1, sort_keys=True) + "\n")
            print(f"g3_outcomes: registered {len(reg)} job(s) from {len(files)} draw(s)")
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
