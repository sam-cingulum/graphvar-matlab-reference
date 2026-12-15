"""Self-tests of make_input.py. Run: python3 -I -B firstblind/g2/test_make_input.py

The seeds here are test seeds only. They are neither the timing smoke's seed (firstblind/g2-timing/SEED) nor G2's.
"""
import ast
import builtins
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
ALLOWED_IMPORTS = {"argparse", "functools", "hashlib", "json", "math", "operator", "os", "struct", "sys"}
ALLOWED_MATH = {"sqrt", "ldexp"}  # sqrt is correctly rounded by IEEE-754; ldexp is exact
f64 = lambda h: struct.unpack(">d", bytes.fromhex(h))[0]
# MANIFEST.txt of make_input.py --seed 101 --profile smoke (test seed 101 only).
GOLDEN_101 = """\
8c23509638b015728b95de00149869ecefadddd53c450e91794d1154329c0bd1  n268/base/construct.json
bbd80a5395fdece4b116e5ed7ce6227a079a37a463dc4f2eb81c3214aa4f3de7  n268/base/matrices.json
eef1c5b1e92ac14adb738a8c63bf4ee9436f2a560635eade6977824e3dccfe40  n268/base/nm.json
f167f21f675b8e0ea816342ad058c8b56aaa29fa8e6bdc607f4d34e81db4fbe2  n268/base/nm4.json
fd0f927f331a109bb00ad7c5a41f57cc9c67b9ff5cce668ed62d0f5da284476c  n268/cm/p103/matrices.json
ab1104f0dce5fa9beeb0fabc2819a86deadc1af445b4b1e733a7d3cda236e778  n268/cm/p2c/cmeasures.json
fd0f927f331a109bb00ad7c5a41f57cc9c67b9ff5cce668ed62d0f5da284476c  n268/cm/p2c/matrices.json
aef7ecbe4a5f6cf14e75d7e478d781d4797c50bb198c038f7b66c52e7247864e  n268/cm/phase1/construct.json
fd0f927f331a109bb00ad7c5a41f57cc9c67b9ff5cce668ed62d0f5da284476c  n268/cm/phase1/matrices.json
22031f966e0f1b441119e5ca56d5ebbb2d2bd676d16c1db5b9e5b830ee35ef56  n268/expect.json
9911b3449d5692728710c9b0f68362fb845b6418157e5d8cb5a3dc133fef9659  n268/mb/construct.json
ae486ef141179c87ecd48f1f7ae12cd5c7fdd1a2e044e103c2781f9a0dcf5afe  n268/mb/matrices.json
8095a18c2e34e487a9c068506c15bd40260fd43fca88032a41d9df4540e7eb54  n268/mb/measures.json
a0b788826e21d571abb499e4f29d91afd0c589ae2e21a6079eaa91a345142872  n268/mw/construct.json
d6e5edc4b10c7e49634cfcbe77a6e1a233ffcd4e4379c69660ed2038b48f829e  n268/mw/matrices.json
0c4e953ee8d5d3a89600531488412157906901628bcd98c2b8cdc8508341545a  n268/mw/measures.json
cd654d256dc5a5a8a35aed2752844367b21d2d5c74fde6248361c00990660b8d  n268/mwd/construct.json
d8f41ab77e012d95029a9fb8433eb214f14a8f43d3dae94208e2ae1d06db7eec  n268/mwd/matrices.json
3fd52e632728b87d5b1a345baa2643e3861bdc67da1c87fd47fc95683fe1454c  n268/mwd/measures.json
040099f2d128d197689f475739f611180f312a91b7ad1aae34d42c73029e701d  n268/nm2/nm.json
b372d90610970c27918fc41a26c70d58cdbb8f34ef1e52b2dcd8bd98e28feda7  n268/nm2/nm2.json
cafc1df4caa0bdd5682abdab8fe11a2e15bb8b1c4fc72f3dd5c3b392755c4ef3  n379/base/construct.json
e7f9130bcba6ca905c84389368cf834fe87bd89ab0027c65df4197cadd848e80  n379/base/matrices.json
6f24298b05fa50b4b1f3551d03c713f4f0ed854f0c8f51363f20b9038799985b  n379/base/nm.json
bbf665f2b78e00ce9bbe6a2c9d24ec04edc940277ba2c5d088ed547835841260  n379/base/nm4.json
1ae909eae9edca46ff28ff75e1a2953508da486f1d6335a84a15adb852bf48b7  n379/cm/p103/matrices.json
465afa2dcd864636a1f636d08531ce5f6f66de390baffe0140a3e56e14a5ec13  n379/cm/p2c/cmeasures.json
1ae909eae9edca46ff28ff75e1a2953508da486f1d6335a84a15adb852bf48b7  n379/cm/p2c/matrices.json
fb031faf7547019f3cf1113c26e73d6ac11b03a22140c6af1a3737f19156ebd4  n379/cm/phase1/construct.json
1ae909eae9edca46ff28ff75e1a2953508da486f1d6335a84a15adb852bf48b7  n379/cm/phase1/matrices.json
477394f6b3a9ec07699e5c67b57d362a8635425075f05a28460dda6189dd9e1f  n379/expect.json
576c1f5b9dbf8cbc6455a481afb8f5db1a28e878a5097b93d2932eed49cc685a  n379/mb/construct.json
e0d9071668eb45afdd1f9fe74e51ea016b58201bbdf658a1783f3513da38aec9  n379/mb/matrices.json
754cfd3ce8cd31d52a2ac333962ce66d9c5c64f8317624642089d9c82224cf4f  n379/mb/measures.json
d858d9f24a6286db0cc3a2a6f91937e030c0906101e32895975a2b361a0b63f1  n379/mw/construct.json
a362f4902687630d6116edb3d8b5f93f2114b1d34bc57b251dacdebcfc976690  n379/mw/matrices.json
18b5c9c25679d8920f2b337345ccdcf96234914c00ac4a814dacc47a4da812f6  n379/mw/measures.json
bba58f3986c82b3a2d189d2a11420a65adf227c7f02efac6261812b7b086c7cc  n379/mwd/construct.json
686313eb3c56d98ac88e896b24509c6df998093d32d10976277dea0c6fb06740  n379/mwd/matrices.json
5b2038fe9509bd0e50cfbce00fb8646671778f86477936a3bb3b2b22ed2c590b  n379/mwd/measures.json
528a9e8dabf1d442a0d3f7998a68074cbd8451673ee5e995ec6471ee1b808bb1  n379/nm2/nm.json
b372d90610970c27918fc41a26c70d58cdbb8f34ef1e52b2dcd8bd98e28feda7  n379/nm2/nm2.json
"""


def run_cli(out, seed=SEED):
    return subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--seed", str(seed), "--profile", "smoke",
                           "--out", str(out)], capture_output=True, text=True)


def tree(out):
    return {str(p.relative_to(out)): p.read_bytes() for p in sorted(pathlib.Path(out).rglob("*")) if p.is_file()}


class Kit(unittest.TestCase):
    """One CLI run shared by the content checks, plus the determinism and libm runs."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = pathlib.Path(cls.tmp.name)
        proc = run_cli(cls.base / "a")
        assert proc.returncode == 0, proc.stderr
        cls.a = tree(cls.base / "a")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def load(self, n, name, folder="base"):
        return json.loads(self.a[f"n{n}/{folder}/{name}"])

    # ------------------------------------------------------------------ the two checks the lead required

    def test_two_runs_are_byte_identical_with_equal_sha256(self):
        proc = run_cli(self.base / "b")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        b = tree(self.base / "b")
        self.assertEqual(sorted(self.a), sorted(b))
        for path in self.a:
            self.assertEqual(self.a[path], b[path], path)
            self.assertEqual(hashlib.sha256(self.a[path]).hexdigest(), hashlib.sha256(b[path]).hexdigest())
        manifest = self.a["MANIFEST.txt"].decode().splitlines()
        self.assertEqual(len(manifest), 42)  # per atlas: base/ 4, mb/ mw/ mwd/ 3 each, cm/ 5, nm2/ 2, expect.json
        for line in manifest:  # the manifest names every case file with its true sha256
            digest, path = line.split("  ")
            self.assertEqual(hashlib.sha256(self.a[path]).hexdigest(), digest)
        self.assertEqual(sorted(p for p in self.a if p != "MANIFEST.txt"), sorted(l.split("  ")[1] for l in manifest))

    def test_no_float_depends_on_libm(self):
        # 1) Source: only these imports; from math only sqrt and ldexp; no sum()/pow()/fsum; ** only on integers.
        source = SCRIPT.read_text()
        tree_ = ast.parse(source)
        for node in ast.walk(tree_):
            if isinstance(node, ast.Import):
                self.assertTrue({a.name for a in node.names} <= ALLOWED_IMPORTS, ast.dump(node))
            self.assertNotIsInstance(node, ast.ImportFrom)
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "math":
                self.assertIn(node.attr, ALLOWED_MATH, f"math.{node.attr}")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotIn(node.func.id, {"sum", "pow", "round", "eval", "exec"}, node.func.id)
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
                ints = all(isinstance(x, ast.Constant) and type(x.value) is int and x.value >= 0
                           for x in (node.left, node.right))
                self.assertTrue(ints, f"** at line {node.lineno} is not a non-negative integer power")
        # 2) Run: the same kit, with every other math function and the built-in sum/pow made to fail.
        class OnlySqrtLdexp:
            sqrt, ldexp = staticmethod(math.sqrt), staticmethod(math.ldexp)

            def __getattr__(self, name):
                raise AssertionError(f"math.{name} used")

        def refuse(*a, **k):
            raise AssertionError("built-in sum/pow used")

        out = self.base / "libm"
        with mock.patch.object(mi, "math", OnlySqrtLdexp()), mock.patch.object(builtins, "sum", refuse), \
                mock.patch.object(builtins, "pow", refuse):
            mi.write_kit(SEED, "smoke", str(out))
        self.assertEqual(tree(out), self.a)
        # 3) Output: every number in a case file is an integer; every float is a binary64 hex word.
        def walk(x):
            if isinstance(x, float):
                self.fail("a JSON float was written")
            if isinstance(x, dict):
                for v in x.values():
                    walk(v)
            if isinstance(x, list):
                for v in x:
                    walk(v)
        # The one exception is nm2/nm2.json, battery 2's published input copied verbatim (lead ruling Q1 (b)): its
        # floats were written by the spec's generator, not here, and every one is exactly k * 2^-27.
        verbatim = {f"n{n}/nm2/nm2.json" for n in mi.ATLASES}
        for path, data in self.a.items():
            if path.endswith(".json") and path not in verbatim:
                walk(json.loads(data))
        for path in verbatim:
            obj = json.loads(self.a[path])
            us = [u for part in ("craft", "words") for c in obj[part] for u in c["u"]]
            self.assertEqual(len(us), 5609)
            self.assertTrue(all(type(u) is float and 0.0 < u < 1.0 and (u * 2 ** 27).is_integer() for u in us))
            self.assertTrue(all(type(x) is int for c in obj["craft"] for x in c["state"]))

    def test_nm2_input_is_battery_2s_published_input_verbatim(self):
        published = (HERE / "nm2_battery2_input.json").read_bytes()
        self.assertEqual(hashlib.sha256(published).hexdigest(), mi.NM2_INPUT_SHA256)
        self.assertEqual(mi.NM2_INPUT_SHA256, "b372d90610970c27918fc41a26c70d58cdbb8f34ef1e52b2dcd8bd98e28feda7")
        for n in mi.ATLASES:
            self.assertEqual(self.a[f"n{n}/nm2/nm2.json"], published)                        # byte for byte
        self.assertEqual({k: len(v) for k, v in json.loads(published).items()}, {"craft": 644, "words": 1, "seeds": 700})
        # A changed byte is refused, not written.
        changed = self.base / "nm2_changed.json"
        changed.write_bytes(published.replace(b'"seed": 1}', b'"seed": 2}', 1))
        with mock.patch.object(mi, "NM2_INPUT", str(changed)):
            with self.assertRaises(SystemExit) as cm:
                mi.write_kit(SEED, "smoke", str(self.base / "refused_nm2"))
        self.assertIn("is not graphvar-spec reference/nm/inputs/nm2.json", str(cm.exception))

    def test_golden_manifest_on_every_python(self):
        # Generated on CPython 3.14; CI runs this on 3.10 (ubuntu-22.04) and 3.12 (ubuntu-24.04), either side of
        # the 3.12 change to sum(). Every Python must write these exact bytes.
        self.assertEqual(self.a["MANIFEST.txt"].decode(), GOLDEN_101)

    # ------------------------------------------------------------------ exact primitives

    def test_splitmix64_known_answers(self):
        s = mi.Stream(1234567)
        self.assertEqual([s.next64() for _ in range(5)], [6457827717110365317, 3203168211198807973,
                                                          9817491932198370423, 4593380528125082431,
                                                          16408922859458223821])
        self.assertEqual(mi.Stream(0).next64(), 0xE220A8397B1DCDAF)

    def test_uniform_is_exact_and_gauss_adds_left_to_right(self):
        s, t = mi.stream(7, "u"), mi.stream(7, "u")
        for _ in range(1000):
            u = s.uniform()
            k = t.next64() >> 11
            self.assertEqual(u, k / 9007199254740992)  # k / 2^53: exact for k < 2^53
            self.assertTrue(0.0 <= u < 1.0)
        s, t = mi.stream(7, "g"), mi.stream(7, "g")
        for _ in range(200):
            acc = 0.0
            for _ in range(12):
                acc = acc + t.uniform()
            self.assertEqual(s.gauss(), acc - 6.0)

    def test_streams_are_independent_of_use_order(self):
        a1 = mi.stream(5, "x", 1).next64()
        mi.stream(5, "y", 1).next64()
        self.assertEqual(mi.stream(5, "x", 1).next64(), a1)
        self.assertNotEqual(mi.stream(5, "x", 2).next64(), a1)

    def test_another_seed_gives_other_inputs(self):
        out = self.base / "other"
        mi.write_kit(SEED + 1, "smoke", str(out))
        self.assertNotEqual(tree(out)["n268/base/matrices.json"], self.a["n268/base/matrices.json"])

    # ------------------------------------------------------------------ content

    def test_connectomes(self):
        for n in mi.ATLASES:
            mx = self.load(n, "matrices.json")
            W = [f64(h) for h in mx[f"fc_{n}_s1"]["hex"]]
            self.assertEqual(mx[f"fc_{n}_s1"]["size"], [n, n])
            self.assertTrue(all(W[i + i * n] == 1.0 for i in range(n)))
            off = [(i, j) for j in range(n) for i in range(j + 1, n)]
            self.assertTrue(all(mx[f"fc_{n}_s1"]["hex"][i + j * n] == mx[f"fc_{n}_s1"]["hex"][j + i * n] for i, j in off))
            self.assertTrue(all(-1.0 <= W[i + j * n] <= 1.0 for i, j in off))
            self.assertTrue(any(W[i + j * n] < 0 for i, j in off), "no negative correlations")
            hexes = [mx[f"fc_{n}_s1"]["hex"][i + j * n] for i, j in off]
            self.assertEqual(hexes.count("8000000000000000"), 3)                         # -0.0 pairs
            self.assertGreaterEqual(hexes.count("0000000000000000"), 3)                  # +0.0 pairs
            mags = {}
            for i, j in off:
                mags.setdefault(abs(W[i + j * n]), set()).add(math.copysign(1.0, W[i + j * n]))
            ties = [m for m, signs in mags.items() if m > 0 and signs == {1.0, -1.0}]
            self.assertGreaterEqual(len(ties), len(mi.TIE_DENSITIES), "planted signed ties missing")
            P = [f64(h) for h in mx[f"pv_{n}_s1"]["hex"]]
            self.assertTrue(all(P[i + i * n] == 0.0 for i in range(n)))
            self.assertGreaterEqual(sum(1 for i, j in off if P[i + j * n] == 0.05), 1)
            self.assertGreaterEqual(sum(1 for i, j in off if P[i + j * n] == 0.01), 1)
            C = [f64(h) for h in mx[f"sc_{n}_s1"]["hex"]]
            for v in C:
                k = v * 64.0
                self.assertTrue(v >= 0.0 and k == int(k) and k <= 1023)
            self.assertTrue(math.isnan(f64(mx[f"fc_{n}_nan"]["hex"][1])))
            self.assertTrue(math.isinf(f64(mx[f"fc_{n}_inf"]["hex"][1])))

    def test_case_files_match_the_existing_schemas(self):
        for n in mi.ATLASES:
            mx = self.load(n, "matrices.json")
            cons = self.load(n, "construct.json")
            keys = {"case", "matrix", "type", "value", "mode", "neg_rule", "mask", "pvalues"}
            for c in cons:
                self.assertTrue(keys <= set(c) <= keys | {"rank"}, c["case"])
                self.assertIn(c["matrix"], mx)
                if c["type"] == "significance":
                    self.assertIn(c["pvalues"], mx)
            self.assertEqual(len({c["case"] for c in cons}), len(cons))
            masks = [c["mask"] for c in cons if c["mask"] is not None]
            self.assertIn(sum(masks[0]), (360, 250))
            self.assertIn(n - 1, [len(m) for m in masks])                                 # the refusal case
            by_id = {c["case"]: c for c in cons}
            seen = []
            for folder, kind in (("mb", "binary"), ("mw", "weighted"), ("mwd", "weighted")):
                fm, fc, fx = (self.load(n, f, folder) for f in ("matrices.json", "construct.json", "measures.json"))
                self.assertTrue(fx, folder)
                used = {m["graph"]["construct"] for m in fx}
                self.assertEqual({c["case"] for c in fc}, used, folder)         # exactly the constructions used
                for c in fc:
                    self.assertEqual(c, by_id[c["case"]])                         # identical to base/'s record
                    self.assertEqual(c["mode"], kind)
                    self.assertEqual(c["type"] == "none", folder == "mwd")
                    for k in (c["matrix"], c["pvalues"]):
                        if k:
                            self.assertEqual(fm[k], mx[k])                        # the same words as base/
                self.assertEqual(set(fm), {c["matrix"] for c in fc} | {c["pvalues"] for c in fc if c["pvalues"]})
                for m in fx:
                    self.assertEqual(m["measures"], mi.BINARY_MEASURES if kind == "binary" else mi.WEIGHTED_MEASURES)
                seen += [m["case"] for m in fx]
            self.assertEqual(len(seen), len(set(seen)))
            self.assertEqual(len(seen), 9)                                          # 4 binary, 4 sparse, 1 dense
            # cm/: ref-p2c.yml's tree. {"matrix": k} resolves in p103/; every file is non-empty; the graphs are base/'s.
            cm = self.load(n, "cmeasures.json", "cm/p2c")
            self.assertEqual([(m["case"], m["measures"]) for m in cm],
                             [(f"g2t-{n}-cmeasure-0001", ["M76"]), (f"g2t-{n}-cmeasure-0002", ["M77"])])
            graphs = {f"g_{n}_s1", f"w_{n}_s1"}
            for folder in ("cm/phase1", "cm/p103", "cm/p2c"):
                fm = self.load(n, "matrices.json", folder)
                self.assertEqual(set(fm), graphs, folder)
                for k in graphs:
                    self.assertEqual(fm[k], mx[k])
            for m in cm:
                self.assertIn(m["graph"]["matrix"], self.load(n, "matrices.json", "cm/p103"))
            (p1,) = self.load(n, "construct.json", "cm/phase1")
            self.assertEqual(set(p1), keys)
            self.assertIn(p1["matrix"], self.load(n, "matrices.json", "cm/phase1"))
            # expect.json: every case of every case-record file, RETURNED except the four deliberate refusal inputs.
            expect = json.loads(self.a[f"n{n}/expect.json"])
            self.assertEqual(sorted(expect), sorted(f"{st}/{f}" for st, f in mi.STEP_FILES))
            self.assertEqual(list(expect["c/construct.jsonl"]), [c["case"] for c in cons])
            records = lambda key: [k for k in expect[key] if "/" not in k]       # the per-measure keys are below
            self.assertEqual(records("cm/measures.jsonl"), [m["case"] for m in cm])
            for folder in ("mb", "mw", "mwd"):
                self.assertEqual(list(expect[f"{folder}/construct.jsonl"]),
                                 [c["case"] for c in self.load(n, "construct.json", folder)])
                self.assertEqual(records(f"{folder}/measures.jsonl"),
                                 [m["case"] for m in self.load(n, "measures.json", folder)])
            anys = sorted(c for key in expect for c, e in expect[key].items() if e == "ANY"
                          and c not in mi.ENV_RECORDS.values()    # the null-model environment records are not cases
                          and c != mi.WILDCARD)                   # nor are nm2's other records (asserted below)
            self.assertEqual({expect[f"{s}/{s}.jsonl"][e] for s, e in mi.ENV_RECORDS.items()}, {"ANY"})
            self.assertEqual(anys, sorted(c["case"] for c in cons if c["matrix"].endswith(("_nan", "_inf"))
                                          or (c["mask"] is not None and len(c["mask"]) != n) or c["value"] == "1.5"))
            self.assertEqual(len(anys), 4)
            ruled = {(key, k): e for key in expect for k, e in expect[key].items() if isinstance(e, dict)}
            self.assertTrue(all(e in ("RETURNED", "ANY") for key in expect for k, e in expect[key].items()
                                if (key, k) not in ruled))
            # Per measure (lead ruling Q2): one key per measure of every measures case; the only ruled refusals are
            # the 24 negative-weight measures on mwd's signed graph, each naming its ruling.
            for key in mi.MEASURE_FILES:
                folder = key.split("/")[0]
                records = cm if folder == "cm" else self.load(n, "measures.json", folder)
                want = {f"{r['case']}/{m}" for r in records for m in r["measures"]}
                self.assertEqual({k for k in expect[key] if "/" in k}, want, key)
            (dense,) = self.load(n, "measures.json", "mwd")
            self.assertEqual(sorted(k for (key, k) in ruled),
                             sorted(f"{dense['case']}/{m}" for m in mi.NEGATIVE_WEIGHT_RULINGS))
            self.assertEqual(len(ruled), 24)
            self.assertEqual({key for key, _ in ruled}, {"mwd/measures.jsonl"})
            for (key, k), e in ruled.items():
                self.assertEqual(set(e), {"expect", "identifier", "ruling"})
                self.assertEqual((e["expect"], e["identifier"]), ("REFUSED", "GV:measure:negativeWeights"))
                self.assertRegex(e["ruling"], r"\Agraphvar-spec DEVIATIONS (18|22) \(Sam 27 Nov\)")
            self.assertEqual(sorted(mi.NEGATIVE_WEIGHT_RULINGS), [f"M{i}" for i in list(range(43, 53)) +
                                                                  list(range(58, 62)) + list(range(65, 75))])
            nm, nm4 = self.load(n, "nm.json"), self.load(n, "nm4.json")
            # nm2 (lead ruling Q1 (a)): battery 1's keys, the two graphs, and only the 4 small_world_propensity calls,
            # with the seeds they had in base/ before; every other base/ call keeps its id and seed.
            nm2 = self.load(n, "nm.json", "nm2")
            self.assertEqual(set(nm2), set(nm))
            self.assertEqual(nm2["rng"], nm["rng"])
            self.assertEqual(nm2["graphs"], nm["graphs"][:2])
            self.assertEqual([(c["fn"], c["graph"], c["args"]) for c in nm2["calls"]],
                             [("small_world_propensity", g, a) for g in (f"g_{n}_s1", f"w_{n}_s1") for a in ([], ["bin"])])
            self.assertEqual([c["case"] for c in nm2["calls"]],
                             [f"g2t-{n}-nm2-{i:04d}-small_world_propensity-{c['graph']}"
                              for i, c in enumerate(nm2["calls"], 1)])
            self.assertNotIn("small_world_propensity", {c["fn"] for c in nm["calls"]})
            numbers = [int(c["case"].split("-")[3]) for c in nm["calls"]]
            self.assertEqual(numbers, [i for i in range(1, 19) if i not in (4, 5, 10, 11)])
            calls = mi.stream(SEED, "calls", n)
            seeds = [1 + calls.below((1 << 31) - 1) for _ in range(18)]
            self.assertEqual([c["seed"] for c in nm["calls"]], [seeds[i - 1] for i in numbers])
            self.assertEqual([c["seed"] for c in nm2["calls"]], [seeds[i - 1] for i in (4, 5, 10, 11)])
            self.assertEqual(expect["nm2/nm2.jsonl"], {f"{c['case']}#{o}": "RETURNED" for c in nm2["calls"]
                                                       for o in ("a", "b")} | {"*": "ANY"})
            self.assertEqual(set(nm), {"graphs", "calls", "rng"})
            self.assertEqual(set(nm4), {"sum3", "graphs", "sw", "swpa", "shuffle"})
            names = {g["name"] for g in nm["graphs"]}
            for g in nm["graphs"]:
                W = g["W"]
                self.assertEqual(len(W), n * n)
                self.assertTrue(all(W[i + i * n] == "0000000000000000" for i in range(n)))
                self.assertTrue(all(W[i + j * n] == W[j + i * n] for j in range(n) for i in range(j + 1, n)))
            for c in nm["calls"]:
                self.assertIn(c["graph"], names)
                self.assertTrue(1 <= c["seed"] < 2 ** 31)
            for c in nm4["sw"]:
                self.assertIn(c["graph"], {g["name"] for g in nm4["graphs"]})
            self.assertEqual(len(nm4["shuffle"][0]["R"]), n * n)

    def test_every_key_matlab_decodes_is_an_identifier_and_none_collide(self):
        # Run 49414132853: hyphenated matrix keys (fc-268-s1) were renamed by jsondecode, so every case was refused
        # with MATLAB:nonExistentField. Every object key of every kit file MATLAB jsondecodes, and every matrix name a
        # case uses as a field name, must be a valid identifier; files only Python reads are an explicit allow-list.
        def valid_name(k):  # what jsondecode makes of a key (matlab.lang.makeValidName, then namelengthmax)
            v = "".join(ch if ch.isascii() and (ch.isalnum() or ch == "_") else "_" for ch in k)
            return (v if v[:1].isascii() and v[:1].isalpha() else "x" + v)[:63]
        def pairs_hook(pairs):
            keys = [k for k, _ in pairs]
            self.assertEqual(len(keys), len(set(keys)), f"duplicate key in {path}")
            self.assertEqual(len({valid_name(k) for k in keys}), len(keys), f"keys collide after renaming in {path}")
            return dict(pairs)
        self.assertEqual(set(mi.PYTHON_ONLY), {"expect.json"})
        allowed = {p for p in self.a if p.rsplit("/", 1)[-1] in mi.PYTHON_ONLY}
        self.assertEqual(allowed, {f"n{n}/expect.json" for n in mi.ATLASES})
        checked, files = 0, 0
        for path, data in sorted(self.a.items()):
            if not path.endswith(".json"):
                continue
            obj = json.loads(data, object_pairs_hook=pairs_hook)
            if path in allowed:
                continue
            files += 1
            names = list(mi.object_keys(obj)) + mi.matrix_names(path.rsplit("/", 1)[-1], obj)
            for k in names:
                self.assertTrue(mi.is_matlab_name(k), f"{path}: {k!r}")
                self.assertEqual(valid_name(k), k)
            checked += len(names)
        self.assertEqual(files, 40)
        self.assertGreater(checked, 0)
        # Matrix names stay distinct after jsondecode's renaming across each atlas's whole kit as well.
        for n in mi.ATLASES:
            mats = {k for p, d in self.a.items() if p.startswith(f"n{n}/") and p.endswith("/matrices.json")
                    for k in json.loads(d)}
            self.assertEqual(len({valid_name(k) for k in mats}), len(mats))
        for good in ("a", "fc_268_s1", "x" * 63, "A9_"):
            self.assertTrue(mi.is_matlab_name(good), good)
        for bad in ("", "fc-268-s1", "_a", "9a", "x" * 64, "a b", "a.b", "\u00e9", None, 7):
            self.assertFalse(mi.is_matlab_name(bad), repr(bad))

    def test_a_non_identifier_matrix_name_is_refused_at_write_time(self):
        real = mi.atlas_kit
        def hyphenated(seed, profile, n):
            kit = real(seed, profile, n)
            kit["base"]["matrices.json"]["fc-bad"] = kit["base"]["matrices.json"][f"fc_{n}_s1"]
            return kit
        def bad_key(seed, profile, n):
            kit = real(seed, profile, n)
            kit["base"]["construct.json"][0]["neg-rule"] = "keep"
            return kit
        for patch, word, out in ((hyphenated, "fc-bad", "refused1"), (bad_key, "neg-rule", "refused2")):
            with mock.patch.object(mi, "atlas_kit", patch):
                with self.assertRaises(SystemExit) as cm:
                    mi.write_kit(SEED, "smoke", str(self.base / out))
            self.assertIn("not a MATLAB identifier", str(cm.exception))
            self.assertIn(word, str(cm.exception))

    # ------------------------------------------------------------------ CLI

    def test_seed_is_required_and_an_existing_folder_is_refused(self):
        proc = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--profile", "smoke", "--out",
                               str(self.base / "noseed")], capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse((self.base / "noseed").exists())
        proc = run_cli(self.base / "a")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("exists; refusing", proc.stderr)


class G2Profile(unittest.TestCase):
    """The G2 firstblind profile. The checks run on MINI, the g2 profile with fewer subjects and R = 2 (same switches),
    so they take seconds; the g2 profile's own sizes are checked as constants."""

    MINI = mi.Profile(subjects=2, standard_subjects=2, measure_subjects=(1, 2, 3, 4), light_measure_subjects=(),
                      null_subjects=(1, 2), randoms=2, iterations=5, sum3_cohorts=(2, 24), prefix="g2", swp="menu",
                      observed=True)

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        out = pathlib.Path(cls.tmp.name) / "mini"
        with mock.patch.dict(mi.PROFILES, {"g2mini": cls.MINI}):
            mi.write_kit(SEED, "g2mini", str(out))
        cls.a = tree(out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def load(self, n, path):
        return json.loads(self.a[f"n{n}/{path}"])

    def test_g2_profile_is_the_ruled_design(self):
        p = mi.PROFILES["g2"]
        self.assertEqual((p.prefix, p.subjects, p.standard_subjects), ("g2", 6, 18))   # 24 subjects per atlas
        self.assertEqual(p.measure_subjects, tuple(range(1, 25)))                      # every measure, every subject
        self.assertEqual((p.light_measure_subjects, p.null_subjects), ((), tuple(range(1, 7))))  # Q3 = A
        self.assertEqual((p.randoms, p.iterations), (mi.G2_RANDOMS, mi.G2_ITERATIONS))
        self.assertIn("chosen, not GraphVar's menu default", mi.G2_VALUES_NOTE)
        self.assertEqual(p.sum3_cohorts, (mi.G2_RANDOMS, 24))
        self.assertEqual((p.swp, p.observed), ("menu", True))
        self.assertIn("49430668312", mi.OBSERVED_IN)
        self.assertEqual(len(mi.STANDARD), len(mi.BINARY_GRAPHS) + len(mi.WEIGHTED_GRAPHS))
        # The smoke's switches are unchanged (its kit bytes are pinned by firstblind/g2-timing/MANIFEST.txt).
        s = mi.PROFILES["smoke"]
        self.assertEqual((s.prefix, s.standard_subjects, s.null_subjects, s.swp, s.observed, s.sum3_cohorts),
                         ("g2t", 0, (1,), "both", False, (24,)))
        # G2's seed is chosen at the freeze: nothing in this folder holds one.
        self.assertFalse(any(f.name.upper().startswith("SEED") for f in HERE.iterdir()))

    def test_constructions_cross_standard_and_refusal_inputs(self):
        for n in mi.ATLASES:
            con = self.load(n, "base/construct.json")
            mats = self.load(n, "base/matrices.json")
            per_cross = len(mi.THRESHOLDS) * len(mi.MODES) * len(mi.NEG_RULES) + 3   # + mask + 2 structural
            self.assertEqual(len(con), 2 * per_cross + 2 * len(mi.STANDARD) + 4)
            self.assertTrue(all(c["case"].startswith(f"g2-{n}-construct-") for c in con))
            std = [c for c in con if c["matrix"] in (f"fc_{n}_s3", f"fc_{n}_s4")]
            self.assertEqual(sorted((c["type"], c["value"], c["mode"]) for c in std),
                             sorted([tuple(s) for s in mi.STANDARD] * 2))
            self.assertTrue(all(c["neg_rule"] == "keep" and c["mask"] is None for c in std))
            self.assertIn(f"sc_{n}_s2", mats)
            self.assertNotIn(f"sc_{n}_s3", mats)          # standard subjects have no structural matrix
            for k in (3, 4):
                self.assertIn(f"pv_{n}_s{k}", mats)       # significance 0.05 needs it

    def test_every_subject_runs_every_measure_graph(self):
        for n in mi.ATLASES:
            con = {c["case"]: c for c in self.load(n, "base/construct.json")}
            seen = []
            for folder in ("mb", "mw", "mwd"):
                for rec in self.load(n, f"{folder}/measures.json"):
                    c = con[rec["graph"]["construct"]]
                    seen.append((c["matrix"], c["type"], c["value"], c["mode"]))
                    self.assertTrue(rec["case"].startswith(f"g2-{n}-measure-"))
            want = [(f"fc_{n}_s{k}", t, v, m) for k in range(1, 5) for t, v, m in mi.STANDARD]
            self.assertEqual(sorted(seen), sorted(want))

    def test_null_models_per_subject_with_swp_as_the_menu_pairs_it(self):
        R, it = self.MINI.randoms, self.MINI.iterations
        for n in mi.ATLASES:
            nm = self.load(n, "base/nm.json")
            self.assertEqual([g["name"] for g in nm["graphs"]],
                             [f"{p}_{n}_s{k}" for k in (1, 2) for p in ("g", "w", "sg")])
            calls = nm["calls"]
            self.assertNotIn("small_world_propensity", {c["fn"] for c in calls})
            per_subject = 2 * (3 * R + 1) + 3 * 2 * R
            self.assertEqual(len(calls), 2 * per_subject)
            sw = [c for c in calls if c["fn"] == "smallworldness"]
            self.assertEqual(sorted(c["graph"] for c in sw), sorted(f"{p}_{n}_s{k}" for k in (1, 2) for p in "gw"))
            self.assertTrue(all(c["args"] == [R, it] for c in sw))   # one call per graph: it builds R networks
            for fn in ("randmio_und", "randmio_und_connected", "randomizer_bin_und"):
                self.assertEqual(sum(c["fn"] == fn for c in calls), 2 * 2 * R)
            nm2 = self.load(n, "nm2/nm.json")
            self.assertEqual(sorted((c["graph"], tuple(c["args"])) for c in nm2["calls"]),
                             sorted([(f"g_{n}_s{k}", ("bin",)) for k in (1, 2)] + [(f"w_{n}_s{k}", ()) for k in (1, 2)]))
            self.assertEqual([g["name"] for g in nm2["graphs"]], [f"{p}_{n}_s{k}" for k in (1, 2) for p in "gw"])
            seeds = [c["seed"] for c in calls + nm2["calls"]]
            self.assertEqual(len(seeds), len(set(seeds)))
            nm4 = self.load(n, "base/nm4.json")
            self.assertEqual([c["c"] for c in nm4["sum3"]], [2, 24])
            self.assertEqual(len(nm4["sw"]), 4)
            self.assertTrue(all(c["nr"] == R and c["iter"] == it for c in nm4["sw"]))
            self.assertEqual(len(nm4["shuffle"]), 1)
            cm = self.load(n, "cm/p2c/cmeasures.json")
            self.assertEqual([(c["graph"]["matrix"], c["measures"]) for c in cm],
                             [(f"{p}_{n}_s{k}", [m]) for k in (1, 2) for p, m in (("g", "M76"), ("w", "M77"))])

    def test_expect_registers_the_observed_shapes_not_any(self):
        for n in mi.ATLASES:
            e = self.load(n, "expect.json")
            anys = [(f, k) for f, d in e.items() for k, v in d.items() if v == "ANY"]
            self.assertEqual(anys, [])
            con = {c["case"]: c for c in self.load(n, "base/construct.json")}
            refusal_inputs = {k: v for k, v in e["c/construct.jsonl"].items() if isinstance(v, dict)}
            self.assertEqual(len(refusal_inputs), 4)
            for case, v in refusal_inputs.items():
                self.assertEqual(v["observed_in"], mi.OBSERVED_IN)
                if con[case]["matrix"] in (f"fc_{n}_nan", f"fc_{n}_inf"):
                    self.assertEqual((v["expect"], v["identifier"]), ("REFUSED", mi.NON_FINITE))
                else:
                    self.assertEqual(v, {"expect": "RETURNED", "observed_in": mi.OBSERVED_IN})
            self.assertEqual(e["nm/nm.jsonl"]["nm-env"], {"expect": "RETURNED", "observed_in": mi.OBSERVED_IN})
            self.assertEqual(e["nm4/nm4.jsonl"]["nm4-env"], {"expect": "EMPTY", "observed_in": mi.OBSERVED_IN})
            shapes = e["nm2/nm2.jsonl"]["*"]
            self.assertEqual((shapes["expect"], shapes["observed_in"]), ("SHAPES", mi.OBSERVED_IN))
            self.assertEqual({k: (v["expect"], v["records"]) for k, v in shapes["kinds"].items()},
                             {"env": ("EMPTY", 1), "state": ("RETURNED", 1), "words": ("RETURNED", 1),
                              "craft": ("RETURNED", 644), "seeds": ("RETURNED", 700), "swp": ("RETURNED", 8)})
            self.assertEqual(len([k for k in e["nm2/nm2.jsonl"] if k != "*"]), 8)   # 4 calls x options a, b

    def test_ruled_refusals_on_every_subjects_signed_graph_and_nowhere_else(self):
        for n in mi.ATLASES:
            e = self.load(n, "expect.json")
            refused = [(f, k) for f, d in e.items() for k, v in d.items()
                       if isinstance(v, dict) and v["expect"] == "REFUSED" and "ruling" in v]
            self.assertTrue(all(f == "mwd/measures.jsonl" for f, _ in refused))
            self.assertEqual(len(refused), 4 * len(mi.NEGATIVE_WEIGHT_RULINGS))   # 4 subjects' unthresholded graphs
            for f, k in refused:
                self.assertEqual(e[f][k]["identifier"], mi.NEGATIVE_WEIGHTS)
                self.assertEqual(e[f][k]["ruling"], mi.NEGATIVE_WEIGHT_RULINGS[k.rsplit("/", 1)[1]])


if __name__ == "__main__":
    unittest.main()
