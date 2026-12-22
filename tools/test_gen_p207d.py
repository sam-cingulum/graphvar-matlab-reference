"""Self-test of tools/gen_p207d.py and tools/gen_p207d_trial.py (no MATLAB; only the generators run).
Checks: each kit is byte-identical on two builds in separate processes and has the pinned digests; the counts per group; every record has the same
fields, n * n well-formed words and a unique name; no input occurs twice in a kit; the two kits share no input, no seed and no drawn size;
no real or trial matrix is a scaled copy of the other kit's; seeds lie in their ranges; the files split by size, none above 33 MB; the trial
has its four large cases, two of them of sizes the real kit does not have, and an output above 4,096 words for each kind of part; symmetric groups are symmetric, the graphs of B1 have the stated last weight
and those of B2 the listed edges.
Run: python3 -I -B tools/test_gen_p207d.py -v
"""
import collections, hashlib, json, os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_p207d as K  # noqa: E402

PARTS = tuple(("inv%d" % k, "mats", "A") for k in (1, 2, 3)) + tuple(("mfpt%d" % k, "graphs", "W") for k in (1, 2, 3, 4))
INV = {"inv1", "inv2", "inv3"}
COUNTS = {"real": {"A1": 6, "A2": 10, "A3": 11, "A4": 6, "A5": 14, "A6": 12, "A7": 4, "A8": 6, "A9": 5, "A10": 12,
                   "B1": 12, "B2": 6, "C1": 10, "C2": 4, "C3": 14, "C4": 13, "C5": 6, "C6": 10, "C7": 8, "C8": 3, "C9": 16, "C10": 7},
          "trial": {"A1": 2, "A2": 2, "A3": 2, "A4": 2, "A5": 4, "A6": 2, "A7": 1, "A8": 1, "A9": 1, "A10": 1,
                    "B1": 2, "C1": 2, "C2": 1, "C3": 1, "C4": 2, "C5": 1, "C6": 1, "C7": 1, "C8": 1, "C9": 1, "C10": 1}}
SHA = {
    "real": {
             "p207d_inv1.json": "e0e37c5889fb5d5526863bc92fa3e80e5ae5cd712d0a07b90173d266399cb273",
             "p207d_inv2.json": "45904a5ca45f58bda61addbe9c63f06d139da1e2029f0fffc886fd75508c2554",
             "p207d_inv3.json": "7dbc1a0490be2b6d59eacfbb73d1a1b5ba2a13ed520ed8215cced8d6c6b2d35b",
             "p207d_mfpt1.json": "149331c23e89be0e7e6c90a434a994c25c755d35d25cb055c59467a4c7e9cee7",
             "p207d_mfpt2.json": "4e34a90c748661abc44235f1e12b1b32137ff9887bda93093eecdb1248025e68",
             "p207d_mfpt3.json": "a526b6b4f789987901be6d5b4b9e99eee8cab7df82f7ae9ec231678bbf8587ae",
             "p207d_mfpt4.json": "6b071409a85300e2ee3c1ede195fb1f06b49806e1002b761e335db5d7fd2fa5b"},
    "trial": {
             "p207d_inv1.json": "9a89f42809a343d29677352a63e1c1c7c4054aa433ed0ea02a54e28e3f5f666c",
             "p207d_inv2.json": "4529e15b81c75711cc947707c21469e1970b5d030e386d6ac3576639adb6cc28",
             "p207d_inv3.json": "c8be29efc1d4eba18313a0ab60dde0783cc548231b217d3d80f58c120cbd07a6",
             "p207d_mfpt1.json": "32d73ce60bb5caaac16122ac8dee0c175fc6a3223762b55988e69b4315b4bfe7",
             "p207d_mfpt2.json": "def06e505f154bbbb61cd0df4a9bc525b96029dc70528dd21eebd7e1c414a4f2",
             "p207d_mfpt3.json": "dc22797a5653cad0e103d20404972b19aace013bde23392343f4864ce08b8ac5",
             "p207d_mfpt4.json": "e3a264c135e282ecb21ac514398506e2eb4fa59ecc1409de616891433b5bb5a9"},
}
SCRIPT = {"real": "gen_p207d.py", "trial": "gen_p207d_trial.py"}
FILES, DOCS = {}, {}


def setUpModule():
    """two builds of each kit, in processes of their own"""
    base = tempfile.mkdtemp(dir=os.environ.get("P207D_TMP"))
    try:
        ps = [(k, q, subprocess.Popen([sys.executable, "-I", "-B", os.path.join(HERE, SCRIPT[k]), os.path.join(base, k + str(q))])) for k in SCRIPT for q in (0, 1)]
        for k, q, p in ps:
            assert p.wait() == 0, k
            FILES[k, q] = {}
            for f in sorted(os.listdir(os.path.join(base, k + str(q)))):
                with open(os.path.join(base, k + str(q), f), "rb") as g:
                    FILES[k, q][f] = g.read()
    finally:
        shutil.rmtree(base)
    for k in SCRIPT:
        DOCS[k] = [(p, r, r[x]) for p, key, x in PARTS for r in json.loads(FILES[k, 0]["p207d_%s.json" % p])[key]]


def digest(n, ws):
    return hashlib.sha256(("%d " % n + " ".join(ws)).encode()).hexdigest()


def self_weights(w, n, hexed=True):
    """the nodes with a self-weight; +0 and -0 on the diagonal are none"""
    return [i + 1 for i in range(n) if (K.unhx(w[i + i * n]) if hexed else w[i + i * n]) != 0]


class Kit(unittest.TestCase):
    def test_deterministic_and_pinned(self):
        for k in SCRIPT:
            self.assertEqual(FILES[k, 0], FILES[k, 1])
            self.assertEqual(sorted(FILES[k, 0]), sorted("p207d_%s.json" % p for p, _, _ in PARTS))
            self.assertEqual({f: hashlib.sha256(b).hexdigest() for f, b in FILES[k, 0].items()}, SHA[k])

    def test_counts(self):
        for k in SCRIPT:
            self.assertEqual(dict(collections.Counter(r["group"] for _, r, _ in DOCS[k])), COUNTS[k])
        n = [p in INV for p, _, _ in DOCS["real"]]
        self.assertEqual((sum(n), len(n) - sum(n)), (86, 109))

    def test_records(self):
        word = re.compile("[0-9a-f]{16}").fullmatch
        for k in SCRIPT:
            names = [r["name"] for _, r, _ in DOCS[k]]
            self.assertEqual(len(names), len(set(names)))
            for p, r, w in DOCS[k]:
                self.assertEqual(set(r), {"name", "group", "n", "seed", "A" if p in INV else "W"})
                self.assertTrue(re.fullmatch("[a-z0-9_]+", r["name"]))
                self.assertEqual(len(w), r["n"] ** 2)
                self.assertTrue(all(map(word, w)), r["name"])
                self.assertEqual(r["group"][0] == "A", p in INV)

    def test_no_input_twice(self):
        for k in SCRIPT:
            d = [digest(r["n"], w) for p, r, w in DOCS[k]]
            self.assertEqual(len(d), len(set(d)))

    def test_kits_apart(self):
        a, b = DOCS["real"], DOCS["trial"]
        self.assertFalse({digest(r["n"], w) for _, r, w in a} & {digest(r["n"], w) for _, r, w in b})
        self.assertFalse({r["n"] for p, r, _ in a if r["seed"] and p in INV} & {r["n"] for p, r, _ in b if r["seed"] and p in INV})
        # nor a multiple of each other: compare the pattern of entries that are not 0, where it is not full
        pat = lambda d: {digest(r["n"], ["0" if K.unhx(x) == 0 else "1" for x in w]) for p, r, w in d if p not in INV and r["n"] > 3}
        self.assertFalse(pat(a) & pat(b))

    def test_seeds(self):
        for k, lo, hi in (("real", 270701, 279999), ("trial", 280001, 280099)):
            s = [r["seed"] for _, r, _ in DOCS[k] if r["seed"] is not None]
            self.assertTrue(all(lo <= x <= hi for x in s))
        again = [x for x, c in collections.Counter(r["seed"] for _, r, _ in DOCS["real"] if r["seed"]).items() if c > 1]
        self.assertEqual(sorted(again), [270901, 275801, 275807])      # C9 only: another size, or two and three copies of one graph

    def test_sizes(self):
        for p, r, _ in DOCS["real"]:
            self.assertEqual(p, "inv%d" % K.step(r["n"], K.INV) if p in INV else "mfpt%d" % K.step(r["n"], K.MFPT))
        self.assertTrue(all(len(b) <= 33 * 10 ** 6 for b in FILES["real", 0].values()))
        for p, _, _ in PARTS:
            self.assertTrue(any(q == p for q, _, _ in DOCS["trial"]))
        self.assertEqual(sorted((p in INV, r["n"]) for p, r, _ in DOCS["trial"] if r["n"] > 60), [(False, 70), (False, 420), (True, 70), (True, 410)])
        self.assertFalse({410, 420} & {r["n"] for _, r, _ in DOCS["real"]})
        for kind in (True, False):      # the inverse, or the result, has n * n words; above 4,096 the driver files a blob
            self.assertTrue(any(r["n"] ** 2 > 4096 for p, r, _ in DOCS["trial"] if (p in INV) == kind))

    def test_structure(self):
        for k in SCRIPT:
            for p, r, w in DOCS[k]:
                n, g = r["n"], r["group"]
                sym = all(w[i + j * n] == w[j + i * n] for j in range(n) for i in range(j))
                if g == "A10" or re.sub("^t_", "", r["name"]).startswith(("und", "wei", "bin", "circ268", "cyc454", "full", "two", "tiny")):
                    self.assertTrue(sym, r["name"])
                elif p in INV:
                    self.assertFalse(sym, r["name"])
        t = [w[2 - 1 + 0] for _, r, w in DOCS["real"] if r["group"] == "B1" and r["n"] == 2]
        self.assertEqual(t, ["3cb0000000000000", "3cafffffffffffff", "3cb0000000000001", "3ca0000000000000", "3c9fffffffffffff", "3ca0000000000001"])

    def test_listed_edges(self):
        D = {r["name"]: (p, r, w) for p, r, w in DOCS["real"] if r["group"] == "B2"}
        self.assertEqual(sorted(D), sorted(K.LISTED))
        for nm, (p, r, w) in D.items():
            n = r["n"]
            self.assertEqual((p, r["seed"], nm), ("mfpt1", None, "arc%d" % n))
            E = [x.split() for x in K.LISTED[nm].split(",")]
            self.assertEqual(len({(i, j) for i, j, _ in E}), len(E))
            self.assertEqual({(int(i), int(j), K.hx(float(x))) for i, j, x in E}, {(q % n + 1, q // n + 1, x) for q, x in enumerate(w) if x != "0" * 16})
            self.assertFalse(self_weights(w, n))
            for x in ("1", "-1"):      # changed copies with one self-weight must be noticed
                self.assertEqual(self_weights(K.listed(n, K.LISTED[nm] + ", 2 2 " + x), n, hexed=False), [2])


if __name__ == "__main__":
    unittest.main()
