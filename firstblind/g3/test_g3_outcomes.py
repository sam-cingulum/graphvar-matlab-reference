"""Tests of firstblind/g3/g3_outcomes.py on a kit built here and fabricated results trees (the driver's layout: a begin
record, then the job's record, per job). Python 3 stdlib; python3 -I -B firstblind/g3/test_g3_outcomes.py"""
import importlib.util
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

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
        reg_file = self.dir / "reg.json"
        reg_file.write_text(json.dumps({}))
        with self.assertRaises(go.OutcomeError) as c:                                              # B (open) has none
            go.run(kit, self.dir / "r", reg_file)
        self.assertIn("B: class open", str(c.exception))
        reg_file.write_text(json.dumps({"B": {"class": "finish"}, "D": {"class": "prefix", "dialog": "Found negative Values"}}))
        jobs_doc, expect, reg, exact = go.load_kit(kit, reg_file)
        self.assertEqual(go.kit_expectations(jobs_doc, expect, reg, exact),
                         {"A": "RETURNED", "B": "RETURNED", "C": "REFUSED:GV:x:y", "D": "RETURNED"})
        reg_file.write_text(json.dumps({"B": {"class": "prefix", "identifier": "GV:b:c"},
                                        "D": {"class": "prefix", "identifier": "GV:d:e"}}))
        jobs_doc, expect, reg, exact = go.load_kit(kit, reg_file)
        self.assertEqual(go.kit_expectations(jobs_doc, expect, reg, exact)["B"], "REFUSED:GV:b:c")
        self.assertNotIn("ANY", go.kit_expectations(jobs_doc, expect, reg, exact).values())
        reg_file.write_text(json.dumps({"B": {"identifier": "bad id"}, "D": {}}))
        with self.assertRaises(go.OutcomeError):
            go.kit_expectations(*go.load_kit(kit, reg_file))
        # a timing kit takes no registration; main reports an error, never a table
        tk = self.mini("timing", "tk")
        with self.assertRaises(go.OutcomeError):
            go.load_kit(tk, reg_file)
        self.assertEqual(go.main([str(kit), str(self.dir / "r"), str(self.dir / "o")]), 2)
        self.assertEqual(go.main(["check", str(kit)]), 2)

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

    def test_registration_needs_every_draw_on_both_oses_to_agree(self):
        kit = self.mini("timing")
        good = [("B", "REFUSED", "GV:b:c", "[0,4]", ""), ("D", "RETURNED", "", "", "Found negative Values")]
        out = self.dir / "TIMING_OUTCOMES.json"
        a, b = self.observed("a.tsv", good), self.observed("b.tsv", good)
        self.assertEqual(go.main(["register", str(kit), str(out), f"ubuntu-22.04={a}", f"ubuntu-24.04={b}"]), 0)
        reg = json.loads(out.read_text())
        self.assertEqual(reg, {"B": {"class": "prefix", "identifier": "GV:b:c", "k": 0, "k_prime": 4},
                               "D": {"class": "prefix", "dialog": "Found negative Values"}})
        out.unlink()
        # a disagreement on one OS: nothing is written, and the job is listed
        c = self.observed("c.tsv", [("B", "RETURNED", "", "[0,4]", ""), good[1]])
        self.assertEqual(go.main(["register", str(kit), str(out), f"ubuntu-22.04={a}", f"ubuntu-24.04={c}"]), 1)
        self.assertFalse(out.exists())
        reg, problems = go.register(kit, [("ubuntu-22.04", a), ("ubuntu-24.04", c)])
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("B: draws disagree"), problems)
        # two draws on one OS that disagree with each other
        reg, problems = go.register(kit, [("ubuntu-22.04", a), ("ubuntu-22.04", c), ("ubuntu-24.04", b)])
        self.assertTrue(any(p.startswith("B: draws disagree") for p in problems), problems)
        # one OS only
        reg, problems = go.register(kit, [("ubuntu-22.04", a), ("ubuntu-22.04", b)])
        self.assertTrue(any("both" in p for p in problems), problems)
        # an identifier disagreement, a dialog disagreement, a job missing, an EMPTY, several dialogs
        for rows in ([("B", "REFUSED", "GV:other:id", "[0,4]", ""), good[1]], [good[0], ("D", "RETURNED", "", "", "")],
                     [good[1]], [("B", "EMPTY", "", "", ""), good[1]],
                     [good[0], ("D", "RETURNED", "", "", "Found negative Values|Another")]):
            d = self.observed("d.tsv", rows)
            reg, problems = go.register(kit, [("ubuntu-22.04", a), ("ubuntu-24.04", d)])
            self.assertTrue(problems, rows)
            self.assertEqual(go.main(["register", str(kit), str(out), f"ubuntu-22.04={a}", f"ubuntu-24.04={d}"]), 1)
            self.assertFalse(out.exists(), rows)
        self.assertEqual(go.main(["register", str(kit), str(out), f"macos={a}"]), 2)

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
