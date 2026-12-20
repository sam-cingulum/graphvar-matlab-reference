"""Kit for the second negative-zero battery (drivers/ref_negzero2.m, workflow ref-negzero2.yml; spec graphvar-spec/P1-01-negzero.md v1.0 and
the brief of 20 Dec 2026). The question: for every item of GraphVar 2.03a's menu that the G3 job path runs, does a negative zero in the
thresholded matrix the item receives change any word the item stores, and which words.
Synthetic only, seeded, byte-identical on every run and every Python (random words come from SplitMix64 and dyadic values, no libm).
This file builds inputs and the job table only. It computes no measure, no threshold and no randomiser.

The kit is a G3 kit (schema g3-jobs-1, P2-11 section 3: jobs.json, sets/<set>.json, MANIFEST.txt): drivers/ref_negzero2.m runs it through the
G3 job driver (drivers/g3/g3_job.m), so every item resolves exactly as in G3 (arm G: GraphVar's own function; arm E: the engine's rule of
P2-11 section 1.4; the seeding wrappers of P2-10 section 4). The menu rows come from firstblind/g3/menu_arm_table.tsv through make_input.Menu.

PAIRS. Every measurement is a pair of jobs with the same item(s), the same J (so the same seeds), the same number of subjects and the same
thresholds: the Z job runs subjects that hold -0 words, the E job runs their controls, which are the same matrices with every -0 replaced by
the word +0. Where an item's stored words differ between the two, the difference is the effect of the zero's sign; the model
(graphvar-spec/models/negzero2_model.py) predicts which items differ and what the words are.

SETS (all synthetic; weights k/64 with k in 1..63, so every sum of a few of them is exact):
  S<n>   symmetric, non-negative weights, n = 10, 5, 3, 4, 6, 7 (a chain 1-2-...-n plus random chords), zero words of the non-edges -0 or +0
  A<n>   asymmetric (a directed ring plus random chords), non-negative
  G10    symmetric, signed weights (35 percent negative); GA10 asymmetric, signed
  S268, S379, A268   large sparse sets (about 10 chords per node), sym / asym, with p-value matrices for S268 and S379
  DYN10  dynamic (two windows)
  Each set holds NZ Z subjects (s01...) and then their NZ controls. The Z subjects' zero-word patterns (variant 1 to 4):
    1  mixed: a non-edge pair is (-0,-0) 35 percent of the time, (-0 above, +0 below) 15 percent, (+0 above, -0 below) 10 percent, (+0,+0) else
    2  one node (n // 2) holds only -0 (its chain edges are replaced by -0 too: a node of D in the first battery), the rest mixed
    3  every zero word off the diagonal is -0
    4  every non-edge pair is (-0 above the diagonal, +0 below)
  (asymmetric sets: variant 1 each non-edge entry -0 with probability one half; 2 one node's whole out-row is -0; 3 every non-edge entry is -0;
   4 one node's whole in-column is -0.) The diagonal carries -0 and +0 (the job zeroes it, P1-01-negzero R2; it is there to be zeroed).
Jobs: one CalcVars call each (GraphVar's own job, via g3_job). Threshold type 2 (absolute), value -2, weight rule 0: the whole matrix is
kept, no -0 is cut and no weight is changed (P1-01-negzero R3 and R5). Threshold type 1 and 3 appear on the large sets (construction at n = 268
and 379). Parts: see PARTS.
"""
import hashlib
import json
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "firstblind", "g3"))
sys.dont_write_bytecode = True
import make_input as G3  # noqa: E402  (the menu table, its pinned hash, the F2 ids and the drawing items)

M64 = (1 << 64) - 1
SEED = 20261221
NEG0 = -0.0
SCHEMA = "g3-jobs-1"
ANSWERS = {"neg_weights": "Continue", "zero_mean": "Cancel", "dynamic_prompt": "Cancel"}   # P2-10 section 6, fixed


# ------------------------------------------------------------------------------------------------ streams
class SM:
    def __init__(self, *label):
        key = json.dumps([SEED] + list(label), separators=(",", ":")).encode()
        self.s = int.from_bytes(hashlib.sha256(key).digest()[:8], "big")

    def u64(self):
        self.s = (self.s + 0x9E3779B97F4A7C15) & M64
        z = self.s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
        return z ^ (z >> 31)

    def unit(self):
        return (self.u64() >> 11) / float(1 << 53)

    def below(self, k):
        return int(self.unit() * k)


def hx(x):
    return struct.pack(">d", x).hex()


def is_neg0(x):
    return x == 0 and math.copysign(1.0, x) < 0


def posz(M):
    return [[0.0 if is_neg0(x) else x for x in row] for row in M]


def colmajor(M):
    n = len(M)
    return [M[i][j] for j in range(n) for i in range(n)]


def weight(s):
    return (1 + s.below(63)) / 64.0


# ------------------------------------------------------------------------------------------------ matrices
def diag_pattern(M, variant):
    n = len(M)
    for i in range(n):
        if variant == 1:
            M[i][i] = NEG0 if i % 2 == 0 else 0.0
        elif variant == 2:
            M[i][i] = NEG0
        elif variant == 3:
            M[i][i] = 0.0
        else:
            M[i][i] = NEG0 if i % 3 == 0 else 0.0


def make_sym(name, n, variant, signed, density):
    s = SM("sym", name, n, variant)
    M = [[0.0] * n for _ in range(n)]
    edge = [[False] * n for _ in range(n)]
    k0 = n // 2
    for i in range(n - 1):
        edge[i][i + 1] = True
    for i in range(n):
        for j in range(i + 2, n):
            if s.unit() < density:
                edge[i][j] = True
    if all(edge[i][j] for i in range(n) for j in range(i + 1, n)):
        edge[0][n - 1] = False             # a complete graph has no zero word to hold a sign: drop the chord (0, n - 1)
    if variant == 2:                       # the node k0 keeps no edge: its chain edges and chords become -0 pairs
        for i in range(n):
            for j in range(i + 1, n):
                if i == k0 or j == k0:
                    edge[i][j] = False
    for i in range(n):
        for j in range(i + 1, n):
            if edge[i][j]:
                w = weight(s)
                if signed and s.unit() < 0.35:
                    w = -w
                M[i][j] = w
                M[j][i] = w
    for i in range(n):
        for j in range(i + 1, n):
            if edge[i][j]:
                continue
            r = s.unit()
            if variant == 1:
                a, b = (NEG0, NEG0) if r < 0.35 else (NEG0, 0.0) if r < 0.50 else (0.0, NEG0) if r < 0.60 else (0.0, 0.0)
            elif variant == 2:
                if i == k0 or j == k0:
                    a, b = NEG0, NEG0
                else:
                    a, b = (NEG0, 0.0) if r < 0.20 else (0.0, NEG0) if r < 0.30 else (0.0, 0.0)
            elif variant == 3:
                a, b = NEG0, NEG0
            else:
                a, b = NEG0, 0.0
            M[i][j] = a
            M[j][i] = b
    if not any(is_neg0(M[i][j]) for i in range(n) for j in range(n) if i != j):
        i, j = next((i, j) for i in range(n) for j in range(i + 1, n) if not edge[i][j])   # a tiny set: keep one -0 pair
        M[i][j] = NEG0
        M[j][i] = NEG0
    diag_pattern(M, variant)
    return M


def make_asym(name, n, variant, signed, density):
    s = SM("asym", name, n, variant)
    M = [[0.0] * n for _ in range(n)]
    edge = [[False] * n for _ in range(n)]
    k0 = n // 2
    for i in range(n):
        edge[i][(i + 1) % n] = True        # the directed ring
    for i in range(n):
        for j in range(n):
            if i != j and s.unit() < density:
                edge[i][j] = True
    if all(edge[i][j] for i in range(n) for j in range(n) if i != j):
        edge[0][n - 1] = False             # a complete digraph has no zero word to hold a sign: drop the edge (0, n - 1)
    if variant == 2:
        for j in range(n):
            edge[k0][j] = False            # node k0 has no out-edge: its whole row is -0
    if variant == 4:
        for i in range(n):
            edge[i][k0] = False            # no in-edge: its whole column is -0 (the ring still leaves k0)
        edge[k0][(k0 + 1) % n] = True
    for i in range(n):
        for j in range(n):
            if i != j and edge[i][j]:
                w = weight(s)
                if signed and s.unit() < 0.35:
                    w = -w
                M[i][j] = w
    for i in range(n):
        for j in range(n):
            if i == j or edge[i][j]:
                continue
            r = s.unit()
            if variant == 1:
                M[i][j] = NEG0 if r < 0.5 else 0.0
            elif variant == 2:
                M[i][j] = NEG0 if (i == k0 or r < 0.3) else 0.0
            elif variant == 3:
                M[i][j] = NEG0
            else:
                M[i][j] = NEG0 if (j == k0 or r < 0.2) else 0.0
    if not any(is_neg0(M[i][j]) for i in range(n) for j in range(n) if i != j):
        i, j = next((i, j) for i in range(n) for j in range(n) if i != j and not edge[i][j])   # a tiny set: keep one -0 entry
        M[i][j] = NEG0
    diag_pattern(M, variant)
    return M


def make_p(name, Z, variant):
    """p-value matrix on the grid k/64 (exact): the entries at -0 positions of Z are exactly 0.5 (kept by alpha = 0.5), 0.25 or 0.75"""
    n = len(Z)
    s = SM("p", name, n, variant)
    P = [[(1 + s.below(62)) / 64.0 for _ in range(n)] for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i != j and is_neg0(Z[i][j]):
                P[i][j] = (0.5, 0.25, 0.75, 0.5)[s.below(4)]
    return P


class SetData:
    def __init__(self, name, n, kind, nwin=1, pvalues=False):
        self.name, self.n, self.kind, self.nwin, self.pvalues = name, n, kind, nwin, pvalues
        self.R = []          # per subject: list of windows (each an n x n list of lists)
        self.P = []          # per subject: n x n or None
        self.nz = 0

    def signed(self):
        return any(x < 0 for subj in self.R for W in subj for row in W for x in row)


def build_set(name, n, kind, nz, signed=False, density=None, pvalues=False, nwin=1):
    """nz Z subjects (variants 1..nz, cycling 1..4), then their controls"""
    d = SetData(name, n, "dynamic" if nwin > 1 else "static", nwin, pvalues)
    d.nz = nz
    if density is None:
        density = 0.3 if n <= 12 else 10.0 / n
    maker = make_sym if kind == "sym" else make_asym
    z = []
    for k in range(nz):
        variant = k % 4 + 1
        wins = []
        for w in range(nwin):
            wins.append(maker("%s.w%d" % (name, w), n, variant, signed, density))
        z.append((variant, wins))
    for variant, wins in z:
        d.R.append(wins)
        d.P.append(make_p(name, wins[0], variant) if pvalues else None)
    for variant, wins in z:
        d.R.append([posz(W) for W in wins])
        d.P.append(make_p(name, wins[0], variant) if pvalues else None)   # the same p-values as the Z subject
    return d


def mat_json(M):
    n = len(M)
    return {"size": [n, n], "hex": [hx(x) for x in colmajor(M)]}


def set_words(d):
    subjects = {}
    for k in range(len(d.R)):
        subjects["s%02d" % (k + 1)] = {"R": [mat_json(W) for W in d.R[k]], "P": mat_json(d.P[k]) if d.P[k] is not None else None}
    return {"name": d.name, "n": d.n, "nwin": d.nwin, "order": ["s%02d" % (k + 1) for k in range(len(d.R))], "subjects": subjects}


def set_entry(d):
    return {"name": d.name, "n": d.n, "nsub": len(d.R), "nwin": d.nwin, "kind": d.kind, "field": "R", "pvalues": d.pvalues,
            "signed": d.signed(), "mean_shift": None, "words_file": "sets/%s.json" % d.name,
            "subjects": [{"name": "s%02d" % (k + 1), "file": "%s_s%02d.mat" % (d.name, k + 1)} for k in range(len(d.R))]}


# ------------------------------------------------------------------------------------------------ the item classes
def tag(row):
    lab = row["label"]
    u, d = "UND" in lab, "DIR" in lab
    if u and d:
        return "UD"
    return "D" if d else "U"


HEAVY_C = {"C2", "C4", "C6", "C7", "C8", "C9", "C10", "C11", "C12", "C13"}      # many Louvain runs per evaluation
EIG_IDS = {"I1", "I2", "C1", "C3"}                                              # eig of a symmetric matrix (P2-04) in the item
PT_IDS = {"M76", "M77", "M120", "SWP"}                                          # path transitivity, search information, small-world propensity
MM_IDS_B = ("M13", "M14", "M15", "M16", "M17", "M18", "M27", "M28", "M29", "M30", "M31", "I3", "M76")   # matrix products of small matrices
MM_IDS_W = ("M65", "M66", "M67", "M68", "M69", "M70", "M71", "M72", "M73", "M74", "M77")
LIGHT_BIG268 = {"B": ("M01", "M13", "M17", "M11", "M06", "M05"), "W": ("M34", "M65", "M69", "M49", "M38", "M40", "M42")}
MORE_BIG268 = {"B": ("I7", "I8", "I9"), "W": ("I7", "I8", "I9")}
HEAVY_BIG268 = {"B": ("M76", "M120", "I1", "C1"), "W": ("M77", "I1")}
DIR_BIG268 = {"B": ("M15", "M16", "M18"), "W": ("M35", "M66", "M70")}
LIGHT_BIG379 = {"B": ("M01", "M13", "M17"), "W": ("M34", "M69", "M38")}
HEAVY_BIG379 = {"B": ("M76", "I1"), "W": ("M77",)}


class Kit:
    def __init__(self):
        self.menu = G3.Menu()
        self.rows = [r for r in self.menu.rows if r["cls"] in ("executable", "swp")]
        self.sets = {}
        self.jobs = []
        self.parts = {}                       # part name -> (family, timeout_s, [job ids])
        self.n_item_sets = 0

    def key(self, r):
        return self.menu.key(r)

    def refs(self, rows, lst):
        return [self.menu.ref(r) for r in rows if r["list"] == lst]

    def add(self, part, family, setname, items, thr="-2", ttype=2, rule=0, do_random=False, n_random=0, random_fn=None, it=0,
            rft=(0, 0), dynamic=None, label=""):
        """items: menu rows. Two jobs (Z and E) are added; both have the same J, so the same seeds"""
        d = self.sets[setname]
        self.n_item_sets += 1
        J = 400000000 + 7919 * self.n_item_sets
        names = sorted("%s%d" % (r["list"], r["pos"]) for r in items)
        base = "NZ2-%s-%s" % (setname, label or "-".join(names))
        for variant, subj in (("Z", list(range(1, d.nz + 1))), ("E", list(range(d.nz + 1, 2 * d.nz + 1)))):
            jid = "%s-%s" % (base, variant)
            job = {"id": jid, "family": family, "part": part, "mode": "matlab", "set": setname, "subjects": subj,
                   "thresholds": [thr], "threshold_type": ttype, "mask": None,
                   "items": {"binary": self.refs(items, "B"), "weighted": self.refs(items, "W")},
                   "weight_rule": rule, "do_random": bool(do_random), "n_random": n_random, "random_fn": random_fn,
                   "random_iterations": it, "random_for_type": list(rft), "smallworldness": False, "normalise": False,
                   "dynamic": dynamic, "J": J, "answers": ANSWERS, "exclusions": [], "timeout_s": 600}
            self.jobs.append(job)
            self.parts.setdefault(part, [family, 0, []])[2].append(jid)

    def by_id(self, lst, key):
        hits = [r for r in self.rows if r["list"] == lst and self.key(r) == key]
        if len(hits) != 1:
            raise SystemExit("gen_negzero2: no executable pair %s:%s" % (lst, key))
        return hits[0]


def group_of(r):
    k = r["id"] if r["cls"] == "executable" else "SWP"
    if k in PT_IDS:
        return "pt"
    if k in EIG_IDS:
        return "eig"
    if k in HEAVY_C:
        return "cl"
    return "std"


def build():
    K = Kit()
    # ---- sets
    K.sets["S10"] = build_set("S10", 10, "sym", 4)
    K.sets["A10"] = build_set("A10", 10, "asym", 4)
    K.sets["G10"] = build_set("G10", 10, "sym", 4, signed=True)
    K.sets["GA10"] = build_set("GA10", 10, "asym", 4, signed=True)
    for n in (3, 4, 5, 6, 7):
        K.sets["S%d" % n] = build_set("S%d" % n, n, "sym", 4, density=0.4)
        K.sets["A%d" % n] = build_set("A%d" % n, n, "asym", 4, density=0.4)
    K.sets["DYN10"] = build_set("DYN10", 10, "sym", 2, nwin=2)
    K.sets["S268"] = build_set("S268", 268, "sym", 2, pvalues=True)
    K.sets["A268"] = build_set("A268", 268, "asym", 2)
    K.sets["S379"] = build_set("S379", 379, "sym", 2, pvalues=True)

    R = K.rows
    und = [r for r in R if tag(r) in ("U", "UD")]
    dr = [r for r in R if tag(r) in ("D", "UD")]
    signed_w = [r for r in R if r["list"] == "W" and r["id"] in G3.F2_IDS]

    def sel(rows, grp):
        return [r for r in rows if group_of(r) == grp]

    # ---- n = 10, every item, one job pair per item
    def per_item(part, family, setname, rows, **kw):
        for r in rows:
            K.add(part, family, setname, [r], **kw)

    per_item("b10", "N10", "S10", [r for r in sel(und, "std") if r["list"] == "B"])
    per_item("b10", "N10", "A10", [r for r in sel(dr, "std") if r["list"] == "B"])
    per_item("w10", "N10", "S10", [r for r in sel(und, "std") if r["list"] == "W"])
    per_item("w10", "N10", "A10", [r for r in sel(dr, "std") if r["list"] == "W"])
    per_item("g10", "N10", "G10", [r for r in sel(signed_w, "std") if tag(r) in ("U", "UD")])
    per_item("g10", "N10", "GA10", [r for r in sel(signed_w, "std") if tag(r) in ("D", "UD")])
    per_item("e10", "N10", "S10", sel(und, "eig"))
    per_item("e10", "N10", "A10", sel(dr, "eig"))
    per_item("e10", "N10", "G10", [r for r in sel(signed_w, "eig") if tag(r) in ("U", "UD")])
    per_item("l10", "N10", "S10", sel(und, "cl"))
    per_item("l10", "N10", "A10", sel(dr, "cl"))
    per_item("l10", "N10", "G10", [r for r in sel(signed_w, "cl") if tag(r) in ("U", "UD")])
    per_item("p10", "N10", "S10", sel(und, "pt"))
    per_item("p10", "N10", "A10", sel(dr, "pt"))
    # ---- n = 5, every item (the size where P2-00's start value changes); S5 and A5
    per_item("n5", "N5", "S5", und)
    per_item("n5", "N5", "A5", dr)
    # ---- the matrix-product items at n = 3, 4, 6, 7
    mm = [K.by_id("B", k) for k in MM_IDS_B] + [K.by_id("W", k) for k in MM_IDS_W]
    for n in (3, 4, 6, 7):
        per_item("mm", "NMM", "S%d" % n, [r for r in mm if tag(r) in ("U", "UD")])
        per_item("mm", "NMM", "A%d" % n, [r for r in mm if tag(r) in ("D", "UD")])
    # ---- random networks (the nine randomisers of the menu) with cheap items, and a dynamic subject
    cheap_b = [K.by_id("B", k) for k in ("M01", "M13", "M11", "M17", "M06", "I7")]
    cheap_w = [K.by_id("W", k) for k in ("M34", "M69", "M49", "M73", "I7", "M38")]
    for fn, setname, rft in (("randmio_und", "S10", (1, 1)), ("randmio_und_connected", "S10", (1, 1)), ("randmio_dir", "A10", (1, 1)),
                             ("randmio_dir_connected", "A10", (1, 1)), ("randmio_und_signed", "G10", (0, 1)),
                             ("randmio_dir_signed", "GA10", (0, 1)), ("null_model_und_sign", "G10", (0, 1)),
                             ("null_model_dir_sign", "GA10", (0, 1)), ("randomizer_bin_und", "S10", (1, 0))):
        rows = cheap_b + cheap_w
        if setname in ("G10", "GA10"):
            rows = [r for r in rows if r["list"] == "W" and r["id"] in G3.F2_IDS]
        if fn == "randomizer_bin_und":
            rows = cheap_b
        K.add("net", "NNET", setname, rows, do_random=True, n_random=2, random_fn=fn, it=3, rft=rft, label="rnd-" + fn)
    K.add("net", "NDYN", "DYN10", [K.by_id("B", "M01"), K.by_id("B", "M11"), K.by_id("B", "I7"), K.by_id("W", "M34"), K.by_id("W", "M49"),
                                   K.by_id("W", "I7"), K.by_id("W", "M40")], dynamic="Summary: Variance over time", label="dyn")
    # ---- n = 268 and 379
    deg_b, deg_w = K.by_id("B", "M01"), K.by_id("W", "M34")

    def pick(tab):
        return [K.by_id("B", k) for k in tab["B"]] + [K.by_id("W", k) for k in tab["W"]]

    per_item("big268", "NBIG", "S268", pick(LIGHT_BIG268))
    per_item("big268", "NBIG", "A268", pick(DIR_BIG268))
    per_item("big268m", "NBIG", "S268", pick(MORE_BIG268))
    per_item("big268h", "NBIG", "S268", pick(HEAVY_BIG268))
    per_item("big379", "NBIG", "S379", pick(LIGHT_BIG379))
    per_item("big379h", "NBIG", "S379", pick(HEAVY_BIG379))
    for n, setname in ((268, "S268"), (379, "S379")):   # construction at this size: proportional and p-value thresholds
        K.add("big%d" % n, "NBIG", setname, [deg_b, deg_w], thr="0.05", ttype=1, label="thrP")
        K.add("big%d" % n, "NBIG", setname, [deg_b, deg_w], thr="0.5", ttype=3, label="thrV")
    # ---- part table
    timeouts = {"b10": 2400, "w10": 2400, "g10": 1800, "e10": 1800, "l10": 3600, "p10": 2700, "n5": 2700, "mm": 1800, "net": 1800,
                "big268": 2700, "big268m": 2700, "big268h": 5400, "big379": 2700, "big379h": 5400}
    parts = [{"name": "env", "family": "F0", "jobs": [], "timeout_s": 600}]
    for name in ("b10", "w10", "g10", "e10", "l10", "p10", "n5", "mm", "net", "big268", "big268m", "big268h", "big379", "big379h"):
        fam, _, ids = K.parts[name]
        parts.append({"name": name, "family": fam, "jobs": ids, "timeout_s": timeouts[name]})
        for j in K.jobs:
            if j["part"] == name:
                j["timeout_s"] = 600
    return K, parts


def kit_files():
    K, parts = build()
    ids = [j["id"] for j in K.jobs]
    assert len(ids) == len(set(ids)), "duplicate job ids"
    jobs_json = {"schema": SCHEMA, "profile": "negzero2", "seed_label": "NZ2", "kit_seed": SEED, "menu": K.menu.menu_json(),
                 "sets": {n: set_entry(d) for n, d in K.sets.items()}, "jobs": K.jobs, "parts": parts, "fn_calls": [], "contracts": {}}
    files = {"jobs.json": jobs_json}
    for n, d in K.sets.items():
        files["sets/%s.json" % n] = set_words(d)
    return {p: json.dumps(o, separators=(",", ":"), allow_nan=False).encode() for p, o in files.items()}, K, parts


def main(out):
    files, K, parts = kit_files()
    if os.path.lexists(out):
        raise SystemExit("gen_negzero2: %s exists; refusing" % out)
    lines = []
    for path, data in files.items():
        full = os.path.join(out, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
        lines.append((path, hashlib.sha256(data).hexdigest()))
    with open(os.path.join(out, "MANIFEST.txt"), "w") as f:
        f.write("".join("%s  %s\n" % (h, p) for p, h in sorted(lines)))
    with open(os.path.join(out, "negzero2_manifest.txt"), "w") as f:
        f.write("sets %s\njobs %d\n" % (" ".join(K.sets), len(K.jobs)))
        for p in parts:
            f.write("part %s jobs %d timeout_s %d\n" % (p["name"], len(p["jobs"]), p["timeout_s"]))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cases/negzero2")
