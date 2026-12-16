"""Inputs for the community-structure battery (P2-06, drivers/ref_nm6_*.m). Writes <out>/nm6.json. Synthetic only (seeded).

  graphs   [{"name", "dir", "sign", "n", "W"}]: W column-major, 16-hex binary64 words, zero diagonal ("dir" = asymmetric).
  prim     {"log": [hex...], "std": [{"case", "kind", "L", "seed"}]}: primitives behind diversity (log), z-scores (std).
  cl       [{"case", "graph", "gamma", "seed", "trace"}]: community_louvain(W, gamma) with BCT 2019 first (default objective
           'modularity') and, from the same seed, GraphVar's own copy (default 'negative_asym'); trace = also run a logged copy.
  nw       [{"case", "graph", "dir", "seed"}]: BCT 2019 modularity_und (dir false) or modularity_dir (dir true), a logged copy
           that records every split's leading eigenvector, and GraphVar's own copy ("gv" order) for the small graphs.
  pc       [{"case", "fn", "graph", "ci", "orient"}]: participation_coef, module_degree_zscore, diversity_coef_sign on
           (W, Ci) with Ci given; "both" runs them with BCT 2019 first and with GraphVar's copy first.
  ag       [{"case", "n", "p", "labels", "kind"}]: agreement(ci), ci an n x p matrix (labels column-major) or a p x 1 cell
           of n x 1 columns (kind "cell"); "mat" or "cell".
  pd       [{"case", "x", "y", "shape"}]: partition_distance(x, y); shape = [rows, cols] of each input (same for x and y unless
           "shape_y" is given). "one" = partition_distance(x) alone.
  cu       [{"case", "graph", "k", "norm", "tau", "reps", "seed"}]: k runs of community_louvain(W) from rng(seed), their
           agreement (as the GraphVar helper does), optionally divided by k, then consensus_und(D, tau, reps) on the same
           stream. "dgraph" cases give consensus_und the graph itself as D.
  items    [{"case", "fn", "graph", "seed", "order"}]: a GraphVar menu helper fn(W) after rng(seed); "gv" = ext/BCT first,
           "bct" = BCT 2019 first.
  sg       [{"case", "fn", "graph", "seed"}]: GraphVar's ext/BCT modularity_louvain_und_sign(W) and modularity_finetune_und_sign(W)
           (default 'sta'), the logged copies, and the two QOut helpers.
  risk     the same shape as sg, for inputs that might never return (run last, alone).
"""
import json, os, random, struct, sys

hx = lambda x: struct.pack(">d", x).hex()


def und(n, val):
    W = [0.0] * (n * n)
    for j in range(n):
        for i in range(j + 1, n):
            W[i + j * n] = W[j + i * n] = val(i, j)
    return W


def dirg(n, val):
    W = [0.0] * (n * n)
    for j in range(n):
        for i in range(n):
            if i != j:
                W[i + j * n] = val(i, j)
    return W


def main(out):
    os.makedirs(out, exist_ok=True)
    R = random.Random(6606)
    doc = {"graphs": [], "prim": {}, "cl": [], "nw": [], "pc": [], "ag": [], "pd": [], "cu": [], "items": [], "sg": [],
           "risk": []}
    seed = lambda: R.randrange(1, 2**32)
    wv = lambda: R.randrange(1, 2**20) / 2**20
    sv = lambda: R.randrange(-2**20, 2**20) / 2**20
    N = {}

    def add(name, directed, n, W):
        assert len(W) == n * n and all(W[i + i * n] == 0 for i in range(n)), name
        sym = all(W[i + j * n] == W[j + i * n] for i in range(n) for j in range(n))
        assert sym != directed or n <= 1, name
        doc["graphs"].append({"name": name, "dir": directed, "sign": any(x < 0 for x in W), "n": n,
                              "W": [hx(x) for x in W]})
        N[name] = n

    def blocks(n, k, pin, pout, val):
        blk = lambda i: i * k // n
        return lambda i, j: (val() if R.random() < (pin if blk(i) == blk(j) else pout) else 0.0)

    # ---- small and degenerate graphs
    add("empty-n0", False, 0, [])
    add("single-n1", False, 1, [0.0])
    add("pair-n2", False, 2, [0.0, 1.0, 1.0, 0.0])
    add("zero-n5", False, 5, [0.0] * 25)
    add("oneedge-n6", False, 6, und(6, lambda i, j: 0.75 if (i, j) == (3, 1) else 0.0))
    add("allneg-n8", False, 8, und(8, lambda i, j: -wv() if R.random() < 0.6 else 0.0))
    add("hugew-n6", False, 6, und(6, lambda i, j: 1e300 if R.random() < 0.7 else 0.0))
    add("tiny-n8", False, 8, und(8, lambda i, j: 1e-300 * wv() if R.random() < 0.6 else 0.0))
    for n, p in [(10, 0.3), (20, 0.2), (40, 0.15)]:
        add(f"und-wei-n{n}-p{p}", False, n, und(n, lambda i, j: wv() if R.random() < p else 0.0))
        add(f"und-bin-n{n}-p{p}", False, n, und(n, lambda i, j: 1.0 if R.random() < p else 0.0))
    add("und-blocks-n32", False, 32, und(32, blocks(32, 4, 0.7, 0.05, wv)))
    add("und-bblocks-n32", False, 32, und(32, blocks(32, 4, 0.7, 0.05, lambda: 1.0)))
    add("und-ring-n20", False, 20, und(20, lambda i, j: 1.0 if (i - j) % 20 in (1, 19) else 0.0))
    add("und-full-n8", False, 8, und(8, lambda i, j: 1.0))
    add("und-twocomp-n16", False, 16, und(16, lambda i, j: 0.0 if (i < 8) != (j < 8) else (wv() if R.random() < 0.5 else 0.0)))
    add("und-isolated-n12", False, 12, und(12, lambda i, j: 0.0 if j == 0 else (1.0 if R.random() < 0.5 else 0.0)))
    add("und-wide-n20", False, 20, und(20, lambda i, j: (2.0 ** R.randrange(-30, 30) * wv()) if R.random() < 0.4 else 0.0))
    add("und-sgn-n10-p0.6", False, 10, und(10, lambda i, j: sv() if R.random() < 0.6 else 0.0))
    add("und-sgn-n40-p0.3", False, 40, und(40, lambda i, j: sv() if R.random() < 0.3 else 0.0))
    add("und-sgnblocks-n24", False, 24,
        und(24, lambda i, j: (wv() if i // 8 == j // 8 else -wv()) if R.random() < 0.5 else 0.0))
    add("dir-wei-n20-p0.25", True, 20, dirg(20, lambda i, j: wv() if R.random() < 0.25 else 0.0))
    add("dir-bin-n15-p0.3", True, 15, dirg(15, lambda i, j: 1.0 if R.random() < 0.3 else 0.0))
    add("dir-blocks-n24", True, 24, dirg(24, lambda i, j: (wv() if R.random() < (0.6 if i // 8 == j // 8 else 0.05) else 0.0)))
    # ---- GraphVar's sizes (268 and 379 regions)
    for n in (268, 379):
        k = 8
        add(f"und-blocks-n{n}", False, n, und(n, blocks(n, k, 0.35, 0.03, wv)))
        add(f"und-bblocks-n{n}", False, n, und(n, blocks(n, k, 0.35, 0.03, lambda: 1.0)))
        add(f"und-wei-n{n}", False, n, und(n, lambda i, j: wv() if R.random() < 0.1 else 0.0))
        add(f"und-sgnblocks-n{n}", False, n,
            und(n, lambda i, j: ((wv() if i * k // n == j * k // n else -wv()) if R.random() < 0.3 else 0.0)))
        add(f"dir-wei-n{n}", True, n, dirg(n, lambda i, j: (wv() if R.random() < (0.3 if i * k // n == j * k // n else 0.03) else 0.0)))

    nonneg = [g["name"] for g in doc["graphs"] if not g["sign"]]
    signed = [g["name"] for g in doc["graphs"] if g["sign"]]
    und_graphs = [g["name"] for g in doc["graphs"] if not g["dir"]]
    dir_graphs = [g["name"] for g in doc["graphs"] if g["dir"]]
    big = [f"{k}-n{n}" for n in (268, 379) for k in ("und-blocks", "und-bblocks", "und-wei", "und-sgnblocks", "dir-wei")]

    # ---- primitives: log of probabilities and counts, std/mean/var of short and long vectors
    xs = []
    for n in range(2, 41):
        xs += [k / n for k in range(1, n)]
    for n in (44, 45, 100, 267, 268, 379, 380, 1000):
        xs += [k / n for k in range(1, n)]
    xs += [float(m) for m in range(1, 1001)] + [float(m) / 7 for m in range(1, 400)]
    xs += [R.random() for _ in range(4000)] + [2.0 ** R.randrange(-60, 60) * (1 + R.random()) for _ in range(2000)]
    xs += [1e-300, 5e-324, 2.2250738585072014e-308, 1.0, 0.5, 2.0, 1e300, 1.7976931348623157e308]
    doc["prim"]["log"] = [hx(x) for x in xs]
    doc["prim"]["std"] = []
    for L in (1, 2, 3, 4, 5, 7, 8, 9, 15, 16, 17, 31, 32, 33, 43, 44, 45, 63, 64, 65, 100, 127, 128, 129, 200, 267, 268, 379,
              1000):
        for kind in ("rand", "equal", "int", "signed"):
            doc["prim"]["std"].append({"case": f"nm6-std-{kind}-L{L}", "kind": kind, "L": L, "seed": seed()})

    # ---- community_louvain (2019 and GraphVar's copy) on the same seed
    for g in nonneg:
        if g in ("empty-n0",):
            continue
        doc["cl"].append({"case": f"nm6-cl-{g}", "graph": g, "gamma": 1.0, "seed": seed(),
                          "trace": N[g] >= 2 and g not in ("hugew-n6", "zero-n5", "oneedge-n6", "tiny-n8")})
    doc["cl"].append({"case": "nm6-cl-empty-n0", "graph": "empty-n0", "gamma": 1.0, "seed": seed(), "trace": False})
    for g in ["und-wei-n20-p0.2", "und-blocks-n32", "und-bin-n40-p0.15", "dir-blocks-n24", "und-blocks-n268", "und-wei-n268",
              "und-blocks-n379", "dir-wei-n268"]:
        for gam in (0.5, 2.0):
            doc["cl"].append({"case": f"nm6-cl-{g}-g{gam}", "graph": g, "gamma": gam, "seed": seed(), "trace": N[g] <= 40})
    for g in signed:
        doc["cl"].append({"case": f"nm6-cl-{g}", "graph": g, "gamma": 1.0, "seed": seed(), "trace": False})
    doc["cl"].append({"case": "nm6-cl-und-sgnblocks-n268-g2", "graph": "und-sgnblocks-n268", "gamma": 2.0, "seed": seed(),
                      "trace": False})

    # ---- Newman (2019) and GraphVar's copy
    for g in und_graphs:
        doc["nw"].append({"case": f"nm6-nw-{g}", "graph": g, "dir": False, "seed": seed()})
    for g in dir_graphs:
        doc["nw"].append({"case": f"nm6-nwdir-{g}", "graph": g, "dir": True, "seed": seed()})

    # ---- participation, z-score, diversity on given (W, Ci)
    def mkci(n, kind):
        if kind == "one":
            return [1] * n
        if kind == "single":
            return list(range(1, n + 1))
        if kind == "gap":
            return [R.choice([1, 2, 4, 5]) for _ in range(n)]
        if kind.startswith("bal"):
            m = int(kind[3:])
            c = [i % m + 1 for i in range(n)]
            R.shuffle(c)
            return c
        if kind == "unbal":
            c = [1 if R.random() < 0.6 else (2 if R.random() < 0.7 else R.randrange(3, 8)) for _ in range(n)]
            return c
        raise ValueError(kind)

    pc_graphs = [("und-wei-n10-p0.3", ["bal3", "gap", "one", "single"]), ("und-blocks-n32", ["bal4", "unbal"]),
                 ("und-isolated-n12", ["bal3"]), ("und-sgnblocks-n24", ["bal3", "bal5", "gap"]),
                 ("und-sgn-n40-p0.3", ["bal6"]), ("allneg-n8", ["bal2"]), ("zero-n5", ["bal2", "one"]),
                 ("dir-wei-n20-p0.25", ["bal4", "gap"]), ("dir-bin-n15-p0.3", ["bal3"]), ("und-bin-n20-p0.2", ["bal4"]),
                 ("und-ring-n20", ["bal4", "single"]), ("und-full-n8", ["bal2", "one"]),
                 ("tiny-n8", ["bal3"]), ("hugew-n6", ["bal2"]), ("oneedge-n6", ["bal2", "bal3"]),
                 ("und-blocks-n268", ["bal8", "unbal", "bal15"]), ("und-sgnblocks-n268", ["bal8", "bal12"]),
                 ("dir-wei-n268", ["bal8", "unbal"]), ("und-blocks-n379", ["bal9", "unbal", "bal16"]),
                 ("und-sgnblocks-n379", ["bal8", "bal14"]), ("dir-wei-n379", ["bal9", "unbal"]),
                 ("und-wei-n268", ["bal6"]), ("und-wei-n379", ["bal7"])]
    for g, kinds in pc_graphs:
        n = N[g]
        for kind in kinds:
            ci = mkci(n, kind)
            for orient in ("col", "row"):
                if orient == "row" and not (n <= 40 and kind in ("bal3", "bal4", "gap")):
                    continue
                for fn in ("participation_coef", "module_degree_zscore", "diversity_coef_sign"):
                    doc["pc"].append({"case": f"nm6-pc-{fn}-{g}-{kind}-{orient}", "fn": fn, "graph": g, "ci": ci,
                                      "orient": orient, "order": "both" if n <= 40 else "bct"})

    # ---- agreement
    def labels(n, p, m):
        return [R.randrange(1, m + 1) for _ in range(n * p)]

    for n, p, m, kind in [(5, 1, 3, "mat"), (5, 2, 3, "mat"), (8, 10, 4, "mat"), (12, 70, 5, "mat"), (30, 999, 6, "mat"),
                          (30, 1000, 6, "mat"), (30, 1001, 6, "mat"), (30, 2000, 6, "mat"), (30, 2001, 6, "mat"),
                          (30, 2500, 6, "mat"), (268, 70, 9, "mat"), (268, 1000, 9, "mat"), (268, 1001, 9, "mat"),
                          (268, 2500, 12, "mat"), (379, 70, 10, "mat"), (379, 1000, 10, "mat"), (379, 1500, 12, "mat"),
                          (1, 3, 1, "mat"), (2, 1, 2, "mat"),
                          (5, 3, 3, "cell"), (12, 40, 4, "cell"), (30, 1000, 6, "cell"), (268, 1000, 9, "cell"),
                          (379, 1000, 10, "cell"), (268, 1, 5, "cell")]:
        doc["ag"].append({"case": f"nm6-ag-{kind}-n{n}-p{p}", "n": n, "p": p, "labels": labels(n, p, m), "kind": kind})
    doc["ag"].append({"case": "nm6-ag-gaps", "n": 6, "p": 2, "labels": [1, 3, 3, 5, 5, 1, 2, 2, 7, 7, 7, 2], "kind": "mat"})
    doc["ag"].append({"case": "nm6-ag-zero-label", "n": 4, "p": 2, "labels": [0, 1, 1, 2, 1, 1, 2, 2], "kind": "mat"})
    doc["ag"].append({"case": "nm6-ag-negative-label", "n": 4, "p": 1, "labels": [-1, 1, 1, 2], "kind": "mat"})
    doc["ag"].append({"case": "nm6-ag-noninteger", "n": 4, "p": 1, "labels": [1.5, 1, 1, 2], "kind": "mat"})
    doc["ag"].append({"case": "nm6-ag-gaps-cell", "n": 4, "p": 2, "labels": [1, 3, 3, 5, 2, 2, 7, 7], "kind": "cell"})

    # ---- partition_distance
    def part(n, m):
        return [R.randrange(1, m + 1) for _ in range(n)]

    for n, mx, my in [(6, 2, 3), (10, 3, 3), (20, 4, 5), (43, 6, 7), (44, 8, 9), (45, 7, 6), (100, 10, 12), (268, 8, 10),
                      (268, 40, 60), (379, 9, 11), (379, 100, 150), (379, 379, 379), (30, 1, 1), (30, 1, 5), (30, 30, 30),
                      (2, 2, 2), (1, 1, 1)]:
        x = part(n, mx)
        y = part(n, my)
        doc["pd"].append({"case": f"nm6-pd-n{n}-m{mx}x{my}", "x": x, "y": y, "shape": [n, 1]})
    x = part(268, 9)
    doc["pd"].append({"case": "nm6-pd-identical-n268", "x": x, "y": x, "shape": [268, 1]})
    doc["pd"].append({"case": "nm6-pd-relabelled-n20", "x": [1, 1, 2, 2, 3, 3, 1, 2, 3, 1, 1, 2, 2, 3, 3, 1, 2, 3, 1, 1],
                      "y": [5, 5, 9, 9, 2, 2, 5, 9, 2, 5, 5, 9, 9, 2, 2, 5, 9, 2, 5, 5], "shape": [20, 1]})
    doc["pd"].append({"case": "nm6-pd-gap-labels", "x": [1, 4, 4, 9, 1, 4], "y": [2, 2, 3, 3, 8, 8], "shape": [6, 1]})
    doc["pd"].append({"case": "nm6-pd-rowvec", "x": [1, 2, 2, 1, 3, 3], "y": [1, 1, 2, 2, 3, 3], "shape": [1, 6]})
    doc["pd"].append({"case": "nm6-pd-mat-6x3-6x2", "x": part(18, 3), "y": part(12, 4), "shape": [6, 3], "shape_y": [6, 2]})
    doc["pd"].append({"case": "nm6-pd-one-arg-6x3", "x": part(18, 3), "y": [], "shape": [6, 3], "one": True})
    doc["pd"].append({"case": "nm6-pd-one-arg-vec", "x": part(8, 3), "y": [], "shape": [8, 1], "one": True})
    doc["pd"].append({"case": "nm6-pd-mat-268x4-268x3", "x": part(268 * 4, 8), "y": part(268 * 3, 9), "shape": [268, 4],
                      "shape_y": [268, 3]})
    doc["pd"].append({"case": "nm6-pd-err-zero", "x": [0, 1, 1, 2], "y": [1, 1, 2, 2], "shape": [4, 1]})
    doc["pd"].append({"case": "nm6-pd-err-negative", "x": [1, 1, 2, 2], "y": [1, -1, 2, 2], "shape": [4, 1]})
    doc["pd"].append({"case": "nm6-pd-err-noninteger", "x": [1, 1.5, 2, 2], "y": [1, 1, 2, 2], "shape": [4, 1]})
    doc["pd"].append({"case": "nm6-pd-err-size", "x": [1, 1, 2, 2], "y": [1, 1, 2, 2, 3], "shape": [4, 1], "shape_y": [5, 1]})
    doc["pd"].append({"case": "nm6-pd-err-cols-vs-rows", "x": [1, 1, 2, 2], "y": [1, 1, 2, 2, 3, 3], "shape": [4, 1],
                      "shape_y": [3, 2]})
    doc["pd"].append({"case": "nm6-pd-big-label", "x": [1, 1, 2, 2], "y": [1, 1, 2, 1000], "shape": [4, 1]})

    # ---- consensus_und
    for g, k, norm, tau, reps in [("und-blocks-n32", 20, False, 0.0, 70), ("und-blocks-n32", 20, True, 0.5, 10),
                                  ("und-wei-n40-p0.15", 20, False, 0.0, 70), ("und-wei-n40-p0.15", 20, True, 0.3, 20),
                                  ("und-blocks-n268", 20, False, 0.0, 70), ("und-blocks-n268", 20, True, 0.5, 20),
                                  ("und-wei-n268", 20, True, 0.3, 10), ("und-blocks-n379", 20, False, 0.0, 70),
                                  ("und-bblocks-n379", 20, True, 0.4, 20), ("und-ring-n20", 20, False, 0.0, 70),
                                  ("und-full-n8", 10, False, 0.0, 70), ("zero-n5", 6, False, 0.0, 70)]:
        doc["cu"].append({"case": f"nm6-cu-{g}-k{k}-t{tau}-r{reps}", "graph": g, "k": k, "norm": norm, "tau": tau, "reps": reps,
                          "seed": seed(), "kind": "runs"})
    doc["cu"].append({"case": "nm6-cu-dgraph-und-bblocks-n32", "graph": "und-bblocks-n32", "k": 0, "norm": False, "tau": 0.0,
                      "reps": 10, "seed": seed(), "kind": "dgraph"})
    doc["cu"].append({"case": "nm6-cu-dgraph-zero-n5", "graph": "zero-n5", "k": 0, "norm": False, "tau": 0.0, "reps": 10,
                      "seed": seed(), "kind": "dgraph"})
    doc["cu"].append({"case": "nm6-cu-dgraph-single-n1", "graph": "single-n1", "k": 0, "norm": False, "tau": 0.0, "reps": 10,
                      "seed": seed(), "kind": "dgraph"})
    doc["cu"].append({"case": "nm6-cu-dgraph-tau-high", "graph": "und-blocks-n32", "k": 0, "norm": False, "tau": 2.0,
                      "reps": 10, "seed": seed(), "kind": "dgraph"})

    # ---- GraphVar menu helpers
    def item(fn, g, order):
        doc["items"].append({"case": f"nm6-item-{fn}-{g}-{order}", "fn": fn, "graph": g, "seed": seed(), "order": order})

    for fn in ("modularity_QOut_und", "modularity_louvain_QOut_und"):
        for g in ("und-wei-n10-p0.3", "und-blocks-n32", "und-sgnblocks-n24"):
            for order in ("gv", "bct"):
                item(fn, g, order)
        for g in ("und-blocks-n268", "und-blocks-n379", "und-sgnblocks-n268"):
            item(fn, g, "bct" if fn == "modularity_QOut_und" else "gv")
    for fn in ("modularity_cOut_und", "hpos_Newman", "hneg_Newman", "diversity_coef_sign_POS", "diversity_coef_sign_NEG",
               "participation_coefficient2", "module_degree_zscore2"):
        for g in ("und-sgnblocks-n24", "und-blocks-n32"):
            for order in ("gv", "bct"):
                item(fn, g, order)
    for fn in ("participation_coefficient3", "module_degree_zscore3"):
        for g in ("dir-blocks-n24", "dir-wei-n20-p0.25"):
            for order in ("gv", "bct"):
                item(fn, g, order)
    for g in ("und-sgnblocks-n268", "und-sgnblocks-n379"):
        for fn in ("hpos_Newman", "diversity_coef_sign_POS", "diversity_coef_sign_NEG", "participation_coefficient2",
                   "module_degree_zscore2"):
            item(fn, g, "bct")
    item("hneg_Newman", "und-sgnblocks-n268", "bct")
    item("modularity_cOut_und", "und-blocks-n268", "bct")
    for g in ("dir-wei-n268", "dir-wei-n379"):
        for fn in ("participation_coefficient3", "module_degree_zscore3"):
            item(fn, g, "bct")
    for g in ("und-blocks-n268", "und-blocks-n379"):
        for fn in ("participation_coefficient2", "module_degree_zscore2"):
            item(fn, g, "bct")
    # the Louvain consensus items with gamma = 1 supplied (the fix of DEVIATIONS row 40), GraphVar's copy first
    for fn in ("fix_hpos_Louvain", "fix_hneg_Louvain"):
        for g in ("und-sgnblocks-n24", "und-blocks-n32"):
            item(fn, g, "gv")
    item("fix_hpos_Louvain", "und-sgnblocks-n268", "gv")
    item("fix_hpos_Louvain", "und-blocks-n268", "bct")
    # GraphVar's own Louvain helpers on the signed menu
    for g in ("und-sgnblocks-n24",):
        item("hpos_Louvain", g, "gv")
        item("hneg_Louvain", g, "gv")

    # ---- the four old signed items and their logged copies
    sg_graphs = ["pair-n2", "single-n1", "zero-n5", "oneedge-n6", "allneg-n8", "tiny-n8", "und-wei-n10-p0.3", "und-bin-n20-p0.2",
                 "und-bin-n40-p0.15", "und-blocks-n32", "und-bblocks-n32", "und-ring-n20", "und-full-n8", "und-twocomp-n16",
                 "und-isolated-n12", "und-wide-n20", "und-sgn-n10-p0.6", "und-sgn-n40-p0.3", "und-sgnblocks-n24",
                 "und-blocks-n268", "und-bblocks-n268", "und-wei-n268", "und-sgnblocks-n268", "und-blocks-n379",
                 "und-sgnblocks-n379"]
    for g in sg_graphs:
        for fn in ("modularity_louvain_und_sign", "modularity_finetune_und_sign"):
            doc["sg"].append({"case": f"nm6-sg-{fn}-{g}", "fn": fn, "graph": g, "seed": seed(), "runs": 1})
    for g in ("und-blocks-n32", "und-sgnblocks-n24", "und-sgn-n40-p0.3", "und-blocks-n268", "und-sgnblocks-n268"):
        for fn in ("modularity_louvain_QOut_und_sign", "modularity_finetune_QOut_und_sign"):
            doc["sg"].append({"case": f"nm6-sg-{fn}-{g}", "fn": fn, "graph": g, "seed": seed(), "runs": 100})
    # inputs that may never return: directed graphs, empty, overflow
    for g in ("dir-wei-n20-p0.25", "dir-bin-n15-p0.3", "empty-n0", "hugew-n6"):
        for fn in ("modularity_louvain_und_sign", "modularity_finetune_und_sign"):
            doc["risk"].append({"case": f"nm6-risk-{fn}-{g}", "fn": fn, "graph": g, "seed": seed(), "runs": 1})
    json.dump(doc, open(os.path.join(out, "nm6.json"), "w"))


if __name__ == "__main__":
    main(sys.argv[1])
