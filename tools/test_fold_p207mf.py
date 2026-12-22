"""Tests of tools/fold_p207mf.py with made-up records.

usage: python3 -I -B tools/test_fold_p207mf.py
"""
import contextlib, hashlib, io, json, os, shutil, struct, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fold_p207mf as F  # noqa: E402

be = lambda X: struct.pack(">%dd" % len(X), *X)


class Fold(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(dir=os.environ.get("P207MF_SCRATCH"))
        self.addCleanup(shutil.rmtree, self.d)
        self.i, self.o = os.path.join(self.d, "in"), os.path.join(self.d, "out")
        os.makedirs(self.i)
        self.keep, self.blocks = [], []

    def block(self, b, cases, lines=None):
        """cases: {name: {output: (size, words as bytes, bytes really written)}}"""
        self.blocks.append(b)
        os.makedirs(os.path.join(self.i, b))
        os.makedirs(os.path.join(self.o, b, "blobs"))
        with open(os.path.join(self.i, b, "p207d_inv1.json"), "w") as f:
            json.dump({"mats": [{"name": c, "n": 1, "A": []} for c in cases]}, f, separators=(",", ":"))
        L = []
        for c, outs in cases.items():
            r = {"case": c, "part": "inv1", "n": 1, "outputs": {}, "texts": {"call": {"out": "[\bWarning: caf\u00e9]\b \n", "warn_id": "", "err": None}}}
            for k, (size, w) in outs.items():
                want = 1
                for s in size:
                    want *= s
                if want > 4096:
                    with open(os.path.join(self.o, b, "blobs", "%s__%s.bin" % (c, k)), "wb") as f:
                        f.write(w)
                    r["outputs"][k] = {"size": size, "blob": "%s__%s.bin" % (c, k)}
                else:
                    r["outputs"][k] = {"size": size, "hex": [w[q:q + 8].hex() for q in range(0, len(w), 8)]}
            L.append(json.dumps(r, ensure_ascii=False))
        with open(os.path.join(self.o, b, "p207d_inv1.jsonl"), "w") as f:
            f.write("".join(x + "\n" for x in L) if lines is None else lines(L))

    def run_fold(self, group=1, everything=False):
        for f, L in (("blocks.txt", self.blocks), ("keep.txt", self.keep)):
            with open(os.path.join(self.i, f), "w") as g:
                g.write("".join(x + "\n" for x in L))
        with contextlib.redirect_stdout(io.StringIO()):
            return F.fold(self.i, self.o, group, everything)

    def records(self, b):
        with open(os.path.join(self.o, b, "p207d_inv1.jsonl"), encoding="utf-8") as f:
            return {r["case"]: r for r in map(json.loads, f)}

    def blobs(self, b):
        return sorted(os.listdir(os.path.join(self.o, b, "blobs")))

    def test_words_and_digests(self):
        X = {n: be([q + 0.5 for q in range(n)]) for n in (0, 1, 2000, 2001, 4096, 4225)}
        self.block("b01", {"a": {"x%d" % n: ([n, 1], w) for n, w in X.items()}})
        self.assertTrue(self.run_fold())
        r = self.records("b01")["a"]
        for n, w in X.items():
            o = r["outputs"]["x%d" % n]
            self.assertEqual(o, {"size": [n, 1], "hex": [w[q:q + 8].hex() for q in range(0, len(w), 8)]} if n <= 2000 else
                             {"size": [n, 1], "sha256": hashlib.sha256(w).hexdigest()})
        self.assertEqual(r["texts"]["call"]["out"], "[\bWarning: caf\u00e9]\b \n")
        self.assertEqual(self.blobs("b01"), [])
        self.assertEqual(os.listdir(os.path.join(self.i, "b01")), [])

    def test_kept_words(self):
        w = be([1.5] * 4225)
        self.keep = ["b01\ta\tZ", "b01\ta\ts"]
        self.block("b01", {"a": {"Z": ([65, 65], w), "s": ([3, 1], w[:24]), "Y": ([65, 65], w)}, "c": {"Z": ([65, 65], w)}})
        self.assertTrue(self.run_fold())
        R = self.records("b01")
        self.assertEqual(R["a"]["outputs"]["Z"], {"size": [65, 65], "blob": "a__Z.bin", "sha256": hashlib.sha256(w).hexdigest()})
        self.assertEqual(R["a"]["outputs"]["s"], {"size": [3, 1], "hex": [w[:8].hex()] * 3, "sha256": hashlib.sha256(w[:24]).hexdigest()})
        self.assertEqual(self.blobs("b01"), ["a__Z.bin"])
        with open(os.path.join(self.o, "b01", "blobs", "a__Z.bin"), "rb") as f:
            self.assertEqual(f.read(), w)

    def test_short_blob(self):
        w = be([1.5] * 4225)
        for cut in (w[:-8], w[:-1], b"", w + w[:8]):
            with self.subTest(len(cut)):
                shutil.rmtree(self.d)
                os.makedirs(self.i)
                self.blocks = []
                self.block("b01", {"a": {"Z": ([65, 65], cut), "Y": ([65, 65], w)}, "c": {"Z": ([65, 65], w)}})
                self.assertFalse(self.run_fold())
                R = self.records("b01")
                self.assertIn("Z: %d bytes in the place of 33800" % len(cut), R["a"]["failed"])
                self.assertEqual(R["a"]["outputs"]["Z"], {"size": [65, 65], "bytes": len(cut)})
                self.assertIn("sha256", R["a"]["outputs"]["Y"])
                self.assertNotIn("failed", R["c"])
                self.assertEqual(self.blobs("b01"), ["a__Z.bin"])

    def test_short_hex(self):
        self.block("b01", {"a": {"v": ([3, 1], be([1.0, 2.0]))}})
        self.assertFalse(self.run_fold())
        self.assertIn("failed", self.records("b01")["a"])

    def test_nans(self):
        nan, neg, inf = (bytes.fromhex(h) for h in ("7ff8000000000000", "fff8000000000000", "7ff0000000000000"))
        minus = bytes.fromhex("fff0000000000000")
        self.block("b01", {"a": {"p": ([3, 1], nan + neg + nan), "q": ([3, 1], neg * 3), "r": ([2, 1], inf + minus), "L": ([4225, 1], neg * 4000 + nan * 225)}})
        self.assertTrue(self.run_fold())
        o = self.records("b01")["a"]["outputs"]
        self.assertEqual([o[k].get("nan_other") for k in "pqrL"], [2, None, None, 225])

    def test_one_block_fails_the_others_go_on(self):
        w = be([1.5] * 4225)
        one = lambda c: {c: {"Z": ([65, 65], w)}}
        self.block("b01", {**one("a"), **one("c")}, lambda L: L[0] + "\n" + L[1][:40])       # cut off in the second line
        self.block("b02", one("d"), lambda L: "")
        self.block("b03", one("e"))
        shutil.rmtree(os.path.join(self.o, "b02"))                                          # a block that never started
        self.assertFalse(self.run_fold())
        self.assertIn("sha256", self.records("b03")["e"]["outputs"]["Z"])
        with open(os.path.join(self.o, "b01", "fold.json")) as f:
            R = json.load(f)
        self.assertEqual((R["missing"], R["bad_lines"], R["loose"], R["records"]), (["c"], 1, ["c__Z.bin"], 1))
        with open(os.path.join(self.o, "b02", "fold.json")) as f:
            self.assertEqual(json.load(f)["missing"], ["d"])

    def test_a_missing_case_alone(self):
        self.block("b01", {"a": {"v": ([1, 1], be([1.0]))}, "c": {"v": ([1, 1], be([1.0]))}}, lambda L: L[0] + "\n")
        self.assertFalse(self.run_fold())

    def test_only_its_group(self):
        w = be([1.5] * 4225)
        for q in range(1, 7):
            self.block("b%02d" % q, {"a%d" % q: {"Z": ([65, 65], w)}})
        for g, left in ((1, [0, 0, 0, 0, 1, 1]), (2, [0] * 6)):
            self.assertTrue(self.run_fold(g))
            self.assertEqual([len(self.blobs("b%02d" % q)) for q in range(1, 7)], left)
            self.assertEqual([len(os.listdir(os.path.join(self.i, "b%02d" % q))) for q in range(1, 7)], left)
        for g in (0, 3):
            with self.assertRaises(ValueError):
                self.run_fold(g)

    def test_everything(self):
        w = be([1.5] * 4225)
        self.block("b01", {"a": {"Z": ([65, 65], w), "v": ([2500, 1], w[:20000])}})
        self.assertTrue(self.run_fold(1, True))
        o = self.records("b01")["a"]["outputs"]
        self.assertEqual(o["Z"], {"size": [65, 65], "blob": "a__Z.bin", "sha256": hashlib.sha256(w).hexdigest()})
        self.assertEqual((len(o["v"]["hex"]), o["v"]["sha256"]), (2500, hashlib.sha256(w[:20000]).hexdigest()))
        self.assertEqual(self.blobs("b01"), ["a__Z.bin"])
        self.assertEqual(len(os.listdir(os.path.join(self.i, "b01"))), 1)


if __name__ == "__main__":
    unittest.main()
