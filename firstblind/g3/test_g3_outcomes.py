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


if __name__ == "__main__":
    unittest.main()
