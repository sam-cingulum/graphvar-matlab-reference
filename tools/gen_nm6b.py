"""Inputs for battery nm6b (P2-06 follow-up; drivers/ref_nm6_sg.m with a case selector, drivers/ref_nm6b_x.m). Writes <out>/nm6b.json.
Synthetic only (seeded). Needs nothing outside this repository: the graphs and the eight risk cases are the ones of nm6 (the
same seeds), taken from tools/gen_nm6.py, which this script runs into a scratch folder under <out> and then removes.

  graphs   [{"name", "dir", "sign", "n", "W"}]: only the graphs the cases below name (W column-major, 16-hex words).
  risk     [{"case", "fn", "graph", "seed", "runs"}]: the eight inputs that did not finish in nm6 (the first never returned in
           20 minutes, the other seven never began). Each one runs alone in its own workflow step: ref_nm6_sg(..., 'risk', K).
  lab      labels that are NaN, Inf or -Inf: agreement, partition_distance (BCT 2019 and GraphVar's copy), and the three
           participation functions with a NaN in Ci. Label lists are 16-hex binary64 words (so NaN and Inf survive JSON).
  len      a Ci of the wrong length (empty, 1, n-1, n+1, 2n) or with a label that is not a positive integer (0, -1, 1.5), for the
           three participation functions, BCT 2019 first and GraphVar's copy first. Also hex words.
  ag1p     agreement of a 1 x p matrix (one node, p columns) with p around the 1000-column block size of BCT's agreement.
  asym     BCT 2019 modularity_und on an asymmetric W.
"""
import importlib.util
import json
import os
import random
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
hx = lambda x: struct.pack(">d", float(x)).hex()
lh = lambda xs: [hx(x) for x in xs]
NAN, INF, NINF = float("nan"), float("inf"), float("-inf")
RISK = [("modularity_louvain_und_sign", "dir-wei-n20-p0.25"), ("modularity_finetune_und_sign", "dir-wei-n20-p0.25"),
        ("modularity_louvain_und_sign", "dir-bin-n15-p0.3"), ("modularity_finetune_und_sign", "dir-bin-n15-p0.3"),
        ("modularity_louvain_und_sign", "empty-n0"), ("modularity_finetune_und_sign", "empty-n0"),
        ("modularity_louvain_und_sign", "hugew-n6"), ("modularity_finetune_und_sign", "hugew-n6")]
PC_FNS = ("participation_coef", "module_degree_zscore", "diversity_coef_sign")


def load_nm6(out):
    spec = importlib.util.spec_from_file_location("gen_nm6", os.path.join(HERE, "gen_nm6.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    scratch = os.path.join(out, "_nm6_src")
    mod.main(scratch)
    with open(os.path.join(scratch, "nm6.json")) as f:
        doc = json.load(f)
    shutil.rmtree(scratch)
    return doc


def main(out):
    os.makedirs(out, exist_ok=True)
    src = load_nm6(out)
    graphs = {g["name"]: g for g in src["graphs"]}
    # the eight risk cases are exactly nm6's (same case ids, same seeds)
    risk = src["risk"]
    assert [(c["fn"], c["graph"]) for c in risk] == RISK, "nm6's risk list changed"
    R = random.Random(6607)
    seed = lambda: R.randrange(1, 2**32)

    n10 = "und-wei-n10-p0.3"
    need = {c["graph"] for c in risk} | {n10, "dir-wei-n20-p0.25", "dir-bin-n15-p0.3", "dir-blocks-n24", "dir-wei-n268"}
    bal = lambda n, m: [i % m + 1 for i in range(n)]

    doc = {"risk": risk, "lab": [], "len": [], "ag1p": [], "asym": []}

    def with_at(xs, i, v):
        ys = list(xs)
        ys[i] = v
        return ys

    # ---- labels that are NaN, Inf, -Inf (agreement: n x p matrix, column-major; or a p x 1 cell of n x 1 columns)
    def lab_ag(name, n, p, labels, kind="mat"):
        doc["lab"].append({"case": f"nm6b-lab-ag-{name}", "fn": "agreement", "n": n, "p": p, "labels": lh(labels), "kind": kind})

    base = [1, 1, 2, 2, 1, 2, 2, 1]
    lab_ag("nan-one", 4, 2, with_at(base, 3, NAN))
    lab_ag("inf-one", 4, 2, with_at(base, 3, INF))
    lab_ag("neginf-one", 4, 2, with_at(base, 3, NINF))
    lab_ag("nan-all", 4, 1, [NAN] * 4)
    lab_ag("nan-cell", 4, 2, with_at(base, 3, NAN), "cell")
    lab_ag("inf-cell", 4, 2, with_at(base, 3, INF), "cell")
    px = [1, 1, 2, 2, 3, 3]
    py = [1, 2, 1, 2, 1, 2]
    for name, a, b in [("nan-y", px, with_at(py, 2, NAN)), ("nan-x", with_at(px, 2, NAN), py),
                       ("inf-y", px, with_at(py, 2, INF)), ("inf-x", with_at(px, 2, INF), py),
                       ("neginf-y", px, with_at(py, 2, NINF)), ("nan-both", [NAN] * 6, [NAN] * 6)]:
        doc["lab"].append({"case": f"nm6b-lab-pd-{name}", "fn": "partition_distance", "x": lh(a), "y": lh(b), "shape": [6, 1]})
    # a NaN in Ci for the participation family (an Inf there would make `1:max(Ci)` endless: not run, see the spec)
    for fn in PC_FNS:
        doc["lab"].append({"case": f"nm6b-lab-pc-{fn}-nan", "fn": fn, "graph": n10, "ci": lh(with_at(bal(10, 3), 4, NAN))})
        doc["lab"].append({"case": f"nm6b-lab-pc-{fn}-nanall", "fn": fn, "graph": n10, "ci": lh([NAN] * 10)})

    # ---- wrong length, and labels that are not positive integers
    full = bal(10, 3)
    for fn in PC_FNS:
        for name, ci in [("len9", full[:9]), ("len11", full + [2]), ("len1", [1]), ("len0", []), ("len20", full + full),
                         ("zero", with_at(full, 0, 0)), ("neg", with_at(full, 0, -1)), ("frac", with_at(full, 0, 1.5))]:
            doc["len"].append({"case": f"nm6b-len-{fn}-{name}", "fn": fn, "graph": n10, "ci": lh(ci)})

    # ---- agreement of a 1 x p matrix around BCT's block size of 1000 columns
    for p, m in [(3, 1), (3, 3), (999, 4), (1000, 1), (1000, 4), (1001, 1), (1001, 4), (1500, 4), (2001, 4)]:
        doc["ag1p"].append({"case": f"nm6b-ag1p-p{p}-m{m}", "p": p, "labels": [R.randrange(1, m + 1) for _ in range(p)]})

    # ---- Newman's modularity_und on an asymmetric W: what MATLAB does (DEVIATIONS 43 claims it runs on the general eig route)
    for g in ("dir-bin-n15-p0.3", "dir-wei-n20-p0.25", "dir-blocks-n24", "dir-wei-n268"):
        doc["asym"].append({"case": f"nm6b-asym-modularity_und-{g}", "fn": "modularity_und", "graph": g, "seed": seed()})

    doc["graphs"] = [graphs[name] for name in sorted(need)]
    with open(os.path.join(out, "nm6b.json"), "w") as f:
        json.dump(doc, f)


if __name__ == "__main__":
    main(sys.argv[1])
