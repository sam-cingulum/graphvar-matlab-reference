#!/usr/bin/env python3
"""P2-08 battery kit: synthetic inputs for the group-community reference battery (tools/gen_p208.py).

usage: python3 -I tools/gen_p208.py OUT_DIR

Writes OUT_DIR/p208_in.json (the sets, the jobs, the partition pairs, the randsample cases) and OUT_DIR/p208_in.bin (every matrix
entry as a big-endian binary64 word, column-major, one matrix after the other). Deterministic: Python's random.Random is seeded per
set, so the files regenerate byte for byte. Synthetic data only. Every job names its part; a part is one workflow step.

A job (field: meaning)
  id, part, arm       G = GraphVar's own functions; E = the engine's rule (spec P2-08, section 9: GraphVar's copy of community_louvain on a
                      signed W, the null model of BCT, the engine's group step and permutation core)
  kind                gc1 (All subjects), gc2 (Two groups: job, then the permutation test), gc3 (two GC1 jobs, then the permutation test
                      on pre-calculated groups), gc1dyn (dynamic subjects)
  set, nsub           the set of subjects and how many of them (the first nsub)
  algo                0 Newman, 1 Louvain;  gamma: the Resolution (gamma) value (a number, or "nan")
  thr, thrType, wAdj  thresholds, threshold type (1 proportional, 2 absolute, 4 none), weight rule (0 ask, 1 absolute, 2 negative to 0)
  mask                1-based nodes switched off in the region mask
  doRandom, nRandom   the random-network box and its count; randFn the randomiser's menu name
  labels, omit, field the group variable (one label per subject), the subjects left out of the sheet, the sheet column's name
  selField            the field name the dialog hands to the job
  np                  the permutation test: nperm, doZh, doMInVIn, core (G = GraphVar's, E = the engine's), negz (see below)
"""
import json
import os
import random
import struct
import sys

J = 20261221          # the job seed of the battery (P2-05 section 5; the lead may replace it at the freeze)

W = []                # words
sets = {}


def hexw(x):
    return struct.pack('>d', x).hex()


def put(M):
    """append a matrix (list of rows) column-major; return its word offset"""
    off = len(W)
    n = len(M)
    for j in range(n):
        for i in range(n):
            W.append(M[i][j])
    return off


def zeros(n):
    return [[0.0] * n for _ in range(n)]


def block_graph(rs, n, k, pin=0.8, pout=0.1, signed=False, comp=0, iso=0):
    """a symmetric weighted graph with k planted blocks (sizes as equal as possible), weights in (0, 1); signed: some weights negative;
    comp: nodes of the last `comp` blocks are cut off from the rest; iso: the last `iso` nodes have no edge"""
    M = zeros(n)
    if n == 0:
        return M
    lab = [min(i * k // n, k - 1) for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            same = lab[i] == lab[j]
            cut = comp and ((lab[i] >= k - comp) != (lab[j] >= k - comp))
            if iso and (i >= n - iso or j >= n - iso):
                continue
            p = pin if same else pout
            if cut:
                continue
            if rs.random() < p:
                w = 0.4 + 0.6 * rs.random() if same else 0.3 * rs.random()
                if signed and rs.random() < 0.25:
                    w = -w
                M[i][j] = w
                M[j][i] = w
    return M


def clique_graph(n, size):
    M = zeros(n)
    for i in range(n):
        for j in range(n):
            if i != j and i // size == j // size:
                M[i][j] = 1.0
    return M


def complete_graph(n):
    return [[0.0 if i == j else 1.0 for j in range(n)] for i in range(n)]


def negzero(M):
    return [[(-0.0 if x == 0 else x) for x in r] for r in M]


def add_set(name, mats, prefix='s'):
    n = len(mats[0]) if mats else 0
    sets[name] = {'n': n, 'subjects': [{'name': '%s%03d' % (prefix, i + 1), 'off': put(M), 'nwin': 0} for i, M in enumerate(mats)]}


def add_dyn_set(name, n, nsub, nwin, rs):
    subs = []
    for i in range(nsub):
        off = len(W)
        for _w in range(nwin):
            put(block_graph(rs, n, 3))
        subs.append({'name': 's%03d' % (i + 1), 'off': off, 'nwin': nwin})
    sets[name] = {'n': n, 'subjects': subs}


def rsfor(tag):
    return random.Random(208000 + sum(ord(c) * (i + 1) for i, c in enumerate(tag)))


jobs = []


def job(jid, part, **kw):
    d = {'id': jid, 'part': part, 'arm': 'G', 'kind': 'gc1', 'algo': 1, 'gamma': 1, 'thr': [0], 'thrType': 4, 'wAdj': 0, 'mask': [],
         'doRandom': 0, 'nRandom': 0, 'randFn': 'null_model_und_sign', 'labels': [], 'omit': [], 'field': 'grp', 'selField': 'grp',
         'np': None, 'signed': 0, 'hz': 0}
    d.update(kw)
    jobs.append(d)
    return d


def main(out):
    # ------------------------------------------------------------------ sets
    for n, k in ((0, 1), (1, 1), (2, 1), (5, 2), (12, 3), (30, 4)):
        rs = rsfor('b%d' % n)
        mats = []
        for s in range(5):
            if n == 2:
                M = [[0.0, 0.5 + 0.1 * s], [0.5 + 0.1 * s, 0.0]]
            else:
                M = block_graph(rs, n, k)
            mats.append(M)
        add_set('b%d' % n, mats)
    rs = rsfor('b12x'); add_set('b12x', [block_graph(rs, 12, 3) for _ in range(101)])
    rs = rsfor('b30x'); add_set('b30x', [block_graph(rs, 30, 4) for _ in range(100)])
    rs = rsfor('sgn12'); add_set('sgn12', [block_graph(rs, 12, 3, signed=True) for _ in range(3)])
    rs = rsfor('dis12'); add_set('dis12', [block_graph(rs, 12, 4, comp=2) for _ in range(3)])
    rs = rsfor('iso12'); add_set('iso12', [block_graph(rs, 12, 3, iso=2) for _ in range(3)])
    add_set('tie12', [clique_graph(12, 3) for _ in range(3)])
    add_set('cmp12', [complete_graph(12) for _ in range(3)])
    add_set('edl12', [zeros(12) for _ in range(3)])
    # two groups: the first six subjects have 3 blocks, the next six 4 blocks
    rs = rsfor('grp12')
    g12 = [block_graph(rs, 12, 3) for _ in range(6)] + [block_graph(rs, 12, 4) for _ in range(6)]
    add_set('grp12', g12)
    add_set('zgrp12', [negzero(M) for M in g12])
    rs = rsfor('zb12'); zb = [block_graph(rs, 12, 3) for _ in range(3)]
    add_set('zb12', [negzero(M) for M in zb])
    add_set('eb12', zb)
    # a group of pre-calculated groups (GC3): set A six subjects with 3 blocks, set B four subjects with 4 blocks
    rs = rsfor('pA'); add_set('pA', [block_graph(rs, 12, 3) for _ in range(6)], 'a')
    rs = rsfor('pB'); add_set('pB', [block_graph(rs, 12, 4) for _ in range(4)], 'b')
    rs = rsfor('pC'); add_set('pC', [block_graph(rs, 12, 4) for _ in range(1)], 'c')
    rs = rsfor('dyn12'); add_dyn_set('dyn12', 12, 2, 3, rs)
    # n = 268
    rs = rsfor('big268'); add_set('big268', [block_graph(rs, 268, 8, pin=0.35, pout=0.02) for _ in range(4)])
    rs = rsfor('bigs268'); add_set('bigs268', [block_graph(rs, 268, 8, pin=0.35, pout=0.02, signed=True)])
    # n = 100 (nodes): five planted blocks, six subjects
    rs = rsfor('b100'); add_set('b100', [block_graph(rs, 100, 5, pin=0.6, pout=0.05) for _ in range(6)])

    # ------------------------------------------------------------------ part g1: GC1, All subjects (job path)
    for algo, an in ((1, 'L'), (0, 'N')):
        for n in (0, 1, 2, 5, 12, 30):
            for ns in (1, 2, 5):
                job('sh-%s-n%d-s%d' % (an, n, ns), 'g1', set='b%d' % n, nsub=ns, algo=algo)
    job('many-L-n12-s101', 'g1m', set='b12x', nsub=101, algo=1)
    job('many-N-n12-s101', 'g1m', set='b12x', nsub=101, algo=0)
    job('many-L-n30-s100', 'g1m', set='b30x', nsub=100, algo=1)
    # GC4, the resolution (Louvain); the Newman job ignores it
    for g in (0, 0.25, 0.5, 2, 4, 1000, 1e12, 'nan', -1):
        job('gam-L-%s' % str(g).replace('.', 'p'), 'g1g', set='b12', nsub=3, algo=1, gamma=g)
    job('gam-N-3', 'g1g', set='b12', nsub=3, algo=0, gamma=3)
    # inputs
    for algo, an in ((1, 'L'), (0, 'N')):
        for wadj in (0, 1, 2):
            job('sgn-%s-w%d' % (an, wadj), 'g1i', set='sgn12', nsub=3, algo=algo, wAdj=wadj, signed=1)
        job('dis-%s' % an, 'g1i', set='dis12', nsub=3, algo=algo)
        job('iso-%s' % an, 'g1i', set='iso12', nsub=3, algo=algo)
        job('tie-%s' % an, 'g1i', set='tie12', nsub=3, algo=algo)
        job('cmp-%s' % an, 'g1i', set='cmp12', nsub=3, algo=algo)
        job('edl-%s' % an, 'g1i', set='edl12', nsub=3, algo=algo)
        job('thp-%s' % an, 'g1i', set='b12', nsub=3, algo=algo, thr=[0.3, 0.6], thrType=1)
        job('mask-%s' % an, 'g1i', set='b12', nsub=3, algo=algo, mask=[3, 8])
    job('tha-L', 'g1i', set='b12', nsub=3, algo=1, thr=[0.2], thrType=2)
    # random networks (doRandom): GraphVar's group step with the null model replaced by the engine's (arm G*), and the engine's core (E)
    for algo, an in ((1, 'L'), (0, 'N')):
        job('rnd-%s-G' % an, 'g1r', set='b12', nsub=3, algo=algo, doRandom=1, nRandom=3, arm='G')
        job('rnd-%s-E' % an, 'g1r', set='b12', nsub=3, algo=algo, doRandom=1, nRandom=3, arm='E')
    job('rnd-L-otherfn', 'g1r', set='b12', nsub=3, algo=1, doRandom=1, nRandom=2, randFn='randmio_und', arm='G')
    # signed with the engine's objective (GraphVar's copy of community_louvain first), and the bug cases for the engine's core
    job('sgn-L-E', 'g1i', set='sgn12', nsub=3, algo=1, wAdj=0, signed=1, arm='E')
    for nm, st, ns, algo, gam in (('n1', 'b1', 3, 1, 1), ('gam1e3', 'b12', 3, 1, 1000), ('edl', 'edl12', 3, 1, 1), ('edlN', 'edl12', 3, 0, 1),
                                  ('n1N', 'b1', 3, 0, 1), ('n2', 'b2', 2, 1, 1), ('gam1e12', 'b12', 3, 1, 1e12)):
        job('fix-%s-E' % nm, 'g1f', set=st, nsub=ns, algo=algo, gamma=gam, arm='E')
    # dynamic subjects (documentation): n = 12, 2 subjects x 3 windows, both algorithms
    for algo, an in ((1, 'L'), (0, 'N')):
        job('dyn-%s' % an, 'g1d', kind='gc1dyn', set='dyn12', nsub=2, algo=algo)
    # ------------------------------------------------------------------ part g2: GC2, Two groups, then the permutation test
    def lab6(a, b, x='A', y='B'):
        return [x] * a + [y] * b
    G2 = [
        ('eq', lab6(6, 6)), ('uneq', lab6(8, 4)), ('one', lab6(1, 5)), ('one11', lab6(1, 1)),
        ('three', lab6(5, 5) + ['C']), ('num', [1] * 6 + [2] * 6), ('prefix', lab6(5, 5, 'A', 'AB')),
    ]
    sub = {'eq': 12, 'uneq': 12, 'one': 6, 'one11': 2, 'three': 11, 'num': 12, 'prefix': 10}
    for algo, an in ((1, 'L'), (0, 'N')):
        for tag, lb in G2:
            job('g2-%s-%s' % (tag, an), 'g2', kind='gc2', set='grp12', nsub=sub[tag], algo=algo, labels=lb,
                np={'nperm': 5, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
    job('g2-absent-L', 'g2', kind='gc2', set='grp12', nsub=12, algo=1, labels=lab6(6, 6), selField='zzz')
    job('g2-single-L', 'g2', kind='gc2', set='grp12', nsub=6, algo=1, labels=['A'] * 6)
    job('g2-missing-L', 'g2', kind='gc2', set='grp12', nsub=12, algo=1, labels=lab6(6, 6), omit=[4],
        np={'nperm': 5, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
    job('g2-rnd-L', 'g2', kind='gc2', set='grp12', nsub=12, algo=1, labels=lab6(6, 6), doRandom=1, nRandom=2)
    job('g2-gam2-L', 'g2', kind='gc2', set='grp12', nsub=12, algo=1, gamma=2, labels=lab6(6, 6),
        np={'nperm': 5, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
    job('g2-thr2-L', 'g2', kind='gc2', set='grp12', nsub=12, algo=1, thr=[0.3, 0.6], thrType=1, labels=lab6(6, 6),
        np={'nperm': 3, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
    # the permutation test: nperm sweep and the two boxes (Louvain and Newman, equal groups)
    for algo, an in ((1, 'L'), (0, 'N')):
        for npm in (1, 2, 3, 10, 100, 1000):
            job('np-%s-n%d' % (an, npm), 'np1k' if npm == 1000 else 'np', kind='gc2', set='grp12', nsub=12, algo=algo, labels=lab6(6, 6),
                np={'nperm': npm, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
        for zh, mv in ((0, 0), (1, 0), (0, 1)):
            job('np-%s-z%dv%d' % (an, zh, mv), 'np', kind='gc2', set='grp12', nsub=12, algo=algo, labels=lab6(6, 6),
                np={'nperm': 5, 'doZh': zh, 'doMInVIn': mv, 'core': 'G', 'negz': 0})
    for npm in (0, -1, 2.5):
        job('np-L-bad%s' % str(npm).replace('-', 'm').replace('.', 'p'), 'np', kind='gc2', set='grp12', nsub=12, algo=1, labels=lab6(6, 6),
            np={'nperm': npm, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
    # the engine's permutation core (arm E, the fixes on): the default Louvain equals GraphVar word for word, Newman differs
    for algo, an in ((1, 'L'), (0, 'N')):
        job('npE-%s-n5' % an, 'np', kind='gc2', set='grp12', nsub=12, algo=algo, labels=lab6(6, 6), arm='E',
            np={'nperm': 5, 'doZh': 1, 'doMInVIn': 1, 'core': 'E', 'negz': 0})
        job('npE-%s-uneq' % an, 'np', kind='gc2', set='grp12', nsub=12, algo=algo, labels=lab6(8, 4), arm='E',
            np={'nperm': 5, 'doZh': 1, 'doMInVIn': 1, 'core': 'E', 'negz': 0})
    # ------------------------------------------------------------------ part g3: GC3, pre-calculated groups (two GC1 jobs, then the test)
    for algo, an in ((1, 'L'), (0, 'N')):
        job('g3-%s-AB' % an, 'g3', kind='gc3', set='pA', set2='pB', nsub=6, nsub2=4, algo=algo,
            np={'nperm': 5, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
        job('g3-%s-AC' % an, 'g3', kind='gc3', set='pA', set2='pC', nsub=6, nsub2=1, algo=algo,
            np={'nperm': 5, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
    job('g3-L-AB-n20', 'g3', kind='gc3', set='pA', set2='pB', nsub=6, nsub2=4, algo=1,
        np={'nperm': 20, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
    # ------------------------------------------------------------------ part z: Z/E pairs, one pair per item (a Z job and its E control)
    for s, tag in (('zb12', 'Z'), ('eb12', 'E')):
        for algo, an in ((1, 'L'), (0, 'N')):
            job('z-gc1-%s-%s' % (an, tag), 'z', set=s, nsub=3, algo=algo)
        job('z-gc4-L-%s' % tag, 'z', set=s, nsub=3, algo=1, gamma=2)
    for s, tag in (('zgrp12', 'Z'), ('grp12', 'E')):
        job('z-gc2-L-%s' % tag, 'z', kind='gc2', set=s, nsub=12, algo=1, labels=lab6(6, 6),
            np={'nperm': 5, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
    for tag, ng in (('Z', 1), ('E', 0)):
        job('z-gc3-L-%s' % tag, 'z', kind='gc3', set='pA', set2='pB', nsub=6, nsub2=4, algo=1,
            np={'nperm': 5, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': ng})
    # ------------------------------------------------------------------ part hz: the Plot_HZ window run with display-only stubs (a probe)
    job('hz-gc1-L', 'hz', kind='gc1', set='b12', nsub=3, algo=1, hz=1)
    job('hz-gc2-L', 'hz', kind='gc2', set='grp12', nsub=12, algo=1, labels=lab6(6, 6), hz=1,
        np={'nperm': 3, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
    job('hz-gc3-L', 'hz', kind='gc3', set='pA', set2='pB', nsub=6, nsub2=4, algo=1, hz=1,
        np={'nperm': 3, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
    job('hz-gc2-N', 'hz', kind='gc2', set='grp12', nsub=12, algo=0, labels=lab6(5, 7), hz=1,
        np={'nperm': 3, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
    # ------------------------------------------------------------------ n = 268 (one part each)
    job('big1-L', 'big1', set='big268', nsub=1, algo=1)
    job('big2-N', 'big2', set='big268', nsub=2, algo=0)
    job('big3-L', 'big3', kind='gc2', set='big268', nsub=4, algo=1, labels=lab6(2, 2),
        np={'nperm': 2, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})
    job('big4-L-sgn', 'big4', set='bigs268', nsub=1, algo=1, wAdj=0, signed=1, arm='E')
    # n = 100 nodes (part g1m, the larger jobs of the fast groups)
    job('sh-L-n100-s3', 'g1m', set='b100', nsub=3, algo=1)
    job('sh-N-n100-s2', 'g1m', set='b100', nsub=2, algo=0)
    job('g2-n100-L', 'g1m', kind='gc2', set='b100', nsub=6, algo=1, labels=lab6(3, 3),
        np={'nperm': 3, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0})

    # ------------------------------------------------------------------ direct calls
    rsx = rsfor('cmp')
    cmpc = []

    def part(n, m):
        return [1 + rsx.randrange(m) for _ in range(n)]

    def fixlab(p):
        return p
    cmpc.append(('one', [1], [1]))
    cmpc.append(('one-mod', [1] * 6, [1] * 6))
    cmpc.append(('ident', [1, 1, 2, 2, 3, 3], [1, 1, 2, 2, 3, 3]))
    cmpc.append(('perm', [1, 1, 2, 2, 3, 3], [3, 3, 1, 1, 2, 2]))
    cmpc.append(('sizetie', [1, 1, 2, 2, 3, 3], [1, 2, 1, 2, 1, 2]))
    cmpc.append(('uneq-m', [1, 1, 1, 2, 2, 3], [1, 2, 2, 2, 2, 2]))
    cmpc.append(('gap', [1, 1, 3, 3, 3, 1], [1, 2, 2, 1, 2, 1]))
    cmpc.append(('gap2', [1, 1, 3, 3, 3, 1], [2, 2, 5, 5, 5, 2]))
    cmpc.append(('single', [1, 2, 3, 4], [1, 1, 2, 2]))
    cmpc.append(('single2', [1, 2, 3, 4], [4, 3, 2, 1]))
    cmpc.append(('empty-b', [1, 2], []))
    cmpc.append(('len-mismatch', [1, 1, 2], [1, 2]))
    cmpc.append(('zero-label', [0, 1, 1], [1, 1, 2]))
    for i, (n, ma, mb) in enumerate([(2, 2, 2), (6, 2, 3), (12, 3, 3), (12, 4, 2), (12, 12, 3), (12, 1, 5), (30, 4, 4), (30, 6, 9), (30, 3, 12),
                                     (100, 5, 5), (100, 10, 7), (100, 2, 30), (268, 8, 8), (268, 11, 6)] * 2):
        a = part(n, ma)
        b = part(n, mb)
        cmpc.append(('rnd%02d-n%d' % (i, n), a, b))
    rsc = [1, 2, 3, 4, 5, 8, 10, 12, 13, 30, 40, 41, 100, 268]
    rsx = {'cases': [{'id': 'rs-c%d-s%d' % (c, s), 'c': c, 'seed': 1000 * s + c} for c in rsc for s in (1, 2, 3)] +
           [{'id': 'rs-c0-s%d' % s, 'c': 0, 'seed': 77 + s} for s in (1, 2, 3)]}

    d = {'J': J, 'sets': sets, 'jobs': jobs, 'cmp': [{'id': c[0], 'a': c[1], 'b': c[2]} for c in cmpc], 'rs': rsx['cases']}
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'p208_in.bin'), 'wb') as f:
        f.write(b''.join(struct.pack('>d', x) for x in W))
    with open(os.path.join(out, 'p208_in.json'), 'w') as f:
        json.dump(d, f, sort_keys=True, separators=(',', ':'))
        f.write('\n')
    print('jobs %d, sets %d, words %d, cmp %d, rs %d' % (len(jobs), len(sets), len(W), len(cmpc), len(rsx['cases'])))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: gen_p208.py OUT_DIR')
    main(sys.argv[1])
