"""Checks of the G2 timing smoke kit (no MATLAB). Run: python3 -I -B firstblind/g2-timing/test_timing_kit.py

- The committed MANIFEST.txt is what make_input.py writes for the committed SEED, so the dispatched run can't be the
  first place a generator change shows up.
- The workflow runs every step g2_step.m knows, once per run, in the same order in both runs, and nothing else.
- Each step's folder has every file its driver mode is known to read (run 49406141318: 'p2cmeasures' read
  <folder>/../p103/../phase1/matrices.json, and the kit had no sibling tree).
- outcomes.py names each case RETURNED / REFUSED / EMPTY / ... from its record, so a refusal is never a timing.
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
WORKFLOW = REPO / ".github" / "workflows" / "ref-g2-timing.yml"
FAMILIES = ("c", "mb", "mw", "cm", "nm", "nm4", "nm2", "mwd")
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "firstblind" / "g2"))
sys.path.insert(0, str(REPO / "gate"))
import make_input  # noqa: E402
import outcomes  # noqa: E402
import run_verdict  # noqa: E402

# The files each driver mode is KNOWN to read, relative to the folder the step passes it. Known only from the
# generators and workflows that feed those modes and from run logs, never from drivers/*.m (clean room):
#   construct    tools/gen_phase1 layout and ref-phase1/ref-g1 workflows: construct.json + matrices.json in the folder
#   g1measures   tools/gen_g1_smoke.py: "Writes <out>/{matrices,construct,measures,...}.json. Every graph key
#                resolves inside <out>."
#   p2cmeasures  tools/gen_p2c.py (run on ref-p2c.yml's cases/p2c): cmeasures.json + matrices.json in p2c/, with
#                phase1/ and p103/ beside it ({"matrix": k} resolves in p103/matrices.json); run 49406141318's log:
#                "Could not open file <folder>/../p103/../phase1/matrices.json"
#   ref_nm       tools/gen_nm.py writes <out>/nm.json
#   ref_nm4      ref-nm4.yml generates nm.json and nm4.json into the one folder it passes (gen_nm4.py: src "nm" names
#                a graph of nm.json)
#   ref_nm2      ref-nm2.yml and ref-nm3.yml generate nm.json and nm2.json into the one folder they pass (graphvar-spec
#                reference/nm/MANIFEST.txt: "The small-world propensity calls are battery 1's 38 calls (inputs/nm.json)")
KNOWN_READS = {
    "construct": ("construct.json", "matrices.json"),
    "g1measures": ("construct.json", "matrices.json", "measures.json"),
    "p2cmeasures": ("cmeasures.json", "matrices.json", "../p103/matrices.json", "../phase1/matrices.json",
                    "../phase1/construct.json"),
    "ref_nm": ("nm.json",),
    "ref_nm4": ("nm4.json", "nm.json"),
    "ref_nm2": ("nm.json", "nm2.json"),
}
# The case-record file each ref_phase1 mode writes (run 49406141318's outputs.tsv; ref-p2c.yml for p2cmeasures).
WRITES = {"construct": "construct.jsonl", "g1measures": "measures.jsonl", "p2cmeasures": "measures.jsonl"}
# The record file each null-model driver writes (run 49406141318's outputs.tsv; graphvar-spec reference/nm/outputs).
NM_WRITES = {"ref_nm": "nm.jsonl", "ref_nm4": "nm4.jsonl", "ref_nm2": "nm2.jsonl"}   # ref-nm2.yml hashes nm2.jsonl
# Keys expect.json lists per atlas: records (c 130, cm 2, mb/mw/mwd 4+4+1 twice, nm 14 calls + env, nm4 4 cases + env),
# measures (cm 2, mb 4 x 37, mw 4 x 38, mwd 38), nm2 4 calls x 2 options + the wildcard. StepInputs pins it against
# the generated kit, the draw-record limit test uses it.
CASES_PER_ATLAS = 130 + 2 + 9 + 9 + 15 + 5 + 2 + 4 * 37 + 4 * 38 + 38 + 9
# Records ref_nm2 writes per atlas besides the 8 small-world propensity ones, each a wildcard line of outcomes.tsv:
# battery 2's 644 craft + 700 seeds + 1 words, and env and state (reference/nm/MANIFEST.txt; 1,423 records in its
# nm2.jsonl = these + 76 swp). The draw-record limit test uses it.
NM2_OTHER_RECORDS = 644 + 700 + 1 + 2


def step_calls():
    """{family: [(label, function, folder, mode, checked file)]} as g2_step.m's switch spells them."""
    source = (HERE / "g2_step.m").read_text()
    block = source.split("switch family\n", 1)[1].split("\nend\n", 1)[0]
    out = {}
    for part in re.split(r"\n    case ", "\n" + block)[1:]:
        head, body = part.split("\n", 1)
        calls = re.findall(r"'(\w+)', @\(\) (ref_phase1|ref_nm4|ref_nm2|ref_nm)\(bct, (?:gv, )?fullfile\(k, "
                           r"((?:'\w+'|family)(?:, '\w+')*)\), o(?:, '(\w+)')?\), '([\w.]*)'", body)
        assert calls, part
        for family in re.findall(r"'([a-z0-9]+)'", head):
            out[family] = [(label, fn, "/".join(family if a == "family" else a.strip("'") for a in folder.split(", ")),
                            mode or fn, written) for label, fn, folder, mode, written in calls]
    return out


class TimingKit(unittest.TestCase):
    def test_committed_manifest_is_what_the_seed_generates(self):
        seed = (HERE / "SEED").read_text()
        self.assertRegex(seed, r"\A[0-9]{1,19}\n\Z")
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "kit"
            proc = subprocess.run([sys.executable, "-I", "-B", str(REPO / "firstblind" / "g2" / "make_input.py"),
                                   "--seed", seed.strip(), "--profile", "smoke", "--out", str(out)],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual((out / "MANIFEST.txt").read_bytes(), (HERE / "MANIFEST.txt").read_bytes())

    def test_workflow_steps_match_g2_step(self):
        source = (HERE / "g2_step.m").read_text()
        families = re.search(r"\^\(([a-z0-9|]+)\)_\(268\|379\)\$", source)[1].split("|")
        self.assertEqual(sorted(families), sorted(FAMILIES))
        text = WORKFLOW.read_text()
        clean = re.findall(r"graph_session_clean\('results/session/pair/clean', '([a-z0-9_]+)', @\(\) g2_step\('clean', '\1'\)\)", text)
        probed = re.findall(r"graph_session_probed\('results/session/pair/probed', '([a-z0-9_]+)', @\(\) g2_step\('probed', '\1'\)\)", text)
        self.assertEqual(clean, probed)
        self.assertEqual(sorted(clean), sorted(f"{f}_{n}" for f in FAMILIES for n in (268, 379)))
        self.assertEqual(clean[-2:], ["mwd_268", "mwd_379"])  # the likely slowest steps run last
        self.assertEqual(text.count("graph_session_clean("), 16)
        self.assertEqual(text.count("graph_session_probed("), 16)
        # nm2 runs right after nm4 on each atlas, with the null-model steps' 40-minute limit.
        for n in (268, 379):
            self.assertEqual(clean[clean.index(f"nm4_{n}") + 1], f"nm2_{n}")
        for role in ("Clean", "Probed"):
            for n in (268, 379):
                self.assertRegex(text, r'- name: "%s run: nm2_%d [^"]+"\n        if: [^\n]+\n        timeout-minutes: 40\n'
                                 % (role, n))
        self.assertEqual(len(re.findall(r"- \{os: ubuntu-2[24]\.04, draw: [0-9]+\}", text)), 48)


class StepInputs(unittest.TestCase):
    """(c) of the lead's #7 list: every step's folder holds what its mode reads, in the smoke kit itself."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.kit = pathlib.Path(cls.tmp.name) / "kit"
        seed = (HERE / "SEED").read_text().strip()
        proc = subprocess.run([sys.executable, "-I", "-B", str(REPO / "firstblind" / "g2" / "make_input.py"),
                               "--seed", seed, "--profile", "smoke", "--out", str(cls.kit)],
                              capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        cls.manifest = {l.split("  ")[1] for l in (cls.kit / "MANIFEST.txt").read_text().splitlines()}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_step_folder_has_the_files_its_mode_is_known_to_read(self):
        calls = step_calls()
        self.assertEqual(sorted(calls), sorted(FAMILIES))
        for family, family_calls in calls.items():
            for label, fn, folder, mode, _ in family_calls:
                self.assertIn(mode, KNOWN_READS, (family, label))
                for n in make_input.ATLASES:
                    for rel in KNOWN_READS[mode]:
                        path = pathlib.PurePosixPath(f"n{n}/{folder}/{rel}")
                        parts = []
                        for part in path.parts:              # resolve ".." textually, as the driver's path does
                            if part == "..":
                                parts.pop()
                            else:
                                parts.append(part)
                        with self.subTest(family=family, mode=mode, file=rel, n=n):
                            self.assertIn("/".join(parts), self.manifest)

    def test_cm_is_ref_p2c_tree_and_its_matrices_resolve_in_p103(self):
        (call,) = step_calls()["cm"]
        self.assertEqual(call[2:4], ("cm/p2c", "p2cmeasures"))
        for n in make_input.ATLASES:
            cm = self.kit / f"n{n}" / "cm"
            self.assertEqual(sorted(p.name for p in cm.iterdir()), ["p103", "p2c", "phase1"])
            p103 = json.loads((cm / "p103" / "matrices.json").read_text())
            for case in json.loads((cm / "p2c" / "cmeasures.json").read_text()):
                self.assertEqual(set(case["graph"]), {"matrix"})
                self.assertIn(case["graph"]["matrix"], p103)
            for name in ("phase1/matrices.json", "phase1/construct.json", "p103/matrices.json", "p2c/matrices.json"):
                self.assertTrue(json.loads((cm / name).read_text()), name)       # no empty file in the tree

    def test_each_checked_call_writes_a_file_outcomes_judges(self):
        checked = set()
        for family, family_calls in step_calls().items():
            for label, fn, folder, mode, written in family_calls:
                self.assertEqual(written, WRITES[mode] if fn == "ref_phase1" else NM_WRITES[fn], (family, label))
                checked.add((family, written))                          # every call is judged, null models too
        self.assertEqual(checked, set(make_input.STEP_FILES))
        for n in make_input.ATLASES:
            expect = json.loads((self.kit / f"n{n}" / "expect.json").read_text())
            self.assertEqual(sorted(expect), sorted(f"{s}/{f}" for s, f in make_input.STEP_FILES))
            self.assertEqual(sum(len(v) for v in expect.values()), CASES_PER_ATLAS)
            # Every null-model call and nm4 case must return; only the drivers' environment records are ANY.
            nm = json.loads((self.kit / f"n{n}" / "base" / "nm.json").read_text())
            nm4 = json.loads((self.kit / f"n{n}" / "base" / "nm4.json").read_text())
            self.assertEqual(expect["nm/nm.jsonl"], {c["case"]: "RETURNED" for c in nm["calls"]} | {"nm-env": "ANY"})
            self.assertEqual(expect["nm4/nm4.jsonl"], {c["case"]: "RETURNED" for k in ("sum3", "sw", "swpa", "shuffle")
                                                       for c in nm4[k]} | {"nm4-env": "ANY"})
            # nm2: both options of every small-world propensity call must return; ref_nm2's other records are ANY.
            nm2 = json.loads((self.kit / f"n{n}" / "nm2" / "nm.json").read_text())
            self.assertEqual(expect["nm2/nm2.jsonl"], {f"{c['case']}#{o}": "RETURNED" for c in nm2["calls"]
                                                       for o in ("a", "b")} | {"*": "ANY"})
            self.assertEqual(len(nm2["calls"]), 4)

    def test_g2_step_fails_the_step_not_the_draw_when_a_call_returns_nothing(self):
        source = (HERE / "g2_step.m").read_text()
        timed = source.index("feval(calls{i, 2});")
        check = source.index("count_returned(fullfile(o, calls{i, 3}))")
        fail = source.index("error('G2T:nothing_returned'")
        self.assertLess(timed, check)                     # every call is timed first, then the step is judged
        self.assertLess(check, fail)
        self.assertIn("    if returned == 0\n        nothing{end + 1} = ", source)
        self.assertIn("if ~isempty(nothing)\n    error('G2T:nothing_returned'", source)
        # The MATLAB rule is outcomes.py's rule: error absent or empty and a non-empty outputs object; the null-model
        # environment record is skipped, so it cannot make an all-refused nm step look as if it returned.
        self.assertIn("(~isfield(r, 'error') || isempty(r.error)) && isfield(r, 'outputs')", source)
        self.assertIn("isstruct(r.outputs) && ~isempty(fieldnames(r.outputs))", source)
        skip, count = source.index("isequal(r.part, 'env')"), source.index("records = records + 1;")
        self.assertLess(skip, count)
        self.assertNotIn("if isempty(calls{i, 3})", source)        # no call is exempt from the check
        # Later steps still run after a failed clean step.
        text = WORKFLOW.read_text()
        for step in re.findall(r'- name: "Clean run: [^"]+"\n        if: \$\{\{ ([^}]+) \}\}', text):
            self.assertTrue(step.startswith("!cancelled() && "), step)
            self.assertNotIn("success()", step)


def record(case, error=None, outputs=None):
    return json.dumps({"case": case, "input": "matrices/x", "call": "c", "args": {}, "outputs": outputs,
                       "error": error, "warnings": []}, separators=(",", ":"))


class Outcomes(unittest.TestCase):
    """(b) and (e) of the lead's #7 list."""
    REFUSAL = {"identifier": "GraphVar:unknownMeasure", "message": "M34\tis not\na known\tmeasure"}

    def test_each_outcome_from_the_record(self):
        hexes = {"size": [2, 2], "hex": ["3ff0000000000000"] * 4}
        digest = {"size": [379, 379], "sha256": "0" * 64, "nnz": 3, "head": []}
        cases = [
            (record("a", None, {"W": hexes}), ("a", "RETURNED", 4)),
            (record("a", [], {"W": digest}), ("a", "RETURNED", 379 * 379)),
            (record("a", "", {"M01": {"v": hexes}, "M02": {"size": [1, 3], "blob": "b.bin"}}), ("a", "RETURNED", 7)),
            (record("a", None, [{"W": hexes}, {"W": hexes}]), ("a", "RETURNED", 8)),
            (record("a", self.REFUSAL, {}), ("a", "REFUSED", 0)),
            (record("a", {}, {"W": hexes}), ("a", "REFUSED", 0)),     # MATLAB isempty({}) is false: an error
            (record("a", "text", None), ("a", "REFUSED", 0)),
            (record("a", None, {}), ("a", "EMPTY", 0)),
            (record("a", None, None), ("a", "EMPTY", 0)),
            (record("a", None, [{"W": hexes}, {"X": hexes}]), ("a", "EMPTY", 0)),
            # Null-model records have no "error" key unless one was raised: no error still needs non-empty outputs.
            (json.dumps({"case": "n", "part": "call", "seed": 1, "outputs": {"W": hexes}}), ("n", "RETURNED", 4)),
            (json.dumps({"case": "n", "part": "call", "seed": 1, "outputs": {}}), ("n", "EMPTY", 0)),
            (json.dumps({"case": "n", "part": "call", "seed": 1}), ("n", "EMPTY", 0)),
            (json.dumps({"case": "n", "part": "call", "seed": 1, "outputs": []}), ("n", "EMPTY", 0)),
            ("{not json", (None, "UNREADABLE", 0)),
            ("[1, 2]", (None, "UNREADABLE", 0)),
            (json.dumps({"case": "", "error": None}), (None, "UNREADABLE", 0)),
        ]
        for line, want in cases:
            with self.subTest(line=line[:60]):
                self.assertEqual(outcomes.classify(line)[:3], want)
        _, _, _, ident, msg = outcomes.classify(record("a", self.REFUSAL, {}))
        self.assertEqual((ident, msg), ("GraphVar:unknownMeasure", "M34 is not a known measure"))
        self.assertEqual(len(outcomes.classify(record("a", {"identifier": "x", "message": "y" * 999}))[4]), 300)

    def test_a_draw_like_run_49406141318_fails_the_verdict_and_names_each_case(self):
        """Every measures case refused in ~170 bytes and cm wrote nothing: before #7 these were timings."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            kit, res, out = tmp / "kit", tmp / "g2t", tmp / "session"
            ok = {"W": {"size": [1, 1], "hex": ["3ff0000000000000"]}}
            for n in make_input.ATLASES:
                expect = {
                    "c/construct.jsonl": {f"c{i}": "RETURNED" for i in range(3)} | {"bad": "ANY"},
                    "mb/construct.jsonl": {"k1": "RETURNED"}, "mb/measures.jsonl": {"m1": "RETURNED", "m2": "RETURNED"},
                    "mw/construct.jsonl": {"k1": "RETURNED"}, "mw/measures.jsonl": {"m3": "RETURNED"},
                    "mwd/construct.jsonl": {"k2": "RETURNED"}, "mwd/measures.jsonl": {"m4": "RETURNED"},
                    "cm/measures.jsonl": {"cm1": "RETURNED"},
                    "nm/nm.jsonl": {"n1": "RETURNED", "n2": "RETURNED", "n3": "RETURNED", "nm-env": "ANY"},
                    "nm4/nm4.jsonl": {"s1": "RETURNED", "nm4-env": "ANY"},
                }
                (kit / f"n{n}").mkdir(parents=True)
                (kit / f"n{n}" / "expect.json").write_text(json.dumps(expect))
                files = {
                    "c/construct.jsonl": [record(f"c{i}", None, ok) for i in range(3)] + [record("bad", self.REFUSAL)],
                    "mb/construct.jsonl": [record("k1", None, ok)],
                    "mb/measures.jsonl": [record("m1", self.REFUSAL, {}), record("m2", self.REFUSAL, {})],
                    "mw/construct.jsonl": [record("k1", None, ok), record("k1", None, ok)],
                    "mw/measures.jsonl": [record("m3", None, ok), record("stray", None, ok)],
                    "mwd/construct.jsonl": [record("k2", None, ok)],
                    "mwd/measures.jsonl": [record("m4", None, ok) + "\n" + "x" * outcomes.COPY_MAX],
                    # Null-model records carry "error" only when there is one, plus one environment record.
                    "nm/nm.jsonl": [json.dumps({"case": "nm-env", "part": "env", "notes": "", "outputs": {"v": 1}}),
                                    json.dumps({"case": "n1", "part": "call", "seed": 7, "outputs": ok}),
                                    json.dumps({"case": "n2", "part": "call", "seed": 8, "outputs": {},
                                                "error": {"identifier": "MATLAB:UndefinedFunction",
                                                          "message": "Undefined function 'x'."}}),
                                    # No error and empty outputs (a truncated record) is EMPTY, never RETURNED.
                                    json.dumps({"case": "n3", "part": "call", "seed": 9, "outputs": {}})],
                    "nm4/nm4.jsonl": [json.dumps({"case": "nm4-env", "part": "env", "outputs": {}}),
                                      json.dumps({"case": "s1", "part": "sw", "seed": 9, "outputs": ok})],
                }
                for key, lines in files.items():
                    path = res / f"n{n}" / key
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("\n".join(lines) + "\n")
            proc = subprocess.run([sys.executable, "-I", "-B", str(HERE / "outcomes.py"), str(kit), str(res), str(out)],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("G2O n268 mb: 1 RETURNED, 2 REFUSED", proc.stdout)
            rows, bad = run_verdict.read_outcomes((out / "timing" / "outcomes.tsv").read_bytes())
            self.assertEqual(len(rows), 2 * 21)   # per atlas: 18 expected cases (1 missing), a duplicate, a stray, an unreadable line
            self.assertIn("G2O n268 nm: 2 RETURNED, 1 REFUSED, 1 EMPTY", proc.stdout)
            self.assertIn("G2O n268 nm4: 1 RETURNED, 1 EMPTY", proc.stdout)
            got = sorted(b.split(" ", 1)[1] for b in bad if b.startswith("n379 "))
            self.assertEqual(got, sorted([
                "cm/measures.jsonl cm1 MISSING: no file",
                "mb/measures.jsonl m1 REFUSED GraphVar:unknownMeasure: M34 is not a known measure",
                "mb/measures.jsonl m2 REFUSED GraphVar:unknownMeasure: M34 is not a known measure",
                "mw/construct.jsonl k1 DUPLICATE",
                "mw/measures.jsonl stray UNEXPECTED",
                "mwd/measures.jsonl - UNREADABLE: not JSON: Expecting value: line 1 column 1 (char 0)",
                "nm/nm.jsonl n2 REFUSED MATLAB:UndefinedFunction: Undefined function 'x'.",
                "nm/nm.jsonl n3 EMPTY",
            ]))
            # A refused null-model call is named with its identifier and message; the environment records are not cases.
            self.assertIn(("379", "nm", "nm.jsonl", "n2", "RETURNED", "REFUSED", "MATLAB:UndefinedFunction",
                           "Undefined function 'x'."), rows)
            self.assertIn(("379", "nm", "nm.jsonl", "n1", "RETURNED", "RETURNED", "", ""), rows)
            self.assertIn(("379", "nm", "nm.jsonl", "n3", "RETURNED", "EMPTY", "", ""), rows)
            # The deliberate refusal input may refuse; its record is kept.
            self.assertIn(("379", "c", "construct.jsonl", "bad", "ANY", "REFUSED", "GraphVar:unknownMeasure",
                           "M34 is not a known measure"), rows)
            # (b): the small case-record files are in the draw record, verbatim; the big one by size and digest.
            small = out / "outputs" / "n268"
            self.assertEqual((small / "mb" / "measures.txt").read_text(), (res / "n268/mb/measures.jsonl").read_text())
            self.assertEqual((small / "cm" / "measures.txt").read_text(), "MISSING\n")
            self.assertRegex((small / "mwd" / "measures.txt").read_text(), r"\ATOO_BIG [0-9]+ [0-9a-f]{64}\n\Z")
            names = sorted(str(p.relative_to(out)) for p in out.rglob("*.txt"))
            self.assertEqual(names, sorted(f"outputs/n{n}/{s}/{f.split('.')[0]}.txt"
                                           for n in make_input.ATLASES for s, f in make_input.STEP_FILES
                                           if f"{s}/{f}" not in outcomes.NO_COPY))   # the null models: judged, not kept
            self.assertEqual(outcomes.NO_COPY, {"nm/nm.jsonl", "nm4/nm4.jsonl", "nm2/nm2.jsonl"})

    def test_the_draw_record_stays_under_the_verdict_limits(self):
        """Worst case: every copied file at COPY_MAX, every outcome line at its longest (expected keys, every measure
        line, ref_nm2's other records as wildcard lines) and the nm2 records table. The raw nm2 watch log is not in the
        draw record (only in the g2timing artifact), so a long job cannot push it past the member limit."""
        copied = [f"{s}/{f}" for s, f in make_input.STEP_FILES if f"{s}/{f}" not in outcomes.NO_COPY]
        copies = len(make_input.ATLASES) * len(copied) * outcomes.COPY_MAX
        line = 4 + 4 + 40 + 160 + 60 + 11 + 10 + 120 + outcomes.MAX_TEXT + 9
        table = (2 * (CASES_PER_ATLAS + NM2_OTHER_RECORDS) + 1) * line       # + the header line
        records = 2 * 2 * (8 + 8) * (4 + 8 + 8 + 24 + 8 + 120 + 4 * 12 + 11)   # per atlas and run: 8 swp + kinds
        self.assertLess(outcomes.COPY_MAX, run_verdict.MAX_MEMBER)
        self.assertLess(table, run_verdict.MAX_MEMBER)
        self.assertLess(records, run_verdict.MAX_MEMBER)
        text = WORKFLOW.read_text()
        self.assertIn("            results/session/timing/nm2_records.tsv\n", text)
        self.assertNotIn("results/session/timing/nm2_watch.tsv\n", text.split("- name: Draw record", 1)[1])
        self.assertIn("--member timing/nm2_records.tsv", text)
        self.assertNotIn("--member timing/nm2_watch.tsv", text)
        self.assertLess(copies + table + records + (64 << 10), run_verdict.MAX_ARCHIVE)   # before any compression

    def test_the_fetch_step_names_both_sources(self):
        text = WORKFLOW.read_text()
        self.assertNotIn("from NITRC", text)
        self.assertIn("- name: Fetch and verify GraphVar 2.03a (this repository's mirror, then NITRC;", text)
        self.assertIn('python3 -I -B firstblind/g2-timing/outcomes.py "$G2T_KIT" results/g2t results/session', text)



ARR = {"size": [1, 2], "hex": ["3ff0000000000000", "4000000000000000"]}
NEG = {"error": "GV:measure:negativeWeights", "message": "Distance - UND/DIR needs non-negative weights"}
RULED = {"expect": "REFUSED", "identifier": "GV:measure:negativeWeights", "ruling": "graphvar-spec DEVIATIONS 18"}


def judge(lines, expect, name, tmp):
    path = pathlib.Path(tmp) / name
    path.write_text("\n".join(lines) + "\n")
    rows = outcomes.judge_file(path, expect, name)
    table = "\t".join(outcomes.HEADER) + "\n" + "".join(
        "\t".join(("268", "s", label, case, exp, outcome, str(n), ident, msg)) + "\n"
        for label, case, exp, outcome, n, ident, msg in rows)
    return rows, run_verdict.read_outcomes(table.encode())[1]


class PerMeasure(unittest.TestCase):
    """Lead ruling Q2: every measure judged on its own; ruled refusals listed in expect.json with the ruling."""

    def test_each_measure_is_a_line_and_a_ruled_refusal_must_refuse_with_its_identifier(self):
        expect = {"m1": "RETURNED", "m1/M34": "RETURNED", "m1/M35": "RETURNED", "m1/M43": RULED, "m1/M44": RULED,
                  "m1/M45": RULED, "m1/M46": "RETURNED", "m1/M47": "RETURNED", "m1/M48": RULED, "m1/M49": "RETURNED"}
        outputs = {"M34": ARR, "M35": {"size": [379, 379], "sha256": "0" * 64}, "M43": NEG,
                   "M44": ARR,                                              # ruled refusal that returned: fails
                   "M45": {"error": "GV:other", "message": "x"},            # ruled refusal, wrong identifier: fails
                   "M46": {"error": "GV:measure:swpNoWeight", "message": "no weight"},   # unruled refusal: fails
                   "M47": {},                                               # no array: EMPTY, fails
                   "M48": {"error": "GV:measure:negativeWeights", "message": "m"},
                   "M77": ARR}                                              # not asked for: UNEXPECTED
        with tempfile.TemporaryDirectory() as tmp:
            rows, bad = judge([record("m1", [], outputs)], expect, "measures.jsonl", tmp)
        got = {case: (label, exp, outcome, n, ident) for label, case, exp, outcome, n, ident, msg in rows}
        self.assertEqual(got["m1"], ("measures.jsonl", "RETURNED", "RETURNED", 2 + 379 * 379 + 2 + 2, ""))
        self.assertEqual(got["m1/M34"], ("measures.jsonl:measure", "RETURNED", "RETURNED", 2, ""))
        self.assertEqual(got["m1/M35"][2:4], ("RETURNED", 379 * 379))
        self.assertEqual(got["m1/M43"], ("measures.jsonl:measure", "REFUSED:GV:measure:negativeWeights", "REFUSED", 0,
                                         "GV:measure:negativeWeights"))
        self.assertEqual(got["m1/M44"][2], "RETURNED")
        self.assertEqual(got["m1/M47"][2], "EMPTY")
        self.assertEqual(got["m1/M49"][2], "MISSING")
        self.assertEqual(got["m1/M77"][1:3], ("-", "UNEXPECTED"))
        failing = sorted(b.split()[2] for b in bad)
        self.assertEqual(failing, ["m1/M44", "m1/M45", "m1/M46", "m1/M47", "m1/M49", "m1/M77"])
        self.assertIn("n268 s/measures.jsonl:measure m1/M46 REFUSED GV:measure:swpNoWeight: no weight", bad)

    def test_a_refused_or_missing_record_fails_every_measure_it_should_have(self):
        expect = {"m1": "RETURNED", "m1/M01": "RETURNED", "m1/M02": RULED, "m2": "RETURNED", "m2/M01": "RETURNED"}
        with tempfile.TemporaryDirectory() as tmp:
            rows, bad = judge([record("m1", {"identifier": "GV:x", "message": "y"}, {})], expect, "measures.jsonl", tmp)
        got = {case: outcome for label, case, exp, outcome, n, ident, msg in rows}
        self.assertEqual(got, {"m1": "REFUSED", "m1/M01": "MISSING", "m1/M02": "MISSING", "m2": "MISSING",
                               "m2/M01": "MISSING"})
        self.assertEqual(len(bad), 5)

    def test_the_verdict_reads_ruled_refusals_and_refuses_malformed_ones(self):
        header = "\t".join(outcomes.HEADER) + "\n"
        line = lambda exp, outcome, ident: f"268\tmwd\tmeasures.jsonl:measure\tm/M43\t{exp}\t{outcome}\t0\t{ident}\tx\n"
        ok = (header + line("REFUSED:GV:measure:negativeWeights", "REFUSED", "GV:measure:negativeWeights")).encode()
        self.assertEqual(run_verdict.read_outcomes(ok)[1], [])
        for exp, outcome, ident in (("REFUSED:GV:measure:negativeWeights", "RETURNED", ""),
                                    ("REFUSED:GV:measure:negativeWeights", "REFUSED", "GV:other"),
                                    ("REFUSED:GV:measure:negativeWeights", "EMPTY", ""),
                                    ("RETURNED", "REFUSED", "GV:measure:negativeWeights")):
            with self.subTest(exp=exp, outcome=outcome, ident=ident):
                self.assertEqual(len(run_verdict.read_outcomes((header + line(exp, outcome, ident)).encode())[1]), 1)
        for exp in ("REFUSED", "REFUSED:", "REFUSED:a b", "refused:x"):
            with self.subTest(exp=exp), self.assertRaises(run_verdict.VerdictError):
                run_verdict.read_outcomes((header + line(exp, "REFUSED", "x")).encode())
        rows, _ = run_verdict.read_outcomes(ok * 1)
        summary = "\n".join(run_verdict.outcome_summary([rows, rows]))
        self.assertIn("| 268 | mwd | measures.jsonl:measure | GV:measure:negativeWeights | ruled refusal, e.g. x | 2 |",
                      summary)

    def test_the_kit_judges_every_measure_and_lists_mwds_ruled_refusals(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = pathlib.Path(tmp) / "kit"
            make_input.write_kit(int((HERE / "SEED").read_text()), "smoke", str(kit))
            for n in make_input.ATLASES:
                expect = json.loads((kit / f"n{n}" / "expect.json").read_text())
                (dense,) = json.loads((kit / f"n{n}" / "mwd" / "measures.json").read_text())
                outputs = {m: NEG if m in make_input.NEGATIVE_WEIGHT_RULINGS else ARR for m in dense["measures"]}
                rows, bad = judge([record(dense["case"], [], outputs)], expect["mwd/measures.jsonl"], "measures.jsonl",
                                  tmp)
                self.assertEqual(bad, [])
                self.assertEqual(sum(r[3] == "REFUSED" for r in rows), 24)
                self.assertEqual(len(rows), 1 + 38)
                # The same record with every measure returned fails exactly the 24 ruled ones.
                outputs = {m: ARR for m in dense["measures"]}
                rows, bad = judge([record(dense["case"], [], outputs)], expect["mwd/measures.jsonl"], "measures.jsonl",
                                  tmp)
                self.assertEqual(len(bad), 24)


def swp(call, option, field="call", error=None, outputs=None):
    """A small-world propensity record shaped like battery 2's (keys args, call, case, graph, notes, option, outputs);
    FIELD says which field carries the call's case id: "call" itself, or the record's own "case"."""
    rec = {"case": f"swp-{option}-{call}" if field == "call" else f"swp-{call}-{option}", "graph": "g", "args": [],
           "option": option, "notes": {}, "outputs": {"SWP": ARR} if outputs is None else outputs,
           "call": call if field == "call" else "small_world_propensity"}
    if error is not None:
        rec["error"] = error
    return json.dumps(rec)


class Nm2Judging(unittest.TestCase):
    """Lead ruling Q1 (c): each call's small-world propensity record must return under options a and b; every other
    record ref_nm2 writes is ANY, one line each under its kind and its own case label."""
    CALLS = ("g2t-268-nm2-0001-small_world_propensity-g_268_s1", "g2t-268-nm2-0002-small_world_propensity-g_268_s1")

    def expect(self):
        return {f"{c}#{o}": "RETURNED" for c in self.CALLS for o in ("a", "b")} | {"*": "ANY"}

    def test_a_full_draw_passes_and_shows_every_kind(self):
        c1, c2 = self.CALLS
        lines = [json.dumps({"case": "env", "part": "env", "version": "x", "outputs": {}, "notes": ""}),
                 json.dumps({"case": "state", "part": "state", "outputs": {"state": ARR}, "notes": ""}),
                 json.dumps({"case": "craft-n2-k1-base", "part": "craft", "n": 2, "k": 1, "u": [0.5], "outputs": {"p": ARR}}),
                 json.dumps({"case": "seeds-8-2-1", "part": "seeds", "n": 8, "k": 2, "seed": 1, "outputs": {"p": ARR}}),
                 json.dumps({"case": "seeds-8-2-1", "part": "seeds", "n": 8, "k": 2, "seed": 1, "outputs": {"p": ARR}}),
                 swp(c1, "a"), swp(c1, "b"),                       # "call" holds the call's case id
                 swp(c2, "a", field="case"), swp(c2, "b", field="case")]   # or the record's case contains it
        with tempfile.TemporaryDirectory() as tmp:
            rows, bad = judge(lines, self.expect(), "nm2.jsonl", tmp)
        self.assertEqual(bad, [])
        labels = sorted({r[0] for r in rows})
        self.assertEqual(labels, ["nm2.jsonl:craft", "nm2.jsonl:env", "nm2.jsonl:seeds", "nm2.jsonl:state",
                                  "nm2.jsonl:swp"])
        swp_rows = sorted((r[1], r[2], r[3]) for r in rows if r[0] == "nm2.jsonl:swp")
        self.assertEqual(swp_rows, [(f"{c}#{o}", "RETURNED", "RETURNED") for c in self.CALLS for o in ("a", "b")])
        anys = [(r[0], r[1], r[2], r[3]) for r in rows if r[2] == "ANY"]
        self.assertIn(("nm2.jsonl:env", "env", "ANY", "EMPTY"), anys)          # recorded, not judged
        self.assertEqual(sum(r[1] == "seeds-8-2-1" for r in rows), 2)          # a repeated label is recorded twice

    def test_a_missing_refused_or_unmatched_option_fails(self):
        c1, c2 = self.CALLS
        lines = [swp(c1, "a"),
                 swp(c1, "b", error={"identifier": "MATLAB:UndefinedFunction", "message": "Undefined function"}),
                 swp(c2, "a"), swp(c2, "a"),                               # duplicate a, no b
                 swp("g2t-268-nm2-0009-small_world_propensity-x", "a"),   # no such call
                 swp(c2, "g"),                                             # an option the kit does not expect
                 json.dumps({"case": "craft-x", "part": "craft", "outputs": {}, "error": {"identifier": "e", "message": "m"}}),
                 "{truncated"]
        with tempfile.TemporaryDirectory() as tmp:
            rows, bad = judge(lines, self.expect(), "nm2.jsonl", tmp)
        failing = sorted(" ".join(b.split()[1:3]) for b in bad)
        self.assertEqual(failing, sorted([
            f"s/nm2.jsonl:swp {c1}#b", f"s/nm2.jsonl:swp {c2}#a", f"s/nm2.jsonl:swp {c2}#b",
            "s/nm2.jsonl:swp swp-a-g2t-268-nm2-0009-small_world_propensity-x", f"s/nm2.jsonl:swp swp-g-{c2}",
            "s/nm2.jsonl:- -"]))
        # The refused craft record is ANY: recorded with its identifier, not failed.
        self.assertIn(("nm2.jsonl:craft", "craft-x", "ANY", "REFUSED", 0, "e", "m"), rows)

    def test_no_record_or_no_file_is_missing_for_every_option(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = outcomes.judge_file(pathlib.Path(tmp) / "none.jsonl", self.expect(), "nm2.jsonl")
        self.assertEqual(sorted((r[0], r[3], r[6]) for r in rows), [("nm2.jsonl:swp", "MISSING", "no file")] * 4)


class Nm2Times(unittest.TestCase):
    """Lead ruling Q1 (e): each small-world propensity record's bytes and seconds, per option, from the watch log."""

    def test_record_times_per_run_and_option(self):
        recs = [json.dumps({"case": "env", "part": "env", "outputs": {}}),
                json.dumps({"case": "c1", "part": "craft", "outputs": {"p": ARR}}),
                swp("g2t-268-nm2-0001-x", "a", outputs={"W": {"size": [1, 1], "hex": ["0" * 16] * 1}, "pad": "x" * 3000}),
                swp("g2t-268-nm2-0001-x", "b", outputs={"W": {"size": [1, 1], "hex": ["0" * 16] * 1}, "pad": "y" * 5000})]
        data = ("\n".join(recs) + "\n").encode()
        ends, total = [], 0
        for r in recs:
            total += len(r) + 1
            ends.append(total)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            final = tmp / "g2t" / "n268" / "nm2" / "nm2.jsonl"
            final.parent.mkdir(parents=True)
            final.write_bytes(data)
            f = "results/g2t/n268/nm2/nm2.jsonl"
            s0, p0 = 10 ** 18, 10 ** 18 + 600 * 10 ** 9
            log = ["epoch_ns\tfile\tinode\tbytes", f"{s0 - 5}\t{f}\t-\t-",
                   f"{s0}\t{f}\t11\t0", f"{s0 + 10 ** 9}\t{f}\t11\t{ends[1]}",
                   f"{s0 + 3 * 10 ** 9}\t{f}\t11\t{ends[2] - 100}",              # a record short of its end ...
                   f"{s0 + 4 * 10 ** 9}\t{f}\t11\t{ends[2]}",                    # ... is not yet written
                   f"{s0 + 11 * 10 ** 9}\t{f}\t11\t{ends[3]}",
                   f"{s0 + 12 * 10 ** 9}\t{f}\t-\t-",                            # sealed away by the pair gate
                   f"{p0}\t{f}\t29\t{ends[1]}", f"{p0 + 6 * 10 ** 9}\t{f}\t29\t{ends[3]}"]   # probed: a and b at once
            (tmp / "session" / "timing").mkdir(parents=True)
            (tmp / "session" / "timing" / "nm2_watch.tsv").write_text("\n".join(log) + "\n")
            outcomes.nm2_records(tmp / "g2t", tmp / "session")
            table = [l.split("\t") for l in (tmp / "session" / "timing" / "nm2_records.tsv").read_text().splitlines()]
        self.assertEqual(tuple(table[0]), outcomes.RECORDS_HEADER)
        got = {(r[1], r[3], r[4]): (r[6], r[7], r[9], r[10]) for r in table[1:]}
        size_a, size_b = ends[2] - ends[1], ends[3] - ends[2]
        self.assertEqual(got[("clean", "swp", "a")], ("1", str(size_a), "4.000", "3.000"))
        self.assertEqual(got[("clean", "swp", "b")], ("1", str(size_b), "11.000", "7.000"))
        self.assertEqual(got[("clean", "env", "-")][0], "1")
        self.assertEqual(got[("clean", "craft", "-")][3], "0.000")
        self.assertEqual(got[("probed", "swp", "a")][2:], ("6.000", "6.000"))   # written at the end: split unknown
        self.assertEqual(got[("probed", "swp", "b")][2:], ("6.000", "0.000"))
        self.assertEqual(len(table), 1 + 2 * 4)

    def test_a_new_file_on_a_reused_inode_starts_a_new_run(self):
        """The pair gate renames the clean file away, so its inode stays taken; if a filesystem ever reused it, the
        file shrinking back is still the start of the probed run."""
        rows = [(1, "7", 10), (2, "7", 500), (3, "7", 900), (9, "7", 40), (10, "7", 900)]
        self.assertEqual(outcomes.series(rows), [rows[:3], rows[3:]])
        self.assertEqual(outcomes.series([(1, "7", 10), (2, "8", 20), (3, "8", 20)]),
                         [[(1, "7", 10)], [(2, "8", 20), (3, "8", 20)]])

    def test_no_watch_log_gives_sizes_and_unknown_times(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            final = tmp / "g2t" / "n379" / "nm2" / "nm2.jsonl"
            final.parent.mkdir(parents=True)
            final.write_text(swp("g2t-379-nm2-0001-x", "b") + "\n")
            outcomes.nm2_records(tmp / "g2t", tmp / "session")
            table = [l.split("\t") for l in (tmp / "session" / "timing" / "nm2_records.tsv").read_text().splitlines()]
        self.assertEqual(table[1][:5] + table[1][9:], ["379", "untimed", "1", "swp", "b", "unknown", "unknown"])

    def test_the_watcher_logs_size_changes_and_stops_by_its_pid(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            log, watched = tmp / "watch.tsv", tmp / "nm2.jsonl"
            proc = subprocess.Popen([str(HERE / "watch_nm2.sh"), str(log), str(watched)])
            try:
                import time
                time.sleep(0.8)
                watched.write_text("x" * 10)
                time.sleep(1.2)
                watched.write_text("x" * 25)
                time.sleep(1.2)
            finally:
                proc.terminate()                                          # this test's own child, by its PID
                proc.wait(timeout=10)
            rows = [l.split("\t") for l in log.read_text().splitlines()]
        self.assertEqual(rows[0], ["epoch_ns", "file", "inode", "bytes"])
        self.assertEqual([r[3] for r in rows[1:]], ["-", "10", "25"])
        self.assertTrue(all(r[1] == str(watched) and r[0].isdigit() for r in rows[1:]))
        self.assertTrue(rows[2][2].isdigit() and rows[2][2] == rows[3][2])


class G2StepNm2(unittest.TestCase):
    def test_nm2_calls_ref_nm2_on_its_folder_and_drops_swp_local_before_anything_reads_the_outputs(self):
        source = (HERE / "g2_step.m").read_text()
        self.assertIn("calls = {'ref_nm2', @() ref_nm2(bct, gv, fullfile(k, 'nm2'), o), 'nm2.jsonl'};", source)
        timed, drop = source.index("feval(calls{i, 2});"), source.index("remove_swp_local(o);")
        count = source.index("count_returned(fullfile(o, calls{i, 3}))")
        self.assertLess(timed, drop)                                     # outside the timed call
        self.assertLess(drop, count)                                     # before the step is judged or compared
        self.assertIn("local = fullfile(o, 'swp_local');", source)
        self.assertIn("rmdir(local, 's');", source)
        self.assertEqual(step_calls()["nm2"], [("ref_nm2", "ref_nm2", "nm2", "ref_nm2", "nm2.jsonl")])


if __name__ == "__main__":
    unittest.main()
