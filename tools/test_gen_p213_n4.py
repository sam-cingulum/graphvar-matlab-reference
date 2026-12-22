#!/usr/bin/env python3
"""Self-test of tools/gen_p213_n4.py: two runs give the same bytes; the seeds stay clear of the battery's and the trial's; partitions are
numbered by first appearance; the two small matrices are the ones of the P2-13 battery design, section 1.4; the windows are well formed.
Checks the inputs only. usage: test_gen_p213_n4.py [-v]"""
import array
import json
import os
import pathlib
import random
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gen_p213_n4 as G  # noqa: E402

BATTERY, TRIAL = range(1001, 1100), range(2001, 2100)
W = 2.0 ** 53


class Kit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = os.environ.get('P213_TEST_DIR') or os.environ.get('RUNNER_TEMP') or None
        cls.tmp = tempfile.TemporaryDirectory(prefix='p213-n4-', dir=base)
        cls.a, cls.b = (pathlib.Path(cls.tmp.name) / x for x in 'ab')
        G.main(cls.a)
        G.main(cls.b)
        cls.kit = json.loads((cls.a / 'p213_n4.json').read_text())
        cls.case = {c['name']: c for c in cls.kit['cases']}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def words(self, name):
        c = self.case[name]
        w = array.array('d', (self.a / c['file']).read_bytes())
        if sys.byteorder == 'little':
            w.byteswap()
        self.assertEqual(len(w), c['N'] ** 2 * c['T'], name)
        return w

    def test_two_runs_give_the_same_bytes(self):
        names = sorted(p.name for p in self.a.iterdir())
        self.assertEqual(names, sorted(p.name for p in self.b.iterdir()))
        self.assertEqual(len(names), 14)
        for n in names:
            self.assertEqual((self.a / n).read_bytes(), (self.b / n).read_bytes(), n)

    def test_seeds(self):
        seeds = [c['seed'] for c in self.kit['cases']]
        self.assertEqual(len(set(seeds)), len(seeds))
        for s in seeds:
            self.assertIn(s, G.SEEDS)
        self.assertFalse(set(G.SEEDS) & (set(BATTERY) | set(TRIAL)))

    def test_partitions(self):
        for name, N, T, _, _, K, singles in G.SCRIPT:
            p = self.case[name]['partition']
            self.assertEqual(len(p), N * T, name)
            top = 0
            for c in p:
                self.assertTrue(1 <= c <= top + 1, name)
                top = max(top, c)
            sizes = [0] * (top + 1)
            for c in p:
                sizes[c] += 1
            self.assertGreaterEqual(sizes.count(1), singles, name)
            self.assertLessEqual(top, K + singles, name)
        for name in ('d1', 'd2'):
            half = self.case[name]['N'] // 2
            self.assertEqual(self.case[name]['partition'], [1] * half + [2] * half)
        for name, *_ in G.PLANTED:
            self.assertEqual(self.case[name]['partition'], [])

    def test_small_matrices(self):
        """section 1.4, typed here a second time from its text"""
        want = {'d1': ({(1, 3): 1, (1, 4): 1, (2, 3): W, (2, 4): -W}, {}),
                'd2': ({(1, 5): 1, (1, 6): 1, (1, 7): W, (1, 8): 1, (2, 5): 2 * W, (2, 6): -W, (2, 7): 2 * W, (2, 8): -W,
                        (3, 5): -W, (3, 6): 1, (3, 7): W, (3, 8): W, (4, 5): -2 * W, (4, 6): -2 * W, (4, 7): 3, (4, 8): 1}, {1: 3, 5: 4})}
        for name, (above, own) in want.items():
            n, w = self.case[name]['N'], self.words(name)
            full = {}
            for (i, j), x in above.items():
                full[i, j] = full[j, i] = x
            for v, x in own.items():
                full[v, v] = x
            for i in range(1, n + 1):
                for j in range(1, n + 1):
                    self.assertEqual(w[(j - 1) * n + i - 1], full.get((i, j), 0.0), (name, i, j))

    def test_windows(self):
        for name, c in self.case.items():
            if c['direct']:
                continue
            N, w = c['N'], self.words(name)
            for s in range(c['T']):
                at = s * N * N
                for j in range(N):
                    self.assertEqual(w[at + j * N + j], 0.0, name)
                    self.assertEqual(w[at + j * N:at + j * N + N], w[at + j:at + N * N:N], name)       # column j equals row j
                block = w[at:at + N * N]
                self.assertTrue(min(block) == 0.0 and 0.0 < max(block) < 2.0, name)

    def test_weights_are_the_rule_in_words(self):
        """k12 again, drawn by hand"""
        R, N, w = random.Random(41), 60, self.words('k12')
        for s in range(4):
            for j in range(N):
                for i in range(j):
                    x = R.random() if R.random() < 0.3 else 0.0
                    self.assertEqual(w[s * N * N + j * N + i], x)

    def test_runs(self):
        runs = self.kit['runs']
        self.assertEqual(len({r['id'] for r in runs}), len(runs))
        self.assertEqual([sum(r['part'] == p for r in runs) for p in ('script', 'rec', 'big')], [12, 3, 1])
        self.assertEqual({r['kit_case'] for r in runs}, set(self.case))
        for r in runs:
            self.assertEqual(r['standin'] == 'script', bool(self.case[r['kit_case']]['partition']), r['id'])


if __name__ == '__main__':
    unittest.main()
