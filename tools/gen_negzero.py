"""Inputs for the negative-zero battery (drivers/ref_negzero.m, workflow ref-negzero.yml; the question: where does GraphVar 2.03a's job path set,
keep or flip the sign of a zero between the loaded matrix and a measure's input, and in which output words does it show).
Synthetic only, seeded, byte-identical on every run and every Python (random words come from splitmix64, not the random module).
This file builds inputs and the job table only. It does not compute any measure, threshold or randomiser.
Writes into <out>/ (default cases/negzero):
  negzero_in.json   {"J", "n", "mats": {name: {"off"}}, "jobs": [...], "rdir": [...]}
  negzero_in.bin    the matrices: concatenated big-endian binary64 (raw 64-bit patterns), n x n, column-major, n = 10
  negzero_manifest.txt   counts and the matrix names
The matrices (all n = 10; "idx" below is 1-based, row first):
  A   symmetric, signed weights (about 45 percent negative, magnitudes 0.1 to 0.9). Zero words: pair (3,6) -0/-0; pair (2,9) -0/-0;
      (4,7) = -0 but (7,4) = +0; (1,5) = +0 but (5,1) = -0; node 8: every off-diagonal entry of its row and column -0; node 10: every
      off-diagonal entry of its row and column +0. Negatives forced beside -0 in rows 2 and 3. Diagonal: -0 at 1, 5, 8; +0 at 2, 4, 7, 9, 10;
      0.75 at 3 and -0.5 at 6.
  B   asymmetric, signed. About a quarter of the off-diagonal entries are zero, each -0 or +0 by a coin. Row 8: all off-diagonal -0.
      Column 4: all off-diagonal -0. Diagonal: -0 at 2 and 7; -0.25 at 3; 0.5 at 10; +0 elsewhere.
  C   symmetric, positive weights only, sparse (a chain 1-2-...-10 is always present, so it is connected). Zero pairs: -0/-0, +0/+0, or
      mixed by a coin; pair (3,6) -0/-0; (4,7) -0/+0; (1,5) +0/-0. Diagonal: -0 at 2, 5, 9; 0.6 at 3; +0 elsewhere.
  D   C with node 8 made all -0 (row and column, off-diagonal): the chain edges at node 8 are replaced by -0.
  E   C with every -0 replaced by +0 (the control for C).    F   D with every -0 replaced by +0 (the control for D).
  Abin, Bbin, Cbin   A, B, C with every nonzero entry replaced by 1 (zero words kept as they are).
  PA, PB, PC   p-value matrices on the grid k/64 (exact in binary64), some entries exactly 0.5 and 0.75 and 0.25 where A, B, C have -0.
Jobs ("jobs"): one CalcVars call each (GraphVar's own job, the arguments GraphVar_calc passes). Fields: name, part, seed (the stream is
set with rng(seed, 'twister') before CalcVars), subjects (static: {"name", "R", "P"}; dynamic: {"name", "win": [matrices], "P": [..]}),
thrType (1 proportional, 2 absolute, 3 p-value, 4 none), thr (the row vector CalcVars gets), wAdj (0 keep, 1 absolute, 2 negative to zero),
mask (region numbers to remove), B and W (function names of the two lists), doRandom, nRandom, randFn, iter, forType, norm, dynStr.
"rdir": direct randomiser calls: name (randomiser), mat, arg (iteration count or alpha), seed.
"""
import json, os, struct, sys

M64 = (1 << 64) - 1
N = 10
NEG0 = -0.0


class SM:
    def __init__(self, seed):
        self.s = seed & M64

    def u64(self):
        self.s = (self.s + 0x9E3779B97F4A7C15) & M64
        z = self.s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
        return z ^ (z >> 31)

    def unit(self):
        return (self.u64() >> 11) / float(1 << 53)


def d2w(x):
    return struct.unpack(">Q", struct.pack(">d", x))[0]


def zero_mat():
    return [[0.0] * N for _ in range(N)]


def setsym(M, i, j, v):
    M[i - 1][j - 1] = v
    M[j - 1][i - 1] = v


def weight(rng, neg_prob):
    s = -1.0 if rng.unit() < neg_prob else 1.0
    return s * (0.1 + 0.8 * rng.unit())


def make_A():
    rng = SM(20261220 * 1000 + 1)
    A = zero_mat()
    for i in range(1, N + 1):
        for j in range(i + 1, N + 1):
            setsym(A, i, j, weight(rng, 0.45))
    setsym(A, 2, 4, -0.4)      # negatives beside -0 in rows 2 and 3
    setsym(A, 2, 6, -0.35)
    setsym(A, 3, 5, -0.6)
    setsym(A, 3, 7, -0.15)
    setsym(A, 3, 6, NEG0)
    setsym(A, 2, 9, NEG0)
    A[3][6] = NEG0             # (4,7) = -0
    A[6][3] = 0.0              # (7,4) = +0
    A[0][4] = 0.0              # (1,5) = +0
    A[4][0] = NEG0             # (5,1) = -0
    for j in range(1, N + 1):
        if j != 8:
            setsym(A, 8, j, NEG0)
        if j != 10:
            setsym(A, 10, j, 0.0)
    setsym(A, 8, 10, NEG0)     # node 8 beats node 10 at their shared pair
    for k, v in {1: NEG0, 2: 0.0, 3: 0.75, 4: 0.0, 5: NEG0, 6: -0.5, 7: 0.0, 8: NEG0, 9: 0.0, 10: 0.0}.items():
        A[k - 1][k - 1] = v
    return A


def make_B():
    rng = SM(20261220 * 1000 + 2)
    B = zero_mat()
    for i in range(1, N + 1):
        for j in range(1, N + 1):
            if i == j:
                continue
            if rng.unit() < 0.25:
                B[i - 1][j - 1] = NEG0 if rng.unit() < 0.5 else 0.0
            else:
                B[i - 1][j - 1] = weight(rng, 0.4)
    for j in range(1, N + 1):
        if j != 8:
            B[7][j - 1] = NEG0
        if j != 4:
            B[j - 1][3] = NEG0
    B[7][3] = NEG0
    for k, v in {1: 0.0, 2: NEG0, 3: -0.25, 4: 0.0, 5: 0.0, 6: 0.0, 7: NEG0, 8: 0.0, 9: 0.0, 10: 0.5}.items():
        B[k - 1][k - 1] = v
    return B


def make_C():
    rng = SM(20261220 * 1000 + 3)
    C = zero_mat()
    for i in range(1, N + 1):
        for j in range(i + 1, N + 1):
            if j == i + 1:
                setsym(C, i, j, 0.3 + 0.05 * weight(rng, 0.0))
            elif rng.unit() < 0.45:
                setsym(C, i, j, 0.1 + 0.85 * rng.unit())
            else:
                r = rng.unit()
                if r < 1.0 / 3.0:
                    setsym(C, i, j, NEG0)
                elif r < 2.0 / 3.0:
                    setsym(C, i, j, 0.0)
                else:
                    a, b = (NEG0, 0.0) if rng.unit() < 0.5 else (0.0, NEG0)
                    C[i - 1][j - 1] = a
                    C[j - 1][i - 1] = b
    setsym(C, 3, 6, NEG0)
    C[3][6] = NEG0
    C[6][3] = 0.0
    C[0][4] = 0.0
    C[4][0] = NEG0
    for k, v in {1: 0.0, 2: NEG0, 3: 0.6, 4: 0.0, 5: NEG0, 6: 0.0, 7: 0.0, 8: 0.0, 9: NEG0, 10: 0.0}.items():
        C[k - 1][k - 1] = v
    return C


def make_D(C):
    D = [row[:] for row in C]
    for j in range(1, N + 1):
        if j != 8:
            setsym(D, 8, j, NEG0)
    D[7][7] = NEG0
    return D


def posz(M):
    return [[0.0 if (x == 0 and str(x).startswith("-")) else x for x in row] for row in M]


def binar(M):
    return [[1.0 if x != 0 else x for x in row] for row in M]


def make_P(M, seed, special):
    rng = SM(seed)
    P = zero_mat()
    for i in range(1, N + 1):
        for j in range(1, N + 1):
            P[i - 1][j - 1] = (1 + int(rng.unit() * 62)) / 64.0
    for (i, j), v in special.items():
        P[i - 1][j - 1] = v
    return P


def colmajor(M):
    return [M[i][j] for j in range(N) for i in range(N)]


def main(out):
    os.makedirs(out, exist_ok=True)
    A, B, C = make_A(), make_B(), make_C()
    D = make_D(C)
    mats = {"A": A, "B": B, "C": C, "D": D, "E": posz(C), "F": posz(D), "Abin": binar(A), "Bbin": binar(B), "Cbin": binar(C)}
    pa = {(3, 6): 0.5, (6, 3): 0.5, (2, 9): 0.75, (9, 2): 0.75, (4, 7): 0.25, (7, 4): 0.75, (1, 5): 0.75, (5, 1): 0.25}
    for j in range(1, N + 1):
        if j != 8:
            pa[(8, j)] = 0.25 if j % 2 == 0 else 0.75
            pa[(j, 8)] = 0.75 if j % 2 == 0 else 0.25
    pb = {(8, 2): 0.5, (8, 3): 0.25, (8, 5): 0.75, (4, 1): 0.5, (4, 2): 0.25, (4, 9): 0.75}
    pc = {(3, 6): 0.5, (6, 3): 0.5, (4, 7): 0.5, (7, 4): 0.75, (1, 5): 0.25, (5, 1): 0.5}
    mats["PA"] = make_P(A, 20261220 * 1000 + 11, pa)
    mats["PB"] = make_P(B, 20261220 * 1000 + 12, pb)
    mats["PC"] = make_P(C, 20261220 * 1000 + 13, pc)
    words, off = [], {}
    for k, M in mats.items():
        off[k] = len(words)
        words.extend(d2w(x) for x in colmajor(M))
    mo = {k: {"off": v} for k, v in off.items()}

    thr = {1: [0.2, 0.9], 2: [0.2, 0, -0.3], 3: [0.5], 4: [0, 0]}
    jobs = []

    def S(name, R, P=None):
        return {"name": name, "R": R, "P": P or ("P" + R[0] if R in ("A", "B", "C") else "PC")}

    def job(name, part, subjects, thrType, thrv, **kw):
        j = {"name": name, "part": part, "seed": 20261220 * 10 + len(jobs), "subjects": subjects, "thrType": thrType, "thr": thrv, "wAdj": 0,
             "mask": [], "B": ["degrees_und"], "W": ["degrees_und"], "doRandom": 0, "nRandom": 0, "randFn": "randmio_und", "iter": 3,
             "forType": [1, 1], "norm": 0, "dynStr": "Summary: Variance over time"}
        j.update(kw)
        jobs.append(j)

    abc = [S("sA", "A"), S("sB", "B"), S("sC", "C")]
    # con: construction. Every threshold type x weight rule; the log of what the measure received is the evidence.
    for t in (1, 2, 3, 4):
        for w in (0, 1, 2):
            job("con-t%d-w%d" % (t, w), "con", abc, t, thr[t], wAdj=w)
    for t in (1, 2, 3, 4):
        job("mask-t%d" % t, "mask", abc, t, thr[t], mask=[5, 9])
    job("dyn-t2", "dyn", [{"name": "dA", "win": ["A", "B"], "P": ["PA", "PB"]}], 2, [0], wAdj=0)
    # out: output words that show the zero's sign (strengths) or the whole value (route efficiency)
    job("out-s", "out", [S("sA", "A"), S("sB", "B")], 2, [-2], B=["degrees_und"],
        W=["degrees_und", "strengths_dir", "strengths_und_sign_Spos", "strengths_und_sign_Sneg", "strengths_und_sign_vpos", "strengths_und_sign_vneg"])
    rt = ["route_efficiency2", "route_efficiency_Erout", "route_efficiency_Eloc"]
    job("out-r", "out", [S("sC", "C"), S("sD", "D"), S("sE", "E"), S("sF", "F")], 2, [-2], B=["degrees_und"] + rt, W=["degrees_und"] + rt)
    # rnd: the random networks (GraphVar's job makes them from the thresholded matrix), one randomiser per job
    for fn in ("randmio_und", "randmio_und_connected", "randmio_und_signed", "randomizer_bin_und", "randmio_dir", "randmio_dir_connected",
               "randmio_dir_signed", "null_model_und_sign", "null_model_dir_sign"):
        extra = {"forType": [1, 0], "W": []} if fn == "randomizer_bin_und" else {}   # a type that is not ticked would run its items on []
        job("rnd-" + fn, "rnd", [S("sA", "A"), S("sC", "C")], 2, [-2], doRandom=1, nRandom=2, randFn=fn, **extra)
    # nrm: normalisation by the mean over random networks (the zero-mean dialog), with and without an all -0 node
    job("nrm-D", "nrm", [S("sC", "C"), S("sD", "D")], 2, [-2], B=[], W=["route_efficiency2"], doRandom=1, nRandom=2, norm=1, forType=[0, 1])
    job("nrm-E", "nrm", [S("sC", "C"), S("sE", "E")], 2, [-2], B=[], W=["route_efficiency2"], doRandom=1, nRandom=2, norm=1, forType=[0, 1])

    rdir = []
    seed0 = 20261220 * 100
    und = ("randmio_und", "randmio_und_connected", "randmio_und_signed", "null_model_und_sign")
    dire = ("randmio_dir", "randmio_dir_connected", "randmio_dir_signed", "null_model_dir_sign")
    for fn in und:
        for m in ("A", "Abin", "C", "Cbin"):
            rdir.append({"name": fn, "mat": m, "arg": 3, "seed": seed0 + len(rdir)})
    for fn in dire:
        for m in ("B", "Bbin", "A", "C"):
            rdir.append({"name": fn, "mat": m, "arg": 3, "seed": seed0 + len(rdir)})
    for fn in und:                       # few swaps (ITER 0.2): most zero words are not touched, so their signs show
        for m in ("A", "C"):
            rdir.append({"name": fn, "mat": m, "arg": 0.2, "seed": seed0 + len(rdir)})
    for fn in dire:
        for m in ("B", "C"):
            rdir.append({"name": fn, "mat": m, "arg": 0.2, "seed": seed0 + len(rdir)})
    for m in ("Abin", "Cbin"):
        for a in (0.6, 3):
            rdir.append({"name": "randomizer_bin_und", "mat": m, "arg": a, "seed": seed0 + len(rdir)})

    q = {"J": 20261220, "n": N, "mats": mo, "jobs": jobs, "rdir": rdir}
    with open(os.path.join(out, "negzero_in.json"), "w") as f:
        json.dump(q, f, indent=1)
    with open(os.path.join(out, "negzero_in.bin"), "wb") as f:
        f.write(struct.pack(">%dQ" % len(words), *words))
    with open(os.path.join(out, "negzero_manifest.txt"), "w") as f:
        f.write("words %d\n" % len(words))
        f.write("mats %s\n" % " ".join(mo))
        f.write("jobs %d\nrdir %d\n" % (len(jobs), len(rdir)))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cases/negzero")
