"""Inputs of the battery ref-p207d (mean first passage time): matrices for inv(A), graphs for BCT's function and GraphVar's wrapper.

usage: python3 -I -B tools/gen_p207d.py OUTDIR
Writes p207d_inv1.json  {"mats":   [{"name", "group", "n", "seed", "A"}]}   n <= 379
       p207d_inv2.json  the same, 380 <= n <= 401
       p207d_inv3.json  the same, n > 401
       p207d_mfpt1.json {"graphs": [{"name", "group", "n", "seed", "W"}]}   n <= 200
       p207d_mfpt2.json the same, 201 <= n <= 379
       p207d_mfpt3.json the same, 380 <= n <= 401
       p207d_mfpt4.json the same, n > 401
No file is above 33 MB.
Hex words are 16-hex big-endian binary64. Matrices are column-major; W(i, j) is the weight of the edge from i to j.
Everything is made up: one random.Random(seed) per matrix or graph, seeds 270701 to 279999; "seed" is null where nothing is drawn.
Matrix entries are gauss(0, 1), column by column. Weights are 0.05 + 0.95 * random(). The files are byte-identical on every run.
Inputs only: no predicted value and no expected result is in this file or in what it writes.
"""
import json, math, os, random, struct, sys

hx = lambda x: struct.pack(">d", x).hex()
unhx = lambda s: struct.unpack(">d", bytes.fromhex(s))[0]
E52, E53 = 2.0 ** -52, 2.0 ** -53
SIX = [E52, math.nextafter(E52, 0.0), math.nextafter(E52, 1.0), E53, math.nextafter(E53, 0.0), math.nextafter(E53, 1.0)]


# ---- matrices ----
def gauss(r, n):
    return [r.gauss(0, 1) for _ in range(n * n)]


def near(r, n):
    """row 2 is row 1 times (1 + 1e-16 u), entry by entry"""
    A = gauss(r, n)
    for j in range(n):
        A[1 + j * n] = A[j * n] * (1.0 + 1e-16 * r.random())
    return A


def symm(r, n):
    """symmetric, the lower triangle drawn column by column"""
    A = [0.0] * (n * n)
    for j in range(n):
        for i in range(j, n):
            A[i + j * n] = A[j + i * n] = r.gauss(0, 1)
    return A


def one_entry(r, n, x):
    """a Gaussian matrix with x at one drawn place"""
    A = gauss(r, n)
    A[r.randrange(n * n)] = x
    return A


def perm(d):
    """scaled cyclic permutation: column j holds d[j] in row j + 1 (mod n)"""
    n = len(d)
    A = [0.0] * (n * n)
    for j in range(n):
        A[(j + 1) % n + j * n] = d[j]
    return A


# ---- graphs ----
def dens(n):
    return 0.6 if n <= 30 else 0.3 if n <= 160 else 0.15


def weight(r):
    return 0.05 + 0.95 * r.random()


def und(r, n, p, binary=False):
    """undirected, drawn again until connected"""
    while True:
        W = [0.0] * (n * n)
        for j in range(n):
            for i in range(j + 1, n):
                if r.random() < p:
                    W[i + j * n] = W[j + i * n] = 1.0 if binary else weight(r)
        seen, st = {0}, [0]
        while st:
            u = st.pop()
            for v in range(n):
                if v not in seen and W[u + v * n]:
                    seen.add(v)
                    st.append(v)
        if len(seen) == n:
            return W


def dirw(r, n, p):
    """directed, drawn again until every row and every column has a weight"""
    while True:
        W = [0.0] * (n * n)
        for j in range(n):
            for i in range(n):
                if i != j and r.random() < p:
                    W[i + j * n] = weight(r)
        if all(any(W[i + j * n] for j in range(n)) for i in range(n)) and all(any(W[i + j * n] for i in range(n)) for j in range(n)):
            return W


def dring(r, n):
    """directed ring through the nodes in a drawn order"""
    o = list(range(n))
    r.shuffle(o)
    W = [0.0] * (n * n)
    for a, b in zip(o, o[1:] + o[:1]):
        W[a + b * n] = weight(r)
    return W


def full(n):
    return [0.0 if i == j else 1.0 for j in range(n) for i in range(n)]


def lattice(r, n, steps):
    """binary undirected ring lattice, neighbours at the given steps, nodes in a drawn order"""
    o = list(range(n))
    r.shuffle(o)
    W = [0.0] * (n * n)
    for a in range(n):
        for k in steps:
            i, j = o[a], o[(a + k) % n]
            W[i + j * n] = W[j + i * n] = 1.0
    return W


def pair_first(r, n):
    """an undirected graph on n - 2 nodes and a separate pair of weight 0.7; the order of the nodes is drawn first"""
    o = list(range(n))
    r.shuffle(o)
    return place(o, und(r, n - 2, dens(n - 2)), n, 0.7)


def pair_last(r, n):
    """the same parts; the graph is drawn first, then the order of the nodes, then the pair's weight"""
    A = und(r, n - 2, dens(n - 2))
    o = list(range(n))
    r.shuffle(o)
    return place(o, A, n, weight(r))


def place(o, A, n, w):
    m = n - 2
    W = [0.0] * (n * n)
    for j in range(m):
        for i in range(m):
            W[o[i] + o[j] * n] = A[i + j * m]
    W[o[m] + o[m + 1] * n] = W[o[m + 1] + o[m] * n] = w
    return W


def sources(r, n, k, sink, p):
    """k nodes without incoming edges; with sink, the last node has only a self-weight"""
    W = dirw(r, n, p)
    for j in range(k):
        for i in range(n):
            W[i + j * n] = 0.0
    for i in range(n):
        if not any(W[i + j * n] for j in range(n)):
            if i == n - 2:
                W[i + (n - 3) * n] = 1.0
            else:
                W[i + (n - 2) * n] = 1.0
    if sink:
        for j in range(n):
            W[n - 1 + j * n] = 0.0
        W[n - 1 + (n - 1) * n] = 0.5
    return W


def signed(r, n):
    """each weight negative with probability 0.2"""
    return [(-x if x and r.random() < 0.2 else x) for x in dirw(r, n, 0.6)]


def spread(r, n):
    """row i times 10 ** (-20 i / n), i from 0"""
    return [x * 10.0 ** (-(q % n) * 20.0 / n) for q, x in enumerate(dirw(r, n, 0.5))]


def negzero(r, n):
    """each missing edge is -0 with probability 0.5"""
    return [(-0.0 if x == 0 and r.random() < 0.5 else x) for x in dirw(r, n, 0.5)]


def small(r, n, e):
    """an undirected graph with every weight times 2 ** e"""
    return [x * 2.0 ** e for x in und(r, n, 0.6)]


def cancel(r, n, t):
    """row 1 holds 1, -1 and t in columns 2 to 4; column 1 is 0"""
    W = dirw(r, n, 0.6)
    for j in range(n):
        W[j * n] = 0.0
    W[1 * n], W[2 * n], W[3 * n] = 1.0, -1.0, t
    for i in range(n):
        W[i] = 0.0
    return W


def rows(*R):
    n = len(R)
    return [float(R[i][j]) for j in range(n) for i in range(n)]


def edges(n, E):
    """binary directed graph with the edges E, nodes from 1"""
    W = [0.0] * (n * n)
    for i, j in E:
        W[i - 1 + (j - 1) * n] = 1.0
    return W


def listed(n, s):
    """directed graph from a list "from to weight, ...", nodes from 1; every other entry is +0"""
    W = [0.0] * (n * n)
    for e in s.split(","):
        i, j, x = e.split()
        W[int(i) - 1 + (int(j) - 1) * n] = float(x)
    return W


def ratio(n, t):
    """directed ring 1 -> 2 -> ... -> 1 with the weights 1, ..., 1, t"""
    W = [0.0] * (n * n)
    for i in range(n):
        W[i + ((i + 1) % n) * n] = 1.0 if i < n - 1 else t
    return W


def exits(r, n):
    """directed graph; the last node has no outgoing edge, the one before it only the edge to the last"""
    W = dirw(r, n, 0.3)
    for j in range(n):
        W[n - 1 + j * n] = W[n - 2 + j * n] = 0.0
    W[n - 2 + (n - 1) * n] = 1.0
    return W


def balance(r, n, e):
    """no self-weights; in every row the last weight is minus the running sum of the others, plus 10 ** -e"""
    W = [0.0] * (n * n)
    for i in range(n):
        off = [j for j in range(n) if j != i]
        v = [r.uniform(0.1, 1.0) for _ in off]
        s = 0.0
        for x in v[:-1]:
            s += x
        v[-1] = -s + 10.0 ** -e
        for j, x in zip(off, v):
            W[i + j * n] = x
    return W


def copies(W, n, c):
    """c separate copies of one graph"""
    N = n * c
    A = [0.0] * (N * N)
    for b in range(c):
        for j in range(n):
            for i in range(n):
                A[b * n + i + (b * n + j) * N] = W[i + j * n]
    return A


def family(f, n, r):
    """path: directed path with weak ways back. ring: directed ring with weak chords. cyc5: five groups in a circle, a few weak edges.
    lat: nearly equal weights along a circle."""
    W = [0.0] * (n * n)
    weak = 10.0 ** -r.randint(1, 12)
    if f == "cyc5":
        for j in range(n):
            for i in range(n):
                if i != j and (i * 5 // n + 1) % 5 == j * 5 // n and r.random() < 0.5:
                    W[i + j * n] = weight(r)
        chords = r.randint(1, n)
    elif f == "ring":
        W = dring(r, n)
        chords = r.randint(0, 6)
    elif f == "path":
        chords = 0
        for i in range(n - 1):
            W[i + (i + 1) * n] = weight(r)
            if r.random() < 0.5:
                W[i + 1 + i * n] = weak * weight(r)
        W[n - 1] = weight(r)
    elif f == "lat":
        chords = 0
        q = r.randint(1, 4)
        w = [weight(r) for _ in range(2 * q)]
        for i in range(n):
            for k in range(1, q + 1):
                W[i + ((i + k) % n) * n] = w[k - 1] * (1 + weak * r.random())
                W[i + ((i - k) % n) * n] = w[q + k - 1] * (1 + weak * r.random()) if r.random() < 0.9 else 0.0
    else:
        raise ValueError(f)
    for _ in range(chords):
        i, j = r.randrange(n), r.randrange(n)
        if i != j:
            W[i + j * n] += weak * weight(r)
    for i in range(n):
        if not any(W[i + j * n] for j in range(n)):
            W[i + ((i + 1) % n) * n] = weight(r)
    return W


# ---- the kit ----
A6 = [('3ff19c07e07dab91', '3cb19c07e07dab91'), ('3ff6641a7928954d', '3cb6641a7928954c'), ('3ff5fa01dba1fec2', '3cb5fa01dba1fec4'),
      ('3ff3033c8b03882c', '3ca3033c8b03882c'), ('3ff7c451a7b001eb', '3ca7c451a7b001ea'), ('3ffb5fe7a000b5b7', '3cab5fe7a000b5b9'),
      ('3ffbd1b2bb4ed56e', '3ff29e4be9dd72e2', '3cbbd1b2bb4ed56f'), ('3ff5c39d16a1f4bc', '3fefda036a01565d', '3cb5c39d16a1f4bb'),
      ('3ff6aeef6fef92e8', '3ff45a1b1e10525b', '3cb6aeef6fef92ea'), ('3ff1d8ffe3809106', '3fe7723c3dfa5898', '3ca1d8ffe3809106'),
      ('3ff7609caa665577', '3fe128ae6068a7a9', '3ca7609caa665576'), ('3fff2a2f195df9dc', '3ffa2e5fdef44bf0', '3caf2a2f195df9de')]


# B2: from, to, weight
LISTED = {
    "arc6": "1 1 -0.0, 1 2 0.40002061022701546, 1 4 -0.0, 1 5 0.16236227436385892, 2 3 0.8776236079025465, 2 6 -0.0, 3 1 -0.0, 3 2 -0.0, "
             "3 3 -0.0, 3 4 0.47965213520668526, 3 6 -0.0, 4 1 0.8135626872275784, 4 2 -0.0, 4 3 -0.0, 4 4 -0.0, 5 4 -0.0, 5 5 -0.0, "
             "5 6 0.6521421363141376, 6 3 -0.0, 6 4 0.18003491067205324",
    "arc9": "1 2 -1, 1 3 1, 1 4 1, 1 6 1, 1 9 1, 2 1 -1, 3 1 1, 4 1 1, 4 5 1, 5 4 1, 6 1 1, 6 7 -1, 7 6 -1, 7 8 -1, 8 7 1, 9 1 1",
    "arc10": "1 2 -1, 2 3 -1, 3 4 -2, 4 1 3, 4 5 -2, 4 7 2, 4 10 3, 5 4 3, 5 6 3, 6 5 2, 7 4 -3, 7 8 3, 8 7 3, 8 9 1, 9 8 -3, 10 4 3",
    "arc15": "1 2 1, 2 3 2, 2 7 1, 2 15 3, 3 4 -2, 4 5 1, 5 1 2, 5 6 -3, 6 1 -2, 7 2 3, 7 8 -1, 8 7 1, 8 9 2, 9 8 3, 9 10 1, 10 9 2, 10 11 1, "
             "11 10 3, 11 12 -3, 12 11 -1, 12 13 -3, 13 12 -2, 13 14 1, 14 13 1, 15 5 2",
    "arc21": "1 21 0.47465676375000476, 2 21 0.4849250979246077, 3 21 0.6515686814030107, 4 21 0.5948238513617587, 5 21 0.7619954974729569, "
             "6 21 0.5436676041797749, 7 21 -0.6325787122633302, 8 21 0.6713254269727872, 9 21 0.927546477478747, 10 21 0.7938843243613645, "
             "11 21 -0.24180863391310214, 12 21 0.7893161447174354, 13 21 -0.9151170142480062, 14 21 0.275471251411481, "
             "15 21 -0.8176396417951176, 16 21 -0.9168977294566771, 17 21 0.46813679795587065, 18 21 0.746178562632213, "
             "19 21 0.25175628425376295, 20 21 0.17349592528423258, 21 1 0.8658989244090871, 21 2 0.08232836998281512, 21 3 0.6906354732815856, "
             "21 4 -0.9282030485822482, 21 5 -0.4906946982056897, 21 6 0.3449307997246369, 21 7 -0.35824537955325786, 21 8 -0.3430542629727261, "
             "21 9 0.16199115766376998, 21 10 0.2056569834037542, 21 11 0.6113079271064098, 21 12 -0.8635588188753305, 21 13 0.31042166818282413, "
             "21 14 0.40351187266831073, 21 15 0.45714984079402704, 21 16 -0.40067007325930026, 21 17 0.8113904544180297, "
             "21 18 -0.3476539242577169, 21 19 0.40367715970647844, 21 20 0.9213113999300893",
    "arc25": "1 25 -1, 2 25 1, 3 25 -1, 4 25 1, 5 25 1, 6 25 1, 7 25 -1, 8 25 1, 9 25 1, 10 25 1, 12 25 1, 13 25 -1, 15 25 -1, 18 25 -1, "
             "19 25 -1, 20 25 -1, 23 25 -1, 24 25 1, 25 1 1, 25 2 -1, 25 3 -1, 25 4 1, 25 6 -1, 25 8 1, 25 10 -1, 25 11 1, 25 13 -1, 25 14 1, "
             "25 17 1, 25 18 1, 25 19 -1, 25 20 1, 25 21 1, 25 22 1, 25 23 1, 25 24 1"}


def inv_cases():
    """(group, name, n, seed or None, builder)"""
    S = []
    add = lambda g, nm, n, sd, f: S.append((g, nm, n, sd, f))

    def run(g, n, first, q0=1, q1=2):
        for q in range(q0, q1 + 1):
            add(g, "g%d_%d" % (n, q), n, first + q - q0, lambda r, n=n: gauss(r, n))
    run("A1", 17, 270701), run("A1", 18, 270703), run("A1", 19, 270705)
    run("A2", 33, 270707), run("A2", 65, 270709), run("A2", 97, 270711), run("A2", 257, 270713), run("A2", 25, 270798)
    run("A3", 41, 270715, 1, 3)
    run("A3", 42, 270718, 1, 1), run("A3", 42, 271305, 2, 2), run("A3", 42, 271323, 3, 3)      # 2 and 3: seeds chosen outside this repository
    run("A3", 138, 270721, 1, 3), run("A3", 73, 270800, 1, 1), run("A3", 137, 270813, 1, 1)
    run("A4", 45, 270724), run("A4", 81, 270726), run("A4", 271, 270728)
    run("A5", 383, 270730, 1, 1), run("A5", 384, 270732, 1, 1), run("A5", 385, 271403, 1, 1), run("A5", 387, 271404, 1, 1)
    for q, n in enumerate((391, 400, 401, 454, 500)):
        run("A5", n, 270734 + 2 * q)
    for q, d in enumerate(A6):
        add("A6", "perm%d_%d" % (len(d), q % 6 + 1), len(d), None, lambda r, d=d: perm([unhx(x) for x in d]))
    for q, n in enumerate((64, 129, 268, 379)):
        add("A7", "near%d" % n, n, 270744 + q, lambda r, n=n: near(r, n))
    for q, (n, nm, x) in enumerate((n, nm, x) for n in (3, 12, 50) for nm, x in (("nan", math.nan), ("inf", math.inf))):
        add("A8", "%s%d" % (nm, n), n, 270814 + q, lambda r, n=n, x=x: one_entry(r, n, x))
    for q, d in ((1, [1.0, 1e-310]), (2, [1e-310, 1.0]), (1, [1.0, 5e-324, 2.0]), (2, [1e-310, 1.0, 1e-311]), (3, [1e300, 1e-300])):
        add("A9", "piv%d_%d" % (len(d), q), len(d), None, lambda r, d=d: perm(d))
    for q, n in enumerate((3, 4, 5, 6, 7, 8, 9, 10, 16, 20, 64, 129)):
        add("A10", "sym%d" % n, n, 270820 if q == 0 else 270821 + q, lambda r, n=n: symm(r, n))
    return S


def mfpt_cases():
    S = []
    add = lambda g, nm, n, sd, f: S.append((g, nm, n, sd, f))
    for n in (2, 3):
        for q, t in enumerate(SIX):
            add("B1", "ratio%d_%d" % (n, q + 1), n, None, lambda r, n=n, t=t: ratio(n, t))
    for n in (6, 9, 10, 15, 21, 25):
        add("B2", "arc%d" % n, n, None, lambda r, n=n: listed(n, LISTED["arc%d" % n]))
    for q, n in enumerate((51, 118, 155, 215, 331)):
        add("C1", "dir%d" % n, n, 270748 + 2 * q, lambda r, n=n: dirw(r, n, dens(n)))
        add("C1", "und%d" % n, n, 270749 + 2 * q, lambda r, n=n: und(r, n, dens(n)))
    for q, n in enumerate((100, 200, 379, 500)):
        add("C2", "ring%d" % n, n, 270758 + q, lambda r, n=n: dring(r, n))
    for q, n in enumerate((17, 65, 257, 268, 379)):
        add("C3", "wei%d" % n, n, 270762 + 2 * q, lambda r, n=n: und(r, n, dens(n)))
        add("C3", "bin%d" % n, n, 270763 + 2 * q, lambda r, n=n: und(r, n, dens(n), True))
    add("C3", "circ268", 268, 270833, lambda r: lattice(r, 268, (1, 4)))
    add("C3", "full268", 268, None, lambda r: full(268))
    add("C3", "two379", 379, 271411, lambda r: pair_first(r, 379))
    add("C3", "two379_2", 379, 271402, lambda r: pair_last(r, 379))
    sd = 270774
    for n in (391, 400, 401, 454, 500):
        add("C4", "dir%d" % n, n, sd, lambda r, n=n: dirw(r, n, dens(n)))
        add("C4", "wei%d" % n, n, sd + 1, lambda r, n=n: und(r, n, dens(n)))
        sd += 2
        if n in (400, 500):
            add("C4", "bin%d" % n, n, sd, lambda r, n=n: und(r, n, dens(n), True))
            sd += 1
    add("C4", "cyc454", 454, 271401, lambda r: lattice(r, 454, (1, 5)))
    # C5: seeds chosen outside this repository
    for nm, n, k, sink, p, s in (("src6", 6, 2, False, 0.4, 271205), ("srcsink6", 6, 2, True, 0.4, 271210), ("src12", 12, 3, False, 0.4, 271211),
                                 ("srcsink12", 12, 4, True, 0.4, 271209), ("src50", 50, 12, False, 0.08, 271201), ("srcsink50", 50, 12, True, 0.08, 271203)):
        add("C5", nm, n, s, lambda r, n=n, k=k, sink=sink, p=p: sources(r, n, k, sink, p))
    for q, n in enumerate((6, 50)):
        add("C6", "neg%d" % n, n, 270792 + 2 * q, lambda r, n=n: signed(r, n))
        add("C6", "spread%d" % n, n, 270793 + 2 * q, lambda r, n=n: spread(r, n))
        add("C6", "nz%d" % n, n, 270796 + q, lambda r, n=n: negzero(r, n))
    add("C6", "zero3", 3, None, lambda r: rows((0, 1, -1), (1, 0, 1), (1, 1, 0)))
    add("C6", "edge6", 6, 271406, lambda r: cancel(r, 6, math.nextafter(2.0 ** -459, 1.0)))
    add("C6", "tiny10", 10, 271415, lambda r: small(r, 10, -1030))
    add("C6", "tiny12", 12, 271416, lambda r: small(r, 12, -1030))
    add("C7", "none0", 0, None, lambda r: [])
    add("C7", "one1_1", 1, None, lambda r: [0.0])
    add("C7", "one1_2", 1, None, lambda r: [0.7])
    add("C7", "bare5", 5, None, lambda r: edges(5, ()))
    add("C7", "few5_1", 5, None, lambda r: edges(5, ((1, 2), (2, 1), (2, 3), (4, 5))))
    add("C7", "few5_2", 5, None, lambda r: edges(5, ((1, 2),)))
    add("C7", "few5_3", 5, None, lambda r: edges(5, ((1, 1), (1, 2))))
    add("C7", "exits12", 12, 270821, lambda r: exits(r, 12))
    add("C8", "self2_1", 2, None, lambda r: rows((1, 2), (2, 1)))
    add("C8", "self2_2", 2, None, lambda r: rows((1, 2), (2, 5)))
    add("C8", "self2_3", 2, None, lambda r: rows((0.3, 0.4), (0.9, 0.2)))
    for n, e, ss in ((3, 13, (270929, 270923, 270901)), (5, 12, (271043, 270987, 270908)), (6, 12, (270931, 270942, 270905)), (12, 11, (270945, 271002, 270901))):
        for q, s in enumerate(ss):
            add("C9", "bal%d_%d" % (n, q + 1), n, s, lambda r, n=n, e=e: balance(r, n, e))
    for c in (2, 3):
        for q, s in enumerate((275801, 275807)):
            add("C9", "copy%d_%d" % (c, q + 1), 3 * c, s, lambda r, c=c: copies(balance(r, 3, 14), 3, c))
    # C10: graphs chosen outside this repository
    for nm, f, n, s in (("path100", "path", 100, 272034), ("path80", "path", 80, 272079), ("ringc100", "ring", 100, 272067), ("cyc100", "cyc5", 100, 272102),
                        ("lat100", "lat", 100, 272017), ("path268", "path", 268, 272700), ("lat268", "lat", 268, 272107)):
        add("C10", nm, n, s, lambda r, f=f, n=n: family(f, n, r))
    return S


def make(case, key):
    g, nm, n, sd, f = case
    X = f(random.Random(sd) if sd is not None else None)
    assert len(X) == n * n, nm
    return {"name": nm, "group": g, "n": n, "seed": sd, key: [hx(x) for x in X]}


def write(out, part, key, docs):
    with open(os.path.join(out, "p207d_%s.json" % part), "w") as f:
        json.dump({key: docs}, f, separators=(",", ":"))


INV, MFPT = (379, 401), (200, 379, 401)      # the largest size in each file but the last


def step(n, limits):
    return 1 + sum(n > x for x in limits)


def main(out):
    os.makedirs(out, exist_ok=True)
    for part, key, a, cases, limits in (("inv", "mats", "A", inv_cases(), INV), ("mfpt", "graphs", "W", mfpt_cases(), MFPT)):
        for k in range(1, len(limits) + 2):
            write(out, "%s%d" % (part, k), key, [make(c, a) for c in cases if step(c[2], limits) == k])


if __name__ == "__main__":
    main(sys.argv[1])
