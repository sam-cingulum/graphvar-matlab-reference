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
DRIVERS = ROOT.parent
files = sorted(ROOT.rglob("*.m")) + [DRIVERS / "ref_g3.m"]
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
    if f.name == "ref_g3.m":
        # H2 driver duty (18 Dec handover): P210O.<name> for every wrapper name, taken before any wrapper folder is on the path
        block = text[text.index("function capture_originals"):]
        block = block[: block.index("\nend")]
        captured = set(re.findall(r"'(\w+)'", block))
        need = set()
        for sub in ("g3/wrapE", "g3/wrapG", "p210/wrapE", "p210/wrapG"):
            need |= {x.stem for x in (DRIVERS / sub).glob("*.m") if re.search(r"p210_orig|P210O|g3_wrap", x.read_text())}
        need.discard("graphallshortestpaths")  # the stand-in shadows nothing (P2-11 section 4.2)
        miss = sorted(need - captured)
        if miss:
            errs.append("capture_originals lacks " + ", ".join(miss))
        if text.index("capture_originals(D);") > text.index("addpath(D.g3wrapE"):
            errs.append("a wrapper folder is on the path before the originals are captured")
        if "item_e_empty" not in text:
            errs.append("P210.item_e_empty is not initialised")
        if "'cur'" in text.split("function capture_originals")[0].replace("'curr'", ""):
            errs.append("P210.cur must stay unset (ruling 4)")
    if f.name == "g3_job.m":
        if "item_e_empty" not in text or "G3LV = struct('calls', 0, 'signed', 0, 'pass', 0, 'pass3', 0, 'first', '')" not in text:
            errs.append("job start does not initialise item_e_empty and G3LV")
        if re.search(r"P210\.cur\s*=", text):
            errs.append("P210.cur is set (ruling 4)")
    print("%-60s %s" % (f.relative_to(ROOT.parent.parent), "FAIL: " + "; ".join(errs) if errs else "ok"))
    bad += bool(errs)
# K8 hooks (P2-11 section 0, classes (b) to (d); lead ruling of 18 Dec): the G3-only additions to drivers/p210 are guarded by G3LV being a
# struct, so that the P2-10 log is unchanged, and they exist
P2 = DRIVERS / "p210"
hooks = []
call = (P2 / "common" / "p210_call.m").read_text()
hooks.append(("p210_call.m: fn = func2str(fh) only with lv", "e.fn = func2str(fh)" in call and call.count("if ~isempty(lv0), e.lv") == 2))
for nm in ("route_efficiency2", "route_efficiency_Erout", "route_efficiency_Eloc"):
    w = (P2 / "wrapE" / (nm + ".m")).read_text()
    ok = ("isstruct(G3LV) && g3_guard('%s')" % nm) in w and ("g3_guard('%s', varargin{1}" % nm) in w
    hooks.append(("p210/wrapE/%s.m: item-e entry only when G3LV is a struct" % nm, ok))
gi = (ROOT / "g3_input.m").read_text()
hooks.append(("g3_input.m: words file (words_file), n_edges strict upper triangle", "words_file" in gi and "nnz(triu(O, 1) ~= 0)" in gi))
for label, ok in hooks:
    print("%-60s %s" % (label, "ok" if ok else "FAIL"))
    bad += (not ok)
print("%d file(s), %d hook check(s), %d failure(s)" % (len(files), len(hooks), bad))
sys.exit(1 if bad else 0)
