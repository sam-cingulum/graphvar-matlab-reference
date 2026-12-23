"""Tests of tools/gen_p207n.py.

usage: python3 -I -B tools/test_gen_p207n.py
"""
import json, math, os, re, struct, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_p207mf_static as S  # noqa: E402
import gen_p207mf as K  # noqa: E402
import gen_p207n as G  # noqa: E402

FLOW = os.path.join(os.path.dirname(HERE), ".github", "workflows", "ref-p207n.yml")
minus = lambda x: math.copysign(1.0, x) < 0


class Kit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(FLOW) as f:
            text = f.read()
        cls.seed, cls.pin = (re.search(r'(?m)^  P207_%s: "([^"\n]*)"$' % k, text)[1] for k in ("SEED", "KIT"))
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.kit = os.path.join(cls.tmp.name, "kit")
        cls.counts = G.write(cls.seed, cls.kit)

    def test_pinned(self):
        """the digest in the workflow is that of the kit; two kits of one seed have the same bytes, of two seeds not"""
        d, other = K.digest(self.kit), os.path.join(self.tmp.name, "other")
        self.assertIn(self.pin, (d, "to be pinned"))
        G.write(self.seed, other)
        self.assertEqual(K.digest(other), d)
        G.write(self.seed + "x", other + "x")
        self.assertNotEqual(K.digest(other + "x"), d)

    def test_static(self):
        found = []
        n, b, _ = S.check_kit(self.kit, lambda *w: found.append(w))
        self.assertEqual((found, n, b), ([], len(G.TABLE), self.counts[1]))
        self.assertLessEqual(self.counts[1], 4 * K.GROUP)
        self.assertLessEqual(self.counts[2], K.LIMIT)

    def test_words(self):
        """the files hold what make() gives, in the order of the names, with the fields of the other kits"""
        L = []
        for b in sorted(x for x in os.listdir(self.kit) if x[0] == "b" and x[1:].isdigit()):
            with open(os.path.join(self.kit, b, "p207d_mfpt1.json")) as f:
                L += json.load(f)["graphs"]
        self.assertEqual([g["name"] for g in L], ["n%04d" % (k + 1) for k in range(len(G.TABLE))])
        for g, c in zip(L, G.cases()):
            self.assertEqual((sorted(g), g["n"]), (["W", "n", "name"], c[4]))
            self.assertEqual("".join(g["W"]), struct.pack(">%dd" % g["n"] ** 2, *G.make(self.seed, c)).hex())

    def test_entries(self):
        """every listed entry stands at its place, and there is no other -0"""
        for c in G.cases():
            if c[3] in ("ringed", "tailed"):
                n, put, W = c[4], {(i, j): x for i, j, x in c[5][-1]}, G.make(self.seed, c)
                self.assertTrue(all(1 <= i <= n and 1 <= j <= n and (i != j or x == 0) for (i, j), x in put.items()))
                for (i, j), x in put.items():
                    self.assertEqual(struct.pack(">d", W[i - 1 + (j - 1) * n]), struct.pack(">d", x))
                self.assertEqual({(q % n + 1, q // n + 1) for q, x in enumerate(W) if x == 0 and minus(x)}, {k for k, x in put.items() if x == 0 and minus(x)})

    def test_ringed(self):
        W, n = G.ringed(K.random.Random(1), 40, 0.15, (3, 7), ((5, 9, -0.25),)), 40
        self.assertEqual(W[4 + 8 * n], -0.25)
        self.assertTrue(all(W[i + (i + 1) % n * n] for i in range(n)) and not any(W[::n + 1]))
        self.assertEqual({i + 1 for i in range(n) for x in W[i::n] if x < 0}, {3, 5, 7})
        self.assertTrue(all(0.1 <= abs(x) <= 1 for x in W if x))

    def test_other_kinds(self):
        r = lambda: K.random.Random(2)
        a, b, n = G.turned(r(), 12, 2, 0.3), K.core(r(), 12, 2, 0.3), 12
        self.assertTrue(all(a[i + j * n] == b[n - 1 - i + (n - 1 - j) * n] for i in range(n) for j in range(n)))
        W = G.tailed(None, 9, ((1, 2, 0.5),), ((1, 6, 2.0),))
        self.assertEqual((W[0 + 5 * 9], W[5 + 6 * 9], sum(map(bool, W))), (2.0, 0.5, 6))

    def test_refused(self):
        for seed in ("", "a/b"):
            with self.assertRaises(ValueError):
                G.write(seed, os.path.join(self.tmp.name, "none"))
        with self.assertRaises(FileExistsError):
            G.write(self.seed, self.kit)


if __name__ == "__main__":
    unittest.main()
