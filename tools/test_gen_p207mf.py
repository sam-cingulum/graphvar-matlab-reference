"""Tests of tools/gen_p207mf.py.

usage: python3 -I -B tools/test_gen_p207mf.py
P207MF_UPTO=<n> compares the runs with each other up to n nodes (default 60; 500 is everything and takes some minutes).
P207D_TOOLS=<folder> says where gen_p207d.py and gen_p207d_trial.py are (default: this folder).
"""
import hashlib, json, math, os, random, shutil, struct, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("P207D_TOOLS", HERE))
sys.path.insert(0, HERE)
import gen_p207mf as K  # noqa: E402

UPTO = int(os.environ.get("P207MF_UPTO", "60"))
SEEDS = {"m": ("20261223", "kitcheck"), "f": ("test-of-f",), "t": ("trial",)}


def dig(n, X):
    return hashlib.sha256(struct.pack(">q%dd" % len(X), n, *X)).hexdigest()


def tree(d):
    T = {}
    for a, _, fs in os.walk(d):
        for f in fs:
            with open(os.path.join(a, f), "rb") as g:
                T[os.path.relpath(os.path.join(a, f), d)] = g.read()
    return T


class Kit(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(dir=os.environ.get("P207MF_SCRATCH"))
        self.addCleanup(shutil.rmtree, self.d)

    def make(self, sub, draws=None, only=None):
        out = os.path.join(self.d, sub)
        K.write("t", "trial", draws or {}, out, only)
        return tree(out)

    def test_same_bytes(self):
        dr = os.path.join(self.d, "draws.json")
        with open(dr, "w") as f:
            f.write("{}")
        T = []
        for q in ("p", "q"):
            out = os.path.join(self.d, q)
            subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "gen_p207mf.py"), "t", "trial", dr, out], check=True, capture_output=True)
            T.append(tree(out))
        self.assertEqual(T[0], T[1])

    def test_format(self):
        T = self.make("a", {"t0003": 1})
        C = {c[0]: c for c in K.cases("t", "trial")}
        order = T["blocks.txt"].decode().split()
        self.assertEqual(sorted(order), sorted({p.split(os.sep)[0] for p in T if os.sep in p}))
        self.assertGreater(len(order), K.GROUP)
        seen, where = [], {}
        for b in order:
            (p,) = [p for p in T if p.startswith(b + os.sep)]
            sort = os.path.basename(p)[6:-5]
            D = json.loads(T[p])
            key, a = K.KEY[sort]
            self.assertEqual(list(D), [key])
            for x in D[key]:
                self.assertEqual(list(x), ["name", "n", a])
                c = C[x["name"]]
                self.assertEqual((sort, x["n"], len(x[a])), (c[2], c[4], c[4] ** 2))
                X = K.make("t", "trial", c, 1 if c[0] == "t0003" else 0)
                self.assertEqual(x[a], [struct.pack(">d", v).hex() for v in X])
                seen.append(x["name"])
                where[x["name"]] = b
        self.assertEqual(sorted(seen), sorted(C))
        keep = [line.split("\t") for line in T["keep.txt"].decode().splitlines()]
        self.assertEqual(sorted(keep), sorted([where[c[0]], c[0], o] for c in C.values() for o in c[6]))

    def test_attempt_changes_one_case(self):
        words = lambda T: {x["name"]: x for p, b in T.items() if p.endswith(".json") for v in json.loads(b).values() for x in v}
        name = next(c[0] for c in K.cases("t", "trial") if c[3] == "bell")
        a, b = words(self.make("a")), words(self.make("b", {name: 1}))
        self.assertEqual([k for k in a if a[k] != b[k]], [name])

    def test_names_only(self):
        words = lambda T: {x["name"]: x for p, b in T.items() if p.endswith(".json") for v in json.loads(b).values() for x in v}
        a = words(self.make("a"))
        self.assertEqual(words(self.make("b", None, {"t0002", "t0011"})), {k: a[k] for k in ("t0002", "t0011")})

    def test_refused(self):
        for draws, only in (({"t9999": 1}, None), ({"t0001": -1}, None), ({"t0001": 1.0}, None), ({}, {"m0001"}), ({}, set())):
            with self.assertRaises(ValueError):
                self.make("x", draws, only)
        with self.assertRaises(ValueError):
            K.cases("m", "a/b")


class Tables(unittest.TestCase):
    def test_every_kind_in_every_remainder(self):
        for run in "mf":
            for sort, kinds in (("inv1", K.SWEEP_MATS), ("mfpt1", K.SWEEP_GRAPHS)):
                S = [c for c in K.table(run)[:3 * 499] if c[0] == sort]
                for lo, hi in ((2, 250), (251, 500)):
                    got = {(c[2] % 32, c[1]) for c in S if lo <= c[2] <= hi}
                    with self.subTest(run=run, sort=sort, lo=lo):
                        self.assertEqual(len(got), 32 * len(kinds))

    def test_every_size(self):
        for run in "mf":
            S = K.table(run)[:3 * 499]
            for n in range(2, 501):
                self.assertEqual([c[0] for c in S if c[2] == n], ["inv1", "mfpt1", "mfpt1"])
        for n in range(2, 501):
            k = [{c[1] for c in K.table(run)[:3 * 499] if c[2] == n and c[0] == "mfpt1"} for run in "mf"]
            if n >= 3:
                self.assertFalse(k[0] & k[1], n)

    def test_more_cases(self):
        for run, seed in K.MORE:
            every = K.MORE.get((run, None), [])
            A = every + K.MORE.get((run, seed), []) if seed else every
            seed = seed or "any"
            n, C = len(K.table(run)), K.cases(run, seed)
            self.assertEqual([c[0] for c in C], ["%s%04d" % (run, k + 1) for k in range(n + len(A))])
            self.assertEqual(sorted(c[1:] for c in C[:n]), [(k + 1,) + c for k, c in enumerate(K.table(run))])
            self.assertEqual([c[1:] for c in C[n:]], [(n + k + 1, "inv1" if a[0] in K.MATS else "mfpt1", a[0], a[1], a[2:], ()) for k, a in enumerate(A)])
            for c in C[n:]:
                if c[4] <= UPTO:
                    self.assertEqual(len(K.make(run, seed, c, 0)), c[4] ** 2)
            self.assertEqual(len(K.cases(run, "other")), n + len(every))

    def test_regular(self):
        for n, k in ((3, 1), (7, 2), (8, 4), (12, 1), (30, 4), (31, 15)):
            for a in range(3):
                W = K.regular(random.Random("test/%d/%d/%d" % (n, k, a)), n, k)
                C = [W[j * n:(j + 1) * n] for j in range(n)]
                self.assertEqual(set(W), {0.0, 1.0})
                self.assertEqual(len({sum(c) for c in C}), 1)
                self.assertTrue(all(C[i][j] == C[j][i] and not C[i][i] for i in range(n) for j in range(n)))
                self.assertIn(sum(C[0]), (2 * k,) if n % 2 else (2 * k, 2 * k - 1))
                seen, st = {0}, [0]
                while st:
                    for v, x in enumerate(C[st.pop()]):
                        if x and v not in seen:
                            seen.add(v)
                            st.append(v)
                self.assertEqual(len(seen), n)

    def test_block_sizes(self):
        for run in "mf":
            for seed in ("20261223", "kitcheck", "0123456789abcdef", "other"):
                B = K.blocks(run, K.cases(run, seed))
                self.assertLessEqual(len(B), K.MAX_BLOCKS)
                self.assertLessEqual(max(20 + sum(map(K.length, cs)) for _, cs in B), K.LIMIT)

    def test_nothing_shared(self):
        import gen_p207d as O, gen_p207d_trial as P
        seen = {}
        for who, S in (("old", O.inv_cases() + O.mfpt_cases()), ("old trial", P.inv_cases() + P.mfpt_cases())):
            for g, nm, n, sd, f in S:
                if n <= UPTO:
                    seen[dig(n, f(random.Random(sd) if sd is not None else None))] = (who, nm)
        self.assertGreater(len(seen), 100)
        for run, seeds in SEEDS.items():
            for c in K.cases(run, seeds[0]):
                if c[4] <= UPTO:
                    d = dig(c[4], K.make(run, seeds[0], c, 0))
                    self.assertNotIn(d, seen, "%s and %s" % (c[:6], seen.get(d)))
                    seen[d] = (run, c[0])


class Pieces(unittest.TestCase):
    r = staticmethod(lambda s: random.Random("pieces/%s" % s))

    def test_core(self):
        for n, c in ((51, 51), (60, 34), (100, 98)):
            W = K.core(self.r(n), n, c, 0.3)
            self.assertFalse(any(W[c * n:]))                                    # no edge into the last n - c nodes
            self.assertTrue(all(any(W[i::n]) for i in range(n)))
            self.assertTrue(all(W[i + ((i + 1) % c) * n] for i in range(c)))
        W = K.core(self.r("s"), 20, 15, 0.3, True)
        self.assertEqual([j for j in range(20) if W[14 + j * 20]], [14])

    def test_near(self):
        for n in (4, 45, 100):
            A = K.near(self.r(n), n)
            self.assertNotEqual(A[0::n], A[1::n])
            self.assertTrue(all(abs(y - x) <= 2e-15 * abs(x) for x, y in zip(A[0::n], A[1::n])))

    def test_ring_plus(self):
        for n in (3, 40):
            W = K.ring_plus(self.r(n), n)
            self.assertEqual(sorted(sum(map(bool, W[i::n])) for i in range(n)), [1] * (n - 1) + [2])

    def test_scales(self):
        A = K.cycle(self.r("c"), 12)
        self.assertEqual(sum(map(bool, A)), 12)
        self.assertTrue(max(A) > 1e298 and min(x for x in A if x) < 1e-299)
        self.assertEqual(K.ten(-20), float("1e-20"))
        W = K.small(self.r("t"), 10, -1030)
        self.assertTrue(0 < max(W) <= math.ldexp(1.0, -1030))

    def test_signed_zero(self):
        W = K.signed_zero(self.r("z"), 40)
        z = [math.copysign(1.0, x) for x in W if x == 0]
        self.assertTrue(0.4 < z.count(-1.0) / len(z) < 0.6)
        self.assertTrue(any(x < 0 for x in W))

    def test_stripped(self):
        for n in (2, 9, 100):
            W = K.stripped(self.r(n), n)
            self.assertTrue(1 <= sum(not any(W[i::n]) for i in range(n)) <= max(1, n // 10))

    def test_listed(self):
        self.assertEqual(K.listed(None, 2, "1 2 -0.0, 2 1 3")[1:3], [3.0, 0.0])
        self.assertEqual(K.listed(None, 2, ""), [0.0] * 4)


if __name__ == "__main__":
    unittest.main()
