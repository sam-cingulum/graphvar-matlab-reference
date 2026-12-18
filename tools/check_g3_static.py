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
        if f.name == "part_env.m":
            # H7: the inj part compares a wrapper with a direct call after the same seed, so it sets and reads the stream itself; only
            # rng(seed, 'twister'), the restore rng(state), rng(7, 'twister') and rand(1, 4) are allowed, no other random call
            for m_ in re.finditer(r"\brng\s*\(([^)]*)\)", code):
                a_ = m_.group(1).strip()
                if not (re.fullmatch(r"\w+", a_) or re.fullmatch(r"[\w()+ ^*.-]+,\s*'twister'", a_)):
                    errs.append("rng call other than rng(seed, 'twister') or a restore: rng(%s)" % a_)
            if re.search(r"\b(randn|randi|randperm)\s*\(", code) or re.search(r"\brand\s*\((?!1, 4\))", code):
                errs.append("random draw other than rand(1, 4)")
        elif re.search(r"\b(rng|rand|randn|randi|randperm)\s*\(", code):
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
    if f.name == "part_env.m":
        # H7 (P2-11 section 5): the three env records, the inj records of sections 4.1 to 4.3, outputs never empty, nothing read from GraphVar
        if not re.match(r"function part_env\(ctx\)", lines[0]):
            errs.append("part_env is called as part_env(ctx)")
        for need in ("'g3-env0'", "'g3-envB'", "'g3-envW'", "g3-inj-cl-", "g3-inj-swp-", "g3-inj-h3-"):
            if need not in text:
                errs.append("record %s is not written" % need)
        if "isempty(fieldnames(rec.outputs))" not in text or "g3_record('emit'" not in text:
            errs.append("records are not emitted with a guard against an empty outputs")
        if re.search(r"\b(fileread|textscan|importdata)\s*\(", text) or "ref_nm2" in text:
            errs.append("reads a file as text or names ref_nm2")
        # every arm E wrapper name of section 1.4 (the files of wrapE but the stand-in) is compared, and so are SWP and community_louvain
        names = {x.stem for x in (ROOT / "wrapE").glob("*.m") if x.stem != "graphallshortestpaths"}
        names |= {"small_world_propensity", "community_louvain"}
        miss = sorted(n_ for n_ in names if ("'%s'" % n_) not in text)
        if miss:
            errs.append("inj does not name " + ", ".join(miss))
        # the originals are the handles the driver captured: a direct call goes through P210O, never through a name
        if "P210O" not in text:
            errs.append("no direct call through the captured originals (P210O)")
        # the name lists of ref_g3.capture_originals must hold every name part_env calls directly
        rg = (DRIVERS / "ref_g3.m").read_text()
        cap = set(re.findall(r"'(\w+)'", rg[rg.index("function capture_originals"):]))
        miss = sorted(n_ for n_ in names if n_ not in cap)
        if miss:
            errs.append("ref_g3 does not capture " + ", ".join(miss))
    if f.name == "g3_job.m":
        if "item_e_empty" not in text or "G3LV = struct('calls', 0, 'signed', 0, 'pass', 0, 'pass3', 0, 'first', '')" not in text:
            errs.append("job start does not initialise item_e_empty and G3LV")
        if re.search(r"P210\.cur\s*=", text):
            errs.append("P210.cur is set (ruling 4)")
    print("%-60s %s" % (f.relative_to(ROOT.parent.parent), "FAIL: " + "; ".join(errs) if errs else "ok"))
    bad += bool(errs)
# H6 (P2-11 section 6, row H6; K8 class (c)): the four arm E core bodies drivers/p210/common/p210_core_c2, c7, c10, c11. Per file: the
# name and signature are unchanged (K8 class (c) reads the logged fn, so the wrapper must still pass @p210_core_cN and ref_p210 still names
# it), the header names the spec sections and DEVIATIONS rows it follows and says it was written from them alone, and the code holds
# nothing forbidden (no stream call, no /tmp, no ref_nm2, no objective forced in C10 and C11, no K-based function in C7).
H6 = {
    "c2": dict(out="M", wrap="modularity_louvain_und",
               cites=["P2-06-communities.md section 2.5", "P2-10-job-path.md section 4", "DEVIATIONS.md row 41"]),
    "c7": dict(out="Q", wrap="modularity_louvain_QOut_und_sign",
               cites=["P2-06-communities.md section 3.3", "P2-10-job-path.md section 4", "DEVIATIONS.md row 51"]),
    "c10": dict(out="H", wrap="hneg_Louvain",
                cites=["P2-06-communities.md section 5.1", "P2-10-job-path.md section 4", "section 11 points 11 and 12",
                       "P2-11-g3-job-battery.md section 4.1", "DEVIATIONS.md rows 40", "and 41"]),
    "c11": dict(out="H", wrap="hpos_Louvain",
                cites=["P2-06-communities.md section 5.1", "P2-10-job-path.md section 4", "section 11 points 11 and 12",
                       "P2-11-g3-job-battery.md section 4.1", "DEVIATIONS.md rows 40", "and 41"]),
}
h6_results = []
refp = (DRIVERS / "ref_p210.m").read_text()
for key, spec in sorted(H6.items()):
    name = "p210_core_" + key
    f = DRIVERS / "p210" / "common" / (name + ".m")
    text = f.read_text(encoding="utf-8")
    lines = text.split("\n")
    errs = []
    if lines[0] != "function %s = %s(W)" % (spec["out"], name):
        errs.append("name or signature changed: %r" % lines[0])
    header = "\n".join(l for l in lines[1:20] if l.startswith("%"))
    flat = re.sub(r"\s*\n%\s*", " ", header)
    for c in spec["cites"]:
        if c not in flat:
            errs.append("header does not cite '%s'" % c)
    if "SOURCE OF THIS FILE (the only one)" not in header or "no GraphVar or BCT file was open" not in flat:
        errs.append("header lacks the source statement")
    code = "\n".join(l for l in lines if not l.lstrip().startswith("%"))
    if "/tmp" in text or "ref_nm2" in text:
        errs.append("mentions /tmp or ref_nm2")
    if re.search(r"\b(rng|rand|randn|randi|randperm)\s*\(", code):
        errs.append("touches a random stream")
    if "@%s" % name not in (DRIVERS / "p210" / "wrapE" / (spec["wrap"] + ".m")).read_text():
        errs.append("wrapE/%s.m does not pass @%s" % (spec["wrap"], name))
    if "@%s" % name not in refp:
        errs.append("ref_p210.m does not name @%s" % name)
    if key == "c2":
        if "M = community_louvain(W, 1, [], 'negative_asym');" not in code:
            errs.append("not the explicit gamma 1, singleton start, negative_asym call")
    elif key == "c7":
        if "modularity_louvain_und_sign(W)" not in code or "1:100" not in code or "sum(q) / 100" not in code:
            errs.append("not 100 calls of the signed sibling and the sum divided by 100")
        if re.search(r"\bmodularity_louvain_und\s*\(|\bmean\s*\(|\bmodularity_finetune", code):
            errs.append("calls the K-based function, mean or the fine-tuning function")
    else:
        if "C = modularity_louvain_cOut_und(W, 1);" not in code:
            errs.append("does not call the consensus helper with gamma 1")
        want = "[~, H] = diversity_coef_sign(W, C);" if key == "c10" else "[H, ~] = diversity_coef_sign(W, C);"
        if want not in code:
            errs.append("wrong diversity_coef_sign output for %s" % key)
        if "negative_asym" in code or re.search(r"\bcommunity_louvain\b|\bmodularity_(und|louvain_und)\b", code):
            errs.append("forces an objective or calls Louvain itself (H5 reaches negative_asym, DEVIATIONS 41)")
        if len([l for l in code.split("\n") if l.strip() and not l.startswith("function") and l.strip() != "end"]) != 2:
            errs.append("body is not exactly the two calls")
    h6_results.append((str(f.relative_to(DRIVERS.parent)), errs))
for label, errs in h6_results:
    print("%-60s %s" % (label, "FAIL: " + "; ".join(errs) if errs else "ok"))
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
print("%d file(s), %d H6 core(s), %d hook check(s), %d failure(s)" % (len(files), len(h6_results), len(hooks), bad))
sys.exit(1 if bad else 0)
