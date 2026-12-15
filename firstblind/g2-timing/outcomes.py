"""Each case's outcome in a G2 timing smoke draw, read from the case records themselves. Python 3 stdlib; python3 -I.

usage: outcomes.py KIT RESULTS OUT
  KIT      the generated kit (n<n>/expect.json is read; firstblind/g2/make_input.py writes it)
  RESULTS  results/g2t (the step outputs, n<n>/<step>/<file>)
  OUT      results/session: writes OUT/timing/outcomes.tsv, OUT/timing/nm2_records.tsv and
           OUT/outputs/n<n>/<step>/<stem>.txt; reads OUT/timing/nm2_watch.tsv if the watcher wrote it

Run 49406141318 timed the measures steps at under half a second for 37-38 measures at n = 379, and each case
wrote one ~170-byte record. The record only had output sizes, so nobody could say whether a case returned words or
was refused. This names every case's outcome from what its record says (graphvar-spec P0-reference-format.md: a
case record holds "case", "outputs" and "error", which is null or {"identifier", "message"}; the null-model records
in nm/nm.jsonl and nm4/nm4.jsonl carry "error" only when there is one, so an absent "error" is no error):

  RETURNED    "error" is empty (null, [] or "") and "outputs" is a non-empty object (or a non-empty list of objects
              with the same non-empty keys); words = the array elements in it (len(hex), or the product of "size" for a
              digest or blob)
  REFUSED     "error" is set; its identifier and message are kept
  EMPTY       "error" is empty but there are no outputs
  UNREADABLE  the line is not a JSON object with a "case"
  MISSING     an expected case has no record (or the file is missing)
  UNEXPECTED  a record of a case the kit does not expect in that file
  DUPLICATE   a second record of the same case

expect.json says what each case must do: RETURNED, ANY for the kit's deliberate refusal inputs, or a ruled refusal
(written REFUSED:<identifier> in the table). outcomes.tsv has one line per expected key, with a header;
gate/run_verdict.py --outcomes judges it (a line FAILS if its outcome is MISSING, UNEXPECTED, DUPLICATE or UNREADABLE,
if it must return and did not, or if it must refuse and did not refuse with that identifier). g2_step.m applies the
same RETURNED rule inside MATLAB and fails a step whose call returned nothing, so the step is not counted as a timing.

Per measure (lead ruling Q2, 15 Dec). A measures record (mb, mw, mwd, cm) can return while some of its measures were
refused, and the large ones are only kept as a size and a digest. So each measure is a line of its own, file
"measures.jsonl:measure", case "<case>/<measure>", judged from outputs.<measure> in the record:
  RETURNED  an array ({"size", "hex"}, or a digest or blob with a "size"; nested objects of them too) and no error
  REFUSED   {"error": identifier, "message": ...} (the shape the measures driver writes for one refused measure)
  EMPTY     neither; MISSING when the record has no such measure or the record itself did not return
            UNEXPECTED for a measure in the record that the case did not ask for.

nm2 (lead ruling Q1, 15 Dec: learn ref_nm2's contract black-box). Its file label is "nm2.jsonl:<kind>", kind = the
record's "part" (graphvar-spec reference/nm/MANIFEST.txt: env, state, words, craft, seeds, swp), or "swp" for a record
that carries an "option" but no part (battery 2's small-world propensity records have keys args, call, case, graph,
notes, option, outputs). A record with an "option" is matched to the nm2/nm.json call whose case id its "call" or
"case" field equals or contains, and judged as "<call>#<option>": each call must have a RETURNED record under option a
and under option b. An unmatched one is UNEXPECTED. Every other record is ANY ("*" in expect.json): one line per
record under its own case label, so the run shows every kind and label, and nothing about it fails the draw except an
unreadable line.

nm2 record times (lead ruling Q1 (e)). ref_nm2 times nothing per record, and its source is not read, so the workflow
runs firstblind/g2-timing/watch_nm2.sh beside MATLAB: it logs (time, file, inode, bytes) whenever an nm2.jsonl
changes, every POLL_S. nm2_records.tsv then gives, per atlas and per run (clean = the file's first inode, probed =
its second), each small-world propensity record's bytes, the time it was written and the seconds since the record
before it, plus one line per other kind (records, bytes, seconds). A record counts as written once the file holds its
first min(bytes, FLUSH_SLACK) bytes, so a write buffer cannot hold back a multi-megabyte record's time. The byte
offsets come from the final (probed) file; the pair gate holds the clean one to the same bytes. If ref_nm2 only
writes at the end, every record shows the same time, and the table says so: the per-option split is then unknown.

The small case-record files are also copied into the draw record as OUT/outputs/n<n>/<step>/<stem>.txt (verbatim
when at most COPY_MAX bytes; otherwise one line "TOO_BIG <bytes> <sha256>"; "MISSING" when the step wrote none).
The null-model files (NO_COPY) are judged case by case like the others but never copied: when they return they are
megabytes, and a refused call's identifier and message are already in outcomes.tsv.
"""
import hashlib
import json
import pathlib
import re
import sys

ATLASES = (268, 379)
COPY_MAX = 48 << 10
HEADER = ("atlas", "step", "file", "case", "expect", "outcome", "words", "identifier", "message")
OUTCOMES = ("RETURNED", "REFUSED", "EMPTY", "UNREADABLE", "MISSING", "UNEXPECTED", "DUPLICATE")
EXPECTS = ("RETURNED", "ANY")
MAX_TEXT = 300
NO_COPY = {"nm/nm.jsonl", "nm4/nm4.jsonl", "nm2/nm2.jsonl"}
WILDCARD = "*"
NM2 = "nm2/nm2.jsonl"
POLL_S = "0.5"            # watch_nm2.sh's poll interval, seconds (the resolution of every nm2 record time)
FLUSH_SLACK = 1 << 20
RECORDS_HEADER = ("atlas", "run", "index", "kind", "option", "call", "records", "bytes", "max_bytes", "written_s",
                  "seconds")
KIND = re.compile(r"[A-Za-z0-9_.-]{1,24}")


def clean(text, limit=MAX_TEXT):
    """One TSV field: no tab, no line break, at most LIMIT characters."""
    text = text if isinstance(text, str) else json.dumps(text, separators=(",", ":"))
    text = " ".join(text.replace("\t", " ").split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def no_error(err):
    """MATLAB isempty: null (decoded as []), [] and "" are no error; anything else, {} included, is an error."""
    return err is None or err == [] or err == ""


def has_outputs(out):
    if isinstance(out, dict):
        return bool(out)
    if isinstance(out, list) and out and all(isinstance(o, dict) for o in out):
        keys = set(out[0])
        return bool(keys) and all(set(o) == keys for o in out)
    return False


def words(x):
    """Array elements in an outputs value: a {"size", "hex"} array counts len(hex); a digest or blob counts its size."""
    if isinstance(x, dict):
        size = x.get("size")
        if isinstance(size, list) and all(type(s) is int and s >= 0 for s in size):
            if isinstance(x.get("hex"), list):
                return len(x["hex"])
            if "sha256" in x or "blob" in x:
                total = 1
                for s in size:
                    total *= s
                return total
        return sum(words(v) for v in x.values())
    if isinstance(x, list):
        return sum(words(v) for v in x)
    return 0


def classify(line):
    """(case, outcome, words, identifier, message) of one record line."""
    return classify_record(parse(line))


def parse(line):
    """The record of one line, or the ValueError that made it unreadable."""
    try:
        return json.loads(line)
    except ValueError as exc:
        return exc


def classify_record(rec):
    if isinstance(rec, ValueError):
        return None, "UNREADABLE", 0, "", clean(f"not JSON: {rec}")
    if not isinstance(rec, dict) or not isinstance(rec.get("case"), str) or not rec["case"]:
        return None, "UNREADABLE", 0, "", "not a case record"
    case, err = rec["case"], rec.get("error")
    if not no_error(err):
        if isinstance(err, dict):
            return case, "REFUSED", 0, clean(err.get("identifier", ""), 120), clean(err.get("message", ""))
        return case, "REFUSED", 0, "", clean(err)
    out = rec.get("outputs")
    if has_outputs(out):
        return case, "RETURNED", words(out), "", ""
    return case, "EMPTY", 0, "", ""


def expectation(value):
    """The table's expect field: RETURNED, ANY, or REFUSED:<identifier> for a ruled refusal."""
    if isinstance(value, dict):
        return f"REFUSED:{value['identifier']}"
    return value


def has_array(x):
    if isinstance(x, dict):
        size = x.get("size")
        if isinstance(size, list) and all(type(s) is int and s >= 0 for s in size) and \
                any(k in x for k in ("hex", "sha256", "blob")):
            return True
        return any(has_array(v) for v in x.values())
    if isinstance(x, list):
        return any(has_array(v) for v in x)
    return False


def classify_measure(value):
    """(outcome, words, identifier, message) of one measure's entry in a record's outputs."""
    if isinstance(value, dict) and "error" in value and not no_error(value["error"]):
        err = value["error"]
        ident = err if isinstance(err, str) else (err.get("identifier", "") if isinstance(err, dict) else err)
        msg = value.get("message", "") or (err.get("message", "") if isinstance(err, dict) else "")
        return "REFUSED", 0, clean(ident, 120), clean(msg)
    if has_array(value):
        return "RETURNED", words(value), "", ""
    return "EMPTY", 0, "", ""


def record_kind(rec):
    """nm2's kind of a record: its "part", or "swp" for a record with an "option" and no part."""
    part = rec.get("part")
    kind = part if isinstance(part, str) else ("swp" if "option" in rec else "-")
    return kind if KIND.fullmatch(kind) else "unnamed"


def match_call(rec, calls):
    """The nm2/nm.json call (case id) a small-world propensity record belongs to, or None."""
    for field in ("call", "case"):
        if rec.get(field) in calls:
            return rec[field]
    for field in ("call", "case"):
        text = rec.get(field)
        if isinstance(text, str):
            found = [c for c in calls if c in text]
            if len(found) == 1:
                return found[0]
    return None


def judge_file(path, expect, name=""):
    """Rows (file, case, expect, outcome, words, identifier, message) of one case-record file against expect.json's
    entry for it: record keys, "<case>/<measure>" keys, and for nm2 "<call>#<option>" keys and the wildcard."""
    rows, seen = [], set()
    wildcard = WILDCARD in expect
    measures = {}
    for key in expect:
        if "/" in key:
            case, measure = key.rsplit("/", 1)
            measures.setdefault(case, []).append((measure, key))
    calls = {key.rsplit("#", 1)[0] for key in expect if "#" in key}
    label = lambda kind: f"{name}:{kind}" if wildcard else name
    lines = path.read_text(errors="replace").splitlines() if path.is_file() else []
    for line in lines:
        if not line.strip():
            continue
        rec = parse(line)
        case, outcome, n, ident, msg = classify_record(rec)
        if case is None:
            rows.append((label("-") if wildcard else name, "-", "-", outcome, 0, ident, msg))
            continue
        kind = record_kind(rec) if wildcard else ""
        key = case
        if wildcard and "option" in rec:
            call = match_call(rec, calls)
            option = rec["option"] if isinstance(rec["option"], str) else json.dumps(rec["option"])
            key = f"{call}#{option}" if call is not None else None
        if key is not None and key != WILDCARD and key in expect and "/" not in key:
            if key in seen:
                rows.append((label(kind), key, expectation(expect[key]), "DUPLICATE", n, ident, msg))
                continue
            seen.add(key)
            rows.append((label(kind), key, expectation(expect[key]), outcome, n, ident, msg))
            if key in measures:
                rows += judge_measures(rec, key, measures[key], outcome, expect, name)
        elif wildcard and "option" not in rec:
            rows.append((label(kind), clean(case, 120), "ANY", outcome, n, ident, msg))
        else:
            rows.append((label(kind), clean(case, 120), "-", "UNEXPECTED", n, ident, msg))
    for key, value in expect.items():
        if key == WILDCARD or key in seen:
            continue
        if "/" in key:
            if key.rsplit("/", 1)[0] not in seen:
                rows.append((f"{name}:measure", key, expectation(value), "MISSING", 0, "", "no record"))
            continue
        rows.append((label("swp" if "#" in key else ""), key, expectation(value), "MISSING", 0, "",
                     "no record" if path.is_file() else "no file"))
    return rows


def judge_measures(rec, case, wanted, record_outcome, expect, name):
    """One row per measure the case asked for, plus UNEXPECTED rows for measures it did not ask for."""
    rows = []
    outputs = rec.get("outputs") if isinstance(rec.get("outputs"), dict) else {}
    for measure, key in wanted:
        if measure in outputs:
            outcome, n, ident, msg = classify_measure(outputs[measure])
        else:
            outcome, n, ident, msg = "MISSING", 0, "", f"record {record_outcome}, no {measure} in its outputs"
        rows.append((f"{name}:measure", key, expectation(expect[key]), outcome, n, ident, msg))
    asked = {m for m, _ in wanted}
    for measure in outputs:
        if measure not in asked:
            outcome, n, ident, msg = classify_measure(outputs[measure])
            rows.append((f"{name}:measure", f"{case}/{clean(measure, 40)}", "-", "UNEXPECTED", n, ident, msg))
    return rows


def read_watch(path):
    """{file suffix: [(epoch_ns, inode, bytes)]} of watch_nm2.sh's log (rows whose file is absent are dropped)."""
    out = {}
    if not path.is_file():
        return out
    for line in path.read_text(errors="replace").splitlines()[1:]:
        fields = line.split("\t")
        if len(fields) != 4 or not fields[0].isdigit() or not fields[2].isdigit() or not fields[3].isdigit():
            continue
        out.setdefault(fields[1], []).append((int(fields[0]), fields[2], int(fields[3])))
    return out


def series(rows):
    """The watch rows split into one series per file, in order (the clean run's, then the probed run's): a new series
    starts when the inode changes or the file shrinks."""
    runs = []
    for row in rows:
        if not runs or runs[-1][-1][1] != row[1] or row[2] < runs[-1][-1][2]:
            runs.append([])
        runs[-1].append(row)
    return runs


def nm2_records(results, out):
    """OUT/timing/nm2_records.tsv: sizes and write times of ref_nm2's records (see the module docstring)."""
    lines = ["\t".join(RECORDS_HEADER)]
    watch = read_watch(out / "timing" / "nm2_watch.tsv")
    summary = []
    for n in ATLASES:
        final = results / f"n{n}" / "nm2" / "nm2.jsonl"
        if not final.is_file():
            continue
        expect_calls = set()
        records, offset = [], 0
        for raw in final.read_bytes().split(b"\n"):
            start, offset = offset, offset + len(raw) + 1
            if not raw.strip():
                continue
            rec = parse(raw.decode("utf-8", errors="replace"))
            rec = rec if isinstance(rec, dict) else {}
            kind = record_kind(rec)
            option = rec.get("option") if isinstance(rec.get("option"), str) else "-"
            call = rec.get("call") if isinstance(rec.get("call"), str) else "-"
            records.append((kind, clean(option, 8), clean(call, 120), start, len(raw) + 1))
        suffix = f"n{n}/nm2/nm2.jsonl"
        rows = next((v for k, v in watch.items() if k.endswith(suffix)), [])
        runs = series(rows) or [[]]
        for r, run in enumerate(runs):
            role = ("clean", "probed")[r] if r < 2 else f"series{r + 1}"
            role = role if run else "untimed"
            t0 = run[0][0] if run else None
            prev, kinds = 0.0, {}
            for index, (kind, option, call, start, size) in enumerate(records, 1):
                need = start + min(size, FLUSH_SLACK)
                t = next((row[0] for row in run if row[2] >= need), None)
                written = None if t is None else (t - t0) / 1e9
                seconds = None if written is None else written - prev
                prev = written if written is not None else prev
                fmt = lambda x: "unknown" if x is None else f"{x:.3f}"
                if kind == "swp":
                    lines.append("\t".join((str(n), role, str(index), kind, option, call, "1", str(size), str(size),
                                            fmt(written), fmt(seconds))))
                    summary.append((n, role, option, seconds, size))
                else:
                    k = kinds.setdefault(kind, [0, 0, 0, 0.0, None, index])
                    k[0] += 1
                    k[1] += size
                    k[2] = max(k[2], size)
                    if seconds is not None:
                        k[3] += seconds
                        k[4] = written
            for kind, (count, total, biggest, secs, last, first) in sorted(kinds.items()):
                lines.append("\t".join((str(n), role, str(first), kind, "-", "-", str(count), str(total), str(biggest),
                                        "unknown" if last is None else f"{last:.3f}", f"{secs:.3f}")))
    (out / "timing").mkdir(parents=True, exist_ok=True)
    (out / "timing" / "nm2_records.tsv").write_text("\n".join(lines) + "\n")
    for n in ATLASES:
        for role in ("clean", "probed"):
            for option in sorted({s[2] for s in summary if s[0] == n and s[1] == role}):
                mine = [s for s in summary if s[0] == n and s[1] == role and s[2] == option]
                timed = [s[3] for s in mine if s[3] is not None]
                total = f"{sum(timed):.3f} s" if len(timed) == len(mine) else "unknown s"
                print(f"G2S n{n} {role} swp option {option}: {len(mine)} records, {total}, "
                      f"{sum(s[4] for s in mine)} bytes (resolution {POLL_S} s)")


def copy_small(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not src.is_file():
        dst.write_text("MISSING\n")
        return
    data = src.read_bytes()
    if len(data) <= COPY_MAX:
        dst.write_bytes(data)
    else:
        dst.write_text(f"TOO_BIG {len(data)} {hashlib.sha256(data).hexdigest()}\n")


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    kit, results, out = (pathlib.Path(a) for a in argv)
    lines = ["\t".join(HEADER)]
    for n in ATLASES:
        expect = json.loads((kit / f"n{n}" / "expect.json").read_text())
        for key in sorted(expect):
            step, name = key.split("/")
            src = results / f"n{n}" / step / name
            for label, case, exp, outcome, count, ident, msg in judge_file(src, expect[key], name):
                lines.append("\t".join((str(n), step, label, case, exp, outcome, str(count), ident, msg)))
            if key not in NO_COPY:
                copy_small(src, out / "outputs" / f"n{n}" / step / (name.rsplit(".", 1)[0] + ".txt"))
    (out / "timing").mkdir(parents=True, exist_ok=True)
    (out / "timing" / "outcomes.tsv").write_text("\n".join(lines) + "\n")
    rows = [l.split("\t") for l in lines[1:]]
    for n in ATLASES:   # one line per step for its records, then one per measure table or nm2 kind
        groups = sorted({(r[1], r[2] if ":" in r[2] else "") for r in rows if r[0] == str(n)})
        for step, label in groups:
            mine = [r for r in rows if r[0] == str(n) and r[1] == step and (r[2] if ":" in r[2] else "") == label]
            counts = {o: sum(r[5] == o for r in mine) for o in OUTCOMES}
            what = f"{step} {label}" if label else step
            print(f"G2O n{n} {what}: " + ", ".join(f"{c} {o}" for o, c in counts.items() if c))
    nm2_records(results, out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
