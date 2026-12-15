"""Tests of firstblind/g2/g2_outcomes.py (fabricated records only). Python 3 stdlib; python3 -I -B firstblind/g2/test_g2_outcomes.py"""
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
import g2_outcomes as outcomes  # noqa: E402

sys.path.insert(0, str(REPO / "gate"))
import run_verdict  # noqa: E402

ARR = {"size": [1, 1], "hex": ["3ff0000000000000"]}
OBS = "observed in disclosed timing smoke (fabricated)"
EXPECT = {
    "c/construct.jsonl": {"a": "RETURNED", "b": {"expect": "RETURNED", "observed_in": OBS},
                          "r": {"expect": "REFUSED", "identifier": "GV:construct:nonFinite", "observed_in": OBS}},
    "nm4/nm4.jsonl": {"nm4-1": "RETURNED", "nm4-env": {"expect": "EMPTY", "observed_in": OBS}},
    "nm2/nm2.jsonl": {"call1#a": "RETURNED", "call1#b": "RETURNED",
                      "*": {"expect": "SHAPES", "note": "fabricated", "observed_in": OBS,
                            "kinds": {"env": {"expect": "EMPTY", "records": 1},
                                      "craft": {"expect": "RETURNED", "records": 2},
                                      "swp": {"expect": "RETURNED", "records": 2}}}},
}
GOOD = {
    "c/construct.jsonl": [{"case": "a", "outputs": {"W": ARR}}, {"case": "b", "outputs": {"W": ARR}},
                          {"case": "r", "error": {"identifier": "GV:construct:nonFinite", "message": "m"}}],
    "nm4/nm4.jsonl": [{"case": "nm4-env", "part": "env", "outputs": {}}, {"case": "nm4-1", "outputs": {"S": ARR}}],
    "nm2/nm2.jsonl": [{"case": "e", "part": "env", "outputs": {}},
                      {"case": "c1", "part": "craft", "outputs": {"x": ARR}},
                      {"case": "c2", "part": "craft", "outputs": {"x": ARR}},
                      {"case": "call1-opta", "call": "call1", "option": "a", "outputs": {"W_reg": ARR}},
                      {"case": "call1-optb", "call": "call1", "option": "b", "outputs": {"W_reg": ARR}}],
}


class G2OutcomesTests(unittest.TestCase):
    def setUp(self):
        base = pathlib.Path(os.environ.get("TMPDIR") or HERE)
        self.dir = pathlib.Path(tempfile.mkdtemp(dir=base))

    def tearDown(self):
        shutil.rmtree(self.dir)

    def run_draw(self, records, expect=EXPECT):
        kit, results, out = self.dir / "kit", self.dir / "results", self.dir / "out"
        for d in (kit, results, out):
            if d.exists():
                shutil.rmtree(d)
        for n in (268, 379):
            (kit / f"n{n}").mkdir(parents=True)
            (kit / f"n{n}" / "expect.json").write_text(json.dumps(expect))
            for rel, recs in records.items():
                p = results / f"n{n}" / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("".join(json.dumps(r) + "\n" for r in recs))
        self.assertEqual(outcomes.main([str(kit), str(results), str(out)]), 0)
        table = (out / "timing" / "outcomes.tsv").read_text()
        rows = [l.split("\t") for l in table.splitlines()[1:]]
        return rows, table

    def verdict_bad(self, table):
        """What gate/run_verdict.py --outcomes says fails in the table (the draw fails if this is not empty)."""
        return run_verdict.read_outcomes(table.encode())[1]

    def test_a_good_draw_passes_every_form(self):
        rows, table = self.run_draw(GOOD)
        self.assertEqual(self.verdict_bad(table), [])
        exp = {(r[0], r[3]): r[4] for r in rows}
        self.assertEqual(exp[("268", "b")], "RETURNED")
        self.assertEqual(exp[("268", "r")], "REFUSED:GV:construct:nonFinite")
        self.assertEqual(exp[("268", "nm4-env")], "ANY")
        shapes = {r[3]: r[5] for r in rows if r[0] == "379" and r[2] == "nm2.jsonl:shape"}
        self.assertEqual(shapes, {"env": "RETURNED", "craft": "RETURNED", "swp": "RETURNED"})
        self.assertTrue(all(r[4] in ("RETURNED", "ANY") or r[4].startswith("REFUSED:") for r in rows))

    def test_an_empty_expectation_must_be_empty(self):
        recs = dict(GOOD, **{"nm4/nm4.jsonl": [{"case": "nm4-env", "part": "env", "outputs": {"x": ARR}},
                                               {"case": "nm4-1", "outputs": {"S": ARR}}]})
        rows, table = self.run_draw(recs)
        self.assertEqual(len(self.verdict_bad(table)), 2)          # one per atlas
        row = next(r for r in rows if r[0] == "268" and r[3] == "nm4-env")
        self.assertEqual(row[5], "UNEXPECTED")
        self.assertIn("expected EMPTY", row[8])

    def test_shapes_counts_outcomes_and_kinds(self):
        variants = {
            "one craft too many": GOOD["nm2/nm2.jsonl"] + [{"case": "c3", "part": "craft", "outputs": {"x": ARR}}],
            "a craft refused": GOOD["nm2/nm2.jsonl"][:2] + [{"case": "c2", "part": "craft", "error": "E"}]
                               + GOOD["nm2/nm2.jsonl"][3:],
            "an unlisted kind": GOOD["nm2/nm2.jsonl"] + [{"case": "s", "part": "state", "outputs": {"x": ARR}}],
            "no env": GOOD["nm2/nm2.jsonl"][1:],
        }
        for what, nm2 in variants.items():
            rows, table = self.run_draw(dict(GOOD, **{"nm2/nm2.jsonl": nm2}))
            self.assertTrue(any("nm2.jsonl:shape" in b for b in self.verdict_bad(table)), what)
            shape = [r for r in rows if r[0] == "268" and r[2] == "nm2.jsonl:shape" and r[5] == "UNEXPECTED"]
            self.assertEqual(len(shape), 1, what)

    def test_unknown_forms_are_refused(self):
        for value in ({"expect": "MAYBE"}, {"expect": "REFUSED"}, {"expect": "SHAPES", "kinds": {}},
                      {"expect": "SHAPES", "kinds": {"craft": {"expect": "RETURNED"}}}, ["RETURNED"]):
            with self.assertRaises(ValueError, msg=str(value)):
                outcomes.normalise(value)

    def test_every_form_in_a_generated_g2_kit_normalises(self):
        """The g2 profile on a reduced cohort (test_make_input.py's MINI: same switches, fewer subjects), so every
        value form make_input.py writes for G2 is read here; the smoke kit itself is built by the self-test."""
        from unittest import mock
        import make_input  # noqa: E402
        mini = make_input.Profile(subjects=2, standard_subjects=2, measure_subjects=(1, 2, 3, 4),
                                  light_measure_subjects=(), null_subjects=(1, 2), randoms=2, iterations=5,
                                  sum3_cohorts=(2, 24), prefix="g2", swp="menu", observed=True)
        out = self.dir / "mini"
        with mock.patch.dict(make_input.PROFILES, {"g2mini": mini}):
            make_input.write_kit(7, "g2mini", str(out))
        forms = set()
        for n in make_input.ATLASES:
            expect = json.loads((out / f"n{n}" / "expect.json").read_text())
            for values in expect.values():
                for value in values.values():
                    outcomes.normalise(value)
                    forms.add(value if isinstance(value, str) else value["expect"])
        self.assertEqual(forms, {"RETURNED", "REFUSED", "EMPTY", "SHAPES"})

if __name__ == "__main__":
    unittest.main()
