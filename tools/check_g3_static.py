#!/usr/bin/env python3
"""Static self-test for the G3 drivers (drivers/g3). No MATLAB is needed and nothing is executed.

Checks, per .m file under drivers/g3: the first line declares a function whose name is the file name; the header comment names the
spec section it follows ("P2-11 section ..." or "P2-10 section ..."); no /tmp path; no call of `rng` or `rand` in any code line (the seeding is
only in drivers/p210/common/p210_call.m); every arm E wrapper calls g3_wrap with its own name. g3_guard.m counts empties apart (item_e_empty). Lead ruling E2 (19 Dec): per file under drivers/g3, drivers/ref_g3.m and drivers/p210, no record
(rec, P210, G3LV, or anything built into them) is assigned from a time, a memory peak, a process or host name, or an unclean which(...) path
(tools/g3_record_taint.py), and the timing lines are still written from locals. Prints one line per file and exits 1 on any failure.
"""
import pathlib
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))   # python3 -I does not put the script's folder on the path
import g3_record_taint  # noqa: E402  (lead ruling E2: nothing that changes from run to run may reach a record)

# Erratum E1 (P2-11 v0.2d, end of section 4.2; H2 = ref_g3.m points 1 to 4, H7 = part_env.m points 4 and 5). The 35 captured names, in order.
CAPTURE35 = [
    "degrees_dir", "strengths_dir", "get_components", "charpath_B", "charpath_B_ecc", "charpath_B_radius", "charpath_B_diameter",
    "nodalpath_bin", "matching_ind_Min", "matching_ind_Mout", "matching_ind_Mall", "rich_club_bu2", "rich_club_bd2",
    "cost_efficiency_relative_bin", "charpath_W", "nodalpath_wei", "charpath_W_ecc", "charpath_W_radius", "charpath_W_diameter",
    "rich_club_wu2", "rich_club_wd2", "cost_efficiency_relative_wei", "small_world_propensity", "community_louvain",
    "randmio_und", "modularity_louvain_und", "modularity_louvain_QOut_und", "modularity_louvain_und_sign",
    "modularity_louvain_QOut_und_sign", "modularity_finetune_und_sign", "modularity_finetune_QOut_und_sign", "hneg_Louvain",
    "hpos_Louvain", "hneg_Newman", "hpos_Newman",
]
E1_IDS = {"swp_file": "g3:path:swp_file", "unbound": "g3:capture:unbound", "order": "g3:path:swp_order"}


def func_body(text, name):
    """The text of one local function: from its 'function' line to the next 'function' line (or the end of the file)."""
    m = re.search(r"^function\b[^\n]*\b%s\s*\(" % re.escape(name), text, re.M)
    if not m:
        return None
    n = re.search(r"^function\b", text[m.end():], re.M)
    return text[m.start(): m.end() + n.start()] if n else text[m.start():]


def e1_cites(body):
    """True when the comment lines right after the function line cite E1 and the section it follows (new headers and comments, brief of 19 Dec)."""
    head = []
    for l in body.split("\n")[1:]:
        if not l.startswith("%"):
            break
        head.append(l)
    h = " ".join(head)
    return "E1 point" in h and "P2-11 v0.2d section 4.2" in h


def e1_ref_g3(text):
    errs = []
    code = "\n".join(l for l in text.split("\n") if not l.lstrip().startswith("%"))
    # point 1: the one folder, at the end of the path, not recursive, added after the path of P2-10 section 1.2 and before any capture
    add = re.search(r"addpath\(fullfile\(gvs, 'ext', 'Network Community Toolbox'\), '-end'\);", text)
    bct_end = text.find("addpath(fullfile(gvs, 'ext', 'BCT'), '-end');")
    cap_call = text.find("capture_originals(D, gvDir, bctDir);")
    if not add:
        errs.append("E1 point 1: the folder ext/Network Community Toolbox is not added with '-end'")
    else:
        if not (0 <= bct_end < add.start() < cap_call):
            errs.append("E1 point 1: the folder is not added after ext/BCT and before capture_originals")
        if text.count("Network Community Toolbox'") != text.count("Network Community Toolbox'), '-end'") + text.count(
                "'Network Community Toolbox', 'small_world_propensity.m'"):
            errs.append("E1 point 1: the folder is named in a form other than the end-of-path addpath and the two file names")
    if re.search(r"genpath", code) or re.search(r"addpath\([^\n]*'-(recursive|begin|frozen)'", code):
        errs.append("E1 point 1: a recursive or front path call (genpath, '-begin')")
    # point 2: the which check, between the folder and the capture
    call2 = text.find("check_swp_file(gvDir, bctDir, here);")
    if not (add and add.start() < call2 < cap_call):
        errs.append("E1 point 2: check_swp_file is not called between the folder and capture_originals")
    b2 = func_body(text, "check_swp_file")
    if not b2 or "which('small_world_propensity')" not in b2 or ("'%s'" % E1_IDS["swp_file"]) not in b2:
        errs.append("E1 point 2: check_swp_file lacks the which call or the id %s" % E1_IDS["swp_file"])
    # point 3: the 35 names, same order, checked before any wrapper folder; one message naming every failure
    cap = func_body(text, "capture_originals")
    if not cap:
        errs.append("E1 point 3: capture_originals is missing")
    else:
        names = re.findall(r"'(\w+)'", cap[cap.index("names = {"): cap.index("P210O = struct()")])
        if names != CAPTURE35:
            errs.append("E1 point 3: the capture list is not the 35 names of section 1.4 and item 2 in the same order (%d found)" % len(names))
        for need in ("functions(P210O.(names{k}))", "isempty(f)", "'%s'" % E1_IDS["unbound"], "strjoin(bad"):
            if need not in cap:
                errs.append("E1 point 3: capture_originals lacks %s" % need)
        if "strncmp(f, [drv filesep]" not in cap or "fileparts(D.g3)" not in cap:
            errs.append("E1 point 3: no test that the file is outside drivers/")
        if "bad{end + 1}" in cap and cap.index("bad{end + 1}") > cap.index("'%s'" % E1_IDS["unbound"]):
            errs.append("E1 point 3: the stop is raised before every failure is collected")
        if "error('%s'" % E1_IDS["unbound"] in cap and cap.count("error(") != 1:
            errs.append("E1 point 3: capture_originals raises more than one stop (the stop must name every failure at once)")
    # point 4: after the wrappers and rehash, not for part fn
    wr = text.find("addpath(D.g3wrapE, D.wrapE, D.g3wrapG, D.wrapG);")
    rh = text.find("rehash;", wr)
    call4 = text.find("check_swp_order(D, gvDir, bctDir);")
    if not (0 < wr < rh < call4):
        errs.append("E1 point 4: check_swp_order is not called after the wrapper folders and rehash")
    if "if ~strcmp(part, 'fn'), check_swp_order" not in text:
        errs.append("E1 point 4: check_swp_order is not skipped for part fn (no wrapper folder there)")
    b4 = func_body(text, "check_swp_order")
    if not b4 or "which('small_world_propensity', '-all')" not in b4 or ("'%s'" % E1_IDS["order"]) not in b4 \
            or "numel(got) == 2" not in b4 or "D.g3wrapG, 'small_world_propensity.m'" not in b4:
        errs.append("E1 point 4: check_swp_order lacks the -all call, the two-entry test, the wrapper-first order or the id %s" % E1_IDS["order"])
    # ids: three different ids of the driver's own (g3:), each raised once
    for k, v in E1_IDS.items():
        if text.count("error('%s'" % v) != 1:
            errs.append("E1: the id %s is not raised exactly once" % v)
    # no runner path in a message: every new error call goes through clean_gv
    through = {"capture_originals": ["clean_gv(f, gvDir"], "check_swp_file": ["clean_gv(got, gvDir", "clean_gv(want, gvDir"],
               "check_swp_order": ["clean_gv(s, gvDir", "clean_gv(want{1}, gvDir", "clean_gv(want{2}, gvDir"]}
    for fn in ("capture_originals", "check_swp_file", "check_swp_order"):
        b = func_body(text, fn)
        for need in through[fn]:
            if b and need not in b:
                errs.append("E1: %s does not put every path of its message through clean_gv (%s)" % (fn, need))
        if b and not e1_cites(b):
            errs.append("E1: the comment of %s does not cite 'E1 point' and 'P2-11 v0.2d section 4.2'" % fn)
    if "E1" not in "\n".join(text.split("\n")[:20]):
        errs.append("E1: the header of ref_g3.m does not cite E1")
    for cmt in ("% E1 point 1 (P2-11 v0.2d section 4.2)",):
        if cmt not in text:
            errs.append("E1: missing comment %s" % cmt)
    return errs


def e1_part_env(text):
    errs = []
    if "E1" not in "\n".join(text.split("\n")[:20]) or "points 4 and 5" not in "\n".join(text.split("\n")[:20]):
        errs.append("E1: the header of part_env.m does not cite E1 points 4 and 5")
    b = func_body(text, "env_e1")
    if not b:
        return errs + ["E1 points 4 and 5: env_e1 is missing"]
    if not e1_cites(b):
        errs.append("E1: the comment of env_e1 does not cite 'E1 point' and 'P2-11 v0.2d section 4.2'")
    for need in ("which_list('small_world_propensity')", "which_list('nanmean')", "which('nanmean')", "rec.outputs.swp_n_which",
                 "rec.notes.swp_which_all = ", "rec.notes.nanmean_which_all = ", "rec.notes.nanmean_which = ", "rec.outputs.nanmean_n_which",
                 "rec.outputs.nanmean_exist"):
        if need not in b:
            errs.append("E1 points 4 and 5: env_e1 lacks %s" % need)
    if b.count("clean_path(") < 3:
        errs.append("E1: a recorded path does not go through clean_path")
    if "rec = env_e1(ctx, rec);" not in text or text.index("rec = env_e1(ctx, rec);") < text.index("function rec = rec_env0"):
        errs.append("E1: env_e1 is not called from rec_env0")
    w = func_body(text, "which_list")
    if not w or "which(name, '-all')" not in w:
        errs.append("E1: which_list does not call which -all")
    return errs


def e2_file(path, text):
    """Lead ruling E2 (19 Dec): the record-leak findings of one driver file, and for the three files that write timing lines the
    proof that the timing lines are still written from locals (the same seconds, the same VmHWM reader)."""
    timing = ("timing", "peak_kb") if path.name == "g3_record.m" else ()
    errs = g3_record_taint.record_leaks(text, path.name, timing)
    if path.name == "ref_g3.m" and "g3_record('timing', role, part, job.id, secs)" not in text:
        errs.append("E2: ref_g3.m does not write the job's timing line from the local secs")
    if path.name == "g3_fn.m" and "g3_record('timing', ctx.role, prow.name, c.id, secs)" not in text:
        errs.append("E2: g3_fn.m does not write the call's timing line from the local secs")
    if path.name == "g3_job.m" and not re.match(r"function \[rec, secs\] = g3_job\(ctx, job\)", text):
        errs.append("E2: g3_job does not return its seconds as the second output")
    if path.name == "g3_record.m":
        for need in ("line = sprintf('G3\\t%s\\t%s\\t%s\\t%.3f\\t%s', role, part, job, seconds, peak_kb());",
                     "fullfile('results', 'session', 'timing')"):
            if need not in text:
                errs.append("E2: g3_record.m timing writer changed: %s is missing" % need)
    if path.name == "g3_step.m" and "g3_record('timing', role, step, '*', toc(t));" not in text:
        errs.append("E2: g3_step.m does not write the part's timing line")
    return errs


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
        block = block[: block.index("P210O = struct()")]
        captured = set(re.findall(r"'(\w+)'", block))
        need = set()
        for sub in ("g3/wrapE", "g3/wrapG", "p210/wrapE", "p210/wrapG"):
            need |= {x.stem for x in (DRIVERS / sub).glob("*.m") if re.search(r"p210_orig|P210O|g3_wrap", x.read_text())}
        need.discard("graphallshortestpaths")  # the stand-in shadows nothing (P2-11 section 4.2)
        miss = sorted(need - captured)
        if miss:
            errs.append("capture_originals lacks " + ", ".join(miss))
        if text.index("capture_originals(D, gvDir, bctDir);") > text.index("addpath(D.g3wrapE"):
            errs.append("a wrapper folder is on the path before the originals are captured")
        errs += e1_ref_g3(text)
        if "item_e_empty" not in text:
            errs.append("P210.item_e_empty is not initialised")
        if "'cur'" in text.split("function capture_originals")[0].replace("'curr'", ""):
            errs.append("P210.cur must stay unset (ruling 4)")
    if f.name == "part_env.m":
        # H7 (P2-11 section 5): the three env records, the inj records of sections 4.1 to 4.3, outputs never empty, nothing read from GraphVar
        if not re.match(r"function part_env\(ctx\)", lines[0]):
            errs.append("part_env is called as part_env(ctx)")
        errs += e1_part_env(text)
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
    errs += e2_file(f, text)
    print("%-60s %s" % (f.relative_to(ROOT.parent.parent), "FAIL: " + "; ".join(errs) if errs else "ok"))
    bad += bool(errs)
# E2 (lead ruling of 19 Dec): the wrappers and cores of drivers/p210 feed the same wrapper log, so they are held to the same rule
for f in sorted((DRIVERS / "p210").rglob("*.m")):
    errs = e2_file(f, f.read_text(encoding="utf-8"))
    if errs:
        print("%-60s %s" % (f.relative_to(ROOT.parent.parent), "FAIL: " + "; ".join(errs)))
        bad += 1
print("E2: %d p210 file(s) read for time, memory, process and host values that could reach a record" % len(list((DRIVERS / "p210").rglob("*.m"))))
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
