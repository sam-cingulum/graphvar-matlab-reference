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
FAMILIES = ("c", "mb", "mw", "cm", "nm", "nm4", "mwd")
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
KNOWN_READS = {
    "construct": ("construct.json", "matrices.json"),
    "g1measures": ("construct.json", "matrices.json", "measures.json"),
    "p2cmeasures": ("cmeasures.json", "matrices.json", "../p103/matrices.json", "../phase1/matrices.json",
                    "../phase1/construct.json"),
    "ref_nm": ("nm.json",),
    "ref_nm4": ("nm4.json", "nm.json"),
}
# The case-record file each ref_phase1 mode writes (run 49406141318's outputs.tsv; ref-p2c.yml for p2cmeasures).
WRITES = {"construct": "construct.jsonl", "g1measures": "measures.jsonl", "p2cmeasures": "measures.jsonl"}
# The record file each null-model driver writes (run 49406141318's outputs.tsv; graphvar-spec reference/nm/outputs).
NM_WRITES = {"ref_nm": "nm.jsonl", "ref_nm4": "nm4.jsonl"}
# Cases expect.json lists per atlas (c 130, cm 2, mb/mw/mwd 4+4+1 twice, nm 18 calls + env, nm4 4 cases + env);
# StepInputs pins it against the generated kit, the draw-record limit test uses it.
CASES_PER_ATLAS = 130 + 2 + 9 + 9 + 19 + 5


def step_calls():
    """{family: [(label, function, folder, mode, checked file)]} as g2_step.m's switch spells them."""
    source = (HERE / "g2_step.m").read_text()
    block = source.split("switch family\n", 1)[1].split("\nend\n", 1)[0]
    out = {}
    for part in re.split(r"\n    case ", "\n" + block)[1:]:
        head, body = part.split("\n", 1)
        calls = re.findall(r"'(\w+)', @\(\) (ref_phase1|ref_nm4|ref_nm)\(bct, (?:gv, )?fullfile\(k, "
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
        self.assertEqual(text.count("graph_session_clean("), 14)
        self.assertEqual(text.count("graph_session_probed("), 14)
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
            self.assertEqual(outcomes.NO_COPY, {"nm/nm.jsonl", "nm4/nm4.jsonl"})

    def test_the_draw_record_stays_under_the_verdict_limits(self):
        """Worst case: every copied file at COPY_MAX and every outcome line at its longest."""
        copied = [f"{s}/{f}" for s, f in make_input.STEP_FILES if f"{s}/{f}" not in outcomes.NO_COPY]
        copies = len(make_input.ATLASES) * len(copied) * outcomes.COPY_MAX
        line = 4 + 4 + 16 + 40 + 9 + 11 + 10 + 120 + outcomes.MAX_TEXT + 9
        table = 2 * (CASES_PER_ATLAS + 1) * line                             # + the header line
        self.assertLess(outcomes.COPY_MAX, run_verdict.MAX_MEMBER)
        self.assertLess(table, run_verdict.MAX_MEMBER)
        self.assertLess(copies + table + (64 << 10), run_verdict.MAX_ARCHIVE)   # before any compression

    def test_the_fetch_step_names_both_sources(self):
        text = WORKFLOW.read_text()
        self.assertNotIn("from NITRC", text)
        self.assertIn("- name: Fetch and verify GraphVar 2.03a (this repository's mirror, then NITRC;", text)
        self.assertIn('python3 -I -B firstblind/g2-timing/outcomes.py "$G2T_KIT" results/g2t results/session', text)


if __name__ == "__main__":
    unittest.main()
