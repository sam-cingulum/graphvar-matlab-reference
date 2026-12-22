"""G4 battery, part 1, disclosed run: what the two kit generators share (tools/gen_g4body.py, tools/gen_g4body_trial.py). Python 3 stdlib.

Every call has the shape of a line of tools/g4/p212_calls.tsv, the call table of graphvar-spec P2-12 section 9, verbatim. This file refuses any
other table, and a call can only be made from one of its lines. battery() makes the whole battery for given sizes and one seed text, so the trial
runs the same code as the real run, on other sizes and other seeds. Nothing here is a predicted result: a kit holds inputs, the index says which
line of the table a call comes from, and pairs.json lists results of one run that are to be compared with each other.

Kit folder:
  <part>/g4fn.json, <part>/g4fn.bin    the input of drivers/ref_g4fn.m for one part (its header defines the format); part env has every call
  phase1m/, phase1c/                   the input of drivers/ref_phase1.m, modes g1measures and construct (that driver is called unchanged)
  index.json                           part -> call id -> {row, use, set, item, form, op, outs, expect}; expect is ok (no error), error:<identifier>,
                                       either:<identifier> (no error or this one), any (an error of the function is allowed) or complex:<outputs>
  pairs.json                           [{a, b, why, must}]: `<call id>:<output>`; `old:<case>:<measure>` or `oldc:<case>:W` for ref_phase1. must: a
                                       difference is a fault of the harness; without it a difference is only reported
  plan.json                            groups: job group -> parts; own: the parts whose step may fail or run out of time; busy: those that may hang
"""
import array
import hashlib
import json
import math
import pathlib
import random
import re
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
TABLE = HERE / 'g4' / 'p212_calls.tsv'
TABLE_SHA256 = 'b75969edccf91a0c87b32dfeff9baafa52723c5128087fd4cfc51a1c27286c74'
INF = float('inf')
NAN = struct.unpack('>d', bytes.fromhex('fff8000000000000'))[0]
EMPTY = 'none_0x0'


def word(x):
    return struct.pack('>d', x).hex()


def unword(h):
    return struct.unpack('>d', bytes.fromhex(h))[0]


def table():
    raw = TABLE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != TABLE_SHA256:
        raise SystemExit(f'{TABLE} is not the call table of P2-12 v0.2.8')
    lines = [ln.split('\t') for ln in raw.decode('utf-8').splitlines() if not ln.startswith('#')]
    return [dict(zip(lines[0], ln), row=k) for k, ln in enumerate(lines[1:], 1)]


# ------------------------------------------------------------------------------------------------ random numbers, the same words on every machine
class Rng:
    """splitmix64 from a seed text; only integer steps and + - * / sqrt, so no word depends on the C library"""

    def __init__(self, text):
        self.s = int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], 'big')

    def u64(self):
        self.s = (self.s + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
        z = self.s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
        return z ^ (z >> 31)

    def u(self):
        return (self.u64() >> 11) * 2.0 ** -53

    def below(self, n):
        return self.u64() % n

    def between(self, a, b):
        return a + (b - a) * self.u()

    def shuffled(self, v):
        v = list(v)
        for i in range(len(v) - 1, 0, -1):
            j = self.below(i + 1)
            v[i], v[j] = v[j], v[i]
        return v

    def pick(self, v, m):
        return self.shuffled(v)[:m]

    def seed(self):
        return 1 + self.below(2 ** 31 - 2)

    def gauss(self):
        """Marsaglia's polar method with a logarithm made of + - * / only"""
        while True:
            x, y = 2 * self.u() - 1, 2 * self.u() - 1
            s = x * x + y * y
            if 0 < s < 1:
                return x * math.sqrt(-2 * ln(s) / s)


def ln(x):
    m, e = math.frexp(x)
    t = (m - 1) / (m + 1)
    q, total, k = t * t, 0.0, 1
    while k < 60:
        total += t / k
        t *= q
        k += 2
    return 2 * total + e * 0.6931471805599453


# ------------------------------------------------------------------------------------------------ matrices: lists of rows
def zeros(n, c=None):
    return [[0.0] * (n if c is None else c) for _ in range(n)]


def full(n, f):
    return [[f(i, j) for j in range(n)] for i in range(n)]


def transpose(W):
    return [list(r) for r in zip(*W)] if W else []


def scaled(W, f):
    return [[f(x) for x in r] for r in W]


def copy(W):
    return [list(r) for r in W]


def put(W, i, j, x, y=None):
    """a copy with W(i,j) = x and W(j,i) = y (x when y is not given)"""
    W = copy(W)
    W[i][j] = x
    W[j][i] = x if y is None else y
    return W


def drop(W, gone):
    keep = [i for i in range(len(W)) if i not in gone]
    return [[W[i][j] for j in keep] for i in keep]


def pairs_of(n):
    return [(i, j) for i in range(n) for j in range(i + 1, n)]


def sym(n, density, value, r, nodes=None):
    """a symmetric graph on the listed nodes: a ring, so that they hang together, and random edges up to the density"""
    nodes = list(range(n)) if nodes is None else nodes
    k = len(nodes)
    ring = {tuple(sorted((nodes[a], nodes[(a + 1) % k]))) for a in range(k)} if k > 2 else set()
    rest = [(nodes[i], nodes[j]) for i, j in pairs_of(k)]
    want = max(len(ring), round(density * k * (k - 1) / 2))
    chosen = sorted(ring | set(r.pick([e for e in ((min(p), max(p)) for p in rest) if e not in ring], want - len(ring))))
    W = zeros(n)
    for i, j in chosen:
        W[i][j] = W[j][i] = value(r)
    return W


def directed(n, density, value, r):
    """independent directions; every node has at least two edges out and two in"""
    W = zeros(n)
    chosen = {(i, (i + s) % n) for i in range(n) for s in (1, 2)}
    rest = [(i, j) for i in range(n) for j in range(n) if i != j and (i, j) not in chosen]
    chosen |= set(r.pick(rest, max(0, round(density * n * (n - 1)) - len(chosen))))
    for i, j in sorted(chosen):
        W[i][j] = value(r)
    return W


def one(r):
    return 1.0


def positive(r):
    return r.between(0.05, 1.0)


def signed(r):
    return r.between(0.05, 1.0) * (1 if r.below(10) < 6 else -1)


def raw(n, r, symmetric):
    """a full signed matrix with a nonzero diagonal"""
    W = full(n, lambda i, j: r.between(-1, 1))
    if symmetric:
        for i, j in pairs_of(n):
            W[j][i] = W[i][j]
    return W


def plant(W, r, count, zero_only, mirror=True):
    """-0 at count places off the diagonal (with their mirrors): where W is 0 if zero_only, else anywhere"""
    n = len(W)
    spots = [(i, j) for i, j in pairs_of(n) if not zero_only or (W[i][j] == 0 and W[j][i] == 0)]
    W = copy(W)
    for i, j in r.pick(spots, count):
        W[i][j] = -0.0
        if mirror:
            W[j][i] = -0.0
    return W


def python_gauss(n, seed, want):
    """symmetric: random.Random(seed).gauss(0, 1) once per entry of the upper triangle with its diagonal, column by column. gauss uses the C library's
    log, sin and cos, so the sha256 of the words (big-endian, column by column) is pinned; on another library the generator stops"""
    r, W = random.Random(seed), zeros(n)
    for j in range(n):
        for i in range(j + 1):
            W[i][j] = W[j][i] = r.gauss(0.0, 1.0)
    if hashlib.sha256(b''.join(struct.pack(f'>{n}d', *row) for row in W)).hexdigest() != want:          # symmetric: rows are columns
        raise SystemExit(f'the matrix of seed {seed} for n = {n} has other words here')
    return W


def twin(W):
    return scaled(W, lambda x: x + 0.0)


def long_graph(n, clique, r):
    W = zeros(n)
    p = r.shuffled(range(n))
    for i, j in pairs_of(clique):
        W[p[i]][p[j]] = W[p[j]][p[i]] = 1.0
    for a in range(clique - 1, n - 1):
        W[p[a]][p[a + 1]] = W[p[a + 1]][p[a]] = 1.0
    return W


def relabel(r, m, gap):
    """m labels with a gap: 1, 1 + gap, ..."""
    return [float(1 + gap * k) for k in range(m)]


# ------------------------------------------------------------------------------------------------ the kit
class Kit:
    def __init__(self, seed, prefix, sizes):
        self.rows, self.seed, self.prefix, self.sizes = table(), seed, prefix, sizes
        self.mats, self.parts, self.index, self.pairs, self.used, self.seeds = {}, {}, {}, [], set(), []
        self.old_mats, self.old_construct, self.old_measures = {}, [], []
        self.added = set()                                          # the parts that tables v0.2.7 and v0.2.8 added
        self.own, self.busy, self.group = [], [], {}                # parts whose step may fail, those that may hang; part -> job group
        self.mat(EMPTY, [], 0, 0)

    def rng(self, text):
        return Rng(f'{self.seed}/{text}')

    def mat(self, name, W, r=None, c=None):
        """stores a matrix once, column by column, and gives its name in the kit"""
        name = name if name == EMPTY else self.prefix.replace('-', '_') + name
        r = len(W) if r is None else r
        c = (len(W[0]) if W else 0) if c is None else c
        flat = array.array('d', (W[i][j] for j in range(c) for i in range(r)))
        old = self.mats.get(name)
        if old and (old[0], old[1], old[2].tobytes()) != (r, c, flat.tobytes()):     # bytes: a NaN equals itself, a -0 is not a +0
            raise ValueError(f'two matrices named {name}')
        self.mats[name] = (r, c, flat)
        return name

    def find(self, use, st, item, form=None, fn=None):
        got = [r for r in self.rows if (r['use'], r['set'], r['item']) == (use, st, item) and form in (None, r['form']) and fn in (None, r['fn'])]
        if len(got) != 1:
            raise ValueError(f'{len(got)} lines of the call table for {use} {st} {item} {form} {fn}')
        return got[0]

    def value(self, kind, text, field, fill):
        if not re.fullmatch(r'<.*>', text):
            return {'number': lambda: word(float(text)), 'flag': lambda: int(text)}.get(kind, lambda: text)()
        name = text[1:-1]
        if name == '0 x 0':
            return EMPTY
        if name == 'NaN':
            return word(NAN)
        key = field or name.split(',')[0]
        if key not in fill:
            raise ValueError(f'no value for {key} ({text})')
        v = fill[key]
        return word(float(v)) if kind == 'number' else int(v) if kind == 'flag' else v

    def call(self, part, cid, row, expect='ok', **fill):
        """one call of the shape of this table line; returns its id. expect: ok, an error identifier, any, or either:<identifier>"""
        args = []
        for a in row['args'].split('|'):
            field, _, rest = a.partition('=') if row['op'] == 'refuse' else ('', '', a)
            kind, _, text = rest.partition(':')
            args.append({'name': field, 'kind': kind, 'value': self.value(kind, text, field, fill)})
        if expect.split(':')[0] not in ('ok', 'any', 'either', 'error', 'complex'):
            expect = 'error:' + expect
        cid = self.prefix + cid
        seed = None
        if row['seed'] == 'yes':
            seed = self.rng('seed/' + cid).seed()
            self.seeds.append(seed)
        c = {'id': cid, 'part': part, 'op': row['op'], 'fn': row['fn'], 'from': row['from'], 'args': args, 'outs': row['outs'].split(';'), 'seed': seed,
             'needs': [dict(zip(('fn', 'from'), x.split(':'))) for x in row['needs'].split(';')] if row['needs'] != '-' else []}
        self.raw(c, row, expect)
        return cid

    def raw(self, c, row, expect):
        part = c['part']
        if any(c['id'] in p for p in self.index.values()):
            raise ValueError(f"two calls named {c['id']}")
        self.parts.setdefault(part, []).append(c)
        outs = c['outs'] + (['after'] if c['seed'] is not None else [])
        self.index.setdefault(part, {})[c['id']] = {**{k: row.get(k, '-') for k in ('row', 'use', 'set', 'item', 'form')}, 'op': c['op'], 'outs': outs, 'expect': expect}
        self.used.add(row.get('row'))

    def pair(self, a, b, why, must=False):
        self.pairs.append({'a': a, 'b': b, 'why': why, 'must': must})

    def step(self, part, group, own=False, busy=False):
        part = part.replace('-', '_')
        self.group.setdefault(part, group)
        if own and part not in self.own:
            self.own.append(part)
        if busy and part not in self.busy:
            self.busy.append(part)
        return part

    # ---- ref_phase1
    def old_mat(self, name, W):
        n = len(W)
        self.old_mats.setdefault(name, {'size': [n, n], 'hex': [word(W[i][j]) for j in range(n) for i in range(n)]})
        return name

    def write(self, folder):
        folder = pathlib.Path(folder)
        env = [c for p in self.parts.values() for c in p]
        seen, short = set(), []
        for c in env:                                               # env asks only where the functions are: one call per function, place and needs
            key = json.dumps([c['op'], c['fn'], c['from'], c['needs']])
            if key not in seen:
                seen.add(key)
                short.append({**c, 'args': [], 'part': 'env'})
        for part, calls in [('env', short)] + list(self.parts.items()):
            d = folder / part
            d.mkdir(parents=True, exist_ok=True)
            names = [EMPTY] + sorted({a['value'] for c in calls for a in c['args'] if a['kind'] in ('mat', 'columns', 'distances')} - {EMPTY})
            mats, off = [], 0
            with open(d / 'g4fn.bin', 'wb') as f:
                f.write(struct.pack('>d', 0.0))                     # so that the word file is never empty
                off = 1
                for name in names:
                    r, c, flat = self.mats[name]
                    mats.append({'name': name, 'size': [r, c], 'off': off})
                    out = array.array('d', flat)
                    if sys.byteorder == 'little':
                        out.byteswap()
                    f.write(out.tobytes())
                    off += r * c
            dump(d / 'g4fn.json', {'mats': mats, 'calls': calls})
        for name, file, cases in (('phase1m', 'measures.json', self.old_measures), ('phase1c', 'construct.json', self.old_construct)):
            if cases:
                used = {x for c in cases for x in (c.get('matrix'), c.get('pvalues'), c.get('graph', {}).get('matrix')) if x}
                d = folder / name
                d.mkdir(parents=True, exist_ok=True)
                dump(d / 'matrices.json', {k: v for k, v in self.old_mats.items() if k in used})
                dump(d / file, cases)
        groups = {}
        for part in self.parts:
            groups.setdefault(self.group[part], []).append(part)
        dump(folder / 'plan.json', {'groups': groups, 'own': self.own, 'busy': self.busy})
        dump(folder / 'index.json', self.index)
        dump(folder / 'pairs.json', self.pairs)


def dump(path, x):
    path.write_text(json.dumps(x, ensure_ascii=True, separators=(',', ':')) + '\n', encoding='ascii')


# ------------------------------------------------------------------------------------------------ the threshold texts (P1-01 section 3, P2-12 section 5)
def listed():
    """GraphVar's own lists"""
    sig = [f'{k / 1000:.3f}'.rstrip('0') for k in range(50, 9, -5)] + ['0.' + '0' * (d - 1) + str(k) for d in range(3, 9) for k in range(9, 0, -1)]
    return {'proportional': [f'{k / 100:.2f}' for k in range(10, 51)], 'absolute': [f'{k / 100:.2f}' for k in range(5, 101)], 'significance': sig}


HALF = '1.00000000000000011102230246251565404236316680908203125'
ACCEPTED = {
    'proportional': ['0.1', '.1', '1.', '0.10', '00.5', '+0.3', '5e-3', '1.00', '0.25', '5e-324', '3e-324', '1.0000000000000001',
                     '0.1000000000000000055511151231257827', HALF],
    'absolute': ['-0.2', '0', '-0', '1.7976931348623157e308', '1.7976931348623158e308', '-1.7976931348623158e308'],
    'significance': ['1E-08', '0', '-0', '1', '-2e-324', '1.0000000000000001']}
BLANKS = '  0.25\t'
R6 = [('proportional', ''), ('absolute', 'inf'), ('absolute', 'Infinity'), ('proportional', 'nan'), ('absolute', 'NaN'), ('proportional', '0x1p-3'),
      ('proportional', '0,1'), ('absolute', '1,000'), ('proportional', '0.1.2'), ('proportional', '0. 1'), ('proportional', '1e'), ('proportional', 'e5'),
      ('proportional', '.'), ('absolute', '+'), ('absolute', '-'), ('proportional', '0.1%'), ('proportional', '1d-3'), ('proportional', '0.1\n'),
      ('proportional', '\u00a00.1'), ('proportional', '\uff11'), ('absolute', '1i'), ('proportional', '0.1 0.2'), ('proportional', '+ 0.3'),
      ('proportional', '1/10'), ('absolute', 'pi')]
R7 = ['0', '-0', '-0.1', '1.5', '2e-324', '-5e-324', '1.0000000000000002', '1e309', '1.000000000000000111022302462515654042363166809082031251']
R8 = ['1e309', '-1e309', '1.7976931348623159e308']
R9 = ['-0.001', '-5e-324', '1.5', '1.0000000000000002', '1e309']
MODES = [('binary', ''), ('weighted', 'keep'), ('weighted', 'absolute'), ('weighted', 'zero')]
LABEL = {'M76': 'Path transitivity - UND/DIR', 'M77': 'Path transitivity - UND/DIR', 'M78': 'Eigenvector centrality - UND', 'M79': 'Eigenvector centrality - UND',
         'M80': 'Subgraph centrality - UND', 'M88': 'Efficiency route global - UND/DIR', 'M89': 'Efficiency route pairwise - UND/DIR',
         'M90': 'Efficiency route local - UND/DIR', 'SWP-W': 'Small world propensity', 'ZMEAN': 'Topological overlap - UND',
         'M38': 'Strength - DIR', 'M54': 'Assortativity out-degree/in-degree correlation - DIR', 'M81': 'Topological overlap - UND',
         'M82': 'Flow coefficient global - DIR', 'M83': 'Flow coefficient local - DIR', 'M84': 'Flow coefficient total paths - DIR',
         'M120': 'Search Information - UND/DIR', 'C1': 'Community structure Newman - affiliation Vector - UND',
         'C17': 'Participation out-neighbor coefficient - DIR'}


def number(text):
    """the binary64 nearest to an accepted text (Python's float is correctly rounded); an infinity where it is out of range"""
    return float(text)


# ------------------------------------------------------------------------------------------------ the input sets of one size (P2-12 section 3)
class Sets:
    def __init__(self, kit, n, k, opt):
        self.kit, self.n, self.k, self.opt = kit, n, k, opt
        self.W = {}

    def rng(self, name):
        return self.kit.rng(f'{name}/{self.n}')

    def get(self, name):
        if name not in self.W:
            self.W[name] = self.make(name)
        return self.W[name]

    def name(self, name):
        """stores the matrix in the kit and gives its name there"""
        return self.kit.mat(re.sub(r'\W', '_', name) + f'_{self.n}', self.get(name))

    def make(self, name):
        n, o, r = self.n, self.opt, self.rng(name)
        dens = o['density']
        zero_pairs = max(2, n // 20)
        if name == 'STD-B':
            return sym(n, dens, one, r)
        if name == 'STD-W':
            return sym(n, dens, positive, r)
        if name == 'STD-S':
            return sym(n, dens, signed, r)
        if name in ('MASK-B', 'MASK-W'):
            return drop(sym(n, dens, one if name[-1] == 'B' else positive, r), self.masked())
        if name == 'RAW-S':
            return plant(raw(n, r, True), r, zero_pairs, False)
        if name == 'RAW-A':
            return plant(raw(n, r, False), r, zero_pairs, False)
        if name in ('NEAR-1', 'NEAR-2'):                            # just under the tolerance of 1e-10, and at it
            return put(self.get('RAW-S'), 1, 3, unword('3ddb7cdfd9d7bdba' if name[-1] == '1' else '3ddb7cdfd9d7bdbb'), 0.0)
        if name == 'PVAL':
            P = full(n, lambda i, j: r.u())
            for i, j in pairs_of(n):
                P[j][i] = P[i][j]
            return put(P, 0, 2, 0.05)                               # one pair equal to the threshold
        if name == 'KA-B':
            return directed(n, dens, one, r)
        if name == 'KA-W':
            return directed(n, dens, positive, r)
        if name == 'KA-S':
            return directed(n, dens, signed, r)
        if name == 'KA-D':
            return directed(n, 0.8, one, r)
        if name == 'KA-NAN':                                        # nodes 1 and 2 only point to nodes 3 and 4, which point nowhere
            W = directed(n, dens, one, r)
            for a in range(4):
                W[a] = [0.0] * n
            for a, b in ((0, 2), (0, 3), (1, 2), (1, 3)):
                W[a][b] = 1.0
            return W
        if name == 'K-LONG':
            return long_graph(n, o['clique'][self.k], r)
        if name in ('K-SINK-B-1', 'K-SINK-W-1'):                    # an isolated node
            return sym(n, dens, one if 'B' in name else positive, r, list(range(n - 1)))
        if name in ('K-SINK-B-2', 'K-SINK-W-2'):                    # a node without an edge out
            W = directed(n, dens, one if 'B' in name else positive, r)
            W[n // 2] = [0.0] * n
            return W
        if name in ('K-SINK-B-3', 'K-SINK-W-3'):                    # two components
            f = one if 'B' in name else positive
            A, B = sym(n, dens, f, r, list(range(n // 3))), sym(n, dens, f, r, list(range(n // 3, n)))
            return [[a + b for a, b in zip(x, y)] for x, y in zip(A, B)]
        if name == 'K-ABSORB':
            W = sym(n, dens, positive, r)
            i, j = next((i, j) for i, j in pairs_of(n) if W[i][j] != 0)
            return put(W, i, j, 2.0 ** 60)
        if name in ('K-EMPTY', 'K-TIE-0'):
            return zeros(n)
        if name in ('K-FAN-1', 'K-FAN-2'):
            W = zeros(n)
            last = n - 1 if name[-1] == '2' else n                  # variant 2 keeps the last node for a cycle through one out-neighbour
            for a in range(0, last - 2, 3):
                for x, y in ((a, a + 1), (a + 1, a + 2), (a + 2, a)):
                    W[x][y] = positive(r)
            if name[-1] == '2':
                W[n - 1][0], W[1][n - 1] = positive(r), positive(r)
            return W
        if name == 'K-WALK':
            r = self.rng(f"K-WALK/{o['walk'][self.k]}")
            return sym(n, o['walkdensity'], lambda q: float(1 + 2 * q.below(2)), r)
        if name in ('K-TIE-B', 'K-TIE-W'):
            W, p, w = zeros(n), r.shuffled(range(n)), 1.0 if name[-1] == 'B' else positive(r)
            for a in range(0, n - 1, 2):
                W[p[a]][p[a + 1]] = W[p[a + 1]][p[a]] = w
            return W
        if name in ('KZ-B', 'KZ-W', 'KZ-S'):
            W = sym(n, dens, {'B': one, 'W': positive, 'S': signed}[name[-1]], r)
            W = plant(W, r, zero_pairs, True)
            if name[-1] == 'S':                                     # node 1: a -0 and no negative edge
                W[0] = [abs(x) if x != 0 else x for x in W[0]]
                for i in range(n):
                    W[i][0] = W[0][i]
                j = next(j for j in range(1, n) if W[0][j] == 0)
                W[0][j] = W[j][0] = -0.0
            return W
        if name in ('KZA-B', 'KZA-W'):
            W = directed(n, dens, one if name[-1] == 'B' else positive, r)
            return plant(W, r, zero_pairs, True)
        if name in ('KZC-B', 'KZC-W'):                              # the only -0 stand in a separate 5-node component
            W = sym(n, dens, one if name[-1] == 'B' else positive, r, list(range(n - 5)))
            for i in range(5):
                for j in range(5):
                    x = o['component'][i][j]
                    W[n - 5 + i][n - 5 + j] = x if name[-1] == 'W' or x == 0 else 1.0
            return W
        if name.endswith('/twin'):
            return twin(self.get(name[:-5]))
        if name == 'K-FULL-1':
            return sym(n, 0.7, one, r)
        if name == 'K-FULL-2':
            W = sym(n, 0.25, one, r)
            W[0] = [0.0] + [1.0] * (n - 1)
            for i in range(1, n):
                W[i][0] = 1.0
            return W
        if name == 'K-FULL-3':
            return sym(n, 0.75, one, r, list(range(n - 1)))
        if name == 'K-RANK':                                        # above the diagonal mostly positive, below it mostly negative
            W = zeros(n)
            for i in range(n):
                for j in range(n):
                    if i != j and r.u() < dens:
                        W[i][j] = positive(r) * (1 if (r.below(10) < 8) == (i < j) else -1)
            return W
        if name == 'PRIM-INT':
            return full(n, lambda i, j: float(r.below(19) - 9))
        if name == 'PRIM-POS':
            return full(n, lambda i, j: r.between(0, 1))
        if name in ('PRIM-SGN', 'PRIM-SGN-2'):
            return full(n, lambda i, j: r.between(-1, 1))
        if name == 'PRIM-Z':
            return full(n, lambda i, j: -0.0 if r.below(8) == 0 else r.between(-1, 1))
        if name in ('VEC-1', 'VEC-2'):
            return [[r.between(-1, 1)] for _ in range(n)]
        if name == 'EIG':
            W = zeros(n)
            for i in range(n):
                for j in range(i, n):
                    W[i][j] = W[j][i] = r.gauss()
            return W
        if name == 'EIG-HUGE':
            return scaled(self.get('EIG'), lambda x: x * 2.0 ** 600)
        if name == 'EIG-NAN':
            return put(self.get('EIG'), 2, 2, NAN)
        if name in ('K-SUM-B', 'K-SUM-W'):                          # dense, and a tail of six nodes, so that long distances occur too
            r = self.rng(name + '-draw-' + str(o['sum']))
            W = sym(n, 0.9, one if name[-1] == 'B' else positive, r, list(range(n - 6)))
            for a in range(n - 7, n - 1):
                W[a][a + 1] = W[a + 1][a] = 1.0 if name[-1] == 'B' else positive(r)
            return W
        if name in ('K-BIG-B', 'K-BIG-W', 'K-OVER'):
            return sym(n, 0.3, positive if name[-1] == 'W' else one, r)
        if name in ('PART-CI', 'PART-CX', 'PART-CY'):
            cols = {'PART-CI': 100, 'PART-CX': 3, 'PART-CY': 4}[name]
            out = []
            for c in range(cols):
                m = 3 + r.below(8)
                labels = relabel(r, m, 1 + c % 3)
                out.append([labels[r.below(m)] for _ in range(n)])
            if name == 'PART-CY':
                out[1] = [row[1] for row in self.get('PART-CX')]    # one pair of equal partitions
            return transpose(out)
        if name == 'PART-3':
            return [[float(1 + r.below(3)) for _ in range(3)] for _ in range(n)]
        if name in ('CONS-COUNT', 'CONS-SHARE'):                    # weak enough that consensus_und needs a second round (see cons_inputs)
            planted = [i % 3 for i in range(n)]
            D = zeros(n)
            r = self.rng('CONS')
            for _ in range(100):
                lab = [p if r.u() < 0.15 else r.below(3) for p in planted]
                groups = {}
                for i, x in enumerate(lab):
                    groups.setdefault(x, []).append(i)
                for g in groups.values():
                    for i in g:
                        row = D[i]
                        for j in g:
                            row[j] += 1.0
            for i in range(n):
                D[i][i] = 0.0
            return D if name == 'CONS-COUNT' else scaled(D, lambda x: x / 100)
        if name == 'LABELS':                                        # a partition with the labels 1, 2, 3
            return [[float(1 + i % 3)] for i in range(n)]
        if name in ('BIN-OK-1', 'NET-ASY'):                         # NET-ASY: a dense directed graph, for the sizes from 1,000 on
            return sym(n, dens, one, r) if name[0] == 'B' else directed(n, 0.3, one, r)
        if name in ('BIN-OK-2', 'BIN-BAD-1', 'BIN-BAD-2', 'BIN-BAD-4', 'BIN-ASY'):         # BIN-OK-1 with one change at its last edge
            W = self.get('BIN-OK-1')
            i, j = next((i, j) for i, j in reversed(pairs_of(n)) if W[i][j] != 0)
            return put(W, i, j, *{'BIN-OK-2': (0.5,), 'BIN-BAD-1': (1.0000000000000002,), 'BIN-BAD-2': (-1.0,), 'BIN-BAD-4': (2.0, 1.0), 'BIN-ASY': (1.0, 0.0)}[name])
        if name in ('BIN-BAD-3', 'NET-NONE'):
            return zeros(n)
        if name in ('PD-BAD-X', 'PD-BAD-Y'):                        # the second partition is one label longer
            return [[float(1 + r.below(4))] for _ in range(n + (name[-1] == 'Y'))]
        if name == 'PD-OK-Y':
            return self.get('PD-BAD-Y')[:-1]
        if name == 'NET-SUM':
            return directed(n, 0.3, positive, r)
        if name == 'NET-PAIR':                                      # one pair as the only edge
            i, j = sorted(r.pick(range(n), 2))
            return put(zeros(n), i, j, positive(r))
        if name == 'NET-ULP':                                       # K-OVER with one pair one ulp apart
            W = self.get('K-OVER')
            i, j = next((i, j) for i, j in pairs_of(n) if W[i][j] != 0)
            return put(W, i, j, 1.0, 1.0000000000000002)
        raise ValueError(name)

    def masked(self):
        """the regions that the mask drops: the first, the last and five others"""
        n = self.n
        return {0, n - 1} | set(self.rng('MASK').pick(range(1, n - 1), 5))


# ------------------------------------------------------------------------------------------------ the battery
def battery(kit, opt):
    for k, n in enumerate(kit.sizes):
        s = Sets(kit, n, k, opt)
        compared(kit, s, k + 1)
        refusals(kit, s, k + 1)
        beside(kit, s, k + 1)
        bodies(kit, s, k + 1)
    texts(kit)
    big(kit, opt)
    added(kit, opt)


PATH_ITEMS = ('M76', 'M77', 'M120')
FAMILY = {'RAW-S': 'con', 'RAW-A': 'con', 'NEAR': 'con', 'STD-B': 'std', 'STD-W': 'std', 'STD-S': 'std', 'MASK-B': 'std', 'MASK-W': 'std', 'PART': 'par',
          'CONS': 'par', 'PART-BAD': 'par', 'EIG': 'eig', 'EIG-HUGE': 'eig', 'EIG-NAN': 'eig', 'K-SUM-B': 'pri', 'K-SUM-W': 'pri'}
GRAPHS = {'NEAR': ['NEAR-1', 'NEAR-2'], 'K-SINK-B': ['K-SINK-B-1', 'K-SINK-B-2', 'K-SINK-B-3'], 'K-SINK-W': ['K-SINK-W-1', 'K-SINK-W-2', 'K-SINK-W-3'],
          'K-FAN': ['K-FAN-1', 'K-FAN-2'], 'K-FULL': ['K-FULL-1', 'K-FULL-2', 'K-FULL-3'],
          **{z: [z, z + '/twin'] for z in ('KZ-B', 'KZ-W', 'KZ-S', 'KZA-B', 'KZA-W', 'KZC-B', 'KZC-W')}}


def graphs(st):
    return GRAPHS.get(st, [st])


def compared(kit, s, k):
    """every line of the arm table at this size, once per graph of its set"""
    n, sums = s.n, kit.sizes[-1]
    keep = kit.mat(f'keep_{n}', [[0.0 if i in s.masked() else 1.0 for i in range(n)]])
    for row in kit.rows:
        st, item, fn = row['set'], row['item'], row['fn']
        if row['use'] != 'compared' or is_added(row) or st in ('TEXT', 'K-BIG-B', 'K-BIG-W') or st.startswith('K-SUM') and n != sums:
            continue
        family = 'rnd' if row['lane'] == '1R' else FAMILY.get(st) or ('zer' if st.startswith('KZ') else 'dir' if st.startswith('KA') else 'pri' if st.startswith('PRIM') else 'spc')
        part = kit.step(f'{family}{k}', 'a')
        tag = re.sub(r'\W+', '', row['form']).replace('_', '') if row['form'] != '(W)' and not row['form'].startswith("('") else ''
        for g in graphs(st) if st != 'PART-BAD' and st != 'PART' and st != 'CONS' else [st]:
            cid = '-'.join(x for x in (g.replace('/twin', '-e'), str(n), re.sub(r'\W+', '', item), tag) if x)
            if row['op'] == 'construct':
                kit.call(part, cid.replace('02', 'm02') if '-0.2' in row['form'] else cid, row, R=s.name(g), keep=keep)
            elif st == 'PART-BAD':
                bad = {'0': 0.0, '1.5': 1.5, '-1': -1.0, 'NaN': NAN, 'Inf': INF, '-Inf': -INF}[row['form'].split(' label ')[1]]
                ident = '' if item == 'partition_distance' else 'MATLAB:nonaninf' if bad == INF else 'stats:dummyvar:BadGroup'
                P = copy(s.get('PART-3'))
                P[n // 2][1] = bad
                m = kit.mat(f"part_bad_{word(bad)}_{n}", P)
                kit.call(part, f"bad-{n}-{item}-{word(bad)[:4]}", row, 'error:' + ident, ci=m, cx=m, cy=s.name('PART-3'))
            elif st == 'PART':
                kit.call(part, cid, row, ci=s.name('PART-CI'), cx=s.name('PART-CX'), cy=s.name('PART-CY'))
            elif st == 'CONS':
                kit.call(part, cid, row, d=s.name('CONS-COUNT' if '(d, 0, 70)' in row['form'] else 'CONS-SHARE'))
            elif row['op'] == 'prim':
                two = 'VEC' in cid
                a = s.name(g)
                if fn == 'tmul':
                    left = s.name('VEC-1') if item == 'MM6' else a
                    right = s.name('PRIM-SGN-2') if '*B' in row['form'] else s.name('VEC-2')
                    form = 'v' if 'b' in row['form'].split('*')[1] else 'M'
                    kit.call(part, f'{g}-{n}-{item}{form}', row, a=left, A=left, b=right, B=right)
                else:
                    kit.call(part, cid if not two else cid, row, 'any' if g == 'EIG-NAN' else 'ok', A=a, X=a)
            else:
                expect = 'either:MATLAB:badsubscript' if (st.startswith('KZ') and item in PATH_ITEMS) or st == 'K-RANK' else 'ok'
                fill = {'W': s.name(g), 'swaps': 5, 'ITER': 5, 'alpha': 0.2}
                if fn.startswith('kcore_'):
                    level = levels(s.get(g))
                    fill.update({'median': float(level[len(level) // 2] if len(level) % 2 else (level[len(level) // 2 - 1] + level[len(level) // 2]) // 2),
                                 'max + 1': float(level[-1] + 1)})
                kit.call(part, cid, row, expect, **fill)
    return keep


def cons_inputs(kit, sha256):
    """P2-12 section 3 promises that every consensus_und call needs more than one round of its loop. That depends on the graph and on the call's seed
    and was checked outside this repository, for the inputs with this sha256 only. So a changed input stops the generator until it is checked again."""
    h, count = hashlib.sha256(), 0
    for calls in kit.parts.values():
        for c in calls:
            if c['fn'] == 'consensus_und':
                r, k, flat = kit.mats[c['args'][0]['value']]
                h.update(json.dumps([c['id'], c['seed'], r, k, [a['value'] for a in c['args'][1:]]]).encode())
                h.update(''.join(word(x) for x in flat).encode())
                count += 1
    if count != 2 * len(kit.sizes) or h.hexdigest() != sha256:
        raise SystemExit(f'the {count} consensus_und calls are not the checked ones ({h.hexdigest()}): check the rounds of the loop again')


def levels(W):
    """the core level of every node, sorted: degree in plus degree out, the plain degree on a symmetric graph (P1-02 M25, M26)"""
    n = len(W)
    A = [[x != 0 for x in r] for r in W]
    out = [[j for j in range(n) if A[i][j]] for i in range(n)]
    into = [[i for i in range(n) if A[i][j]] for j in range(n)]
    same = all(A[i][j] == A[j][i] for i, j in pairs_of(n))
    deg = [len(out[i]) + (0 if same else len(into[i])) for i in range(n)]
    level, left, k = [0] * n, set(range(n)), 0
    while left:
        i = min(left, key=lambda v: (deg[v], v))
        k = max(k, deg[i])
        level[i] = k
        left.remove(i)
        for j in out[i] if same else out[i] + into[i]:
            deg[j] -= 1
    return sorted(level)


def texts(kit):
    part = kit.step('txt', 'a')
    lists = listed()
    ok = {t: lists[t] + ACCEPTED[t] + ([BLANKS] if t == 'proportional' else []) for t in lists}
    for t in ok:
        kit.call(part, f'text-{t}', kit.find('compared', 'TEXT', 'threshold, accepted'), **{'all accepted texts of one type': ok[t]})
    refused = [('R6', t, x) for t, x in R6] + [('R7', 'proportional', x) for x in R7] + [('R8', 'absolute', x) for x in R8] + [('R9', 'significance', x) for x in R9]
    count = {}
    for rule, t, x in refused:
        count[rule] = count.get(rule, 0) + 1
        kit.call(part, f'{rule}-r{count[rule]}', kit.find('compared', 'TEXT', 'threshold, refused') if rule == 'R6' and count[rule] == 1
                 else kit.find('refusal', rule, 'construct'), 'GV:construct:threshold', **{'the one text': [x], 'type': t})
    kit.call(part, 'R6-r0', kit.find('refusal', 'R6', 'construct'), 'GV:construct:threshold', **{'the one text': ['Inf'], 'type': 'absolute'})
    kit.call(part, 'R10-r1', kit.find('refusal', 'R10', 'construct'), 'GV:construct:threshold', **{'the one text': ['0.1']})
    kit.call(part, 'R10-a1-empty', kit.find('neighbour', 'R10', 'construct', 'type none, no value'), **{'empty list': []})
    for rule, types in (('R6', list(ok)), ('R7', ['proportional']), ('R8', ['absolute']), ('R9', ['significance'])):
        for t in types:
            kit.call(part, f'{rule}-a-{t}', kit.find('neighbour', rule, 'construct', 'the text as a number'), **{'accepted texts of one type': ACCEPTED[t]})
    for t in ok:
        kit.call(kit.step('rec', 'a'), f'text-refused-{t}', kit.find('recorded', 'TEXT', 'threshold, refused'), 'any',
                 **{'all refused texts of one type': [x for _, u, x in refused if u == t]})


def big(kit, opt):
    """n = 1,000 and 1,001 (lines 47 and 79), and eig at the sizes of ruling 141 section 5"""
    n = opt['big']
    s = Sets(kit, n, 0, opt)
    part = kit.step('big', 'a')
    for st, items in (('K-BIG-B', ('M78', 'M80')), ('K-BIG-W', ('M79',))):
        for item in items:
            kit.call(part, f'{st}-{n}-{item}', kit.find('compared', st, item), W=s.name(st))
            if item != 'M80':
                kit.call(kit.step('recbig', 'a'), f'{st}-{n}-{item}-G', kit.find('recorded', st, item), 'any', W=s.name(st))
    kit.call(part, f'EIG-{n}', kit.find('compared', 'EIG', 'eig'), A=s.name('EIG'))
    over = Sets(kit, n + 1, 0, opt).name('K-OVER')
    refuse = kit.find('refusal', 'R15', 'M78;M79;M80')
    for item in ('M78', 'M80'):
        what = 'eigenvector centrality' if item == 'M78' else 'subgraph centrality'
        kit.call(part, f'R15-r1-{item}', refuse, 'GV:measure:tooLarge', W=over, label=LABEL[item], measure=what)
        kit.call(part, f'R15-a1-{item}', refuse, W=s.name('K-BIG-B'), label=LABEL[item], measure=what)
        row = 'M78;M79' if item == 'M78' else item
        kit.call(part, f'R15-a1-{item}-run', kit.find('neighbour', 'R15', row), W=s.name('K-BIG-B'))
        kit.call(kit.step(f'own-r15-{item.lower()}', 'c', True), f'R15-r1-{item}-G', kit.find('recorded', 'R15', row), 'any', W=over)
    for m, (seed, want) in opt['eig'].items():
        kit.call(kit.step('own-eig', 'c', True), f'EIG-Q-{m}', kit.find('recorded', 'EIG-Q', 'eig'), 'any', A=kit.mat(f'EIG_{m}', python_gauss(m, seed, want)))


# ------------------------------------------------------------------------------------------------ the refusals and their neighbours (P2-12 section 5)
def refusals(kit, s, k):
    n = s.n
    part = kit.step(f'ref{k}', 'a')
    asym = kit.step(f'nei{k}', 'a')

    def own(rule, tag):
        """a step for this one call: these inputs may keep MATLAB busy for ever"""
        return kit.step(f'own-{rule.lower()}-{tag}-{k}', 'b', True, True)

    def calm(rule, tag):
        """a step for this line of the table"""
        return kit.step(f'own-{rule}-{tag}'.lower().replace(' ', ''), 'c', True)

    def m(name, W, r=None, c=None):
        return kit.mat(f'{name}_{n}', W, r, c)

    # ---- R1 to R5: construct
    R = [[x if x != 0 else 0.5 for x in row] for row in raw(n, s.rng('REF-R'), True)]
    P = s.get('PVAL')
    all_ = m('keep_all', [[1.0] * n])
    good, pgood = m('ref_R', R), m('ref_P', P)
    refuse = kit.find('refusal', 'R1', 'construct')
    row_of = {rule: kit.find('refusal', rule, 'construct') for rule in ('R1', 'R2', 'R3', 'R4', 'R5')}
    value = {'none': 0, 'absolute': 0.2, 'proportional': 0.3, 'significance': 0.05}

    def refused(cid, mat, ident, typ='none', p=EMPTY, keep=all_):
        kit.call(part, cid, row_of[cid.split('-')[0]], ident, R=mat, id=f'{cid}-{n}', type=typ, P=p, keep=keep)

    def built(cid, typ, mode, mat=good, p=pgood, keep=EMPTY, v=None, use='neighbour', where=None, form=None, expect='ok'):
        rule = cid.split('-')[0]
        kit.call(where or asym, cid + ('-run' if use == 'neighbour' else ''), kit.find(use, rule, 'construct', form or f'type {typ}'), expect, R=mat, P=p, keep=keep, value=value[typ] if v is None else v,
                 mode=mode[0], rule=mode[1])

    def nan_at(M, *spots, x=NAN):
        M = copy(M)
        for i, j in spots:
            M[i][j] = x
        return M

    wide = [row[:-1] for row in R]
    nonfinite = {'r1': nan_at(R, (4, 2), x=INF), 'r2': nan_at(R, (4, 2), x=-INF), 'r3': nan_at(R, (2, 1), (1, 2)), 'r4': nan_at(R, (3, 3)), 'r5': nan_at(R, (0, 1))}
    not_first = m('keep_not1', [[0.0] + [1.0] * (n - 1)])
    short, longer, short_one = m('keep_short', [[1.0] * (n - 1)]), m('keep_long', [[1.0] * n + [0.0]]), m('keep_short1', [[1.0] + [0.0] * (n - 2)])
    keep_one, keep_none, keep_two = m('keep_1', [[1.0] + [0.0] * (n - 1)]), m('keep_0', [[0.0] * n]), m('keep_2', [[1.0, 1.0] + [0.0] * (n - 2)])
    nsq, nsqn = m('ref_wide', wide), m('ref_wide_nan', nan_at(wide, (1, 2)))
    refused(f'R1-r1-{n}', nsq, 'GV:construct:notSquare')
    refused(f'R1-r2-{n}', nsqn, 'GV:construct:notSquare')
    for tag, M in nonfinite.items():
        refused(f'R2-{tag}-{n}', m(f'ref_R2{tag}', M), 'GV:construct:nonFinite', keep=not_first if tag == 'r5' else all_)
    refused(f'R2-r6-{n}', m('ref_R2r4', nonfinite['r4']), 'GV:construct:nonFinite', 'significance')
    pbad = {'r2': drop(P, {n - 1}), 'r3': nan_at(P, (2, 1)), 'r4': nan_at(P, (2, 1), x=INF)}
    refused(f'R3-r1-{n}', good, 'GV:construct:pvalues', 'significance')
    for tag, M in pbad.items():
        refused(f'R3-{tag}-{n}', good, 'GV:construct:pvalues', 'significance', m(f'ref_P{tag}', M))
    refused(f'R3-r5-{n}', good, 'GV:construct:pvalues', 'significance', m('ref_Pr3', pbad['r3']), short)
    refused(f'R4-r1-{n}', good, 'GV:construct:regions', keep=keep_one)
    refused(f'R4-r2-{n}', good, 'GV:construct:regions', keep=keep_none)
    refused(f'R5-r1-{n}', good, 'GV:construct:regions', keep=short)
    refused(f'R5-r2-{n}', good, 'GV:construct:regions', keep=longer)
    refused(f'R5-r3-{n}', good, 'GV:construct:regions', keep=short_one)
    huge = m('ref_huge', put(R, 4, 2, unword('7fefffffffffffff')))
    phuge, pnan = m('ref_P_huge', put(P, 2, 1, unword('7fefffffffffffff'))), m('ref_Pr3', pbad['r3'])
    refused(f'R1-a1-{n}', good, 'ok')
    refused(f'R2-a1-{n}', huge, 'ok')
    refused(f'R3-a1-{n}', good, 'ok', 'significance', pgood)
    refused(f'R3-a2-{n}', good, 'ok', 'significance', phuge)
    refused(f'R3-a3-{n}', good, 'ok', 'absolute', pnan)
    refused(f'R4-a1-{n}', good, 'ok', keep=keep_two)
    refused(f'R5-a1-{n}', good, 'ok')
    for q, typ in enumerate(value):
        built(f'R1-a1-{n}-{typ}', typ, MODES[q])
        built(f'R2-a1-{n}-{typ}', typ, MODES[(q + 1) % 4], huge)
        built(f'R4-a1-{n}-{typ}', typ, MODES[1], keep=keep_two)
        built(f'R5-a1-{n}-{typ}', typ, MODES[1], keep=all_)
    built(f'R3-a1-{n}', 'significance', MODES[1])
    built(f'R3-a2-{n}', 'significance', MODES[1], p=phuge)
    built(f'R3-a3-{n}', 'absolute', MODES[1], p=pnan)
    # ---- the accepted edge values of R6 to R10 as numbers
    edge = {'proportional': ('R7', ['1.0000000000000001', '5e-324', '1.']), 'absolute': ('R8', ['1.7976931348623158e308', '-1.7976931348623158e308', '-0']),
            'significance': ('R9', ['1.0000000000000001', '0', '-2e-324'])}
    for typ, (rule, vals) in edge.items():
        for q, x in enumerate(vals, 1):
            built(f'{rule}-a-{n}-{q}', typ, MODES[1], v=number(x))
        built(f'R6-a-{n}-{typ}', typ, MODES[1], v=number(ACCEPTED[typ][0]))
    built(f'R10-a1-{n}', 'none', MODES[1])
    # ---- what the unchecked steps do with the refused inputs
    for typ in ('none', 'absolute', 'proportional'):
        for tag, mat in (('r1', nsq), ('r2', nsqn)):
            built(f'R1-{tag}-{n}-{typ}-G', typ, MODES[1], mat, use='recorded', where=calm('R1', typ), form=f'n x (n-1), type {typ}', expect='any')
        for tag in nonfinite:
            built(f'R2-{tag}-{n}-{typ}-G', typ, MODES[1], m(f'ref_R2{tag}', nonfinite[tag]), keep=not_first if tag == 'r5' else EMPTY, use='recorded',
                  where=calm('R2', typ), form=f'NaN or Inf in R, type {typ}', expect='any')
    for tag in ('r3', 'r4'):
        built(f'R3-{tag}-{n}-G', 'significance', MODES[1], p=m(f'ref_P{tag}', pbad[tag]), use='recorded', where=calm('R3', 'p'), form='P with a NaN or an Inf', expect='any')
    for rule, tag, kp in (('R4', 'r1', keep_one), ('R4', 'r2', keep_none), ('R5', 'r1', short), ('R5', 'r2', longer), ('R5', 'r3', short_one)):
        built(f'{rule}-{tag}-{n}-G', 'none', MODES[1], keep=kp, use='recorded', where=calm(rule, 'mask'), expect='any',
              form='1 or 0 regions kept' if rule == 'R4' else 'mask too short or too long')
    for typ in ('absolute', 'proportional', 'significance'):
        built(f'R6-{n}-{typ}-G', typ, MODES[1], use='recorded', where=calm('R6', typ), form=f'the value NaN, type {typ}', expect='any')
    for rule, typ, vals in (('R7', 'proportional', R7), ('R8', 'absolute', R8), ('R9', 'significance', R9), ('R10', 'none', ['0.1'])):
        for q, x in enumerate(vals, 1):
            built(f'{rule}-r{q}-{n}-G', typ, MODES[1], v=number(x), use='recorded', where=calm(rule, 'value'), form=f'the refused value, type {typ}', expect='any')

    # ---- R11 to R14, R16, R21: weights
    W = s.get('STD-W')
    edges = [(i, j) for i, j in pairs_of(n) if W[i][j] != 0]
    a, b, late = edges[0], edges[1], edges[-1]
    tiny, sub, neg = unword('0004000000000000'), 5e-324, -5e-324
    ulp = unword(f'{int(word(W[b[0]][b[1]]), 16) + 1:016x}')
    SG = s.get('STD-S')
    weights = {
        'signed': SG, 'signed-abs': scaled(SG, abs), 'neg': put(W, *b, neg), 'neg0': put(W, *b, -0.0), 'tiny': put(W, *b, tiny), 'sub': put(W, *b, sub),
        'edge': put(W, *b, unword('0004000000000001')), 'tiny-neg': put(put(W, 0, 1, tiny), *late, -1.0), 'neg-one': put(W, *b, -1.0, 1.0),
        'tiny-asym': put(put(W, 0, 1, 0.5, 0.25), *late, tiny, 1.0), 'ulp': put(W, *b, W[b[0]][b[1]], ulp), 'plain': W,
        'asym0': put(s.get('KA-W'), *next((i, j) for i, j in pairs_of(n) if s.get('KA-W')[i][j] == 0 and s.get('KA-W')[j][i] == 0), -0.0),
        'pm0': put(W, *next((i, j) for i, j in pairs_of(n) if W[i][j] == 0), 0.0, -0.0), 'ka': s.get('KA-W')}
    B = s.get('STD-B')
    e = next((i, j) for i, j in pairs_of(n) if B[i][j] != 0 and j > i + 1)
    weights.update({'bin': B, 'bin-half': put(B, *e, 1.0, 0.0), 'bin-ka': s.get('KA-B'), 'bin-sgn': twin(put(B, *e, 1.0)),
                    'bin-pm0': put(B, *next((i, j) for i, j in pairs_of(n) if B[i][j] == 0), 0.0, -0.0)})

    def w(tag):
        return m('w_' + re.sub(r'\W', '_', tag), weights[tag])

    negw, over, notsym = 'GV:measure:negativeWeights', 'GV:measure:lengthOverflow', 'GV:measure:asymmetric'

    def weight_rule(rule, item, cases, runs, busy, **more):
        """cases: (case, matrix, identifier or None); runs: item -> function of the neighbour and recorded lines"""
        line = kit.find('refusal', rule, item)
        for case, tag, ident in cases:
            it = more.get('items', {}).get(case) or [x for x in runs]
            for i in it:
                fill = dict(W=w(tag), label=LABEL.get(i, ''), measure=more.get('measure', {}).get(i, ''), fn=more.get('fn', ''))
                suffix = f'-{i}' if len(runs) > 1 else ''
                kit.call(part, f'{rule}-{case}-{n}{suffix}', line, ident or 'ok', **fill)
                near = more.get('near', {}).get(case) or runs[i][0]
                use = 'neighbour' if ident is None else 'recorded'
                if use == 'recorded' and (rule == 'R18' or busy and k > s.opt['busy']):         # R18: MATLAB would not come back
                    continue
                where = asym if ident is None else own(rule, f'{case}{suffix}'.lower()) if busy else calm(rule, i.lower())
                kit.call(where, f'{rule}-{case}-{n}{suffix}-run', kit.find(use, rule, near[0] if use == 'neighbour' else runs[i][1], fn=near[1]),
                         'any' if ident else 'either:MATLAB:badsubscript' if rule in ('R11', 'R13') else 'ok', W=w(tag))

    pt = 'path_transitivity2'
    weight_rule('R11', 'M77', [('r1', 'signed', negw), ('r2', 'neg', negw), ('r3', 'tiny-neg', negw), ('r4', 'neg-one', negw), ('a1', 'signed-abs', None), ('a2', 'neg0', None)],
                {'M77': (('M77', pt), 'M77')}, True)
    weight_rule('R12', 'M77', [('r1', 'tiny', over), ('r2', 'sub', over), ('r3', 'tiny-asym', over), ('a1', 'edge', None)], {'M77': (('M77', pt), 'M77')}, True)
    both = ('M76;M77', pt)
    weight_rule('R13', 'M76;M77', [('r1', 'ka', notsym), ('r1b', 'bin-ka', notsym), ('r2', 'ulp', notsym), ('r3', 'bin-half', notsym), ('a1', 'plain', None), ('a1b', 'bin', None),
                                   ('a2', 'asym0', None), ('a3', 'pm0', None)], {'M76': (both, 'M76;M77'), 'M77': (both, 'M76;M77')}, True,
                items={c: ['M76'] if c in ('r1b', 'r3', 'a1b') else ['M77'] for c in ('r1', 'r1b', 'r2', 'r3', 'a1', 'a1b', 'a2', 'a3')})
    ev, sg = ('M78;M79', 'eigenvector_centrality_und'), ('M80', 'subgraph_centrality')
    say = {'M78': 'eigenvector centrality', 'M79': 'eigenvector centrality', 'M80': 'subgraph centrality'}
    weight_rule('R14', 'M78;M79;M80', [('r1', 'bin-ka', notsym), ('r2', 'ulp', notsym), ('r3', 'bin-half', notsym), ('a1', 'bin', None), ('a1w', 'plain', None), ('a2', 'bin-pm0', None)],
                {'M78': (ev, ev[0]), 'M79': (ev, ev[0]), 'M80': (sg, sg[0])}, False, measure=say,
                items={'r2': ['M79'], 'a1w': ['M79'], **{c: ['M78', 'M80'] for c in ('r1', 'r3', 'a1', 'a2')}})
    rout = {'M88': 'rout_efficiency2', 'M89': 'rout_efficiency_Erout', 'M90': 'rout_efficiency_Eloc'}
    weight_rule('R16', 'M88;M89;M90', [('r1', 'neg', negw), ('r2', 'tiny', over), ('r3', 'sub', over), ('r4', 'tiny-neg', negw), ('a1', 'plain', None), ('a2', 'neg0', None),
                                       ('a3', 'edge', None)], {i: ((i, f), i) for i, f in rout.items()}, False)
    mod = ('C1', 'modularity_und')
    weight_rule('R17', 'C1;C3', [('r1', 'ka', notsym), ('r2', 'ulp', notsym), ('a1', 'plain', None), ('a3', 'pm0', None)], {'C1': (mod, 'C1')}, False, fn='modularity_und')
    kit.call(asym, f'R17-a2-{n}-run', kit.find('neighbour', 'R17', 'modularity_dir'), W=w('ka'))
    weight_rule('R18', 'C6;C7', [('r1', 'ka', notsym), ('r2', 'ulp', notsym), ('a1', 'signed', None), ('a3', 'pm0', None)],
                {'C6': (('C6', 'modularity_louvain_und_sign'), '')}, False)
    if k == 1:
        W = directed(20, 0.4, signed, kit.rng(f"R18-a2/20/{s.opt['tune']}"))          # the seed was chosen outside this repository
        kit.call(kit.step('own-tune', 'c', True), 'R18-a2-20-run', kit.find('neighbour', 'R18', 'C8'), W=kit.mat('tune2_20', W))
    line = kit.find('refusal', 'R21', 'SWP-W')
    for case, tag, ident in (('r1', 'signed', negw), ('r2', 'neg', negw), ('a1', 'signed-abs', None), ('a2', 'neg0', None)):
        kit.call(part, f'R21-{case}-{n}', line, ident or 'ok', W=w(tag), label=LABEL['SWP-W'])
        if ident and k > s.opt['busy']:
            continue
        if ident:
            kit.call(own('R21', case), f'R21-{case}-{n}-run', kit.find('recorded', 'R21', 'SWP-W'), 'any', W=w(tag))
        else:
            kit.call(asym, f'R21-{case}-{n}-run', kit.find('neighbour', 'R21', 'SWP-W'), W=w(tag))
    kit.call(asym, f'R21-a3-{n}-run', kit.find('neighbour', 'R21', 'SWP-B'), W=w('signed'))

    # ---- R19: partitions
    base = [float(1 + i % 3) for i in range(n)]

    def labels(name, v, row=False):
        return m('ci_' + name, [v] if row else [[x] for x in v])

    bad = {'r1': NAN, 'r2': INF, 'r3': -INF, 'r4': 0.0, 'r5': -0.0, 'r6': -1.0, 'r7': 1.5, 'r8': unword('3fefffffffffffff'), 'r9': unword('3ff0000000000001')}
    cases = {c: labels(c, base[:4] + [x] + base[5:]) for c, x in bad.items()}
    lengths = {'r1': labels('short', base[:-1]), 'r2': labels('long', base + [1.0]), 'r3': labels('short0', [0.0] + base[1:-1])}
    fine = {'a1': labels('ok', base[:4] + [1.0] + base[5:]), 'a2': labels('gaps', [1.0 if x == 1 else 3.0 if x == 2 else 6.0 for x in base]), 'a3': labels('row', base, True)}
    fns = ('participation_coef', 'module_degree_zscore', 'diversity_coef_sign')
    items = ';'.join(fns)
    ident = 'GV:measure:badPartition'
    for rule, refs, accepted in (('R19a', cases, fine), ('R19b', lengths, {'a1': labels('plain', base)})):
        line = kit.find('refusal', rule, items)
        for fn in fns:
            for c, ci in refs.items():
                kit.call(part, f'{rule}-{c}-{n}-{fn}', line, ident, Ci=ci, n=n, fn=fn)
                if not (rule == 'R19a' and c == 'r2' and fn != 'diversity_coef_sign'):          # an Inf label: never started
                    kit.call(calm(rule, fn), f'{rule}-{c}-{n}-{fn}-run', kit.find('recorded', rule, fn), 'any', W=w('plain'), Ci=ci)
            for c, ci in accepted.items():
                kit.call(part, f'{rule}-{c}-{n}-{fn}', line, Ci=ci, n=n, fn=fn)
                kit.call(asym, f'{rule}-{c}-{n}-{fn}-run', kit.find('neighbour', rule, fn), W=w('plain'), Ci=ci)

    P3 = s.get('PART-3')

    def with_label(col, i, x, start=None):
        M = copy(start or P3)
        M[i][col] = x
        return M

    def nan_column(col, start=None):
        M = copy(start or P3)
        for row in M:
            row[col] = NAN
        return M

    cell = {c: with_label(1, 4, x) for c, x in (('r1', 0.0), ('r2', -0.0), ('r3', 1.5), ('r4', -INF), ('r5', unword('3fefffffffffffff')))}
    cell['r7'] = with_label(0, 4, 0.0, nan_column(1))
    agree = 'agreement'

    def two(rule, form, case, M, ident_, rec=None):
        """one refusal case of agreement: the check, then the call itself"""
        name = m(f'ag_{rule}_{case}', M)
        first = kit.find('refusal', rule, agree, f'{form}, refused, and once more on the neighbour: passed = 1')
        kit.call(part, f'{rule}-{case}-{n}', first, ident_ or 'ok', ci=name)
        if ident_:
            kit.call(calm(rule, form if rule == 'R19d' else 'cell' if rec == 'cell' else 'matrix'), f'{rule}-{case}-{n}-run', kit.find('recorded', rule, agree, rec), 'any', ci=name)
        else:
            kit.call(asym, f'{rule}-{case}-{n}-run', kit.find('neighbour', rule, agree, f'{form}, accepted labels'), ci=name)

    for c, M in cell.items():
        two('R19c', 'cell', c, M, ident, 'cell')
    flat = [[1.0, 2.0, 1.0, 3.0, 2.0, 1.0]]
    two('R19c', 'matrix', 'r6', [[1.0, 2.0, NAN, 3.0, 2.0, 1.0 + k]], ident, '1 x p matrix with one NaN')
    two('R19c', 'cell', 'a1', with_label(1, 4, 1.0), None)
    two('R19c', 'cell', 'a2', with_label(1, 4, NAN), None)
    two('R19c', 'cell', 'a3', with_label(1, 4, INF), None)
    two('R19c', 'matrix', 'a4', [flat[0] + [float(k)]], None)
    two('R19d', 'matrix', 'r1', nan_column(1), ident, 'matrix')
    two('R19d', 'cell', 'r2', nan_column(1), ident, 'cell')
    two('R19d', 'cell', 'r3', with_label(1, 4, 0.0, nan_column(0)), ident, 'cell')
    two('R19d', 'matrix', 'a1m', with_label(1, 4, 2.0, nan_column(1)), None)
    two('R19d', 'cell', 'a1c', with_label(1, 4, 2.0, nan_column(1)), None)
    if k == 1:
        line = kit.find('refusal', 'R19e', 'partition_distance')
        none = kit.mat('ci_none', [], 0, 1)
        single = kit.mat('ci_single', [[1.0]])
        kit.call(part, 'R19e-r1', line, ident, cx=none, cy=none)
        kit.call(part, 'R19e-a1', line, cx=single, cy=single)
        kit.call(calm('R19e', 'rows'), 'R19e-r1-run', kit.find('recorded', 'R19e', 'partition_distance'), 'any', cx=none, cy=none)
        kit.call(asym, 'R19e-a1-run', kit.find('neighbour', 'R19e', 'partition_distance'), cx=single, cy=single)

    # ---- R20: networks that can never swap. The refused ones have no call: MATLAB would not come back.
    def edgelist(es):
        M = zeros(n)
        for i, j in es:
            M[i][j] = M[j][i] = 1.0
        return m('swap_' + '_'.join(f'{i}{j}' for i, j in es[:4]) + f'_{len(es)}', M)

    x, y, z, q = 1, 4, 6, 8
    star = [(0, j) for j in range(1, n)]
    nets = {'r1': [(x, y)], 'r2': star, 'r3': [(x, y), (y, z), (x, z)], 'a1': [(x, y), (z, q)], 'a2': star + [(2, 3)], 'a3': [(x, y), (y, z), (x, z), (z, q)], 'a4': [(x, y)], 'a5': []}
    swap = ('randmio_und', 'randmio_dir', 'randmio_und_connected', 'randmio_dir_connected')
    line = kit.find('refusal', 'R20', ';'.join(swap))
    for fn in swap:
        for c, es in nets.items():
            it = 0 if c == 'a4' else 1
            fill = dict(W=edgelist(es), directed='_dir' in fn, iter=it, network=f'the binary network of subject s{k} (window 1, threshold 0.10)', fn=fn)
            kit.call(part, f'R20-{c}-{n}-{fn}', line, 'GV:random:noSwap' if c[0] == 'r' else 'ok', **fill)
            if c[0] == 'a':
                kit.call(asym, f'R20-{c}-{n}-{fn}-run', kit.find('neighbour', 'R20', fn), W=fill['W'], ITER=it)
        if '_dir' in fn:
            kit.call(part, f'R20-r4-{n}-{fn}', line, 'GV:random:noSwap', **{**fill, 'W': edgelist([(x, y)]), 'iter': 1})
    if k == 1:
        kit.call(asym, f'R20-a6-{n}-run', kit.find('neighbour', 'R20', 'randmio_und_signed'), W=edgelist([(x, y)]), ITER=1)

    # ---- R22: the mean over the random networks
    line = kit.find('refusal', 'R22', 'the K-ZMEAN item')
    mean = full(n, lambda i, j: 0.25 + ((i * 7 + j * 3) % 11) / 16)
    for c, M in (('r1', put(mean, 2, 1, 0.0)), ('r2', put(mean, 2, 1, -0.0)), ('a1', mean), ('a2', put(mean, 2, 1, NAN))):
        kit.call(part, f'R22-{c}-{n}', line, 'GV:random:zeroMean' if c[0] == 'r' else 'ok', M=m('mean_' + c, M), label=LABEL['ZMEAN'],
                 network=f'the weighted network of subject s{k} (window 1, threshold 0.10)')
    return refuse


# ------------------------------------------------------------------------------------------------ what tables v0.2.7 and v0.2.8 added
OWN_ERRORS = {'K-RANK': 'MATLAB:badsubscript', 'ROW-BAD': 'MATLAB:sizeDimensionsMustMatch', 'PD-BAD': 'MATLAB:assertion:failed',
              'FEW-BAD': 'MATLAB:randperm:inputKTooLarge', 'BIN-BAD': '', 'BIN-ASY': ''}                  # randomizer_bin_und gives no identifier
V027 = {'ROW-BAD', 'ROW-OK', 'PD-BAD', 'PD-OK', 'FEW-BAD', 'FEW-OK', 'FEW-POS', 'BIN-BAD', 'BIN-ASY', 'BIN-OK'}


def is_added(row):
    """the compared lines R154, which have steps of their own, so that the files of the older parts stay as they were"""
    return row['set'] in V027 or (row['set'], row['item']) == ('K-RANK', 'c_null_model_und_sign')


def added(kit, opt):
    before = set(kit.parts)
    small(kit)
    for k, n in enumerate(kit.sizes):
        s = Sets(kit, n, k, opt)
        own_errors(kit, s, k + 1)
        refusals_2(kit, s, k + 1)
    big_2(kit, opt)
    products(kit, opt)
    kit.added = set(kit.parts) - before


def few(kit, st, z, is_directed):
    """2 to 4 regions, every pair linked. The signs allow a swap at 4 regions: 1-2 and 3-4 are negative, 1-4 and 2-3 positive"""
    r = kit.rng(f"{st}/{z}/{'d' if is_directed else 'u'}")
    W = zeros(z)
    for i, j in pairs_of(z):
        sign = -1 if st != 'FEW-POS' and (i, j) in ((0, 1), (1, 3), (2, 3)) else 1
        W[i][j] = W[j][i] = sign * positive(r)
        if is_directed:
            W[j][i] = sign * positive(r)
    return W


def small(kit):
    """MATLAB's own errors on 1 to 4 regions, and their neighbours"""
    part = kit.step('few', 'a')
    for row in kit.rows:
        st, item = row['set'], row['item']
        if row['use'] != 'compared' or st[:4] not in ('FEW-', 'ROW-'):
            continue
        expect = 'error:' + OWN_ERRORS[st] if row['note'] == 'the call raises the error' else 'ok'
        if st[:3] == 'ROW':
            for p in (1002, 1999) if st == 'ROW-BAD' else (1001, 2000):
                r = kit.rng(f'{st}/{p}')
                kit.call(part, f'{st}-{p}', row, expect, ci=kit.mat(f"{st.replace('-', '_')}_{p}", [[float(1 + r.below(5)) for _ in range(p)]]))
            continue
        d = '_dir_' in item
        for z in (4,) if st == 'FEW-OK' else (2, 3):
            m = kit.mat(f"{st.replace('-', '_')}_{'d' if d else 'u'}_{z}", few(kit, st, z, d))
            kit.call(part, f"{st}-{z}-{item}-{re.sub(r'[^A-Za-z0-9]', '', row['form'])}", row, expect, W=m, swaps=5, ITER=5)


def own_errors(kit, s, k):
    """the other lines R154, at the sizes of the kit"""
    part, n = kit.step(f'err{k}', 'a'), s.n
    for row in kit.rows:
        st, item = row['set'], row['item']
        if row['use'] != 'compared' or not is_added(row) or st[:4] in ('FEW-', 'ROW-'):
            continue
        expect = 'error:' + OWN_ERRORS[st] if row['note'] == 'the call raises the error' else 'ok'
        if st == 'K-RANK':
            kit.call(part, f'{st}-{n}-{item}', row, 'either:' + OWN_ERRORS[st], W=s.name(st), swaps=5)
        elif st[:2] == 'PD':
            kit.call(part, f'{st}-{n}', row, expect, cx=s.name('PD-BAD-X'), cy=s.name(st + '-Y'))
        else:
            for g in {'BIN-BAD': [f'BIN-BAD-{q}' for q in (1, 2, 3, 4)], 'BIN-OK': ['BIN-OK-1', 'BIN-OK-2']}.get(st, [st]):
                kit.call(part, f'{g}-{n}', row, expect, W=s.name(g), alpha=0.2)


def refusals_2(kit, s, k):
    """R23, R26 and R27"""
    n = s.n
    check, near = kit.step(f'rfn{k}', 'a'), kit.step(f'nnw{k}', 'a')

    def m(name, W):
        return kit.mat(f'{name}_{n}', W)

    def calm(rule, tag):
        return kit.step(f'own-{rule}-{tag}'.lower().replace(' ', ''), 'c', True)

    line = kit.find('refusal', 'R23', 'SWP-B;SWP-W')
    nothing, less = m('swp_none', zeros(n)), m('swp_less', scaled(s.get('STD-S'), lambda x: -x if x else x))
    pair = m('swp_pair', put(zeros(n), 1, 3, 5e-324))
    for item, word_ in (('SWP-B', 'binary'), ('SWP-W', 'weighted')):
        more = dict(label=LABEL['SWP-W'], network=f'the {word_} network of subject s{k} (window 1, threshold 0.10)', weighted=item == 'SWP-W')
        for case, W in (('r1', nothing),) + ((('r2', less),) if item == 'SWP-W' else ()):
            kit.call(check, f'R23-{case}-{n}-{item}', line, 'GV:measure:swpNoWeight', W=W, **more)
            kit.call(calm('R23', item), f'R23-{case}-{n}-{item}-run', kit.find('recorded', 'R23', item), 'any', W=W)
        kit.call(check, f'R23-a1-{n}-{item}', line, W=pair, **more)
        kit.call(near, f'R23-a1-{n}-{item}-run', kit.find('neighbour', 'R23', item), W=pair)

    B, items = s.get('STD-B'), ('M81', 'M82', 'M83', 'M84', 'M120')
    i, j = next((i, j) for i, j in pairs_of(n) if B[i][j] != 0 and i > 0 and j > i + 1)
    loop, both = copy(B), put(B, i, j, 0.5, 1.0)
    loop[2][2], both[0][0] = 1.0, 1.0
    plain, half, zero = s.name('STD-B'), m('bin2_half', put(B, i, j, 0.5, 1.0)), m('bin2_neg0', put(B, i, j, -0.0))
    loop, both = m('bin2_loop', loop), m('bin2_both', both)
    no, yes = 'GV:measure:notBinary', 'GV:measure:selfLoop'
    for rule, cases in (('R26', (('r1', half, no), ('r2', both, no), ('a1', plain, None), ('a2', zero, None))), ('R27', (('r1', loop, yes), ('a1', plain, None)))):
        line = kit.find('refusal', rule, ';'.join(items))
        for item in items:
            for case, W, ident in cases:
                kit.call(check, f'{rule}-{case}-{n}-{item}', line, ident or 'ok', W=W, label=LABEL[item])
                if ident:
                    kit.call(calm(rule, item), f'{rule}-{case}-{n}-{item}-run', kit.find('recorded', rule, item), 'any', W=W)
                else:
                    kit.call(near, f'{rule}-{case}-{n}-{item}-run', kit.find('neighbour', rule, item),
                             'either:MATLAB:badsubscript' if (item, case) == ('M120', 'a2') else 'ok', W=W)


def big_2(kit, opt):
    """R24 at 1,000 and 1,001 nodes and R25 at 1,200 and 1,201. K-BIG-W and K-OVER are the matrices of big()"""
    part, n = kit.step('bg2', 'a'), opt['big']
    s, t = Sets(kit, n, 0, opt), Sets(kit, n + 1, 0, opt)
    none = Sets(kit, opt['edgeless'], 0, opt).name('NET-NONE')
    line, over = kit.find('refusal', 'R24', 'C1;C17'), 'GV:measure:tooLarge'
    for case, item, W, ident in (('r1', 'C1', t.name('K-OVER'), over), ('r1', 'C17', t.name('NET-ASY'), over), ('r2', 'C1', t.name('NET-PAIR'), over),
                                 ('a1', 'C1', s.name('K-BIG-W'), None), ('a1', 'C17', s.name('NET-ASY'), None), ('a2', 'C1', none, None)):
        kit.call(part, f'R24-{case}-{item}', line, ident or 'ok', W=W, label=LABEL[item], directed=item == 'C17')
        if ident:
            kit.call(kit.step(f'own-r24-{item.lower()}', 'c', True), f'R24-{case}-{item}-run', kit.find('recorded', 'R24', item), 'any', W=W)
        elif case == 'a2':
            kit.call(kit.step('own-r24-none', 'c', True), f'R24-{case}-{item}-run', kit.find('neighbour', 'R24', item, 'n = 1,001 without an edge'), W=W)
        else:
            kit.call(part, f'R24-{case}-{item}-run', kit.find('neighbour', 'R24', item, 'n = 1,000'), W=W)
    kit.call(part, 'R17-r3-C1', line, 'GV:measure:asymmetric', W=t.name('NET-ULP'), label=LABEL['C1'], directed=False)
    line = kit.find('refusal', 'R25', 'M38;M54')
    for case, size, ident in (('r1', 1201, 'CPM:engine:uncoveredReduction'), ('a1', 1200, None)):
        W = Sets(kit, size, 0, opt).name('NET-SUM')
        for item in ('M38', 'M54'):
            kit.call(part, f'R25-{case}-{item}', line, ident or 'ok', W=W, label=LABEL[item])
            if ident:
                kit.call(kit.step(f'own-r25-{item.lower()}', 'c', True), f'R25-{case}-{item}-run', kit.find('recorded', 'R25', item), 'any', W=W)
            else:
                kit.call(part, f'R25-{case}-{item}-run', kit.find('neighbour', 'R25', item), W=W)


def products(kit, opt):
    """X.' * X on one full signed matrix with 10 rows for each number of columns in opt['gram'], which also has the number of its draw"""
    part = kit.step('gram', 'a')
    for w, draw in opt['gram'].items():
        r = kit.rng(f'GRAM-Q/{w}/{draw}')
        X = kit.mat(f'gram_10x{w}', [[r.between(-1, 1) for _ in range(w)] for _ in range(10)])
        kit.call(part, f'GRAM-Q-10x{w}', kit.find('recorded', 'GRAM-Q', 'gram'), X=X)


# ------------------------------------------------------------------------------------------------ recorded beside an arm E line (P2-12 section 7)
def beside(kit, s, k):
    for row in kit.rows:
        st, item = row['set'], row['item']
        if row['use'] != 'recorded' or row['lane'] == '2J' or re.match(r'R\d', st) or st in ('TEXT', 'EIG-Q', 'GRAM-Q', 'K-BIG-B', 'K-BIG-W'):
            continue
        busy = row['limit'] == 'own step'
        for g in graphs(st):
            part = kit.step(f'own-long-{k}', 'b', True, True) if busy else kit.step(f'rec{k}', 'a')
            tail = 'bundled' if row['from'] == 'bundled' else 'G'
            kit.call(part, f'{g}-{s.n}-{item}-{tail}', row, 'any', W=s.name(g))


# ------------------------------------------------------------------------------------------------ construct against ref_phase1 (trial only)
def constructs(kit, n):
    """On matrices without a -0 the steps of ref_g4fn and those of ref_phase1's mode construct give the same words, for every type, mode and
    weight rule, with and without a mask (ruling 140 section 2)."""
    r = kit.rng('constructs')
    part = kit.step('con0', 'a')
    P = full(n, lambda i, j: (1 + r.below(200)) / 1000)
    for i, j in pairs_of(n):
        P[j][i] = P[i][j]
    P = put(P, 0, 1, 0.05)
    drop3 = {1, n // 2, n - 1}
    keep = [0.0 if i in drop3 else 1.0 for i in range(n)]
    mats = {'sym': raw(n, r, True), 'asym': raw(n, r, False), 'pval': P}
    here = {k: kit.mat(f'con0_{k}', M) for k, M in mats.items()}
    old = {k: kit.old_mat(f'con0_{k}', M) for k, M in mats.items()}
    masks = {'all': (EMPTY, []), 'masked': (kit.mat('con0_keep', [keep]), [int(x) for x in keep])}
    for typ, value in (('none', '0'), ('absolute', '0.2'), ('proportional', '0.3'), ('significance', '0.05')):
        row = kit.find('neighbour', 'R5', 'construct', f'type {typ}')
        for mode, rule in MODES:
            for g in ('sym', 'asym'):
                for m, (mine, theirs) in masks.items():
                    cid = kit.call(part, f"con0-{typ}-{mode}-{rule or 'none'}-{g}-{m}", row, R=here[g], P=here['pval'], keep=mine, value=float(value), mode=mode, rule=rule)
                    kit.old_construct.append({'case': cid, 'matrix': old[g], 'pvalues': old['pval'] if typ == 'significance' else '', 'mask': theirs, 'type': typ,
                                              'value': value, 'mode': mode, 'neg_rule': rule, 'rank': 'signed'})
                    kit.pair(f'{cid}:W', f'oldc:{cid}:W', 'construct of ref_g4fn against construct of ref_phase1', True)


# ------------------------------------------------------------------------------------------------ the clean bodies on ordinary graphs
def bodies(kit, s, k):
    """Where no DEVIATIONS row is in force, a clean body, GraphVar's or BCT's function and the older body of drivers/ref_phase1.m give the same
    words. The older bodies are called through that driver's mode g1measures."""
    n = s.n
    part = kit.step(f'bod{k}', 'a')
    long_, fan, empty = 'K-LONG', 'K-FAN', 'K-EMPTY'
    plan = [('STD-B', 'M05', long_), ('KA-B', 'M05', long_), ('STD-B', 'M75', long_), ('KA-B', 'M75', long_), ('STD-B', 'M26', 'KA-B'), ('KA-B', 'M26', None),
            ('STD-B', 'M76', None), ('STD-W', 'M77', None), ('STD-B', 'M120', None), ('STD-B', 'M78', None), ('STD-W', 'M79', None)]
    plan += [(g, i, long_) for g in ('STD-B', 'KA-B') for i in ('M06', 'M07', 'M08', 'M09', 'M10', 'M11', 'M62', 'M63')]
    plan += [(g, i, fan) for g in ('STD-W', 'KA-W') for i in ('M65', 'M67', 'M69', 'M71', 'M73')] + [('KA-W', i, empty) for i in ('M68', 'M72')]
    plan += [(g, i, 'K-ABSORB') for g in ('STD-W', 'KA-W') for i in ('M60', 'M61')]
    line = {'M76': ('K-WALK', 'M77'), 'M77': ('K-WALK', 'M77'), 'M120': ('KA-NAN', 'M120'), 'M78': ('K-BIG-B', 'M78'), 'M79': ('K-BIG-W', 'M79'), 'M26': ('KA-B', 'M26')}
    genuine = {'M05': 'KZ-B', 'M75': 'KZ-B', 'M26': 'KZ-B', 'M11': 'KZ-B', 'M62': 'KZ-B', 'M63': 'KZ-B', 'M76': 'STD-B', 'M77': 'STD-W', 'M120': 'KZ-B', 'M78': 'MASK-B', 'M79': 'MASK-W',
               **{f'M0{i}': 'KZ-B' for i in (6, 7, 8, 9)}, 'M10': 'KZ-B', **{f'M{i}': 'KZ-W' for i in (60, 61, 65, 67, 68, 69, 71, 72, 73)}}
    old = {}
    for g, item, st in plan:
        row = kit.find('compared', *(line[item] if item in line else (st, item)))
        a = kit.call(part, f'body-{g}-{n}-{item}', row, W=s.name(g))
        b = kit.call(part, f'body-{g}-{n}-{item}-G', kit.find('compared', genuine[item], item), W=s.name(g))
        out = 'EBC' if item == 'M61' else 'BC' if item == 'M60' else 'out'
        kit.pair(f'{a}:{out}', f'{b}:out', 'clean body against the genuine function')
        if item not in ('M78', 'M79', 'M120'):
            key = f'{g.replace("-", "_")}_{n}'
            old.setdefault((key, g), []).append(item)
            kit.pair(f'{a}:{out}', f'old:{kit.prefix}{key}:{item}', 'clean body against the older body')
    for (key, g), items in old.items():
        kit.old_measures.append({'case': kit.prefix + key, 'graph': {'matrix': kit.old_mat(key, s.get(g))}, 'measures': items})
