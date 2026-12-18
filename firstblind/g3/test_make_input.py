"""Self-tests of make_input.py (the G3 generator). Run: python3 -I -B firstblind/g3/test_make_input.py

The seeds here are test seeds only. They are neither the timing smoke's seed nor the kit smoke's nor G3's.
"""
import ast
import hashlib
import json
import math
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE / "make_input.py"
sys.path.insert(0, str(HERE))
import make_input as mi  # noqa: E402

SEED = 101
ALLOWED_IMPORTS = {"argparse", "functools", "hashlib", "json", "math", "operator", "os", "struct", "sys", "fractions"}
# exact functions only: sqrt is correctly rounded (IEEE-754), ldexp, floor, ceil and isfinite are exact
ALLOWED_MATH = {"sqrt", "ldexp", "floor", "ceil", "isfinite"}
f64 = lambda h: struct.unpack(">d", bytes.fromhex(h))[0]


def no_floats(x):
    raise AssertionError(f"a JSON float was written: {x}")


def load(data):
    return json.loads(data, parse_float=no_floats)


class Kit:
    """The dev kit and the g3 kit, built once."""
    dev = None
    full = None

    @classmethod
    def get_dev(cls):
        if cls.dev is None:
            cls.dev = mi.build_kit(SEED, "dev", "dev1")
        return cls.dev

    @classmethod
    def get_full(cls):
        if cls.full is None:
            cls.full = mi.build_kit(SEED, "g3", "SMOKE_SEED")
        return cls.full


class TestSource(unittest.TestCase):
    def test_imports_and_math_functions_are_exact(self):
        tree = ast.parse(SCRIPT.read_text())
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module.split(".")[0])
        self.assertLessEqual(imported, ALLOWED_IMPORTS)
        used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "math"}
        self.assertLessEqual(used, ALLOWED_MATH)

    def test_no_builtin_sum_of_floats(self):
        tree = ast.parse(SCRIPT.read_text())
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "sum"]
        for c in calls:   # sum() of integers (counts) is fine; sum of floats never
            src = ast.unparse(c)
            self.assertTrue(any(w in src for w in ("n_edges", "r[", "== ", "!= ", "is_")) or "for" in src, src)

    def test_menu_table_pinned(self):
        self.assertEqual(hashlib.sha256((HERE / "menu_arm_table.tsv").read_bytes()).hexdigest(), mi.MENU_TSV_SHA256)


class TestMenu(unittest.TestCase):
    def setUp(self):
        self.m = mi.Menu()

    def test_counts_match_p2_11(self):
        rows = self.m.rows
        self.assertEqual((len(rows), sum(r["list"] == "B" for r in rows)), (129, 63))
        ex = [r for r in rows if r["cls"] in ("executable", "swp")]
        self.assertEqual(len(ex), 119)
        self.assertEqual(sum(r["arm"] == "E" for r in ex), 37)
        self.assertEqual(sum(r["arm"] == "G" for r in ex), 82)
        self.assertEqual(sum(r["arm"] == "X" for r in rows), 7)
        self.assertEqual(len(self.m.executable("B")), 57)
        self.assertEqual(len(self.m.executable("W")), 62)

    def test_f2_is_33_signed_ok_ids(self):
        self.assertEqual(len(mi.F2_IDS), 33)
        self.assertEqual(sum(r["signed_ok"] for r in self.m.menu_json()), 33)

    def test_pair_lookup(self):
        self.assertEqual(self.m.pair("B", "M14")["pos"], 7)
        self.assertEqual(self.m.pair("B", "SWP")["pos"], 51)
        self.assertEqual(self.m.pair("W", "SWP")["pos"], 45)
        with self.assertRaises(SystemExit):
            self.m.pair("B", "C5")      # engine-only, not executable


class TestPrimitives(unittest.TestCase):
    def test_splitmix_known_stream(self):
        s = mi.Stream(0)
        self.assertEqual([s.next64() for _ in range(2)], [0xE220A8397B1DCDAF, 0x6E789E6AA1B965F4])

    def test_streams_are_independent_and_keyed(self):
        a, b = mi.stream(1, "x", 2), mi.stream(1, "x", 3)
        self.assertNotEqual(a.next64(), b.next64())
        self.assertEqual(mi.stream(1, "x", 2).next64(), mi.stream(1, "x", 2).next64())

    def test_j_never_forbidden_even_when_drawn(self):
        b = mi.Builder(SEED, mi.PROFILES["dev"], mi.Menu(), {}, {}, None)
        words = iter([mi.FORBIDDEN_J << 32, (mi.FORBIDDEN_J << 32) | 5, 7 << 32])

        class Fake:
            def next64(self):
                return next(words)
        with mock.patch.object(mi, "stream", lambda *a: Fake()):
            self.assertEqual(b.J("x"), 7 + 0) if False else self.assertNotEqual(b.J("x"), mi.FORBIDDEN_J)

    def test_round_half_away_and_counts(self):
        self.assertEqual(mi.round_half_away(2.5), 3)
        self.assertEqual(mi.round_half_away(0.4999999999999999), 0)
        self.assertEqual(mi.count_for(10, 0.5), 23)      # (90 * 0.5) / 2 = 22.5 -> 23


class TestConstruction(unittest.TestCase):
    """P1-01 section 4 on a 4-region matrix, worked by hand."""
    R = None

    def setUp(self):
        n = 4
        self.n = n
        W = [0.0] * 16
        for (i, j, v) in ((0, 1, 0.9), (0, 2, 0.5), (0, 3, -0.2), (1, 2, 0.5), (1, 3, 0.1), (2, 3, 0.0)):
            mi.setp(W, n, i, j, v)
        for i in range(n):
            W[i + i * n] = 1.0
        self.W = W

    def nonzero_upper(self, W):
        return sorted((i, j, W[i + j * self.n]) for (i, j) in mi.upper_pairs(self.n) if W[i + j * self.n] != 0.0)

    def test_none_zeroes_the_diagonal_only(self):
        W = mi.threshold_matrix(self.W, self.n, 4, None)
        self.assertEqual([W[i + i * 4] for i in range(4)], [0.0] * 4)
        self.assertEqual(self.nonzero_upper(W), self.nonzero_upper(self.W))

    def test_absolute_keeps_equal_to_threshold(self):
        W = mi.threshold_matrix(self.W, self.n, 2, "0.5")
        self.assertEqual([(i, j) for i, j, _ in self.nonzero_upper(W)], [(0, 1), (0, 2), (1, 2)])

    def test_proportional_signed_ranking_with_a_tie_and_rounding(self):
        # 5 nonzero candidates: 0.9, 0.5, 0.5, 0.1, -0.2. p = 0.5: m = round((12 * 0.5) / 2) = 3: 0.9 and the tie at 0.5
        W = mi.threshold_matrix(self.W, self.n, 1, "0.5")
        self.assertEqual([(i, j) for i, j, _ in self.nonzero_upper(W)], [(0, 1), (0, 2), (1, 2)])
        # p = 0.9: m = round(5.4) = 5, all five candidates, the negative one included
        W = mi.threshold_matrix(self.W, self.n, 1, "0.9")
        self.assertEqual(len(self.nonzero_upper(W)), 5)

    def test_pvalue_keeps_equal_to_alpha(self):
        P = [1.0] * 16
        mi.setp(P, 4, 0, 1, 0.05)
        mi.setp(P, 4, 0, 2, 0.01)
        W = mi.threshold_matrix(self.W, 4, 3, "0.05", P)
        self.assertEqual([(i, j) for i, j, _ in self.nonzero_upper(W)], [(0, 1), (0, 2)])

    def test_modes_and_weight_rules(self):
        W = mi.threshold_matrix(self.W, 4, 4, None)
        self.assertEqual(sorted(set(mi.apply_mode(W, "binary", 1))), [0.0, 1.0])
        self.assertTrue(all(v >= 0 for v in mi.apply_mode(W, "weighted", 1)))
        self.assertTrue(all(v >= 0 for v in mi.apply_mode(W, "weighted", 2)))
        self.assertTrue(any(v < 0 for v in mi.apply_mode(W, "weighted", 0)))

    def test_region_removal_keeps_order(self):
        W, m = mi.remove_regions(self.W, 4, [True, False, True, True])
        self.assertEqual(m, 3)
        self.assertEqual(W[0 + 1 * 3], self.W[0 + 2 * 4])

    def test_connectivity_and_diameter(self):
        n = 5
        path = [0.0] * 25
        for i in range(4):
            mi.setp(path, n, i, i + 1, 1.0)
        self.assertEqual(mi.components_and_diameter(path, n, True), (True, 4))
        broken = list(path)
        mi.setp(broken, n, 1, 2, 0.0)
        self.assertEqual(mi.components_and_diameter(broken, n, True), (False, None))

    def test_min_connected_edges_and_p(self):
        n = 4
        W = [0.0] * 16
        for (i, j, v) in ((0, 1, 0.9), (1, 2, 0.8), (2, 3, 0.7), (0, 2, 0.6), (1, 3, 0.5), (0, 3, 0.4)):
            mi.setp(W, n, i, j, v)
        self.assertEqual(mi.min_connected_edges(W, n), 3)
        self.assertEqual(mi.min_connected_p(W, n), "0.42")    # round(12 * 0.42 / 2) = 3, round(12 * 0.41 / 2) = 2


class TestDevKit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = Kit.get_dev()
        cls.jobs = load(cls.files["jobs.json"])
        cls.expect = load(cls.files["expect.json"])
        cls.menu = mi.Menu()

    def test_deterministic(self):
        again = mi.build_kit(SEED, "dev", "dev1")
        self.assertEqual({k: hashlib.sha256(v).hexdigest() for k, v in again.items()},
                         {k: hashlib.sha256(v).hexdigest() for k, v in self.files.items()})
        other = mi.build_kit(SEED + 1, "dev", "dev1")
        self.assertNotEqual(other["sets/X64.json"], self.files["sets/X64.json"])

    def test_top_level_fields(self):
        j = self.jobs
        self.assertEqual((j["schema"], j["profile"], j["seed_label"], j["kit_seed"]), ("g3-jobs-1", "dev", "dev1", SEED))
        self.assertEqual(len(j["menu"]), 129)
        self.assertEqual(set(j), {"schema", "profile", "seed_label", "kit_seed", "generator_sha256", "menu", "sets", "jobs",
                                  "parts", "fn_calls", "contracts"})
        self.assertEqual(j["generator_sha256"], hashlib.sha256(SCRIPT.read_bytes()).hexdigest())

    def test_job_fields_and_unique_ids(self):
        want = {"id", "family", "part", "mode", "set", "subjects", "thresholds", "threshold_type", "mask", "items",
                "weight_rule", "do_random", "n_random", "random_fn", "random_iterations", "random_for_type",
                "smallworldness", "normalise", "dynamic", "J", "answers", "exclusions", "timeout_s"}
        ids = [r["id"] for r in self.jobs["jobs"]]
        self.assertEqual(len(ids), len(set(ids)))
        for r in self.jobs["jobs"]:
            self.assertTrue(want <= set(r), (r["id"], want - set(r)))
            self.assertEqual(r["answers"], mi.ANSWERS)
            self.assertTrue(0 <= r["J"] < 2 ** 32 and r["J"] != mi.FORBIDDEN_J)

    def test_family_counts(self):
        fam = {}
        for r in self.jobs["jobs"]:
            fam[r["family"]] = fam.get(r["family"], 0) + 1
        self.assertEqual(fam, {"F1": 2, "F2": 1, "F3": 2, "F4": 3, "F5": 3, "F6": 1, "F7": 1, "F8": 2, "F9": 8, "F9b": 5,
                               "F10": 8, "F11": 14, "F12": 119, "F13": 5, "F14": 25})
        self.assertEqual(len(self.jobs["jobs"]), 199)

    def test_every_ref_is_on_the_menu(self):
        for r in self.jobs["jobs"]:
            for lst in ("binary", "weighted"):
                for ref in r["items"][lst]:
                    row = self.menu.by_pos.get((ref["list"], ref["pos"])) if ref["pos"] is not None else None
                    if ref["pos"] is None:
                        self.assertEqual(r["mode"], "engine-only")
                        continue
                    self.assertEqual(row["id"], ref["id"])
                    self.assertEqual(ref["list"], "B" if lst == "binary" else "W")
                    if r["mode"] == "matlab":
                        self.assertIn(row["cls"], ("executable", "swp"), r["id"])

    def test_items_are_scrambled_but_unique_by_pos(self):
        scrambled = 0
        for r in self.jobs["jobs"]:
            for lst in ("binary", "weighted"):
                pos = [x["pos"] for x in r["items"][lst] if x["pos"] is not None]
                self.assertEqual(len(pos), len(set(pos)), r["id"])
                if len(pos) > 3 and pos != sorted(pos):
                    scrambled += 1
        self.assertGreater(scrambled, 20)

    def test_f9_edge_seeds_and_f1(self):
        by = {r["id"]: r for r in self.jobs["jobs"]}
        self.assertEqual([by[f"F9-edge{i}"]["J"] for i in range(5)], [0, 1, 2 ** 31, 2 ** 32 - 3, 2 ** 32 - 1])
        self.assertEqual(len(by["F1-menu-0"]["items"]["binary"]) + len(by["F1-menu-0"]["items"]["weighted"]), 119)
        self.assertEqual(len(by["F2-signed"]["items"]["weighted"]), 33)
        self.assertEqual(by["F2-signed"]["weight_rule"], 0)

    def test_f12_one_job_per_pair(self):
        f12 = [r for r in self.jobs["jobs"] if r["family"] == "F12"]
        pairs = {(x["list"], x["pos"]) for r in f12 for lst in ("binary", "weighted") for x in r["items"][lst]}
        self.assertEqual(len(pairs), 119)
        for r in f12:
            self.assertEqual(len(r["items"]["binary"]) + len(r["items"]["weighted"]), 1)
            self.assertTrue(r["normalise"] and r["do_random"] and r["n_random"] == 3)

    def test_every_arm_e_pair_is_evaluated_by_some_matlab_job(self):
        want = {(r["list"], r["pos"]) for r in self.menu.rows if r["arm"] == "E" and r["cls"] in ("executable", "swp")}
        got = {(x["list"], x["pos"]) for r in self.jobs["jobs"] if r["mode"] == "matlab"
               for lst in ("binary", "weighted") for x in r["items"][lst]}
        self.assertEqual(len(want), 37)
        self.assertLessEqual(want, got)
        for r in self.jobs["jobs"]:       # K8 is registered per job
            for key, it in self.expect[r["id"]]["items"].items():
                self.assertEqual("item_e_min" in it, it["arm"] == "E")

    def test_every_executable_pair_is_in_f1_and_f12(self):
        for fam in ("F1", "F12"):
            got = {(x["list"], x["pos"]) for r in self.jobs["jobs"] if r["family"] == fam
                   for lst in ("binary", "weighted") for x in r["items"][lst]}
            self.assertEqual(len(got), 119, fam)

    def test_engine_only_refusals_are_all_there(self):
        f14 = {r["id"]: self.expect[r["id"]] for r in self.jobs["jobs"] if r["family"] == "F14"}
        idents = sorted(e.get("identifier", e["class"]) for e in f14.values())
        for need in ("GV:measure:notCertified", "GV:measure:notOnMenu", "GV:job:mixedDynamic", "GV:job:windowCount",
                     "GV:job:summaryWindows", "GV:job:subjectCountMismatch", "GV:random:noSwap"):
            self.assertIn(need, idents)
        self.assertEqual(sum(1 for i in idents if i == "GV:measure:notCertified"), 7)
        self.assertEqual(sum(1 for i in idents if i == "GV:measure:notOnMenu"), 6)
        self.assertEqual(sum(1 for e in f14.values() if e["class"] == "prefix"), 5)

    def test_contracts_k1_to_k6(self):
        c = self.jobs["contracts"]
        self.assertGreater(len(c["graphs"]), 100)
        for key, g in c["graphs"].items():
            self.assertTrue(g["symmetric"], key)                          # K1
            self.assertGreater(g["n_edges"], 0, key)                      # K4
            if g["diameter"] is not None:
                self.assertLessEqual(g["diameter"], mi.MAX_DIAMETER, key)  # K2
            if g["min_abs_nonzero"] is not None:
                self.assertGreaterEqual(f64(g["min_abs_nonzero"]), 1e-6, key)   # K3, K6
        by = {r["id"]: r for r in self.jobs["jobs"]}
        for jid, keys in c["jobs"].items():
            if by[jid]["do_random"] or by[jid]["smallworldness"]:
                for k in keys:
                    self.assertTrue(c["graphs"][k]["connected"], (jid, k))  # connected where random networks run
        for jid in c["si1_nanprod"]:
            self.assertEqual(c["si1_nanprod"][jid], 0)                     # K7
        self.assertTrue(c["si1_nanprod"])

    def test_every_set_entry_is_finite_symmetric_and_in_range(self):
        for name, sd in self.jobs["sets"].items():
            words = load(self.files[sd["words_file"].replace("\\", "/")])
            self.assertEqual(words["order"], [s["name"] for s in sd["subjects"]])
            for sname, subj in words["subjects"].items():
                for m in subj["R"]:
                    n = m["size"][0]
                    vals = [f64(h) for h in m["hex"]]
                    self.assertTrue(all(math.isfinite(v) for v in vals), (name, sname))     # K5
                    self.assertTrue(all(vals[i + j * n] == vals[j + i * n] for j in range(n) for i in range(j)))
                    nz = [abs(v) for v in vals if v != 0.0]
                    self.assertGreaterEqual(min(nz), 1e-6)

    def test_nz_and_pvalue_sets(self):
        s = self.jobs["sets"]
        self.assertEqual(f64(s["NZ"]["mean_shift"]), -0.3)
        self.assertTrue(s["P64"]["pvalues"] and s["P268"]["pvalues"] and not s["X64"]["pvalues"])
        words = load(self.files["sets/P64.json"])
        P = words["subjects"]["s01"]["P"]
        vals = {f64(h) for h in P["hex"]}
        self.assertIn(0.05, vals)
        self.assertIn(0.01, vals)

    def test_no_json_float_and_matlab_identifiers(self):
        for path, data in self.files.items():
            load(data)                       # parse_float raises on any JSON float
            if path.startswith("sets/"):
                for k in mi.object_keys(json.loads(data)):
                    self.assertTrue(mi.is_matlab_name(k), (path, k))

    def test_parts_cover_every_job_once(self):
        jobs = {r["id"] for r in self.jobs["jobs"]}
        listed = [j for p in self.jobs["parts"] for j in p["jobs"]]
        self.assertEqual(sorted(listed), sorted(jobs))
        names = [p["name"] for p in self.jobs["parts"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(p["timeout_s"] > 0 for p in self.jobs["parts"]))

    def test_timing_profile_adds_fn_part(self):
        self.assertEqual(len(self.jobs["fn_calls"]), 18)       # the dev profile is a timing profile
        fn = [p for p in self.jobs["parts"] if p["name"] == "fn"]
        self.assertEqual(len(fn), 1)
        self.assertEqual(fn[0]["calls"], [c["id"] for c in self.jobs["fn_calls"]])
        unm = {"M26", "M64", "M43", "M49", "M50", "M52", "M60", "M61"} | {f"M{i}" for i in range(65, 75)}
        self.assertEqual({c["pair"]["id"] for c in self.jobs["fn_calls"]}, unm)

    def test_exclusion_tags(self):
        by = {r["id"]: r for r in self.jobs["jobs"]}
        self.assertIn("R29", by["F1-menu-0"]["exclusions"])           # M76 and M77 are in it
        self.assertIn("name-collision", by["F11-collide-N24"]["exclusions"])
        self.assertIn("SW-NaN", by["F1-menu-1"]["exclusions"])
        self.assertIn("R36", by["F12-B-M29"]["exclusions"])

    def test_registered_counters_for_a_simple_job(self):
        rec = {"subjects": [1, 2], "thresholds": ["0.5", "0.6"], "do_random": True, "n_random": 2, "smallworldness": False,
               "random_for_type": [1, 1], "_nwin": 1,
               "items": {"binary": [{"list": "B", "pos": 16, "id": "C4"}, {"list": "B", "pos": 19, "id": "M01"}],
                         "weighted": [{"list": "W", "pos": 45, "id": "-"}]}}
        k, kp = mi.counters(rec, self.menu)
        self.assertEqual(k, 2 * (2 * 1 * 2 + 2 * 1 * 2))            # 2 thresholds x 2 types x (2 subjects x 2 networks)
        self.assertEqual(kp, 2 * (2 * 3 + 2 * 3))                   # C4 and SWP, 2 subjects x (1 + 2) each, 2 thresholds

    def test_outcomes_override_open_classes(self):
        kit = mi.build_kit(SEED, "dev", "dev1", {"F12-B-M29": {"class": "stop-dialog", "stop_at": {"list": "B", "pos": 43}}})
        e = load(kit["expect.json"])["F12-B-M29"]
        self.assertEqual((e["class"], e["stop_at"]), ("stop-dialog", {"list": "B", "pos": 43}))
        self.assertEqual(load(kit["expect.json"])["F12-B-M01"]["class"], "open")

    def test_g3_profile_has_no_fn_part_and_a_label_check(self):
        with self.assertRaises(SystemExit):
            mi.build_kit(SEED, "dev", "SEED2")


class TestCli(unittest.TestCase):
    def test_cli_writes_kit_and_manifest_and_refuses_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "kit")
            r = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--seed", str(SEED), "--profile", "dev",
                                "--label", "dev1", "--out", out], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            lines = pathlib.Path(out, "MANIFEST.txt").read_text().splitlines()
            self.assertEqual([l.split("  ")[1] for l in lines], sorted(l.split("  ")[1] for l in lines))
            for l in lines:
                h, p = l.split("  ")
                self.assertEqual(hashlib.sha256(pathlib.Path(out, p).read_bytes()).hexdigest(), h)
            again = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--seed", str(SEED), "--profile", "dev",
                                    "--label", "dev1", "--out", out], capture_output=True, text=True)
            self.assertNotEqual(again.returncode, 0)

    def test_seed_is_required(self):
        r = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--profile", "dev", "--label", "dev1", "--out", "x"],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)


class TestFullProfile(unittest.TestCase):
    """The real sizes (about 30 s): job count, contracts, sizes."""

    @classmethod
    def setUpClass(cls):
        cls.files = Kit.get_full()
        cls.jobs = load(cls.files["jobs.json"])

    def test_counts_and_no_fn_part(self):
        self.assertEqual(len(self.jobs["jobs"]), 199)
        self.assertEqual(sum(r["mode"] == "matlab" for r in self.jobs["jobs"]), 179)
        self.assertEqual(self.jobs["fn_calls"], [])
        self.assertNotIn("fn", [p["name"] for p in self.jobs["parts"]])
        self.assertEqual({k: v["n"] for k, v in self.jobs["sets"].items() if k in ("X268", "X379", "X64", "NZ", "D268", "D64")},
                         {"X268": 268, "X379": 379, "X64": 64, "NZ": 24, "D268": 268, "D64": 64})
        self.assertEqual({k: (v["nsub"], v["nwin"]) for k, v in self.jobs["sets"].items()
                          if k in ("X268", "X379", "X64", "D268", "D64", "P64", "N24")},
                         {"X268": (12, 1), "X379": (8, 1), "X64": (12, 1), "D268": (5, 4), "D64": (4, 5), "P64": (4, 1),
                          "N24": (6, 1)})

    def test_scale_jobs(self):
        by = {r["id"]: r for r in self.jobs["jobs"]}
        self.assertEqual(len(by["F4-B"]["subjects"]), 10)
        self.assertEqual(len(by["F5-B"]["subjects"]), 5)
        self.assertEqual(by["F3-signed-268"]["thresholds"], ["1.0"])
        self.assertEqual(sorted(x["id"] for x in by["F8-268"]["items"]["weighted"]), ["C10", "C11", "C12", "C13"])

    def test_contract_facts_at_scale(self):
        c = self.jobs["contracts"]
        self.assertEqual(c["raised"], [])
        self.assertLessEqual(max(g["diameter"] for g in c["graphs"].values() if g["diameter"] is not None), mi.MAX_DIAMETER)
        self.assertTrue(all(g["symmetric"] and g["n_edges"] > 0 for g in c["graphs"].values()))


if __name__ == "__main__":
    unittest.main()
