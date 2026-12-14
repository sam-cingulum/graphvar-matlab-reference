"""Each case's outcome in a G2 timing smoke draw, read from the case records themselves. Python 3 stdlib; python3 -I.

usage: outcomes.py KIT RESULTS OUT
  KIT      the generated kit (n<n>/expect.json is read; firstblind/g2/make_input.py writes it)
  RESULTS  results/g2t (the step outputs, n<n>/<step>/<file>)
  OUT      results/session: writes OUT/timing/outcomes.tsv and OUT/outputs/n<n>/<step>/<stem>.txt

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

expect.json says what each case must do: RETURNED, or ANY for the kit's deliberate refusal inputs. outcomes.tsv has
one line per case, with a header; gate/run_verdict.py --outcomes judges it (a case FAILS if its outcome is MISSING,
UNEXPECTED, DUPLICATE or UNREADABLE, or if it must return and did not). g2_step.m applies the same RETURNED rule
inside MATLAB and fails a step whose call returned nothing, so the step is not counted as a timing.

The small case-record files are also copied into the draw record as OUT/outputs/n<n>/<step>/<stem>.txt (verbatim
when at most COPY_MAX bytes; otherwise one line "TOO_BIG <bytes> <sha256>"; "MISSING" when the step wrote none).
The null-model files (NO_COPY) are judged case by case like the others but never copied: when they return they are
megabytes, and a refused call's identifier and message are already in outcomes.tsv.
"""
import hashlib
import json
import pathlib
import sys

ATLASES = (268, 379)
COPY_MAX = 48 << 10
HEADER = ("atlas", "step", "file", "case", "expect", "outcome", "words", "identifier", "message")
OUTCOMES = ("RETURNED", "REFUSED", "EMPTY", "UNREADABLE", "MISSING", "UNEXPECTED", "DUPLICATE")
EXPECTS = ("RETURNED", "ANY")
MAX_TEXT = 300
NO_COPY = {"nm/nm.jsonl", "nm4/nm4.jsonl"}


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
    try:
        rec = json.loads(line)
    except ValueError as exc:
        return None, "UNREADABLE", 0, "", clean(f"not JSON: {exc}")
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


def judge_file(path, expect):
    """Rows (case, expect, outcome, words, identifier, message) of one case-record file against its expectations."""
    rows, seen = [], set()
    lines = path.read_text(errors="replace").splitlines() if path.is_file() else []
    for line in lines:
        if not line.strip():
            continue
        case, outcome, n, ident, msg = classify(line)
        if case is None:
            rows.append(("-", "-", outcome, 0, ident, msg))
        elif case not in expect:
            rows.append((clean(case, 120), "-", "UNEXPECTED", n, ident, msg))
        elif case in seen:
            rows.append((case, expect[case], "DUPLICATE", n, ident, msg))
        else:
            seen.add(case)
            rows.append((case, expect[case], outcome, n, ident, msg))
    for case in expect:
        if case not in seen:
            rows.append((case, expect[case], "MISSING", 0, "", "no record" if path.is_file() else "no file"))
    return rows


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
            for case, exp, outcome, count, ident, msg in judge_file(src, expect[key]):
                lines.append("\t".join((str(n), step, name, case, exp, outcome, str(count), ident, msg)))
            if key not in NO_COPY:
                copy_small(src, out / "outputs" / f"n{n}" / step / (name.rsplit(".", 1)[0] + ".txt"))
    (out / "timing").mkdir(parents=True, exist_ok=True)
    (out / "timing" / "outcomes.tsv").write_text("\n".join(lines) + "\n")
    rows = [l.split("\t") for l in lines[1:]]
    for n in ATLASES:
        for step in sorted({r[1] for r in rows if r[0] == str(n)}):
            mine = [r for r in rows if r[0] == str(n) and r[1] == step]
            counts = {o: sum(r[5] == o for r in mine) for o in OUTCOMES}
            print(f"G2O n{n} {step}: " + ", ".join(f"{c} {o}" for o, c in counts.items() if c))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
