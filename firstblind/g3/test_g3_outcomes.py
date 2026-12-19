"""Tests of firstblind/g3/g3_outcomes.py on a kit built here and fabricated results trees (the driver's layout: a begin
record, then the job's record, per job). Python 3 stdlib; python3 -I -B firstblind/g3/test_g3_outcomes.py"""
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import sys
import contextlib
import tempfile
import unittest
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
import g3_outcomes as go  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MI = load("g3_make_input", HERE / "make_input.py")
VERDICT = load("gate_run_verdict", REPO / "gate" / "run_verdict.py")
KIT = {}


def kit_files():
    if not KIT:
        KIT.update(MI.build_kit(1, "timing", "dev1"))
    return KIT


def rec(case, part="job", outputs=None, error=None, **notes):
    r = {"case": case, "part": part, "outputs": {"res": {"size": [1, 1], "hex": ["0" * 16]}} if outputs is None else outputs,
         "notes": notes}
    if error is not None:
        r["error"] = error
    return r


def begin(case):
    return {"case": case + "-begin", "part": "begin", "outputs": {}, "notes": {}}


class OutcomeTests(unittest.TestCase):
    def setUp(self):
        base = pathlib.Path(os.environ.get("TMPDIR") or HERE)
        self.dir = pathlib.Path(tempfile.mkdtemp(dir=base))
        self.kit, self.results, self.out = self.dir / "kit", self.dir / "results", self.dir / "session"
        for d in (self.kit, self.results, self.out):
            d.mkdir()
        files = kit_files()
        for name in ("jobs.json", "expect.json"):
            (self.kit / name).write_bytes(files[name])
        self.jobs = json.loads(files["jobs.json"])
        self.expect = json.loads(files["expect.json"])
        self.by_id = {j["id"]: j for j in self.jobs["jobs"]}
        self.parts = {p["name"]: p for p in self.jobs["parts"]}

    def tearDown(self):
        shutil.rmtree(self.dir)

    def matlab_jobs(self, part):
        return [j for j in self.parts[part]["jobs"] if self.by_id[j]["mode"] != "engine-only"]

    def write_part(self, part, records):
        (self.results / f"g3_{part}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))

    def clean_tree(self, skip=()):
        """Every part's file as the driver writes it: finish jobs return, a prefix job with an identifier refuses with it."""
        for name, p in self.parts.items():
            if name in skip or name in ("env", "inj"):
                continue
            if name == "fn":
                self.write_part("fn", [r for c in p["calls"] for r in (begin(c), rec(c, "fn"))])
                continue
            out = []
            for j in self.matlab_jobs(name):
                ex = self.expect[j]
                err = {"identifier": ex["identifier"], "message": "m"} if ex["class"] == "prefix" and ex.get("identifier") else None
                out += [begin(j), rec(j, error=err, outputs={} if err else None)]
            if out:
                self.write_part(name, out)
        if "env" not in skip:
            env = [rec(f"g3-env{i}", "env") for i in range(go.ENV_RECORDS)] + \
                  [rec(f"g3-inj-x{i}", "inj") for i in range(go.INJ_RECORDS)]
            (self.results / "g3_env.jsonl").write_text("".join(json.dumps(r) + "\n" for r in env))

    def judge(self):
        rows, observed = go.run(self.kit, self.results)
        return rows, observed

    def bad(self, rows):
        text = "\n".join(["\t".join(go.HEADER)] + ["\t".join(str(x) for x in r) for r in rows]) + "\n"
        table, bad = VERDICT.read_outcomes(text.encode())
        return bad

    def test_a_clean_tree_is_judged_clean_by_the_run_verdict(self):
        self.clean_tree()
        rows, observed = self.judge()
        self.assertEqual(self.bad(rows), [])
        self.assertTrue({r[5] for r in rows} <= {"RETURNED", "REFUSED"})
        self.assertIn("RETURNED", {r[5] for r in rows})
        jobs = sum(len(self.matlab_jobs(p)) for p in self.parts if p not in ("env", "inj", "fn"))
        self.assertEqual(len(observed), jobs + len(self.parts["fn"]["calls"]))
        self.assertEqual(sum(r[1] == "env" for r in rows), go.ENV_RECORDS + go.INJ_RECORDS)

    def test_main_writes_both_tables_with_the_header_the_verdict_reads(self):
        self.clean_tree()
        self.assertEqual(go.main([str(self.kit), str(self.results), str(self.out)]), 0)
        text = (self.out / "timing" / "outcomes.tsv").read_bytes()
        table, bad = VERDICT.read_outcomes(text)
        self.assertEqual(bad, [])
        self.assertTrue((self.out / "timing" / "observed.tsv").read_text().startswith("part\tjob\toutcome\t"))

    def test_expectations_follow_the_registered_class(self):
        self.clean_tree()
        rows, _ = self.judge()
        exp = {r[3]: r[4] for r in rows}
        for j, ex in self.expect.items():
            if ex["mode"] == "engine-only":
                self.assertNotIn(j, exp)
            elif ex["class"] == "finish":
                self.assertEqual(exp[j], "RETURNED", j)
            elif ex["class"] == "open":
                self.assertEqual(exp[j], "ANY", j)
            elif ex["class"] == "prefix":
                self.assertTrue(exp[j] == "ANY" or exp[j].startswith("REFUSED:"), (j, exp[j]))

    def first_finish(self):
        for j, ex in self.expect.items():
            if ex["class"] == "finish" and ex["mode"] == "matlab":
                return j, self.by_id[j]["part"]
        raise AssertionError("no finish job")

    def edit(self, part, f):
        path = self.results / f"g3_{part}.jsonl"
        recs = [json.loads(l) for l in path.read_text().splitlines()]
        path.write_text("".join(json.dumps(r) + "\n" for r in f(recs)))

    def test_a_missing_job_a_crash_and_a_missing_file_are_missing(self):
        self.clean_tree()
        j, part = self.first_finish()
        self.edit(part, lambda r: [x for x in r if x["case"] not in (j, j + "-begin")])
        rows, _ = self.judge()
        self.assertTrue(any(r[3] == j and r[5] == "MISSING" for r in rows))
        self.assertTrue(self.bad(rows))
        self.clean_tree()
        self.edit(part, lambda r: [x for x in r if x["case"] != j])           # a begin record and nothing after it
        rows, _ = self.judge()
        self.assertTrue(any(r[3] == j and r[5] == "MISSING" and "crash" in r[8] for r in rows))
        (self.results / f"g3_{part}.jsonl").unlink()
        rows, _ = self.judge()
        self.assertTrue(any(r[3] == j and r[5] == "MISSING" for r in rows))

    def test_a_refusal_where_the_kit_expects_a_return_fails_the_verdict(self):
        self.clean_tree()
        j, part = self.first_finish()
        def edit(r):
            for x in r:
                if x["case"] == j:
                    x["error"] = {"identifier": "MATLAB:x", "message": "boom"}
            return r
        self.edit(part, edit)
        rows, _ = self.judge()
        bad = self.bad(rows)
        self.assertEqual(len(bad), 1)
        self.assertIn("MATLAB:x", bad[0])

    def test_a_duplicate_a_wrong_part_and_an_unlisted_record_are_flagged(self):
        self.clean_tree()
        j, part = self.first_finish()
        self.edit(part, lambda r: r + [rec(j)])
        self.assertTrue(any(r[3] == j and r[5] == "DUPLICATE" for r in self.judge()[0]))
        self.clean_tree()
        self.edit(part, lambda r: r + [rec("J-not-in-kit")])
        self.assertTrue(any(r[3] == "J-not-in-kit" and r[5] == "UNEXPECTED" for r in self.judge()[0]))
        self.clean_tree()
        def edit(r):
            for x in r:
                if x["case"] == j:
                    x["part"] = "fn"
            return r
        self.edit(part, edit)
        rows, _ = self.judge()
        self.assertTrue(any(r[3] == j and r[5] == "UNREADABLE" for r in rows))
        self.assertTrue(any(r[3] == j and r[5] == "MISSING" for r in rows))

    def test_an_unreadable_line_is_flagged(self):
        self.clean_tree()
        j, part = self.first_finish()
        with open(self.results / f"g3_{part}.jsonl", "a") as f:
            f.write("{not json\n")
        self.assertTrue(any(r[5] == "UNREADABLE" for r in self.judge()[0]))

    def test_an_engine_only_job_the_driver_wrote_is_unexpected(self):
        self.clean_tree()
        eo = [j for j, ex in self.expect.items() if ex["mode"] == "engine-only"]
        self.assertTrue(eo)
        j = eo[0]
        part = self.by_id[j]["part"]
        path = self.results / f"g3_{part}.jsonl"
        recs = [json.loads(l) for l in path.read_text().splitlines()] if path.is_file() else []
        path.write_text("".join(json.dumps(r) + "\n" for r in recs + [begin(j), rec(j)]))
        rows, _ = self.judge()
        self.assertTrue(any(r[3] == j and r[5] == "UNEXPECTED" for r in rows))

    def test_the_env_file_is_counted(self):
        self.clean_tree()
        path = self.results / "g3_env.jsonl"
        lines = path.read_text().splitlines()
        path.write_text("\n".join(lines[:-1]) + "\n")
        rows, _ = self.judge()
        self.assertTrue(any(r[3] == "inj-records" and r[5] == "UNEXPECTED" for r in rows))
        path.write_text("\n".join(lines + [json.dumps(begin("g3-env0"))]) + "\n")
        self.assertTrue(any(r[5] == "UNEXPECTED" and "only env and inj" in r[8] for r in self.judge()[0]))
        path.unlink()
        self.assertTrue(any(r[3] == "g3_env" and r[5] == "MISSING" for r in self.judge()[0]))

    def test_observed_carries_counts_and_dialog_titles_and_no_words(self):
        self.clean_tree()
        j, part = self.first_finish()
        def edit(r):
            for x in r:
                if x["case"] == j:
                    x["notes"] = {"counts": [0, 4], "dialogs": [{"title": "Found negative Values"}],
                                  "item_e": {"degrees_dir": 2}, "wraplog": [{"kind": "meas", "si1_nan_extra": 0}]}
            return r
        self.edit(part, edit)
        _, observed = self.judge()
        row = [o for o in observed if o[1] == j][0]
        self.assertEqual(row, (part, j, "RETURNED", "", "[0,4]", "Found negative Values", '{"degrees_dir":2}', "[0]"))
        text = (self.out / "timing" / "observed.tsv")
        go.main([str(self.kit), str(self.results), str(self.out)])
        self.assertNotIn("0" * 16, text.read_text())


class ExactOutcomeTests(unittest.TestCase):
    """The profile g3 (kit smoke, holdout) has no ANY; the timing profile's ANY never accepts EMPTY; the registration."""

    def setUp(self):
        base = pathlib.Path(os.environ.get("TMPDIR") or HERE)
        self.dir = pathlib.Path(tempfile.mkdtemp(dir=base))

    def tearDown(self):
        shutil.rmtree(self.dir)

    def mini(self, profile="g3", name="kit"):
        kit = self.dir / name
        kit.mkdir()
        jobs = [{"id": "A", "part": "F1", "mode": "matlab"}, {"id": "B", "part": "F1", "mode": "matlab"},
                {"id": "C", "part": "F1", "mode": "matlab"}, {"id": "D", "part": "F1", "mode": "matlab"},
                {"id": "E", "part": "F1", "mode": "engine-only"}]
        (kit / "jobs.json").write_text(json.dumps({
            "profile": profile, "jobs": jobs,
            "parts": [{"name": "env", "jobs": []}, {"name": "inj", "jobs": []},
                      {"name": "F1", "jobs": ["A", "B", "C", "D", "E"]}]}))
        (kit / "expect.json").write_text(json.dumps({
            "A": {"class": "finish", "mode": "matlab"}, "B": {"class": "open", "mode": "matlab"},
            "C": {"class": "prefix", "mode": "matlab", "identifier": "GV:x:y"},
            "D": {"class": "prefix", "mode": "matlab", "dialog": "Found negative Values"},
            "E": {"class": "engine-refusal", "mode": "engine-only", "identifier": "GV:e"}}))
        return kit

    def registered(self, outcomes, n=12, run=None, text=None):
        """A TIMING_OUTCOMES.json (the bare {job id: entry}) with its TIMING_RUN.json beside it, in a folder of its own: n
        approved draws per OS. run: changes to the run record; text: the outcomes file's exact text."""
        self.reg_n = getattr(self, "reg_n", 0) + 1
        folder = self.dir / f"reg{self.reg_n}"
        folder.mkdir()
        f = folder / "TIMING_OUTCOMES.json"
        f.write_text(json.dumps(outcomes) if text is None else text)
        doc = {"format": go.RUN_FORMAT, "run": 5, "head_sha": "a" * 40, "outcomes_sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
               "draws": [{"os": o, "draw": d, "cpu": "7763", "observed_sha256": "ab" * 32} for o in go.OSES for d in range(1, n + 1)]}
        doc.update(run or {})
        (folder / "TIMING_RUN.json").write_text(json.dumps(doc))
        return f

    def test_expectation_never_falls_through_to_any_on_a_bad_kit(self):
        ok = {"class": "finish"}
        for expect, why in (({}, "not in expect.json"), ({"J": {"class": "weird"}}, "class 'weird'"),
                            ({"J": {"class": "prefix", "identifier": "a b"}}, "outside"),
                            ({"J": {"class": "prefix", "identifier": ["x"]}}, "outside"),
                            ({"J": {}}, "class None"), ({"J": "finish"}, "not in expect.json")):
            for exact in (False, True):
                with self.assertRaises(go.OutcomeError, msg=(expect, exact)) as c:
                    go.expectation("J", expect, {}, exact)
                self.assertIn(why, str(c.exception))
        self.assertEqual(go.expectation("J", {"J": ok}), "RETURNED")
        self.assertEqual(go.expectation("J", {"J": {"class": "open"}}), "ANY")                     # timing only
        self.assertEqual(go.expectation("J", {"J": {"class": "prefix"}}), "ANY")
        self.assertEqual(go.expectation("J", {"J": {"class": "prefix", "identifier": "GV:a.b-c_1"}}), "REFUSED:GV:a.b-c_1")

    def test_the_profile_g3_has_no_any_and_needs_the_registered_outcomes(self):
        kit = self.mini()
        with self.assertRaises(go.OutcomeError):
            go.run(kit, self.dir / "r")                                                           # no --registered
        reg_file = self.registered({})
        with self.assertRaises(go.OutcomeError) as c:                                              # B (open) has none
            go.run(kit, self.dir / "r", reg_file)
        self.assertIn("B: class open", str(c.exception))
        reg_file = self.registered({"B": {"class": "finish"}, "D": {"class": "prefix", "dialog": "Found negative Values"}})
        jobs_doc, expect, reg, exact = go.load_kit(kit, reg_file)
        self.assertEqual(go.kit_expectations(jobs_doc, expect, reg, exact),
                         {"A": "RETURNED", "B": "RETURNED", "C": "REFUSED:GV:x:y", "D": "RETURNED"})
        reg_file = self.registered({"B": {"class": "prefix", "identifier": "GV:b:c"}, "D": {"class": "prefix", "identifier": "GV:d:e"}})
        jobs_doc, expect, reg, exact = go.load_kit(kit, reg_file)
        self.assertEqual(go.kit_expectations(jobs_doc, expect, reg, exact)["B"], "REFUSED:GV:b:c")
        self.assertNotIn("ANY", go.kit_expectations(jobs_doc, expect, reg, exact).values())
        # a timing kit takes no registration; main reports an error, never a table
        tk = self.mini("timing", "tk")
        with self.assertRaises(go.OutcomeError):
            go.load_kit(tk, reg_file)
        self.assertEqual(go.main([str(kit), str(self.dir / "r"), str(self.dir / "o")]), 2)
        self.assertEqual(go.main(["check", str(kit)]), 2)

    def r29_kit(self):
        """The profile g3's mini kit with R29 on A (finish), B (registered finish) and C (REFUSED:GV:x:y), none on D."""
        kit = self.mini()
        doc = json.loads((kit / "jobs.json").read_text())
        for j in doc["jobs"]:
            j["exclusions"] = ["R29"] if j["id"] in ("A", "B", "C") else []
        (kit / "jobs.json").write_text(json.dumps(doc))
        return kit

    def verdict_bad(self, expect, outcome, identifier=""):
        row = ("g3", "F1", "g3_F1.jsonl", "A", expect, outcome, 0, identifier, "")
        text = "\n".join(["\t".join(go.HEADER), "\t".join(str(x) for x in row)]) + "\n"
        return VERDICT.read_outcomes(text.encode())[1]

    def test_an_r29_job_expects_its_exact_outcome_or_badsubscript_and_nothing_else(self):
        """Lead ruling E3 / P2-11 section 8 ruling 3: M76 or M77 make a value-dependent MATLAB:badsubscript possible, outside the claim."""
        self.assertEqual(go.R29_EITHER, VERDICT.EITHER_R29)
        self.assertEqual(go.R29_IDENTIFIER, VERDICT.EITHER_R29_IDENTIFIER)
        kit = self.r29_kit()
        reg_file = self.registered({"B": {"class": "finish"}, "D": {"class": "prefix", "dialog": "Found negative Values"}})
        jobs_doc, expect, reg, exact = go.load_kit(kit, reg_file)
        got = go.kit_expectations(jobs_doc, expect, reg, exact)
        self.assertEqual(got, {"A": go.R29_EITHER, "B": go.R29_EITHER, "C": "REFUSED:GV:x:y", "D": "RETURNED"})   # C keeps its own identifier
        # a registered REFUSED:MATLAB:badsubscript (F14p-row26) also accepts a return
        reg_file = self.registered({"B": {"class": "prefix", "identifier": "MATLAB:badsubscript"}, "D": {"class": "prefix", "dialog": "x"}})
        jobs_doc, expect, reg, exact = go.load_kit(kit, reg_file)
        self.assertEqual(go.kit_expectations(jobs_doc, expect, reg, exact)["B"], go.R29_EITHER)
        # without R29 the same registered outcome stays exact; any other registered identifier on an R29 job stays exact
        self.assertEqual(go.expectation("J", {"J": {"class": "finish"}}, {}, True, ()), "RETURNED")
        self.assertEqual(go.expectation("J", {"J": {"class": "finish"}}, {}, True, ["R36", "SW-NaN"]), "RETURNED")
        self.assertEqual(go.expectation("J", {"J": {"class": "open"}}, {"J": {"class": "prefix", "identifier": "MATLAB:badsubscript"}}, True, ()),
                         "REFUSED:MATLAB:badsubscript")
        self.assertEqual(go.expectation("J", {"J": {"class": "open"}}, {"J": {"class": "prefix", "identifier": "MATLAB:math:mustBeReal"}},
                                        True, ["R29"]), "REFUSED:MATLAB:math:mustBeReal")
        # the timing profile (not exact) never takes it
        self.assertEqual(go.expectation("J", {"J": {"class": "finish"}}, {}, False, ["R29"]), "RETURNED")
        self.assertEqual(go.expectation("J", {"J": {"class": "open"}}, {}, False, ["R29"]), "ANY")
        tk = self.mini("timing", "tk")
        jobs_doc, expect, reg, exact = go.load_kit(tk, None)
        self.assertNotIn(go.R29_EITHER, go.kit_expectations(jobs_doc, expect, reg, exact).values())

    def test_the_run_verdict_passes_an_r29_job_that_returned_or_refused_badsubscript_only(self):
        E = VERDICT.EITHER_R29
        self.assertEqual(self.verdict_bad(E, "RETURNED"), [])                                         # accepted
        self.assertEqual(self.verdict_bad(E, "REFUSED", "MATLAB:badsubscript"), [])                    # refused with the ruled identifier
        for outcome, ident in (("REFUSED", "MATLAB:x"), ("REFUSED", "MATLAB:badsubscript2"), ("REFUSED", ""), ("REFUSED", "GV:x:y"),
                               ("EMPTY", ""), ("MISSING", ""), ("UNEXPECTED", ""), ("DUPLICATE", ""), ("UNREADABLE", "")):
            bad = self.verdict_bad(E, outcome, ident)
            self.assertEqual(len(bad), 1, (outcome, ident))                                           # another identifier or outcome fails
        # the existing tokens judge exactly as before
        self.assertEqual(self.verdict_bad("RETURNED", "RETURNED"), [])
        self.assertEqual(len(self.verdict_bad("RETURNED", "REFUSED", "MATLAB:badsubscript")), 1)
        self.assertEqual(self.verdict_bad("REFUSED:MATLAB:badsubscript", "REFUSED", "MATLAB:badsubscript"), [])
        self.assertEqual(len(self.verdict_bad("REFUSED:MATLAB:badsubscript", "RETURNED")), 1)
        self.assertEqual(self.verdict_bad("ANY", "REFUSED", "MATLAB:x"), [])
        # no other combined token is a table value
        for token in ("REFUSED:MATLAB:badsubscript|RETURNED", "RETURNED|REFUSED:MATLAB:x", "RETURNED|REFUSED:MATLAB:badsubscript|ANY",
                      "RETURNED|ANY", "ANY|REFUSED:MATLAB:badsubscript"):
            with self.assertRaises(VERDICT.VerdictError, msg=token):
                self.verdict_bad(token, "RETURNED")

    def test_an_r29_job_is_judged_end_to_end_by_the_kit_and_the_verdict(self):
        kit = self.r29_kit()
        reg_file = self.registered({"B": {"class": "finish"}, "D": {"class": "prefix", "dialog": "Found negative Values"}})
        results = self.dir / "r29"
        results.mkdir()

        def judge(a, b, c, d):
            recs = [rec("A", **{}), rec("B"), rec("C", error={"identifier": "GV:x:y", "message": "m"}), rec("D")]
            for i, e in enumerate((a, b, c, d)):
                if e is not None:
                    recs[i] = rec("ABCD"[i], error={"identifier": e, "message": "m"})
            (results / "g3_F1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
            rows = [r for r in go.run(kit, results, reg_file)[0] if r[1] == "F1"]                 # the part's rows (no env file here)
            text = ("\t".join(go.HEADER) + "\n" + "\n".join("\t".join(str(x) for x in r) for r in rows) + "\n").encode()
            return VERDICT.read_outcomes(text)[1]
        self.assertEqual(judge(None, None, "GV:x:y", None), [])                                      # all return
        self.assertEqual(judge("MATLAB:badsubscript", None, "GV:x:y", None), [])                    # A refuses with it: accepted
        self.assertEqual(judge("MATLAB:badsubscript", "MATLAB:badsubscript", "GV:x:y", None), [])
        self.assertEqual(len(judge("MATLAB:other", None, "GV:x:y", None)), 1)                        # another identifier: fails
        self.assertEqual(len(judge(None, None, "GV:x:y", "MATLAB:badsubscript")), 1)                 # D has no R29: fails
        self.assertEqual(len(judge(None, None, "MATLAB:badsubscript", None)), 1)                     # C keeps its own ruled identifier

    def test_a_registered_entry_that_is_empty_unknown_or_not_in_the_kit_raises(self):
        """GAP 5d nits: never RETURNED by default, never ignored."""
        kit = self.mini()
        fin = {"class": "finish"}
        for why, outcomes in (("empty", {"B": {}, "D": fin}), ("class None", {"B": {"identifier": "GV:b:c"}, "D": fin}),
                              ("class 'open'", {"B": {"class": "open"}, "D": fin}), ("class 'weird'", {"B": {"class": "weird"}, "D": fin}),
                              ("not an object", {"B": "finish", "D": fin}), ("outside", {"B": {"class": "prefix", "identifier": "bad id"}, "D": fin}),
                              ("identifier on class", {"B": {"class": "finish", "identifier": "GV:b:c"}, "D": fin}),
                              ("unknown key", {"B": {"class": "finish", "word": "x"}, "D": fin}),
                              ("not a job of this kit", {"B": fin, "D": fin, "Z": fin}),
                              ("engine-only", {"B": fin, "D": fin, "E": fin})):
            with self.assertRaises(go.OutcomeError, msg=why) as c:
                go.load_kit(kit, self.registered(outcomes))
            self.assertIn(why, str(c.exception))
        for bad in ({}, {"B": {}}, {"B": {"class": "x"}}):                                       # expectation() on its own
            with self.assertRaises(go.OutcomeError):
                go.expectation("B", {"B": {"class": "open"}}, bad if "B" in bad else {"B": bad}, True)
        # the run record beside the file: missing, wrong format, keys, run, too few draws, bad draw rows, another file's sha256
        good = {"B": fin, "D": fin}
        f = self.registered(good)
        draws = json.loads((f.parent / "TIMING_RUN.json").read_text())["draws"]
        for why, run in (("format", {"format": "x"}), ("keys", {"extra": 1}), ("malformed", {"run": 0}),
                         ("malformed", {"head_sha": "g" * 40}), ("fewer than 12", {"draws": [d for d in draws if d["draw"] <= 11]}),
                         ("twice", {"draws": draws + [draws[0]]}), ("approved draw", {"draws": draws[:-1] + [dict(draws[-1], cpu="x")]}),
                         ("approved draw", {"draws": draws[:-1] + [dict(draws[-1], observed_sha256="zz")]}),
                         ("sha256 differs", {"outcomes_sha256": "0" * 64})):
            f = self.registered(good, run=run)
            with self.assertRaises(go.OutcomeError, msg=why) as c:
                go.load_kit(kit, f)
            self.assertIn(why, str(c.exception))
        f = self.registered(good)
        (f.parent / "TIMING_RUN.json").unlink()
        with self.assertRaises(go.OutcomeError) as c:
            go.load_kit(kit, f)
        self.assertIn("TIMING_RUN.json", str(c.exception))
        f = self.registered(good)
        f.write_text(json.dumps(good, indent=1))                                                    # changed after it was registered
        with self.assertRaises(go.OutcomeError) as c:
            go.load_kit(kit, f)
        self.assertIn("sha256 differs", str(c.exception))
        with self.assertRaises(go.OutcomeError):                                                    # not there, not JSON
            go.load_kit(kit, self.dir / "none.json")
        with self.assertRaises(go.OutcomeError):
            go.load_kit(kit, self.registered(None, text="{"))
        with self.assertRaises(go.OutcomeError):
            go.load_kit(kit, self.registered(None, text="[]"))

    def test_a_job_without_a_known_mode_raises_never_a_default(self):
        """A job without an explicit mode raises in every reader (g3_outcomes, words.load_parts, the scorer's runnable_parts)."""
        for profile, reg in (("g3", True), ("timing", False)):
            for bad in (None, "", "Matlab", "skip"):
                kit = self.mini(profile, f"k-{profile}-{bad}")
                doc = json.loads((kit / "jobs.json").read_text())
                if bad is None:
                    del doc["jobs"][0]["mode"]
                else:
                    doc["jobs"][0]["mode"] = bad
                (kit / "jobs.json").write_text(json.dumps(doc))
                with self.assertRaises(go.OutcomeError, msg=(profile, bad)) as c:
                    go.load_kit(kit, self.registered({"B": {"class": "finish"}, "D": {"class": "finish"}}) if reg else None)
                self.assertIn("job A", str(c.exception))
                self.assertEqual(go.main(["check", str(kit)] + (["--registered", str(self.registered({}))] if reg else [])), 2)
                with self.assertRaises(go.OutcomeError):
                    go.register(kit, self.dir / "none.json", [])
        words = load("g3_words", HERE / "words.py")
        with self.assertRaises(SystemExit) as c:
            words.load_parts(self.dir / "k-timing-None")
        self.assertIn("job A", str(c.exception))

    def test_an_any_job_that_is_empty_is_unexpected(self):
        kit = self.mini("timing")
        results = self.dir / "res"
        results.mkdir()
        recs = [begin("A"), rec("A"), begin("B"), rec("B", outputs={}), begin("C"), rec("C", error={"identifier": "GV:x:y", "message": "m"}),
                begin("D"), rec("D", outputs={})]
        (results / "g3_F1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
        rows, _ = go.run(kit, results)
        by = {r[3]: r for r in rows if r[1] == "F1"}
        self.assertEqual((by["B"][4], by["B"][5]), ("ANY", "UNEXPECTED"))
        self.assertIn("EMPTY", by["B"][8])
        self.assertEqual((by["D"][4], by["D"][5]), ("ANY", "UNEXPECTED"))
        self.assertEqual((by["A"][4], by["A"][5], by["C"][5]), ("RETURNED", "RETURNED", "REFUSED"))
        table, bad = VERDICT.read_outcomes(("\t".join(go.HEADER) + "\n" + "\n".join("\t".join(str(x) for x in r) for r in rows) + "\n").encode())
        self.assertTrue(any(" B " in b and "UNEXPECTED" in b for b in bad), bad)                    # the run verdict fails it
        recs[3] = rec("B", outputs={"res": 1})
        (results / "g3_F1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
        by = {r[3]: r for r in go.run(kit, results)[0] if r[1] == "F1"}
        self.assertEqual(by["B"][5], "RETURNED")                                                   # ANY with outputs is fine
        # the env and inj records are ANY too: an EMPTY one is UNEXPECTED
        env = [{"case": "g3-env0", "part": "env", "outputs": {}}]
        (results / "g3_env.jsonl").write_text(json.dumps(env[0]) + "\n")
        erows = {r[3]: r for r in go.run(kit, results)[0] if r[1] == "env"}
        self.assertEqual(erows["g3-env0"][5], "UNEXPECTED")

    def observed(self, name, rows):
        f = self.dir / name
        f.write_text("\t".join(go.OBSERVED) + "\n" + "".join(
            "\t".join(["F1", j, o, i, c, d, "", ""]) + "\n" for j, o, i, c, d in rows))
        return str(f)

    GOOD = [("B", "REFUSED", "GV:b:c", "[0,4]", ""), ("D", "RETURNED", "", "", "Found negative Values")]

    def timing_run(self, rows=None, n=12, **row_override):
        """The timing run's plan rows and observed.tsv files: n approved draws on each OS (rows: the observed rows of every draw,
        or {(os, draw): rows}); the draws run one kit, so the files of agreeing draws have the very same bytes."""
        plan_rows, files = [], {}
        for o in go.OSES:
            for d in range(1, n + 1):
                f = pathlib.Path(self.observed(f"obs-{o}-{d}.tsv", rows.get((o, d), self.GOOD) if isinstance(rows, dict) else rows or self.GOOD))
                plan_rows.append({"os": o, "draw": d, "job": "success", "state": "approved", "cpu": "7763" if d % 2 else "9V45",
                                  "gate_close": "GRAPH_GATE_PASS", "observed_sha256": hashlib.sha256(f.read_bytes()).hexdigest()})
                files[(o, d)] = str(f)
        return plan_rows, files

    def write_plan(self, plan_rows, name="plan.json", **override):
        doc = {"format": go.PLAN_FORMAT, "run": 77, "attempt": 1, "head_sha": "c" * 40, "draws": plan_rows}
        doc.update(override)
        f = self.dir / name
        f.write_text(json.dumps(doc))
        return f

    def register_args(self, files):
        return [f"{o}/{d}={path}" for (o, d), path in sorted(files.items())]

    def cli(self, argv):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = go.main(argv)
        self.assertNotIn("Traceback", err.getvalue())
        return rc, err.getvalue()

    def test_registration_is_bound_to_the_timing_runs_approved_draws(self):
        kit = self.mini("timing")
        out = self.dir / "TIMING_OUTCOMES.json"
        plan_rows, files = self.timing_run()
        plan = self.write_plan(plan_rows)
        self.assertEqual(len({pathlib.Path(f).read_bytes() for f in files.values()}), 1)          # 24 draws, one set of bytes
        rc, _ = self.cli(["register", str(kit), str(plan), str(out)] + self.register_args(files))
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out.read_text()), {"B": {"class": "prefix", "identifier": "GV:b:c", "k": 0, "k_prime": 4},
                                                       "D": {"class": "prefix", "dialog": "Found negative Values"}})
        run = json.loads((out.parent / "TIMING_RUN.json").read_text())
        self.assertEqual((run["format"], run["run"], run["head_sha"]), (go.RUN_FORMAT, 77, "c" * 40))
        self.assertEqual(run["outcomes_sha256"], hashlib.sha256(out.read_bytes()).hexdigest())
        self.assertEqual([(d["os"], d["draw"]) for d in run["draws"]], sorted(files))
        self.assertEqual([d["observed_sha256"] for d in run["draws"]], [hashlib.sha256(pathlib.Path(files[(d["os"], d["draw"])]).read_bytes()).hexdigest() for d in run["draws"]])
        self.assertEqual({d["cpu"] for d in run["draws"]}, {"7763", "9V45"})
        # what it wrote is what the kit smoke and the holdout read
        gk = self.mini("g3", "gk")
        jobs_doc, expect, registered, exact = go.load_kit(gk, out)
        self.assertEqual(go.kit_expectations(jobs_doc, expect, registered, exact),
                         {"A": "RETURNED", "B": "REFUSED:GV:b:c", "C": "REFUSED:GV:x:y", "D": "RETURNED"})

    def test_forty_draws_per_os_register_when_the_cpu_refuses_a_share_and_twelve_draws_could_not(self):
        """Timing run 50319345983: 22.04 refused 3 of 12 draws and 24.04 6 of 12, so 12 draws per OS gave 9 and 6 approved draws,
        fewer than the 12 the registration needs. The timing smoke runs 40 draws per OS; the registration binds to the draws that
        were approved, whatever the matrix size, and still needs at least 12 of them on each OS."""
        kit = self.mini("timing")
        out = self.dir / "TIMING_OUTCOMES.json"

        def run(draws, refuses, name):
            rows, files = self.timing_run(n=draws)
            for r in rows:
                if refuses(r["os"], r["draw"]):
                    r.update(state="refused CPU", cpu=None, gate_close=None, observed_sha256=None)
                    del files[(r["os"], r["draw"])]
            return self.write_plan(rows, name), files

        # the measured yield (22.04: 3 of 12 refused, 24.04: 6 of 12) on 12 draws: 9 and 6 approved, the registration refuses
        refuses = lambda o, d: (o == "ubuntu-22.04" and d in (2, 5, 9)) or (o == "ubuntu-24.04" and d % 2 == 0)
        plan, files = run(12, refuses, "twelve.json")
        code, err = self.cli(["register", str(kit), str(plan), str(out)] + self.register_args(files))
        self.assertEqual(code, 1, err)
        self.assertIn("ubuntu-24.04: 6 approved draw(s), fewer than 12", err)
        self.assertFalse(out.exists())
        # the same yield on 40 draws per OS: 30 and 20 approved, the registration writes TIMING_RUN.json with exactly those
        refuses = lambda o, d: (o == "ubuntu-22.04" and d % 4 == 0) or (o == "ubuntu-24.04" and d % 2 == 0)
        plan, files = run(40, refuses, "forty.json")
        self.assertEqual((sum(1 for o, _ in files if o == "ubuntu-22.04"), sum(1 for o, _ in files if o == "ubuntu-24.04")), (30, 20))
        code, err = self.cli(["register", str(kit), str(plan), str(out)] + self.register_args(files))
        self.assertEqual(code, 0, err)
        drawn = json.loads((out.parent / "TIMING_RUN.json").read_text())["draws"]
        self.assertEqual([(d["os"], d["draw"]) for d in drawn], sorted(files))
        # a draw the plan refused takes no file (a file for it is extra), and 11 approved on one OS is still too few
        code, err = self.cli(["register", str(kit), str(plan), str(self.dir / "again.json")] + self.register_args(files)
                             + ["ubuntu-24.04/2=" + files[("ubuntu-24.04", 1)]])
        self.assertEqual(code, 1, err)
        self.assertIn("ubuntu-24.04/2: not an approved draw", err)
        refuses = lambda o, d: o == "ubuntu-24.04" and d > 11
        plan, files = run(40, refuses, "eleven.json")
        self.assertEqual(sum(1 for o, _ in files if o == "ubuntu-24.04"), 11)
        code, err = self.cli(["register", str(kit), str(plan), str(self.dir / "eleven.out")] + self.register_args(files))
        self.assertEqual(code, 1, err)
        self.assertIn("ubuntu-24.04: 11 approved draw(s), fewer than 12", err)

    def test_sixty_draws_per_os_register_at_the_yield_that_run_50356364567_measured(self):
        """Run 50356364567: 24.04 approved 14 of 40 draws (35%), and two more draws were lost to fetch failures, so 12 were left, one draw
        from the 12 `register` needs. The timing smoke runs 60 draws per OS: a yield of one in three (20 of 60) registers."""
        kit = self.mini("timing")
        out = self.dir / "TIMING_OUTCOMES.json"
        rows, files = self.timing_run(n=60)
        for r in rows:
            if r["os"] == "ubuntu-24.04" and r["draw"] % 3 != 1:
                r.update(state="refused CPU", cpu=None, gate_close=None, observed_sha256=None)
                del files[(r["os"], r["draw"])]
        plan = self.write_plan(rows, "sixty.json")
        self.assertEqual(sum(1 for o, _ in files if o == "ubuntu-24.04"), 20)
        self.assertEqual(sum(1 for o, d in files if o == "ubuntu-24.04" and d <= 40), 14)
        code, err = self.cli(["register", str(kit), str(plan), str(out)] + self.register_args(files))
        self.assertEqual(code, 0, err)
        drawn = json.loads((out.parent / "TIMING_RUN.json").read_text())["draws"]
        self.assertEqual(len(drawn), len(files))

    def test_registration_refuses_what_is_not_exactly_the_approved_draws(self):
        kit = self.mini("timing")
        out = self.dir / "TIMING_OUTCOMES.json"
        plan_rows, files = self.timing_run()
        plan = self.write_plan(plan_rows)
        some = sorted(files)

        def refused(args, plan_file=plan, expect=None, rc=1):
            code, err = self.cli(["register", str(kit), str(plan_file), str(out)] + args)
            self.assertEqual(code, rc, err)
            self.assertFalse(out.exists() or out.with_name("TIMING_RUN.json").exists(), err)
            if expect:
                self.assertIn(expect, err)
            return err

        # two files, or the same file twice, never register: GAP 5d
        refused(self.register_args({k: files[k] for k in some[:1] + some[-1:]}), expect="approved draw with no observed.tsv given")
        twice = dict(files)
        twice[some[1]] = files[some[0]]
        refused(self.register_args(twice), expect="is the same file as the one given for")
        refused(self.register_args(files) + [f"{some[0][0]}/{some[0][1]}={files[some[0]]}"], expect="given twice")
        copy = self.dir / "copy.tsv"
        copy.write_bytes(pathlib.Path(files[some[0]]).read_bytes())
        twice[some[1]] = str(copy)                                                                  # same bytes, own file: fine
        self.assertEqual(go.register(kit, plan, [(k, v) for k, v in twice.items()])[1], [])
        # a missing draw (one file short) and an extra file for a draw the plan does not have
        refused(self.register_args({k: v for k, v in files.items() if k != some[3]}), expect=f"{some[3][0]}/{some[3][1]}: approved draw with no")
        refused(self.register_args(files) + ["ubuntu-22.04/13=" + files[some[0]]], expect="ubuntu-22.04/13: not a draw of the plan")
        # fewer than 12 approved draws on an OS
        short_rows, short_files = self.timing_run(n=11)
        refused(self.register_args(short_files), plan_file=self.write_plan(short_rows, "short.json"), expect="fewer than 12")
        # a draw that is not approved (refused CPU) takes no file; a file for it is extra
        rows2 = [dict(r) for r in plan_rows]
        rows2[0].update(state="refused CPU", cpu=None, gate_close=None, observed_sha256=None)
        plan2 = self.write_plan(rows2, "refused.json")
        refused(self.register_args(files), plan_file=plan2, expect="not an approved draw")
        refused(self.register_args({k: v for k, v in files.items() if k != some[0]}), plan_file=plan2, expect="fewer than 12")
        # a LOST draw (no record, bad record) comes back to the lead: no partial registration
        for state in ("NO RECORD", "BAD RECORD"):
            rows3 = [dict(r) for r in plan_rows]
            rows3[5].update(state=state, cpu=None, gate_close=None, observed_sha256=None, job="failure")
            err = refused(self.register_args({k: v for k, v in files.items() if k != some[5]}),
                          plan_file=self.write_plan(rows3, f"{state[:2]}.json"), expect=f"{some[5][0]}/{some[5][1]}: {state}")
            self.assertIn("goes back to the lead", err)
        # an approved draw whose job failed or whose gate did not close, or whose record lacks observed.tsv
        for key, value, why in (("job", "failure", "its job ended failure"), ("gate_close", "GRAPH_GATE_FAIL", "GRAPH_GATE_PASS"),
                                ("observed_sha256", None, "no timing/observed.tsv")):
            rows4 = [dict(r) for r in plan_rows]
            rows4[2][key] = value
            refused(self.register_args(files), plan_file=self.write_plan(rows4, f"{key}.json"), expect=why)
        # a file that is not this draw's observed.tsv (the plan holds each draw's sha256)
        other = self.observed("other.tsv", [("B", "RETURNED", "", "[0,4]", ""), self.GOOD[1]])
        wrong = dict(files)
        wrong[some[4]] = other
        refused(self.register_args(wrong), expect="sha256 differs from the plan's")
        # a path that does not exist, a directory: a refusal, not a traceback
        gone = dict(files)
        gone[some[6]] = str(self.dir / "nowhere.tsv")
        refused(self.register_args(gone), expect="cannot be read")
        gone[some[6]] = str(self.dir)
        refused(self.register_args(gone), expect="cannot be read")
        # the plan or the label is bad: a clean error (2), nothing written
        refused(self.register_args(files), plan_file=self.dir / "no-plan.json", expect="cannot be read", rc=2)
        refused(["macos/1=" + files[some[0]]], expect="is not <os>/<draw>", rc=2)
        refused(["ubuntu-22.04/1"], expect="is not <os>/<draw>=", rc=2)
        refused(self.register_args(files), plan_file=self.write_plan(plan_rows, "f.json", format="x"), expect="format", rc=2)

    def test_registration_refuses_an_observed_tsv_with_a_duplicated_job_id(self):
        kit = self.mini("timing")
        out = self.dir / "TIMING_OUTCOMES.json"
        rows = self.GOOD + [("B", "RETURNED", "", "[0,4]", "")]                                  # B twice: the last would have won
        plan_rows, files = self.timing_run(rows=rows)
        plan = self.write_plan(plan_rows)
        result, problems = go.register(kit, plan, [(k, v) for k, v in files.items()])
        self.assertIsNone(result)
        self.assertTrue(any("job B is on two lines of observed.tsv" in p for p in problems), problems)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(go.main(["register", str(kit), str(plan), str(out)] + self.register_args(files)), 1)
        self.assertIn("two lines of observed.tsv", err.getvalue())
        self.assertFalse(out.exists())                                                            # nothing registered
        plan_rows, files = self.timing_run()                                                      # the same job once registers
        self.assertEqual(go.register(kit, self.write_plan(plan_rows, "ok.json"), [(k, v) for k, v in files.items()])[1], [])

    def test_registration_needs_every_draw_on_both_oses_to_agree(self):
        kit = self.mini("timing")
        out = self.dir / "TIMING_OUTCOMES.json"
        plan_rows, files = self.timing_run()
        plan = self.write_plan(plan_rows)
        # a disagreement in one draw of one OS: nothing is written, and the job is listed
        odd = {("ubuntu-24.04", 7): [("B", "RETURNED", "", "[0,4]", ""), self.GOOD[1]]}
        rows2, files2 = self.timing_run(odd)
        plan2 = self.write_plan(rows2, "p2.json")
        code, err = self.cli(["register", str(kit), str(plan2), str(out)] + self.register_args(files2))
        self.assertEqual(code, 1)
        self.assertFalse(out.exists())
        reg, problems = go.register(kit, plan2, [(k, v) for k, v in files2.items()])
        self.assertIsNone(reg)
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("B: draws disagree"), problems)
        self.assertIn("in 1 draw(s)", problems[0])
        # an identifier disagreement, a dialog disagreement, a job missing, an EMPTY, several dialogs, an error with no identifier
        for rows in ([("B", "REFUSED", "GV:other:id", "[0,4]", ""), self.GOOD[1]], [self.GOOD[0], ("D", "RETURNED", "", "", "")],
                     [self.GOOD[1]], [("B", "EMPTY", "", "", ""), self.GOOD[1]],
                     [self.GOOD[0], ("D", "RETURNED", "", "", "Found negative Values|Another")],
                     [("B", "REFUSED", "bad id", "[0,4]", ""), self.GOOD[1]]):
            r3, f3 = self.timing_run({("ubuntu-22.04", 3): rows})
            reg, problems = go.register(kit, self.write_plan(r3, "p3.json"), [(k, v) for k, v in f3.items()])
            self.assertIsNone(reg, rows)
            self.assertTrue(problems, rows)
            self.assertEqual(self.cli(["register", str(kit), str(self.dir / "p3.json"), str(out)] + self.register_args(f3))[0], 1)
            self.assertFalse(out.exists(), rows)
        # every draw agreeing on EMPTY is not registered either
        r4, f4 = self.timing_run([("B", "EMPTY", "", "", ""), self.GOOD[1]])
        reg, problems = go.register(kit, self.write_plan(r4, "p4.json"), list(f4.items()))
        self.assertIsNone(reg)
        self.assertIn("B: EMPTY (not registerable) in every draw", problems)

    def fake_run(self, draws, attempt="1", sha="d" * 40, run="900"):
        """jobs.jsonl, artifacts.jsonl and zips of a timing run: draws is [(os, n, kind)] with kind approved, noobs, refused, norecord,
        bad (an archive whose bytes are not the provider's digest)."""
        jobs, arts, zips = self.dir / "jobs.jsonl", self.dir / "arts.jsonl", self.dir / "zips"
        zips.mkdir(exist_ok=True)
        jl, al, obs = [], [], {}
        for i, (o, n, kind) in enumerate(draws, 1):
            jl.append({"name": f"reference ({o}, {n})", "conclusion": "success"})
            if kind == "norecord":
                continue
            name = f"draw-{o}-{n}-a{attempt}"
            members = {"approved": {"cpu.txt": "CPU approved: AMD EPYC 7763 64-Core Processor\n", "gate/gate_close.txt": "GRAPH_GATE_PASS\n",
                                    "timing/observed.tsv": f"obs {i}\n"},
                       "noobs": {"cpu.txt": "CPU approved: AMD EPYC 9V45 96-Core Processor\n", "gate/gate_close.txt": "GRAPH_GATE_PASS\n"},
                       "refused": {"cpu.txt": "", "refused.txt": "REFUSED\tx\tCPU rejected: Xeon\n"},
                       "bad": {"cpu.txt": "CPU approved: AMD EPYC 7763 64-Core Processor\n"}}[kind]
            z = zips / f"{name}.zip"
            with zipfile.ZipFile(z, "w") as zf:
                for m, text in members.items():
                    zf.writestr(m, text)
            digest = hashlib.sha256(z.read_bytes()).hexdigest()
            if kind == "bad":
                digest = "0" * 64
            al.append({"id": 1000 + i, "name": name, "digest": "sha256:" + digest, "expired": False,
                       "workflow_run": {"id": int(run), "head_sha": sha}})
            if "timing/observed.tsv" in members:
                obs[(o, n)] = hashlib.sha256(members["timing/observed.tsv"].encode()).hexdigest()
        jobs.write_text("".join(json.dumps(r) + "\n" for r in jl))
        arts.write_text("".join(json.dumps(r) + "\n" for r in al))
        return jobs, arts, zips, obs

    def test_the_plan_is_read_from_the_draw_records_of_the_run(self):
        draws = [("ubuntu-22.04", 1, "approved"), ("ubuntu-22.04", 2, "noobs"), ("ubuntu-24.04", 1, "refused"),
                 ("ubuntu-24.04", 2, "norecord"), ("ubuntu-24.04", 3, "bad")]
        jobs, arts, zips, obs = self.fake_run(draws)
        plan = self.dir / "plan.json"
        rc, _ = self.cli(["plan", str(jobs), str(arts), str(zips), "900", "1", "d" * 40, str(plan)])
        self.assertEqual(rc, 0)
        doc = json.loads(plan.read_text())
        self.assertEqual((doc["format"], doc["run"], doc["attempt"], doc["head_sha"]), (go.PLAN_FORMAT, 900, 1, "d" * 40))
        rows = {(r["os"], r["draw"]): r for r in doc["draws"]}
        self.assertEqual(rows[("ubuntu-22.04", 1)], {"os": "ubuntu-22.04", "draw": 1, "job": "success", "state": "approved", "cpu": "7763",
                                                     "gate_close": "GRAPH_GATE_PASS", "observed_sha256": obs[("ubuntu-22.04", 1)]})
        self.assertEqual((rows[("ubuntu-22.04", 2)]["state"], rows[("ubuntu-22.04", 2)]["cpu"], rows[("ubuntu-22.04", 2)]["observed_sha256"]),
                         ("approved", "9V45", None))
        self.assertEqual((rows[("ubuntu-24.04", 1)]["state"], rows[("ubuntu-24.04", 1)]["cpu"]), ("refused CPU", None))
        self.assertEqual(rows[("ubuntu-24.04", 2)]["state"], "NO RECORD")
        self.assertEqual(rows[("ubuntu-24.04", 3)]["state"], "BAD RECORD")                          # the provider's digest does not match
        go.read_plan(plan)                                                                          # and register reads what it wrote
        # a record of another run or commit, a bad run id: refused, nothing written
        plan.unlink()
        for args in (["900", "1", "e" * 40], ["901", "1", "d" * 40], ["x", "1", "d" * 40], ["900", "1", "nothex"]):
            rc, _ = self.cli(["plan", str(jobs), str(arts), str(zips), *args, str(plan)])
            self.assertEqual(rc, 2, args)
            self.assertFalse(plan.exists())

    def test_si1_nan_extra_is_read_from_the_notes_only(self):
        found = []
        go.find_key({"si1_nan_extra": 5, "x": {"si1_nan_extra": 6}}, "si1_nan_extra", found)
        self.assertEqual(found, [5, 6])                                                            # find_key itself is generic
        kit = self.mini("timing")
        results = self.dir / "res"
        results.mkdir()
        top = rec("A")
        top["si1_nan_extra"] = 7                                                                   # at the top level: not read
        notes = rec("B", si1_nan_extra=3)
        (results / "g3_F1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in
                                                      [begin("A"), top, begin("B"), notes]))
        _, observed = go.run(kit, results)
        by = {o[1]: o for o in observed}
        self.assertEqual(by["A"][7], "")
        self.assertEqual(by["B"][7], "[3]")


if __name__ == "__main__":
    unittest.main()
