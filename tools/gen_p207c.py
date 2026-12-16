"""Inputs for P2-07 battery C (drivers/ref_p207c.m). Synthetic only, seeded, byte-identical on every run and every Python.
Writes into <out>/ (default cases/p207c):
  p207c_<part>.json   an index (names, sizes, word offsets)
  p207c_<part>.bin    the words: concatenated big-endian binary64 (raw 64-bit patterns, so NaN payloads and signed zeros are exact)
Parts:
  mld   diag(d) \\ A at n >= 11 with zero, NaN, Inf and extreme entries; realistic zero-row-sum graphs; non-square right-hand
        sides; sum(W, 2) with minus-zero rows. Cases: {"case","kind","n","m","d_off","a_off"}  kind in mldiv, rowsum.
  expx  exp() of long vectors: sets {"name","off","len"}, the words of x.
  lgx   log() of long vectors: sets {"name","off","len"}.
  sg    subgraph_centrality on graphs whose top eigenvalue overflows exp (zero entry of V2 against E = +Inf): {"name","n","w_off"}.
  edge  kcore_bu / kcore_bd on empty and one-node graphs: nothing to read (the driver builds them).
Random words come from splitmix64 (below), not from Python's random module, so the files never depend on the Python version.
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

    def uni(self, lo, hi):
        return lo + (hi - lo) * self.unit()

    def below(self, n):
        return self.u64() % n


def w2d(w):
    return struct.unpack(">d", struct.pack(">Q", w & M64))[0]


def d2w(x):
    return struct.unpack(">Q", struct.pack(">d", x))[0]


class Bin:
    """collects words, returns word offsets"""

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


INF = float("inf")
NAN = float("nan")
NZ = -0.0


# ---------------------------------------------------------------------------------------------------------- mld
def wide_matrix(rg, n, m):
    """n x m column-major, entries of mixed magnitude and sign: zeros, -0, ordinary, tiny (1e-20), huge (1e20)"""
    A = []
    for _ in range(n * m):
        t = rg.below(20)
        s = -1.0 if rg.below(2) else 1.0
        if t < 5:
            A.append(0.0)
        elif t == 5:
            A.append(NZ)
        elif t < 14:
            A.append(s * rg.uni(0.5, 2.0))
        elif t < 17:
            A.append(s * 1e-20 * rg.uni(0.5, 2.0))
        else:
            A.append(s * 1e20 * rg.uni(0.5, 2.0))
    return A


def pos_d(rg, n):
    return [rg.uni(0.5, 20.0) for _ in range(n)]


SPEC = [("zero", 0.0), ("negzero", NZ), ("sub", 1e-310), ("neg", -2.0), ("inf", INF), ("ninf", -INF), ("nan", NAN),
        ("tiny", 1e-300), ("huge", 1e300), ("min", 5e-324)]


def positions(n):
    if n >= 129:
        return sorted({1, (n + 1) // 2, n})
    return sorted({1, 2, (n + 1) // 2, n - 1, n})


def mld_cases(rg):
    cs = []

    def put(case, n, m, d, A, kind="mldiv"):
        cs.append({"case": case, "kind": kind, "n": n, "m": m, "d": d, "A": A})

    # R: random positive d, wide A, n around every plausible block size
    for n in (9, 10, 11, 12, 13, 14, 16, 17, 24, 31, 32, 33, 48, 50, 63, 64, 65, 100, 127, 128, 129, 200, 268, 379):
        put("p207c-mld-R%d" % n, n, n, pos_d(rg, n), wide_matrix(rg, n, n))
    # S: one special d entry at a time, at the positions of positions(n)
    spec_types = {379: ("zero", "nan", "inf", "sub", "neg"), 268: ("zero", "negzero", "nan", "inf", "sub", "neg")}
    for n in (10, 11, 12, 16, 17, 33, 65, 129, 268, 379):
        types = [t for t in SPEC if n not in spec_types or t[0] in spec_types[n]]
        pp = positions(n) if n < 268 else [1, (n + 1) // 2]
        for tag, v in types:
            for p in pp:
                d = pos_d(rg, n)
                d[p - 1] = v
                put("p207c-mld-S%d-%s-p%d" % (n, tag, p), n, n, d, wide_matrix(rg, n, n))
    # Z: realistic MFPT inputs: a weighted graph with rows of zero strength (d = row sum = 0, the whole row of A zero)
    for n in (11, 12, 17, 33, 65, 129, 268, 379):
        pats = {"first": [1], "mid": [(n + 1) // 2], "last": [n], "two": [2, n - 1], "tail3": [n - 2, n - 1, n]}
        for tag, rows in pats.items():
            A = [0.0] * (n * n)
            for j in range(n):
                for i in range(n):
                    if i != j and rg.unit() < 0.3:
                        A[i + j * n] = rg.uni(0.05, 1.0)
            for r in rows:
                for j in range(n):
                    A[(r - 1) + j * n] = 0.0
            d = []
            for i in range(n):
                s = 0.0
                for j in range(n):
                    s += A[i + j * n]
                d.append(s)
            for r in rows:
                d[r - 1] = 0.0
            put("p207c-mld-Z%d-%s" % (n, tag), n, n, d, A)
    # W: finite positive d, special entries in A (NaN, Inf, -Inf, -0) and extreme d (1/d subnormal or overflowing)
    ext = [2.0 ** 1023, 1.5 * 2.0 ** 1022, 1e308, 1e-308, 2.0 ** -1074, 1e-300, 1e300, 3.0e-310, 7.0, 0.1]
    for n in (11, 12, 33, 129):
        for rep in range(3):
            A = wide_matrix(rg, n, n)
            for _ in range(max(3, n * n // 50)):
                A[rg.below(n * n)] = (NAN, INF, -INF, NZ, 1e308, -1e308, 5e-324)[rg.below(7)]
            d = pos_d(rg, n)
            for _ in range(3):
                d[rg.below(n)] = ext[rg.below(len(ext))]
            put("p207c-mld-W%d-%d" % (n, rep), n, n, d, A)
    # V: non-square right-hand sides (recorded; the engine calls only the square form)
    for n in (9, 10, 11, 12, 33):
        for m in (1, 2, 3, 12, 40):
            put("p207c-mld-V%dx%d" % (n, m), n, m, pos_d(rg, n), wide_matrix(rg, n, m))
            d = pos_d(rg, n)
            d[1] = 0.0
            put("p207c-mld-V%dx%dz" % (n, m), n, m, d, wide_matrix(rg, n, m))
    # rowsum: sum(W, 2) with minus-zero rows (the start value of the accumulation)
    for n in (3, 12, 50):
        W = [0.0] * (n * n)
        for j in range(n):
            W[0 + j * n] = NZ                              # row 1: all -0
            W[1 + j * n] = NZ if j % 2 == 0 else 0.0      # row 2: -0 and +0
            W[2 + j * n] = NZ if j % 3 else 0.5            # row 3: -0 and one value
        put("p207c-rowsum-%d" % n, n, n, [], W, kind="rowsum")
    return cs


# ---------------------------------------------------------------------------------------------------------- exp and log sweeps
def hi(w):
    return (w >> 32) & 0xFFFFFFFF


def exp_sets(rg):
    S = []

    def add(name, ws):
        S.append((name, ws))

    # e1: uniform in value, both signs, |x| < 746
    add("e1-uniform", [d2w((-1.0 if rg.below(2) else 1.0) * rg.uni(0.0, 746.0)) for _ in range(150000)])
    # e2: random exponent field (|x| from 2^-63 to 2^10), full random mantissa and sign
    add("e2-expfield", [((rg.below(2) << 63) | ((0x3C0 + rg.below(0x409 - 0x3C0 + 1)) << 52) | (rg.u64() & ((1 << 52) - 1)))
                        for _ in range(150000)])
    # e3: a window of 17 words around every reduction boundary, each integer multiple of ln2 up to the overflow and underflow
    #     limits, 2^-28, 1, and the cut words of the algorithm; both signs
    ln2 = math.log(2.0)
    centres = {d2w(0.5 * ln2), d2w(1.5 * ln2), d2w(2.0 ** -28), d2w(1.0), d2w(709.782712893383973096),
               d2w(745.133219101941108420), 0x3FD62E42FFFFFFFF, 0x3FD62E4300000000, 0x3FF0A2B2FFFFFFFF, 0x3FF0A2B300000000}
    for k in range(1, 1076):
        centres.add(d2w(k * ln2))
        centres.add(d2w((k + 0.5) * ln2))
    ws = []
    for c in sorted(centres):
        for dlt in range(-8, 9):
            for sgn in (0, 1):
                ws.append(((c + dlt) & ((1 << 63) - 1)) | (sgn << 63))
    add("e3-boundaries", ws)
    # e4: integers and half integers, and k/8 near zero
    ws = [d2w(float(k)) for k in range(-746, 711)] + [d2w(k + 0.5) for k in range(-746, 710)] + [d2w(k / 8.0) for k in range(-64, 65)]
    add("e4-integers", ws)
    # e5: eigenvalue-like: the values a graph of n <= 1000 can give (|x| <= 1000), random with 1 to 17 digits
    ws = []
    for _ in range(60000):
        v = round(rg.uni(-1000.0, 1000.0), rg.below(10))       # 0 to 9 decimals, or the full 17 digits when below(10) = 9 is not enough
        ws.append(d2w(float(v)))
        ws.append(d2w(rg.uni(-1000.0, 1000.0)))
    add("e5-eigvalues", ws)
    # e6: special words: NaN payloads and signs, infinities, zeros, subnormals, the largest and smallest normals
    sp = [0x7FF8000000000000, 0xFFF8000000000000, 0x7FF0000000000001, 0xFFF0000000000001, 0x7FF8000000000001, 0xFFF8000000000001,
          0x7FFFFFFFFFFFFFFF, 0xFFFFFFFFFFFFFFFF, 0x7FF4000000000000, 0x7FF7FFFFFFFFFFFF,
          0x7FF0000000000000, 0xFFF0000000000000, 0x0000000000000000, 0x8000000000000000,
          0x0000000000000001, 0x8000000000000001, 0x000FFFFFFFFFFFFF, 0x800FFFFFFFFFFFFF, 0x0010000000000000, 0x8010000000000000,
          0x7FEFFFFFFFFFFFFF, 0xFFEFFFFFFFFFFFFF]
    for k in range(1, 53):
        sp.append(k)                      # subnormals with one bit pattern per magnitude
        sp.append((1 << 63) | k)
        sp.append(1 << (k - 1))
    add("e6-special", sp)
    return S


def log_sets(rg):
    S = []

    def add(name, ws):
        S.append((name, ws))

    add("l1-unit", [d2w(1.0 - rg.unit()) for _ in range(150000)])                 # uniform in (0, 1]
    add("l2-expfield", [(((0x001 + rg.below(0x7FE)) << 52) | (rg.u64() & ((1 << 52) - 1))) for _ in range(120000)])  # all normals
    ws = []
    for _ in range(80000):                                                       # |x - 1| < 2^-4, dense mantissa
        ws.append(d2w(1.0 + (rg.unit() - 0.5) * 0.125))
    one = d2w(1.0)
    for k in range(-3000, 3001):
        ws.append(one + k)
    add("l3-near1", ws)
    ws = []
    for digits in (2, 3, 4, 5, 6):
        for k in range(1, 10 ** digits + 1, max(1, 10 ** digits // 2000)):
            ws.append(d2w(round(k / 10 ** digits, digits)))
    add("l4-decimals", ws)
    ws = []
    for e in range(-1074, 1024):
        base = d2w(2.0 ** e) if e >= -1022 else (1 << (e + 1074))
        for dlt in (-3, -2, -1, 0, 1, 2, 3):
            if base + dlt > 0:
                ws.append(base + dlt)
    add("l5-powers", ws)
    sp = [0x0000000000000000, 0x8000000000000000, 0x3FF0000000000000, 0x7FF0000000000000, 0x7FF8000000000000, 0xFFF8000000000000,
          0x7FF0000000000001, 0xFFFFFFFFFFFFFFFF, 0x7FEFFFFFFFFFFFFF, 0x0000000000000001, 0x000FFFFFFFFFFFFF, 0x0010000000000000,
          0x3FEBBD5A6A6BACFF, 0x3FE61CAC083126E9, 0x3FE93F49311AAE81]
    add("l6-special", sp)
    # l7: negative reals (log is complex there; recorded for the record, the engine refuses them: DEVIATIONS 47)
    ws = [d2w(x) for x in (-1.0, -0.5, -2.0, -1e-300, -5e-324, -INF, -0.25, -0.999999, -1e300, -3.0)]
    add("l7-negative", ws)
    return S


# ---------------------------------------------------------------------------------------------------------- sg
def sg_graphs():
    G = []

    def put(name, n, W):
        G.append((name, n, W))

    def blank(n):
        return [0.0] * (n * n)

    def setsym(W, n, i, j, v):
        W[i + j * n] = v
        W[j + i * n] = v

    # two nodes joined by weight 800 (eigenvalues +-800), isolated nodes after / before / around them
    for tag, n, ix in (("end", 5, (0, 1)), ("first", 5, (3, 4)), ("mid", 5, (0, 4))):
        W = blank(n)
        setsym(W, n, ix[0], ix[1], 800.0)
        put("sg-pair800-iso%s" % tag, n, W)
    # triangle with weight 400 (lambda = 800), three isolated nodes at the end
    W = blank(6)
    for i, j in ((0, 1), (0, 2), (1, 2)):
        setsym(W, 6, i, j, 400.0)
    put("sg-tri400-iso3", 6, W)
    # a diagonal matrix (self-loops; not an engine input, the zero entries of V are guaranteed): V = I, E(1) = Inf
    W = blank(4)
    for i, v in enumerate((800.0, 1.0, 2.0, 3.0)):
        W[i + i * 4] = v
    put("sg-diag800", 4, W)
    # the overflow boundary: the pair with weight w = 709.782712893383973096 (E finite) and with the next word up (E = Inf)
    wb = w2d(0x40862E42FEFA39EF)
    for tag, w in (("w", wb), ("wnext", w2d(0x40862E42FEFA39F0)), ("wprev", w2d(0x40862E42FEFA39EE))):
        W = blank(5)
        setsym(W, 5, 0, 1, w)
        put("sg-bound-%s" % tag, 5, W)
    # the engine's own domain: binary graphs, n <= 1000. Complete graph on 720 nodes (lambda = 719) plus 40 isolated nodes at
    # the end; the same with the isolated nodes first; a dense random graph on 800 nodes (no isolated node, no zero in V)
    for tag, n, k, first in (("iso-end", 760, 720, False), ("iso-first", 760, 720, True)):
        W = blank(n)
        off = (n - k) if first else 0
        for j in range(k):
            for i in range(k):
                if i != j:
                    W[(off + i) + (off + j) * n] = 1.0
        put("sg-k720-%s" % tag, n, W)
    rg = SM(7207)
    n = 800
    W = blank(n)
    for j in range(n):
        for i in range(j + 1, n):
            if rg.unit() < 0.92:
                W[i + j * n] = W[j + i * n] = 1.0
    put("sg-rand800", n, W)
    return G


# ---------------------------------------------------------------------------------------------------------- main
def main(out):
    os.makedirs(out, exist_ok=True)

    # mld
    rg = SM(20701)
    b = Bin()
    idx = []
    for c in mld_cases(rg):
        d_off = b.add_doubles(c["d"])
        a_off = b.add_doubles(c["A"])
        idx.append({"case": c["case"], "kind": c["kind"], "n": c["n"], "m": c["m"], "d_off": d_off, "a_off": a_off})
    b.dump(os.path.join(out, "p207c_mld.bin"))
    json.dump({"cases": idx, "words": len(b.w)}, open(os.path.join(out, "p207c_mld.json"), "w"), separators=(",", ":"))

    # exp and log
    for part, sets in (("expx", exp_sets(SM(20702))), ("lgx", log_sets(SM(20703)))):
        b = Bin()
        idx = []
        for name, ws in sets:
            off = b.add_words(ws)
            idx.append({"name": name, "off": off, "len": len(ws)})
        b.dump(os.path.join(out, "p207c_%s.bin" % part))
        json.dump({"sets": idx, "words": len(b.w)}, open(os.path.join(out, "p207c_%s.json" % part), "w"), separators=(",", ":"))

    # sg
    b = Bin()
    idx = []
    for name, n, W in sg_graphs():
        idx.append({"name": name, "n": n, "w_off": b.add_doubles(W)})
    b.dump(os.path.join(out, "p207c_sg.bin"))
    json.dump({"graphs": idx, "words": len(b.w)}, open(os.path.join(out, "p207c_sg.json"), "w"), separators=(",", ":"))

    # edge: nothing to read
    json.dump({}, open(os.path.join(out, "p207c_edge.json"), "w"))
    with open(os.path.join(out, "p207c_edge.bin"), "wb") as f:
        pass


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cases/p207c")
