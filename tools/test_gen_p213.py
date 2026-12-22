#!/usr/bin/env python3
"""Self-test of tools/gen_p213.py: two runs give the same bytes; no seed is used twice, across this kit, the P2-13 probe and the ranges kept for the
trial, data and stream seeds together; partitions are numbered by first appearance and merge something; windows and columns are well formed.
Checks the inputs only. usage: test_gen_p213.py [-v]"""
import array
import collections
import json
import os
import pathlib
import random
import struct
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_p213 as G  # noqa: E402

PROBE = set(range(31, 50))                                                      # data and streams of tools/gen_p213_n4.py
TRIAL = set(range(2001, 2100))
TRIAL_STREAMS = {10 * s + r for s in TRIAL for r in (1, 2, 3)}


class Kit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = os.environ.get('P213_TEST_DIR') or os.environ.get('RUNNER_TEMP') or None
        cls.tmp = tempfile.TemporaryDirectory(prefix='p213-', dir=base)
        cls.a, cls.b = (pathlib.Path(cls.tmp.name) / x for x in 'ab')
        other = subprocess.Popen([sys.executable, '-I', '-B', str(HERE / 'gen_p213.py'), str(cls.b)])
        cls.drawn, plain = collections.Counter(), G.draws

        def counted(seed):
            cls.drawn[seed] += 1
            return plain(seed)
        G.draws = counted
        try:
            G.main(cls.a)
        finally:
            G.draws = plain
            code = other.wait()
        assert code == 0, 'the second run failed'
        cls.kit = json.loads((cls.a / 'p213.json').read_text())
        cls.case = {c['name']: c for c in cls.kit['cases']}
        cls.runs = cls.kit['runs']
        cls.scored = {r['kit_case'] for r in cls.runs if r['part'] in ('ms', 'big', 'side') or r['standin'] == 'record' and r['part'] == 'sp'}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def words(self, name, count):
        w = array.array('d', (self.a / (name + '.bin')).read_bytes())
        if sys.byteorder == 'little':
            w.byteswap()
        self.assertEqual(len(w), count, name)
        return w

    def windows(self, name):
        c = self.case[name]
        n = c['N'] ** 2
        w = self.words(name, n * c['T'])
        return [w[s * n:s * n + n] for s in range(c['T'])]

    def test_two_runs_give_the_same_bytes(self):
        names = sorted(p.name for p in self.a.iterdir())
        self.assertEqual(names, sorted(p.name for p in self.b.iterdir()))
        self.assertEqual(len(names), 42 + 18 + 32 + 3 + 8 + 2)
        for n in names:
            self.assertEqual((self.a / n).read_bytes(), (self.b / n).read_bytes(), n)

    def test_seeds(self):
        """every number once: data seeds and stream seeds of this kit, the probe's, the trial's ranges"""
        own = [c['seed'] for c in self.kit['cases'] if c['name'] not in G.TWIN_OF]
        gh = [s for s in self.drawn if s < 1025]
        self.assertEqual(sorted(gh), list(range(1001, 1025)))
        data = gh + own
        streams = [r['stream'] for r in self.runs if r['kit_case'] not in G.TWIN_OF]
        every = data + streams + sorted(PROBE | TRIAL | TRIAL_STREAMS)
        self.assertEqual([s for s, k in collections.Counter(every).items() if k > 1], [])
        self.assertEqual(max(self.drawn.values()), 1)                           # no seed is started twice
        self.assertLessEqual(set(self.drawn), set(data))
        for s in data:
            self.assertIn(s, G.SEEDS)
        self.assertFalse(set(G.SKIPPED) & set(data))
        self.assertLessEqual(set(G.SKIPPED), set(G.SEEDS))
        for r in self.runs:
            self.assertIn(r['stream'] - 10 * self.case[r['kit_case']]['seed'], (1, 2, 3))
        for twin, of in G.TWIN_OF.items():
            self.assertEqual(self.case[twin]['seed'], self.case[of]['seed'])

    def test_calls(self):
        """the counts of the battery design, section 3, and the one real merge"""
        count = collections.Counter(r['part'] for r in self.runs)
        self.assertEqual(count, {'sp': 18, 'ms': 92, 'big': 2, 'side': 1, 'bad': 10})
        self.assertEqual(collections.Counter((s['part'], s['family']) for s in self.kit['gh']),
                         {('gh', 'order'): 12, ('gh', 'ties'): 12, ('gh', 'read'): 4, ('gh', 'single'): 12, ('bad', 'unread'): 2})
        ids = [r['id'] for r in self.runs] + [s['id'] for s in self.kit['gh']]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertEqual({r['kit_case'] for r in self.runs}, set(self.case))

    def test_plans(self):
        for r in self.runs:
            c = self.case[r['kit_case']]
            self.assertEqual(r['standin'] == 'script', bool(c['plan1']), r['id'])
            m = c['N'] * c['T']
            for p in (c['plan1'], c['plan2']):
                if not p:
                    continue
                self.assertEqual(len(p), m, r['id'])
                top = 0
                for x in p:
                    self.assertTrue(1 <= x <= top + 1, r['id'])
                    top = max(top, x)
                self.assertLess(top, m, r['id'])                                # something merges
                m = top
        self.assertEqual(sum(bool(c['plan2']) for c in self.kit['cases']), 3)

    def test_windows(self):
        """symmetric with an empty diagonal, no negative entry, no window without an edge; the exceptions are in `bad`"""
        for name in self.case:
            if name.startswith('bad_') and name != 'bad_overflow':
                continue
            N = self.case[name]['N']
            for w in self.windows(name):
                self.assertTrue(min(w) == 0.0 and 0.0 < max(w) < float('inf'), name)
                self.assertFalse(any(w[::N + 1]), name)
                for j in range(N):
                    self.assertEqual(w[j * N:j * N + N], w[j::N], name)

    def test_last_window_has_no_region_without_edges(self):
        """where GraphVar's own search runs and the result is compared: see the P2-13 spec, section 4.3, last paragraph"""
        self.assertEqual(len(self.scored), 36)
        for name in self.scored:
            N, w = self.case[name]['N'], self.windows(name)[-1]
            for j in range(N):
                self.assertTrue(any(w[j * N:j * N + N]), (name, j))

    def test_sequences(self):
        for s in self.kit['gh']:
            n, V = s['n'], len(s['nodes'])
            w = self.words(s['id'], n * V)
            self.assertEqual(len(s['start']), n)
            self.assertTrue(min(s['start']) >= 1 and 1 <= min(s['nodes']) and max(s['nodes']) <= n, s['id'])
            if s['family'] in ('order', 'ties'):
                self.assertEqual(sorted(s['nodes']), sorted(list(range(1, n + 1)) * 2))
            minus = any(struct.pack('>d', x) == struct.pack('>d', -0.0) for x in w)
            self.assertEqual(minus, s['id'] == 'gh_minus_zero')
            if s['sparse'] and s['part'] == 'gh':                               # the node's own entry, or one below it, is there
                for k, v in enumerate(s['nodes']):
                    self.assertTrue(any(w[k * n + v - 1:k * n + n]), (s['id'], k))

    def test_special_cases(self):
        self.assertEqual(set(self.windows('ms_30x5_same')[0].tobytes() == x.tobytes() for x in self.windows('ms_30x5_same')), {True})
        for x in self.words('ms_30x5_minus0', 4500):
            self.assertNotEqual(struct.pack('>d', x), bytes(8))
        for name, regions, wins in (('sp_30x4_cut', (3, 29), (0, 1, 2)), ('ms_30x6_cut1to5', (3, 29), range(5)), ('ms_30x6_cut2to4', (3, 29), (1, 2, 3)),
                                    ('bad_30x6_cut_all', (3, 29), range(6))):
            for s, w in enumerate(self.windows(name)):
                for r in regions:
                    self.assertEqual(any(w[r * 30:r * 30 + 30]), s not in wins, name)
        self.assertEqual([max(w) for w in self.windows('ms_2x3_smallest')], [5e-324, 5e-324, 0.5])
        for twin, of in G.TWIN_OF.items():
            a, b = (self.words(x, 4500) for x in (twin, of))
            d = [(struct.unpack('>q', struct.pack('>d', x))[0] - struct.unpack('>q', struct.pack('>d', y))[0]) for x, y in zip(a, b)]
            self.assertEqual(sorted(d), [0] * 4499 + [1])
        neg = {n: sum(x < 0 for x in self.words(n, 4500)) for n in ('bad_few_negative', 'bad_sum_near_zero', 'bad_all_negative')}
        self.assertTrue(0 < neg['bad_few_negative'] < 400 < neg['bad_sum_near_zero'] < neg['bad_all_negative'], neg)
        self.assertLessEqual(max(self.words('bad_all_negative', 4500)), 0.0)
        for w in self.windows('bad_sum_near_zero'):
            self.assertTrue(0 < sum(w) < 0.01)
        self.assertEqual([any(w) for w in self.windows('bad_empty_window')], [True, True, False, True, True])

    def test_weights_are_the_rule_in_words(self):
        """the case ms_12x6_quarters again, drawn by hand"""
        R, N, w = random.Random(1051), 12, self.words('ms_12x6_quarters', 864)
        for s in range(6):
            A = [[0.0] * N for _ in range(N)]
            for j in range(N):
                for i in range(j):
                    if R.random() < 0.5:
                        A[i][j] = A[j][i] = (1 + int(R.random() * 4)) / 4
            for j in range(N):
                if not any(A[j]):
                    i = (j + 1) % N
                    A[i][j] = A[j][i] = (1 + int(R.random() * 4)) / 4
            self.assertEqual(list(w[s * 144:s * 144 + 144]), [x for c in A for x in c])


if __name__ == '__main__':
    unittest.main()
