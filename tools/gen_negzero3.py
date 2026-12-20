"""Kit for the third negative-zero battery (drivers/ref_negzero3.m, workflow ref-negzero3.yml; spec graphvar-spec/P1-01-negzero.md v1.2 and the brief of
21 Dec 2026). It closes what battery 2 (tools/gen_negzero2.py, run 50562755547) left unmeasured. Same method: every measurement is a Z job (subjects that hold
-0 words) and an E job (the same matrices with every -0 replaced by +0), same J, same items; a G3 kit (schema g3-jobs-1), run by the G3 job driver.
Synthetic only, seeded, byte-identical on every run (the generators of gen_negzero2.py are imported and reused unchanged). It computes no measure.

WHAT IT ADDS (the number is the item of the brief)
  1  W45 (weighted small-world propensity) at n = 20, 50 and 268 on sets with FEW -0 words, placed so that the three steps of the post-hoc rule of
     models/negzero2_model_v1.1.py (a -Inf length is an edge, the Dijkstra stop on -Inf, every infinite distance becomes +0) each change a word
     (sets W20, W50, W268; the placements were chosen with models/negzero3_model.py before the run).
  2  M15 to M18, I3 and the weighted M65 to M74 at n = 3, 4, 5 on fixtures chosen for the product-start question (MM2 against H2): sets PS3 to PS5
     (symmetric), PA3 to PA5 and PW3 to PW5 (asymmetric, binary and weighted). By the exhaustive search of models/negzero3_model.py (n = 3: 729 and
     n = 4: 531,441 matrices) no M15 to M18 word can separate the two readings; I3 can, together with the add of the sparse identity.
  3  I1, I2, C1, C3, C12, C13 on sets QE5, QE6, QE8, QE10: -0 words at the sub-diagonal positions that start the Householder reduction (alpha = -0 with a
     nonzero tail), degenerate spectra (two equal cliques, a perfect matching), a star, an isolated node.
  4  SI1 (M120) on sets IA3 to IA5 where GraphVar's signed symmetry test says "symmetric" and the exact test does not; M76 and M77 on asymmetric
     fixtures that STORE a result with a -0 (sets PA3 to PA5, PW3 to PW5).
  5  not built: GraphVar's menu has no rank option (the engine's `rank = magnitude` is an added setting, DEVIATIONS 4).
  6  the shuffled-subject stage is measured through direct calls of GraphVar's own random_shuffle on the raw matrices of S10 and A10 (part shuf); the
     G3 job driver pins DoShuffelRandom to 0 and its stored layout is not specified (P2-10 scope), so no shuffled job is run.
  7  Every executable item that battery 2 did not run at n = 268 and 379, on S268, A268, S379 and the new A379 (two Z subjects and their controls).
     The 17 items at 268 (I1, M01, M11, M13, M15 to M18, M34, M35, M40, M42, M49, M65, M66, M69, M70) and the 5 at 379 (M01, M13, M17, M34, M69) that this kit does
     not repeat were run by battery 2 with -0 words in the Z subjects at those sizes (jobs NZ2-S268-*, NZ2-A268-*, NZ2-S379-*); the registry lists the job ids.
"""
import hashlib
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import gen_negzero2 as G2  # noqa: E402  (its sets, streams and Kit are reused unchanged)

G3 = G2.G3
NEG0 = -0.0
SEED3 = 20261222
SCHEMA = G2.SCHEMA
J_BASE = 500000000
ID_PREFIX = "NZ3"


# ------------------------------------------------------------------------------------------------ explicit fixtures (chosen by models/negzero3_model.py design searches)
def M(rows):
    """a fixture written as rows: 'n' is a -0, any number is that word"""
    return [[NEG0 if x == "n" else float(x) for x in r] for r in rows]


# product-start fixtures (item 2): symmetric (binary pattern; the weighted list reads the same matrix with weight 1)
FIX_PS = {
    3: [M([[0, 1, "n"], [1, 0, "n"], ["n", "n", 0]]), M([[0, "n", 1], ["n", 0, "n"], [1, "n", 0]])],
    4: [M([[0, 1, "n", 0], [1, 0, "n", "n"], [0, "n", 0, "n"], [0, 0, "n", 0]]), M([[0, 1, "n", "n"], [1, 0, "n", "n"], ["n", "n", 0, 1], ["n", "n", 1, 0]])],
    5: [M([[0, "n", 0, "n", "n"], ["n", 0, "n", 1, 1], [0, "n", 0, "n", "n"], ["n", 1, "n", 0, "n"], ["n", 1, "n", "n", 0]]),
        M([[0, 1, "n", "n", "n"], [1, 0, 1, "n", "n"], ["n", 1, 0, "n", "n"], ["n", "n", "n", 0, "n"], ["n", "n", "n", "n", 0]])],
}
# asymmetric binary fixtures that store a path transitivity result with a -0 (item 4; models/negzero3_model.py design search 2)
FIX_PA = {
    3: [M([[0, "n", "n"], [1, 0, 1], [1, 0, 0]]), M([[0, "n", 1], [1, 0, 0], [1, "n", 0]])],
    4: [M([[0, "n", 1, "n"], [1, 0, 1, "n"], [1, "n", 0, "n"], ["n", "n", "n", 0]]), M([[0, 1, 0, 0], [1, 0, "n", 1], [0, "n", 0, 1], [1, 1, 0, 0]])],
    5: [M([[0, "n", 0, 1, 0], [1, 0, "n", 0, "n"], [0, 1, 0, "n", 0], ["n", 1, "n", 0, "n"], [1, "n", 0, "n", 0]]),
        M([[0, "n", "n", 1, 1], [0, 0, 1, 1, "n"], ["n", 0, 0, 1, "n"], [1, 0, 1, 0, 1], [1, 1, 1, "n", 0]])],
}
# asymmetric weighted fixtures (M77 stores with a -0)
FIX_PW = {
    3: [M([[0, 0.078125, "n"], [0.84375, 0, "n"], [0.609375, 0.875, 0]]), M([[0, "n", 0.765625], [0.09375, 0, 0], ["n", "n", 0]])],
    4: [M([[0, "n", 0.78125, 0.53125], ["n", 0, "n", 0.65625], [0, "n", 0, "n"], [0.859375, 0.125, "n", 0]]),
        M([[0, 0.40625, "n", 0.28125], [0, 0, "n", "n"], [0.046875, 0, 0, "n"], [0.546875, "n", 0.109375, 0]])],
    5: [M([[0, "n", "n", "n", 0.65625], [0.296875, 0, "n", "n", "n"], [0.453125, "n", 0, "n", "n"], [0, 0, 0.296875, 0, 0.828125], ["n", 0.296875, "n", "n", 0]]),
        M([[0, "n", "n", 0, 0.125], ["n", 0, 0.78125, "n", "n"], [0, "n", 0, 0.40625, 0.296875], [0.640625, "n", 0.328125, 0, 0.65625], [0, "n", "n", "n", 0]])],
}
# SI1: the signed symmetry test of GraphVar says "symmetric" (more ones below the diagonal than above), the exact test does not
FIX_IA = {
    3: [M([[0, 1, 0], [0, 0, "n"], [1, 1, 0]]), M([[0, "n", "n"], [1, 0, "n"], ["n", 1, 0]])],
    4: [M([[0, 1, 0, "n"], [1, 0, "n", "n"], [1, "n", 0, 1], ["n", "n", "n", 0]])],
    5: [M([[0, 0, 1, "n", "n"], ["n", 0, 0, 0, 1], [1, 0, 0, 1, 1], [1, "n", 1, 0, "n"], ["n", 0, "n", "n", 0]]),
        M([[0, "n", "n", 1, "n"], ["n", 0, 1, 1, "n"], ["n", 1, 0, 1, "n"], [1, 1, "n", 0, "n"], ["n", "n", "n", 1, 0]])],
}


def fixture_set(name, n, mats):
    """the Z subjects are the fixtures (the diagonal carries -0 and +0 as in battery 2), then their controls (every -0 a +0)"""
    d = G2.SetData(name, n, "static")
    d.nz = len(mats)
    z = []
    for k, A in enumerate(mats):
        B = [list(r) for r in A]
        G2.diag_pattern(B, k % 4 + 1)
        z.append(B)
    for B in z:
        d.R.append([B])
        d.P.append(None)
    for B in z:
        d.R.append([G2.posz(B)])
        d.P.append(None)
    return d


# ------------------------------------------------------------------------------------------------ eigen fixtures (item 3)
def eig_fixture(kind, n, binary):
    """symmetric; every non-edge off-diagonal word is -0 (a zero block of one sign), the weights are equal where the spectrum should be degenerate"""
    w = 0.5
    A = [[NEG0] * n for _ in range(n)]
    if kind == "anti":           # edges only between nodes at distance >= 2: the sub-diagonal (alpha of the first reflectors) is -0 with a nonzero tail
        for i in range(n):
            for j in range(i + 2, n):
                x = 1.0 if binary else (1 + (i * 7 + j * 3) % 31) / 32.0
                A[i][j] = A[j][i] = x
    elif kind == "cliques":      # two equal cliques (repeated top eigenvalue), the block between them is -0
        h = n // 2
        for blk in (range(0, h), range(h, n)):
            for i in blk:
                for j in blk:
                    if i < j:
                        A[i][j] = A[j][i] = 1.0 if binary else w
    elif kind == "star":         # node n is the hub; the first columns have alpha = -0 and a single nonzero in the tail
        for i in range(n - 1):
            A[i][n - 1] = A[n - 1][i] = 1.0 if binary else w
    elif kind == "match":        # a perfect matching (eigenvalues +-w repeated), an isolated node when n is odd
        for i in range(0, n - 1, 2):
            A[i][i + 1] = A[i + 1][i] = 1.0 if binary else w
    else:
        raise SystemExit("eig_fixture: " + kind)
    for i in range(n):
        A[i][i] = NEG0 if i % 2 == 0 else 0.0
    return A


# ------------------------------------------------------------------------------------------------ small-world propensity sets (item 1)
def swp_matrix(n, seed, kneg, mode, iso):
    """a connected weighted symmetric graph (ring plus chords, weights k/64) with kneg non-edge pairs written -0 and every other zero +0.
    mode: 'sym' (-0 at (i,j) and (j,i)), 'upper' (-0 at (i,j), i<j, +0 below), 'lower' (+0 above, -0 below). iso: the last two nodes form a separate component."""
    s = G2.SM("swp3", n, seed, kneg, mode, iso)
    top = n - 2 if iso else n
    Mx = [[0.0] * n for _ in range(n)]
    edge = [[False] * n for _ in range(n)]
    for i in range(top):
        j = (i + 1) % top
        if i != j:
            edge[min(i, j)][max(i, j)] = True
    for i in range(top):
        for j in range(i + 2, top):
            if s.unit() < 3.0 / top:
                edge[i][j] = True
    if iso:
        edge[n - 2][n - 1] = True
    for i in range(n):
        for j in range(i + 1, n):
            if edge[i][j]:
                w = G2.weight(s)
                Mx[i][j] = Mx[j][i] = w
    cands = [(i, j) for i in range(n) for j in range(i + 1, n) if not edge[i][j] and (j < top or not iso or True)]
    picked = []
    while len(picked) < kneg and cands:
        k = s.below(len(cands))
        picked.append(cands.pop(k))
    for i, j in picked:
        if mode in ("sym", "upper"):
            Mx[i][j] = NEG0
        if mode in ("sym", "lower"):
            Mx[j][i] = NEG0
    G2.diag_pattern(Mx, 3)
    return Mx


# the triples (seed, number of -0 pairs, mode, iso) of the four Z subjects of each SWP set; chosen by models/negzero3_model.py `design-swp` before the run
SWP_TRIPLES = {
    "W20": [(1, 2, "sym", False), (2, 2, "upper", False), (3, 2, "upper", False), (5, 2, "sym", False)],
    "W50": [(1, 2, "upper", False), (2, 2, "upper", False), (3, 2, "upper", False), (4, 2, "upper", True)],
    "W268": [(1, 2, "sym", True), (2, 2, "upper", False)],
    "W379": [(1, 2, "sym", True), (2, 2, "upper", False)],
}


def swp_set(name, n):
    d = G2.SetData(name, n, "static")
    trip = SWP_TRIPLES[name]
    d.nz = len(trip)
    z = [swp_matrix(n, *t) for t in trip]
    for B in z:
        d.R.append([B])
        d.P.append(None)
    for B in z:
        d.R.append([G2.posz(B)])
        d.P.append(None)
    return d


# ------------------------------------------------------------------------------------------------ the kit
def shuffle_calls():
    """item 6 (direct calls): GraphVar's own random_shuffle on the raw matrix of every subject of S10 and A10 (Z subjects 1 to 4, their controls 5 to 8), after
    rng(seed, 'twister'); the output and the next four draws are recorded (P2-05 4 step 5: the job calls random_shuffle(R, RandomRawIter) on the raw matrix)"""
    out = []
    for setname in ("S10", "A10"):
        for k in range(1, 9):
            out.append({"id": "NZ3-shuf-%s-s%02d" % (setname, k), "set": setname, "subject": k, "seed": 90000 + k})
    return out


class Kit3(G2.Kit):
    def add(self, part, family, setname, items, thr="-2", ttype=2, rule=0, do_random=False, n_random=0, random_fn=None, it=0,
            rft=(0, 0), dynamic=None, label="", timeout=600):
        d = self.sets[setname]
        self.n_item_sets += 1
        J = J_BASE + 7919 * self.n_item_sets
        names = sorted("%s%d" % (r["list"], r["pos"]) for r in items)
        base = "%s-%s-%s" % (ID_PREFIX, setname, label or "-".join(names))
        for variant, subj in (("Z", list(range(1, d.nz + 1))), ("E", list(range(d.nz + 1, 2 * d.nz + 1)))):
            jid = "%s-%s" % (base, variant)
            job = {"id": jid, "family": family, "part": part, "mode": "matlab", "set": setname, "subjects": subj,
                   "thresholds": [thr], "threshold_type": ttype, "mask": None,
                   "items": {"binary": self.refs(items, "B"), "weighted": self.refs(items, "W")},
                   "weight_rule": rule, "do_random": bool(do_random), "n_random": n_random, "random_fn": random_fn,
                   "random_iterations": it, "random_for_type": list(rft), "smallworldness": False, "normalise": False,
                   "dynamic": dynamic, "J": J, "answers": G2.ANSWERS, "exclusions": [], "timeout_s": timeout}
            self.jobs.append(job)
            self.parts.setdefault(part, [family, 0, []])[2].append(jid)


def row_of(K, lst, rid):
    hits = [r for r in K.rows if r["list"] == lst and (r["id"] == rid or (rid == "SWP" and r["cls"] == "swp"))]
    if len(hits) != 1:
        raise SystemExit("gen_negzero3: no unique row %s:%s" % (lst, rid))
    return hits[0]


# what battery 2 ran at the large sizes, per set (tools/gen_negzero2.py)
def done_at(setname):
    done = set()
    tabs = {"S268": (G2.LIGHT_BIG268, G2.MORE_BIG268, G2.HEAVY_BIG268), "A268": (G2.DIR_BIG268,), "S379": (G2.LIGHT_BIG379, G2.HEAVY_BIG379), "A379": ()}[setname]
    for tab in tabs:
        for lst in ("B", "W"):
            for rid in tab.get(lst, ()):
                done.add((lst, rid))
    return done


BIG_CL_A = {"C2", "C4", "C6", "C7"}          # Louvain and its Q output
BIG_CL_B = {"C8", "C9", "C10", "C11", "C12", "C13"}   # fine-tuning, diversity (Louvain and Newman)
BIG_EIG = {"I1", "I2", "C1", "C3"}


def build():
    K = Kit3()
    # ---- sets
    for n in (3, 4, 5):
        K.sets["PS%d" % n] = fixture_set("PS%d" % n, n, FIX_PS[n])
        K.sets["PA%d" % n] = fixture_set("PA%d" % n, n, FIX_PA[n])
        K.sets["PW%d" % n] = fixture_set("PW%d" % n, n, FIX_PW[n])
        K.sets["IA%d" % n] = fixture_set("IA%d" % n, n, FIX_IA[n])
    for n in (5, 6, 8, 10):
        mats = [eig_fixture(k, n, False) for k in ("anti", "cliques", "star", "match")]
        K.sets["QW%d" % n] = fixture_set("QW%d" % n, n, mats)
        K.sets["QB%d" % n] = fixture_set("QB%d" % n, n, [eig_fixture(k, n, True) for k in ("anti", "cliques", "star", "match")])
    K.sets["S10"] = G2.build_set("S10", 10, "sym", 4)
    K.sets["A10"] = G2.build_set("A10", 10, "asym", 4)
    K.sets["W20"] = swp_set("W20", 20)
    K.sets["W50"] = swp_set("W50", 50)
    K.sets["W268"] = swp_set("W268", 268)
    K.sets["W379"] = swp_set("W379", 379)
    K.sets["S268"] = G2.build_set("S268", 268, "sym", 2, pvalues=True)
    K.sets["A268"] = G2.build_set("A268", 268, "asym", 2)
    K.sets["S379"] = G2.build_set("S379", 379, "sym", 2, pvalues=True)
    K.sets["A379"] = G2.build_set("A379", 379, "asym", 2)

    R = K.rows
    und = [r for r in R if G2.tag(r) in ("U", "UD")]
    dr = [r for r in R if G2.tag(r) in ("D", "UD")]

    def per_item(part, family, setname, rows, **kw):
        for r in rows:
            K.add(part, family, setname, [r], **kw)

    mm = [K.by_id("B", k) for k in G2.MM_IDS_B] + [K.by_id("W", k) for k in G2.MM_IDS_W]
    mm_extra = [K.by_id("B", k) for k in ("M05", "M06", "M01")]      # references that do not depend on the product start
    # ---- item 2 and 4: product-start fixtures, asymmetric path transitivity fixtures, SI1 fixtures (n = 3, 4, 5)
    for n in (3, 4, 5):
        per_item("h2", "NMM", "PS%d" % n, [r for r in mm if G2.tag(r) in ("U", "UD")])
        per_item("h2", "NMM", "PA%d" % n, [r for r in mm if G2.tag(r) in ("D", "UD")])
        per_item("h2", "NMM", "PW%d" % n, [r for r in mm if G2.tag(r) in ("D", "UD")])
        K.add("sif", "NSI", "IA%d" % n, [K.by_id("B", "M120")])
        K.add("sif", "NSI", "PS%d" % n, [K.by_id("B", "M120")])
        K.add("sif", "NSI", "PA%d" % n, [K.by_id("B", "M120")])
    # ---- item 3: eig fixtures
    eig_rows = [r for r in und if (r["id"] in ("I1", "I2", "C1", "C3", "C12", "C13"))]
    for n in (5, 6, 8, 10):
        per_item("eigf", "NEIG", "QB%d" % n, [r for r in eig_rows if r["list"] == "B"])
        per_item("eigf", "NEIG", "QW%d" % n, [r for r in eig_rows if r["list"] == "W"])
    # ---- item 1: weighted small-world propensity (and the binary one as a control) at n = 20, 50, 268
    swp_w, swp_b = row_of(K, "W", "SWP"), row_of(K, "B", "SWP")
    K.add("swp20", "NSWP", "W20", [swp_w], timeout=1800)
    K.add("swp50", "NSWP", "W50", [swp_w], timeout=1800)
    K.add("swp268", "NSWP", "W268", [swp_w], timeout=3600)
    K.add("swp268", "NSWP", "W268", [swp_b], label="B51", timeout=3600)
    K.add("swp379", "NSWP", "W379", [swp_w], timeout=3600)
    # ---- item 7: every executable item that battery 2 did not run at 268 and 379
    for size, sym_set, dir_set, tagc in ((268, "S268", "A268", "268"), (379, "S379", "A379", "379")):
        for setname, rows in ((sym_set, und), (dir_set, dr)):
            done = done_at(setname)
            todo = [r for r in rows if r["cls"] == "executable" and (r["list"], r["id"]) not in done]
            for grp, pred in (("s", lambda r: G2.group_of(r) == "std"), ("ca", lambda r: r["id"] in BIG_CL_A), ("cb", lambda r: r["id"] in BIG_CL_B),
                              ("e", lambda r: r["id"] in BIG_EIG), ("p", lambda r: G2.group_of(r) == "pt")):
                sel = [r for r in todo if pred(r)]
                part = "big%s%s%s" % (tagc, "d" if setname.startswith("A") else "u", grp)
                per_item(part, "NBIG", setname, sel, timeout=1800 if grp in ("ca", "cb", "e", "p") else 900)
    # ---- parts
    timeouts = {"h2": 2400, "sif": 1200, "eigf": 3600, "swp20": 1800, "swp50": 2400, "swp268": 5400, "swp379": 5400}
    order = ["h2", "sif", "eigf", "swp20", "swp50", "swp268", "swp379"]
    for name in sorted(K.parts):
        if name.startswith("big"):
            order.append(name)
            timeouts[name] = 3600 if name[-1] in "aebp" else 2700
    parts = [{"name": "env", "family": "F0", "jobs": [], "timeout_s": 600}]
    calls = shuffle_calls()
    parts.append({"name": "shuf", "family": "NSHUF", "jobs": [], "calls": [c["id"] for c in calls], "timeout_s": 900})
    for name in order:
        if name not in K.parts:
            continue
        fam, _, ids = K.parts[name]
        parts.append({"name": name, "family": fam, "jobs": ids, "timeout_s": timeouts[name]})
    return K, parts


def kit_files():
    K, parts = build()
    ids = [j["id"] for j in K.jobs]
    assert len(ids) == len(set(ids)), "duplicate job ids"
    jobs_json = {"schema": SCHEMA, "profile": "negzero3", "seed_label": "NZ3", "kit_seed": SEED3, "menu": K.menu.menu_json(),
                 "sets": {n: G2.set_entry(d) for n, d in K.sets.items()}, "jobs": K.jobs, "parts": parts, "fn_calls": shuffle_calls(), "contracts": {}}
    files = {"jobs.json": jobs_json}
    for n, d in K.sets.items():
        files["sets/%s.json" % n] = G2.set_words(d)
    return {p: json.dumps(o, separators=(",", ":"), allow_nan=False).encode() for p, o in files.items()}, K, parts


def main(out):
    files, K, parts = kit_files()
    if os.path.lexists(out):
        raise SystemExit("gen_negzero3: %s exists; refusing" % out)
    lines = []
    for path, data in files.items():
        full = os.path.join(out, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
        lines.append((path, hashlib.sha256(data).hexdigest()))
    with open(os.path.join(out, "MANIFEST.txt"), "w") as f:
        f.write("".join("%s  %s\n" % (h, p) for p, h in sorted(lines)))
    with open(os.path.join(out, "negzero3_manifest.txt"), "w") as f:
        f.write("sets %s\njobs %d\n" % (" ".join(K.sets), len(K.jobs)))
        for p in parts:
            f.write("part %s jobs %d timeout_s %d\n" % (p["name"], len(p["jobs"]), p["timeout_s"]))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cases/negzero3")
