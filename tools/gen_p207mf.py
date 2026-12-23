"""Inputs of the batteries ref-p207m and ref-p207f and of their trial: matrices for inv(A), graphs for the mean first passage time.

usage: python3 -I -B tools/gen_p207mf.py RUN SEED DRAWS.json OUTDIR [NAMES]
  RUN         m, f or t: which table of cases
  SEED        a text without a slash
  DRAWS.json  {"<name>": <attempt>, ...}: the attempt of a case, 0 if it isn't named
  NAMES       a file with one name per line: only these cases are written
Writes OUTDIR/bNN/p207d_inv1.json   {"mats":   [{"name", "n", "A"}]}   or
       OUTDIR/bNN/p207d_mfpt1.json  {"graphs": [{"name", "n", "W"}]}, one file per block, at most 33 MB
       OUTDIR/blocks.txt            the blocks in their order, one per line; four in a row are a group
       OUTDIR/keep.txt              block, case and output, with tabs between: outputs whose words are kept
and prints the number of cases, of blocks, the largest file and the digest of the whole folder.
Hex words are 16-hex big-endian binary64. Matrices are column-major; W(i, j) is the weight of the edge from i to j.
Everything is made up. Each case has its own random.Random("p207mf/RUN/SEED/NAME/ATTEMPT"). Only random(), whole-number draws, + - *, literals and ldexp
make the numbers, so the files are byte-identical on every machine.
"""
import hashlib, json, math, os, random, struct, sys

LIMIT = 33_000_000                       # bytes of one input file
MOST = {"m": 10 ** 9, "f": 10 ** 9, "t": 5}      # cases of one input file
GROUP, MAX_BLOCKS = 4, 96
OFFSET = {"m": 0, "f": 4}


# ---- pieces ----
def weight(r):
    return 0.05 + 0.95 * r.random()


def ten(e):
    return float("1e%d" % e)


def dens(n):
    return 0.6 if n <= 30 else 0.3 if n <= 160 else 0.15


# ---- matrices, column by column ----
def bell(r, n):
    u = r.random
    return [u() + u() + u() - u() - u() - u() for _ in range(n * n)]


def holes(r, n):
    """each entry 0 with probability 0.3"""
    return [0.0 if r.random() < 0.3 else x for x in bell(r, n)]


def near(r, n, e=-15):
    """row 2 is row 1 times (1 + 10^e u), entry by entry"""
    A, t = bell(r, n), ten(e)
    for j in range(n):
        A[1 + j * n] = A[j * n] * (1.0 + t * r.random())
    return A


def scaled(r, n):
    """each row times a drawn power of ten, -8 to 8"""
    A = bell(r, n)
    s = [ten(r.randint(-8, 8)) for _ in range(n)]
    return [x * s[q % n] for q, x in enumerate(A)]


def diagonal(r, n):
    """random(), plus n on the diagonal"""
    A = [r.random() for _ in range(n * n)]
    for i in range(n):
        A[i * (n + 1)] += float(n)
    return A


def cycle(r, n):
    """scaled cyclic permutation: column j holds one number, in row j + 1 (mod n); two of the numbers are times 1e300 and 1e-300"""
    d = [weight(r) for _ in range(n)]
    o = list(range(n))
    r.shuffle(o)
    d[o[0]] *= ten(300)
    d[o[1]] *= ten(-300)
    A = [0.0] * (n * n)
    for j in range(n):
        A[(j + 1) % n + j * n] = d[j]
    return A


def ends(r, n):
    """first row times 1e200, last row times 1e-200"""
    A = bell(r, n)
    for j in range(n):
        A[j * n] *= ten(200)
        A[n - 1 + j * n] *= ten(-200)
    return A


def gap(r, n):
    """one drawn column is 0"""
    A = bell(r, n)
    j = r.randrange(n)
    A[j * n:(j + 1) * n] = [0.0] * n
    return A


def one_nan(r, n):
    A = bell(r, n)
    A[r.randrange(n * n)] = math.nan
    return A


# ---- graphs ----
def loops(r, W, n):
    """up to 5 nodes: a drawn self-weight on every node"""
    if n <= 5:
        for i in range(n):
            W[i * (n + 1)] = weight(r)
    return W


def directed(r, n, p=None, binary=False):
    """drawn again until every row and every column has a weight"""
    p, u = dens(n) if p is None else p, r.random
    while True:
        W = [0.0] * (n * n)
        for j in range(n):
            for q in range(j * n, (j + 1) * n):
                if q != j * (n + 1) and u() < p:
                    W[q] = 1.0 if binary else 0.05 + 0.95 * u()
        if all(any(W[i::n]) and any(W[i * n:(i + 1) * n]) for i in range(n)):
            return loops(r, W, n)


def undirected(r, n, p=None, binary=False):
    """drawn again until connected"""
    p = dens(n) if p is None else p
    while True:
        W = [0.0] * (n * n)
        for j in range(n):
            for i in range(j + 1, n):
                if r.random() < p:
                    W[i + j * n] = W[j + i * n] = 1.0 if binary else weight(r)
        seen, st = {0}, [0]
        while st:
            for v, x in enumerate(W[st.pop()::n]):
                if x and v not in seen:
                    seen.add(v)
                    st.append(v)
        if len(seen) == n:
            return loops(r, W, n)


def signed(r, n):
    """each weight negative with probability 0.2"""
    return [(-x if x and r.random() < 0.2 else x) for x in directed(r, n)]


def signed_zero(r, n):
    """the same, and each missing edge is -0 with probability 0.5"""
    return [(-0.0 if x == 0 and r.random() < 0.5 else x) for x in signed(r, n)]


def dring(r, n):
    """directed ring through the nodes in a drawn order"""
    o = list(range(n))
    r.shuffle(o)
    W = [0.0] * (n * n)
    for a, b in zip(o, o[1:] + o[:1]):
        W[a + b * n] = weight(r)
    return W


def other(r, n):
    """two different nodes"""
    while True:
        i, j = r.randrange(n), r.randrange(n)
        if i != j:
            return i, j


def ring_plus(r, n):
    """the ring and one drawn edge more"""
    W = dring(r, n)
    while True:
        i, j = other(r, n)
        if not W[i + j * n]:
            W[i + j * n] = weight(r)
            return W


def sparse(r, n):
    """the ring and 2 n drawn edges; an edge drawn twice has its last weight"""
    W = dring(r, n)
    for _ in range(2 * n):
        i, j = other(r, n)
        W[i + j * n] = weight(r)
    return loops(r, W, n)


def core(r, n, c, d, sink=False):
    """nodes 1 to c: a ring, and each other edge among them with probability d. The others have edges into 1 to c only, one fixed and the rest with
    probability d. With sink, node c keeps only a self-weight."""
    W = [0.0] * (n * n)
    for j in range(c):
        for i in range(n):
            fixed = j == (i + 1) % c if i < c else j == (i - c) % c
            if fixed or (i != j and r.random() < d):
                W[i + j * n] = weight(r)
    loops(r, W, n)
    if sink:
        W[c - 1::n] = [0.0] * n
        W[(c - 1) * (n + 1)] = weight(r)
    return W


def sources(r, n, sink=False):
    return core(r, n, r.randrange((2 * n + 2) // 3, n), dens(n), sink)


def stripped(r, n):
    """1 to n / 10 drawn nodes lose all outgoing edges"""
    W = directed(r, n)
    k = r.randint(1, max(1, n // 10))
    o = list(range(n))
    r.shuffle(o)
    for i in o[:k]:
        W[i::n] = [0.0] * n
    return W


def spread(r, n):
    """row i, from 0, times 10^-floor(20 i / n)"""
    s = [ten(-(20 * i // n)) for i in range(n)]
    return [x * s[q % n] for q, x in enumerate(directed(r, n))]


def lattice(r, n):
    """nearly equal weights along a circle"""
    W = [0.0] * (n * n)
    weak = ten(-r.randint(1, 12))
    q = r.randint(1, 4)
    w = [weight(r) for _ in range(2 * q)]
    for i in range(n):
        for k in range(1, q + 1):
            W[i + ((i + k) % n) * n] = w[k - 1] * (1.0 + weak * r.random())
            W[i + ((i - k) % n) * n] = w[q + k - 1] * (1.0 + weak * r.random()) if r.random() < 0.9 else 0.0
    for i in range(n):
        if not any(W[i::n]):
            W[i + ((i + 1) % n) * n] = weight(r)
    return loops(r, W, n)


def balance(r, n, e):
    """no self-weights; in every row the last weight is minus the running sum of the others, plus 10^-e"""
    W = [0.0] * (n * n)
    for i in range(n):
        off = [j for j in range(n) if j != i]
        v = [0.1 + 0.9 * r.random() for _ in off]
        s = 0.0
        for x in v[:-1]:
            s += x
        v[-1] = -s + ten(-e)
        for j, x in zip(off, v):
            W[i + j * n] = x
    return W


def copies(r, n, c, e):
    """c separate copies of one balance graph, n nodes together"""
    m = n // c
    B = balance(r, m, e)
    W = [0.0] * (n * n)
    for b in range(c):
        for j in range(m):
            for i in range(m):
                W[b * m + i + (b * m + j) * n] = B[i + j * m]
    return W


def pair(r, n):
    """an undirected graph on n - 2 nodes and a separate pair, nodes in a drawn order"""
    m = n - 2
    B = undirected(r, m)
    o = list(range(n))
    r.shuffle(o)
    W = [0.0] * (n * n)
    for j in range(m):
        for i in range(m):
            W[o[i] + o[j] * n] = B[i + j * m]
    W[o[m] + o[m + 1] * n] = W[o[m + 1] + o[m] * n] = weight(r)
    return W


def exits(r, n):
    """the last node has no outgoing edge, the one before it only the edge to the last"""
    W = directed(r, n, 0.3)
    W[n - 1::n] = W[n - 2::n] = [0.0] * n
    W[n - 2 + (n - 1) * n] = 1.0
    return W


def small(r, n, e):
    """undirected, every weight times 2^e"""
    return [math.ldexp(x, e) for x in undirected(r, n, 0.6)]


def regular(r, n, k):
    """undirected, every weight 1, every node with the same number of neighbours: k drawn distances on a ring through the nodes in a drawn order"""
    while True:
        d = list(range(1, n // 2 + 1))
        r.shuffle(d)
        g = n
        for x in d[:k]:
            while x:
                g, x = x, g % x
        if g == 1:      # connected
            break
    o = list(range(n))
    r.shuffle(o)
    W = [0.0] * (n * n)
    for x in d[:k]:
        for a in range(n):
            i, j = o[a], o[(a + x) % n]
            W[i + j * n] = W[j + i * n] = 1.0
    return W


def listed(r, n, s):
    """directed graph from a list "from to weight, ...", nodes from 1; every other entry is +0"""
    W = [0.0] * (n * n)
    for e in filter(None, s.split(",")):
        i, j, x = e.split()
        W[int(i) - 1 + (int(j) - 1) * n] = float(x)
    return W


MATS = {"bell": bell, "holes": holes, "near": near, "scaled": scaled, "diagonal": diagonal, "cycle": cycle, "ends": ends, "gap": gap, "one_nan": one_nan}
GRAPHS = {"directed": directed, "weighted": undirected, "binary": lambda r, n: undirected(r, n, None, True), "signed": signed,
          "dense": lambda r, n: directed(r, n, 0.8), "sparse": sparse, "sources": sources, "sources_sink": lambda r, n: sources(r, n, True),
          "stripped": stripped, "directed_binary": lambda r, n: directed(r, n, None, True), "signed_zero": signed_zero, "spread": spread, "lattice": lattice,
          "core": core, "ring_plus": ring_plus, "balance": balance, "copies": copies, "pair": pair, "exits": exits, "small": small, "listed": listed,
          "regular": regular,
          "one": lambda r, n: [weight(r)]}
SWEEP_MATS = ("bell", "holes", "near", "scaled", "diagonal")
SWEEP_GRAPHS = ("directed", "weighted", "binary", "signed", "dense", "sparse", "sources", "sources_sink", "stripped", "directed_binary", "signed_zero",
                "spread", "lattice")
LEAST = {"sources": 3, "sources_sink": 3}      # fewer nodes: "directed"

# (n, "from to weight, from to weight, ...") for each run
LISTS = {
    "m": [
        (9, "1 1 -6, 1 2 3, 1 5 3, 2 1 -1, 2 3 -3, 2 4 1, 2 6 -2, 2 7 -1, 2 8 -1, 3 2 2, 3 3 -2, 4 2 1, 5 1 1, 5 9 -3, 6 2 3, 7 2 1, 8 2 1, 9 5 3"),
        (9, "1 2 -1, 1 5 -1, 1 6 -1, 1 9 1, 2 1 1, 2 3 1, 2 4 1, 3 2 1, 4 2 1, 5 1 1, 5 7 -1, 6 1 1, 7 5 1, 7 8 1, 8 7 -1, 9 1 -1"),
        (9, "1 2 1, 1 3 1, 1 7 1, 2 1 -1, 2 6 -1, 2 9 1, 3 1 1, 3 4 1, 4 3 -1, 4 5 1, 5 4 -1, 5 8 -1, 6 2 1, 7 1 1, 8 5 -1, 9 2 1"),
        (9, "1 2 1, 1 7 1, 1 9 1, 2 1 1, 2 3 -1, 2 6 1, 3 2 -1, 3 4 -1, 4 3 1, 4 5 -1, 5 4 -1, 5 8 -1, 6 2 -1, 7 1 -1, 8 5 1, 9 1 -1"),
        (10, "1 2 1, 1 3 -2, 2 1 3, 2 4 -3, 3 1 -2, 3 6 -3, 3 8 -1, 4 2 2, 4 5 -1, 5 4 -1, 6 3 1, 6 7 2, 7 6 3, 10 1 2, 10 10 -2"),
        (11, "1 2 -1, 1 4 1, 2 8 1, 2 11 1, 3 2 -1, 3 7 1, 3 10 -1, 4 1 -1, 4 6 -1, 5 2 1, 6 4 -1, 7 3 1, 8 2 -1, 10 3 -1, 11 2 -1"),
    ],
    "f": [
        (9, "1 2 1, 2 1 1, 2 3 1, 2 7 1, 3 2 -1, 3 9 -1, 4 2 1, 4 5 1, 4 8 1, 5 6 1, 6 5 -1, 7 2 -1, 8 4 1, 9 3 -1"),
        (9, "1 2 3, 1 4 2, 1 5 -3, 1 7 -1, 2 1 1, 2 3 3, 3 2 1, 3 6 -1, 4 1 2, 4 9 -1, 5 1 -1, 6 3 3, 6 8 -1, 7 1 3, 8 6 -3, 9 4 -3"),
        (10, "1 2 -2, 1 10 1, 2 1 -3, 2 3 -2, 3 6 -1, 4 3 3, 4 5 1, 4 9 2, 5 4 1, 5 7 1, 6 3 -3, 7 5 -3, 7 8 -1, 8 7 -3, 9 4 3, 10 1 1"),
        (10, "1 2 1, 1 3 1, 1 4 -1, 2 1 2, 3 1 2, 4 1 3, 4 5 2, 4 7 -1, 5 4 1, 5 6 -1, 6 5 3, 6 8 -1, 7 4 3, 7 9 2, 8 6 1, 9 7 -2, 10 8 1"),
        (11, "1 2 -1, 1 7 -1, 2 1 -1, 2 3 1, 3 2 -1, 3 5 -1, 4 3 1, 4 6 1, 5 3 -1, 6 4 -1, 7 1 -1, 7 9 -1, 7 10 -1, 8 5 -1, 9 7 -1, 10 7 -1, 11 10 1"),
        (11, "1 2 -3, 1 3 -3, 1 5 3, 1 7 2, 1 10 -1, 2 1 2, 3 1 3, 3 4 -3, 4 3 3, 4 6 -1, 5 1 -1, 6 4 3, 6 8 1, 6 9 3, 7 1 -3, 7 11 -2, 8 6 -2, 8 8 2, 9 6 3, 9 9 -3, 10 1 2, 11 7 1, 11 11 -1"),
    ],
    "t": [(4, ""), (4, "1 2 1, 2 3 1, 3 4 1"), (7, "1 2 1, 2 3 2, 3 1 1, 3 5 1, 5 6 1, 6 7 3, 7 1 1, 6 2 1")],
}


# ---- the tables ----
def table(run):
    """[(sort, kind, n, parameters, kept outputs)]; a case's number is its place, from 1"""
    T = []
    mat = lambda kind, n, *p, keep=(): T.append(("inv1", kind, n, p, keep))
    gra = lambda kind, n, *p, keep=(): T.append(("mfpt1", kind, n, p, keep))
    if run == "t":
        for n in (44, 45, 64):
            mat("bell", n)
        mat("bell", 65, keep=("Z",))
        mat("gap", 7)
        mat("near", 20, -14)
        mat("one_nan", 9)
        mat("holes", 31)
        mat("scaled", 52)
        for kind, n in (("one", 1), ("directed", 37), ("weighted", 45), ("binary", 44), ("signed", 14), ("sparse", 64), ("sources", 65), ("sources_sink", 9),
                        ("stripped", 23), ("spread", 16), ("lattice", 30), ("directed", 130), ("weighted", 200)):
            gra(kind, n)
        gra("core", 70, 40, 0.3, keep=("probe_gehrd_A",))
        gra("balance", 4, 13)
        gra("balance", 7, 12)
    else:
        o = OFFSET[run]
        for n in range(2, 501):
            mat(SWEEP_MATS[(n + o) % 5], n)
            for k in ((n + o) % 13, (n + o + 10) % 13):
                kind = SWEEP_GRAPHS[k]
                gra(kind if n >= LEAST.get(kind, 2) else "directed", n)
        for n in (145, 153, 161, 177, 185, 193, 209, 217, 225, 241, 249, 289, 321, 353, 417, 449, 481):
            for _ in range(2):
                mat("bell", n, keep=("Z",))
        for n in (2, 3, 12, 50):
            mat("cycle", n, keep=("Z",))
            mat("ends", n, keep=("Z",))
        cores = [(n, c) for c, ns in ((34, (60, 100, 268, 379)), (66, (100, 268)), (98, (268, 379)), (258, (379,)), (354, (379,))) for n in ns for _ in range(2)]
        cores += [(100, c) for c in (35, 36, 67)]
        cores += [(n, c) for n in (51, 60, 100, 268, 379) for c in (33, 34, 40, 50, 51) if n < 60 or c != 34]
        for n, c in cores:
            gra("core", n, c, 0.3, keep=("probe_gehrd_A",))
        for n in (417, 418, 438, 439, 459, 460, 481, 482, 500):
            for kind in ("directed", "weighted", "binary"):
                gra(kind, n)
        for n in (268, 379, 454, 500):
            for _ in range(2):
                gra("ring_plus", n)
        if run == "m":
            gra("listed", 1, "1 1 nan")
            gra("listed", 1, "1 1 inf")
        for n, e in ((3, 13), (5, 12), (6, 12), (12, 11)):
            for _ in range(2):
                gra("balance", n, e)
        for c in (2, 3):
            for _ in range(2):
                gra("copies", 3 * c, c, 14)
        for n in (40, 200, 379):
            gra("pair", n)
        for n in (12, 60):
            gra("exits", n)
        for n in (10, 12, 60):
            gra("small", n, -1030)
    for n, s in LISTS[run]:
        gra("listed", n, s)
    return T


# (kind, n, parameters ...) for a run and its seed, or for a run and every seed (None). Their names follow those of the table, in this order;
# a new line goes to the end
MORE = {
    ("m", "20261223"): [
        ("sources_sink", 3),
        ("sources_sink", 3),
        ("core", 12, 2, 0.3, True),
        ("core", 100, 2, 0.3, True),
        ("signed", 6),
        ("signed", 20),
        ("signed_zero", 32),
        ("signed", 9),
        ("signed_zero", 32),
        ("signed_zero", 6),
        ("signed", 9),
        ("balance", 5, 12),
        ("signed_zero", 32),
        ("holes", 2),
        ("gap", 5),
        ("gap", 12),
        ("lattice", 437),
        ("lattice", 385),
        ("lattice", 193),
        ("ring_plus", 200),
        ("ring_plus", 379),
        ("ring_plus", 454),
        ("ring_plus", 268),
        ("ring_plus", 379),
        ("ring_plus", 200),
        ("ring_plus", 379),
        ("ring_plus", 379),
        ("ring_plus", 500),
        ("lattice", 437),
        ("regular", 7, 2),
        ("regular", 33, 16),
        ("regular", 50, 1),
        ("regular", 100, 10),
        ("regular", 268, 40),
        ("regular", 379, 1),
        ("regular", 454, 60),
        ("regular", 100, 15),
        ("regular", 80, 15),
        ("regular", 454, 29),
        ("ring_plus", 454),
        ("ring_plus", 500),
        ("lattice", 86),
        ("lattice", 100),
        ("sources_sink", 6),
        ("stripped", 4),
        ("core", 80, 2, 0.3),
        ("core", 80, 3, 0.3),
        ("core", 100, 8, 0.3),
        ("core", 100, 20, 0.3),
        ("core", 268, 20, 0.3),
        ("listed", 2, "1 2 0.5,2 1 0.25"),
        ("core", 127, 4, 0.3),
    ],
    ("f", None): [
        ("regular", 7, 2),
        ("regular", 50, 1),
        ("regular", 100, 10),
        ("regular", 268, 40),
        ("regular", 379, 1),
        ("regular", 454, 60),
        ("core", 100, 2, 0.3),
        ("core", 100, 8, 0.3),
        ("core", 268, 20, 0.3),
    ],
}


def cases(run, seed):
    """[(name, number, sort, kind, n, parameters, kept outputs)] in the order of the names"""
    if "/" in seed or not seed:
        raise ValueError("seed")
    T = [(k + 1,) + c for k, c in enumerate(table(run))]
    random.Random("p207mf/%s/%s/order" % (run, seed)).shuffle(T)
    for kind, n, *p in MORE.get((run, None), []) + MORE.get((run, seed), []):
        T.append((len(T) + 1, "inv1" if kind in MATS else "mfpt1", kind, n, tuple(p), ()))
    return [("%s%04d" % (run, k + 1),) + c for k, c in enumerate(T)]


def make(run, seed, case, attempt):
    """the n x n words of a case at an attempt, column-major"""
    name, _, sort, kind, n, par, _ = case
    X = (MATS if sort == "inv1" else GRAPHS)[kind](random.Random("p207mf/%s/%s/%s/%d" % (run, seed, name, attempt)), n, *par)
    if len(X) != n * n:
        raise ValueError(name)
    return X


# ---- the files ----
KEY = {"inv1": ("mats", "A"), "mfpt1": ("graphs", "W")}


def text(sort, case, X):
    return '{"name":"%s","n":%d,"%s":["%s"]}' % (case[0], case[4], KEY[sort][1], struct.pack(">%dd" % len(X), *X).hex(" ", 8).replace(" ", '","'))


def length(case):
    return len(text(case[2], case, [0.0])) + 19 * (case[4] ** 2 - 1) + 1


def blocks(run, C):
    """[(sort, [case, ...])]: the matrices, then the graphs, each in the order of the names"""
    B = []
    for sort in ("inv1", "mfpt1"):
        size = LIMIT
        for c in C:
            if c[2] == sort:
                if not B or B[-1][0] != sort or size + length(c) > LIMIT or len(B[-1][1]) == MOST[run]:
                    B.append((sort, []))
                    size = 20
                B[-1][1].append(c)
                size += length(c)
    if len(B) > MAX_BLOCKS:
        raise ValueError("%d blocks" % len(B))
    return B


def digest(out):
    """sha256 over the lines "sha256  path" of all files, sorted by path"""
    L = []
    for d, _, fs in os.walk(out):
        for f in fs:
            p = os.path.join(d, f)
            h = hashlib.sha256()
            with open(p, "rb") as g:
                while b := g.read(1 << 20):
                    h.update(b)
            L.append((os.path.relpath(p, out), h.hexdigest()))
    return hashlib.sha256("".join("%s  %s\n" % (h, p) for p, h in sorted(L)).encode()).hexdigest()


def write(run, seed, draws, out, only=None):
    """returns (cases, blocks, bytes of the largest file)"""
    C = cases(run, seed)
    names = {c[0] for c in C}
    for what in (draws, only or ()):
        if not set(what) <= names:
            raise ValueError("unknown names: %s" % sorted(set(what) - names))
    if any(type(t) is not int or t < 0 for t in draws.values()):
        raise ValueError("an attempt is a whole number from 0")
    if only is not None:
        C = [c for c in C if c[0] in only]
    if not C:
        raise ValueError("no case")
    os.makedirs(out)
    B, keep, most = blocks(run, C), [], 0
    for k, (sort, cs) in enumerate(B):
        b = "b%02d" % (k + 1)
        os.mkdir(os.path.join(out, b))
        p = os.path.join(out, b, "p207d_%s.json" % sort)
        with open(p, "w", newline="\n") as f:
            f.write('{"%s":[' % KEY[sort][0])
            for q, c in enumerate(cs):
                f.write("," * (q > 0) + text(sort, c, make(run, seed, c, draws.get(c[0], 0))))
                keep += ["%s\t%s\t%s\n" % (b, c[0], o) for o in c[6]]
            f.write("]}")
        most = max(most, os.path.getsize(p))
    if most > LIMIT:
        raise ValueError("a file of %d bytes" % most)
    with open(os.path.join(out, "blocks.txt"), "w", newline="\n") as f:
        f.writelines("b%02d\n" % (k + 1) for k in range(len(B)))
    with open(os.path.join(out, "keep.txt"), "w", newline="\n") as f:
        f.writelines(keep)
    return len(C), len(B), most


def main(argv):
    if len(argv) not in (4, 5) or argv[0] not in LISTS:
        sys.exit(__doc__)
    run, seed, draws, out = argv[:4]
    with open(draws) as f:
        D = json.load(f)
    only = None
    if len(argv) == 5:
        with open(argv[4]) as f:
            only = set(f.read().split())
    n, b, most = write(run, seed, D, out, only)
    print("cases %d\nblocks %d\ngroups %d\nlargest %d\nkit %s" % (n, b, -(-b // GROUP), most, digest(out)))


if __name__ == "__main__":
    main(sys.argv[1:])
