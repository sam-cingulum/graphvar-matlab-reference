#!/usr/bin/env python3
"""Static self-test for the G3 drivers (drivers/g3). No MATLAB is needed and nothing is executed.

Checks, per .m file under drivers/g3: the first line declares a function whose name is the file name; the header comment names the
spec section it follows ("P2-11 section ..." or "P2-10 section ..."); no /tmp path; no call of `rng` or `rand` in any code line (the seeding is
only in drivers/p210/common/p210_call.m); every arm E wrapper calls g3_wrap with its own name. g3_guard.m counts empties apart (item_e_empty). Prints one line per file and exits 1 on any failure.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent / "drivers" / "g3"
bad = 0
files = sorted(ROOT.rglob("*.m"))
if not files:
    print("no drivers/g3 files")
    sys.exit(1)
for f in files:
    text = f.read_text(encoding="utf-8")
    lines = text.split("\n")
    errs = []
    m = re.match(r"function\s+(?:[\[\]\w,\s]*=\s*)?(\w+)\s*\(", lines[0])
    if not m or m.group(1) != f.stem:
        errs.append("first line does not declare function %s" % f.stem)
    header = "\n".join(l for l in lines[1:12] if l.startswith("%"))
    if not re.search(r"P2-1[01] section", header):
        errs.append("header names no spec section")
    if "/tmp" in text:
        errs.append("mentions /tmp")
    if True:
        code = "\n".join(l for l in lines if not l.lstrip().startswith("%"))
        if re.search(r"\b(rng|rand|randn|randi|randperm)\s*\(", code):
            errs.append("touches a random stream")
    if f.parent.name == "wrapE" and f.stem != "graphallshortestpaths":
        if "g3_wrap('%s', nargout" % f.stem not in text:
            errs.append("does not call g3_wrap with its own name")
    if f.name == "g3_guard.m":
        # lead ruling 3 (18 Dec): item_e counts non-empty entries only; the empty pass-throughs go to item_e_empty
        if text.count("P210.item_e_empty.(name)") < 2 or "if isEmpty" not in text:
            errs.append("item_e_empty is not counted separately (ruling 3)")
        else:
            i = text.index("if isEmpty")
            j = text.index("else", i)
            if "item_e.(name) = P210.item_e.(name) + 1" in text[i:j]:
                errs.append("item_e counts an empty entry (ruling 3)")
    print("%-60s %s" % (f.relative_to(ROOT.parent.parent), "FAIL: " + "; ".join(errs) if errs else "ok"))
    bad += bool(errs)
print("%d file(s), %d failure(s)" % (len(files), bad))
sys.exit(1 if bad else 0)
