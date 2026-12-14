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
51de78b32ef3a1c890d2d561b32e55fde765b3e0be1359d5810fea9e2c8886c7  n268/cmeasures.json
abeb88a5891901d8fac69895f9dc4098796820bcaa3d432e3d5b41dad6c2ac45  n268/construct.json
7f35fd7aa6a42af3081efbbc308ad20c770ef355e24325428bf15eac5e935b87  n268/matrices.json
62de04d5071c6d52ded34883ffa7828e8d3d3e077695d58789591a9530d46db2  n268/measures.json
5e57247b0ae8c70e87f619fdf57cf7f3992d6e20e6ddb0b349a3bd98f40315bb  n268/nm.json
7d4b50181707769db2384659b13c7611e8b9a4f39ff3a1dfec839f22e554d30a  n268/nm4.json
35738d03e427a023a7534c4cbfa65c814e1b23728bc4dea9f7d4e5df298d406c  n379/cmeasures.json
0c2e55db5bb72585692b9ff5f0504ac7f60bf6efa0d04c1cf5202d657db3e9ea  n379/construct.json
59f570b3028bb68c6eb9cddc1d2fed5f633324de9ad2f69eaa46c0564a738a13  n379/matrices.json
ee8ec89b479e85e1dbc57408736d9bdcc305c49e59b86cd4a5161fd858633b6d  n379/measures.json
af2b9d2e54101df371a9f63643a4a900d6563134f240d258866e830b2a1cea9c  n379/nm.json
b99370805264bb2316243e4122b68c32bf3c9aab0355eab9b0a391b09c2b47a8  n379/nm4.json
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

    def load(self, n, name):
        return json.loads(self.a[f"n{n}/{name}"])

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
        self.assertEqual(len(manifest), 12)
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
        for path, data in self.a.items():
            if path.endswith(".json"):
                walk(json.loads(data))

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
        self.assertNotEqual(tree(out)["n268/matrices.json"], self.a["n268/matrices.json"])

    # ------------------------------------------------------------------ content

    def test_connectomes(self):
        for n in mi.ATLASES:
            mx = self.load(n, "matrices.json")
            W = [f64(h) for h in mx[f"fc-{n}-s1"]["hex"]]
            self.assertEqual(mx[f"fc-{n}-s1"]["size"], [n, n])
            self.assertTrue(all(W[i + i * n] == 1.0 for i in range(n)))
            off = [(i, j) for j in range(n) for i in range(j + 1, n)]
            self.assertTrue(all(mx[f"fc-{n}-s1"]["hex"][i + j * n] == mx[f"fc-{n}-s1"]["hex"][j + i * n] for i, j in off))
            self.assertTrue(all(-1.0 <= W[i + j * n] <= 1.0 for i, j in off))
            self.assertTrue(any(W[i + j * n] < 0 for i, j in off), "no negative correlations")
            hexes = [mx[f"fc-{n}-s1"]["hex"][i + j * n] for i, j in off]
            self.assertEqual(hexes.count("8000000000000000"), 3)                         # -0.0 pairs
            self.assertGreaterEqual(hexes.count("0000000000000000"), 3)                  # +0.0 pairs
            mags = {}
            for i, j in off:
                mags.setdefault(abs(W[i + j * n]), set()).add(math.copysign(1.0, W[i + j * n]))
            ties = [m for m, signs in mags.items() if m > 0 and signs == {1.0, -1.0}]
            self.assertGreaterEqual(len(ties), len(mi.TIE_DENSITIES), "planted signed ties missing")
            P = [f64(h) for h in mx[f"pv-{n}-s1"]["hex"]]
            self.assertTrue(all(P[i + i * n] == 0.0 for i in range(n)))
            self.assertGreaterEqual(sum(1 for i, j in off if P[i + j * n] == 0.05), 1)
            self.assertGreaterEqual(sum(1 for i, j in off if P[i + j * n] == 0.01), 1)
            C = [f64(h) for h in mx[f"sc-{n}-s1"]["hex"]]
            for v in C:
                k = v * 64.0
                self.assertTrue(v >= 0.0 and k == int(k) and k <= 1023)
            self.assertTrue(math.isnan(f64(mx[f"fc-{n}-nan"]["hex"][1])))
            self.assertTrue(math.isinf(f64(mx[f"fc-{n}-inf"]["hex"][1])))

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
            ids = {c["case"] for c in cons}
            for m in self.load(n, "measures.json"):
                self.assertIn(m["graph"]["construct"], ids)
                self.assertIn(m["measures"], (mi.BINARY_MEASURES, mi.WEIGHTED_MEASURES))
            for m in self.load(n, "cmeasures.json"):
                self.assertIn(m["graph"]["matrix"], mx)
            nm, nm4 = self.load(n, "nm.json"), self.load(n, "nm4.json")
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

    # ------------------------------------------------------------------ CLI

    def test_seed_is_required_and_an_existing_folder_is_refused(self):
        proc = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--profile", "smoke", "--out",
                               str(self.base / "noseed")], capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse((self.base / "noseed").exists())
        proc = run_cli(self.base / "a")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("exists; refusing", proc.stderr)


if __name__ == "__main__":
    unittest.main()
