"""Each job's outcome in a G3 firstblind (or kit smoke, or timing smoke) draw. Python 3 stdlib; python3 -I -B.

usage: g3_outcomes.py KIT RESULTS OUT
  KIT      the generated g3 kit (jobs.json and expect.json are read)
  RESULTS  the clean run's tree (g3_<part>.jsonl, g3_env.jsonl, blobs/)
  OUT      results/session: writes OUT/timing/outcomes.tsv and OUT/timing/observed.tsv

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

What each job is expected to do comes from the kit's expect.json:

  class finish          RETURNED
  class prefix          REFUSED:<identifier> when the registration names one, otherwise ANY (a job that stops at a dialog
                        returns 0 with outputs.res and is RETURNED)
  class open            ANY: decided by the random networks' values; the timing smoke shows it (never by words)
  mode engine-only      no record at all (the driver skips it: no begin record and no job record)
  the timing profile's part fn: RETURNED for each call listed in the part's "calls"
  env and inj (g3_env.jsonl)  ANY for each record present; the scorer holds the ids and the proofs to the pinned list

The run verdict fails a draw with any MISSING, UNEXPECTED, DUPLICATE or UNREADABLE row and any RETURNED expectation that was
not met. observed.tsv (timing smoke use: what an open job did) holds, per job record: part, job, outcome, identifier, the
counts [k, k'] (record field counts, under notes or at the top level), the titles of the dialogs it stopped at, the job's
item-e totals (the record's item_e: wrapper name to number of entries, P2-11 section 3.6 item 4, for K8) and every
si1_nan_extra value found in the record (section 3.6 item 7, for K7), all read from the record; blank where the record has
no such field. It carries no word.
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
    """Every value of `key` in nested dicts and lists (to a bounded depth): the SI1 NaN counts, wherever the driver put them."""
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


def expectation(ex):
    """The table's expect value for a registered job: RETURNED, ANY or REFUSED:<identifier>."""
    cls = ex.get("class")
    if cls == "finish":
        return "RETURNED"
    if cls == "prefix" and isinstance(ex.get("identifier"), str) and re.fullmatch(r"[A-Za-z0-9_.:-]+", ex["identifier"]):
        return "REFUSED:" + ex["identifier"]
    return "ANY"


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
        outcome, words, ident, msg = classify(r)
        row(c, expect[c], outcome, words, ident, msg)
        counts = field(r, "counts")
        dialogs = field(r, "dialogs")
        titles = [d.get("title", "") for d in dialogs if isinstance(d, dict)] if isinstance(dialogs, list) else []
        item_e = field(r, "item_e")
        si1 = []
        find_key(r, "si1_nan_extra", si1)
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
        outcome, words, ident, msg = classify(r)
        row(clean(r["case"], 80), "ANY", outcome, words, ident, msg)
    for kind, want in (("env", ENV_RECORDS), ("inj", INJ_RECORDS)):
        if counts[kind] != want:
            row(f"{kind}-records", "-", "UNEXPECTED", counts[kind], msg=f"{counts[kind]} {kind} record(s), the driver writes {want}")
    return rows


def run(kit, results):
    kit, results = pathlib.Path(kit), pathlib.Path(results)
    jobs_doc = json.loads((kit / "jobs.json").read_text())
    expect = json.loads((kit / "expect.json").read_text())
    jobs = {j["id"]: j for j in jobs_doc["jobs"]}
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
        exp = {j: expectation(expect.get(j, {})) for j in matlab}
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


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    kit, results, out = (pathlib.Path(a) for a in argv)
    rows, observed = run(kit, results)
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
