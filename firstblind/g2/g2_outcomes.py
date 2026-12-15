"""Each case's outcome in a G2 firstblind (or kit smoke) draw. Python 3 stdlib; python3 -I -B.

usage: g2_outcomes.py KIT RESULTS OUT
  KIT      the generated g2 kit (n<n>/expect.json is read)
  RESULTS  the clean run's tree (n<n>/<step>/<file>)
  OUT      results/session: writes OUT/timing/outcomes.tsv, OUT/timing/nm2_records.tsv and
           OUT/outputs/n<n>/<step>/<stem>.txt, as firstblind/g2-timing/outcomes.py does

This is firstblind/g2-timing/outcomes.py (left as it was registered with the timing smoke; every rule of it applies,
see its docstring) on the g2 profile's expect.json. The g2 profile has no ANY: lead ruling 4 (15 Dec) registers
what the disclosed timing smoke showed instead, in a form the timing script does not read:

  {"expect": "RETURNED", "observed_in": ...}                  judged as RETURNED
  {"expect": "REFUSED", "identifier": I, ...}                 judged as the ruled refusal REFUSED:I
  {"expect": "EMPTY", "observed_in": ...}                     the record must be EMPTY (an environment record)
  "*": {"expect": "SHAPES", "kinds": {K: {"expect": E,         every record of the file not named by a key is judged
        "records": R}}, ...}                                  by kind: exactly R records of kind K, each with
                                                              outcome E, and no kind outside the list

The table's expect field stays one of RETURNED, ANY and REFUSED:<identifier> (all gate/run_verdict.py --outcomes
reads), so the two forms it cannot write are checked here: an EMPTY key's row has expect ANY and outcome EMPTY,
or UNEXPECTED when the record is not empty; and each SHAPES kind gets one row, file "<file>:shape", case <kind>,
expect ANY, outcome RETURNED when its count and outcomes hold, otherwise UNEXPECTED with the reason. The run verdict
fails a draw with any UNEXPECTED row, so neither can pass unnoticed.
"""
import importlib.util
import json
import pathlib
import sys

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("g2_timing_outcomes", HERE.parent / "g2-timing" / "outcomes.py")
timing = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(timing)

SHAPES = "SHAPES"


def normalise(value):
    """(the timing script's expect value, the strict form left to check here: None, "EMPTY" or the SHAPES dict)."""
    if isinstance(value, str):
        return value, None
    if not isinstance(value, dict) or not isinstance(value.get("expect"), str):
        raise ValueError(f"expect value {json.dumps(value)[:120]} is not a known form")
    e = value["expect"]
    if e == "RETURNED":
        return "RETURNED", None
    if e == "REFUSED" and isinstance(value.get("identifier"), str) and value["identifier"]:
        return {"identifier": value["identifier"]}, None
    if e == "EMPTY":
        return "ANY", "EMPTY"
    if e == SHAPES and isinstance(value.get("kinds"), dict) and value["kinds"]:
        for kind, k in value["kinds"].items():
            if not (isinstance(k, dict) and k.get("expect") in timing.OUTCOMES and type(k.get("records")) is int
                    and k["records"] >= 0):
                raise ValueError(f"SHAPES kind {kind!r} is not {{expect, records}}")
        return "ANY", value
    raise ValueError(f"expect value {json.dumps(value)[:120]} is not a known form")


def judge(src, raw_expect, name):
    """Rows of one case-record file, the timing script's judgement plus the checks of the forms it cannot read."""
    expect, strict = {}, {}
    for key, value in raw_expect.items():
        expect[key], strict[key] = normalise(value)
    rows = timing.judge_file(src, expect, name)
    out = []
    for row in rows:
        label, case, exp, outcome, count, ident, msg = row
        if strict.get(case) == "EMPTY" and ":measure" not in label and outcome != "EMPTY" \
                and outcome not in ("MISSING", "DUPLICATE", "UNREADABLE"):
            row = (label, case, exp, "UNEXPECTED", count, ident, f"expected EMPTY, got {outcome}")
        out.append(row)
    shapes = strict.get(timing.WILDCARD)
    if isinstance(shapes, dict):
        prefix = f"{name}:"
        by_kind = {}
        for label, case, exp, outcome, count, ident, msg in rows:
            if label.startswith(prefix) and label != f"{name}:measure":
                by_kind.setdefault(label[len(prefix):], []).append(outcome)
        for kind in sorted(set(by_kind) | set(shapes["kinds"])):
            got = by_kind.get(kind, [])
            want = shapes["kinds"].get(kind)
            if want is None:
                why = f"{len(got)} record(s) of a kind the kit does not list"
            elif len(got) != want["records"]:
                why = f"{len(got)} record(s), the kit expects {want['records']}"
            elif any(o != want["expect"] for o in got):
                bad = sorted({o for o in got if o != want["expect"]})
                why = f"outcome(s) {', '.join(bad)} where the kit expects {want['expect']}"
            else:
                why = ""
            out.append((f"{name}:shape", timing.clean(kind, 40), "ANY", "UNEXPECTED" if why else "RETURNED",
                        len(got), "", why))
    return out


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    kit, results, out = (pathlib.Path(a) for a in argv)
    lines = ["\t".join(timing.HEADER)]
    for n in timing.ATLASES:
        expect = json.loads((kit / f"n{n}" / "expect.json").read_text())
        for key in sorted(expect):
            step, name = key.split("/")
            src = results / f"n{n}" / step / name
            for label, case, exp, outcome, count, ident, msg in judge(src, expect[key], name):
                lines.append("\t".join((str(n), step, label, case, timing.expectation(exp), outcome, str(count),
                                        ident, msg)))
            if key not in timing.NO_COPY:
                timing.copy_small(src, out / "outputs" / f"n{n}" / step / (name.rsplit(".", 1)[0] + ".txt"))
    (out / "timing").mkdir(parents=True, exist_ok=True)
    (out / "timing" / "outcomes.tsv").write_text("\n".join(lines) + "\n")
    rows = [l.split("\t") for l in lines[1:]]
    for n in timing.ATLASES:
        groups = sorted({(r[1], r[2] if ":" in r[2] else "") for r in rows if r[0] == str(n)})
        for step, label in groups:
            mine = [r for r in rows if r[0] == str(n) and r[1] == step and (r[2] if ":" in r[2] else "") == label]
            counts = {o: sum(r[5] == o for r in mine) for o in timing.OUTCOMES}
            what = f"{step} {label}" if label else step
            print(f"G2O n{n} {what}: " + ", ".join(f"{c} {o}" for o, c in counts.items() if c))
    timing.nm2_records(results, out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
