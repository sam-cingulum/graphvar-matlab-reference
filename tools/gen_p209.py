"""Inputs for P2-09 battery (search information and diffusion efficiency; drivers/ref_p209.m).
Synthetic only, seeded, byte-identical on every run and every Python (random words come from splitmix64, not from the random module).
Writes into <out>/ (default cases/p209):
  p209_si.json   the named graphs of the search-information parts (si, sym, bs, fl, str): {"cases": [{"name","family","n","off"}],
                 "exhaustive": [2, 3, 4], "str_cases": [names]}; the exhaustive graphs are not stored, the driver builds them (rule below)
  p209_si.bin    their words: concatenated big-endian binary64 (raw 64-bit patterns), each graph n x n, column-major, entries 0 or 1
  p209_lg2.json / .bin   log2 sets {"name","off","len","real"}
  p209_prod.json / .bin  prod vectors {"name","kind","len","off"}
  p209_df.json / .bin    diffusion-efficiency documentation graphs {"name","type","n","off"}
  p209_manifest.txt      counts, for the spec's predictions
Exhaustive rule (the driver and the model use it too): for n = 2, 3, 4 and every mask m = 0 .. 2^(n(n-1)) - 1 the graph has
A(i,j) = 1 exactly when bit k of m is set, where k = 0, 1, ... numbers the off-diagonal positions in column-major order
(column j outer, row i inner, i not equal to j). Its case name is ex<n>-<m>. The diagonal is 0.
"""
import json, math, os, struct, sys

M64 = (1 << 64) - 1


class SM:
    """splitmix64"""

    def __init__(self, seed):
        self.s = seed & M64

    def u64(self):
        self.s = (self.s + 0x9E3779B97F4A7C15) & M64
        z = self.s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
        return z ^ (z >> 31)

    def unit(self):
        """a double in [0, 1): 53 random bits"""
        return (self.u64() >> 11) / float(1 << 53)

    def below(self, n):
        return self.u64() % n


def w2d(w):
    return struct.unpack(">d", struct.pack(">Q", w & M64))[0]


def d2w(x):
    return struct.unpack(">Q", struct.pack(">d", x))[0]


class Bin:
    def __init__(self):
        self.w = []

    def add_doubles(self, xs):
        off = len(self.w)
        self.w.extend(d2w(x) for x in xs)
        return off

    def add_words(self, ws):
        off = len(self.w)
        self.w.extend(x & M64 for x in ws)
        return off

    def dump(self, path):
        with open(path, "wb") as f:
            f.write(b"".join(struct.pack(">Q", x) for x in self.w))


# ------------------------------------------------------------------------------------------------ graph builders
def zeros(n):
    return [[0] * n for _ in range(n)]


def und_random(rg, n, p):
    A = zeros(n)
    for i in range(n):
        for j in range(i + 1, n):
            if rg.unit() < p:
                A[i][j] = 1
                A[j][i] = 1
    return A


def dir_random(rg, n, p):
    A = zeros(n)
    for i in range(n):
        for j in range(n):
            if i != j and rg.unit() < p:
                A[i][j] = 1
    return A


def sums_ul(A, n):
    up = 0
    lo = 0
    for i in range(n):
        for j in range(n):
            if i < j:
                up += A[i][j]
            elif i > j:
                lo += A[i][j]
    return up, lo


def is_sym(A, n):
    return all(A[i][j] == A[j][i] for i in range(n) for j in range(n))


def skew(rg, n, pl, pu, want):
    """directed graph with lower-triangle density pl and upper-triangle density pu. want = 'low' keeps the draw only if
    (upper sum) <= (lower sum) and the matrix is not symmetric: the signed test of the helper calls it symmetric, it is not.
    want = 'up' keeps it only if (upper sum) > (lower sum): clearly directed for the signed test."""
    for _ in range(500):
        A = zeros(n)
        for i in range(n):
            for j in range(n):
                if i > j and rg.unit() < pl:
                    A[i][j] = 1
                elif i < j and rg.unit() < pu:
                    A[i][j] = 1
        up, lo = sums_ul(A, n)
        if want == "low" and up <= lo and not is_sym(A, n):
            return A
        if want == "up" and up > lo:
            return A
    raise SystemExit("skew: no draw for n=%d" % n)


def balanced(rg, n, k):
    """exactly k edges in the upper triangle and k in the lower triangle, at independent positions (equal sums, not symmetric)"""
    up = [(i, j) for i in range(n) for j in range(n) if i < j]
    lo = [(i, j) for i in range(n) for j in range(n) if i > j]
    for _ in range(100):
        A = zeros(n)
        for lst in (up, lo):
            idx = list(range(len(lst)))
            for t in range(k):
                r = t + rg.below(len(idx) - t)
                idx[t], idx[r] = idx[r], idx[t]
                i, j = lst[idx[t]]
                A[i][j] = 1
        if not is_sym(A, n):
            return A
    raise SystemExit("balanced: no draw")


def connect_fix(A, n, und):
    """every node gets an out-edge (undirected: also the reverse) to the next node where its row is empty"""
    for i in range(n):
        if sum(A[i]) == 0:
            j = (i + 1) % n
            A[i][j] = 1
            if und:
                A[j][i] = 1
    return A


def isolate(A, n, S):
    for s in S:
        for k in range(n):
            A[s][k] = 0
            A[k][s] = 0
    return A


def path_und(n):
    A = zeros(n)
    for i in range(n - 1):
        A[i][i + 1] = 1
        A[i + 1][i] = 1
    return A


def cycle_und(n):
    A = path_und(n)
    A[0][n - 1] = 1
    A[n - 1][0] = 1
    return A


def star_und(n):
    A = zeros(n)
    for i in range(1, n):
        A[0][i] = 1
        A[i][0] = 1
    return A


def complete_und(n):
    return [[0 if i == j else 1 for j in range(n)] for i in range(n)]


def cycle_dir(n):
    A = zeros(n)
    for i in range(n):
        A[i][(i + 1) % n] = 1
    return A


def path_dir(n):
    A = zeros(n)
    for i in range(n - 1):
        A[i][i + 1] = 1
    return A


def blocks_und(rg, sizes):
    n = sum(sizes)
    A = zeros(n)
    o = 0
    for s in sizes:
        B = und_random(rg, s, 0.5)
        for i in range(s):
            B[i][(i + 1) % s] = 1 if s > 1 else 0
            B[(i + 1) % s][i] = 1 if s > 1 else 0
        for i in range(s):
            for j in range(s):
                A[o + i][o + j] = B[i][j] if i != j else 0
        o += s
    return A


def blocks_dir(rg, sizes):
    """strongly connected blocks (a directed ring plus random edges) and one edge from the first node of each block to the first node of the next"""
    n = sum(sizes)
    A = zeros(n)
    o = 0
    firsts = []
    for s in sizes:
        firsts.append(o)
        B = dir_random(rg, s, 0.3)
        for i in range(s):
            if s > 1:
                B[i][(i + 1) % s] = 1
        for i in range(s):
            for j in range(s):
                A[o + i][o + j] = B[i][j] if i != j else 0
        o += s
    for t in range(len(firsts) - 1):
        A[firsts[t]][firsts[t + 1]] = 1
    return A


def sink_graph(rg, n, where):
    """directed. Node n (the last) is a sink. The 'special' node (the first, where = 'early', or the one before the sink, where = 'late')
    has the sink as its ONLY out-edge, so after the sink is removed its row sum is 0 (the zero-row case of diag(d) \\ A).
    Every other node has an edge to the special node and random edges among the others."""
    A = zeros(n)
    sink = n - 1
    sp = 0 if where == "early" else n - 2
    others = [i for i in range(n) if i != sink and i != sp]
    A[sp][sink] = 1
    for i in others:
        A[i][sp] = 1
        for j in others:
            if i != j and rg.unit() < 0.4:
                A[i][j] = 1
    return A


def flat(A, n):
    return [float(A[i][j]) for j in range(n) for i in range(n)]


# ------------------------------------------------------------------------------------------------ si cases
def make_si(outdir):
    rg = SM(20261218)
    B = Bin()
    cases = []

    def add(name, family, A, n):
        off = B.add_doubles(flat(A, n))
        cases.append({"name": name, "family": family, "n": n, "off": off})

    add("empty", "edge", zeros(0), 0)
    add("n1-zero", "edge", zeros(1), 1)
    # self-loop documentation cases (the helper is not told to expect a zero diagonal)
    add("loop-n1", "loop", [[1]], 1)
    add("loop-n2", "loop", [[1, 1], [1, 0]], 2)
    A = complete_und(3)
    A[0][0] = 1
    A[2][2] = 1
    add("loop-n3", "loop", A, 3)
    A = und_random(rg, 5, 0.5)
    connect_fix(A, 5, True)
    A[1][1] = 1
    A[3][3] = 1
    add("loop-n5", "loop", A, 5)
    # random graphs, n = 5 .. 12, five kinds, three draws each
    kinds = [("und-sp", "und", 0.25), ("und-de", "und", 0.6), ("dir-sp", "dir", 0.2), ("dir-de", "dir", 0.5), ("lowheavy", "low", 0.0)]
    for n in range(5, 13):
        for kn, kind, p in kinds:
            for d in range(3):
                if kind == "und":
                    A = und_random(rg, n, p)
                elif kind == "dir":
                    A = dir_random(rg, n, p)
                else:
                    A = skew(rg, n, 0.55, 0.2, "low")
                add("rnd%d-%s-%d" % (n, kn, d), "rnd", A, n)
    # isolated nodes: none, one, several, all; undirected and directed; n = 3, 5, 30
    sev = {3: [0, 1], 5: [0, 2, 3], 30: [1, 2, 8, 9, 16, 29]}
    for n in (3, 5, 30):
        p = 0.5 if n < 30 else 0.15
        for kind in ("und", "dir"):
            for pat in ("none", "one", "several", "all"):
                A = und_random(rg, n, p) if kind == "und" else dir_random(rg, n, p)
                connect_fix(A, n, kind == "und")
                if pat == "one":
                    isolate(A, n, [1])
                elif pat == "several":
                    isolate(A, n, sev[n])
                elif pat == "all":
                    isolate(A, n, list(range(n)))
                add("isol-%s-%d-%s" % (kind, n, pat), "isol", A, n)
    # disconnected components (Inf entries)
    for n, sz in ((8, [3, 5]), (12, [4, 4, 4]), (30, [10, 12, 8])):
        add("disc-und-%d" % n, "disc", blocks_und(rg, sz), n)
        add("disc-dir-%d" % n, "disc", blocks_dir(rg, sz), n)
    # a node whose only out-edge goes to a sink: its row sum is 0 once the sink is removed
    for n in (3, 5, 11, 12, 30):
        for where in ("early", "late"):
            add("sink-n%d-%s" % (n, where), "sink", sink_graph(rg, n, where), n)
    # structured graphs
    add("path-und-30", "struct", path_und(30), 30)
    add("path-und-100", "struct", path_und(100), 100)
    add("cycle-und-30", "struct", cycle_und(30), 30)
    add("cycle-und-100", "struct", cycle_und(100), 100)
    add("star-und-30", "struct", star_und(30), 30)
    add("star-und-100", "struct", star_und(100), 100)
    add("complete-und-30", "struct", complete_und(30), 30)
    add("cycle-dir-30", "struct", cycle_dir(30), 30)
    add("cycle-dir-100", "struct", cycle_dir(100), 100)
    add("path-dir-100", "struct", path_dir(100), 100)
    # n = 30: six kinds, four draws each
    k30 = [("und-sp", "und", 0.08), ("und-de", "und", 0.2), ("dir-sp", "dir", 0.06), ("dir-de", "dir", 0.15), ("lowheavy", "low", 0.0), ("upheavy", "up", 0.0)]
    for kn, kind, p in k30:
        for d in range(4):
            if kind == "und":
                A = und_random(rg, 30, p)
            elif kind == "dir":
                A = dir_random(rg, 30, p)
            elif kind == "low":
                A = skew(rg, 30, 0.2, 0.06, "low")
            else:
                A = skew(rg, 30, 0.06, 0.2, "up")
            add("rnd30-%s-%d" % (kn, d), "rnd30", A, 30)
    # n = 100: eight graphs
    A = und_random(rg, 100, 0.03)
    add("rnd100-und-sp", "rnd100", A, 100)
    add("rnd100-und-de", "rnd100", und_random(rg, 100, 0.1), 100)
    add("rnd100-dir-sp", "rnd100", dir_random(rg, 100, 0.02), 100)
    add("rnd100-dir-de", "rnd100", dir_random(rg, 100, 0.08), 100)
    add("rnd100-lowheavy", "rnd100", skew(rg, 100, 0.1, 0.03, "low"), 100)
    add("rnd100-upheavy", "rnd100", skew(rg, 100, 0.03, 0.1, "up"), 100)
    add("rnd100-balanced", "rnd100", balanced(rg, 100, 240), 100)
    add("rnd100-und-half", "rnd100", und_random(rg, 100, 0.5), 100)
    # n = 268: five graphs
    A = und_random(rg, 268, 0.03)
    isolate(A, 268, [3, 50, 51, 120, 200, 267])
    add("r268-und-iso", "n268", A, 268)
    A = dir_random(rg, 268, 0.02)
    isolate(A, 268, [7, 8, 90, 91, 170, 255])
    add("r268-dir-iso", "n268", A, 268)
    add("r268-lowheavy", "n268", skew(rg, 268, 0.03, 0.01, "low"), 268)
    add("r268-path", "n268", path_und(268), 268)
    add("r268-sink-early", "n268", sink_graph(rg, 268, "early"), 268)
    names = [c["name"] for c in cases]
    strc = ["empty", "n1-zero", "isol-und-5-one", "rnd12-und-de-0", "sink-n12-early", "rnd30-dir-sp-0", "rnd100-und-sp",
            "r268-und-iso", "r268-sink-early", "r268-path"]
    for s in strc:
        assert s in names, s
    doc = {"cases": cases, "exhaustive": [2, 3, 4], "str_cases": strc}
    with open(os.path.join(outdir, "p209_si.json"), "w") as f:
        json.dump(doc, f, separators=(",", ":"))
    B.dump(os.path.join(outdir, "p209_si.bin"))
    return cases


# ------------------------------------------------------------------------------------------------ log2 sets
def make_lg2(outdir):
    rg = SM(209001)
    B = Bin()
    sets = []

    def add(name, xs, real=True):
        off = B.add_doubles(xs)
        sets.append({"name": name, "off": off, "len": len(xs), "real": 1 if real else 0})

    add("recip", [1.0 / k for k in range(1, 5001)])
    add("step", [(1.0 / a) / (1.0 - 1.0 / b) for a in range(1, 81) for b in range(2, 81)])
    p2 = []
    for e in range(-1074, 1):
        x = math.ldexp(1.0, e)
        w = d2w(x)
        if w - 1 > 0:
            p2.append(w2d(w - 1))
        p2.append(x)
        p2.append(w2d(w + 1))
    add("pow2", p2)
    add("rlin", [((rg.u64() >> 11) + 1) / float(1 << 53) for _ in range(20000)])
    rl = []
    for _ in range(20000):
        e = 1023 - 60 + rg.below(60)
        rl.append(w2d((e << 52) | (rg.u64() & ((1 << 52) - 1))))
    add("rlog", rl)
    rw = []
    for _ in range(5000):
        e = 1 + rg.below(2046)
        rw.append(w2d((e << 52) | (rg.u64() & ((1 << 52) - 1))))
    add("rwide", rw)
    inf = float("inf")
    add("spec", [0.0, -0.0, w2d(0x7FF8000000000000), w2d(0xFFF8000000000000), inf, 1.0, 2.0, 0.5, 3.0, 10.0, 5e-324, 1e-310,
                 2.2250738585072009e-308, 2.2250738585072014e-308, 1.7976931348623157e308])
    add("neg", [-1.0, -2.0, -0.5, -inf, -5e-324], real=False)
    with open(os.path.join(outdir, "p209_lg2.json"), "w") as f:
        json.dump({"sets": sets}, f, separators=(",", ":"))
    B.dump(os.path.join(outdir, "p209_lg2.bin"))
    return sets


# ------------------------------------------------------------------------------------------------ prod vectors
def make_prod(outdir):
    rg = SM(209002)
    B = Bin()
    vecs = []

    def add(name, kind, xs):
        off = B.add_doubles(xs)
        vecs.append({"name": name, "kind": kind, "len": len(xs), "off": off})

    for L in range(1, 301):
        for d in range(2):
            add("k1-L%d-%d" % (L, d), "k1", [0.05 + 0.95 * (((rg.u64() >> 11) + 1) / float(1 << 53)) for _ in range(L)])
            xs = []
            for _ in range(L):
                a = 1 + rg.below(80)
                b = 2 + rg.below(79)
                xs.append((1.0 / a) / (1.0 - 1.0 / b))
            add("k2-L%d-%d" % (L, d), "k2", xs)
            ys = []
            for _ in range(L):
                e = 1023 - 17 + rg.below(35)
                ys.append(w2d((e << 52) | (rg.u64() & ((1 << 52) - 1))))
            add("k3-L%d-%d" % (L, d), "k3", ys)
    inf = float("inf")
    V = [0.0, -0.0, inf, -inf, w2d(0x7FF8000000000000), w2d(0xFFF8000000000000), 1.0, 0.5]
    for L in (1, 2, 3):
        tot = len(V) ** L
        for m in range(tot):
            xs = []
            r = m
            for _ in range(L):
                q, rem = divmod(r, len(V))
                xs.append(V[rem])
                r = q
            add("sp-L%d-%d" % (L, m), "sp", xs)
    with open(os.path.join(outdir, "p209_prod.json"), "w") as f:
        json.dump({"vectors": vecs}, f, separators=(",", ":"))
    B.dump(os.path.join(outdir, "p209_prod.bin"))
    return vecs


# ------------------------------------------------------------------------------------------------ diffusion documentation graphs
def make_df(outdir):
    rg = SM(209003)
    B = Bin()
    cases = []

    def add(name, typ, A, n):
        off = B.add_doubles(flat(A, n))
        cases.append({"name": name, "type": typ, "n": n, "off": off})

    def weigh(A, n):
        W = zeros(n)
        for i in range(n):
            for j in range(n):
                if A[i][j]:
                    W[i][j] = 0.1 + 0.9 * (((rg.u64() >> 11) + 1) / float(1 << 53))
        return W

    def wsym(A, n):
        W = zeros(n)
        for i in range(n):
            for j in range(i + 1, n):
                if A[i][j]:
                    w = 0.1 + 0.9 * (((rg.u64() >> 11) + 1) / float(1 << 53))
                    W[i][j] = w
                    W[j][i] = w
        return W

    add("bin-n0", "bin", zeros(0), 0)
    add("bin-n1", "bin", zeros(1), 1)
    add("bin-n2-edge", "bin", path_und(2), 2)
    add("bin-n3-path", "bin", path_und(3), 3)
    add("bin-n3-tri", "bin", complete_und(3), 3)
    A = und_random(rg, 5, 0.6)
    connect_fix(A, 5, True)
    isolate(A, 5, [2])
    add("bin-n5-iso", "bin", A, 5)
    add("bin-n5-dirsink", "bin", sink_graph(rg, 5, "early"), 5)
    add("bin-n8-disc", "bin", blocks_und(rg, [3, 5]), 8)
    A = dir_random(rg, 8, 0.4)
    connect_fix(A, 8, False)
    add("bin-n8-dir", "bin", A, 8)
    add("wei-n2", "wei", wsym(path_und(2), 2), 2)
    add("wei-n3", "wei", wsym(complete_und(3), 3), 3)
    A = und_random(rg, 5, 0.6)
    connect_fix(A, 5, True)
    isolate(A, 5, [2])
    add("wei-n5-iso", "wei", wsym(A, 5), 5)
    A = und_random(rg, 8, 0.5)
    connect_fix(A, 8, True)
    add("wei-n8", "wei", wsym(A, 8), 8)
    A = dir_random(rg, 8, 0.4)
    connect_fix(A, 8, False)
    add("wei-n8-dir", "wei", weigh(A, 8), 8)
    with open(os.path.join(outdir, "p209_df.json"), "w") as f:
        json.dump({"cases": cases}, f, separators=(",", ":"))
    B.dump(os.path.join(outdir, "p209_df.bin"))
    return cases


def main():
    outdir = sys.argv[1] if len(sys.argv) > 1 else "cases/p209"
    os.makedirs(outdir, exist_ok=True)
    si = make_si(outdir)
    lg = make_lg2(outdir)
    pr = make_prod(outdir)
    df = make_df(outdir)
    with open(os.path.join(outdir, "p209_manifest.txt"), "w") as f:
        f.write("si named cases %d (+ exhaustive 4164)\n" % len(si))
        f.write("lg2 sets %d, inputs %d\n" % (len(lg), sum(s["len"] for s in lg)))
        f.write("prod vectors %d, input words %d\n" % (len(pr), sum(v["len"] for v in pr)))
        f.write("df cases %d\n" % len(df))
    print(open(os.path.join(outdir, "p209_manifest.txt")).read())


main()
