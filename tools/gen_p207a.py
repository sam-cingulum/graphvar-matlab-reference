"""Inputs for the P2-07 battery A (drivers/ref_p207a.m). Writes <out>/p207a_<part>.json for the parts
env, eig, expv, small, flow, flo, rout and big. Synthetic only (seeded; the output is byte-identical on every run).

Every JSON file has
  graphs  [{"name", "n", "W"}]  W column-major, 16-hex big-endian binary64 words (empty for n = 0)
and the part's case lists:
  eig     cases [{"case", "graph"}]  eigenvector and subgraph centrality on the symmetric graphs;
          asym  [{"case", "graph"}]  the same two functions on asymmetric graphs (what MATLAB does; refused by the engine)
  expv    arrays [{"name", "x"}]  x = hex words;  lens [L...] length sweep over arrays[0];  sqr [{"name", "x"}]
  small   strg [{"case", "graph"}]; kcor [{"case", "graph", "bd", "k"}]; gtom [{"case", "graph", "steps"}]
  flow    cases [{"case", "graph"}]
  flo     cases [{"case", "graph", "tr", "pairs"}]  tr in none | inv | log;  pairs = [[s, t], ...] (1-based)
  rout    cases [{"case", "graph", "tr"}]  tr in inv | none
  env     graphs b5k5 and w5, for the menu-name probe
  big     nothing (the driver builds its n = 1000 inputs from rng)
"""
import json, os, random, struct, sys

hx = lambda x: struct.pack(">d", x).hex()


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


def build():
    R = random.Random(2707)
    G = {}

    def put(name, n, W):
        assert name not in G and len(W) == n * n, name
        G[name] = (n, W)

    def pbin(p):
        return lambda i, j: 1.0 if R.random() < p else 0.0

    def pwei(p, lo=0.05, hi=1.0):
        return lambda i, j: (lo + (hi - lo) * R.random()) if R.random() < p else 0.0

    # --- symmetric binary: small named ones
    put("u0", 0, [])
    put("b1", 1, [0.0])
    put("b2e", 2, sym(2, lambda i, j: 1.0))
    put("b2n", 2, [0.0] * 4)
    put("b3tri", 3, sym(3, lambda i, j: 1.0))
    put("b3path", 3, sym(3, lambda i, j: 1.0 if (i, j) in ((1, 0), (2, 1)) else 0.0))
    put("b4c4", 4, sym(4, lambda i, j: 1.0 if i - j in (1, 3) else 0.0))
    put("b4star", 4, sym(4, lambda i, j: 1.0 if j == 0 else 0.0))
    put("b5k5", 5, sym(5, lambda i, j: 1.0))
    put("b5e", 5, [0.0] * 25)
    put("b6two", 6, sym(6, lambda i, j: 1.0 if (i < 3) == (j < 3) else 0.0))
    put("b8two", 8, sym(8, lambda i, j: 1.0 if (i < 4) == (j < 4) else 0.0))
    put("b12ring", 12, sym(12, lambda i, j: 1.0 if i - j in (1, 11) else 0.0))
    put("b12star", 12, sym(12, lambda i, j: 1.0 if j == 0 else 0.0))
    # random binary at the regime sizes of P2-04 (n <= 25 dsteqr, 26.. divide and conquer, 48.. blocked dormtr, 201.. blocked dsytrd)
    for n in [5, 7, 8, 10, 13, 16, 20, 25, 26, 30, 47, 48, 50, 64, 100, 130, 200, 201, 257, 268, 379]:
        p = 0.5 if n <= 16 else 0.3 if n <= 64 else 0.15 if n <= 200 else 0.12 if n <= 268 else 0.08
        put(f"b{n}", n, sym(n, pbin(p)))
    put("b30iso", 30, sym(30, pbin(0.05)))
    put("b40iso", 40, sym(40, pbin(0.04)))
    # --- symmetric weighted
    for n in [2, 3, 5, 8, 13, 25, 26, 30, 48, 64, 100, 201, 268, 379]:
        put(f"w{n}", n, sym(n, pwei(0.7)))
    put("wd268", 268, sym(268, pwei(1.0)))
    put("wd379", 379, sym(379, pwei(1.0)))
    put("wt20", 20, sym(20, lambda i, j: R.choice([0.0, 0.25, 0.5, 1.0])))
    put("wh30", 30, sym(30, lambda i, j: 2.0 ** R.uniform(-20, 10) if R.random() < 0.4 else 0.0))
    for n in [5, 20, 64, 100]:
        put(f"s{n}", n, sym(n, lambda i, j: R.uniform(-1, 1) if R.random() < 0.6 else 0.0))
    # --- structured symmetric (ties, degeneracy)
    for n in [5, 10, 100]:
        put(f"k{n}", n, sym(n, lambda i, j: 1.0))
    for n in [8, 268]:
        put(f"st{n}", n, sym(n, lambda i, j: 1.0 if j == 0 else 0.0))
    for n in [64, 379]:
        put(f"rg{n}", n, sym(n, lambda i, j: 1.0 if i - j in (1, n - 1) else 0.0))
    # twin blocks: two identical copies, exact eigenvalue ties across the copies
    def twin(m, mk):
        B = mk(m)
        n = 2 * m
        W = [0.0] * (n * n)
        for j in range(m):
            for i in range(m):
                W[i + j * n] = B[i + j * m]
                W[(i + m) + (j + m) * n] = B[i + j * m]
        return n, W

    n, W = twin(4, lambda m: sym(m, lambda i, j: 1.0 if (i, j) in ((1, 0), (2, 1), (3, 2), (2, 0)) else 0.0))
    put("tw8", n, W)
    n, W = twin(134, lambda m: sym(m, pbin(0.1)))
    put("tw268", n, W)
    n, W = twin(20, lambda m: sym(m, pwei(0.5)))
    put("tww40", n, W)
    put("ov100", 100, sym(100, lambda i, j: 8.0))  # lambda_max = 792: exp overflows
    put("ov5", 5, sym(5, lambda i, j: 150.0))  # lambda_max = 600: no overflow, exp(600)
    # --- directed
    for n in [2, 3, 4, 5, 8, 12, 20, 30, 50, 100, 268, 379]:
        p = 0.4 if n <= 12 else 0.25 if n <= 50 else 0.15 if n <= 100 else 0.1
        while True:
            W = dirg(n, pbin(p))
            if any(W[i + j * n] != W[j + i * n] for i in range(n) for j in range(n)):
                break
        put(f"d{n}", n, W)
    put("dsink6", 6, dirg(6, lambda i, j: 1.0 if i != 5 and R.random() < 0.6 else 0.0))
    put("dsrc6", 6, dirg(6, lambda i, j: 1.0 if j != 0 and R.random() < 0.6 else 0.0))
    put("dcyc3", 3, dirg(3, lambda i, j: 1.0 if (j - i) % 3 == 1 else 0.0))
    put("dcyc5", 5, dirg(5, lambda i, j: 1.0 if (j - i) % 5 == 1 else 0.0))
    for n in [5, 12, 30, 100]:
        put(f"dw{n}", n, dirg(n, pwei(0.4)))
    # --- special values for the route-efficiency and strength probes
    put("neg5", 5, sym(5, lambda i, j: R.uniform(-1, 1)))
    put("tiny5", 5, sym(5, lambda i, j: 1e-310 if (i + j) % 3 == 0 else R.uniform(0.1, 1)))
    return G


SYM = ["b1", "b2e", "b2n", "b3tri", "b3path", "b4c4", "b4star", "b5k5", "b5e", "b6two", "b8two", "b12ring", "b12star"]
SYM += [f"b{n}" for n in [5, 7, 8, 10, 13, 16, 20, 25, 26, 30, 47, 48, 50, 64, 100, 130, 200, 201, 257, 268, 379]]
SYM += ["b30iso", "b40iso"] + [f"w{n}" for n in [2, 3, 5, 8, 13, 25, 26, 30, 48, 64, 100, 201, 268, 379]]
SYM += ["wd268", "wd379", "wt20", "wh30", "s5", "s20", "s64", "s100", "k5", "k10", "k100", "st8", "st268", "rg64", "rg379"]
SYM += ["tw8", "tw268", "tww40", "ov100", "ov5"]
DIRB = [f"d{n}" for n in [2, 3, 4, 5, 8, 12, 20, 30, 50, 100, 268, 379]] + ["dsink6", "dsrc6", "dcyc3", "dcyc5"]
DIRW = [f"dw{n}" for n in [5, 12, 30, 100]]


def dump(out, part, G, names, extra):
    doc = {"graphs": [{"name": k, "n": G[k][0], "W": [hx(x) for x in G[k][1]]} for k in dict.fromkeys(names)]}
    doc.update(extra)
    with open(os.path.join(out, f"p207a_{part}.json"), "w") as f:
        json.dump(doc, f, separators=(",", ":"))


def is_bin(G, k):
    return all(x in (0.0, 1.0) for x in G[k][1])


def main(out):
    os.makedirs(out, exist_ok=True)
    R = random.Random(20271)
    G = build()

    # env: a 4 x 4 weighted symmetric matrix for the menu-name probe (the probe also uses b5k5 as a binary one)
    dump(out, "env", G, ["b5k5", "w5"], {})

    # eig: eigenvector and subgraph centrality on every symmetric graph; asym on directed ones
    names = ["u0"] + SYM
    asym = ["d2", "d3", "d5", "d8", "dcyc3", "dcyc5", "dsink6", "dw5", "dw12", "d30"]
    dump(out, "eig", G, names + asym,
         {"cases": [{"case": f"p207a-eig-{k}", "graph": k} for k in names],
          "asym": [{"case": f"p207a-asym-{k}", "graph": k} for k in asym]})

    # expv: the vector exp primitive and x.^2
    def spans(lo, hi, m):
        return [R.uniform(lo, hi) for _ in range(m)]

    specials = [0.0, -0.0, float("inf"), float("-inf"), float("nan"), 1.0, -1.0, 709.782712893384, 709.7827128933841,
                709.79, 710.0, -745.1332191019411, -745.1332191019412, -745.14, -746.0, 1e-310, -1e-310, 5e-324,
                -5e-324, 1e-300, -1e-300, 2.0 ** -54, -(2.0 ** -54), 2.0 ** -53, 0.5, 0.6931471805599453,
                -0.6931471805599453, 1.3862943611198906, 100.0, -100.0, 700.0, -700.0, 38.0, -38.0, 20.0, 40.0]
    ints = [float(i) for i in range(-60, 61)]
    arrays = [("r3", spans(-745.2, 709.8, 4000)), ("r1", spans(-1, 1, 4000)), ("r2", spans(-40, 40, 4000)),
              ("r4", [R.uniform(-1, 1) * 10.0 ** R.uniform(-20, -3) for _ in range(2000)]),
              ("r5", [R.uniform(0, 600) for _ in range(2000)]), ("sp", specials), ("ints", ints),
              ("big", spans(-30, 30, 100000))]
    sq = [("q1", spans(-3, 3, 4000)), ("q2", [R.uniform(-1, 1) * 2.0 ** R.randint(-540, 510) for _ in range(4000)]),
          ("q3", [R.uniform(-1, 1) * 2.0 ** R.randint(-1074, -500) for _ in range(1000)]),
          ("qs", [0.0, -0.0, float("inf"), float("-inf"), float("nan"), 1e154, 1.4e154, 1.5e154, -1.4e154, 1e-162, 1e-170, 5e-324, 2.0 ** -537, 2.0 ** -538, 2.0 ** 511, 2.0 ** 512])]
    dump(out, "expv", G, [], {"arrays": [{"name": a, "x": [hx(v) for v in x]} for a, x in arrays],
                              "lens": list(range(1, 71)) + [79, 80, 95, 96, 100, 127, 128, 129, 200, 255, 256, 257, 268, 379, 1000],
                              "sqr": [{"name": a, "x": [hx(v) for v in x]} for a, x in sq]})

    # small: strengths_und, kcore_bu / kcore_bd, gtom
    sg_names = ["u0"] + SYM + DIRB + DIRW + ["neg5", "tiny5"]
    kcor = []
    bins = [k for k in SYM + DIRB if is_bin(G, k)]
    for k in bins:
        n = G[k][0]
        if n <= 12:
            ks = list(range(0, n + 2))
        elif n <= 100:
            ks = [0, 1, 2, 3, 5, 8, 15, 30]
        else:
            ks = [0, 1, 3, 10, 20, 40]
        for bd in ([0, 1] if k in SYM or k[0] != "d" else [1]):
            for kk in ks:
                kcor.append({"case": f"p207a-kcore-{'bd' if bd else 'bu'}-{k}-k{kk}", "graph": k, "bd": bd, "k": kk})
        if k[0] == "d" and n in (5, 8, 30):
            for kk in ks[:4]:
                kcor.append({"case": f"p207a-kcore-bu-{k}-k{kk}", "graph": k, "bd": 0, "k": kk})
    kcor.append({"case": "p207a-kcore-bu-w30-k2", "graph": "w30", "bd": 0, "k": 2})
    kcor.append({"case": "p207a-kcore-bd-dw30-k3", "graph": "dw30", "bd": 1, "k": 3})
    gt_names = ["u0", "b1", "b2e", "b2n", "b3tri", "b3path", "b4c4", "b4star", "b5k5", "b5e", "b6two", "b8two", "b12ring", "b12star"]
    gt_names += [f"b{n}" for n in [5, 7, 8, 10, 13, 16, 20, 25, 26, 30, 47, 48, 50, 64, 100, 130, 200, 268, 379]]
    gt_names += ["b30iso", "b40iso", "tw8", "tw268", "k10", "st8", "rg64", "d5", "d8", "d30", "d100", "dsink6", "dcyc5"]
    gtom = [{"case": f"p207a-gtom-{k}-s5", "graph": k, "steps": 5} for k in gt_names]
    for k in ["b8two", "b13", "b50", "d8", "b4c4", "b12ring"]:
        for s in [0, 1, 2, 3, 4, 6, 9, 20]:
            gtom.append({"case": f"p207a-gtom-{k}-s{s}", "graph": k, "steps": s})
    small_graphs = list(dict.fromkeys(["u0"] + sg_names + bins + ["w30", "dw30"] + gt_names))
    dump(out, "small", G, small_graphs,
         {"strg": [{"case": f"p207a-strg-{k}", "graph": k} for k in sg_names], "kcor": kcor, "gtom": gtom})

    # flow: flow_coef_bd on binary graphs
    fl = [k for k in ["u0"] + SYM + DIRB if is_bin(G, k) and k != "ov100" and k != "ov5"]
    dump(out, "flow", G, fl, {"cases": [{"case": f"p207a-flow-{k}", "graph": k} for k in fl]})

    # flo: distance_wei_floyd and retrieve_shortest_path
    flo = []
    fl_graphs = ["u0", "b1", "b2e", "b2n", "b3tri", "b3path", "b4star", "b5e", "b5k5", "b6two", "w3", "w5", "w8", "wt20", "wh30",
                 "dsink6", "dsrc6", "dcyc3", "dcyc5", "d5", "d8", "dw5", "dw12", "b30iso", "w30", "d30", "b64", "w64", "dw100",
                 "w268", "d268", "w379", "b379"]
    for k in fl_graphs:
        n = G[k][0]
        if n <= 8:
            pairs = [[s, t] for s in range(1, n + 1) for t in range(1, n + 1)] + [[0, 1], [1, n + 1], [n + 1, 1]]
        else:
            pairs = [[R.randint(1, n), R.randint(1, n)] for _ in range(30)] + [[1, 1], [n, n], [1, n], [n, 1]]
        trs = ["inv", "none", "log"] if n <= 100 else (["inv"] if n == 379 else ["inv", "none"])
        if k in ("wh30",):
            trs = ["inv", "none", "log"]
        for tr in trs:
            # 'log' on weights above 1 gives negative lengths and about 1e8 hops: no path retrieval there (GBs of memory)
            pp = [] if (k == "wh30" and tr == "log") else (pairs if n < 300 else pairs[:12])
            flo.append({"case": f"p207a-flo-{k}-{tr}", "graph": k, "tr": tr, "pairs": pp})
    flo.append({"case": "p207a-flo-w8-bad", "graph": "w8", "tr": "bad", "pairs": []})
    dump(out, "flo", G, fl_graphs, {"cases": flo})

    # rout: rout_efficiency (GraphVar's three route-efficiency items call it with 'inv')
    ro_graphs = ["u0", "b1", "b2e", "b2n", "b3tri", "b3path", "b4star", "b5e", "b5k5", "b6two", "b8two", "w5", "w8", "wt20", "wh30",
                 "dsink6", "dcyc5", "d5", "d8", "dw5", "dw12", "b30iso", "w30", "d30", "s5", "neg5", "tiny5", "b64", "w64", "dw100",
                 "b100", "w100", "b268", "w268", "wd268", "b379", "w379", "wd379"]
    ro = [{"case": f"p207a-rout-{k}-inv", "graph": k, "tr": "inv"} for k in ro_graphs]
    ro += [{"case": f"p207a-rout-{k}-none", "graph": k, "tr": "none"} for k in ["b1", "b2e", "b5k5", "w5", "w8", "dw5", "d8", "w30", "b64"]]
    dump(out, "rout", G, ro_graphs, {"cases": ro})

    dump(out, "big", G, [], {})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cases/p207a")
