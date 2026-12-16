"""Inputs for battery nm6c (P2-06 last open claims; drivers/ref_nm6c.m). Writes <out>/nm6c.json.
Synthetic only (seeded). Needs nothing outside this repository: the graphs are the ones of nm6 (the same names, the same words),
taken from tools/gen_nm6.py, which this script runs into a scratch folder under <out> and then removes.

  graphs  [{"name", "dir", "sign", "n", "W"}]: only the graphs the cases below name (W column-major, 16-hex words).
  big     the 1000-run GraphVar consensus helpers at n = 379, one workflow step per case (ref_nm6c(..., 'big', K)):
            [{"case", "fn", "graph", "seed", "order"}]
            fn "modularity_cOut_und":            [C, agree] = modularity_cOut_und(W): 1000 x modularity_und, agreement, consensus_und.
            fn "fix_modularity_louvain_cOut_und": [C, agree] = modularity_louvain_cOut_und(W, 1): 1000 x community_louvain with
                                                  gamma = 1 supplied (the helper's own two-argument form; DEVIATIONS 40 is the fix).
            order "bct": BCT 2019 first on the path; "gv": GraphVar's ext/BCT first (its community_louvain, default negative_asym).
          Cases 1 and 2 are the two measurements the lead asked for. Case 3 (the same Louvain helper on the signed 379-node graph
          with GraphVar's copy first, so negative_asym runs) is an addition: it closes the claim that the engine's signed
          objective is exact in the 1000-run consensus at 379 (nm6 measured it at 268), for the cost of one more step.
  inf     an Inf label in Ci for participation_coef, module_degree_zscore and diversity_coef_sign (BCT 2019 first), one workflow step
          each with a 10-minute timeout and a begin record first (ref_nm6c(..., 'inf', K)). A begin record without a result means the
          call did not return in 10 minutes, which is the measurement. Label lists are 16-hex binary64 words.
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
INF = float("inf")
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
    R = random.Random(6609)
    seed = lambda: R.randrange(1, 2**32)

    n10 = "und-wei-n10-p0.3"
    big = [("modularity_cOut_und", "und-blocks-n379", "bct"),
           ("fix_modularity_louvain_cOut_und", "und-blocks-n379", "bct"),
           ("fix_modularity_louvain_cOut_und", "und-sgnblocks-n379", "gv")]
    doc = {"big": [], "inf": []}
    for fn, g, order in big:
        doc["big"].append({"case": f"nm6c-big-{fn}-{g}-{order}", "fn": fn, "graph": g, "seed": seed(), "order": order})

    # an Inf label (position 5 of 10 nodes, three labels 1..3 otherwise: nm6b's NaN case with Inf in its place)
    ci = [i % 3 + 1 for i in range(10)]
    ci[4] = INF
    for fn in PC_FNS:
        doc["inf"].append({"case": f"nm6c-inf-{fn}", "fn": fn, "graph": n10, "ci": lh(ci)})

    need = {c["graph"] for c in doc["big"]} | {c["graph"] for c in doc["inf"]}
    doc["graphs"] = [graphs[name] for name in sorted(need)]
    with open(os.path.join(out, "nm6c.json"), "w") as f:
        json.dump(doc, f)


if __name__ == "__main__":
    main(sys.argv[1])
