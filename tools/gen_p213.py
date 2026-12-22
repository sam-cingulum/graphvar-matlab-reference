#!/usr/bin/env python3
"""Inputs of the P2-13 battery (multislice communities). All data are made up. Written from the wording of the P2-13 battery design, sections 2 to 4
and 10. It computes no result and holds no expectation.

usage: gen_p213.py OUTDIR

Writes OUTDIR/p213.json            gh     call sequences for the compiled part: id, part, family, n, sparse, file, start, nodes
                                   cases  windows: name, N, T, seed, file, plan1, plan2 (prescribed communities, empty where the search is real)
                                   runs   calls: id, kit_case, part, standin, stream, keep_b (0 no, 1 in full, 2 as two hashes)
       OUTDIR/<name>.bin           big-endian binary64 words, column-major: T windows of N x N, or n x (number of visits) for a sequence
       OUTDIR/p213_manifest.txt    sha256 and name of every other file

Parts: gh, sp, ms, big are compared with a prediction; side and bad are only recorded.

A sequence hands over the numbering `start`, then node nodes(k) with column k for every k, then asks for the numbering. For sparse = 1 the driver
hands over sparse(column), so a zero word means that the entry is absent.

Data rules. Every random number is one draw of random() from the case's own seed; only + - * / and comparisons are used, and no function of the C
maths library. K classes: int(draw * K).
  weights    each pair of regions is kept with the given density; a kept weight is uniform in [0, 1), or a whole number 1..q divided by d. One draw
             decides, a second gives the weight. Pairs run column by column above the diagonal, window after window. Then every region without an
             edge in a window gets one with the next region (the last with the first), weight by the same rule.
  blocks     regions start in K equal blocks of neighbours. In every window each region redraws its block with probability 0.03. A pair's value is
             0.35 inside a block and 0.05 outside, plus a part of its own that is the same in all windows, plus a part drawn per window, and not
             below 0. Both parts are (u1 + ... + u12 - 6) * 0.12, added from left to right. The largest values are kept, up to the density.
  partition  after the data, from the same draws: every node draws one of K communities; then the S nodes with the smallest of N*T further draws
             become communities of their own. Numbered by first appearance.
A case's stream seeds are 10 * seed + r with r = 1, 2, 3.
"""
import array
import hashlib
import json
import pathlib
import random
import struct
import sys

SEEDS = range(1001, 1100)             # data of this kit; 31 to 49 belong to the probe, 2001 to 2099 to the trial
SKIPPED = [1083]                        # numbers of the range that no case uses
BIG = float(1 << 53)


# ---- data rules ----------------------------------------------------------------------------------------------------------------------------------
def draws(seed):
    return random.Random(seed).random


def by_first_appearance(lab):
    seen = {}
    return [seen.setdefault(c, len(seen) + 1) for c in lab]


def weights(draw, N, T, density, q=0, d=1.0):
    def weight():
        return (1 + int(draw() * q)) / d if q else draw()

    out = []
    for _ in range(T):
        w = array.array('d', bytes(8 * N * N))
        for j in range(N):
            for i in range(j):
                if draw() < density:
                    w[j * N + i] = w[i * N + j] = weight()
        for j in range(N):
            if not any(w[j * N:j * N + N]):
                i = (j + 1) % N
                w[j * N + i] = w[i * N + j] = weight()
        out.append(w)
    return out


def blocks(draw, N, T, K, density):
    lab = [i * K // N for i in range(N)]

    def noise():
        return (draw() + draw() + draw() + draw() + draw() + draw() + draw() + draw() + draw() + draw() + draw() + draw() - 6.0) * 0.12

    own = [[noise() for _ in range(j)] for j in range(N)]
    out = []
    for _ in range(T):
        for i in range(N):
            if draw() < 0.03:
                lab[i] = int(draw() * K)
        w = array.array('d', bytes(8 * N * N))
        vals = []
        for j in range(N):
            for i in range(j):
                x = (0.35 if lab[i] == lab[j] else 0.05) + own[j][i] + noise()
                w[j * N + i] = w[i * N + j] = x = x if x > 0.0 else 0.0
                vals.append(x)
        vals.sort(reverse=True)
        cut = vals[int(density * len(vals)) - 1]
        for k, x in enumerate(w):
            if x < cut:
                w[k] = 0.0
        out.append(w)
    return out


def partition(draw, m, K, singles=0):
    lab = [int(draw() * K) for _ in range(m)]
    if singles:
        u = [draw() for _ in range(m)]
        for v in sorted(range(m), key=u.__getitem__)[:singles]:
            lab[v] = K + v
    return by_first_appearance(lab)


def scaled(W, f):
    return [array.array('d', [x * f for x in w]) for w in W]


def without_edges(W, N, regions, windows):
    for s in windows:
        for r in regions:
            for i in range(N):
                W[s][r * N + i] = W[s][i * N + r] = 0.0
    return W


def pair(N, i, j, x):
    w = array.array('d', bytes(8 * N * N))
    w[j * N + i] = w[i * N + j] = x
    return w


# ---- gh: sequences -------------------------------------------------------------------------------------------------------------------------------
def gh_drawn(seed, n, sparse, whole):
    """a random numbering in max(2, n/4) classes; every node twice in random order; a column per visit. In a sparse column every entry but the
    node's own is absent with probability 0.4, and the own entry is never 0."""
    draw = draws(seed)
    start = by_first_appearance([int(draw() * max(2, n // 4)) for _ in range(n)])
    u = [draw() for _ in range(2 * n)]
    nodes = [v % n + 1 for v in sorted(range(2 * n), key=u.__getitem__)]
    cols = []

    def entry():
        return float(int(draw() * 6) - 2) if whole else draw() - 0.45

    for v in nodes:
        c = []
        for r in range(1, n + 1):
            if sparse and r != v and draw() < 0.4:
                c.append(0.0)
                continue
            x = entry()
            while sparse and r == v and x == 0:
                x = entry()
            c.append(x)
        cols.append(c)
    return start, nodes, cols


W = BIG
READ1 = ([1, 2, 2, 2, 1], [1, 5], [[-1.0, 1.0, 1.0, 1.0, -1.0], [1.0, W, -W, 3.0, -1.0]])
READ2 = ([1, 1, 1, 2, 2, 3, 3], [2, 1, 6], [[-1.0, -1.0, -1.0, 2.0, 1.0, -1.0, -1.0], [-1.0, 1.0, -1.0, 1.0, 1.0, -1.0, -1.0], [1.0, W, -1.0, 5.0, -W, W, 1.0]])
# id, sparse, start, nodes, columns (0 in a sparse column = absent)
SINGLE = [
    ('gh_tie2', 0, [1, 2, 3], [3], [[1.0, 1.0, -0.5]]),
    ('gh_tie3', 1, [1, 2, 3, 4], [4, 1], [[2.0, 2.0, 2.0, -1.0], [-1.0, 1.75, 1.75, 0.75]]),
    ('gh_tie5', 0, [1, 2, 3, 4, 5, 6], [6, 1], [[0.25, 0.25, 0.25, 0.25, 0.25, -3.0], [-3.0, 1.0, 1.0, 1.0, 1.0, 0.5]]),
    ('gh_low_later', 1, [3, 2, 1, 4], [4], [[1.0, 1.0, 1.0, -1.0]]),
    ('gh_smallest_gain', 0, [1, 2], [2], [[5e-324, 0.0]]),
    ('gh_gain_zero', 0, [1, 2, 2], [3], [[1.0, 1.0, 0.0]]),
    ('gh_no_positive', 1, [1, 1, 2], [2], [[-1.0, -0.5, -0.25]]),
    ('gh_minus_zero', 0, [1, 2, 3], [3, 1], [[-0.0, -0.0, -0.0], [-0.0, 0.5, -0.0]]),
    ('gh_own_absent', 1, [1, 2, 3], [2], [[1.0, 0.0, 2.0]]),
    ('gh_emptied', 1, [1, 2, 3, 3], [1, 3, 1], [[-1.0, 3.0, 1.0, 0.0], [2.0, 2.0, -1.0, 1.0], [-1.0, -3.0, -4.0, -1.0]]),
    ('gh_gaps', 0, [5, 2, 9, 2], [1, 3], [[-1.0, 1.0, 2.0, 0.5], [1.0, 0.5, -1.0, 0.5]]),
    ('gh_one_node', 0, [1], [1, 1], [[-0.5], [2.0]]),
]
UNREAD = [
    ('gh_own_absent_last', 1, [1, 2, 3], [3], [[1.0, 2.0, 0.0]]),
    ('gh_empty_column', 1, [1, 2, 3], [2], [[0.0, 0.0, 0.0]]),
]


def sequences():
    seed = 1000
    for whole, family in ((0, 'order'), (1, 'ties')):
        for n in (8, 24, 60):
            for sparse in (1, 0):
                for k in (1, 2):
                    seed += 1
                    yield ('gh_%s_%d_%s_%d' % (family, n, 'sparse' if sparse else 'full', k), 'gh', family, sparse) + gh_drawn(seed, n, sparse, whole)
    for k, r in ((1, READ1), (2, READ2)):
        for sparse in (1, 0):
            yield ('gh_read_%d_%s' % (k, 'sparse' if sparse else 'full'), 'gh', 'read', sparse) + r
    for ident, sparse, start, nodes, cols in SINGLE:
        yield ident, 'gh', 'single', sparse, start, nodes, cols
    for ident, sparse, start, nodes, cols in UNREAD:
        yield ident, 'bad', 'unread', sparse, start, nodes, cols


# ---- windows -------------------------------------------------------------------------------------------------------------------------------------
RING = [0.0, 1.0, 0.0, 3.0, 1.0, 0.0, 3.0, 0.0, 0.0, 3.0, 0.0, 1.0, 3.0, 0.0, 1.0, 0.0]       # edges 1-2, 2-3, 3-4, 4-1 with weights 1, 3, 1, 3


def sp_cases():
    """name, N, T, seed, windows, plan1, plan2, stand-in, keep_b"""
    def drawn(name, N, T, seed, density, K, singles=0, f=0, K2=0, keep=1, cut=None, given=None):
        draw = draws(seed)
        W = weights(draw, N, T, density)
        if f:
            W = scaled(W, f)
        if cut:
            W = without_edges(W, N, *cut)
        one = given or partition(draw, N * T, K, singles)
        two = partition(draw, max(one), K2) if K2 else []
        return name, N, T, seed, W, one, two, 'script', keep

    yield drawn('sp_2x1', 2, 1, 1025, 1.0, 0, given=[1, 1])
    yield drawn('sp_2x2', 2, 2, 1026, 1.0, 0, given=[1, 2, 2, 1])
    yield drawn('sp_5x3', 5, 3, 1027, 1.0, 3)
    yield 'sp_ring4x2', 4, 2, 1042, [array.array('d', RING)] * 2, [1, 1, 2, 2, 2, 1, 1, 3], [], 'script', 1
    yield drawn('sp_30x4_cut', 30, 4, 1028, 0.5, 8, cut=((3, 29), (0, 1, 2)))
    yield drawn('sp_43x2', 43, 2, 1029, 1.0, 9, 4)
    yield drawn('sp_44x2', 44, 2, 1030, 1.0, 9, 4)
    yield drawn('sp_45x2', 45, 2, 1031, 0.4, 9, 4)
    yield drawn('sp_379x1', 379, 1, 1032, 1.0, 20, 10)
    yield drawn('sp_60x4_x8', 60, 4, 1033, 0.3, 12, 8, f=8.0)
    yield drawn('sp_268x5', 268, 5, 1034, 0.3, 30, 30)
    yield drawn('sp_379x3', 379, 3, 1035, 1.0, 30, 30)
    yield drawn('sp_268x50', 268, 50, 1036, 0.3, 40, 20, keep=2)
    yield drawn('sp_379x50', 379, 50, 1037, 0.3, 40, 20, keep=2)
    yield drawn('sp_60x4_two', 60, 4, 1038, 0.3, 24, K2=6)
    yield drawn('sp_44x3_two', 44, 3, 1039, 0.3, 20, K2=5)
    yield drawn('sp_268x5_two', 268, 5, 1040, 0.3, 40, K2=8)
    yield 'sp_60x10_real', 60, 10, 1041, blocks(draws(1041), 60, 10, 4, 0.3), [], [], 'record', 1


def ms_cases():
    """name, N, T, seed, windows, number of streams"""
    def w(N, T, seed, density, q=0, d=1.0):
        return weights(draws(seed), N, T, density, q, d)

    def b(N, T, seed, K):
        return blocks(draws(seed), N, T, K, 0.3)

    yield 'ms_2x1', 2, 1, 1043, w(2, 1, 1043, 1.0), 3
    yield 'ms_2x2', 2, 2, 1044, w(2, 2, 1044, 1.0), 3
    yield 'ms_3x3', 3, 3, 1045, w(3, 3, 1045, 1.0), 3
    yield 'ms_5x4', 5, 4, 1046, w(5, 4, 1046, 1.0), 3
    yield 'ms_8x4', 8, 4, 1047, w(8, 4, 1047, 0.6), 3
    yield 'ms_12x1', 12, 1, 1048, w(12, 1, 1048, 1.0), 3
    yield 'ms_12x6_ones', 12, 6, 1049, w(12, 6, 1049, 0.4, 1), 3
    yield 'ms_20x10_ones', 20, 10, 1050, w(20, 10, 1050, 0.3, 1), 3
    yield 'ms_12x6_quarters', 12, 6, 1051, w(12, 6, 1051, 0.5, 4, 4.0), 3
    yield 'ms_20x10_eighths', 20, 10, 1052, w(20, 10, 1052, 0.5, 8, 8.0), 3
    yield 'ms_30x5_x4', 30, 5, 1053, scaled(w(30, 5, 1053, 0.5), 4.0), 3
    yield 'ms_30x5_1em6', 30, 5, 1054, scaled(w(30, 5, 1054, 0.5), 1e-6), 3
    yield 'ms_30x5_1em12', 30, 5, 1055, scaled(w(30, 5, 1055, 0.5), 1e-12), 3
    yield 'ms_30x5_1e16', 30, 5, 1056, scaled(w(30, 5, 1056, 0.5), 1e16), 3
    yield 'ms_30x5_whole', 30, 5, 1057, w(30, 5, 1057, 0.5, 64), 3
    yield 'ms_30x5_same', 30, 5, 1058, w(30, 1, 1058, 0.5) * 5, 3
    yield 'ms_30x5_minus0', 30, 5, 1059, [array.array('d', [x if x else -0.0 for x in a]) for a in w(30, 5, 1059, 0.5)], 3
    yield 'ms_30x6_cut1to5', 30, 6, 1060, without_edges(w(30, 6, 1060, 0.5), 30, (3, 29), range(5)), 3
    yield 'ms_30x6_cut2to4', 30, 6, 1061, without_edges(w(30, 6, 1061, 0.5), 30, (3, 29), (1, 2, 3)), 3
    yield 'ms_2x3_smallest', 2, 3, 1062, [pair(2, 0, 1, 5e-324)] * 2 + [pair(2, 0, 1, 0.5)], 3
    yield 'ms_43x3', 43, 3, 1063, w(43, 3, 1063, 1.0), 3
    yield 'ms_44x3', 44, 3, 1064, w(44, 3, 1064, 1.0), 3
    yield 'ms_45x3_x8', 45, 3, 1065, scaled(w(45, 3, 1065, 1.0), 8.0), 3
    yield 'ms_60x10_blocks', 60, 10, 1066, b(60, 10, 1066, 4), 3
    yield 'ms_60x10_blocks_x8', 60, 10, 1067, scaled(b(60, 10, 1067, 4), 8.0), 3
    yield 'ms_60x10_noise', 60, 10, 1068, w(60, 10, 1068, 0.3), 3
    yield 'ms_60x10_noise_x8', 60, 10, 1069, scaled(w(60, 10, 1069, 0.3), 8.0), 3
    yield 'ms_100x8_noise_x2', 100, 8, 1070, scaled(w(100, 8, 1070, 0.2), 2.0), 3
    yield 'ms_100x1', 100, 1, 1071, w(100, 1, 1071, 0.2), 3
    yield 'ms_268x3_noise_x4', 268, 3, 1072, scaled(w(268, 3, 1072, 0.1), 4.0), 3
    yield 'ms_268x10_blocks', 268, 10, 1073, b(268, 10, 1073, 8), 1
    yield 'ms_379x10_blocks', 379, 10, 1074, b(379, 10, 1074, 8), 1


TWIN_OF = {'bad_one_ulp': 'ms_30x5_x4'}                 # the same windows and stream, but for one word


def one_unit_more(W, N):
    """the first entry above 0 of window 2, column by column, one unit in the last place larger; its mirror image stays"""
    W = [a[:] for a in W]
    at = next(k for k, x in enumerate(W[1]) if x > 0)
    word, = struct.unpack('>q', struct.pack('>d', W[1][at]))
    W[1][at], = struct.unpack('>d', struct.pack('>q', word + 1))
    return W


def signed(seed, kind):
    draw = draws(seed)
    W = weights(draw, 30, 5, 0.5)
    for a in W:
        total = 0.0
        for j in range(30):
            for i in range(j):
                x = a[j * 30 + i]
                if kind == 'all' or kind == 'few' and draw() < 0.05 or kind == 'near0' and draw() < 0.5:
                    x = -x
                a[j * 30 + i] = a[i * 30 + j] = x if x else 0.0
                if (i, j) != (0, 1):
                    total += x
        if kind == 'near0':                             # the pair 1-2 brings the sum of all pairs close to 1/1024
            a[30] = a[1] = 1.0 / 1024 - total
    return W


def directed(seed, N, T):
    draw = draws(seed)
    out = []
    for _ in range(T):
        a = array.array('d', bytes(8 * N * N))
        for j in range(N):
            for i in range(N):
                if i != j and draw() < 0.4:
                    a[j * N + i] = draw()
        out.append(a)
    return out


def bad_cases(ms):
    """name, N, T, seed, windows, number of streams, stand-in, keep_b"""
    yield 'bad_few_negative', 30, 5, 1075, signed(1075, 'few'), 1, 'none', 0
    yield 'bad_sum_near_zero', 30, 5, 1076, signed(1076, 'near0'), 1, 'none', 0
    yield 'bad_all_negative', 30, 5, 1077, signed(1077, 'all'), 1, 'none', 0
    yield 'bad_one_ulp', 30, 5, 1053, one_unit_more(ms['ms_30x5_x4'], 30), 1, 'none', 0
    yield 'bad_directed', 30, 5, 1078, directed(1078, 30, 5), 1, 'none', 0
    W = weights(draws(1079), 30, 5, 0.5)
    W[2] = array.array('d', bytes(8 * 900))
    yield 'bad_empty_window', 30, 5, 1079, W, 1, 'none', 0
    yield 'bad_30x6_cut_all', 30, 6, 1080, without_edges(weights(draws(1080), 30, 6, 0.5), 30, (3, 29), range(6)), 3, 'none', 0
    yield 'bad_overflow', 30, 5, 1081, scaled(weights(draws(1081), 30, 5, 0.5), float(1 << 509)), 1, 'record', 1


def big_cases():
    """name, part, N, T, seed, blocks"""
    yield 'big_268x50', 'big', 268, 50, 1082, 8
    yield 'big_379x50', 'big', 379, 50, 1085, 8
    yield 'side_379x100', 'side', 379, 100, 1084, 8


# ---- writing -------------------------------------------------------------------------------------------------------------------------------------
def save(path, parts):
    with open(path, 'wb') as f:
        for w in parts:
            w = array.array('d', w)
            if sys.byteorder == 'little':
                w.byteswap()
            w.tofile(f)


def main(out):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    gh, cases, runs = [], [], []
    for ident, part, family, sparse, start, nodes, cols in sequences():
        save(out / (ident + '.bin'), cols)
        gh.append({'id': ident, 'part': part, 'family': family, 'n': len(start), 'sparse': sparse, 'file': ident + '.bin', 'start': start, 'nodes': nodes})

    def case(name, N, T, seed, windows, part, streams=1, standin='none', keep=0, one=(), two=()):
        save(out / (name + '.bin'), windows)
        cases.append({'name': name, 'N': N, 'T': T, 'seed': seed, 'file': name + '.bin', 'plan1': list(one), 'plan2': list(two)})
        for r in range(1, streams + 1):
            runs.append({'id': name if streams == 1 else '%s_%d' % (name, r), 'kit_case': name, 'part': part, 'standin': standin, 'stream': 10 * seed + r, 'keep_b': keep})

    for name, N, T, seed, windows, one, two, standin, keep in sp_cases():
        case(name, N, T, seed, windows, 'sp', 1, standin, keep, one, two)
    kept = {}
    for name, N, T, seed, windows, streams in ms_cases():
        case(name, N, T, seed, windows, 'ms', streams)
        if name in TWIN_OF.values():
            kept[name] = windows
    for name, part, N, T, seed, K in big_cases():
        case(name, N, T, seed, blocks(draws(seed), N, T, K, 0.3), part)
    for name, N, T, seed, windows, streams, standin, keep in bad_cases(kept):
        case(name, N, T, seed, windows, 'bad', streams, standin, keep)

    (out / 'p213.json').write_text(json.dumps({'gh': gh, 'cases': cases, 'runs': runs}, separators=(',', ':')) + '\n', encoding='ascii')
    names = ['p213.json'] + [c['file'] for c in gh + cases]
    lines = []
    for n in sorted(names):
        h = hashlib.sha256()
        with open(out / n, 'rb') as f:
            while part := f.read(1 << 24):
                h.update(part)
        lines.append('%s  %s' % (h.hexdigest(), n))
    (out / 'p213_manifest.txt').write_text('\n'.join(lines) + '\n', encoding='ascii')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
