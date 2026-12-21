#!/usr/bin/env python3
"""P2-08 TRIAL kit: a tiny made-up kit in exactly the schema of tools/gen_p208.py, for the trial lane (.github/workflows/trial-p208.yml).

usage: python3 -I tools/gen_p208_trial.py OUT_DIR

Writes OUT_DIR/p208_in.json and OUT_DIR/p208_in.bin (the files drivers/ref_p208.m reads as inDir; same keys, same job fields, same word
layout as gen_p208.py), OUT_DIR/p208_conf_in.json and OUT_DIR/p208_conf_in.bin (the kit of part conf, the file pair the driver reads for that
part; the format of tools/gen_p208_conf.py) and OUT_DIR/TRIAL_EXPECT.json (what tools/trial_check.py holds a trial's records against).
Deterministic: the files regenerate byte for byte. Synthetic data only; the trial is never scored and never touches a registered prediction.

Why it exists: a driver is first run in MATLAB on its ONE registered run, and a plain harness bug (a missing path, a crash in a logger, a
setup step that a job shape needs) costs that run. The trial runs the same driver bytes on this kit first, as often as needed.

What the kit keeps from tools/gen_p208.py: every part (env rs cmp g1 g1m g1g g1i g1r g1f g1d conf g2 np np1k g3 z hz big1 big4 big2 big3), every job
SHAPE of each part (kinds gc1 gc2 gc3 gc1dyn, arms G and E, both algorithms, thresholds of both types, the mask, the random networks, the sheet
with its labels and omissions, the permutation test with its boxes, the second (-B) job of a pair, the Plot_HZ probe, the Z/E pairs) and the
edge cases that broke runs: Newman jobs that yield a singleton community (isolated nodes, a pendant node, two nodes), GC2 jobs with a sheet
(two groups), the GC3 permutation test, the hz probe.
What it changes: n at most 24 (the real kit goes to 268; two jobs at n = 70 reach arrays of more than 4,096 words, so that blob files are
written), 8 subjects at most per group job, 12 at most per many-subjects job, 20 permutations at most except the four scale jobs
np-L-n100 and np-N-n100 (part np) and np-L-n1000 and np-N-n1000 (part np1k): the real run's nperm 100 and 1000, equal groups, on the
same 9-node, 8-subject set as the other np jobs, so that the trial shows the run time and the record size of the real run's np stage.
Nothing is shared with the real kits (gen_p208.py, gen_p208_conf.py): not a matrix, a partition or partition pair of `cmp`, an rs (c, seed) or
a seed, a case id (every id here starts with `tr-`), a set name (`tr_`) or the job seed J. The test suite checks all of it; it is the rule for
every trial kit (no input of any kind that a registered run also uses).

TRIAL_EXPECT.json
  groups   the workflow's four groups of parts (a: env rs cmp g1 g1m g1g g1i g1r g1f g1d conf; b: g2 np g3 z hz; c: np1k big1 big4; d: big2 big3)
  scale    the case ids of the scale jobs (nperm 100 and 1000): trial_check prints their seconds and record sizes
  parts    per part, every record `case` the driver writes for this kit, in the order it writes them:
             kind        the record's `part` field: begin (a "<job>-begin" line), job, np (the permutation test), hz (the Plot_HZ probe),
                         env, rs, cmp
             error       the EXACT outcome of the record: null (no error allowed) or {"identifier": ..., "top": ...}, the error the record
                         must carry (identifier and top stack frame must both match; the message is not compared). The table EXPECT_ERROR is
                         taken from trial run 2 (50722355002): 28 records end in an error on purpose or by a GraphVar fact; every other record
                         must carry none. Spec P2-08 section 0.3 and 11.1 for the degenerate inputs
             outputs     true: the record must hold a non-empty `outputs` (unless it carries an allowed error)
             n           (job records only) the node count of the job's set: a job record with outputs.res == 1 and n >= 2 must show
                         notes.counts[2] > 0 (the null-model and evaluation wrappers were engaged)
             blobs       (only when true) the record must name at least one blob file: an rs case whose permutation has more than 4,096
                         words, and a job or np record of a set with n > 64 (an array of more than 4,096 words); every blob file is checked
                         to have 8 bytes x prod(size) (the driver writes binary64)
             nested      (only when set) the saved-file errors this record must carry below its top level (T3): a list of
                         {field, name, identifier} (notes.<field> is the list of saved files, `name` the file, `identifier` its load error); every
                         entry must appear, no other nested fault is allowed. Only 3 of the 4 hz records (hz-gc1-L, hz-gc2-L, hz-gc2-N) carry entries, from GraphVar's Modules text export (ruling 7)
             optional_if_error_of   (only when set) the record may be absent when that other case carries an error: the permutation test of a
                         second threshold is not run after the first one stopped
"""
import json
import os
import random
import struct
import sys

J = 20267208          # the job seed of the trial (the real kits use 20261221: a trial shares no seed with a registered run)
ID = 'tr-'            # every case id of the trial starts with this (the real kits' ids never do)
SET = 'tr_'           # every set name too (a set name is a MATLAB field name of the kit, so no hyphen)
BIG = 4100            # an rs case with this many words writes a blob file (the driver's limit is 4,096 words)

W = []                # words
sets = {}

PARTS_BY_GROUP = {
    'a': ['env', 'rs', 'cmp', 'g1', 'g1m', 'g1g', 'g1i', 'g1r', 'g1f', 'g1d', 'conf'],
    'b': ['g2', 'np', 'g3', 'z', 'hz'],
    'c': ['np1k', 'big1', 'big4'],
    'd': ['big2', 'big3'],
}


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


def block_graph(rs, n, k, pin=0.8, pout=0.1, signed=False, comp=0, iso=0, pend=False):
    """a symmetric weighted graph with k planted blocks (sizes as equal as possible), weights in (0, 1); signed: some weights negative;
    comp: nodes of the last `comp` blocks are cut off from the rest; iso: the last `iso` nodes have no edge; pend: the last node has one
    edge only, to node 0"""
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
            if pend and j == n - 1:
                continue
            if cut:
                continue
            p = pin if same else pout
            if rs.random() < p:
                w = 0.4 + 0.6 * rs.random() if same else 0.3 * rs.random()
                if signed and rs.random() < 0.25:
                    w = -w
                M[i][j] = w
                M[j][i] = w
    if pend and n > 1:
        w = 0.3 + 0.4 * rs.random()
        M[0][n - 1] = w
        M[n - 1][0] = w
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
    name = SET + name
    sets[name] = {'n': n, 'subjects': [{'name': '%s%03d' % (prefix, i + 1), 'off': put(M), 'nwin': 0} for i, M in enumerate(mats)]}


def add_dyn_set(name, n, nsub, nwin, rs):
    subs = []
    for i in range(nsub):
        off = len(W)
        for _w in range(nwin):
            put(block_graph(rs, n, 3))
        subs.append({'name': 's%03d' % (i + 1), 'off': off, 'nwin': nwin})
    sets[SET + name] = {'n': n, 'subjects': subs}


def rsfor(tag):
    """a stream per set, seeded from the tag; the base differs from the real kit's (208000), so no stream is shared"""
    return random.Random(7208000 + sum(ord(c) * (i + 3) for i, c in enumerate(tag)))


jobs = []


def job(jid, part, **kw):
    d = {'id': ID + jid, 'part': part, 'arm': 'G', 'kind': 'gc1', 'algo': 1, 'gamma': 1, 'thr': [0], 'thrType': 4, 'wAdj': 0, 'mask': [],
         'doRandom': 0, 'nRandom': 0, 'randFn': 'null_model_und_sign', 'labels': [], 'omit': [], 'field': 'grp', 'selField': 'grp',
         'np': None, 'signed': 0, 'hz': 0}
    d.update(kw)
    for key in ('set', 'set2'):
        if key in d:
            d[key] = SET + d[key]
    jobs.append(d)
    return d


def npd(nperm, zh=1, mv=1, core='G', negz=0):
    return {'nperm': nperm, 'doZh': zh, 'doMInVIn': mv, 'core': core, 'negz': negz}


def lab(a, b, x='A', y='B'):
    return [x] * a + [y] * b


# The EXACT outcome of every record that ends in an error (T1): the identifier and the top stack frame of the error GraphVar or MATLAB
# raised there, taken from trial run 2 (50722355002, commit a61253e; the same on every approved draw of its group). Every other record
# must carry no error. A record in this table MUST carry exactly this error: none, or another identifier or top frame, fails the trial.
# Keys are the case id without the `tr-` prefix (a job id, "<job id>-np<k>" for the permutation test of a job, or a cmp case id).
# Spec P2-08 section 0.3 and 11.1 for the degenerate inputs; the two numeric-label cases and the nperm = 1 cases are GraphVar facts that
# the trial found (couldNotReadFile: GraphVar names the group files with char(1) for a numeric label; subsassigndimmismatch: nperm 1).
NSD, NOT_SCALAR = 'MATLAB:getReshapeDims:notSameNumel', 'MATLAB:NonScalarInput'
NO_OUTPUT = 'MATLAB:unassignedOutputs'
EXPECT_ERROR = {}


# T3 allows exactly these saved-file errors below the top level of a record (ruling 7 of the lead, 21 Dec 2026): collect_dir reads GraphVar's
# Modules text export (*_Modules_GroupCommunity_0.txt, ragged rows) with MATLAB's load, which cannot parse it. A known recording gap; the real
# run stays on the frozen driver bytes and its raw-byte capture is queued for the next battery. Keys: the hz record's case id without `tr-`.
# Each entry must appear in that record, with this field, file name and identifier; any other nested fault fails the trial.
LOAD_RAGGED = 'MATLAB:load:numColumnsNotSame'
EXPECT_NESTED = {
    'hz-gc1-L-hz': [('files_group', 'All_subjects_Modules_GroupCommunity_0.txt')],
    'hz-gc2-L-hz': [('files_group', 'A_Modules_GroupCommunity_0.txt'), ('files_group', 'B_Modules_GroupCommunity_0.txt')],
    'hz-gc2-N-hz': [('files_group', 'A_Modules_GroupCommunity_0.txt'), ('files_group', 'B_Modules_GroupCommunity_0.txt')],
}


def expect_error(ids, identifier, top):
    for i in ([ids] if isinstance(ids, str) else ids):
        assert ID + i not in EXPECT_ERROR, i
        EXPECT_ERROR[ID + i] = {'identifier': identifier, 'top': top}


expect_error(['sh-L-n0-s1', 'sh-L-n0-s2', 'sh-N-n0-s1', 'sh-N-n0-s2'], NOT_SCALAR, 'dummyvar:82')
expect_error(['sh-L-n1-s1', 'sh-L-n1-s2', 'sh-N-n1-s1', 'sh-N-n1-s2', 'fix-n1-E', 'fix-n1N-E'], NSD, 'dummyvar:79')
expect_error(['gam-L-1000', 'gam-L-1000000000000p0', 'gam-L-nan', 'edl-L'], NO_OUTPUT, 'p208_call:61')
expect_error('sgn-L-w0', '', 'community_louvain:113')                       # an error with no identifier
expect_error(['dyn-L', 'dyn-N'], 'MATLAB:nonLogicalConditional', 'dummyvar:29')
expect_error('g2-absent-L', 'MATLAB:badsubscript', 'GroupCommunity:336')
expect_error('g2-single-L', 'MATLAB:badsubscript', 'GroupCommunity:337')
expect_error('g2-rnd-L', 'MATLAB:minrhs', 'modularity_group_Louvain:19')
expect_error(['g2-num-L-np1', 'g2-num-N-np1'], 'MATLAB:load:couldNotReadFile', 'run_np2:584')
expect_error('g2-thr2-L-np1', 'MATLAB:load:couldNotReadFile', 'GroupCommunity_nonpar_Q:7')
expect_error(['np-L-bad0-np1', 'np-L-badm1-np1'], 'MATLAB:save:varNotFound', 'GroupCommunity_nonpar_Q:44')
expect_error('np-L-n1-np1', 'MATLAB:subsassigndimmismatch', 'GroupCommunity_nonpar_Q:102')
expect_error('np-N-n1-np1', 'MATLAB:subsassigndimmismatch', 'GroupCommunity_nonpar_Q:103')
expect_error('empty-b', 'MATLAB:UndefinedFunction', 'Compare_communities:19')   # the cmp case with an empty second partition


def reset():
    """the words, sets and jobs of the next kit (the returned kit keeps its own objects)"""
    global W, sets, jobs
    W, sets, jobs = [], {}, []


def build():
    # ------------------------------------------------------------------ sets
    for n, k in ((0, 1), (1, 1), (2, 1), (5, 2), (9, 3)):
        rs = rsfor('tb%d' % n)
        mats = []
        for s in range(3):
            if n == 1:
                M = [[0.5]]
            elif n == 2:
                M = [[0.0, 0.29 + 0.11 * s], [0.29 + 0.11 * s, 0.0]]
            else:
                M = block_graph(rs, n, k)
            mats.append(M)
        add_set('b%d' % n, mats)
    rs = rsfor('x9'); add_set('x9', [block_graph(rs, 9, 3) for _ in range(12)])
    rs = rsfor('x14'); add_set('x14', [block_graph(rs, 14, 4) for _ in range(10)])
    rs = rsfor('b20'); add_set('b20', [block_graph(rs, 20, 4, pin=0.6, pout=0.05) for _ in range(4)])
    # n = 70: a 70 x 70 matrix has 4,900 words, more than the 4,096 the driver keeps inline, so what GraphVar writes for these jobs can reach
    # the blob files (every blob name must then start with its case id)
    rs = rsfor('b70'); add_set('b70', [block_graph(rs, 70, 5, pin=0.5, pout=0.04) for _ in range(4)])
    rs = rsfor('sgn9'); add_set('sgn9', [block_graph(rs, 9, 3, signed=True) for _ in range(3)])
    rs = rsfor('dis9'); add_set('dis9', [block_graph(rs, 9, 3, comp=1) for _ in range(3)])
    rs = rsfor('iso9'); add_set('iso9', [block_graph(rs, 9, 3, iso=2) for _ in range(3)])
    rs = rsfor('pend9'); add_set('pend9', [block_graph(rs, 9, 2, pend=True) for _ in range(3)])
    add_set('tie9', [clique_graph(9, 3) for _ in range(3)])
    add_set('cmp9', [complete_graph(9) for _ in range(3)])
    add_set('edl9', [zeros(9) for _ in range(3)])
    # two groups: the first four subjects have 3 blocks, the next four 4 blocks
    rs = rsfor('grp9')
    g9 = [block_graph(rs, 9, 3) for _ in range(4)] + [block_graph(rs, 9, 4) for _ in range(4)]
    add_set('grp9', g9)
    add_set('zgrp9', [negzero(M) for M in g9])
    rs = rsfor('zb9'); zb = [block_graph(rs, 9, 3) for _ in range(3)]
    add_set('zb9', [negzero(M) for M in zb])
    add_set('eb9', zb)
    # pre-calculated groups (GC3): A four subjects with 3 blocks, B three subjects with 4 blocks, C one subject
    rs = rsfor('pA'); add_set('pA', [block_graph(rs, 9, 3) for _ in range(4)], 'a')
    rs = rsfor('pB'); add_set('pB', [block_graph(rs, 9, 4) for _ in range(3)], 'b')
    rs = rsfor('pC'); add_set('pC', [block_graph(rs, 9, 4) for _ in range(1)], 'c')
    rs = rsfor('dyn6'); add_dyn_set('dyn6', 6, 2, 3, rs)
    # the big parts, at n = 24
    rs = rsfor('big24'); add_set('big24', [block_graph(rs, 24, 4, pin=0.5, pout=0.05) for _ in range(4)])
    rs = rsfor('bigs24'); add_set('bigs24', [block_graph(rs, 24, 4, pin=0.5, pout=0.05, signed=True)])

    # ------------------------------------------------------------------ part g1: GC1, All subjects (job path)
    for algo, an in ((1, 'L'), (0, 'N')):
        for n in (0, 1, 2, 5, 9):
            for ns in (1, 2):
                job('sh-%s-n%d-s%d' % (an, n, ns), 'g1', set='b%d' % n, nsub=ns, algo=algo)
    # ---- g1m: more subjects, larger n
    job('many-L-n9-s12', 'g1m', set='x9', nsub=12, algo=1)
    job('many-N-n9-s12', 'g1m', set='x9', nsub=12, algo=0)
    job('many-L-n14-s10', 'g1m', set='x14', nsub=10, algo=1)
    job('sh-L-n20-s3', 'g1m', set='b20', nsub=3, algo=1)
    job('sh-N-n20-s2', 'g1m', set='b20', nsub=2, algo=0)
    job('g2-n20-L', 'g1m', kind='gc2', set='b20', nsub=4, algo=1, labels=lab(2, 2), np=npd(2))
    job('sh-L-n70-s2', 'g1m', set='b70', nsub=2, algo=1)
    job('g2-n70-L', 'g1m', kind='gc2', set='b70', nsub=4, algo=1, labels=lab(2, 2), np=npd(2))
    # ---- g1g: GC4, the resolution (Louvain); the Newman job ignores it
    for g in (0, 0.25, 0.5, 2, 4, 1000, 1e12, 'nan', -1):
        job('gam-L-%s' % str(g).replace('.', 'p'), 'g1g', set='b9', nsub=2, algo=1, gamma=g)
    job('gam-N-3', 'g1g', set='b9', nsub=2, algo=0, gamma=3)
    # ---- g1i: inputs
    for algo, an in ((1, 'L'), (0, 'N')):
        for wadj in (0, 1, 2):
            job('sgn-%s-w%d' % (an, wadj), 'g1i', set='sgn9', nsub=3, algo=algo, wAdj=wadj, signed=1)
        job('dis-%s' % an, 'g1i', set='dis9', nsub=3, algo=algo)
        job('iso-%s' % an, 'g1i', set='iso9', nsub=3, algo=algo)       # isolated nodes: singleton communities
        job('pend-%s' % an, 'g1i', set='pend9', nsub=3, algo=algo)     # a pendant node: a singleton community after a split
        job('tie-%s' % an, 'g1i', set='tie9', nsub=3, algo=algo)
        job('cmp-%s' % an, 'g1i', set='cmp9', nsub=3, algo=algo)
        job('edl-%s' % an, 'g1i', set='edl9', nsub=3, algo=algo)
        job('thp-%s' % an, 'g1i', set='b9', nsub=3, algo=algo, thr=[0.3, 0.6], thrType=1)
        job('mask-%s' % an, 'g1i', set='b9', nsub=3, algo=algo, mask=[3, 8])
    job('tha-L', 'g1i', set='b9', nsub=3, algo=1, thr=[0.2], thrType=2)
    # ---- g1r: random networks (doRandom): GraphVar's group step (arm G) and the engine's core (arm E)
    for algo, an in ((1, 'L'), (0, 'N')):
        job('rnd-%s-G' % an, 'g1r', set='b9', nsub=2, algo=algo, doRandom=1, nRandom=2, arm='G')
        job('rnd-%s-E' % an, 'g1r', set='b9', nsub=2, algo=algo, doRandom=1, nRandom=2, arm='E')
    job('rnd-L-otherfn', 'g1r', set='b9', nsub=2, algo=1, doRandom=1, nRandom=2, randFn='randmio_und', arm='G')
    # ---- g1f: signed with the engine's objective, and the bug cases for the engine's core (arm E)
    job('sgn-L-E', 'g1i', set='sgn9', nsub=3, algo=1, wAdj=0, signed=1, arm='E')
    for nm, st, ns, algo, gam in (('n1', 'b1', 2, 1, 1), ('gam1e3', 'b9', 2, 1, 1000), ('edl', 'edl9', 2, 1, 1), ('edlN', 'edl9', 2, 0, 1),
                                  ('n1N', 'b1', 2, 0, 1), ('n2', 'b2', 2, 1, 1), ('gam1e12', 'b9', 2, 1, 1e12)):
        job('fix-%s-E' % nm, 'g1f', set=st, nsub=ns, algo=algo, gamma=gam, arm='E')
    # ---- g1d: dynamic subjects (documentation): n = 6, 2 subjects x 3 windows, both algorithms
    for algo, an in ((1, 'L'), (0, 'N')):
        job('dyn-%s' % an, 'g1d', kind='gc1dyn', set='dyn6', nsub=2, algo=algo)
    # ------------------------------------------------------------------ part g2: GC2, Two groups, then the permutation test
    G2 = [('eq', lab(4, 4)), ('uneq', lab(5, 3)), ('one', lab(1, 3)), ('one11', lab(1, 1)), ('three', lab(3, 3) + ['C']),
          ('num', [1] * 4 + [2] * 4), ('prefix', lab(3, 3, 'A', 'AB'))]
    for algo, an in ((1, 'L'), (0, 'N')):
        for tag, lb in G2:
            job('g2-%s-%s' % (tag, an), 'g2', kind='gc2', set='grp9', nsub=len(lb), algo=algo, labels=lb, np=npd(3))
    job('g2-absent-L', 'g2', kind='gc2', set='grp9', nsub=8, algo=1, labels=lab(4, 4), selField='zzz')
    job('g2-single-L', 'g2', kind='gc2', set='grp9', nsub=4, algo=1, labels=['A'] * 4)
    job('g2-missing-L', 'g2', kind='gc2', set='grp9', nsub=8, algo=1, labels=lab(4, 4), omit=[3], np=npd(3))
    job('g2-rnd-L', 'g2', kind='gc2', set='grp9', nsub=8, algo=1, labels=lab(4, 4), doRandom=1, nRandom=2)
    job('g2-gam2-L', 'g2', kind='gc2', set='grp9', nsub=8, algo=1, gamma=2, labels=lab(4, 4), np=npd(3))
    job('g2-thr2-L', 'g2', kind='gc2', set='grp9', nsub=8, algo=1, thr=[0.3, 0.6], thrType=1, labels=lab(4, 4), np=npd(2))
    # the permutation test: nperm sweep and the two boxes (Louvain and Newman, equal groups); nperm 100 as in the real part np (gap A)
    for algo, an in ((1, 'L'), (0, 'N')):
        for npm in (1, 2, 3, 10, 100):
            job('np-%s-n%d' % (an, npm), 'np', kind='gc2', set='grp9', nsub=8, algo=algo, labels=lab(4, 4), np=npd(npm))
        for zh, mv in ((0, 0), (1, 0), (0, 1)):
            job('np-%s-z%dv%d' % (an, zh, mv), 'np', kind='gc2', set='grp9', nsub=8, algo=algo, labels=lab(4, 4), np=npd(3, zh, mv))
    for npm in (0, -1, 2.5):
        jid = 'np-L-bad%s' % str(npm).replace('-', 'm').replace('.', 'p')
        job(jid, 'np', kind='gc2', set='grp9', nsub=8, algo=1, labels=lab(4, 4), np=npd(npm))
    # the engine's permutation core (arm E, the fixes on)
    for algo, an in ((1, 'L'), (0, 'N')):
        job('npE-%s-n3' % an, 'np', kind='gc2', set='grp9', nsub=8, algo=algo, labels=lab(4, 4), arm='E', np=npd(3, core='E'))
        job('npE-%s-uneq' % an, 'np', kind='gc2', set='grp9', nsub=8, algo=algo, labels=lab(5, 3), arm='E', np=npd(3, core='E'))
    # ------------------------------------------------------------------ part g3: GC3, pre-calculated groups (two GC1 jobs, then the test)
    for algo, an in ((1, 'L'), (0, 'N')):
        job('g3-%s-AB' % an, 'g3', kind='gc3', set='pA', set2='pB', nsub=4, nsub2=3, algo=algo, np=npd(3))
        job('g3-%s-AC' % an, 'g3', kind='gc3', set='pA', set2='pC', nsub=4, nsub2=1, algo=algo, np=npd(3))
    job('g3-L-AB-n6', 'g3', kind='gc3', set='pA', set2='pB', nsub=4, nsub2=3, algo=1, np=npd(6))
    # ------------------------------------------------------------------ part z: Z/E pairs, one pair per item (a Z job and its E control)
    for s, tag in (('zb9', 'Z'), ('eb9', 'E')):
        for algo, an in ((1, 'L'), (0, 'N')):
            job('z-gc1-%s-%s' % (an, tag), 'z', set=s, nsub=3, algo=algo)
        job('z-gc4-L-%s' % tag, 'z', set=s, nsub=3, algo=1, gamma=2)
    for s, tag in (('zgrp9', 'Z'), ('grp9', 'E')):
        job('z-gc2-L-%s' % tag, 'z', kind='gc2', set=s, nsub=8, algo=1, labels=lab(4, 4), np=npd(3))
    for tag, ng in (('Z', 1), ('E', 0)):
        job('z-gc3-L-%s' % tag, 'z', kind='gc3', set='pA', set2='pB', nsub=4, nsub2=3, algo=1, np=npd(3, negz=ng))
    # ------------------------------------------------------------------ part hz: the Plot_HZ window run with display-only stubs (a probe)
    job('hz-gc1-L', 'hz', kind='gc1', set='b9', nsub=2, algo=1, hz=1)
    job('hz-gc2-L', 'hz', kind='gc2', set='grp9', nsub=8, algo=1, labels=lab(4, 4), hz=1, np=npd(2))
    job('hz-gc3-L', 'hz', kind='gc3', set='pA', set2='pB', nsub=4, nsub2=3, algo=1, hz=1, np=npd(2))
    job('hz-gc2-N', 'hz', kind='gc2', set='grp9', nsub=8, algo=0, labels=lab(3, 5), hz=1, np=npd(2))
    # ------------------------------------------------------------------ the permutation test with more permutations (part np1k): n20, and
    # nperm 1000 as in the real part np1k (gap A: the real np-L-n1000 and np-N-n1000, equal groups; here the same set grp9 as the other np jobs)
    for algo, an in ((1, 'L'), (0, 'N')):
        for npm in (20, 1000):
            job('np-%s-n%d' % (an, npm), 'np1k', kind='gc2', set='grp9', nsub=8, algo=algo, labels=lab(4, 4), np=npd(npm))
    # ------------------------------------------------------------------ the big parts, at n = 24 (one part each)
    job('big1-L', 'big1', set='big24', nsub=1, algo=1)
    job('big2-N', 'big2', set='big24', nsub=2, algo=0)
    job('big3-L', 'big3', kind='gc2', set='big24', nsub=4, algo=1, labels=lab(2, 2), np=npd(2))
    job('big4-L-sgn', 'big4', set='bigs24', nsub=1, algo=1, wAdj=0, signed=1, arm='E')

    # ------------------------------------------------------------------ direct calls
    # Partitions: the same shapes as the real kit's fixed pairs (one node, identical, permuted labels, a size tie, a gap in the labels, a
    # singleton partition, an empty or a shorter second partition, a zero label), on other lengths and labels, so that no pair and no
    # partition is one a registered run also uses.
    rsx = rsfor('cmp')
    cmpc = [('one', [2], [3]), ('one-mod', [1] * 7, [1] * 7), ('ident', [1, 1, 2, 2, 3, 3, 4, 4], [1, 1, 2, 2, 3, 3, 4, 4]),
            ('perm', [1, 1, 2, 2, 3, 3, 4, 4], [3, 3, 4, 4, 1, 1, 2, 2]), ('sizetie', [1, 1, 2, 2, 3, 3, 4, 4], [1, 2, 1, 2, 1, 2, 1, 2]),
            ('uneq-m', [1, 1, 1, 2, 2, 3, 3], [1, 2, 2, 2, 2, 2, 1]), ('gap', [1, 1, 3, 3, 3, 1, 1], [1, 2, 2, 1, 2, 1, 2]),
            ('gap2', [1, 1, 3, 3, 3, 1, 1], [2, 2, 5, 5, 5, 2, 2]), ('single', [1, 2, 3, 4, 5], [1, 1, 2, 2, 2]),
            ('single2', [1, 2, 3, 4, 5], [5, 4, 3, 2, 1]), ('empty-b', [1, 2, 3], []), ('len-mismatch', [1, 1, 2, 2, 2], [1, 2, 2, 2]),
            ('zero-label', [0, 1, 1, 2], [1, 1, 2, 3])]
    for i, (n, ma, mb) in enumerate([(3, 2, 2), (7, 2, 3), (9, 3, 3), (9, 9, 3), (20, 4, 4), (31, 6, 9), (9, 1, 5)]):
        a = [1 + rsx.randrange(ma) for _ in range(n)]
        b = [1 + rsx.randrange(mb) for _ in range(n)]
        cmpc.append(('rnd%02d-n%d' % (i, n), a, b))
    # randsample cases: seeds far from the real kits' (they use 1000 s + c, 77 + s and 5000 s + c); the last case has BIG words, so it writes blobs
    rsc = [1, 2, 3, 5, 8, 13, 41, 100]
    rs_cases = [{'id': ID + 'rs-c%d-s%d' % (c, s), 'c': c, 'seed': 400000 + 1000 * s + c} for c in rsc for s in (1, 2)] + \
               [{'id': ID + 'rs-c0-s1', 'c': 0, 'seed': 400991}, {'id': ID + 'rs-c%d-s1' % BIG, 'c': BIG, 'seed': 401000 + BIG}]
    return {'J': J, 'sets': sets, 'jobs': jobs, 'cmp': [{'id': ID + c[0], 'a': c[1], 'b': c[2]} for c in cmpc], 'rs': rs_cases}


def build_conf():
    """the kit of part conf (the format of tools/gen_p208_conf.py, the part of every job is "conf"): a few randsample cases, and two jobs
    of GraphVar's own random-network box (arm G), nRandom 4 with Louvain and nRandom 6 with Newman, on small made-up sets"""
    rs = rsfor('cfa'); add_set('cfa', [block_graph(rs, 10, 3) for _ in range(3)])
    rs = rsfor('cfb'); add_set('cfb', [block_graph(rs, 12, 3) for _ in range(2)])
    job('cf-pf4-L', 'conf', set='cfa', nsub=3, algo=1, doRandom=1, nRandom=4, arm='G')
    job('cf-pf6-N', 'conf', set='cfb', nsub=2, algo=0, doRandom=1, nRandom=6, arm='G')
    pops = [2, 5, 10, 21, BIG + 1]
    cases = [{'id': ID + 'cf-rs-c%d-s%d' % (c, s), 'c': c, 'seed': 600000 + 1000 * s + c} for c in pops[:-1] for s in (1, 2)] + \
            [{'id': ID + 'cf-rs-c%d-s1' % pops[-1], 'c': pops[-1], 'seed': 601000 + pops[-1]}]
    return {'J': J, 'sets': sets, 'jobs': jobs, 'cmp': [], 'rs': cases}


def rec(kind, case=None, outputs=False, optional_if_error_of=None, blobs=False, n=None):
    """one expected record. error: the exact error the record must carry (EXPECT_ERROR) or null for none allowed; n (job records only):
    the node count of the job's set, for the wrapper rule (T4); blobs: the record names at least one blob file (T2)"""
    d = {'kind': kind, 'error': EXPECT_ERROR.get(case), 'outputs': bool(outputs)}
    if n is not None:
        d['n'] = n
    if blobs and d['error'] is None:
        d['blobs'] = True
    if optional_if_error_of:
        d['optional_if_error_of'] = optional_if_error_of
    if case and case.startswith(ID) and case[len(ID):] in EXPECT_NESTED:
        d['nested'] = [{'field': f, 'name': n, 'identifier': LOAD_RAGGED} for f, n in EXPECT_NESTED[case[len(ID):]]]
    return d


def big(n):
    """a 70 x 70 matrix has 4,900 words, more than the 4,096 the driver keeps inline: GraphVar's files for such a set go to blob files"""
    return n * n > 4096


def rs_records(parts, d):
    for c in d['rs']:
        parts['conf' if c['id'].startswith(ID + 'cf-') else 'rs'][c['id']] = rec('rs', c['id'], outputs=True, blobs=c['c'] > 4096)


def job_records(parts, d):
    """the records of the jobs of one kit, by the driver's own control flow (run_chain, run_np2, run_gc3, hz_call). A record that depends
    on a job that stops on purpose (its exact error is in EXPECT_ERROR) is optional when that job carries its error."""
    for jb in d['jobs']:
        out = parts[jb['part']]
        jid, kind = jb['id'], jb['kind']
        n = d['sets'][jb['set']]['n']
        job_err = jid in EXPECT_ERROR
        out[jid + '-begin'] = rec('begin')
        out[jid] = rec('job', jid, outputs=True, n=n, blobs=big(n))
        dep = jid if job_err else None           # a record that follows a job that stops is optional when it stops
        if jb['hz'] == 1 and kind != 'gc3':
            out[jid + '-hz-begin'] = rec('begin', optional_if_error_of=dep)
            out[jid + '-hz'] = rec('hz', jid + '-hz', optional_if_error_of=dep)
        elif kind == 'gc2' and jb['np']:
            thr = jb['thr']
            nthr = 1 if sum(thr) == 0 else len(thr)
            prev = dep
            for it in range(1, nthr + 1):
                case = '%s-np%d' % (jid, it)
                out[case + '-begin'] = rec('begin', optional_if_error_of=prev)
                out[case] = rec('np', case, outputs=jb['np']['core'] == 'E', optional_if_error_of=prev, blobs=big(n))
                prev = case if case in EXPECT_ERROR else prev
        elif kind == 'gc3':
            n2 = d['sets'][jb['set2']]['n']
            out[jid + '-B'] = rec('job', jid + '-B', outputs=True, optional_if_error_of=dep, n=n2, blobs=big(n2))
            if jb['hz'] == 1:
                out[jid + '-hz-begin'] = rec('begin', optional_if_error_of=dep)
                out[jid + '-hz'] = rec('hz', jid + '-hz', optional_if_error_of=dep)
            else:
                out[jid + '-np-begin'] = rec('begin', optional_if_error_of=dep)
                out[jid + '-np'] = rec('np', jid + '-np', outputs=jb['np']['core'] == 'E', optional_if_error_of=dep)


def expected(d, conf):
    """TRIAL_EXPECT.json from the two kits: the records drivers/ref_p208.m writes for them. Part conf writes its rs records first, then its jobs."""
    parts = {p: {} for g in PARTS_BY_GROUP.values() for p in g}
    parts['env'] = {'p208-env': rec('env'), 'p208-env-logged': rec('env')}
    rs_records(parts, d)
    rs_records(parts, conf)
    for c in d['cmp']:
        parts['cmp'][c['id']] = rec('cmp', c['id'], outputs=True)
    job_records(parts, d)
    job_records(parts, conf)
    cases = {c for part in parts.values() for c in part}
    stray = sorted(set(EXPECT_ERROR) - cases)
    assert not stray, 'EXPECT_ERROR names a case no record has: %s' % stray
    nested = {c for part in parts.values() for c, r in part.items() if r.get('nested')}
    assert nested == {ID + k for k in EXPECT_NESTED}, 'EXPECT_NESTED names a case no record has: %s' % sorted(set(EXPECT_NESTED))
    groups = {g: list(ps) for g, ps in PARTS_BY_GROUP.items()}
    scale = [jb['id'] for jb in d['jobs'] if jb['np'] and jb['np']['nperm'] >= 100]       # the real run's nperm 100 and 1000 (gap A)
    return {'kit': 'p208-trial', 'driver': 'drivers/ref_p208.m', 'groups': groups, 'scale': scale,
            'parts': {p: parts[p] for g in groups.values() for p in g}}


def write_kit(out, name, d):
    with open(os.path.join(out, name + '.bin'), 'wb') as f:
        f.write(b''.join(struct.pack('>d', x) for x in W))
    with open(os.path.join(out, name + '.json'), 'w') as f:
        json.dump(d, f, sort_keys=True, separators=(',', ':'))
        f.write('\n')


def kits():
    """(main kit, its words, conf kit, its words); each kit is built from empty state"""
    reset()
    d = build()
    words = W
    reset()
    conf = build_conf()
    return d, words, conf, W


def main(out):
    global W
    os.makedirs(out, exist_ok=True)
    d, words, conf, conf_words = kits()
    W = words
    write_kit(out, 'p208_in', d)
    W = conf_words
    write_kit(out, 'p208_conf_in', conf)
    with open(os.path.join(out, 'TRIAL_EXPECT.json'), 'w') as f:
        json.dump(expected(d, conf), f, indent=1)
        f.write('\n')
    print('trial kit: jobs %d, sets %d, words %d, cmp %d, rs %d; conf: jobs %d, sets %d, words %d, rs %d'
          % (len(d['jobs']), len(d['sets']), len(words), len(d['cmp']), len(d['rs']), len(conf['jobs']), len(conf['sets']), len(conf_words),
             len(conf['rs'])))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: gen_p208_trial.py OUT_DIR')
    main(sys.argv[1])
