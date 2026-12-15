"""G2 input generator: synthetic signed connectomes at n = 379 and n = 268, and case files in the existing schemas.

Pure Python, synthetic only, no patient data. No float in any output depends on libm: every number comes from
integer arithmetic and correctly rounded IEEE-754 operations (+, -, *, / and math.sqrt), plus math.ldexp, which is
exact. Concretely:
  - one integer SplitMix64 stream per purpose, keyed by sha256(seed, label), so a stream never depends on the order
    in which other streams were used;
  - uniforms k * 2^-53 (exact);
  - Gaussians as the sum of 12 uniforms minus 6, added left to right;
  - every float sum is added left to right with functools.reduce(operator.add, ...). The built-in sum() is never
    used: since Python 3.12 it uses compensated summation, so it is neither fixed-order nor the same across versions;
  - Pearson correlation with those fixed-order sums and one math.sqrt (correctly rounded) per pair.
Every float is written as a 16-hex-digit IEEE-754 binary64 word (big-endian, like MATLAB num2hex), matrices column
major. Every other number in a case file is an integer; no JSON float is ever written.

The seed is a required argument and nothing here defaults it. The G2 timing smoke's seed is committed with its kit
(firstblind/g2-timing/SEED). G2's own seed is chosen at its freeze and appears nowhere before it.

Usage: python3 -I -B make_input.py --seed N --profile smoke|g2 --out DIR

Profiles. "smoke" is the G2 timing smoke's kit (case ids g2t-*; its bytes are pinned by firstblind/g2-timing/
MANIFEST.txt and must never move). "g2" is the G2 firstblind's kit (case ids g2-*), G2-DESIGN section 2 with the
lead's rulings of 15 Dec:
  - 24 subjects per atlas. Subjects 1-6 get the full construction cross and the null models; subjects 7-24 the 7
    STANDARD settings (the graphs their measures run on). All 24 run every measure on all 7 measure graphs.
  - null models per subject 1-6, on g_/w_/sg_<n>_s<k>: each randomiser R times, smallworldness once per graph (it
    builds its own R networks), small-world propensity as GraphVar's menu pairs it (the 'bin' form on the binary
    graph, the weighted form on the weighted graph) through ref_nm2, M76/M77 on each subject's g_/w_.
  - R and the iteration count are G2_RANDOMS and G2_ITERATIONS: chosen, not GraphVar's menu defaults (section 8 Q2).
  - expect.json registers the shapes the disclosed timing smoke showed (OBSERVED_IN) where the smoke kit says ANY.
G2's seed is chosen at the freeze. Its kit smoke runs the g2 profile on a separate, disclosed smoke seed.

Writes, for each atlas n in (379, 268), kit folders under DIR/n<n>/, one per kind of step, so each step's cost
can be timed on its own:
  base/  matrices.json   {name: {"size": [r, c], "hex": [...]}}: per subject fc_<n>_s<k> (correlation, diagonal
                         1), pv_<n>_s<k> (synthetic p-values, diagonal 0), sc_<n>_s<k> (non-negative count matrix),
                         the Python-side graphs g_/w_<n>_s1, and the refusal inputs.
         construct.json  [{"case", "matrix", "type", "value", "mode", "neg_rule", "mask", "pvalues"[, "rank"]}]
                         (the G1 kit schema; ref_phase1 mode 'construct'): the full construction cross.
         nm.json         {"graphs", "calls", "rng"} (drivers/ref_nm.m's schema): every null-model call except
                         small_world_propensity, which battery 1's ref_nm cannot run on R2026b (graphallshortestpaths is
                         gone; run 49420451585 refused all 4 per atlas with MATLAB:UndefinedFunction). Case ids keep the
                         numbers they had when they also held those 4 calls, so every other call keeps its id and seed.
         nm4.json        {"sum3", "graphs", "sw", "swpa", "shuffle"} (drivers/ref_nm4.m's schema).
  nm2/   drivers/ref_nm2.m's folder, laid out as ref-nm2.yml and ref-nm3.yml lay out theirs (the driver reads the
         two files of the folder it is given):
           nm.json   battery 1's schema with the same top-level keys as base/nm.json: the two graphs g_/w_<n>_s1 and
                     only the 4 small_world_propensity calls, with the seeds they had in base/ (lead ruling, 15 Dec).
                     ref_nm2 runs each under option a (MATLAB distances) and option b (BCT distance_wei, the ruled
                     reference, graphvar-spec DEVIATIONS 33).
           nm2.json  graphvar-spec reference/nm/inputs/nm2.json VERBATIM (battery 2's craft, words and seeds;
                     committed as firstblind/g2/nm2_battery2_input.json, sha256 NM2_INPUT_SHA256). This one file is not
                     written by this generator and holds JSON floats: every one is an exact k * 2^-27.
  mb/    binary measures; mw/ weighted measures on sparse graphs; mwd/ weighted measures on the unthresholded
         ('none') graph. Each holds matrices.json and construct.json with exactly the matrices and constructions
         its cases use (same case ids as base/), and measures.json:
         [{"case", "graph": {"construct": id}, "measures": [...]}] (ref_phase1 mode 'g1measures').
  cm/    M76 and M77 (ref_phase1 mode 'p2cmeasures', run on cm/p2c), in the tree ref-p2c.yml gives that mode:
         sibling folders phase1/, p103/ and p2c/ (run 49406141318 showed the mode reading
         <p2c>/../p103/../phase1/matrices.json, which the old kit did not have). As tools/gen_p2c.py documents it,
         {"matrix": name} resolves in p103/matrices.json. Contents:
           phase1/matrices.json, phase1/construct.json  the two graphs and one ordinary construction of one of them
                                                        (never an empty file: no empty-input shape is introduced)
           p103/matrices.json                           the two graphs g_/w_<n>_s1
           p2c/matrices.json                            the two graphs (ref-p2c puts its P2-02 graphs here)
           p2c/cmeasures.json                           [{"case", "graph": {"matrix": name}, "measures": ["M76"]|["M77"]}]
  expect.json  {"<step>/<file>": {key: expectation}} for every case-record file in STEP_FILES: what each case must
         do. Drivers never read it; firstblind/g2-timing/outcomes.py does. An expectation is "RETURNED", "ANY", or a
         ruled refusal {"expect": "REFUSED", "identifier": ..., "ruling": ...}. Keys:
           <case>           the case record. "ANY" only for the deliberate refusal inputs (NaN, Inf, a short mask, a
                            value of 1.5), whose outcome is GraphVar's to decide, and for the null-model drivers'
                            environment records (ENV_RECORDS), which are not cases. nm/nm.jsonl lists every nm.json
                            call and nm4/nm4.jsonl every nm4.json sum3/sw/swpa/shuffle case.
           <case>/<measure> one measure of a measures case (mb, mw, mwd, cm): judged on its own, since a record that
                            returned can still hold refused measures. RETURNED, except the ruled refusals: on the
                            unthresholded signed graph (mwd, neg_rule keep) the 24 measures of NEGATIVE_WEIGHT_RULINGS
                            refuse with GV:measure:negativeWeights (graphvar-spec DEVIATIONS 18 and 22).
           <call>#<option>  nm2: the small-world propensity record of nm2/nm.json's call <call> under option a or b.
                            Both must return.
           *                nm2: every other record ref_nm2 writes (its env, state, words, craft and seeds parts) is
                            ANY, recorded per record and counted per kind, not judged (lead ruling, 15 Dec).
         The g2 profile (observed=True) has no ANY. Lead ruling 4 (15 Dec) registers the timing smoke's shapes,
         each value tagged {"observed_in": OBSERVED_IN}: the NaN and Inf inputs {"expect": "REFUSED", "identifier":
         "GV:construct:nonFinite"}, the short mask and the value 1.5 {"expect": "RETURNED"}, nm-env RETURNED, nm4-env
         EMPTY, and nm2's "*" = {"expect": "SHAPES", "kinds": {kind: {"expect", "records"}}}: per atlas and per run,
         env 1 EMPTY, state 1, words 1, craft 644, seeds 700, swp 2 per call. Shapes only, never values. If the spec
         side's answer later differs, that is a stop for the lead, never an edit of a frozen kit.
and DIR/MANIFEST.txt: "<sha256>  <path>" for every file above, sorted by path.

The graphs in nm.json, nm4.json and cm/ are thresholded here, in Python (top fraction of pairs by |r|,
ties broken by position). They are NOT GraphVar constructions: they only give the randomisers and M76/M77 graphs of
the right size and density, which is all a timing smoke needs. Whether G2 itself can feed construction outputs to
the null-model modes is a question for the spec side (G2-DESIGN section 8, Q1).

ref_nm2's input contract is learnt black-box in the timing smoke (lead ruling Q1, 15 Dec; tools/gen_nm2.py and
drivers/*.m are source-side and are not read): nm2/nm.json mirrors battery 1's keys, nm2/nm2.json is battery 2's
input verbatim, and outcomes.py records every record ref_nm2 writes, per kind, so the run shows the shapes.
"""
import argparse
import functools
import hashlib
import json
import math
import operator
import os
import struct
import sys

M64 = (1 << 64) - 1
ATLASES = (379, 268)
T = 300  # time points per subject (an HCP-like run length)

# Measure ids by graph kind, as the G1 kit runs them (binary: M01-M33, M62-M64, M75; weighted: M34-M61 less
# M62-M64, M65-M74). M76/M77 run through cmeasures.
BINARY_MEASURES = [f"M{i:02d}" for i in range(1, 34)] + ["M62", "M63", "M64", "M75"]
WEIGHTED_MEASURES = [f"M{i:02d}" for i in list(range(34, 62)) + list(range(65, 75))]

# Thresholds (G2-DESIGN section 2): (type, value, rank). Values are decimal strings, as in the G1 kit.
THRESHOLDS = [
    ("proportional", "0.05", None), ("proportional", "0.1", None), ("proportional", "0.2", None),
    ("proportional", "0.3", None), ("proportional", "0.1", "magnitude"), ("absolute", "0.25", None),
    ("absolute", "0.5", None), ("significance", "0.05", None), ("significance", "0.01", None), ("none", None, None),
]
MODES = ("binary", "weighted")
NEG_RULES = ("keep", "absolute", "zero")
# Graph settings measures run on (G2-DESIGN section 2).
BINARY_GRAPHS = [("proportional", "0.1"), ("proportional", "0.2"), ("significance", "0.05")]
WEIGHTED_GRAPHS = [("proportional", "0.1"), ("proportional", "0.3"), ("absolute", "0.25"), ("none", None)]
# The standard settings of G2's subjects 7-24 (profile standard_subjects): exactly the 7 graphs their measures run on,
# negative rule keep. G2-DESIGN said "5 standard settings" before the measure graphs were fixed; a measures case names
# its graph by construction case id, so each of the 7 must be a construction case.
STANDARD = [(typ, value, "binary") for typ, value in BINARY_GRAPHS] + \
           [(typ, value, "weighted") for typ, value in WEIGHTED_GRAPHS]
# Densities whose cut gets a planted tie group (numerator, denominator).
TIE_DENSITIES = ((5, 100), (10, 100), (20, 100), (30, 100))
# The case-record files each step writes into results/g2t/n<n>/<step>/ (the names the drivers wrote in run
# 49406141318 and, for p2cmeasures, in ref-p2c.yml). Every case in them is judged against expect.json.
STEP_FILES = (("c", "construct.jsonl"), ("mb", "construct.jsonl"), ("mb", "measures.jsonl"),
              ("mw", "construct.jsonl"), ("mw", "measures.jsonl"), ("mwd", "construct.jsonl"),
              ("mwd", "measures.jsonl"), ("cm", "measures.jsonl"), ("nm", "nm.jsonl"), ("nm4", "nm4.jsonl"),
              ("nm2", "nm2.jsonl"))
# The measures files: judged per measure as well as per record (lead ruling Q2, 15 Dec).
MEASURE_FILES = ("mb/measures.jsonl", "mw/measures.jsonl", "mwd/measures.jsonl", "cm/measures.jsonl")
# Ruled refusals of measures on a graph with a negative weight (graphvar-spec DEVIATIONS 18 and 22, Sam's rulings of
# 27 Nov): measure -> ruling. Every one of them is a weighted measure; the kit's only weighted graph with negative
# weights is mwd's (type none, neg_rule keep: W is the signed correlation matrix, P1-01 section 4).
NEGATIVE_WEIGHTS = "GV:measure:negativeWeights"
NEGATIVE_WEIGHT_RULINGS = {
    **{f"M{i:02d}": "graphvar-spec DEVIATIONS 18 (Sam 27 Nov): paths, efficiency, rich club and betweenness refuse "
                    "negative weights" for i in list(range(43, 53)) + list(range(58, 62))},
    **{f"M{i:02d}": "graphvar-spec DEVIATIONS 22 (Sam 27 Nov): M65-M74 refuse negative weights" for i in range(65, 75)},
}
# nm2: battery 2's published reference input, copied verbatim (lead ruling Q1 (b), 15 Dec), and its sha256 as
# graphvar-spec reference/nm/MANIFEST.txt lists it for inputs/nm2.json.
NM2_INPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nm2_battery2_input.json")
NM2_INPUT_SHA256 = "b372d90610970c27918fc41a26c70d58cdbb8f34ef1e52b2dcd8bd98e28feda7"
SWP_OPTIONS = ("a", "b")   # ref_nm2 runs every small_world_propensity call under both (reference MANIFEST, battery 2)
WILDCARD = "*"

# The one record per file that ref_nm / ref_nm4 write besides their cases: the environment record (part "env"; see
# graphvar-spec reference/nm/outputs/nm.jsonl and nm4.jsonl, where it is the only record without a seed). It is not a
# case of ours, so expect.json lists it as ANY (nm4-env has empty outputs). Every other record is one input case.
ENV_RECORDS = {"nm": "nm-env", "nm4": "nm4-env"}
NM4_CASE_LISTS = ("sum3", "sw", "swpa", "shuffle")

# What a profile with observed=True registers instead of ANY (lead ruling 4, 15 Dec): the shapes the disclosed timing
# smoke showed, in every one of its 18 approved draws, both runs and both atlases. A different shape later is a STOP
# to the lead, never a quiet edit of a frozen kit.
OBSERVED_ENV = {"nm": "RETURNED", "nm4": "EMPTY"}
NON_FINITE = "GV:construct:nonFinite"   # the NaN and the Inf input; the short mask and the value 1.5 RETURNED
# ref_nm2's records per run, per kind (it writes no "part" on its small-world propensity records, which are keyed
# <call>#<option> instead). craft, seeds, env, state and words come from nm2/nm2.json, which is battery 2's input
# verbatim, so their counts do not depend on the calls.
NM2_KINDS = {"env": ("EMPTY", 1), "state": ("RETURNED", 1), "words": ("RETURNED", 1), "craft": ("RETURNED", 644),
             "seeds": ("RETURNED", 700)}


class Profile:
    """How much of everything to generate. The timing smoke's sizes are fixed by its committed kit (its bytes must not
    move); G2's are set from the smoke's numbers (G2-DESIGN section 2, ruling 7; Q3 = A, 15 Dec)."""

    def __init__(self, subjects, measure_subjects, light_measure_subjects, randoms, iterations, sum3_cohorts,
                 prefix="g2t", standard_subjects=0, null_subjects=(1,), swp="both", observed=False):
        self.prefix = prefix                                  # case id prefix
        self.subjects = subjects                              # per atlas; every one gets the full construction cross
        self.standard_subjects = standard_subjects            # after those: the standard settings only (STANDARD)
        self.measure_subjects = measure_subjects              # every measure on every graph setting
        self.light_measure_subjects = light_measure_subjects  # every measure on proportional 0.1 only
        self.null_subjects = null_subjects                    # subjects whose graphs get the null models
        self.randoms = randoms                                # random networks per null-model call (R)
        self.iterations = iterations                          # rewiring iterations (G2-DESIGN section 8 Q2)
        self.sum3_cohorts = sum3_cohorts                      # third dimensions of the normalisation cases
        # "both": every small_world_propensity call on both graphs, weighted and 'bin' (the smoke's 4 per atlas).
        # "menu": as GraphVar's menu pairs them (graphvar-spec P2-05 section 3): small_world_propensity_bin on the
        # binary graph, small_world_propensity on the weighted graph, once per null-model subject.
        self.swp = swp
        # True: expect.json registers the shapes observed in the disclosed timing smoke (OBSERVED_IN) where the
        # outcome is not ours to decide, instead of ANY (lead ruling 4, 15 Dec).
        self.observed = observed


# G2's R and iteration count. GraphVar 2.03a's menu defaults are not in the spec (G2-DESIGN section 8 Q2, relayed to
# the spec side on 15 Dec). Until they are, these are CHOSEN, NOT GraphVar's menu defaults (lead ruling, 15 Dec): the
# kit, the forecast and MATLAB all take them from here, so every word comparison stays exact, but G2 does not claim to
# test GraphVar's defaults. An answer that arrives after the freeze goes to a follow-up battery, never into this kit.
G2_RANDOMS = 5
G2_ITERATIONS = 5
G2_VALUES_NOTE = "R and randomIterations: chosen, not GraphVar's menu default (G2-DESIGN section 8 Q2 open)"
# Where the registered shapes come from (lead ruling 4, 15 Dec). Shapes only: kinds, counts, outcomes and
# identifiers. Never a value.
OBSERVED_IN = "observed in disclosed timing smoke 49430668312 (main 30e8ecaf, PASS, 18 approved draws)"

PROFILES = {
    # G2 TIMING SMOKE: not a firstblind, not scored. 2 subjects per atlas: subject 1 runs every measure on every
    # graph setting, subject 2 on proportional 0.1 only (a second subject's cost, for the spread). R = 1.
    "smoke": Profile(subjects=2, measure_subjects=(1,), light_measure_subjects=(2,), randoms=1, iterations=5,
                     sum3_cohorts=(24,)),
    # G2 FIRSTBLIND (G2-DESIGN section 2 with the lead's Q3 = A conditions, 15 Dec): 24 subjects per atlas. Subjects
    # 1-6 get the full construction cross and the null models; 7-24 the standard settings. All 24 run every measure
    # on every measure graph. Its seed is chosen at the freeze and is committed nowhere before it; its kit smoke runs
    # this profile on a separate, disclosed smoke seed.
    "g2": Profile(subjects=6, standard_subjects=18, measure_subjects=tuple(range(1, 25)), light_measure_subjects=(),
                  null_subjects=tuple(range(1, 7)), randoms=G2_RANDOMS, iterations=G2_ITERATIONS,
                  sum3_cohorts=(G2_RANDOMS, 24), prefix="g2", swp="menu", observed=True),
}


# ------------------------------------------------------------------------------------------- exact primitives

class Stream:
    """SplitMix64 (Steele, Lea and Flood, 2014): integer arithmetic only."""

    def __init__(self, state):
        self.state = state & M64

    def next64(self):
        self.state = (self.state + 0x9E3779B97F4A7C15) & M64
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
        return z ^ (z >> 31)

    def below(self, k):
        """A uniform integer in [0, k), by rejection (exact)."""
        limit = (1 << 64) - (1 << 64) % k
        while True:
            z = self.next64()
            if z < limit:
                return z % k

    def uniform(self):
        """k * 2^-53 for a uniform 53-bit k: exact, in [0, 1)."""
        return math.ldexp(self.next64() >> 11, -53)

    def gauss(self):
        """The sum of 12 uniforms minus 6, added left to right."""
        return functools.reduce(operator.add, [self.uniform() for _ in range(12)], 0.0) - 6.0


def stream(seed, *label):
    """An independent stream for one purpose: its state is the first 8 bytes of sha256(seed, label)."""
    key = json.dumps([seed] + list(label), separators=(",", ":")).encode()
    return Stream(int.from_bytes(hashlib.sha256(key).digest()[:8], "big"))


def fsum_fixed(xs):
    """A float sum, added left to right (never the built-in sum())."""
    return functools.reduce(operator.add, xs, 0.0)


def dot(a, b):
    return functools.reduce(operator.add, map(operator.mul, a, b), 0.0)


def hx(x):
    return struct.pack(">d", x).hex()


def dyadic(k, e):
    """k * 2^e, exact."""
    return math.ldexp(k, e)


# ------------------------------------------------------------------------------------------- connectomes

class Atlas:
    """Region structure shared by every subject of one atlas: blocks, loadings, block signs, weak regions."""

    def __init__(self, seed, n):
        s = stream(seed, "atlas", n)
        self.n = n
        self.blocks = 7 + s.below(11)                                    # 7..17 blocks
        self.block_of = [(i * self.blocks) // n for i in range(n)]
        self.load = [dyadic(2 + s.below(6), -3) for _ in range(n)]      # 0.25 .. 0.875
        self.sign = [1.0 if s.below(2) else -1.0 for _ in range(self.blocks)]
        weak = set()
        while len(weak) < max(2, n // 50):                               # pure-noise regions: isolated after cuts
            weak.add(s.below(n))
        self.weak = sorted(weak)
        for i in self.weak:
            self.load[i] = 0.0
        if n == 379:                                                     # 360 cortical + 19 subcortical
            self.mask = [True] * 360 + [False] * 19
        else:                                                            # 268 -> 250
            off = set()
            while len(off) < 18:
                off.add(s.below(n))
            self.mask = [i not in off for i in range(n)]


def time_series(seed, atlas, subject):
    """T x n: x_i(t) = (a_i * L_b(t) + sgn_b * 0.25 * A(t)) + e_i(t), every draw in a fixed order."""
    s = stream(seed, "fc", atlas.n, subject)
    n = atlas.n
    load = [0.0 if atlas.load[i] == 0.0 else atlas.load[i] + dyadic(s.below(5) - 2, -5) for i in range(n)]
    latent = [[s.gauss() for _ in range(T)] for _ in range(atlas.blocks)]
    anti = [s.gauss() for _ in range(T)]
    x = []
    for i in range(n):
        b = atlas.block_of[i]
        a = load[i]
        g = 0.0 if a == 0.0 else atlas.sign[b] * 0.25
        x.append([(a * latent[b][t] + g * anti[t]) + s.gauss() for t in range(T)])
    return x


def correlation(x):
    """Pearson correlation, column-major n x n, diagonal 1.0, exactly symmetric, clamped to [-1, 1]."""
    n = len(x)
    c = []
    for v in x:
        m = fsum_fixed(v) / len(v)
        c.append([u - m for u in v])
    ss = [dot(v, v) for v in c]
    W = [0.0] * (n * n)
    for j in range(n):
        W[j + j * n] = 1.0
        for i in range(j + 1, n):
            r = dot(c[i], c[j]) / math.sqrt(ss[i] * ss[j])
            r = 1.0 if r > 1.0 else (-1.0 if r < -1.0 else r)
            W[i + j * n] = W[j + i * n] = r
    return W


def upper_pairs(n):
    return [(i, j) for j in range(n) for i in range(j + 1, n)]


def by_magnitude(W, n):
    """Upper-triangle pairs by |w| descending, ties by position (column-major index)."""
    return sorted(upper_pairs(n), key=lambda p: (-abs(W[p[0] + p[1] * n]), p[1], p[0]))


def setp(W, n, i, j, v):
    W[i + j * n] = W[j + i * n] = v


def plant_fc(seed, atlas, subject, W):
    """Ties across each density cut (by |r|, both signs), and exact +0 and -0 entries."""
    n = atlas.n
    s = stream(seed, "plant", n, subject)
    order = by_magnitude(W, n)
    m = len(order)
    planted = set()
    for num, den in TIE_DENSITIES:
        k = (num * m) // den
        span = order[max(0, k - 3):k + 4]                   # covers floor, round and ceil of the cut and more
        v = abs(W[span[len(span) // 2][0] + span[len(span) // 2][1] * n])
        for idx, (i, j) in enumerate(span):
            setp(W, n, i, j, v if idx % 2 == 0 else -v)
            planted.add((i, j))
    zeros = []
    while len(zeros) < 6:
        p = order[s.below(m)]
        if p not in planted:
            planted.add(p)
            zeros.append(p)
    for idx, (i, j) in enumerate(zeros):
        setp(W, n, i, j, 0.0 if idx < 3 else -0.0)
    return W


def pvalues(seed, n, subject):
    s = stream(seed, "pv", n, subject)
    P = [0.0] * (n * n)
    for i, j in upper_pairs(n):
        setp(P, n, i, j, s.uniform())
    pairs = upper_pairs(n)
    for v in (0.05, 0.01):                                   # exact threshold values, planted
        for _ in range(3):
            i, j = pairs[s.below(len(pairs))]
            setp(P, n, i, j, v)
    return P


def counts(seed, n, subject):
    """Non-negative SC-like matrix: integer counts 1..1023 on ~20% of pairs, times 2^-6 (exact), zero diagonal."""
    s = stream(seed, "sc", n, subject)
    C = [0.0] * (n * n)
    for i, j in upper_pairs(n):
        if s.below(5) == 0:
            setp(C, n, i, j, dyadic(1 + s.below(1023), -6))
    return C


def top_fraction(W, n, num, den, kind):
    """Python-side graph: keep the top num/den of pairs by |w| (ties by position). kind: bin 1.0, wei |w|, sig w."""
    order = by_magnitude(W, n)
    G = [0.0] * (n * n)
    for i, j in order[:(num * len(order)) // den]:
        w = W[i + j * n]
        setp(G, n, i, j, 1.0 if kind == "bin" else (abs(w) if kind == "wei" else w))
    return G


def has_disjoint_pair(W, n):
    """Two vertex-disjoint edges exist (BCT's edge-pair search then always ends)."""
    first = None
    for i, j in upper_pairs(n):
        if W[i + j * n] != 0.0:
            if first is None:
                first = (i, j)
            elif len({first[0], first[1], i, j}) == 4:
                return True
    return False


def mat(W, n):
    return {"size": [n, n], "hex": [hx(v) for v in W]}


# ------------------------------------------------------------------------------------------- case files

def subset(matrices, construct, measures):
    """A measures folder: the measure cases, the constructions they use and the matrices those read."""
    used = {m["graph"]["construct"] for m in measures}
    cons = [c for c in construct if c["case"] in used]
    names = {c["matrix"] for c in cons} | {c["pvalues"] for c in cons if c["pvalues"]}
    return {"matrices.json": {k: v for k, v in matrices.items() if k in names}, "construct.json": cons,
            "measures.json": measures}


def atlas_kit(seed, profile, n):
    atlas = Atlas(seed, n)
    calls = stream(seed, "calls", n)
    call_seed = lambda: 1 + calls.below((1 << 31) - 1)
    matrices, construct, cmeasures, refusals = {}, [], [], set()
    fc = {}
    P = profile.prefix
    cross = range(1, profile.subjects + 1)
    standard = range(profile.subjects + 1, profile.subjects + profile.standard_subjects + 1)
    for k in [*cross, *standard]:
        W = plant_fc(seed, atlas, k, correlation(time_series(seed, atlas, k)))
        fc[k] = W
        matrices[f"fc_{n}_s{k}"] = mat(W, n)
        matrices[f"pv_{n}_s{k}"] = mat(pvalues(seed, n, k), n)
        if k in cross:    # the structural matrix is used by the full cross only
            matrices[f"sc_{n}_s{k}"] = mat(counts(seed, n, k), n)

    def con(matrix, typ, value, mode, neg, rank=None, mask=None, k=None, refusal=False):
        rec = {"case": f"{P}-{n}-construct-{len(construct) + 1:04d}", "matrix": matrix, "type": typ, "value": value,
               "mode": mode, "neg_rule": neg, "mask": mask,
               "pvalues": f"pv_{n}_s{k}" if typ == "significance" and k is not None else None}
        if rank is not None:
            rec["rank"] = rank
        construct.append(rec)
        if refusal:
            refusals.add(rec["case"])
        return rec["case"]

    ids = {}
    for k in range(1, profile.subjects + 1):
        for typ, value, rank in THRESHOLDS:
            for mode in MODES:
                for neg in NEG_RULES:
                    ids[(k, typ, value, rank, mode, neg)] = con(f"fc_{n}_s{k}", typ, value, mode, neg, rank, k=k)
        con(f"fc_{n}_s{k}", "proportional", "0.1", "weighted", "keep", mask=atlas.mask, k=k)
        con(f"sc_{n}_s{k}", "proportional", "0.1", "weighted", "keep", k=k)
        con(f"sc_{n}_s{k}", "absolute", "0.5", "binary", "keep", k=k)
    for k in standard:
        for typ, value, mode in STANDARD:
            ids[(k, typ, value, None, mode, "keep")] = con(f"fc_{n}_s{k}", typ, value, mode, "keep", k=k)

    folders = {"mb": [], "mw": [], "mwd": []}

    def meas(k, graphs_b, graphs_w):
        for typ, value in graphs_b:
            folders["mb"].append({"graph": {"construct": ids[(k, typ, value, None, "binary", "keep")]},
                                  "measures": BINARY_MEASURES})
        for typ, value in graphs_w:
            folders["mwd" if typ == "none" else "mw"].append(
                {"graph": {"construct": ids[(k, typ, value, None, "weighted", "keep")]}, "measures": WEIGHTED_MEASURES})

    for k in profile.measure_subjects:
        meas(k, BINARY_GRAPHS, WEIGHTED_GRAPHS)
    for k in profile.light_measure_subjects:
        meas(k, BINARY_GRAPHS[:1], WEIGHTED_GRAPHS[:1])
    i = 0
    for name in ("mb", "mw", "mwd"):
        for rec in folders[name]:
            i += 1
            rec["case"] = f"{P}-{n}-measure-{i:04d}"

    # Refusal inputs (G2-DESIGN section 2): NaN and Inf input, a mask of the wrong length, an out-of-range value.
    bad = list(fc[1])
    setp(bad, n, 0, 1, float("nan"))
    matrices[f"fc_{n}_nan"] = mat(bad, n)
    bad = list(fc[1])
    setp(bad, n, 0, 1, float("inf"))
    matrices[f"fc_{n}_inf"] = mat(bad, n)
    con(f"fc_{n}_nan", "proportional", "0.1", "weighted", "keep", k=1, refusal=True)
    con(f"fc_{n}_inf", "absolute", "0.25", "binary", "keep", k=1, refusal=True)
    con(f"fc_{n}_s1", "proportional", "0.1", "weighted", "keep", mask=atlas.mask[:-1], k=1, refusal=True)
    con(f"fc_{n}_s1", "proportional", "1.5", "weighted", "keep", k=1, refusal=True)

    # Python-side graphs (not GraphVar constructions) for the randomisers and M76/M77: per null-model subject k,
    # g_/w_/sg_<n>_s<k> (binary, weighted, signed; top 10% of pairs by |r|).
    names, nm_graphs = {}, []
    for k in profile.null_subjects:
        graphs = {kind: top_fraction(fc[k], n, 10, 100, kind) for kind in ("bin", "wei", "sig")}
        for kind, W in graphs.items():
            assert has_disjoint_pair(W, n), (n, k, kind)
        names[k] = {"bin": f"g_{n}_s{k}", "wei": f"w_{n}_s{k}", "sig": f"sg_{n}_s{k}"}
        matrices[names[k]["bin"]] = mat(graphs["bin"], n)
        matrices[names[k]["wei"]] = mat(graphs["wei"], n)
        nm_graphs += [{"name": names[k][kind], "dir": False, "n": n, "W": [hx(v) for v in graphs[kind]]}
                      for kind in ("bin", "wei", "sig")]
    for k in profile.null_subjects:
        for kind, m in (("bin", "M76"), ("wei", "M77")):
            cmeasures.append({"case": f"{P}-{n}-cmeasure-{len(cmeasures) + 1:04d}",
                              "graph": {"matrix": names[k][kind]}, "measures": [m]})
    unsigned = [g for g in nm_graphs if not g["name"].startswith("sg_")]   # g_/w_ of every null-model subject

    it, R = profile.iterations, profile.randoms
    nm_calls = []

    def call(fn, g, args, reps=R):
        for _ in range(reps):
            nm_calls.append({"case": f"{P}-{n}-nm-{len(nm_calls) + 1:04d}-{fn}-{g}", "fn": fn, "graph": g,
                             "args": args, "seed": call_seed()})

    for k in profile.null_subjects:
        for kind in ("bin", "wei"):
            g = names[k][kind]
            call("randmio_und", g, [it])
            call("randmio_und_connected", g, [it])
            call("randomizer_bin_und", g, [it])
            if profile.swp == "both":
                call("small_world_propensity", g, [], reps=1)
                call("small_world_propensity", g, ["bin"], reps=1)
            else:   # "menu": small_world_propensity_bin on the binary graph, the weighted one on the weighted graph
                call("small_world_propensity", g, ["bin"] if kind == "bin" else [], reps=1)
            # smallworldness builds its own R random networks: one call per graph, not R calls.
            call("smallworldness", g, [R, it], reps=1)
        for kind in ("bin", "wei", "sig"):
            call("randmio_und_signed", names[k][kind], [it])
            call("null_model_und_sign", names[k][kind], [it])
    # small_world_propensity moves to nm2 (ref_nm2), keeping its seed; the other calls keep their ids and seeds.
    swp = [c for c in nm_calls if c["fn"] == "small_world_propensity"]
    nm_calls = [c for c in nm_calls if c["fn"] != "small_world_propensity"]
    for i, c in enumerate(swp, 1):
        c["case"] = f"{P}-{n}-nm2-{i:04d}-{c['fn']}-{c['graph']}"
    rng = {"randperm_k": [], "randperm": [], "randi": [], "rand": []}
    nm = {"graphs": nm_graphs, "calls": nm_calls, "rng": rng}
    nm2_nm = {"graphs": unsigned, "calls": swp, "rng": rng}

    sum3 = [{"case": f"{P}-{n}-sum3-{n}x{n}x{c}", "a": n, "b": n, "c": c, "seed": call_seed(), "kind": "gen"}
            for c in profile.sum3_cohorts]
    sw = [{"case": f"{P}-{n}-sw-{names[k][kind]}", "graph": names[k][kind], "src": "nm4", "nr": R, "iter": it,
           "seed": call_seed()} for k in profile.null_subjects for kind in ("bin", "wei")]
    nm4 = {
        "sum3": sum3,
        "graphs": unsigned,
        "sw": sw,
        "swpa": [],
        "shuffle": [{"case": f"{P}-{n}-shuffle-fc_{n}_s1", "n": n, "R": [hx(v) for v in fc[1]], "seed": call_seed()}],
    }
    kit = {"base": {"matrices.json": matrices, "construct.json": construct, "nm.json": nm, "nm4.json": nm4},
           "nm2": {"nm.json": nm2_nm, "nm2.json": nm2_input()}}
    for name in ("mb", "mw", "mwd"):
        kit[name] = subset(matrices, construct, folders[name])
    # M76/M77 in ref-p2c.yml's tree (see the module docstring). phase1/construct.json holds one ordinary
    # construction so that no file of the tree is empty; cmeasures.json does not use it.
    cm_graphs = {names[k][kind]: matrices[names[k][kind]] for k in profile.null_subjects for kind in ("bin", "wei")}
    first = profile.null_subjects[0]
    kit["cm/phase1"] = {"matrices.json": cm_graphs, "construct.json": [
        {"case": f"{P}-{n}-cm-phase1-0001", "matrix": names[first]["wei"], "type": "proportional", "value": "0.1",
         "mode": "weighted", "neg_rule": "keep", "mask": None, "pvalues": None}]}
    kit["cm/p103"] = {"matrices.json": cm_graphs}
    kit["cm/p2c"] = {"matrices.json": cm_graphs, "cmeasures.json": cmeasures}
    # What every case of every case-record file must do (outcomes.py judges the outputs against it).
    cases = {"c/construct.jsonl": [c["case"] for c in construct], "cm/measures.jsonl": [c["case"] for c in cmeasures]}
    for name in ("mb", "mw", "mwd"):
        cases[f"{name}/construct.jsonl"] = [c["case"] for c in kit[name]["construct.json"]]
        cases[f"{name}/measures.jsonl"] = [c["case"] for c in kit[name]["measures.json"]]
    # The null models: one record per call (nm) or per case (nm4), each must return; a refused one fails the draw
    # with its identifier and message in the verdict. The rng primitives are not used here (they would add records).
    assert all(v == [] for v in nm["rng"].values())
    cases["nm/nm.jsonl"] = [c["case"] for c in nm["calls"]] + [ENV_RECORDS["nm"]]
    cases["nm4/nm4.jsonl"] = [c["case"] for k in NM4_CASE_LISTS for c in nm4[k]] + [ENV_RECORDS["nm4"]]
    cases["nm2/nm2.jsonl"] = [f"{c['case']}#{o}" for c in swp for o in SWP_OPTIONS]
    anys = refusals | set(ENV_RECORDS.values())
    assert sorted(cases) == sorted(f"{s}/{f}" for s, f in STEP_FILES)
    assert all(len(v) == len(set(v)) for v in cases.values())
    expect = {key: {c: "ANY" if c in anys else "RETURNED" for c in cases[key]} for key in sorted(cases)}
    expect["nm2/nm2.jsonl"][WILDCARD] = "ANY"
    if profile.observed:
        # Lead ruling 4 (15 Dec): register the disclosed timing smoke's shapes in place of ANY. Shapes only.
        by_case = {c["case"]: c for c in construct}
        for case in refusals:
            non_finite = by_case[case]["matrix"] in (f"fc_{n}_nan", f"fc_{n}_inf")
            expect["c/construct.jsonl"][case] = {"expect": "REFUSED", "identifier": NON_FINITE, "observed_in": OBSERVED_IN} \
                if non_finite else {"expect": "RETURNED", "observed_in": OBSERVED_IN}
        for step, env in ENV_RECORDS.items():
            expect[f"{step}/{step}.jsonl"][env] = {"expect": OBSERVED_ENV[step], "observed_in": OBSERVED_IN}
        kinds = {kind: {"expect": o, "records": c} for kind, (o, c) in NM2_KINDS.items()}
        kinds["swp"] = {"expect": "RETURNED", "records": len(cases["nm2/nm2.jsonl"])}
        expect["nm2/nm2.jsonl"][WILDCARD] = {"expect": "SHAPES", "kinds": kinds, "observed_in": OBSERVED_IN,
                                             "note": "per atlas and per run; the swp count is 2 options per call"}
    # One key per measure of every measures case. The ruled refusals apply where the graph has a negative weight:
    # mwd's (type none, neg_rule keep), built from a subject's fc, which has negative off-diagonal entries (asserted).
    by_id = {c["case"]: c for c in construct}
    signed = {}
    for key, records in (("cm/measures.jsonl", cmeasures),
                         *((f"{name}/measures.jsonl", kit[name]["measures.json"]) for name in ("mb", "mw", "mwd"))):
        for rec in records:
            graph = by_id.get(rec["graph"].get("construct"))
            if key == "mwd/measures.jsonl":
                k = int(graph["matrix"].rsplit("_s", 1)[1])
                if k not in signed:
                    signed[k] = any(fc[k][i + j * n] < 0.0 for i, j in upper_pairs(n))
                    assert signed[k], (n, k)
            for m in rec["measures"]:
                negative = key == "mwd/measures.jsonl" and graph["neg_rule"] == "keep" and m in NEGATIVE_WEIGHT_RULINGS
                expect[key][f"{rec['case']}/{m}"] = {"expect": "REFUSED", "identifier": NEGATIVE_WEIGHTS,
                                                     "ruling": NEGATIVE_WEIGHT_RULINGS[m]} if negative else "RETURNED"
    assert sorted(MEASURE_FILES) == sorted(k for k in expect if k.endswith("/measures.jsonl"))
    kit[""] = {"expect.json": expect}
    return kit


def nm2_input():
    """Battery 2's published reference input, as bytes, verbatim; refused unless it has the published sha256."""
    with open(NM2_INPUT, "rb") as f:
        data = f.read()
    if hashlib.sha256(data).hexdigest() != NM2_INPUT_SHA256:
        raise SystemExit(f"make_input: {NM2_INPUT} is not graphvar-spec reference/nm/inputs/nm2.json")
    return data


def is_matlab_name(name):
    """A valid MATLAB identifier (isvarname): a letter, then letters, digits or underscores, at most 63 characters.
    MATLAB's jsondecode turns every JSON object into a struct and renames any key that is not a valid identifier
    (fc-268-s1 becomes fc_268_s1), and the drivers look a matrix up as a struct field by the name a case gives, so
    a non-identifier key or matrix name is refused with MATLAB:nonExistentField (G2 timing run 49414132853 refused
    every case that way). Case ids are only ever values, so they may keep hyphens."""
    return (isinstance(name, str) and 0 < len(name) <= 63 and name[0].isascii() and name[0].isalpha()
            and all(ch.isascii() and (ch.isalnum() or ch == "_") for ch in name))


# Kit files MATLAB never jsondecodes (read only by Python), so their keys need not be identifiers.
PYTHON_ONLY = {"expect.json": "firstblind/g2-timing/outcomes.py; keys are step/file names and case ids"}


def object_keys(obj):
    """Every key of every JSON object inside obj (a decoded case file)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from object_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from object_keys(v)


def matrix_names(name, obj):
    """Every matrix or graph name one case file refers to as a VALUE that the drivers use as a struct field name."""
    if name == "construct.json":
        return [c[k] for c in obj for k in ("matrix", "pvalues") if c[k] is not None]
    if name in ("measures.json", "cmeasures.json"):
        return [m["graph"]["matrix"] for m in obj if "matrix" in m["graph"]]
    if name == "nm.json":   # base/ and nm2/
        return [g["name"] for g in obj["graphs"]] + [c["graph"] for c in obj["calls"]]
    if name == "nm4.json":
        return [g["name"] for g in obj["graphs"]] + [c["graph"] for c in obj["sw"]]
    return []


def write_kit(seed, profile_name, out):
    profile = PROFILES[profile_name]
    if os.path.lexists(out):
        raise SystemExit(f"make_input: {out} exists; refusing")
    os.makedirs(out)
    lines = []
    for n in ATLASES:
        for sub, files in atlas_kit(seed, profile, n).items():
            folder = os.path.join(out, f"n{n}", sub) if sub else os.path.join(out, f"n{n}")
            os.makedirs(folder, exist_ok=not sub)
            for name, obj in files.items():
                # bytes = a file copied verbatim (nm2/nm2.json); its keys are checked like every other file's.
                data = obj if isinstance(obj, bytes) else json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()
                decoded = json.loads(data) if isinstance(obj, bytes) else obj
                names = [] if name in PYTHON_ONLY else list(object_keys(decoded)) + matrix_names(name, decoded)
                bad = sorted({k for k in names if not is_matlab_name(k)})
                if bad:
                    raise SystemExit(f"make_input: n{n}/{sub} {name}: not a MATLAB identifier: {bad[:5]}")
                with open(os.path.join(folder, name), "wb") as f:
                    f.write(data)
                lines.append(f"{hashlib.sha256(data).hexdigest()}  n{n}/{sub + '/' if sub else ''}{name}")
    with open(os.path.join(out, "MANIFEST.txt"), "w") as f:
        f.write("\n".join(sorted(lines, key=lambda l: l.split("  ")[1])) + "\n")


def main(argv):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--profile", choices=sorted(PROFILES), required=True)
    p.add_argument("--out", required=True)
    args = p.parse_args(argv[1:])
    if not 0 <= args.seed < (1 << 63):
        raise SystemExit("make_input: seed must be in [0, 2^63)")
    write_kit(args.seed, args.profile, args.out)
    print(f"make_input: profile {args.profile} written to {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
