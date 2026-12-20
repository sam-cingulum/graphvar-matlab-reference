"""Self-test of tools/gen_negzero3.py (no MATLAB; nothing is executed but the generators).
Checks: the kit is byte-identical on two builds; every Z subject holds -0 words off the diagonal and every E subject is its Z subject with every -0
replaced by +0 and nothing else; every job's items are menu rows that MATLAB runs; the Z and E job of a pair differ in the subject list only; J is unique
per pair and never one of battery 2's; every part's jobs exist and every job is in one part; the symmetric sets are symmetric by value; the small-world
sets hold few -0 pairs; EVERY executable menu row has a pair at n = 268 and at n = 379 in battery 2 or battery 3 (item 7 of the brief).
Run: python3 -I -B tools/test_gen_negzero3.py -v
"""
import json
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import gen_negzero2 as G2  # noqa: E402
import gen_negzero3 as G  # noqa: E402

FILES, K, PARTS = G.kit_files()
JOBS = json.loads(FILES["jobs.json"])
SETS = {n: json.loads(FILES["sets/%s.json" % n]) for n in K.sets}
K2 = G2.build()[0]


def words(m):
    return [bytes.fromhex(h) for h in m["hex"]]


def val(w):
    return struct.unpack(">d", w)[0]


NEG0 = bytes.fromhex("8000000000000000")
POS0 = bytes(8)
SYM_PREFIX = ("PS", "QB", "QW", "W", "S")


class Kit(unittest.TestCase):
    def test_deterministic(self):
        again, _, _ = G.kit_files()
        self.assertEqual(again, FILES)

    def test_z_and_e_subjects(self):
        for name, s in SETS.items():
            nz = K.sets[name].nz
            self.assertEqual(len(s["subjects"]), 2 * nz, name)
            for k in range(nz):
                z = s["subjects"]["s%02d" % (k + 1)]
                e = s["subjects"]["s%02d" % (k + nz + 1)]
                for wz, we in zip(z["R"], e["R"]):
                    n = s["n"]
                    self.assertEqual(wz["size"], [n, n])
                    a, b = words(wz), words(we)
                    off = [a[i + j * n] for j in range(n) for i in range(n) if i != j]
                    self.assertIn(NEG0, off, "%s s%02d has no off-diagonal -0" % (name, k + 1))
                    self.assertEqual([POS0 if x == NEG0 else x for x in a], b, "%s s%02d control" % (name, k + 1))
                    self.assertNotIn(NEG0, b)
                self.assertEqual(z["P"], e["P"])

    def test_symmetric_by_value(self):
        for name, s in SETS.items():
            if not name.startswith(SYM_PREFIX):
                continue
            n = s["n"]
            for sub in s["subjects"].values():
                for m in sub["R"]:
                    v = [val(w) for w in words(m)]
                    self.assertTrue(all(v[i + j * n] == v[j + i * n] for i in range(n) for j in range(n)), name)

    def test_asymmetric_fixtures_are_asymmetric(self):
        for name in ("PA3", "PA4", "PA5", "PW3", "PW4", "PW5", "IA3", "IA4", "IA5", "A268", "A379"):
            s = SETS[name]
            n = s["n"]
            for sub in s["subjects"].values():
                v = [val(w) for w in words(sub["R"][0])]
                self.assertFalse(all(v[i + j * n] == v[j + i * n] for i in range(n) for j in range(n)), name)

    def test_small_world_sets_hold_few_negative_zeros(self):
        for name in ("W20", "W50", "W268", "W379"):
            s = SETS[name]
            n = s["n"]
            for k in range(K.sets[name].nz):
                v = words(s["subjects"]["s%02d" % (k + 1)]["R"][0])
                neg = sum(1 for i in range(n) for j in range(n) if i != j and v[i + j * n] == NEG0)
                self.assertTrue(1 <= neg <= 4, "%s s%02d holds %d off-diagonal -0 words" % (name, k + 1, neg))
                self.assertFalse(any(val(w) < 0 for w in v), name)

    def test_jobs(self):
        menu = {(r["list"], r["pos"]): r for r in JOBS["menu"]}
        by_id = {j["id"]: j for j in JOBS["jobs"]}
        self.assertEqual(len(by_id), len(JOBS["jobs"]))
        J2 = {j["J"] for j in K2.jobs}
        js = {}
        for j in JOBS["jobs"]:
            self.assertEqual(j["mode"], "matlab")
            self.assertIn(j["set"], SETS)
            nsub = len(SETS[j["set"]]["subjects"])
            self.assertTrue(all(1 <= s <= nsub for s in j["subjects"]))
            for lst in ("binary", "weighted"):
                for r in j["items"][lst]:
                    row = menu[(r["list"], r["pos"])]
                    self.assertEqual(r["id"], row["id"])
                    self.assertIn(row["cls"], ("executable", "swp"))
                    self.assertEqual(r["list"], "B" if lst == "binary" else "W")
            self.assertTrue(j["items"]["binary"] or j["items"]["weighted"])
            self.assertNotIn(j["J"], J2)
            js.setdefault(j["J"], []).append(j["id"])
        for J, ids in js.items():
            self.assertEqual(len(ids), 2, "J %d is shared by %s" % (J, ids))
            z, e = [by_id[i] for i in sorted(ids)]
            if z["id"].endswith("-E"):
                z, e = e, z
            self.assertTrue(z["id"].endswith("-Z") and e["id"].endswith("-E"))
            self.assertEqual(z["id"][:-2], e["id"][:-2])
            a = {k: v for k, v in z.items() if k not in ("id", "subjects")}
            b = {k: v for k, v in e.items() if k not in ("id", "subjects")}
            self.assertEqual(a, b)
            nz = K.sets[z["set"]].nz
            self.assertEqual(z["subjects"], list(range(1, nz + 1)))
            self.assertEqual(e["subjects"], list(range(nz + 1, 2 * nz + 1)))

    def test_parts(self):
        ids = {j["id"] for j in JOBS["jobs"]}
        seen = []
        for p in JOBS["parts"]:
            for i in p["jobs"]:
                self.assertIn(i, ids)
                seen.append(i)
            self.assertTrue(p["name"] == "env" or p["jobs"] or p.get("calls"))
        self.assertEqual(sorted(seen), sorted(ids))

    def test_every_executable_item_runs_at_268_and_379(self):
        """item 7: in battery 2 or battery 3, every executable row has a pair on a set of 268 nodes and on a set of 379 nodes"""
        size = {n: d.n for n, d in list(K2.sets.items()) + list(K.sets.items())}
        seen = {268: set(), 379: set()}
        for jobs in (K2.jobs, K.jobs):
            for j in jobs:
                n = size[j["set"]]
                if n in seen:
                    for lst in ("binary", "weighted"):
                        for r in j["items"][lst]:
                            seen[n].add((r["list"], r["pos"]))
        for n in (268, 379):
            missing = [(r["list"], r["pos"], r["id"], r["fn"]) for r in K.rows if r["cls"] == "executable" and (r["list"], r["pos"]) not in seen[n]]
            self.assertEqual(missing, [], "n = %d" % n)


if __name__ == "__main__":
    unittest.main()
