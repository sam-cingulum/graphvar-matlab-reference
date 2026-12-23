"""Tests of tools/gen_p207t.py.

usage: python3 -I -B tools/test_gen_p207t.py
"""
import json, math, os, re, struct, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_p207mf_static as S  # noqa: E402
import gen_p207mf as K  # noqa: E402
import gen_p207t as G  # noqa: E402

FLOW = os.path.join(os.path.dirname(HERE), ".github", "workflows", "ref-p207t.yml")
zeros = lambda W: [q for q, x in enumerate(W) if str(x) == "-0.0"]


class Kit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(FLOW) as f:
            text = f.read()
        cls.seed, cls.pin, most = (re.search(r'(?m)^  P207_%s: "([^"\n]*)"$' % k, text)[1] for k in ("SEED", "KIT", "MOST"))
        cls.most = int(most)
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
        self.assertLessEqual(-(-self.counts[1] // K.GROUP), self.most)
        self.assertLessEqual(self.counts[2], K.LIMIT)

    def test_words(self):
        """the files hold what make() gives, in the order of the names, with the fields of the other kits"""
        L = []
        for b in sorted(x for x in os.listdir(self.kit) if x[0] == "b" and x[1:].isdigit()):
            with open(os.path.join(self.kit, b, "p207d_mfpt1.json")) as f:
                L += json.load(f)["graphs"]
        self.assertEqual([g["name"] for g in L], ["t%04d" % (k + 1) for k in range(len(G.TABLE))])
        for g, c in zip(L, G.cases(self.seed)):
            self.assertEqual((sorted(g), g["n"]), (["W", "n", "name"], c[4]))
            self.assertEqual("".join(g["W"]), struct.pack(">%dd" % g["n"] ** 2, *G.make(self.seed, c)).hex())

    def test_blocks(self):
        """every graph once and in order, no file above the limit and no group above WORK; small graphs are packed as in tools/gen_p207mf.py, and large ones get
        more groups"""
        listed = lambda sizes: [("t%04d" % (k + 1), k + 1, "mfpt1", "listed", n, [], ()) for k, n in enumerate(sizes)]
        small, large = listed([100] * 220), listed([379] * 80 + [200] * 100 + [500] * 20)
        self.assertEqual(G.blocks(small), K.blocks("m", small))
        for C in (G.cases(self.seed), small, large, listed([379] * 60 + [51] * 100 + [500] * 10)):
            B = G.blocks(C)
            self.assertEqual([c for _, cs in B for c in cs], C)
            self.assertTrue(all(cs and 20 + sum(map(K.length, cs)) <= K.LIMIT for _, cs in B))
            work = [sum(c[4] ** 3 for _, cs in B[k:k + K.GROUP] for c in cs) for k in range(0, len(B), K.GROUP)]
            self.assertLessEqual(max(work), G.WORK)
            self.assertLessEqual(len(work), self.most)
        self.assertGreater(len(G.blocks(large)), len(K.blocks("m", large)))

    def test_order(self):
        """the listed graphs, then 60 drawn ones, then 40 built ones, then 40 large ones; at most 220"""
        C = [c[3] for c in G.cases(self.seed)]
        self.assertEqual(C, ["listed"] * (len(C) - 140) + ["drawn"] * 60 + ["built"] * 40 + ["large"] * 40)
        self.assertLessEqual(len(C), 220)

    def test_built(self):
        """the sizes come from 66 to 260 for built and from 129 to 379 for large, and change with the seed; every weight is finite and no node has weights that sum
        to 0; a graph depends on the seed and its name only"""
        for kind, least, most in (("built", 66, 260), ("large", 129, 379)):
            sizes = {}
            for seed in ("trial", "trial 2", "trial 3"):
                C = [c for c in G.cases(seed) if c[3] == kind]
                sizes[seed] = tuple(c[4] for c in C)
                self.assertTrue(all(least <= n <= most for n in sizes[seed]))
                self.assertGreater(len(set(sizes[seed])), 20)
                for c in C[:5]:
                    W, n = G.make(seed, c), c[4]
                    self.assertEqual((len(W), all(map(math.isfinite, W)), all(math.fsum(W[i::n]) for i in range(n))), (n * n, True, True))
                    self.assertEqual(struct.pack(">%dd" % (n * n), *G.make(seed, c)), struct.pack(">%dd" % (n * n), *W))
            self.assertEqual(len(set(sizes.values())), 3)
            self.assertEqual(G.SPAN[kind], tuple(range(least, most + 1)))

    def places(self, seed, c):
        """the number of nodes in the chain and in the ring, and the order of the nodes: the first draws of drawn(), made again here"""
        r, L = G.start(seed, c[0])[0], list(range(c[4]))
        m = r.randint(1, 12) if c[5][4] else 0
        a = r.randint(c[5][0], 33 if c[5][0] == 13 else 12 if c[5][0] == 2 else c[4] - 1 - m)
        r.shuffle(L)
        return m, a, L

    def test_drawn(self):
        """the sizes, the edges, the signs and the entries -0 of the drawn graphs are what the table and the text of drawn() say"""
        C = [c for c in G.cases(self.seed) if c[3] == "drawn"]
        self.assertEqual(len(C), 60)
        self.assertEqual(tuple(c[4] for c in C[:len(G.SIZES)]), G.SIZES)
        self.assertLessEqual({c[4] for c in C}, set(G.SIZES))
        for k, c in enumerate(C):
            n, W, most = c[4], G.make(self.seed, c), c[5][1]
            into = {q // n for q, x in enumerate(W) if x}
            out = [[j for j in range(n) if W[i + j * n]] for i in range(n)]
            m, a, L = self.places(self.seed, c)
            self.assertEqual((into, [i for i in range(n) if W[i + i * n]]), (set(L[:a + m]), L[a:a + 1] if m else []))
            self.assertTrue(c[5][0] <= a <= most and a + m < n + (m == 0) and all(0.1 <= abs(x) <= 1 for x in W if x))
            self.assertEqual([out[i] for i in L[a:a + m]], [[L[max(a, x - 1)]] for x in range(a, a + m)])
            self.assertEqual(sum(j in L[a:a + m] for i in L[:a] for j in out[i]), m > 0)
            self.assertEqual(G.ends(W, n), (n - a - m, m))
            self.assertTrue(all(out[i] if i in into else 1 <= len(out[i]) <= 2 for i in range(n)))
            seen = todo = {L[0]}
            while todo:
                todo = {j for i in todo for j in out[i]} - seen
                seen = seen | todo
            self.assertEqual(seen, into)
            sums = [math.fsum(W[i::n]) for i in range(n)]
            self.assertTrue(all(sums))
            self.assertIn(sum(s < 0 for s in sums), {(n * p + 50) // 100 for p in G.SHARES})
            self.assertTrue(1 <= len(zeros(W)) <= 4 if k % 4 == 3 else not zeros(W))

    def test_parts(self):
        """30 graphs with 2 to 12 nodes in the middle, 24 with 34 to n - 1 and 6 with 13 to 33; 12 of these 30 have a chain of 1 to 12 nodes; which 6 and which 12
        depends on the seed"""
        six, twelve, many = set(), set(), []
        for seed in ("trial", "trial 2", "trial 3"):
            C = [c for c in G.cases(seed) if c[3] == "drawn"]
            L = [(c[5][0], c[5][1] if c[5][0] < 34 else c[5][1] - c[4], c[5][2]) for c in C]
            self.assertEqual([L.count(x) for x in ((2, 12, 0.4), (34, -1, 0.1), (13, 33, 0.1))], [30, 24, 6])
            six.add(tuple(k for k, x in enumerate(L) if x[0] == 13))
            self.assertEqual(sorted(c[5][4] for c in C if c[5][0] > 2), [0] * 18 + [12] * 12)
            self.assertFalse(any(c[5][4] for c in C if c[5][0] == 2))
            twelve.add(tuple(k for k, c in enumerate(C) if c[5][4]))
            for c in C:
                W, n, (m, a, L) = G.make(seed, c), c[4], self.places(seed, c)
                self.assertEqual({j for j in range(n) if any(W[j * n:j * n + n])}, set(L[:a + m]))
                self.assertEqual(G.ends(W, n), (n - a - m, m))
                if c[5][4]:
                    many.append(m)
        self.assertEqual((len(six), len(twelve), len(many)), (3, 3, 36))
        self.assertTrue(1 <= min(many) and max(many) <= 12 and len(set(many)) > 6)

    def test_ends(self):
        """by hand: 1 -> 2 -> 3 -> 2 is a ring of 2 and 3 with 1 before it; with 3 -> 4 and 4 -> 4 there is one after it too"""
        W = [0.0] * 16
        for i, j in ((1, 2), (2, 3), (3, 2), (3, 4), (4, 4)):
            W[i - 1 + (j - 1) * 4] = 1.0
        self.assertEqual(G.ends(W, 4), (1, 1))
        W[15] = W[0] = -0.0
        self.assertEqual(G.ends(W, 4), (1, 1))
        W[3] = 1.0
        self.assertEqual(G.ends(W, 4), (0, 0))

    def test_refused(self):
        for seed in ("", "a/b"):
            with self.assertRaises(ValueError):
                G.write(seed, os.path.join(self.tmp.name, "none"))
        with self.assertRaises(FileExistsError):
            G.write(self.seed, self.kit)


if __name__ == "__main__":
    unittest.main()
