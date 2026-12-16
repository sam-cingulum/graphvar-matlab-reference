"""Inputs for P2-07 battery B and the 07d stage-0 probe (drivers/ref_p207b.m). Writes <out>/p207b_<part>.json for the
parts stage, inv, mld, mfpt, log, misc, env. Synthetic only; seeded; byte-identical on every run.

Hex words are 16-hex big-endian binary64. Matrices are column-major.
  stage  mats  [{"name", "family", "n", "A"}]   A = transpose of a row-stochastic P (or a generic matrix): the inputs of the
                                                dgeev stage probes. P is formed here in Python by one division per entry.
  inv    mats  [{"name", "family", "n", "A"}]   inputs of the inv / dgetrf / dgetri / dgecon probes
  mld    cases [{"case", "n", "d", "A"}]        diag(d) \\ A, A ./ d and A .* (1 ./ d)
  mfpt   graphs [{"name", "family", "n", "W"}]  adjacency matrices for mean_first_passage_time (BCT) and its GraphVar wrapper
  log    mats  [{"name", "n", "D"}]             inputs of distance_wei_floyd(D, 'log') and of the corrected range check
  misc   graphs [{"name", "n", "W"}], kvals     kcore_bu / kcore_bd at special k
  env    nothing
"""
import json, os, random, struct, sys

hx = lambda x: struct.pack(">d", x).hex()
R = random.Random(2708)


def sym(n, f):
    W = [0.0] * (n * n)
    for j in range(n):
        for i in range(j + 1, n):
            W[i + j * n] = W[j + i * n] = f(i, j)
    return W


def dirg(n, f):
    W = [0.0] * (n * n)
    for j in range(n):
        for i in range(n):
            if i != j:
                W[i + j * n] = f(i, j)
    return W


def pw(p, lo=0.05, hi=1.0):
    return lambda i, j: (lo + (hi - lo) * R.random()) if R.random() < p else 0.0


def pb(p):
    return lambda i, j: 1.0 if R.random() < p else 0.0


def rowstoch_T(W, n):
    """A = P^T where P(i,j) = W(i,j) / rowsum(i); a zero row stays zero. Rowsum is a plain left-to-right sum."""
    A = [0.0] * (n * n)
    for i in range(n):
        s = 0.0
        for j in range(n):
            s += W[i + j * n]
        if s != 0.0:
            for j in range(n):
                A[j + i * n] = W[i + j * n] / s
    return A


def blocks(n, k, f):
    """k diagonal blocks, symmetric inside each, nothing between."""
    sz = [n // k + (1 if t < n % k else 0) for t in range(k)]
    lab = [t for t, s in enumerate(sz) for _ in range(s)]
    return sym(n, lambda i, j: f(i, j) if lab[i] == lab[j] else 0.0)


def connected(n, W):
    seen, st = {0}, [0]
    while st:
        u = st.pop()
        for v in range(n):
            if v not in seen and (W[u + v * n] != 0 or W[v + u * n] != 0):
                seen.add(v)
                st.append(v)
    return len(seen) == n


def conn_sym(n, mk):
    while True:
        W = mk(n)
        if connected(n, W):
            return W


SMALL = list(range(2, 13))
MID = [16, 20, 30, 50, 74, 75, 76, 100, 128, 129]
BIG = [200, 268, 379]
ALLN = SMALL + MID + BIG


def graphs():
    """name -> (family, n, W): the adjacency matrices of every chain family."""
    G = {}

    def put(name, fam, n, W):
        assert name not in G
        G[name] = (fam, n, W)

    for n in ALLN:
        put(f"rwu{n}", "rw_und", n, conn_sym(n, lambda m: sym(m, pw(0.6 if m <= 30 else 0.3 if m <= 130 else 0.1))))
    for n in SMALL + MID + [268, 379]:
        put(f"bnu{n}", "bin_und", n, conn_sym(n, lambda m: sym(m, pb(0.6 if m <= 30 else 0.3 if m <= 130 else 0.1))))
    for n in ALLN:
        p = 0.5 if n <= 12 else 0.3 if n <= 50 else 0.15 if n <= 130 else 0.08
        while True:
            W = dirg(n, pw(p))
            if all(any(W[i + j * n] != 0 for j in range(n)) for i in range(n)):
                break
        put(f"drw{n}", "dir_rand", n, W)
    for n in [4, 6, 12, 30, 100, 268]:
        W = dirg(n, lambda i, j: 1.0 if (i != n - 1 and i != n - 2 and R.random() < 0.5) else 0.0)
        put(f"dsk{n}", "dir_sink", n, W)
        W2 = dirg(n, lambda i, j: (0.1 + R.random()) if (j >= n - 2 and i < n - 2 and R.random() < 0.6) or (i < n - 2 and R.random() < 0.3) else 0.0)
        put(f"dsw{n}", "dir_sink_pair", n, W2)
    for n in list(range(3, 13)) + [30, 64, 268]:
        put(f"cyc{n}", "periodic", n, sym(n, lambda i, j: 1.0 if (i - j) in (1, n - 1) else 0.0))
        put(f"dcy{n}", "periodic_dir", n, dirg(n, lambda i, j: 1.0 if (j - i) % n == 1 else 0.0))
    for n in [6, 12, 30]:
        put(f"bip{n}", "periodic", n, sym(n, lambda i, j: 1.0 if (i % 2) != (j % 2) else 0.0))
    for n in [4, 5, 6, 8, 12, 30, 100, 268]:
        for k in (2, 3):
            if n >= 2 * k:
                put(f"dis{k}_{n}", "disconnected", n, blocks(n, k, lambda i, j: 1.0 if R.random() < 0.8 else 0.0))
    for n in [5, 10, 50]:
        put(f"kmp{n}", "complete", n, sym(n, lambda i, j: 1.0))
    for n in [8, 50, 268]:
        put(f"str{n}", "star", n, sym(n, lambda i, j: 1.0 if j == 0 else 0.0))
    for n in [20, 100]:
        put(f"rng{n}", "ring_w", n, sym(n, lambda i, j: (0.5 + R.random()) if (i - j) in (1, n - 1) else 0.0))
    return G


def generic():
    """Generic non-symmetric matrices (dgeev quirks), balancing and permutation cases."""
    M = {}

    def put(name, fam, n, A):
        assert name not in M and len(A) == n * n
        M[name] = (fam, n, A)

    for n in [3, 5, 8, 16, 50, 74, 75, 76, 100, 128, 200, 379]:
        put(f"gen{n}", "gen", n, [R.gauss(0, 1) for _ in range(n * n)])
    for n in [5, 12, 50]:
        sc = [2.0 ** R.randint(-20, 20) for _ in range(n)]
        put(f"scl{n}", "scaled", n, [R.gauss(0, 1) * sc[i] / sc[j] for j in range(n) for i in range(n)])
    for n in [5, 12, 50, 100]:
        put(f"tri{n}", "permutable", n, [R.gauss(0, 1) if (i <= j or R.random() < 0.05) else 0.0 for j in range(n) for i in range(n)])
    for n in [12, 50]:
        put(f"big{n}", "huge", n, [R.gauss(0, 1) * 1e200 for _ in range(n * n)])
        put(f"tny{n}", "tiny", n, [R.gauss(0, 1) * 1e-200 for _ in range(n * n)])
    put("rot2", "complex", 2, [0.0, -1.0, 1.0, 0.0])
    put("rot3", "complex", 3, [0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0])
    put("zero5", "zero", 5, [0.0] * 25)
    put("id5", "identity", 5, [1.0 if i == j else 0.0 for j in range(5) for i in range(5)])
    put("jord4", "defective", 4, [1.0 if i == j else (1.0 if j == i + 1 else 0.0) for j in range(4) for i in range(4)])
    return M


def stage_mats(G, M):
    out = []
    for k, (fam, n, W) in G.items():
        out.append({"name": k, "family": fam, "n": n, "A": [hx(x) for x in rowstoch_T(W, n)]})
    for k, (fam, n, A) in M.items():
        out.append({"name": k, "family": fam, "n": n, "A": [hx(x) for x in A]})
    return out


def inv_mats(G, M):
    out = []

    def put(name, fam, n, A):
        out.append({"name": name, "family": fam, "n": n, "A": [hx(x) for x in A]})

    # I - P + 1 w with w the uniform vector (a stand-in for the stationary vector) for a subset of the chains
    for k, (fam, n, W) in G.items():
        if k.startswith(("rwu", "drw", "cyc", "dcy", "dis", "dsw")) and n <= 129 or k in ("rwu268", "rwu379", "drw268", "dis2_268"):
            P = rowstoch_T(W, n)  # this is P^T; transpose back below
            A = [0.0] * (n * n)
            for i in range(n):
                for j in range(n):
                    A[i + j * n] = (1.0 if i == j else 0.0) - P[j + i * n] + 1.0 / n
            put("iz_" + k, "z_like", n, A)
    for n in list(range(1, 13)) + [16, 30, 50, 64, 100, 128, 200, 268, 379]:
        put(f"ig{n}", "gauss", n, [R.gauss(0, 1) for _ in range(n * n)])
    for n in [3, 8, 50, 200]:
        put(f"idd{n}", "diag_dom", n, [(n + 1.0 + R.random()) if i == j else R.uniform(-1, 1) for j in range(n) for i in range(n)])
    for n in [3, 4, 5, 8, 12]:
        put(f"iint{n}", "integer", n, [float(R.randint(-3, 3)) for _ in range(n * n)])
    for n in [5, 8, 10, 12]:
        put(f"ihil{n}", "hilbert", n, [1.0 / (i + j + 1) for j in range(n) for i in range(n)])
    for n in [4, 12, 50]:
        A = [R.gauss(0, 1) for _ in range(n * n)]
        for j in range(n):
            A[1 + j * n] = A[0 + j * n]  # rows 1 and 2 equal: exactly singular
        put(f"isg{n}", "singular", n, A)
        B = [R.gauss(0, 1) for _ in range(n * n)]
        for j in range(n):
            B[1 + j * n] = B[0 + j * n] * (1.0 + 1e-16 * R.random())
        put(f"ins{n}", "near_singular", n, B)
        Cc = [R.gauss(0, 1) for _ in range(n * n)]
        for i in range(n):
            Cc[i + (n - 1) * n] = 0.0
        put(f"izc{n}", "zero_column", n, Cc)
    put("i1z", "scalar", 1, [0.0])
    put("i1a", "scalar", 1, [2.0])
    put("i1t", "scalar", 1, [1e-310])
    put("i1h", "scalar", 1, [1e300])
    put("i2nan", "nan", 2, [1.0, 2.0, float("nan"), 3.0])
    put("i2inf", "inf", 2, [1.0, 2.0, float("inf"), 3.0])
    put("i3big", "huge", 3, [R.gauss(0, 1) * 1e300 for _ in range(9)])
    return out


def mld_cases():
    cs = []
    for n in list(range(1, 13)) + [50, 268, 379]:
        d = [R.uniform(0.5, 20.0) for _ in range(n)]
        A = [R.uniform(0, 1) if R.random() < 0.5 else 0.0 for _ in range(n * n)]
        cs.append({"case": f"p207b-mld-rand{n}", "n": n, "d": [hx(x) for x in d], "A": [hx(x) for x in A]})
    n = 6
    A = [R.uniform(-1, 1) for _ in range(n * n)]
    for tag, dv in (("zero", 0.0), ("negzero", -0.0), ("sub", 1e-310), ("neg", -2.0), ("inf", float("inf")), ("nan", float("nan")),
                    ("tiny", 1e-300), ("huge", 1e300)):
        d = [1.5, 2.5, dv, 4.0, 0.75, 3.0]
        cs.append({"case": f"p207b-mld-sp-{tag}", "n": n, "d": [hx(x) for x in d], "A": [hx(x) for x in A]})
    A0 = [0.0] * (n * n)
    A0[0] = 1.0
    cs.append({"case": "p207b-mld-zerorow", "n": n, "d": [hx(x) for x in [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]], "A": [hx(x) for x in A0]})
    return cs


def log_mats():
    out = []

    def put(name, n, D):
        out.append({"name": name, "n": n, "D": [hx(x) for x in D]})

    put("lg8", 8, sym(8, lambda i, j: R.choice([0.0, 0.25, 0.5, 0.75, 1.0])))
    put("lg8d", 8, dirg(8, lambda i, j: R.choice([0.0, 0.1, 0.5, 1.0])))
    put("lg6hi", 6, sym(6, lambda i, j: R.choice([0.0, 0.5, 1.0, 1.0000000000000002, 2.0])))
    put("lg5neg", 5, sym(5, lambda i, j: R.choice([0.0, 0.5, -0.5])))
    put("lg30", 30, sym(30, pw(0.3, 0.01, 1.0)))
    put("lg3one", 3, sym(3, lambda i, j: 1.0))
    put("lg1", 1, [0.0])
    return out


def misc():
    gs = []

    def put(name, n, W):
        gs.append({"name": name, "n": n, "W": [hx(x) for x in W]})

    put("kr12", 12, sym(12, lambda i, j: 1.0 if (i - j) in (1, 11) else 0.0))
    put("ks8", 8, sym(8, lambda i, j: 1.0 if j == 0 else 0.0))
    put("kb30", 30, sym(30, pb(0.2)))
    put("kd12", 12, dirg(12, pb(0.3)))
    put("kw12", 12, sym(12, pw(0.5)))
    put("kl12", 12, [1.0 if (i == j and i < 3) or (i != j and R.random() < 0.3) else 0.0 for j in range(12) for i in range(12)])
    kv = [float("nan"), -1.0, 0.0, 0.5, 1.0, 2.5, 3.0, float("inf"), 1e-300, -0.0]
    return {"graphs": gs, "kvals": [hx(x) for x in kv]}


def main(out):
    os.makedirs(out, exist_ok=True)
    G = graphs()
    M = generic()

    def dump(part, doc):
        with open(os.path.join(out, f"p207b_{part}.json"), "w") as f:
            json.dump(doc, f, separators=(",", ":"))

    dump("stage", {"mats": stage_mats(G, M)})
    dump("inv", {"mats": inv_mats(G, M)})
    dump("mld", {"cases": mld_cases()})
    dump("mfpt", {"graphs": [{"name": k, "family": f, "n": n, "W": [hx(x) for x in W]} for k, (f, n, W) in G.items()]})
    dump("log", {"mats": log_mats()})
    dump("misc", misc())
    dump("env", {})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cases/p207b")
