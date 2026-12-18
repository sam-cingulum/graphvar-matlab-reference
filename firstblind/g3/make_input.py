"""G3 input generator: the whole-job graph firstblind's kit (jobs.json, sets, contracts, expect.json).

Pure Python, synthetic only, no patient data. Same exactness rules as G2's make_input.py: no float in any output
depends on libm (integer SplitMix64 streams keyed by sha256(seed, label), uniforms k * 2^-53, Gaussians as the sum of
12 uniforms minus 6, every float sum added left to right with functools.reduce, never the built-in sum(), Pearson
correlation with one math.sqrt per pair). Every float is a 16-hex-digit IEEE-754 binary64 word (big-endian, like
MATLAB num2hex), matrices column major; every other number is an integer. No JSON float is ever written.

The seed is a required argument and nothing here defaults it. G3's own seed is chosen at the freeze and appears
nowhere before it; the kit smoke runs on a disclosed SMOKE_SEED, the timing smoke on a disclosed TIMING_SEED.

Usage: python3 -I -B make_input.py --seed N --profile g3|timing|dev --label SEED|SMOKE_SEED|TIMING_SEED|dev1
                                   --out DIR [--outcomes FILE]

What it writes (graphvar-spec P2-11 v0.2 section 3):
  jobs.json     {schema "g3-jobs-1", profile, seed_label, kit_seed, generator_sha256, menu, sets, jobs, parts,
                 fn_calls, contracts}. The kit is read by the MATLAB driver (H2) and by the Rust forecast and nothing
                 else; the words of every set are in sets/<name>.json (layout below).
  expect.json   the registered outcome class of every job and item (what the generator can decide from the input
                 alone; the classes that depend on the random networks' values come from --outcomes, the timing
                 smoke's OUTCOMES, never its words). Python only: the keys are not MATLAB identifiers.
  sets/<set>.json  one file per set: {"name", "n", "nwin", "order": [subject names], "subjects": {name: {"R": [matrix
                 per window], "P": matrix or null}}}, a matrix being {"size": [r, c], "hex": [16-hex words, column
                 major]}. Every key is a MATLAB identifier (jsondecode renames any other: G2's run 49414132853).
  MANIFEST.txt  "<sha256>  <path>" for every file, sorted by path.

The menu (129 rows) comes from menu_arm_table.tsv, the P2-11 v0.2 arm table copied verbatim from graphvar-spec/models
(its sha256 is checked; pinned in PUBLIC.sha256 like G2's nm2_battery2_input.json).

Contracts K1 to K8 (P2-11 section 0). The generator enforces K1 to K7 on every job that goes to MATLAB and records the
facts it decided on in jobs.json "contracts"; contract_check.py re-runs the same checks. K8 is a harness property (the
guard's item-e entries); expect.json registers item_e_min = 1 for every arm E pair.
  K1  every graph an item receives is symmetric (engine-only jobs may break it)
  K2  no thresholded binary graph has a distance above 100
  K3  every nonzero weight an item receives satisfies 1e-6 <= |w| <= 1e6
  K4  no graph an item receives has zero edges
  K5  every input entry is finite
  K6  a signed input has no entry in (-1e-10, 0)
  K7  an SI1 input has no NaN-product pair: on a symmetric input there is none, by P2-11 section 0 K7's derivation,
      so the generator decides it from the symmetry of what the job sends (and refuses anything else)
Plus the one the design adds: every thresholded graph a job runs random networks or small-worldness on is connected
(the generator raises a proportional threshold to the smallest 0.01 step that connects every subject the job uses and
records the raise; an absolute or p-value threshold that disconnects is refused).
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
from fractions import Fraction

M64 = (1 << 64) - 1
FORBIDDEN_J = 20261218          # P2-10's battery seed: never in a G3 kit (the generator and contract_check refuse it)
SCHEMA = "g3-jobs-1"
HERE = os.path.dirname(os.path.abspath(__file__))
MENU_TSV = os.path.join(HERE, "menu_arm_table.tsv")
MENU_TSV_SHA256 = "988f19617a3ff7fb8683f62375a387f4d5c3ee0e2905be2e384bae0f0ad7f28d"
TWO_M19 = math.ldexp(1.0, -19)  # smallest weight the kit keeps (K3: 1e-6 <= |w|; K6: nothing in (-1e-10, 0))
MAX_DIAMETER = 100              # K2
ANSWERS = {"neg_weights": "Continue", "zero_mean": "Cancel", "dynamic_prompt": "Cancel"}   # P2-10 section 6, fixed
LABELS = ("SEED", "SMOKE_SEED", "TIMING_SEED", "dev1")
DRAWING = {"C2", "C4", "C6", "C7", "C8", "C9", "C10", "C11", "C12", "C13", "SWP"}   # P2-10 section 3.3, P2-11 4.2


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
        return math.ldexp(self.next64() >> 11, -53)

    def gauss(self):
        return functools.reduce(operator.add, [self.uniform() for _ in range(12)], 0.0) - 6.0


def stream(seed, *label):
    key = json.dumps([seed] + list(label), separators=(",", ":")).encode()
    return Stream(int.from_bytes(hashlib.sha256(key).digest()[:8], "big"))


def fsum_fixed(xs):
    return functools.reduce(operator.add, xs, 0.0)


def dot(a, b):
    return functools.reduce(operator.add, map(operator.mul, a, b), 0.0)


def hx(x):
    return struct.pack(">d", x).hex()


def dyadic(k, e):
    return math.ldexp(k, e)


def shuffled(items, s):
    """Fisher-Yates with the stream s (exact integer draws)."""
    out = list(items)
    for i in range(len(out) - 1, 0, -1):
        j = s.below(i + 1)
        out[i], out[j] = out[j], out[i]
    return out


# ------------------------------------------------------------------------------------------- the menu

class Menu:
    """The 129 menu rows (63 binary, 66 weighted) of P2-11 section 1.5, in menu order."""

    def __init__(self, path=MENU_TSV):
        with open(path, "rb") as f:
            data = f.read()
        if hashlib.sha256(data).hexdigest() != MENU_TSV_SHA256:
            raise SystemExit(f"make_input: {path} is not graphvar-spec models/p211_arm_table.tsv (v0.2)")
        lines = [l for l in data.decode("utf-8").split("\n") if l and not l.startswith("#")]
        head = lines[0].split("\t")
        self.rows = []
        for l in lines[1:]:
            r = dict(zip(head, l.split("\t")))
            r["pos"] = int(r["pos"])
            self.rows.append(r)
        assert len(self.rows) == 129 and sum(r["list"] == "B" for r in self.rows) == 63, "menu table shape"
        self.by_pos = {(r["list"], r["pos"]): r for r in self.rows}

    def executable(self, lst):
        return [r for r in self.rows if r["list"] == lst and r["cls"] in ("executable", "swp")]

    def key(self, r):
        return "SWP" if r["cls"] == "swp" else r["id"]

    def pair(self, lst, key):
        """The row of an id (or "SWP") on a list."""
        hits = [r for r in self.rows if r["list"] == lst and self.key(r) == key and r["cls"] in ("executable", "swp")]
        if len(hits) != 1:
            raise SystemExit(f"make_input: menu has no executable pair {lst}:{key}")
        return hits[0]

    def ref(self, r):
        return {"list": r["list"], "pos": r["pos"], "id": r["id"]}

    def refs(self, lst, keys):
        return [self.ref(self.pair(lst, k)) for k in keys]

    def menu_json(self):
        out = []
        for r in self.rows:
            out.append({"list": r["list"], "pos": r["pos"], "id": r["id"], "fn": r["fn"],
                        "arm": r["arm"], "cls": r["cls"], "draws": self.key(r) in DRAWING and r["cls"] in ("executable", "swp"),
                        "signed_ok": r["list"] == "W" and r["id"] in F2_IDS})
        return out


# P2-11 section 2: the 33 weighted ids that no DEVIATIONS row refuses on negative weights (family F2).
F2_IDS = ("M34 M35 M36 M37 M38 M39 M40 M41 M42 M53 M54 M55 M56 M57 I1 C1 C2 C3 C4 C6 C7 C8 C9 C10 C11 C12 C13 "
          "C14 C15 C16 C17 C18 C19").split()
CONSENSUS = ("C10", "C11", "C12", "C13")
UNKNOWN = {"B": ("M120", "M76", "SWP"), "W": ("M77", "SWP")}    # SI1, M76, M77 and SWP: cost unmeasured at job level
LIGHT = {"B": ("M01", "M03", "M13", "M14", "M17", "M19", "M11", "M06", "M25", "C4", "SWP", "M62"),
         "W": ("M34", "M36", "M53", "M65", "M69", "M73", "M49", "M44", "C4", "M38", "M39", "SWP")}
LIGHT_D268 = {"B": ("M01", "M03", "M13", "M17", "M19", "M11", "M06", "M25", "M62", "C4"),
              "W": ("M34", "M36", "M53", "M65", "M69", "M73", "M49", "M44", "M38", "C4")}
# Items whose normalisation cannot stop on a zero diagonal: the scalar and vector items (F10 small).
SAFE_NORM = {"B": ("M01", "M03", "M13", "M17", "M11", "M62"), "W": ("M34", "M36", "M53", "M65", "M69", "M49")}


# ------------------------------------------------------------------------------------------- connectomes

class Atlas:
    """Region structure shared by the subjects of one set: blocks, loadings, block signs. G3's atlases have no
    pure-noise regions (every region loads on its block), so a proportional cut at the thresholds of G3 keeps the
    graph connected; the generator checks that and raises a threshold where it does not."""

    def __init__(self, seed, name, n, blocks_lo, blocks_span):
        s = stream(seed, "atlas", name, n)
        self.n = n
        self.blocks = blocks_lo + s.below(blocks_span)
        self.block_of = [(i * self.blocks) // n for i in range(n)]
        self.load = [dyadic(2 + s.below(6), -3) for _ in range(n)]       # 0.25 .. 0.875
        self.sign = [1.0 if s.below(2) else -1.0 for _ in range(self.blocks)]


def time_series(seed, atlas, name, subject, window, length):
    """length x n: x_i(t) = (a_i * L_b(t) + sgn_b * 0.25 * A(t)) + e_i(t); a subject's loadings are fixed across its
    windows, the latents and noise are fresh per window."""
    n = atlas.n
    ls = stream(seed, "load", name, n, subject)
    load = [atlas.load[i] + dyadic(ls.below(5) - 2, -5) for i in range(n)]
    s = stream(seed, "ts", name, n, subject, window)
    latent = [[s.gauss() for _ in range(length)] for _ in range(atlas.blocks)]
    anti = [s.gauss() for _ in range(length)]
    x = []
    for i in range(n):
        b = atlas.block_of[i]
        g = atlas.sign[b] * 0.25
        x.append([(load[i] * latent[b][t] + g * anti[t]) + s.gauss() for t in range(length)])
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
    """The strict upper triangle (i < j) in column-major order, the candidates of P1-01 step B.3."""
    return [(i, j) for j in range(n) for i in range(j)]


def setp(W, n, i, j, v):
    W[i + j * n] = W[j + i * n] = v


def round_half_away(x):
    """round() of MATLAB for a nonnegative binary64: floor(x + 1/2), computed exactly."""
    return int(math.floor(Fraction(x) + Fraction(1, 2)))


def count_for(n, p):
    """P1-01 step B.5 for a symmetric W: m = round(((n*n - n) * p) / 2), exactly as written in binary64."""
    return round_half_away(float(n * n - n) * p / 2.0)


def signed_order(W, n):
    """Upper-triangle pairs by signed weight descending, ties by ascending column-major index (P1-01 step B.4)."""
    return sorted((p for p in upper_pairs(n) if W[p[0] + p[1] * n] != 0.0), key=lambda p: (-W[p[0] + p[1] * n], p[1], p[0]))


def plant(seed, name, n, subject, W, tie_ps, zeros=True):
    """Exact ties across the signed cut of each proportional threshold, and exact +0 and -0 entries."""
    s = stream(seed, "plant", name, n, subject)
    order = signed_order(W, n)
    m = len(order)
    taken = set()
    for p in tie_ps:
        if p >= 0.9:
            continue
        k = min(count_for(n, p), m)
        span = order[max(0, k - 3):k + 4]
        mid = span[len(span) // 2]
        v = W[mid[0] + mid[1] * n]
        for (i, j) in span:
            setp(W, n, i, j, v)
            taken.add((i, j))
    if zeros:
        got = []
        while len(got) < 4:
            p = order[s.below(m)]
            if p not in taken:
                taken.add(p)
                got.append(p)
        for idx, (i, j) in enumerate(got):
            setp(W, n, i, j, 0.0 if idx < 2 else -0.0)
    return W


def repair_tiny(W):
    """K3 and K6: a nonzero entry smaller than 2^-19 in magnitude is moved to +-2^-19 (the sign is kept)."""
    for k, v in enumerate(W):
        if v != 0.0 and abs(v) < TWO_M19:
            W[k] = TWO_M19 if v > 0 else -TWO_M19


def pvalues(seed, name, n, subject):
    s = stream(seed, "pv", name, n, subject)
    P = [0.0] * (n * n)
    pairs = upper_pairs(n)
    for i, j in pairs:
        setp(P, n, i, j, s.uniform())
    for v in (0.05, 0.01):                                   # exact threshold values, planted
        for _ in range(3):
            i, j = pairs[s.below(len(pairs))]
            setp(P, n, i, j, v)
    return P


def mat(W, n):
    return {"size": [n, n], "hex": [hx(v) for v in W]}


# ------------------------------------------------------------------------------------------- profiles and sets

class Profile:
    def __init__(self, name, scale, trims=(), timing=False):
        self.name = name
        self.scale = scale          # None: the real sizes; "mini": the development kit (same families, tiny sets)
        self.trims = tuple(trims)   # T1 to T5 of the design (section 5), fixed here before the freeze
        self.timing = timing        # adds the part fn and its fn_calls (P2-11 section 3.8 point 1)

    def n(self, real):
        if self.scale is None:
            return real
        return {268: 28, 379: 34, 64: 20, 24: 14}[real]

    def cap(self, k, nsub):
        return min(k, nsub)


PROFILES = {
    "g3": Profile("g3", None),
    "timing": Profile("timing", None, timing=True),
    "dev": Profile("dev", "mini", timing=True),
}

# name -> (n, subjects, windows, family atlas blocks (lo, span), kind, shift, pvalues, source set, window length)
SET_TABLE = {
    "X268": (268, 12, 1, (7, 11), "static", None, False, None, 300),
    "X379": (379, 8, 1, (7, 11), "static", None, False, None, 300),
    "X64": (64, 12, 1, (4, 5), "static", None, False, None, 300),
    "NZ": (24, 3, 1, (3, 3), "static", -0.3, False, None, 300),
    "D268": (268, 5, 4, (7, 11), "dynamic", None, False, None, 100),
    "D64": (64, 4, 5, (4, 5), "dynamic", None, False, None, 100),
    "P64": (64, 4, 1, (4, 5), "static", None, True, "X64", 300),
    "P268": (268, 4, 1, (7, 11), "static", None, True, "X268", 300),
    "N24": (24, 6, 1, (3, 3), "static", None, False, None, 300),
}
# Proportional thresholds each set carries ties at (the cuts of the jobs that use it).
TIE_PS = {"X268": (0.15, 0.30), "X379": (0.10, 0.20), "X64": (0.30, 0.60), "NZ": (0.7, 0.8), "N24": (0.3, 0.6, 0.5),
          "D268": (), "D64": (), "P64": (0.30, 0.60), "P268": (0.15, 0.30)}


class SetData:
    """One set's matrices in memory: subjects[k][w] is the R of subject k (1-based), window w (0-based)."""

    def __init__(self, name, n, nwin, kind, shift, signed, has_p):
        self.name, self.n, self.nwin, self.kind = name, n, nwin, kind
        self.shift, self.signed, self.has_p = shift, signed, has_p
        self.R = {}      # subject -> [matrix per window]
        self.P = {}      # subject -> p-value matrix or absent
        self.cutoff = {}


def build_sets(seed, profile):
    """Every set of SET_TABLE at the profile's size. P64 and P268 reuse the first subjects of X64 and X268."""
    sets = {}
    atlases = {}
    for name, (n0, nsub, nwin, (blo, bspan), kind, shift, haspv, source, tlen) in SET_TABLE.items():
        n = profile.n(n0)
        nsub_p = nsub if profile.scale is None else min(nsub, 4 if n0 in (268, 379) else 5)
        nwin_p = nwin if profile.scale is None else min(nwin, 3)
        tlen_p = tlen if profile.scale is None else min(tlen, 60)
        if profile.scale is not None:
            bspan = max(1, min(bspan, 2))
        sd = SetData(name, n, nwin_p, kind, shift, True, haspv)
        if source:
            src = sets[source]
            nsub_p = min(nsub_p, len(src.R))
            for k in range(1, nsub_p + 1):
                sd.R[k] = src.R[k]
                sd.P[k] = pvalues(seed, name, n, k)
            sets[name] = sd
            continue
        atlas_key = (n, bspan) if name.startswith(("X", "D")) else (name, n)
        if atlas_key not in atlases:
            atlases[atlas_key] = Atlas(seed, f"{n}" if name.startswith(("X", "D")) else name, n, blo, bspan)
        atlas = atlases[atlas_key]
        for k in range(1, nsub_p + 1):
            wins = []
            for w in range(nwin_p):
                W = correlation(time_series(seed, atlas, name, k, w, tlen_p))
                plant(seed, f"{name}w{w}", n, k, W, TIE_PS[name] if kind == "static" else (), zeros=(kind == "static"))
                if shift is not None:
                    for (i, j) in upper_pairs(n):
                        setp(W, n, i, j, W[i + j * n] + shift)
                repair_tiny(W)
                assert all(math.isfinite(v) for v in W), (name, k, w)                  # K5
                wins.append(W)
            sd.R[k] = wins
        sets[name] = sd
    return sets


# Engine-only sets (F14): kinds of input GraphVar never meets, built so that the engine's typed refusals can be
# asserted. Matrices are tiny and every entry is a dyadic number.
def build_engine_only_sets(seed):
    out = {}
    n = 8

    def edge_set(name, edges, weight=None):
        W = [0.0] * (n * n)
        for (i, j) in edges:
            setp(W, n, i, j, 1.0 if weight is None else weight)
        sd = SetData(name, n, 1, "static", None, False, False)
        sd.R[1] = [W]
        return sd

    out["SHAPE_EDGE"] = edge_set("SHAPE_EDGE", [(0, 1)])
    out["SHAPE_STAR"] = edge_set("SHAPE_STAR", [(0, j) for j in range(1, n)])
    out["SHAPE_TRI"] = edge_set("SHAPE_TRI", [(0, 1), (1, 2), (0, 2)])
    for name, windows in (("MIX24", (None, 3)), ("WIN24", (3, 4)), ("ONE24", (1, 1))):
        sd = SetData(name, 24, 1, "dynamic" if name != "MIX24" else "mixed", None, True, False)
        atlas = Atlas(seed, name, 24, 3, 3)
        for k, nw in enumerate(windows, 1):
            nwin = 1 if nw is None else nw
            wins = []
            for w in range(nwin):
                W = correlation(time_series(seed, atlas, name, k, w, 60))
                repair_tiny(W)
                wins.append(W)
            sd.R[k] = wins
        out[name] = sd
    return out


# ------------------------------------------------------------------------------------------- construction and facts
# P1-01 section 4, as the job does it (P2-10 section 2.1). Only the facts the contracts need are computed.

def remove_regions(W, n, keep):
    idx = [i for i in range(n) if keep[i]]
    m = len(idx)
    return [W[idx[i] + idx[j] * n] for j in range(m) for i in range(m)], m


def threshold_matrix(R, n, typ, text, P=None, rank="signed"):
    """Step B: W for threshold type typ (1 proportional, 2 absolute, 3 p-value, 4 none) and the threshold text."""
    W = list(R)
    for i in range(n):
        W[i + i * n] = 0.0
    W = [0.0 if v == 0.0 else v for v in W]               # -0 -> +0 (step A)
    if typ == 4:
        return W
    t = float(text)
    if typ == 2:
        return [0.0 if v < t else v for v in W]
    if typ == 3:
        out = [0.0 if P[k] > t else W[k] for k in range(n * n)]
        for i in range(n):
            out[i + i * n] = 0.0
        return out
    # proportional: symmetric when max |W - W'| < 1e-10 (BCT 2019), and our matrices are exactly symmetric
    sym = max(abs(W[i + j * n] - W[j + i * n]) for j in range(n) for i in range(j)) < 1e-10 if n > 1 else True
    u = 2.0 if sym else 1.0
    cand = [(i, j) for j in range(n) for i in range(n) if (i < j if sym else i != j) and W[i + j * n] != 0.0]
    key = (lambda p: (-W[p[0] + p[1] * n], p[0] + p[1] * n))
    cand.sort(key=key) if rank == "signed" else cand.sort(key=lambda p: (-abs(W[p[0] + p[1] * n]), p[0] + p[1] * n))
    m = min(round_half_away(float(n * n - n) * float(text) / u), len(cand))
    out = [0.0] * (n * n)
    for (i, j) in cand[:m]:
        out[i + j * n] = W[i + j * n]
        if sym:
            out[j + i * n] = W[i + j * n]
    return out


def apply_mode(W, mode, rule):
    """Step C: binary (every nonzero becomes 1) or weighted with the weight rule (0 keep, 1 absolute, 2 negative to 0)."""
    if mode == "binary":
        return [0.0 if v == 0.0 else 1.0 for v in W]
    if rule == 1:
        return [abs(v) for v in W]
    if rule == 2:
        return [0.0 if v < 0.0 else v for v in W]
    return W


def components_and_diameter(W, n, want_diameter):
    """(connected, diameter or None) of the undirected graph of the nonzero pattern; bitset BFS."""
    adj = [0] * n
    for j in range(n):
        for i in range(n):
            if i != j and (W[i + j * n] != 0.0 or W[j + i * n] != 0.0):
                adj[i] |= 1 << j
    full = (1 << n) - 1

    def bfs(src):
        seen, frontier, d = 1 << src, 1 << src, 0
        while True:
            nxt = 0
            f = frontier
            while f:
                low = f & -f
                nxt |= adj[low.bit_length() - 1]
                f ^= low
            nxt &= ~seen
            if not nxt:
                return seen, d
            seen |= nxt
            frontier = nxt
            d += 1

    seen, ecc0 = bfs(0)
    if seen != full:
        return False, None
    if not want_diameter:
        return True, None
    return True, max(bfs(s)[1] for s in range(n))


def min_connected_edges(R, n):
    """Edges (signed ranking) needed before the graph on the nonzero off-diagonal entries is connected; None when
    never."""
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    comps = n
    for rank, (i, j) in enumerate(signed_order(R, n), 1):
        a, b = find(i), find(j)
        if a != b:
            parent[a] = b
            comps -= 1
            if comps == 1:
                return rank
    return None


def min_connected_p(R, n):
    """The smallest proportional threshold on the 0.01 ladder whose cut connects the graph (None when none does)."""
    need = min_connected_edges(R, n)
    if need is None:
        return None
    for h in range(1, 101):
        if count_for(n, h / 100.0) >= need:
            return f"{h / 100:.2f}"
    return None


class Facts:
    """Per-graph facts, cached: what a job sends (the contract record of P2-11 section 3.6 item 1)."""

    def __init__(self, sets, mask_cache):
        self.sets, self.cache, self.base, self.cuts = sets, {}, {}, {}
        self.mask_cache = mask_cache

    def graph(self, set_name, subject, window, typ, text, rule, mode, mask_id, want_diameter=False):
        key = (set_name, subject, window, typ, text, rule, mode, mask_id)
        if key in self.cache and (self.cache[key]["diameter"] is not None or not want_diameter):
            return self.cache[key]
        sd = self.sets[set_name]
        bkey = (set_name, subject, window, typ, text, mask_id)
        if bkey not in self.base:
            R, n = sd.R[subject][window], sd.n
            P = sd.P.get(subject)
            if mask_id is not None:
                keep = self.mask_cache[mask_id]
                R, m = remove_regions(R, n, keep)
                P = remove_regions(P, n, keep)[0] if P is not None else None
                n = m
            self.base[bkey] = (threshold_matrix(R, n, typ, text, P), n)
        W0, n = self.base[bkey]
        W = apply_mode(W0, mode, rule)
        nz = [abs(v) for v in W if v != 0.0]
        connected, diam = components_and_diameter(W, n, want_diameter and mode == "binary")
        rec = {"symmetric": all(W[i + j * n] == W[j + i * n] for j in range(n) for i in range(j)),
               "n_edges": sum(1 for (i, j) in upper_pairs(n) if W[i + j * n] != 0.0),
               "min_abs_nonzero": hx(min(nz)) if nz else None,
               "max_abs": hx(max(nz)) if nz else None,
               "connected": connected, "diameter": diam, "n": n}
        self.cache[key] = rec
        return rec

    def min_p(self, set_name, subject, window, mask_id):
        key = (set_name, subject, window, mask_id)
        if key not in self.cuts:
            sd = self.sets[set_name]
            R, n = sd.R[subject][window], sd.n
            if mask_id is not None:
                R, n = remove_regions(R, n, self.mask_cache[mask_id])
            self.cuts[key] = min_connected_p(R, n)
        return self.cuts[key]


# ------------------------------------------------------------------------------------------- the job table

THRESHOLDS = {"X268": ["0.15", "0.30"], "X379": ["0.10", "0.20"], "X64": ["0.30", "0.60"], "NZ": ["0.7", "0.8"],
              "D268": ["0.15"], "D64": ["0.30", "0.60"], "P64": ["0.30"], "P268": ["0.15"], "N24": ["0.5"]}
TYPE_NAMES = {1: "proportional", 2: "absolute", 3: "p-value", 4: "none"}
# Cost model of the design (section 5), seconds per evaluation at n = 268 (A: assumed; M: measured); only used to size
# the per-job and per-part timeouts, never to select anything.
COST = {"C10": 7.8, "C11": 7.8, "C12": 18.9, "C13": 18.9, "C3": 1.9, "C18": 1.9, "C19": 1.9, "C7": 1.2, "C9": 1.2,
        "C4": 0.75, "I3": 1.0, "M120": 5.0, "M76": 5.0, "M77": 5.0, "SWP": 5.0}


class Builder:
    def __init__(self, seed, profile, menu, sets, eo_sets, outcomes):
        self.seed, self.profile, self.menu = seed, profile, menu
        self.sets, self.eo_sets, self.outcomes = sets, eo_sets, outcomes or {}
        self.mask_cache = {}
        self.facts = Facts({**sets, **eo_sets}, self.mask_cache)
        self.jobs, self.raised, self.contract_keys = [], [], {}

    # ---- helpers
    def J(self, jid):
        s = stream(self.seed, "J", jid)
        while True:
            v = s.next64() >> 32
            if v != FORBIDDEN_J:
                return v

    def subjects(self, set_name, k):
        sd = self.sets.get(set_name) or self.eo_sets[set_name]
        return list(range(1, min(k, len(sd.R)) + 1))

    def keys(self, lst, ids):
        """Menu keys (ids and SWP) of one list, skipping ids the profile cannot form (none)."""
        return list(ids)

    def mask(self, set_name, zeros):
        """A 0/1 region row for a set, with `zeros` regions off, chosen by a stream (never the first two)."""
        n = self.sets[set_name].n
        s = stream(self.seed, "mask", set_name)
        off = set()
        while len(off) < zeros:
            off.add(2 + s.below(n - 2))
        row = [0 if i in off else 1 for i in range(n)]
        mid = "m" + hashlib.sha256(bytes(row)).hexdigest()[:8]
        self.mask_cache[mid] = [bool(v) for v in row]
        return row, mid

    def est(self, jid_items, set_name, n_subj, n_thr, rand_n, windows):
        n = self.sets[set_name].n if set_name in self.sets else 24
        scale = (n / 268.0) ** 2.5
        evals = n_subj * windows * (1 + rand_n) * n_thr
        per = 0.0
        for lst in ("B", "W"):
            for ref in jid_items[lst]:
                per += COST.get("SWP" if ref["id"] == "-" else ref["id"], 0.3)
        return per * evals * scale

    # ---- one job
    def add(self, family, part, jid, set_name, k, thresholds, typ, items, rule=1, rand=None, sw=False, norm=False,
            dynamic=None, mask=None, J=None, mode="matlab", extra_exclusions=(), engine_case=None,
            rft=None, connected=None, expect=None):
        sets = self.sets if set_name in self.sets else self.eo_sets
        sd = sets[set_name]
        subj = self.subjects(set_name, k)
        so = stream(self.seed, "order", jid)
        items_b = shuffled(items.get("B", []), so)
        items_w = shuffled(items.get("W", []), so)
        do_random = rand is not None
        n_random = rand["r"] if do_random else 0
        if rft is None:
            rft = [int(bool(items_b)), int(bool(items_w))] if do_random else [0, 0]
        if connected is None:
            connected = bool(do_random or sw)
        mask_row, mask_id = (mask if mask else (None, None))
        thr = list(thresholds)
        if connected and typ == 1 and mode == "matlab":      # raise a proportional threshold until every graph connects
            for idx, text in enumerate(thr):
                need = max((float(self.facts.min_p(set_name, s, w, mask_id) or "2") for s in subj
                            for w in range(sd.nwin)), default=0.0)
                if need > 1.0:
                    raise SystemExit(f"make_input: {jid}: a subject of {set_name} is not connectable")
                if float(text) < need:
                    new = f"{need:.2f}"
                    self.raised.append({"job": jid, "from": text, "to": new})
                    thr[idx] = new
        rec = {"id": jid, "family": family, "part": part, "mode": mode, "set": set_name, "subjects": subj,
               "thresholds": thr, "threshold_type": typ, "mask": mask_row,
               "items": {"binary": items_b, "weighted": items_w}, "weight_rule": rule,
               "do_random": do_random, "n_random": n_random, "random_fn": "randmio_und" if do_random else None,
               "random_iterations": rand["it"] if do_random else 0, "random_for_type": rft,
               "smallworldness": bool(sw), "normalise": bool(norm), "dynamic": dynamic,
               "J": self.J(jid) if J is None else J, "answers": dict(ANSWERS), "exclusions": [], "timeout_s": 0}
        ex = list(extra_exclusions)
        ids = {r["id"] for r in items_b + items_w}
        if ids & {"M76", "M77"}:
            ex.append("R29")
        if norm and any(self.menu.by_pos[(r["list"], r["pos"])]["shape"] == "matrix n×n"
                        for r in items_b + items_w if r["pos"] is not None):
            ex.append("R36")
        if sw:
            ex.append("SW-NaN")
        rec["exclusions"] = sorted(set(ex))
        if engine_case:
            rec["engine_case"] = engine_case
        est = self.est({"B": items_b, "W": items_w}, set_name, len(subj), len(thr), n_random, sd.nwin)
        rec["timeout_s"] = max(300, int(math.ceil(4 * est / 60.0)) * 60)
        rec["_est"] = est
        rec["_connected"] = connected
        rec["_nwin"] = sd.nwin
        rec["_expect"] = expect or {}
        self.jobs.append(rec)
        if mode == "matlab":
            self.check_contracts(rec, sd, mask_id)
        return rec

    def check_contracts(self, rec, sd, mask_id):
        """K1 to K7 for every graph the job sends; the keys are recorded under contracts.jobs."""
        keys = []
        modes = ["binary" if rec["items"]["binary"] or (rec["smallworldness"] and rec["random_for_type"][0]) else None,
                 "weighted" if rec["items"]["weighted"] or (rec["smallworldness"] and rec["random_for_type"][1]) else None]
        has_binary_item = bool(rec["items"]["binary"])
        has_si1 = any(r["id"] == "M120" for r in rec["items"]["binary"])
        signed = sd.signed and rec["weight_rule"] == 0 and rec["items"]["weighted"] != []
        for text in rec["thresholds"]:
            for s in rec["subjects"]:
                for w in range(sd.nwin):
                    for mode in [m for m in modes if m]:
                        g = self.facts.graph(rec["set"], s, w, rec["threshold_type"], text, rec["weight_rule"], mode,
                                             mask_id, want_diameter=(mode == "binary" and has_binary_item))
                        where = f"{rec['id']} {rec['set']} s{s} w{w} t{rec['threshold_type']} {text} {mode}"
                        if not g["symmetric"]:
                            raise SystemExit(f"make_input: K1: {where}")
                        if g["n_edges"] == 0:
                            raise SystemExit(f"make_input: K4: {where}")
                        if g["min_abs_nonzero"] is not None:
                            lo = struct.unpack(">d", bytes.fromhex(g["min_abs_nonzero"]))[0]
                            hi = struct.unpack(">d", bytes.fromhex(g["max_abs"]))[0]
                            if not (1e-6 <= lo and hi <= 1e6):
                                raise SystemExit(f"make_input: K3/K6: {where} {lo} {hi}")
                        if mode == "binary" and g["diameter"] is not None and g["diameter"] > MAX_DIAMETER:
                            raise SystemExit(f"make_input: K2: {where} diameter {g['diameter']}")
                        if rec["_connected"]:
                            if not g["connected"]:
                                raise SystemExit(f"make_input: not connected: {where}")
                        if mode == "binary" and has_si1 and not g["symmetric"]:
                            raise SystemExit(f"make_input: K7: {where}")
                        keys.append("|".join([rec["set"], f"s{s}", f"w{w}", f"t{rec['threshold_type']}", text,
                                              f"r{rec['weight_rule']}", mode, mask_id or "-"]))
        self.contract_keys[rec["id"]] = sorted(set(keys))


def build_families(b):
    """The jobs of P2-11 / the design's section 1.2, family by family. Counts follow the profile's trims."""
    m, P = b.menu, b.profile
    trims = set(P.trims)
    big = P.scale is None

    def exec_keys(lst, drop=()):
        return [m.key(r) for r in m.executable(lst) if m.key(r) not in drop]

    def items(b_keys, w_keys):
        return {"B": m.refs("B", b_keys), "W": m.refs("W", w_keys)}

    heavy = {r["id"] for r in m.rows if r["shape"] == "matrix n×n"} | set(CONSENSUS)
    unknown = {"B": set(UNKNOWN["B"]), "W": set(UNKNOWN["W"])}
    RND = {"r": 2, "it": 3}

    # F1: the whole menu at job level (n = 64), without and with random networks and small-worldness.
    all_b, all_w = exec_keys("B"), exec_keys("W")
    b.add("F1", "F1", "F1-menu-0", "X64", 12, THRESHOLDS["X64"], 1, items(all_b, all_w))
    b.add("F1", "F1", "F1-menu-1", "X64", 8, THRESHOLDS["X64"], 1, items(all_b, all_w), rand=RND, sw=True)
    # F2: signed weights through the job, weight rule 0 (the stub answers Continue once).
    f2 = [m.key(r) for r in m.executable("W") if r["id"] in F2_IDS]
    assert len(f2) == 33, len(f2)
    b.add("F2", "F2", "F2-signed", "X64", 12, ["1.0", "0.9"], 1, items([], f2), rule=0,
          expect={"dialog": "Found negative Values"})
    # F3: signed Louvain at scale (C4 x100, C10 and C11 x1000 negative_asym calls per evaluation).
    f3 = ["C4", "C10", "C11"]
    b.add("F3", "F3", "F3-signed-268", "X268", 4, ["1.0"], 1, items([], f3), rule=0, expect={"dialog": "Found negative Values"})
    b.add("F3", "F3", "F3-signed-379", "X379", 2 if "T5" not in trims else 2, ["1.0"], 1,
          items([], ["C10"] if "T5" in trims else f3), rule=0, expect={"dialog": "Found negative Values"})
    # F4 and F5: every id at scale (the unknown ones apart).
    for fam, sname, k, k_u, thr, sets_t in (("F4", "X268", 10 if "T4" not in trims else 8, 4, THRESHOLDS["X268"], "268"),
                                           ("F5", "X379", 5 if "T1" not in trims else 4, 2, THRESHOLDS["X379"], "379")):
        t = thr if not (fam == "F5" and "T1" in trims) else thr[:1]
        for lst, tag in (("B", "B"), ("W", "W")):
            keys = [k_ for k_ in exec_keys(lst) if k_ not in unknown[lst] and k_ not in CONSENSUS]
            b.add(fam, fam, f"{fam}-{tag}", sname, k, t, 1, items(keys if lst == "B" else [], keys if lst == "W" else []))
        b.add(fam, fam + "u", f"{fam}u", sname, k_u, t[:1] if fam == "F5" else t, 1,
              items(list(UNKNOWN["B"]), list(UNKNOWN["W"])))
    # F6 and F7: random networks and small-worldness at scale, light items.
    b.add("F6", "F6", "F6-random-268", "X268", 6, THRESHOLDS["X268"], 1, items(LIGHT["B"], LIGHT["W"]), rand=RND, sw=True)
    b.add("F7", "F7", "F7-random-379", "X379", 4, THRESHOLDS["X379"][:1], 1, items(LIGHT["B"][:6], LIGHT["W"][:6]),
          rand=RND, sw=True)
    # F8: the four consensus items at scale.
    b.add("F8", "F8", "F8-268", "X268", 4, THRESHOLDS["X268"], 1, items([], list(CONSENSUS)))
    b.add("F8", "F8", "F8-379", "X379", 2, THRESHOLDS["X379"][:1], 1, items([], ["C10", "C12"] if "T3" in trims else list(CONSENSUS)))
    # F9: order and seeds (N24; drawing items interleaved with M14, SWP, M65, I8 in scrambled record order).
    f9b = ["M14", "SWP", "C2", "C4", "M13", "I8"]
    f9w = ["M65", "SWP", "C2", "C4", "C6", "C7", "C8", "C9", "M69", "I8"]
    edge_j = (0, 1, 1 << 31, (1 << 32) - 3, (1 << 32) - 1)
    for i, j in enumerate(edge_j):
        b.add("F9", "F9", f"F9-edge{i}", "N24", 6, THRESHOLDS["N24"], 1, items(f9b, f9w), rand=RND, sw=True, J=j)
    b.add("F9", "F9", "F9-fresh-B", "N24", 6, THRESHOLDS["N24"], 1, items(f9b, []), rand={"r": 2, "it": 3}, sw=True)
    b.add("F9", "F9", "F9-fresh-W", "N24", 6, THRESHOLDS["N24"], 1, items([], f9w), rand={"r": 3, "it": 3}, sw=True)
    b.add("F9", "F9", "F9-fresh-BW", "N24", 4, THRESHOLDS["N24"], 1, items(f9b, f9w), rand={"r": 1, "it": 3}, sw=True)
    # F9b: which types get random networks.
    lb, lw = list(LIGHT["B"][:3]), list(LIGHT["W"][:3])
    b.add("F9b", "F9b", "F9b-rft10", "N24", 4, THRESHOLDS["N24"], 1, items(lb, lw), rand=RND, rft=[1, 0])
    b.add("F9b", "F9b", "F9b-rft01", "N24", 4, THRESHOLDS["N24"], 1, items(lb, lw), rand=RND, rft=[0, 1])
    b.add("F9b", "F9b", "F9b-oneempty", "N24", 4, THRESHOLDS["N24"], 1, items(lb, []), rand=RND, sw=True, rft=[1, 1])
    b.add("F9b", "F9b", "F9b-onelist", "N24", 4, THRESHOLDS["N24"], 1, items([], lw), rand=RND, rft=[0, 1])
    b.add("F9b", "F9b", "F9b-r1", "N24", 4, THRESHOLDS["N24"], 1, items(lb, lw), rand={"r": 1, "it": 3})
    # F10: dynamic summaries.
    sums = (("var", "Summary: Variance over time"), ("sd", "Summary: Standard Deviation"))
    d64 = [k_ for k_ in exec_keys("B") if k_ not in unknown["B"] and k_ not in CONSENSUS and m.pair("B", k_)["id"] not in heavy]
    d64w = [k_ for k_ in exec_keys("W") if k_ not in unknown["W"] and k_ not in CONSENSUS and m.pair("W", k_)["id"] not in heavy]
    lim = 15 if "T2" in trims else 30
    for tag, text in sums:
        b.add("F10", "F10-268", f"F10-D268-{tag}", "D268", 5, THRESHOLDS["D268"], 1,
              items(LIGHT_D268["B"], LIGHT_D268["W"]), rand={"r": 1, "it": 3}, dynamic=text)
        b.add("F10", "F10-64", f"F10-D64-{tag}", "D64", 4, THRESHOLDS["D64"], 1, items(d64[:lim], d64w[:lim]),
              rand=RND, dynamic=text)
    for tag, text in sums:
        for lst in ("B", "W"):
            keys = list(SAFE_NORM[lst])
            b.add("F10", "F10-64", f"F10-D64-{tag}-norm{lst}", "D64", 2, THRESHOLDS["D64"][1:], 1,
                  items(keys if lst == "B" else [], keys if lst == "W" else []), rand=RND, sw=True, norm=True,
                  dynamic=text, expect={"open": "norm"})
    # F11: thresholds, masks, weight rules, the colliding pair.
    light_b, light_w = list(LIGHT["B"][:6]), list(LIGHT["W"][:6])
    sgn_w = ["M34", "M36", "M38", "M39", "M53", "C1"]          # items a signed weighted matrix does not refuse
    b.add("F11", "F11", "F11-prop-P64", "P64", 4, ["0.3", "0.6"], 1, items(light_b, light_w))
    b.add("F11", "F11", "F11-abs-P64", "P64", 4, ["0.15", "0.25"], 2, items(light_b, light_w))
    b.add("F11", "F11", "F11-pval-P64", "P64", 4, ["0.05", "0.01"], 3, items(light_b, light_w), connected=False)
    b.add("F11", "F11", "F11-none-P64", "P64", 4, ["0", "0"], 4, items(light_b, light_w), connected=False)
    b.add("F11", "F11", "F11-pval-P268", "P268", 3, ["0.05"], 3, items(light_b[:4], light_w[:4]), connected=False)
    b.add("F11", "F11", "F11-abs-P268", "P268", 3, ["0.2"], 2, items(light_b[:4], light_w[:4]), connected=False)
    row, mid = b.mask("N24", 3)
    b.add("F11", "F11", "F11-mask-N24", "N24", 6, ["0.5"], 1, items(light_b, light_w), mask=(row, mid))
    for rule in (0, 1, 2):
        b.add("F11", "F11", f"F11-rule{rule}-P64", "P64", 4, ["1.0"], 1,
              items(light_b if rule else [], sgn_w if rule == 0 else light_w), rule=rule,
              expect={"dialog": "Found negative Values"} if rule == 0 else {})
    b.add("F11", "F11", "F11-collide-N24", "N24", 4, ["0.5", "0.500001"], 1, items(light_b[:4], light_w[:4]),
          extra_exclusions=("name-collision",))
    b.add("F11", "F11", "F11-none-rule0-N24", "N24", 4, ["0", "0"], 4, items([], sgn_w), rule=0, connected=False,
          expect={"dialog": "Found negative Values"})
    b.add("F11", "F11", "F11-abs-N24-B", "N24", 6, ["0.1"], 2, items(light_b, []), connected=False)
    b.add("F11", "F11", "F11-pval-P64-W", "P64", 4, ["0.01"], 3, items([], light_w), connected=False)
    # F12: normalisation, one job per executable pair (NZ, three subjects, three random networks).
    for lst in ("B", "W"):
        for r in m.executable(lst):
            key = m.key(r)
            tag = f"{lst}-{key}"
            b.add("F12", f"F12-{lst}", f"F12-{tag}", "NZ", 3, THRESHOLDS["NZ"], 1,
                  items([key] if lst == "B" else [], [key] if lst == "W" else []), rand={"r": 3, "it": 3}, norm=True,
                  expect={"open": "norm"})
    # F13: a stop after items that finish (the M14-before-SWP gap of cpm#143).
    f13 = [("F13-B", ["M19", "M06", "C1", "C4", "M01", "I7", "I8", "I9", "M09", "M33"], []),
           ("F13-W", [], ["M53", "M65", "C2", "C4", "SWP", "C6", "C7", "C8", "C9", "C10", "C11", "C12", "C13"]),
           ("F13-BW-W", ["M19", "M06", "C1", "M01"], ["M53", "C2", "C10", "C11"]),
           ("F13-BW-B", ["M19", "M14", "I8", "M09"], ["M53", "C2", "C4"]),
           ("F13-M14", ["M14", "C1", "I8", "SWP"], [])]
    for jid, kb, kw in f13:
        b.add("F13", "F13", jid, "NZ", 3, THRESHOLDS["NZ"], 1, items(kb, kw), rand=RND, norm=True,
              expect={"open": "stop"})
    return b


def build_f14(b):
    """F14: engine-only typed refusals (the forecast and the engine CI assert them; MATLAB never runs them) and the
    negative-weight prefix jobs (MATLAB runs them; the engine's stop is asserted)."""
    m = b.menu

    def refs(lst, keys):
        return m.refs(lst, keys)

    def early(lst, upto, pool):
        """The pool's items that sit before position upto on the list (they finish first)."""
        return [k for k in pool if m.pair(lst, k)["pos"] < upto]

    def eo(jid, set_name, items, ident, subjects=2, typ=4, thr=("0", "0"), **kw):
        return b.add("F14", "F14", jid, set_name, subjects, list(thr), typ, items, mode="engine-only",
                     expect={"class": "engine-refusal", "identifier": ident}, connected=False, **kw)

    # typed stops at the refused ids; menu-earlier items finish first
    for lst, pos in (("B", 23), ("B", 24), ("B", 44), ("W", 21), ("W", 28), ("W", 29), ("W", 41)):
        row = m.by_pos[(lst, pos)]
        assert row["cls"] == "engine-only", row
        ident_id = f"{lst}{pos}"
        pool = ["M19", "M01", "M25"] if lst == "B" else ["M53", "C1", "M34", "M49"]
        before = early(lst, row["pos"], pool)
        its = {"B": refs("B", before) if lst == "B" else [], "W": refs("W", before) if lst == "W" else []}
        its[lst].append(m.ref(row))
        eo(f"F14-notCertified-{ident_id}", "N24", its, "GV:measure:notCertified")
    # an id asked in the list that does not offer it (notOnMenu)
    for lst, key in (("B", "C5"), ("W", "I2"), ("W", "M24"), ("B", "M38"), ("W", "M120"), ("W", "M121")):
        its = {"B": [], "W": []}
        first = "M19" if lst == "B" else "M53"
        its[lst] = refs(lst, [first]) + [{"list": lst, "pos": None, "id": key}]
        eo(f"F14-notOnMenu-{lst}-{key}", "N24", its, "GV:measure:notOnMenu")
    one = {"B": refs("B", ["M01"]), "W": []}
    eo("F14-mixedDynamic", "MIX24", one, "GV:job:mixedDynamic", subjects=2, dynamic="Summary: Variance over time",
       engine_case="mixed_static_and_dynamic")
    eo("F14-windowCount", "WIN24", one, "GV:job:windowCount", subjects=2, dynamic="Summary: Variance over time",
       engine_case="unequal_window_counts")
    eo("F14-summaryWindows", "ONE24", one, "GV:job:summaryWindows", subjects=2, dynamic="Summary: Standard Deviation",
       engine_case="one_window_summary")
    eo("F14-subjectCountMismatch", "N24", one, "GV:job:subjectCountMismatch", subjects=3,
       engine_case="network_lists_not_one_per_subject")
    for shape in ("EDGE", "STAR", "TRI"):
        b.add("F14", "F14", f"F14-noSwap-{shape}", f"SHAPE_{shape}", 1, ["0", "0"], 4, {"B": refs("B", ["M01"]), "W": []},
              mode="engine-only", rand={"r": 1, "it": 3}, connected=False,
              expect={"class": "engine-refusal", "identifier": "GV:random:noSwap"})
    # negative-weight refusals (rows 18, 22, 26, 37, 49): MATLAB computes, the engine stops; prefix rule
    for tag, ref_key in (("row18", "M60"), ("row22", "M65"), ("row26", "M77"), ("row37", "SWP"), ("row49", "I7")):
        row = m.pair("W", ref_key)
        before = [k for k in ("M53", "M34", "M38") if m.pair("W", k)["pos"] < row["pos"]]
        b.add("F14", "F14p", f"F14p-{tag}", "N24", 3, ["0", "0"], 4, {"B": [], "W": refs("W", before) + [m.ref(row)]},
              rule=0, connected=False, expect={"class": "prefix", "refusing": {"list": "W", "pos": row["pos"]},
                                               "dialog": "Found negative Values"})


# ------------------------------------------------------------------------------------------- expect.json

def counters(rec, menu):
    """k and k' at the end of a job that finishes (P2-10 section 3.3), from the job's own fields; None when the
    job does not simply finish. Types run when their list has items or random networks are ticked with
    small-worldness; k counts a randomiser call per (subject, window, random network), k' one per outermost evaluation
    of a drawing item on a non-empty input."""
    sets_nwin = rec["_nwin"]
    nsub, nthr = len(rec["subjects"]), len(rec["thresholds"])
    k = kp = 0
    for t, lst in enumerate(("binary", "weighted")):
        its = rec["items"][lst]
        runs = bool(its) or (rec["do_random"] and rec["smallworldness"] and rec["random_for_type"][t])
        if not runs:
            continue
        rand_on = rec["do_random"] and rec["random_for_type"][t]
        for _ in range(nthr):
            if rand_on:
                k += nsub * sets_nwin * rec["n_random"]
            for r in its:
                key = "SWP" if r["id"] == "-" else r["id"]
                if key in DRAWING and r["pos"] is not None:
                    kp += nsub * sets_nwin * (1 + (rec["n_random"] if rand_on else 0))
    return k, kp


def build_expect(b, menu):
    out = {}
    for rec in b.jobs:
        e = rec["_expect"]
        cls = e.get("class", "finish")
        ent = {"class": cls, "mode": rec["mode"]}
        if "identifier" in e:
            ent["identifier"] = e["identifier"]
        if "refusing" in e:
            ent["refusing"] = e["refusing"]
        if "dialog" in e:
            ent["dialog"] = e["dialog"]
        if "open" in e:
            ent["class"] = "open"
            ent["why"] = e["open"]     # decided by the random networks' values: registered from the timing smoke's outcomes
        obs = b.outcomes.get(rec["id"])
        if obs is not None:
            for key in ("class", "stop_at", "identifier", "dialog", "k", "k_prime"):
                if key in obs:
                    ent[key] = obs[key]
        if ent["class"] == "finish" and rec["mode"] == "matlab":
            ent["k"], ent["k_prime"] = counters(rec, menu)
        ent["stop_at"] = ent.get("stop_at")
        items = {}
        for lst, key in (("B", "binary"), ("W", "weighted")):
            for r in rec["items"][key]:
                if r["pos"] is None:
                    continue
                row = menu.by_pos[(r["list"], r["pos"])]
                it = {"arm": row["arm"]}
                if row["arm"] == "E":
                    it["item_e_min"] = 1        # K8
                items[f"{lst}:{r['pos']}"] = it
        ent["items"] = items
        out[rec["id"]] = ent
    return out


# ------------------------------------------------------------------------------------------- parts, fn calls

FN_PAIRS = (("B", "M26"), ("B", "M64"), ("W", "M43"), ("W", "M49"), ("W", "M50"), ("W", "M52"), ("W", "M60"),
            ("W", "M61")) + tuple(("W", f"M{i}") for i in range(65, 75))


def fn_calls(b):
    out = []
    for lst, key in FN_PAIRS:
        row = b.menu.pair(lst, key)
        out.append({"id": f"FN-{lst}{row['pos']}", "pair": b.menu.ref(row), "fn": row["fn"], "set": "X64", "subject": 1,
                    "threshold": "0.30", "threshold_type": 1})
    return out


def parts(b):
    order = []
    for rec in b.jobs:
        if rec["part"] not in order:
            order.append(rec["part"])
    out = [{"name": "env", "family": "F0", "jobs": [], "timeout_s": 1800},
           {"name": "inj", "family": "F0", "jobs": [], "timeout_s": 3600}]
    for name in order:
        js = [r for r in b.jobs if r["part"] == name]
        est = sum(r["_est"] for r in js if r["mode"] == "matlab") + 5.0 * len(js)
        fam = js[0]["family"]
        out.append({"name": name, "family": fam, "jobs": [r["id"] for r in js],
                    "timeout_s": max(600, int(math.ceil(3 * est / 300.0)) * 300)})
    if b.profile.timing:
        calls = fn_calls(b)
        out.append({"name": "fn", "family": "fn", "jobs": [], "calls": [c["id"] for c in calls], "timeout_s": 1800})
    return out


# ------------------------------------------------------------------------------------------- the kit

def sets_json(sets, eo_sets):
    out = {}
    for name, sd in {**sets, **eo_sets}.items():
        out[name] = {"name": name, "n": sd.n, "nsub": len(sd.R), "nwin": sd.nwin, "kind": sd.kind, "field": "R",
                     "pvalues": sd.has_p, "signed": any(v < 0.0 for w in sd.R[1] for v in w),
                     "mean_shift": None if sd.shift is None else hx(sd.shift), "words_file": f"sets/{name}.json",
                     "subjects": [{"name": f"s{k:02d}", "file": f"{name}_s{k:02d}.mat"} for k in sorted(sd.R)]}
    return out


def set_words(sd):
    subjects = {}
    for k in sorted(sd.R):
        subjects[f"s{k:02d}"] = {"R": [mat(W, sd.n) for W in sd.R[k]], "P": mat(sd.P[k], sd.n) if k in sd.P else None}
    return {"name": sd.name, "n": sd.n, "nwin": sd.nwin, "order": [f"s{k:02d}" for k in sorted(sd.R)],
            "subjects": subjects}


def is_matlab_name(name):
    return (isinstance(name, str) and 0 < len(name) <= 63 and name[0].isascii() and name[0].isalpha()
            and all(ch.isascii() and (ch.isalnum() or ch == "_") for ch in name))


def object_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from object_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from object_keys(v)


def build_kit(seed, profile_name, label, outcomes=None):
    """Everything the kit holds, as {relative path: bytes}. Pure function of (seed, profile, label, outcomes)."""
    profile = PROFILES[profile_name]
    if label not in LABELS:
        raise SystemExit(f"make_input: label must be one of {LABELS}")
    menu = Menu()
    sets = build_sets(seed, profile)
    eo_sets = build_engine_only_sets(seed)
    b = Builder(seed, profile, menu, sets, eo_sets, outcomes)
    build_families(b)
    build_f14(b)
    expect = build_expect(b, menu)
    ids = [r["id"] for r in b.jobs]
    assert len(ids) == len(set(ids)), "duplicate job ids"
    assert all(r["J"] != FORBIDDEN_J for r in b.jobs)
    graphs = {}
    for rec in b.jobs:
        for key in b.contract_keys.get(rec["id"], []):
            sname, s_, w_, t_, text, r_, mode, mid = key.split("|")
            g = b.facts.graph(sname, int(s_[1:]), int(w_[1:]), int(t_[1:]), text, int(r_[1:]), mode,
                              None if mid == "-" else mid)
            graphs[key] = {k_: v for k_, v in g.items() if k_ != "max_abs"}
    min_p = {}
    for rec in b.jobs:
        if rec["mode"] == "matlab" and rec["threshold_type"] == 1 and (rec["do_random"] or rec["smallworldness"]):
            for s in rec["subjects"]:
                min_p[f"{rec['set']}|s{s}"] = b.facts.min_p(rec["set"], s, 0, None)
    contracts = {"graphs": graphs, "jobs": b.contract_keys, "min_connected_p": min_p, "raised": b.raised,
                 "si1_nanprod": {rec["id"]: 0 for rec in b.jobs
                                 if any(r["id"] == "M120" for r in rec["items"]["binary"]) and rec["mode"] == "matlab"},
                 "notes": {"K7": "symmetric input: no NaN-product pair (P2-11 section 0 K7); decided from symmetry",
                           "K8": "arm E pairs carry item_e_min = 1 in expect.json; the count is the driver's"}}
    PARTS_CACHE["parts"] = parts(b)
    for rec in b.jobs:
        for k_ in [k_ for k_ in rec if k_.startswith("_")]:
            del rec[k_]
    with open(os.path.abspath(__file__), "rb") as f:
        gen_sha = hashlib.sha256(f.read()).hexdigest()
    jobs_json = {"schema": SCHEMA, "profile": profile_name, "seed_label": label, "kit_seed": seed,
                 "generator_sha256": gen_sha, "menu": menu.menu_json(), "sets": sets_json(sets, eo_sets),
                 "jobs": b.jobs, "parts": parts_from(b), "fn_calls": fn_calls(b) if profile.timing else [],
                 "contracts": contracts}
    files = {"jobs.json": jobs_json, "expect.json": expect}
    for name, sd in {**sets, **eo_sets}.items():
        files[f"sets/{name}.json"] = set_words(sd)
    out = {}
    for path, obj in files.items():
        keys = list(object_keys(obj)) if path != "expect.json" and path != "jobs.json" else []
        bad = sorted({k_ for k_ in keys if not is_matlab_name(k_)})
        if bad:
            raise SystemExit(f"make_input: {path}: not a MATLAB identifier: {bad[:5]}")
        out[path] = json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()
    return out


def parts_from(b):
    # parts() reads _est, so it must run before the private fields are dropped; build_kit calls it afterwards, so the
    # estimate is stored on the job under a public key first.
    return PARTS_CACHE["parts"]


PARTS_CACHE = {}


def write_kit(seed, profile_name, label, out, outcomes=None):
    files = build_kit(seed, profile_name, label, outcomes)
    if os.path.lexists(out):
        raise SystemExit(f"make_input: {out} exists; refusing")
    lines = []
    for path, data in files.items():
        full = os.path.join(out, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
        lines.append((path, hashlib.sha256(data).hexdigest()))
    with open(os.path.join(out, "MANIFEST.txt"), "w") as f:
        f.write("".join(f"{h}  {p}\n" for p, h in sorted(lines)))


def main(argv):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--profile", choices=sorted(PROFILES), required=True)
    p.add_argument("--label", choices=LABELS, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--outcomes")
    args = p.parse_args(argv[1:])
    if not 0 <= args.seed < (1 << 63):
        raise SystemExit("make_input: seed must be in [0, 2^63)")
    outcomes = None
    if args.outcomes:
        with open(args.outcomes, "rb") as f:
            outcomes = json.loads(f.read())
    write_kit(args.seed, args.profile, args.label, args.out, outcomes)
    print(f"make_input: profile {args.profile} ({args.label}) written to {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
