"""Tests of tools/gen_p207u.py.

usage: python3 -I -B tools/test_gen_p207u.py
"""
import json, os, random, re, struct, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_p207mf_static as S  # noqa: E402
import gen_p207u as G  # noqa: E402

FLOW = os.path.join(os.path.dirname(HERE), ".github", "workflows", "ref-p207u.yml")
degrees = lambda W, n: [sum(1 for j in range(n) if W[i + j * n]) for i in range(n)]


def reached(W, n):
    """the nodes that can be reached from the first one"""
    seen, todo = {0}, [0]
    while todo:
        i = todo.pop()
        for j in range(n):
            if W[i + j * n] and j not in seen:
                seen.add(j)
                todo.append(j)
    return seen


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
        d, other = G.digest(self.kit), os.path.join(self.tmp.name, "other")
        self.assertIn(self.pin, (d, "to be pinned"))
        G.write(self.seed, other)
        self.assertEqual(G.digest(other), d)
        G.write(self.seed + "x", other + "x")
        self.assertNotEqual(G.digest(other + "x"), d)

    def test_static(self):
        found = []
        n, b, _ = S.check_kit(self.kit, lambda *w: found.append(w))
        self.assertEqual((found, n, b), ([], len(G.TABLE), self.counts[1]))
        self.assertLessEqual(-(-self.counts[1] // G.GROUP), self.most)
        self.assertLessEqual(self.counts[2], G.LIMIT)

    def test_words(self):
        """the files hold what make() gives, in the order of the names, with the fields of the other kits"""
        L = []
        for b in sorted(x for x in os.listdir(self.kit) if x[0] == "b" and x[1:].isdigit()):
            with open(os.path.join(self.kit, b, "p207d_mfpt1.json")) as f:
                L += json.load(f)["graphs"]
        self.assertEqual([g["name"] for g in L], ["u%04d" % (k + 1) for k in range(len(G.TABLE))])
        for g, c in zip(L, G.cases(self.seed)):
            self.assertEqual((sorted(g), g["n"]), (["W", "n", "name"], c[4]))
            self.assertEqual("".join(g["W"]), struct.pack(">%dd" % g["n"] ** 2, *G.make(self.seed, c)).hex())

    def test_length(self):
        """length() is the bytes that a case takes in a file, with the comma before the next one"""
        for n in (1, 2, 7, 100):
            c = ("u0001", 1, "mfpt1", "regular", n, [1, 1], ())
            self.assertEqual(G.length(c), len(G.text(c, [0.0] * n * n)) + 1)

    def test_blocks(self):
        """every network once and in order, no file above the limit and no group above WORK; a file takes cases as long as the next one fits; large ones get more
        groups"""
        listed = lambda sizes: [("u%04d" % (k + 1), k + 1, "mfpt1", "regular", n, [1, 1], ()) for k, n in enumerate(sizes)]
        small, large = listed([100] * 220), listed([379] * 80 + [200] * 100 + [500] * 20)
        for C in (G.cases(self.seed), small, large, listed([379] * 60 + [51] * 100 + [500] * 10)):
            B = G.blocks(C)
            self.assertEqual([c for _, cs in B for c in cs], C)
            self.assertTrue(all(cs and 20 + sum(map(G.length, cs)) <= G.LIMIT for _, cs in B))
            work = [sum(c[4] ** 3 for _, cs in B[k:k + G.GROUP] for c in cs) for k in range(0, len(B), G.GROUP)]
            self.assertLessEqual(max(work), G.WORK)
        self.assertLessEqual(len({k // G.GROUP for k in range(len(G.blocks(G.cases(self.seed))))}), self.most)
        B = G.fill(small)
        for (_, cs), (_, after) in zip(B, B[1:]):
            self.assertGreater(20 + sum(map(G.length, cs)) + G.length(after[0]), G.LIMIT)
        self.assertGreater(len(G.blocks(large)), len(G.fill(large)))
        with self.assertRaises(ValueError):
            G.fill(listed([454] * 40 * G.MAX_BLOCKS))

    def test_order(self):
        """the networks stand once in TABLE, in the order of the number of nodes and then the number of the draw, and the cases follow that order"""
        self.assertEqual(G.TABLE, sorted(set(G.TABLE), key=lambda t: (t[0], t[2])))
        self.assertTrue(all(n >= 3 and 1 <= k <= n // 2 and number >= 1 for n, k, number in G.TABLE))
        C = G.cases(self.seed)
        self.assertEqual([(c[4], *c[5]) for c in C], [(n, k, number) for n, k, number in G.TABLE])
        self.assertEqual([c[:4] for c in C], [("u%04d" % (q + 1), q + 1, "mfpt1", "regular") for q in range(len(G.TABLE))])

    def test_text_seed(self):
        """the text that seeds a network, and nothing else seeds it"""
        self.assertEqual(G.text_seed("abc", 100, 10, 38), "p207u/abc/100/10/38")
        c = ("u0001", 1, "mfpt1", "regular", 50, [1, 7], ())
        again = ("zz", 9, "mfpt1", "regular", 50, [1, 7], ())
        self.assertEqual(G.make("abc", c), G.make("abc", again))
        self.assertEqual(G.make("abc", c), G.regular(random.Random("p207u/abc/50/1/7"), 50, 1))
        self.assertNotEqual(G.make("abc", c), G.make("abd", c))
        self.assertNotEqual(G.make("abc", c), G.make("abc", ("u0001", 1, "mfpt1", "regular", 50, [1, 8], ())))

    def test_kit_networks(self):
        """every network is undirected with every weight +1 or +0, no entry on the diagonal, the same number of neighbours at every node, and connected"""
        for c in G.cases(self.seed):
            n, k = c[4], c[5][0]
            W = G.make(self.seed, c)
            self.assertEqual(len(W), n * n)
            self.assertTrue(all(str(x) in ("1.0", "0.0") for x in W))
            self.assertTrue(all(W[i + j * n] == W[j + i * n] for i in range(n) for j in range(i)))
            self.assertFalse(any(W[i + i * n] for i in range(n)))
            deg = set(degrees(W, n))
            self.assertEqual(len(deg), 1, c[0])
            self.assertIn(deg.pop(), (2 * k, 2 * k - 1) if n % 2 == 0 else (2 * k,))
            self.assertEqual(len(reached(W, n)), n)

    def test_regular_by_hand(self):
        """with every distance drawn the network is complete; with one distance on 8 nodes it is a single ring of 8, whichever distance is drawn"""
        W = G.regular(random.Random("by hand"), 6, 3)
        self.assertEqual(W, [0.0 if i == j else 1.0 for j in range(6) for i in range(6)])
        for q in range(60):
            W = G.regular(random.Random("ring %d" % q), 8, 1)
            self.assertEqual((set(degrees(W, 8)), len(reached(W, 8))), ({2}, 8))
        W = G.regular(random.Random("odd"), 7, 2)
        self.assertEqual((set(degrees(W, 7)), len(reached(W, 7))), ({4}, 7))

    def test_refused(self):
        for seed in ("", "a/b"):
            with self.assertRaises(ValueError):
                G.write(seed, os.path.join(self.tmp.name, "none"))
        with self.assertRaises(FileExistsError):
            G.write(self.seed, self.kit)


if __name__ == "__main__":
    unittest.main()
