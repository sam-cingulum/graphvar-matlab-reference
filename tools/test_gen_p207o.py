"""Tests of tools/gen_p207o.py.

usage: python3 -I -B tools/test_gen_p207o.py
"""
import json, os, re, struct, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_p207mf_static as S  # noqa: E402
import gen_p207mf as K  # noqa: E402
import gen_p207o as G  # noqa: E402

FLOW = os.path.join(os.path.dirname(HERE), ".github", "workflows", "ref-p207o.yml")
zeros = lambda W: [q for q, x in enumerate(W) if str(x) == "-0.0"]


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
        self.assertLessEqual(self.counts[1], K.GROUP)
        self.assertLessEqual(self.counts[2], K.LIMIT)

    def test_words(self):
        """the files hold what make() gives, in the order of the names, with the fields of the other kits"""
        L = []
        for b in sorted(x for x in os.listdir(self.kit) if x[0] == "b" and x[1:].isdigit()):
            with open(os.path.join(self.kit, b, "p207d_mfpt1.json")) as f:
                L += json.load(f)["graphs"]
        self.assertEqual([g["name"] for g in L], ["o%04d" % (k + 1) for k in range(len(G.TABLE))])
        for g, c in zip(L, G.cases(self.seed)):
            self.assertEqual((sorted(g), g["n"]), (["W", "n", "name"], c[4]))
            self.assertEqual("".join(g["W"]), struct.pack(">%dd" % g["n"] ** 2, *G.make(self.seed, c)).hex())

    def test_written(self):
        W = G.written(None, 5, "1 2 64 5 -32, 4 1 1", "2:11 5:2")
        self.assertEqual([(q % 5 + 1, q // 5 + 1, x) for q, x in enumerate(W) if x], [(4, 1, 0.015625), (1, 2, 1.0), (1, 5, -0.5)])
        self.assertEqual([(q % 5 + 1, q // 5 + 1) for q in zeros(W)], [(2, 1), (5, 2), (2, 5)])

    def test_drawn(self):
        """the sizes, the edges and the entries -0 of the drawn graphs are what the text of drawn() says"""
        C = [c for c in G.cases(self.seed) if c[3] == "drawn"]
        self.assertEqual(tuple(c[4] for c in C[:len(G.SIZES)]), G.SIZES)
        self.assertLessEqual({c[4] for c in C}, set(G.SIZES))
        for k, c in enumerate(C):
            n, W = c[4], G.make(self.seed, c)
            into = {q // n for q, x in enumerate(W) if x}
            out = [[j for j in range(n) if W[i + j * n]] for i in range(n)]
            self.assertTrue(2 <= len(into) <= 12 and all(0.1 <= abs(x) <= 1 for x in W if x) and not any(W[::n + 1]))
            self.assertTrue(all(out[i] if i in into else 1 <= len(out[i]) <= 2 for i in range(n)))
            seen = todo = {min(into)}
            while todo:
                todo = {j for i in todo for j in out[i]} - seen
                seen = seen | todo
            self.assertEqual(seen, into)
            self.assertTrue(not zeros(W) if k % 4 == 3 else 1 <= len(zeros(W)) <= 4)

    def test_refused(self):
        for seed in ("", "a/b"):
            with self.assertRaises(ValueError):
                G.write(seed, os.path.join(self.tmp.name, "none"))
        with self.assertRaises(FileExistsError):
            G.write(self.seed, self.kit)


if __name__ == "__main__":
    unittest.main()
