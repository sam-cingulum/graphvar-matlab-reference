"""Inputs for the P2-10 battery (the job path in batch; drivers/ref_p210.m).
Synthetic only, seeded, byte-identical on every run and every Python (random words come from splitmix64, not the random module).
Writes into <out>/ (default cases/p210):
  p210_in.json   {"J": job seed, "sets": {name: {"n", "subjects": [{"name", "n", "nwin", "off"}]}}, "items": [...], "refs": {...}}
  p210_in.bin    the subjects' matrices: concatenated big-endian binary64 (raw 64-bit patterns); a subject with nwin = 0 is one n x n
                 matrix, column-major, symmetric, diagonal exactly 1; a dynamic subject (nwin > 0) is nwin such matrices in order
  p210_manifest.txt   counts, for the spec's predictions
Matrix rule: for i < j, v = 0.9 * (2u - 1) + 0.3 where u is the next splitmix64 unit double (row-major over the strict upper triangle,
i outer, j inner), then v is clipped to [-0.95, 0.95]; R(i,j) = R(j,i) = v; R(i,i) = 1. So about 70 percent of the off-diagonal entries are
positive, and a proportional threshold of 0.5 or less keeps positive weights only.
Seeds: subject s of a set uses splitmix64 seed 20261218 * 1000 + set index * 100 + subject index (a set's order is the order below).
The item table is the spec's: id, list (B or W), GraphVar's menu function name, the verbatim menu label (the driver checks it against
getFunctions), arm: G = GraphVar's own function is binding; E = the engine's choice is binding (G is documentation only).
"""
import json, os, struct, sys

M64 = (1 << 64) - 1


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


def matrix(rng, n):
    R = [[0.0] * n for _ in range(n)]
    for i in range(n):
        R[i][i] = 1.0
    for i in range(n):
        for j in range(i + 1, n):
            v = 0.9 * (2.0 * rng.unit() - 1.0) + 0.3
            v = max(-0.95, min(0.95, v))
            R[i][j] = v
            R[j][i] = v
    return R


def colmajor(R):
    n = len(R)
    return [R[i][j] for j in range(n) for i in range(n)]


# (id, list, function, label, arm)
LBL = {
    "C1": "Community structure Newman - affiliation Vector - UND",
    "C2B": "Community structure Louvain - affiliation Vector - UND ",
    "C2W": "Community structure Louvain - affiliation Vector - UND",
    "C3": "Community structure Newman - modularity Output - UND",
    "C4": "Community structure Louvain - modularity Output - UND",
    "C5": "MULTISLICE affiliation Vector GENERALIZED Louvain - MULTISLICE affiliation Vector",
    "C6": "Louvain modularity algorithm (neg weights) - affiliation Vector - UND",
    "C7": "Louvain modularity algorithm (neg weights)- modularity Output - UND",
    "C8": "Fine-tuning modularity algorithm (neg weights) - affiliation Vector - UND",
    "C9": "Fine-tuning modularity algorithm (neg weights)- modularity Output - UND",
    "C10": "Diversity Coefficient Louvain - Negative Output - UND",
    "C11": "Diversity Coefficient Louvain - Positive Output - UND",
    "C12": "Diversity Coefficient Newman - Negative Output - UND",
    "C13": "Diversity Coefficient Newman - Positive Output - UND",
    "C14": "Shannon-entropy based diversity coefficient (POSITIVE connections)- UND",
    "C15": "Shannon-entropy based diversity coefficient (NEGATIVE connections)- UND",
    "C16": "Participation coefficient - UND",
    "C17": "Participation out-neighbor coefficient - DIR",
    "C18": "Within-module degree z-score - UND",
    "C19": "Within-module out-neighbor degree z-score - DIR",
    "I1": "Eigenvector centrality - UND",
    "I2": "Subgraph centrality - UND",
    "I3": "Topological overlap - UND",
    "I4": "Flow coefficient global - DIR",
    "I5": "Flow coefficient local - DIR",
    "I6": "Flow coefficient total paths - DIR",
    "I7": "Efficiency route global - UND/DIR",
    "I8": "Efficiency route pairwise - UND/DIR",
    "I9": "Efficiency route local - UND/DIR",
    "I10": "Mean first passage time - UND/DIR",
}
FN = {
    "C1": "modularity_und", "C2": "modularity_louvain_und", "C3": "modularity_QOut_und", "C4": "modularity_louvain_QOut_und",
    "C5": "genlouvain_multislice", "C6": "modularity_louvain_und_sign", "C7": "modularity_louvain_QOut_und_sign",
    "C8": "modularity_finetune_und_sign", "C9": "modularity_finetune_QOut_und_sign", "C10": "hneg_Louvain", "C11": "hpos_Louvain",
    "C12": "hneg_Newman", "C13": "hpos_Newman", "C14": "diversity_coef_sign_POS", "C15": "diversity_coef_sign_NEG",
    "C16": "participation_coefficient2", "C17": "participation_coefficient3", "C18": "module_degree_zscore2",
    "C19": "module_degree_zscore3", "I1": "eigenvector_centrality_und", "I2": "subgraph_centrality", "I3": "gtom2",
    "I4": "flow_coef_bd_FC", "I5": "flow_coef_bd", "I6": "flow_coef_bd_total", "I7": "route_efficiency2",
    "I8": "route_efficiency_Erout", "I9": "route_efficiency_Eloc", "I10": "mean_first_passage_time2",
}
BIN = ["C1", "C2", "C3", "C4", "C16", "C17", "C18", "C19", "I1", "I2", "I3", "I4", "I5", "I6", "I7", "I8", "I9"]
WEI = ["C1", "C2", "C3", "C4", "C6", "C7", "C8", "C9", "C10", "C11", "C12", "C13", "C14", "C15", "C16", "C17", "C18", "C19",
       "I1", "I7", "I8", "I9"]
DOC_BIN = ["I10"]
DOC_WEI = ["C5", "I10"]
E_ARM = {("B", "C2"), ("W", "C2"), ("W", "C7"), ("W", "C9"), ("W", "C10"), ("W", "C11"),
         ("B", "I7"), ("B", "I8"), ("B", "I9"), ("W", "I7"), ("W", "I8"), ("W", "I9")}


def items():
    out = []
    for lst, ids in (("B", BIN), ("W", WEI)):
        for i in ids:
            lab = LBL["C2" + lst] if i == "C2" else LBL[i]
            out.append({"id": i, "list": lst, "fn": FN[i], "label": lab, "arm": "E" if (lst, i) in E_ARM else "G", "doc": False})
    for lst, ids in (("B", DOC_BIN), ("W", DOC_WEI)):
        for i in ids:
            out.append({"id": i, "list": lst, "fn": FN[i], "label": LBL[i], "arm": "G", "doc": True})
    return out


SETS = [
    ("small", 12, [("sub01", 0), ("sub02", 0)]),
    ("dyn", 12, [("dyn01", 3), ("dyn02", 3)]),
    ("mixed", 12, [("sub03", 0), ("dyn03", 3)]),
    ("big", 268, [("big01", 0)]),
]


def main(out):
    os.makedirs(out, exist_ok=True)
    words = []
    sets = {}
    for si, (name, n, subs) in enumerate(SETS):
        lst = []
        for ji, (sname, nwin) in enumerate(subs):
            rng = SM(20261218 * 1000 + si * 100 + ji)
            off = len(words)
            for _ in range(max(nwin, 1)):
                words.extend(d2w(x) for x in colmajor(matrix(rng, n)))
            lst.append({"name": sname, "n": n, "nwin": nwin, "off": off})
        sets[name] = {"n": n, "subjects": lst}
    q = {"J": 20261218, "sets": sets, "items": items(),
         "refs": {"thresholds": [0.3, 0.5], "nRandom": 2, "randomIter": 3, "randomFunction": "randmio_und", "collide": [0.3, 0.300001]}}
    with open(os.path.join(out, "p210_in.json"), "w") as f:
        json.dump(q, f, indent=1)
    with open(os.path.join(out, "p210_in.bin"), "wb") as f:
        f.write(struct.pack(">%dQ" % len(words), *words))
    it = items()
    with open(os.path.join(out, "p210_manifest.txt"), "w") as f:
        f.write("words %d\n" % len(words))
        f.write("executable pairs %d (binary %d, weighted %d)\n" % (sum(1 for x in it if not x["doc"]),
                sum(1 for x in it if not x["doc"] and x["list"] == "B"), sum(1 for x in it if not x["doc"] and x["list"] == "W")))
        f.write("engine-arm pairs %d\n" % sum(1 for x in it if x["arm"] == "E" and not x["doc"]))
        f.write("documentation-only pairs %d\n" % sum(1 for x in it if x["doc"]))
        for k, v in sets.items():
            f.write("set %s n=%d subjects=%d\n" % (k, v["n"], len(v["subjects"])))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cases/p210")
