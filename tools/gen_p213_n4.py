#!/usr/bin/env python3
"""Inputs of the P2-13 probe N4 (multislice communities: the merge step). All data are made up. Written from the wording of the P2-13 battery
design, sections 1.3, 1.4 and 2. It computes no result and holds no expectation.

usage: gen_p213_n4.py OUTDIR

Writes OUTDIR/p213_n4.json      cases (name, direct, N, T, seed, file, partition) and runs (id, kit_case, part, standin, keep_b, sample_first)
       OUTDIR/<case>.bin        big-endian binary64 words, column-major: T windows of N x N, or one N x N matrix for a direct case
       OUTDIR/p213_n4_manifest.txt   sha256 and name of every other file

Data rules
  weights   each pair of regions is kept with the given density; a kept weight is uniform in [0, 1). One draw decides, a second gives the weight.
            Pairs run column by column above the diagonal, window after window.
  blocks    regions start in K equal blocks of neighbours. In every window each region redraws its block with probability 0.03. A pair's value
            is 0.35 inside a block and 0.05 outside, plus a part of its own that is the same in all windows, plus a part drawn per window,
            and not below 0. Both parts are (u1 + u2 + ... + u12 - 6) * 0.12 with uniform u, added from left to right. The largest values are
            kept, up to the density.
            Only + - * and comparisons are used, no function of the C maths library, so the bytes do not depend on the runner's image.
  partition every node draws one of K communities; then S nodes drawn at random become communities of their own. Numbered by first appearance.
The seed of a case makes its data and its partition here, and sets MATLAB's stream before its call.
"""
import array
import hashlib
import json
import pathlib
import random
import sys

SEEDS = range(31, 50)                 # this probe; 1001 to 1099 and 2001 to 2099 belong to the battery and to its trial
BIG = 2.0 ** 53
D1 = [[1.0, 1.0], [BIG, -BIG]]
D2 = [[1.0, 1.0, BIG, 1.0], [2 * BIG, -BIG, 2 * BIG, -BIG], [-BIG, 1.0, BIG, BIG], [-2 * BIG, -2 * BIG, 3.0, 1.0]]

# name, regions, windows, seed, density, communities, single nodes
SCRIPT = [
    ('k12', 60, 4, 41, 0.3, 12, 0),
    ('s40', 60, 4, 42, 0.3, 8, 40),
    ('f44', 44, 3, 43, 1.0, 9, 6),
    ('a268', 268, 5, 44, 0.3, 30, 30),
    ('a379', 379, 3, 45, 1.0, 30, 30),
    ('b268', 268, 50, 48, 0.3, 40, 20),
    ('b379', 379, 50, 49, 0.3, 40, 20),
]
# name, regions, windows, seed, density, blocks
PLANTED = [('n60', 60, 10, 31, 0.3, 4), ('n268', 268, 10, 32, 0.3, 8), ('n379', 379, 50, 40, 0.3, 8)]
KEEP_B = {'d1', 'd2', 'k12', 's40', 'f44', 'a268', 'a379'}
REPEAT = ['k12', 'a268', 'b379']


def by_first_appearance(lab):
    seen = {}
    return [seen.setdefault(c, len(seen) + 1) for c in lab]


def direct(X, own):
    """X between nodes 1..a (rows) and a+1..a+b (columns), its mirror image below; `own` gives diagonal entries. Column-major words."""
    a, b = len(X), len(X[0])
    n = a + b
    w = array.array('d', bytes(8 * n * n))
    for i in range(a):
        for j in range(b):
            w[(a + j) * n + i] = w[i * n + a + j] = X[i][j]
    for v, x in own.items():
        w[v * n + v] = x
    return n, w, [1] * a + [2] * b


def weights(N, T, seed, density):
    draw = random.Random(seed).random
    for _ in range(T):
        w = array.array('d', bytes(8 * N * N))
        for j in range(N):
            for i in range(j):
                if draw() < density:
                    w[j * N + i] = w[i * N + j] = draw()
        yield w


def partition(N, T, K, singles, seed):
    R = random.Random(seed)
    lab = [R.randrange(K) for _ in range(N * T)]
    for v in R.sample(range(N * T), singles):
        lab[v] = K + v
    return by_first_appearance(lab)


def blocks(N, T, K, seed, density):
    R = random.Random(seed)
    draw = R.random
    lab = [i * K // N for i in range(N)]

    def noise():
        return (draw() + draw() + draw() + draw() + draw() + draw() + draw() + draw() + draw() + draw() + draw() + draw() - 6.0) * 0.12

    own = [[noise() for _ in range(j)] for j in range(N)]
    for _ in range(T):
        for i in range(N):
            if draw() < 0.03:
                lab[i] = R.randrange(K)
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
        yield w


def save(path, parts):
    with open(path, 'wb') as f:
        for w in parts:
            w = w[:]
            if sys.byteorder == 'little':
                w.byteswap()
            w.tofile(f)


def main(out):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cases = []

    def case(name, N, T, seed, parts, part, is_direct=0):
        save(out / (name + '.bin'), parts)
        cases.append({'name': name, 'direct': is_direct, 'N': N, 'T': T, 'seed': seed, 'file': name + '.bin', 'partition': part})

    for name, X, own, seed in (('d1', D1, {}, 46), ('d2', D2, {0: 3.0, 4: 4.0}, 47)):
        n, w, part = direct(X, own)
        case(name, n, 1, seed, [w], part, 1)
    for name, N, T, seed, density, K, singles in SCRIPT:
        case(name, N, T, seed, weights(N, T, seed, density), partition(N, T, K, singles, seed))
    for name, N, T, seed, density, K in PLANTED:
        case(name, N, T, seed, blocks(N, T, K, seed, density), [])

    def run(ident, name, part, standin):
        return {'id': ident, 'kit_case': name, 'part': part, 'standin': standin, 'keep_b': int(name in KEEP_B), 'sample_first': int(name == 'n379')}

    runs = [run(n, n, 'script', 'script') for n in ['d1', 'd2'] + [c[0] for c in SCRIPT]]
    runs += [run(n + '-again', n, 'script', 'script') for n in REPEAT]
    runs += [run('n60', 'n60', 'rec', 'record'), run('n268', 'n268', 'rec', 'record'), run('n60-plain', 'n60', 'rec', 'none')]
    runs += [run('n379', 'n379', 'big', 'record')]
    (out / 'p213_n4.json').write_text(json.dumps({'cases': cases, 'runs': runs}, separators=(',', ':')) + '\n', encoding='ascii')
    names = ['p213_n4.json'] + [c['file'] for c in cases]
    lines = ['%s  %s' % (hashlib.sha256((out / n).read_bytes()).hexdigest(), n) for n in sorted(names)]
    (out / 'p213_n4_manifest.txt').write_text('\n'.join(lines) + '\n', encoding='ascii')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
