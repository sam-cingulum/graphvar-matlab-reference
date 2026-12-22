#!/usr/bin/env python3
"""P2-08 RUN 6 kit (tools/gen_p208_run6.py): the inputs of the run-6 battery (.github/workflows/ref-p208-run6.yml, drivers/ref_p208_run6.m).

usage: python3 -I -B gen_p208_run6.py OUT_DIR [--gen DIR]
  --gen DIR    the folder holding tools/gen_p208.py (default: this file's folder). Its sha256 must be GEN_SHA. It does not change the output.

Writes OUT_DIR/p208_run6_in.json and OUT_DIR/p208_run6_in.bin in the format of tools/gen_p208.py (same field names, same word layout: every
matrix entry a big-endian binary64 word, column-major), plus:
  subject:  n             its own region count (the set's n is the largest of them)
            poff, pn      word offset and size of its p-value matrix; pn 0: it has none
  job:      recW          1: the matrix recorder is on
            noP           1: the p-value matrix is not written although the set has one
            thrEmpty      1: the threshold list is empty (1-by-0)
            mask2         GC3: the region mask of the second folder (the first takes mask)
            regionNames   the region names handed to the plot step (absent: R1, R2, ...)
            row_ids, row_labels   GC2: the sheet's rows, in the order they are written, as exact text (absent: one row per subject from
                          labels). In a job of part sh6 `labels` is empty: the rows are the only source.
Each job has recW, noP and thrEmpty; the other new job fields only where a job uses them. The defaults of the older fields are
gen_p208.job()'s. The JSON is written with allow_nan=False; NaN and -0 occur only as words in the .bin.

Streams: random.Random(10208000 + sum(ord(c) * (i + 17))) per tag (rsfor6). A set's tag is its name. LETTER adds a letter to the tag of a
set; if a check of build() on a set fails, the next letter is taken and the whole set is drawn again, up to j.
Within a set each subject's R is drawn first, then its P. Every subject name has four characters.
Parts: rs6 rb6 as6 th6 rc6 pv6 sh6 (group a), md6 bg6 (group b). Deterministic; synthetic data only. gen_p208.py is not changed.
"""
import hashlib
import json
import math
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GEN_SHA = '4d893e407c059ac5a58872404ba828ebac19bb70f5cb578c6159176f60caf5e1'   # tools/gen_p208.py

J = 20265208
ID = 'run6-'
SET = 'run6_'
KIT = 'p208_run6_in'
LETTERS = ('', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j')
LETTER = {}           # set name -> the letter its stream starts from (absent: none)

G = None
used = {}             # set name -> the letter used


def load_gen(gdir):
    global G
    p = os.path.join(gdir, 'gen_p208.py')
    h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    if h != GEN_SHA:
        sys.exit('STOP: %s has sha256 %s, expected %s' % (p, h, GEN_SHA))
    sys.path.insert(0, gdir)
    import gen_p208
    G = gen_p208


def rsfor6(tag):
    return random.Random(10208000 + sum(ord(c) * (i + 17) for i, c in enumerate(tag)))


# ---------------------------------------------------------------------------------------------------- graphs and p-value matrices
def labels_of(sizes):
    return [k for k, s in enumerate(sizes) for _ in range(s)]


def bg(rs, sizes, pin=0.8, pout=0.1, signed=False, zero_nodes=()):
    """contiguous blocks of the given sizes, in gen_p208.block_graph's draw order; a pair touching a node of zero_nodes (0-based) draws
    nothing"""
    lab = labels_of(sizes)
    n = len(lab)
    z = set(zero_nodes)
    M = G.zeros(n)
    for i in range(n):
        for j in range(i + 1, n):
            if i in z or j in z:
                continue
            same = lab[i] == lab[j]
            if rs.random() < (pin if same else pout):
                w = 0.4 + 0.6 * rs.random() if same else 0.3 * rs.random()
                if signed and rs.random() < 0.25:
                    w = -w
                M[i][j] = w
                M[j][i] = w
    return M


def dirg(rs, sizes, pin=0.8, pout=0.1):
    """the same rule for ordered pairs: only entry (i, j) is set"""
    lab = labels_of(sizes)
    n = len(lab)
    M = G.zeros(n)
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            same = lab[i] == lab[j]
            if rs.random() < (pin if same else pout):
                M[i][j] = 0.4 + 0.6 * rs.random() if same else 0.3 * rs.random()
    return M


def pmat(rs, sizes, scale):
    """a symmetric p-value matrix, diagonal 0: scale * u * u inside a block, u between blocks"""
    lab = labels_of(sizes)
    n = len(lab)
    P = G.zeros(n)
    for i in range(n):
        for j in range(i + 1, n):
            u = rs.random()
            p = scale * u * u if lab[i] == lab[j] else u
            P[i][j] = p
            P[j][i] = p
    return P


def pmat_dir(rs, sizes, scale):
    """the same for ordered pairs"""
    lab = labels_of(sizes)
    n = len(lab)
    P = G.zeros(n)
    for i in range(n):
        for j in range(n):
            if i != j:
                u = rs.random()
                P[i][j] = scale * u * u if lab[i] == lab[j] else u
    return P


def plant(M, i, j, v):
    """both triangles, 1-based nodes"""
    M[i - 1][j - 1] = v
    M[j - 1][i - 1] = v


def copy(M):
    return [r[:] for r in M]


def self_check():
    """bg equals gen_p208.block_graph where both can draw the same graph"""
    for n, k, iso, pin, sg in ((15, 3, 0, 0.8, False), (16, 4, 0, 0.75, True), (14, 2, 2, 0.8, False), (20, 1, 0, 0.6, True)):
        lab = [min(i * k // n, k - 1) for i in range(n)]
        a = G.block_graph(random.Random(1000 + n), n, k, pin=pin, signed=sg, iso=iso)
        b = bg(random.Random(1000 + n), [lab.count(x) for x in range(k)], pin=pin, signed=sg, zero_nodes=range(n - iso, n))
        if a != b:
            sys.exit('STOP: bg differs from block_graph at n %d, k %d' % (n, k))


# ---------------------------------------------------------------------------------------------------- the checks on the inputs
def off_diag(M):
    n = len(M)
    return [M[i][j] for i in range(n) for j in range(n) if i != j]


def count(M, f=lambda x: x != 0):
    return sum(1 for x in off_diag(M) if f(x))


def asym(M):
    n = len(M)
    return any(M[i][j] != M[j][i] for i in range(n) for j in range(i))


def half_up(x):
    return int(math.floor(x + 0.5))


def at_alpha(R, P, a, mask=()):
    """the entries of R off the diagonal whose p is at most a, inside the unmasked nodes"""
    n = len(R)
    keep = [i for i in range(n) if i + 1 not in mask]
    return [[R[i][j] if i != j and P[i][j] <= a else 0.0 for j in keep] for i in keep]


def strongest(M, m):
    """the m largest entries off the diagonal, the rest 0"""
    n = len(M)
    c = sorted((-M[i][j], j, i) for i in range(n) for j in range(n) if i != j and M[i][j] != 0)
    W = G.zeros(n)
    for w, j, i in c[:m]:
        W[i][j] = -w
    return W


def k1(R, P):
    m = half_up(len(R[0]) * (len(R[0]) - 1) * 0.2)
    return all(count(M) > m and asym(strongest(M, m)) for M in R)


def k2(R, P):
    return all(all(x >= 0 and math.copysign(1.0, x) > 0 for r in M for x in r)
               and count(M, lambda x: x >= 0.3) and count(M, lambda x: x >= 0.5) for M in R)


def k3(*cuts):
    return lambda R, P: all(count(at_alpha(r, p, a, m)) for r, p in zip(R, P) for a, m in cuts)


def k3_positive(R, P):
    return all(count(at_alpha(r, p, 0.05), lambda x: x > 0) for r, p in zip(R, P))


def k3_k4(R, P):
    return k3((0.05, ()))(R, P) and all(asym(at_alpha(r, p, 0.05)) for r, p in zip(R, P))


def k5(R, P):
    return all(count(M) // 2 > half_up(len(M) * (len(M) - 1) * p / 2) for M in R for p in (0.1, 0.15))


# ---------------------------------------------------------------------------------------------------- sets
def add(name, R, P=None, names=None, prefix='s'):
    """one set in gen_p208's form with the subjects' own n and p-value matrix"""
    names = names or ['%s%03d' % (prefix, i + 1) for i in range(len(R))]
    if len(names) != len(R) or len(set(names)) != len(R) or any(len(x) != 4 for x in names):
        sys.exit('STOP: subject names of %s' % name)
    subs = []
    for i, M in enumerate(R):
        s = {'name': names[i], 'nwin': 0, 'n': len(M), 'off': G.put(M), 'poff': 0, 'pn': 0}
        if P is not None:
            s['pn'] = len(P[i])
            s['poff'] = G.put(P[i])
        subs.append(s)
    G.sets[name] = {'n': max(len(M) for M in R), 'subjects': subs}


def drawn(name, draw, check=None, edgeless=()):
    """draw(rs) -> (R list, P list or None), again with the next letter until the checks hold"""
    for t in LETTERS[LETTERS.index(LETTER.get(name, '')):]:
        R, P = draw(rsfor6(name + t))
        if all(count(M) or i in edgeless for i, M in enumerate(R)) and (check is None or check(R, P)):
            used[name] = t
            return R, P
    sys.exit('STOP: %s fails its checks with every letter' % name)


def plain(name, sizes_list, check=None, names=None, prefix='s', **kw):
    """a set of bg graphs without p-values"""
    R, _ = drawn(name, lambda rs: ([bg(rs, z, **kw) for z in sizes_list], None), check)
    add(name, R, names=names, prefix=prefix)
    return R


def with_p(name, sizes_list, scale, plants, check, signed=False, pm=None):
    def draw(rs):
        R, P = [], []
        for z in sizes_list:
            R.append(bg(rs, z, signed=signed))
            P.append((pm or pmat)(rs, z, scale))
        plants(R[0], P[0])
        return R, P
    R, P = drawn(name, draw, check)
    return R, P


def bg6_labels():
    lab = ['A'] * 380 + ['B'] * 620
    rsfor6('bg6_lab').shuffle(lab)
    return lab


def make_sets():
    for n in (2, 3):
        add('run6_c%d' % n, [G.complete_graph(n) for _ in range(2)])
    one = G.zeros(2)
    plant(one, 1, 2, 1.0)
    add('run6_x2', [one, G.zeros(2)])
    one = G.zeros(3)
    plant(one, 1, 2, 1.0)
    add('run6_x3', [one, copy(one)])

    R, _ = drawn('run6_a18', lambda rs: ([dirg(rs, z) for z in [[6, 6, 6]] * 3 + [[5, 4, 5, 4]] * 5], None), k1)
    add('run6_a18', R)
    plain('run6_h14', [[5, 5, 4]] * 3, k2)
    plain('run6_g1', [[4, 4, 4]] * 2 + [[5, 5]])
    plain('run6_g2', [[4, 4, 4]] * 3 + [[5, 5]] * 3)
    plain('run6_rA', [[4, 4, 4]] * 4, prefix='a')
    plain('run6_rB', [[5, 5]] * 4, prefix='b')
    plain('run6_mA', [[5, 5, 4]] * 5, prefix='a')
    plain('run6_mB', [[4, 4, 3, 3]] * 4, prefix='b')

    def p16(R, P):
        for i, j, v in ((1, 2, 0.5), (1, 3, 0.6), (1, 4, 0.7), (2, 3, 0.8), (2, 4, 0.9), (3, 4, 0.55)):
            plant(R, i, j, v)
        for i, j, v in ((1, 2, 0.05), (1, 3, math.nextafter(0.05, 1.0)), (1, 4, math.nextafter(0.05, 0.0)), (2, 3, 0.0), (2, 4, 1.0),
                        (3, 4, 0.01)):
            plant(P, i, j, v)
        R[15][15] = 0.9
        P[15][15] = 0.0

    def ps(R, P):
        plant(R, 1, 2, 0.5)
        plant(P, 1, 2, 1e-8)

    def pn(R, P):
        plant(R, 1, 16, -0.0)
        plant(P, 1, 16, 0.0)
        plant(R, 1, 2, -0.5)
        plant(P, 1, 2, 0.0)

    def none(R, P):
        pass

    four = [[4, 4, 4, 4]] * 3
    R16, P16 = with_p('run6_p16', four, 0.06, p16, k3((0.05, ()), (0.01, ()), (0.05, (3, 8))))
    add('run6_p16', R16, P16)
    add('run6_ps', *with_p('run6_ps', four, 1.5e-8, ps, k3((1e-8, ()))))
    add('run6_pn', *with_p('run6_pn', four, 0.06, pn, k3_positive, signed=True))
    Rq, Pq = [copy(M) for M in R16], [copy(M) for M in P16]
    plant(Rq[0], 1, 9, 0.25)
    for i, j in ((1, 2), (5, 6), (1, 9)):
        plant(Pq[0], i, j, math.nan)
    add('run6_pq', Rq, Pq)
    add('run6_pd', *with_p('run6_pd', four, 0.06, none, k3_k4, pm=pmat_dir))
    add('run6_pz', R16, [[r[:15] for r in M[:15]] for M in P16])
    add('run6_pg', *with_p('run6_pg', [[5, 5, 4]] * 3 + [[4, 4, 3, 3]] * 5, 0.06, none, k3((0.05, ()))))

    s12 = plain('run6_s12', [[4, 4, 4]] * 4 + [[3, 3, 3, 3]] * 4)
    add('run6_s12n', s12, names=['0001', '0002', '0003', '0004', '0005', '0006', '0007', '7e00'])
    add('run6_s12x', s12, names=['s001'] + ['%04d' % i for i in range(2, 9)])

    plain('run6_c379', [[120, 60, 55, 45, 40, 34, 25]], pin=0.35, pout=0.02)
    plain('run6_c268', [[40, 34, 30, 28, 25, 22, 20, 18, 16, 14, 12, 9]], pin=0.35, pout=0.02)
    plain('run6_i56', [[5, 5, 5, 5] + [1] * 36] * 3, zero_nodes=range(20, 56))
    add('run6_o12', [G.complete_graph(12) for _ in range(3)])
    plain('run6_t30', [[8, 8, 7, 7]] * 3, k5)
    plain('run6_t24', [[6, 6, 6, 6]] * 4 + [[8, 8, 8]] * 4, k5)
    plain('run6_x40', [[16, 12, 8, 4]] * 3, pin=0.9, pout=0.05)
    plain('run6_x36', [[15, 11, 10]] * 3, pin=0.9, pout=0.05)
    add('run6_x8', [G.clique_graph(8, 2) for _ in range(3)])
    plain('run6_f24', [[5, 5, 5, 5, 4]] * 4 + [[8, 8, 8]] * 4, pin=0.9, pout=0.05)
    plain('run6_fA', [[4, 4, 4, 4, 4]] * 4, prefix='a', pin=0.9, pout=0.05)
    plain('run6_fB', [[7, 7, 6]] * 4, prefix='b', pin=0.9, pout=0.05)
    plain('run6_b1000', [[5, 5] if x == 'A' else [4, 3, 3] for x in bg6_labels()], names=['s%03d' % i for i in range(1000)])


# ---------------------------------------------------------------------------------------------------- jobs
def lab(*runs):
    return [value for value, k in runs for _ in range(k)]


def npt(core):
    return {'nperm': 2, 'doZh': 1, 'doMInVIn': 1, 'core': core, 'negz': 0}


def job(jid, part, **kw):
    kw.setdefault('recW', 0)
    kw.setdefault('noP', 0)
    kw.setdefault('thrEmpty', 0)
    return G.job(ID + jid, part, **kw)


def make_jobs():
    for t in ('c2', 'c3', 'x2', 'x3'):
        for arm in 'EG':
            job('rb-%s-%s' % (t, arm), 'rb6', set=SET + t, nsub=2, algo=1, doRandom=1, nRandom=2, arm=arm)

    for arm in 'EG':
        job('as-gc2-L-' + arm, 'as6', kind='gc2', set='run6_a18', nsub=8, algo=1, thr=[0.2], thrType=1, labels=lab(('A', 3), ('B', 5)),
            arm=arm, np=npt(arm))

    for t, arm, thr in (('neg2', 'G', [-0.3, 0.3]), ('neg3', 'G', [-0.3, 0.3, 0.5]), ('neg3', 'E', [-0.3, 0.3, 0.5]), ('00', 'G', [0, 0]),
                        ('twice', 'G', [0.4, 0.4]), ('once', 'G', [0.4]), ('empty', 'G', [])):
        job('th-%s-%s' % (t, arm), 'th6', set='run6_h14', nsub=3, algo=1, thr=thr, thrType=2, arm=arm, recW=int(arm == 'G'),
            thrEmpty=int(not thr))

    job('rc-gc1-L-G', 'rc6', set='run6_g1', nsub=3, algo=1, recW=1)
    job('rc-gc2-L-G', 'rc6', kind='gc2', set='run6_g2', nsub=6, algo=1, labels=lab(('A', 3), ('B', 3)), hz=1, np=npt('G'), recW=1)
    job('rc-gc3-cnt-L-G', 'rc6', kind='gc3', set='run6_rA', set2='run6_rB', nsub=4, nsub2=4, algo=1, hz=1, np=npt('G'), recW=1)
    pair = dict(kind='gc3', set='run6_mA', set2='run6_mB', nsub=5, nsub2=4, algo=1, mask=[3, 8], mask2=[5, 11])
    for arm in 'EG':
        job('rc-gc3-mask-L-' + arm, 'rc6', arm=arm, np=npt(arm), recW=int(arm == 'G'), **pair)
    job('rc-gc3-mask-hz-L-G', 'rc6', hz=1, np=npt('G'), recW=1, **pair)

    def pv(jid, st, thr, algo=1, **kw):
        kw.setdefault('nsub', 3)
        kw.setdefault('recW', 1)
        job('pv-' + jid, 'pv6', set=st, algo=algo, thr=thr, thrType=3, **kw)
    pv('eq-L-G', 'run6_p16', [0.05])
    pv('eq-L-norec-G', 'run6_p16', [0.05], recW=0)
    pv('two-L-G', 'run6_p16', [0.05, 0.01])
    pv('small-L-G', 'run6_ps', [1e-8])
    pv('asym-L-G', 'run6_pd', [0.05])
    pv('mask-L-G', 'run6_p16', [0.05], mask=[3, 8])
    pv('neg-L-G', 'run6_pn', [0.05], wAdj=2)
    pv('eq-N-G', 'run6_p16', [0.05], algo=0)
    for arm in 'GE':
        pv('gc2-L-' + arm, 'run6_pg', [0.05], kind='gc2', nsub=8, labels=lab(('A', 3), ('B', 5)), arm=arm, np=npt(arm), recW=int(arm == 'G'))
    pv('nan-L-G', 'run6_pq', [0.05])
    pv('miss-L-G', 'run6_p16', [0.05], noP=1)
    pv('size-L-G', 'run6_pz', [0.05])

    s = ['s%03d' % i for i in range(1, 9)]
    ab = lab(('A', 4), ('B', 4))
    for t, st, ids, labels, kw in (
            ('emptytxt', 'run6_s12', s, lab(('A', 3), ('', 2), ('B', 3)), {}),
            ('emptynum', 'run6_s12', s, lab(('1', 3), ('', 2), ('2', 3)), {}),
            ('longid', 'run6_s12', ['s0011'] + s, ['B'] + ab, {}),
            ('tworows', 'run6_s12', s + ['s002'], ab + ['B'], {}),
            ('numid', 'run6_s12n', ['%d' % i for i in range(1, 8)], lab(('A', 3), ('B', 4)), {}),
            ('mixid', 'run6_s12x', ['s001'] + ['%d' % i for i in range(2, 9)], ab, {}),
            ('field', 'run6_s12', s, ab, {'field': 'grp', 'selField': 'gr'})):
        if len(ids) != len(labels):
            sys.exit('STOP: rows of %s' % t)
        job('sh-%s-L-G' % t, 'sh6', kind='gc2', set=st, nsub=8, algo=1, row_ids=ids, row_labels=labels, **kw)

    def md(jid, st, nsub, algo, **kw):
        job('md-' + jid, 'md6', set=st, nsub=nsub, algo=algo, hz=1, **kw)
    md('n379-L', 'run6_c379', 1, 1)
    md('n268-L', 'run6_c268', 1, 1)
    md('many-L', 'run6_i56', 3, 1)
    md('one-L', 'run6_o12', 3, 1)
    md('one-N', 'run6_o12', 3, 0)
    md('thr-p-L', 'run6_t30', 3, 1, thr=[0.15], thrType=1)
    md('thr-p2-L', 'run6_t30', 3, 1, thr=[0.1, 0.15], thrType=1)
    md('thr-a-N', 'run6_t30', 3, 0, thr=[0.25], thrType=2)
    md('gc2-thr-L', 'run6_t24', 8, 1, thr=[0.15], thrType=1, kind='gc2', labels=ab, np=npt('G'))
    md('gc2-thr2-L', 'run6_t24', 8, 1, thr=[0.1, 0.15], thrType=1, kind='gc2', labels=ab, np=npt('G'))
    md('x-gc1-L', 'run6_x40', 3, 1)
    md('x-gc1-N', 'run6_x36', 3, 0, regionNames=['L Area-%d' % k if k % 2 else 'R_Area.%d' % k for k in range(1, 37)])
    md('x-pairs-L', 'run6_x8', 3, 1)
    for an, algo in (('L', 1), ('N', 0)):
        md('x-few-' + an, 'run6_f24', 8, algo, kind='gc2', labels=ab, np=npt('G'))
    md('gc3-few-L', 'run6_fA', 4, 1, kind='gc3', set2='run6_fB', nsub2=4, np=npt('G'))

    labels = bg6_labels()
    rows = [(x['name'], y) for x, y in zip(G.sets['run6_b1000']['subjects'], labels)]
    rsfor6('bg6_rows').shuffle(rows)
    if len(rows) != 1000 or dict(rows) != {x['name']: y for x, y in zip(G.sets['run6_b1000']['subjects'], labels)}:
        sys.exit('STOP: the sheet and the labels of bg6 differ')
    for arm in 'EG':
        job('bg-L-1000-' + arm, 'bg6', kind='gc2', set='run6_b1000', nsub=1000, algo=1, labels=labels, arm=arm, np=npt(arm),
            row_ids=[r[0] for r in rows], row_labels=[r[1] for r in rows])


def direct_calls():
    out = []
    for reps, cs in ((3, (269, 1000, 2000)),
                     (2, (500, 511, 512, 513, 1023, 1024, 1025, 1500, 4095, 4096, 4097, 5000, 10000)),
                     (1, (32767, 32768, 32769, 65535, 65536, 65537, 100000))):
        out += [{'id': ID + 'rs-c%d-s%d' % (c, s), 'c': c, 'seed': 3000000 * s + c} for c in cs for s in range(1, reps + 1)]
    return out


PART_JOBS = {'rb6': 8, 'as6': 2, 'th6': 7, 'rc6': 6, 'pv6': 13, 'sh6': 7, 'md6': 16, 'bg6': 2}


def build():
    del G.W[:]
    G.sets.clear()
    del G.jobs[:]
    used.clear()
    G.J = J
    self_check()
    make_sets()
    make_jobs()
    rs = direct_calls()
    parts = {}
    for jb in G.jobs:
        parts[jb['part']] = parts.get(jb['part'], 0) + 1
        for k in ('set', 'set2'):
            if k in jb and jb[k] not in G.sets:
                sys.exit('STOP: %s names an unknown set' % jb['id'])
        if jb['nsub'] != len(G.sets[jb['set']]['subjects']) or ('set2' in jb and jb['nsub2'] != len(G.sets[jb['set2']]['subjects'])):
            sys.exit('STOP: subject count of %s' % jb['id'])
        if jb['kind'] == 'gc2' and 'row_ids' not in jb and len(jb['labels']) != jb['nsub']:
            sys.exit('STOP: labels of %s' % jb['id'])
    if parts != PART_JOBS or len(set(jb['id'] for jb in G.jobs)) != 61 or len(set(c['id'] for c in rs)) != 42:
        sys.exit('STOP: job counts %s, direct calls %d' % (parts, len(rs)))
    return {'J': J, 'sets': G.sets, 'jobs': G.jobs, 'cmp': [], 'rs': rs, 'kit': 'p208-run6'}, list(G.W)


def write_kit(out, name, d, words):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, name + '.bin'), 'wb') as f:
        f.write(b''.join(struct.pack('>d', x) for x in words))
    with open(os.path.join(out, name + '.json'), 'w') as f:
        json.dump(d, f, sort_keys=True, separators=(',', ':'), allow_nan=False)
        f.write('\n')


def main(argv):
    if len(argv) not in (2, 4) or (len(argv) == 4 and argv[2] != '--gen'):
        sys.exit('usage: gen_p208_run6.py OUT_DIR [--gen DIR]')
    load_gen(argv[3] if len(argv) == 4 else HERE)
    d, words = build()
    write_kit(argv[1], KIT, d, words)
    print('p208-run6: jobs %d, direct calls %d, sets %d, words %d' % (len(d['jobs']), len(d['rs']), len(d['sets']), len(words)))
    print('streams with a letter: %s' % (', '.join('%s %s' % kv for kv in sorted(used.items()) if kv[1]) or 'none'))


if __name__ == '__main__':
    main(sys.argv)
