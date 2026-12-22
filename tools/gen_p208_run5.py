#!/usr/bin/env python3
"""P2-08 RUN 5 kit (tools/gen_p208_run5.py): the inputs of the run-5 battery (.github/workflows/ref-p208-run5.yml, drivers/ref_p208_run5.m).

Written by @nim-spec-p208-24 (spec-side writer, RULING 72 (1)) on 22 Dec 2026, before any run-5 trial, from the design
lead-inbox/P208-RUN5-DESIGN-2026-12-22.md (sha256 8d449727...) sections 1 to 5 with RULING 75 (lead, 22 Dec). The harness copies this file
byte for byte to tools/gen_p208_run5.py.

usage: python3 -I -B gen_p208_run5.py OUT_DIR [--gen DIR] [--e19-zero K] [--low-p P]
  --gen DIR    the folder holding tools/gen_p208.py (default: this file's folder). Its sha256 must be 4d893e40... (harness d6d75af1).
  --e19-zero, --low-p   the model-tuned values (RULING 71 (4), RULING 75 (1), (2), RULING 76). The defaults below ARE the tuned values
               (E19_ZERO 3, LOW_P 0.95), chosen before the pins and logged in the prereg; the real kit is built with no option. The
               options exist only for the logged search. RULING 76: both md5 Q jobs use run5_low; there is no run5_low2.

Writes OUT_DIR/p208_run5_in.json and OUT_DIR/p208_run5_in.bin in the format of tools/gen_p208.py (same field names, same word layout: every
matrix entry a big-endian binary64 word, column-major), plus:
  - `env5`: {"id": "run5-env5-start"} (a top-level field, as run 4's env4; it is not a job): 50 jobs plus env5;
  - `labels_hex` on every job with a numeric label (RULING 75 (4)): per label, the 16 lower-case hex digits of its IEEE double, or null
    for a text entry of a mixed column. In such a job `labels` holds text only: a text label as given, a numeric label as its lossless
    text (design section 3.2: shortest round-trip digits, positional, `-` whenever the sign bit is set, NaN, Inf, -Inf). The driver builds
    each numeric label from its hex (never from the text) and checks the two agree. A job without `labels_hex` has text labels only.
  - The JSON is written with allow_nan=False: it never holds a bare NaN or Infinity token.
It imports gen_p208 as G for block_graph, add_set, job and the word layout (as gen_p208_r4.py does); gen_p208.py itself is not changed.
Sets whose blocks are not contiguous (interleaved, permuted, padded with edge-less nodes) are drawn by block_graph_lab below, which
takes a label per node and draws in block_graph's exact order; build() checks that it equals G.block_graph on contiguous labels.
Deterministic; synthetic data only.

Fresh inputs (design section 1): job seed J 20263208; set streams random.Random(5208000 + sum(ord(c) * (i + 11))) per set name (rsfor5);
case ids `run5-`, set names `run5_`; GC2 n 15, 17, 19, 21; nperm 2 and 15 only.
Parts: rz5 (group a), env5 (group a, last, own process), lab5 (group b), md5 (group b).
"""
import decimal
import hashlib
import json
import math
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GEN_SHA = '4d893e407c059ac5a58872404ba828ebac19bb70f5cb578c6159176f60caf5e1'   # tools/gen_p208.py at harness d6d75af1

J = 20263208
ID = 'run5-'
SET = 'run5_'
KIT = 'p208_run5_in'
ENV5 = 'run5-env5-start'

# model-tuned values (RULING 71 (4), RULING 75): see the prereg's tuning log
E19_ZERO = 3          # 1-based position of the edge-less subject of run5_e19 (search order 3, 2, 4, 5)
LOW_P = 0.95          # pin = pout of run5_low (search 0.95 down to 0.50, step 0.05; RULING 76: Newman's first value in range)
T18_ORDER = (1, 3, 2) # block order of run5_t18 (RULING 75 (2), fixed, no search)

G = None


def load_gen(gdir):
    global G
    p = os.path.join(gdir, 'gen_p208.py')
    h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    if h != GEN_SHA:
        sys.exit('STOP: %s has sha256 %s, expected %s' % (p, h, GEN_SHA))
    sys.path.insert(0, gdir)
    import gen_p208
    G = gen_p208


def rsfor5(tag):
    return random.Random(5208000 + sum(ord(c) * (i + 11) for i, c in enumerate(tag)))


def npd(nperm, zh, mv, core):
    return {'nperm': nperm, 'doZh': zh, 'doMInVIn': mv, 'core': core, 'negz': 0}


def lab(*runs):
    out = []
    for value, count in runs:
        out += [value] * count
    return out


def contiguous(n, k):
    return [min(i * k // n, k - 1) for i in range(n)]


def block_graph_lab(rs, labels, pin=0.8, pout=0.1, zero_nodes=()):
    """G.block_graph with a block label per node (unsigned, no cut): the same pair order and the same draws; a pair touching a node of
    zero_nodes (0-based) draws nothing and stays 0, as block_graph's `iso` nodes do"""
    n = len(labels)
    M = G.zeros(n)
    z = set(zero_nodes)
    for i in range(n):
        for j in range(i + 1, n):
            same = labels[i] == labels[j]
            if i in z or j in z:
                continue
            p = pin if same else pout
            if rs.random() < p:
                w = 0.4 + 0.6 * rs.random() if same else 0.3 * rs.random()
                M[i][j] = w
                M[j][i] = w
    return M


def self_check():
    """block_graph_lab equals G.block_graph on contiguous labels (with and without edge-less last nodes)"""
    for n, k, iso, pin in ((15, 3, 0, 0.8), (17, 2, 0, 0.75), (19, 4, 0, 0.8), (14, 3, 2, 0.8), (20, 1, 0, 0.6), (30, 5, 0, 0.8)):
        a = G.block_graph(random.Random(1000 + n), n, k, pin=pin, iso=iso)
        b = block_graph_lab(random.Random(1000 + n), contiguous(n, k), pin=pin, zero_nodes=range(n - iso, n))
        if a != b:
            sys.exit('STOP: block_graph_lab differs from block_graph at n %d, k %d, iso %d' % (n, k, iso))


def num_text(x):
    """design section 3.2: the lossless label text"""
    if x != x:
        return 'NaN'
    if x == math.inf:
        return 'Inf'
    if x == -math.inf:
        return '-Inf'
    s = format(decimal.Decimal(repr(abs(x))), 'f')
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    return ('-' if math.copysign(1.0, x) < 0 else '') + s


def hexw(x):
    return struct.pack('>d', x).hex()


def sets(e19_zero, low_p):
    rs = rsfor5('run5_g15')
    G.add_set('run5_g15', [G.block_graph(rs, 15, 3) for _ in range(6)] + [G.block_graph(rs, 15, 5) for _ in range(6)])
    rs = rsfor5('run5_g17')
    G.add_set('run5_g17', [G.block_graph(rs, 17, 4, pin=0.75) for _ in range(5)] + [G.block_graph(rs, 17, 2, pin=0.75) for _ in range(5)])
    rs = rsfor5('run5_pA')
    G.add_set('run5_pA', [G.block_graph(rs, 18, 3) for _ in range(6)], 'a')
    rs = rsfor5('run5_pB')
    G.add_set('run5_pB', [G.block_graph(rs, 18, 4) for _ in range(5)], 'b')
    rs = rsfor5('run5_e19')
    mats = [G.block_graph(rs, 19, 4) for _ in range(5)]
    mats[e19_zero - 1] = G.zeros(19)              # zero_subjects: all five are drawn, then the chosen one is made edge-less
    G.add_set('run5_e19', mats)
    rs = rsfor5('run5_k21')
    G.add_set('run5_k21', [G.block_graph(rs, 21, 3) for _ in range(6)])
    rs = rsfor5('run5_b15')
    G.add_set('run5_b15', [G.block_graph(rs, 15, 3) for _ in range(6)] + [G.block_graph(rs, 15, 5) for _ in range(6)])
    rs = rsfor5('run5_m30')
    G.add_set('run5_m30', [G.block_graph(rs, 30, 5) for _ in range(3)])
    rs = rsfor5('run5_one')
    G.add_set('run5_one', [G.block_graph(rs, 12, 1) for _ in range(3)])
    rs = rsfor5('run5_sgl')
    sgl = lab((0, 4), (1, 4), (2, 4), (3, 1), (4, 1))
    G.add_set('run5_sgl', [block_graph_lab(rs, sgl, zero_nodes=(12, 13)) for _ in range(3)])
    rs = rsfor5('run5_low')
    G.add_set('run5_low', [G.block_graph(rs, 20, 1, pin=low_p, pout=low_p) for _ in range(4)])
    rs = rsfor5('run5_t16')
    G.add_set('run5_t16', [block_graph_lab(rs, [i % 4 for i in range(16)]) for _ in range(3)])
    rs = rsfor5('run5_t18')
    t18 = [T18_ORDER[b] for b in contiguous(18, 3)]
    G.add_set('run5_t18', [block_graph_lab(rs, t18) for _ in range(3)])
    rs = rsfor5('run5_t30')
    G.add_set('run5_t30', [block_graph_lab(rs, [i % 6 for i in range(30)]) for _ in range(3)])
    rs = rsfor5('run5_qA')
    G.add_set('run5_qA', [G.block_graph(rs, 18, 3) for _ in range(6)], 'a')
    rs = rsfor5('run5_qB')
    G.add_set('run5_qB', [G.block_graph(rs, 18, 4) for _ in range(5)], 'b')


def numeric_job(d):
    """labels -> text, labels_hex -> bits (RULING 75 (4)) for a job with any numeric label"""
    lb = d['labels']
    if all(isinstance(x, str) for x in lb):
        return d
    d['labels_hex'] = [None if isinstance(x, str) else hexw(float(x)) for x in lb]
    d['labels'] = [x if isinstance(x, str) else num_text(float(x)) for x in lb]
    return d


def jobs():
    j = G.job
    AB66, AB84, AB55, AB37 = lab(('A', 6), ('B', 6)), lab(('A', 8), ('B', 4)), lab(('A', 5), ('B', 5)), lab(('A', 3), ('B', 7))
    # ---------------------------------------------------------------- rz5 (group a): R58 on fresh inputs, arm E with arm-G twins (section 2)
    rz = (('run5-rz-L-n2-v1-eq', 'run5_g15', 12, 1, AB66, 2, 1),
          ('run5-rz-L-n2-v0-uneq', 'run5_g15', 12, 1, AB84, 2, 0),
          ('run5-rz-L-n15-v1-uneq', 'run5_g15', 12, 1, AB84, 15, 1),
          ('run5-rz-L-n15-v0-eq', 'run5_g15', 12, 1, AB66, 15, 0),
          ('run5-rz-N-n2-v1-uneq', 'run5_g17', 10, 0, AB37, 2, 1),
          ('run5-rz-N-n2-v0-eq', 'run5_g17', 10, 0, AB55, 2, 0),
          ('run5-rz-N-n15-v1-eq', 'run5_g17', 10, 0, AB55, 15, 1),
          ('run5-rz-N-n15-v0-uneq', 'run5_g17', 10, 0, AB37, 15, 0))
    for base, st, ns, algo, labels, nperm, mv in rz:
        for arm in ('E', 'G'):
            j('%s-%s' % (base, arm), 'rz5', kind='gc2', set=st, nsub=ns, algo=algo, labels=labels, arm=arm, np=npd(nperm, 0, mv, arm))
    for base, algo, nperm, mv in (('run5-rz-g3-L-n15-v1', 1, 15, 1), ('run5-rz-g3-N-n2-v0', 0, 2, 0)):
        for arm in ('E', 'G'):
            j('%s-%s' % (base, arm), 'rz5', kind='gc3', set='run5_pA', set2='run5_pB', nsub=6, nsub2=5, algo=algo, arm=arm,
              np=npd(nperm, 0, mv, arm))
    for arm in ('E', 'G'):    # RULING 75 (1): the mixed B1 job is Louvain
        j('run5-rz-b1-L-n15-v1-%s' % arm, 'rz5', kind='gc2', set='run5_e19', nsub=5, algo=1, labels=lab(('A', 1), ('B', 4)), arm=arm,
          np=npd(15, 0, 1, arm))
    for arm in ('E', 'G'):
        j('run5-rz-b1-L-g1000-n2-v0-%s' % arm, 'rz5', kind='gc2', set='run5_k21', nsub=6, algo=1, gamma=1000, labels=lab(('A', 3), ('B', 3)),
          arm=arm, np=npd(2, 0, 0, arm))
    # ---------------------------------------------------------------- lab5 (group b): B9 labels (section 3)
    pairs = (('run5-lab-0-m0-1', lab((0.0, 3), (-0.0, 3), (1.0, 6))),
             ('run5-lab-m1p5-3', lab((-1.5, 6), (3.0, 6))),
             ('run5-lab-1-1p0000001', lab((1.0, 6), (1.0000001, 6))),
             ('run5-lab-300-3', lab((300.0, 6), (3.0, 6))),
             ('run5-lab-1em7-2', lab((1e-7, 6), (2.0, 6))),
             ('run5-lab-10-2', lab((10.0, 6), (2.0, 6))))
    for base, labels in pairs:
        numeric_job(j(base + '-G', 'lab5', kind='gc2', set='run5_b15', nsub=12, algo=1, labels=labels, arm='G', hz=1, np=npd(2, 1, 1, 'G')))
        numeric_job(j(base + '-E', 'lab5', kind='gc2', set='run5_b15', nsub=12, algo=1, labels=labels, arm='E'))
    for base, labels in (('run5-lab-nan-1', lab((math.nan, 6), (1.0, 6))),
                         ('run5-lab-inf-1', lab((math.inf, 6), (1.0, 6))),
                         ('run5-lab-mix-a-1', lab(('a', 6), (1.0, 6)))):
        numeric_job(j(base + '-G', 'lab5', kind='gc2', set='run5_b15', nsub=12, algo=1, labels=labels, arm='G', hz=1, np=npd(2, 1, 1, 'G')))
    # ---------------------------------------------------------------- md5 (group b, arm G, hz 1): Modules text (section 4)
    j('run5-md-gc1-N', 'md5', kind='gc1', set='run5_m30', nsub=3, algo=0, hz=1)
    j('run5-md-gc1-one-L', 'md5', kind='gc1', set='run5_one', nsub=3, algo=1, hz=1)
    j('run5-md-gc1-sgl-L', 'md5', kind='gc1', set='run5_sgl', nsub=3, algo=1, hz=1)
    j('run5-md-gc1-low-L', 'md5', kind='gc1', set='run5_low', nsub=4, algo=1, hz=1)
    j('run5-md-gc1-low-N', 'md5', kind='gc1', set='run5_low', nsub=4, algo=0, hz=1)
    j('run5-md-tie-L-a', 'md5', kind='gc1', set='run5_t16', nsub=3, algo=1, hz=1)
    j('run5-md-tie-N-a', 'md5', kind='gc1', set='run5_t16', nsub=3, algo=0, hz=1)
    j('run5-md-tie-L-b', 'md5', kind='gc1', set='run5_t18', nsub=3, algo=1, hz=1)
    j('run5-md-tie6-L', 'md5', kind='gc1', set='run5_t30', nsub=3, algo=1, hz=1)
    for an, algo in (('L', 1), ('N', 0)):
        j('run5-md-gc3-%s' % an, 'md5', kind='gc3', set='run5_qA', set2='run5_qB', nsub=6, nsub2=5, algo=algo, hz=1, np=npd(2, 1, 1, 'G'))


def build(e19_zero=E19_ZERO, low_p=LOW_P):
    if e19_zero not in (1, 2, 3, 4, 5) or low_p is None:
        sys.exit('STOP: tuned values missing (e19_zero %r, low_p %r)' % (e19_zero, low_p))
    del G.W[:]
    G.sets.clear()
    del G.jobs[:]
    G.J = J
    self_check()
    sets(e19_zero, low_p)
    jobs()
    d = {'J': J, 'sets': G.sets, 'jobs': G.jobs, 'cmp': [], 'rs': [], 'env5': {'id': ENV5}, 'kit': 'p208-run5'}
    for jb in G.jobs:
        assert jb['id'].startswith(ID), jb['id']
        assert not jb['np'] or jb['np']['nperm'] in (2, 15), jb['id']
    for name in G.sets:
        assert name.startswith(SET), name
    assert len(G.jobs) == 50 and len(set(jb['id'] for jb in G.jobs)) == 50
    return d, list(G.W)


def write_kit(out, name, d, words):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, name + '.bin'), 'wb') as f:
        f.write(b''.join(struct.pack('>d', x) for x in words))
    with open(os.path.join(out, name + '.json'), 'w') as f:
        json.dump(d, f, sort_keys=True, separators=(',', ':'), allow_nan=False)
        f.write('\n')


def opt(argv, name, conv):
    return conv(argv[argv.index(name) + 1]) if name in argv else None


def main(argv):
    if len(argv) < 2:
        sys.exit('usage: gen_p208_run5.py OUT_DIR [--gen DIR] [--e19-zero K] [--low-p P]')
    load_gen(opt(argv, '--gen', str) or HERE)
    e = opt(argv, '--e19-zero', int)
    lp = opt(argv, '--low-p', float)
    d, words = build(E19_ZERO if e is None else e, LOW_P if lp is None else lp)
    write_kit(argv[1], KIT, d, words)
    parts = {}
    for jb in d['jobs']:
        parts[jb['part']] = parts.get(jb['part'], 0) + 1
    print('p208-run5: jobs %d (%s) + env5, sets %d, words %d' % (len(d['jobs']), ' '.join('%s %d' % kv for kv in sorted(parts.items())),
                                                                len(d['sets']), len(words)))


if __name__ == '__main__':
    main(sys.argv)
