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
            self.assertEqual([c[1:] for c in C[n:]], [(n + k + 1, "inv1" if a[0] in K.MATS else "mfpt1", a[0], a[1], a[2:], ("probe_gehrd_A",) if a[0] in K.KEPT else ()) for k, a in enumerate(A)])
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


STAND_INS = ["ftest"] + ["ftest%d" % k for k in range(2, 16)]
OLD_CASES, NEW_LINES = 1653, 36
OLD_TABLE = {"ftest": "d6837a21ff1166661c969f7f0ecac92435b90a18220c5cca01ca96d70f12c67a", "ftest2": "b96e7f4afd1b3792450e49130f174899854d6f5add5b3ead4c9d2d1ebf28e300",
             "ftest15": "19b1529f21c26b14e54c9b9182b8bc8a9acbca617d9189a8ba287b423d027d95"}      # sha256 of repr(K.cases("f", seed)[:1653])


class Lines(unittest.TestCase):
    """the 36 lines after f1653"""
    def test_names_and_order(self):
        C = K.cases("f", "ftest")
        self.assertEqual(len(C), OLD_CASES + NEW_LINES)
        self.assertEqual([c[0] for c in C[OLD_CASES:]], ["f%04d" % k for k in range(OLD_CASES + 1, OLD_CASES + NEW_LINES + 1)])
        self.assertEqual(sorted(c[3] for c in C[OLD_CASES:]), ["built"] * 12 + ["chained"] * 12 + ["large"] * 12)
        for s in STAND_INS[1:] + ["other"]:
            self.assertEqual([c[1:] for c in K.cases("f", s)[OLD_CASES:]], [c[1:] for c in C[OLD_CASES:]])
            self.assertEqual(sorted(c[1:] for c in K.cases("f", s)[:OLD_CASES]), sorted(c[1:] for c in C[:OLD_CASES]))

    def test_old_cases_are_the_same(self):
        got = {s: hashlib.sha256(repr(K.cases("f", s)[:OLD_CASES]).encode()).hexdigest() for s in ("ftest", "ftest2", "ftest15")}
        self.assertEqual(got, OLD_TABLE)

    def test_limits(self):
        for s in STAND_INS + ["other"]:
            B = K.blocks("f", K.cases("f", s))
            self.assertLessEqual(len(B), 88)
            self.assertLessEqual(-(-len(B) // K.GROUP), 22)
            self.assertLessEqual(max(20 + sum(map(K.length, cs)) for _, cs in B), 33_000_000)

    def test_kept(self):
        for c in K.cases("f", "ftest")[OLD_CASES:]:
            self.assertEqual(c[6], ("probe_gehrd_A",) if c[3] == "chained" else (), c[0])
        self.assertTrue(all(c[6] in ((), ("Z",), ("probe_gehrd_A",)) for c in K.cases("f", "ftest")))
        self.assertEqual([c[0] for c in K.cases("f", "ftest")[:OLD_CASES] if c[3] in K.KEPT], [])

    def test_sample_is_random_sample(self):
        for k in range(600):
            r0 = random.Random("sample/%d" % k)
            n, m = r0.choice((3, 10, 21, 22, 64, 85, 86, 100, 300)), r0.randint(0, 12)
            m = min(m, n)
            pop = range(5, 5 + n) if k % 2 else list(range(5, 5 + n))
            self.assertEqual(K.sample(random.Random(k), pop, m), random.Random(k).sample(pop, m), (n, m))

    def test_pick_is_choice(self):
        for k in range(300):
            s = tuple(range(1 + k % 9))
            self.assertEqual(K.pick(random.Random(k), s), random.Random(k).choice(s))

    def test_chained_shape(self):
        for n, h, d in ((44, 35, 0), (51, 36, 3), (100, 60, 12), (200, 100, 0)):
            for a in range(4):
                W = K.chained(random.Random("chained/%d/%d" % (n, a)), n, h, d)
                at = lambda i, j: W[i + j * n]
                weak = {at(d + q, d + i) for q in range(h) for i in range(q + 2, h)}
                self.assertEqual(len(weak), 1)
                e = weak.pop()
                self.assertIn(e, [math.ldexp(1.0, -x) for x in (12, 13, 14, 16)])
                self.assertTrue(all(at(d + q, d + (q + 1) % h) == 1.0 for q in range(h)))
                want = {(q, (q + 1) % h) for q in range(h)} | {(q, i) for q in range(h) for i in range(q + 2, h)}
                self.assertEqual({(i - d, j - d) for i in range(d, d + h) for j in range(d, d + h) if at(i, j)}, want)
                self.assertEqual([at(i, i - 1) for i in range(1, d)], [1.0] * (d - 1))
                if d:
                    self.assertEqual(at(0, 0), 1.0)
                    self.assertIn(at(d + h - 1, d - 1), (1.0, 0.5, 0.25, 0.125))
                chain = [i for i in range(d + h, n)]
                self.assertEqual([sum(map(bool, W[i::n])) for i in chain], [1] * len(chain))
                self.assertTrue(all(at(i, j) == -1.0 for i in chain for j in range(n) if at(i, j)))
                self.assertTrue(all(sum(W[i::n]) != 0 for i in range(n)))

    def test_rows_do_not_sum_to_zero(self):
        for name, f, lo, hi, more in (("built", K.built, 66, 260, (24, 37)), ("large", K.large, 129, 379, (86, 115, 127))):      # more: a sum is 0 before the last step
            for k in (*range(12), *more):
                n = random.Random("n/%s/%d" % (name, k)).randint(lo, min(hi, 200))
                W = f(random.Random("rows/%s/%d" % (name, k)), n)
                self.assertEqual(len(W), n * n)
                self.assertTrue(all(sum(W[i::n]) != 0 for i in range(n)))
                self.assertTrue(any(W[i + j * n] for j in range(n) for i in range(j)) and any(W[i + j * n] for j in range(n) for i in range(j + 1, n)))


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
