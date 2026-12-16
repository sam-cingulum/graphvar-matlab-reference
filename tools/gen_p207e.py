"""Inputs for P2-07 battery E (drivers/ref_p207e.m): the `exp` probe battery. Synthetic only, seeded, byte-identical on every run and every Python.
Writes into <out>/ (default cases/p207e):
  p207e_win.json   an index: sets {"name","off","len"}
  p207e_win.bin    the words: concatenated big-endian binary64 (raw 64-bit patterns)
The bisection and the grid scans of the driver need no input file: their bounds are constants of the driver.
Sets (all in both signs unless the name says otherwise):
  w1-halfln2     +-2048 words around 0.5 ln2 (3fd62e42fefa39ef)
  w2-cuts        +-64 words around the words where fdlibm's high-word tests cut (3fd62e42/43, 3ff0a2b1/2, 3e300000, 40862e41/42/43),
                 +-256 around the overflow and underflow limits, +-64 around 1.0 and 2^-28
  w3-kswitch     the words where the reduction count k = int(invln2 * x + 0.5) steps from k-1 to k (k = 2..1075), and the double nearest
                 (k - 0.5) ln2: +-1024 words for k = 2..60, +-32 words for k = 61..1075
  w4-near        uniform words in [0.30, 0.40], 100,000 per sign
  w5-reduce1     uniform words in [0.40, 1.04], 50,000 per sign
  w6-tail        a grid of 4,000 values in [708.0, 745.2] and 20,000 uniform words in [700, 745.2], both signs; 5,000 uniform words in
                 [709.0, 709.79], both signs
Random words come from splitmix64, not from Python's random module, so the files never depend on the Python version.
"""
import json, os, struct, sys
from decimal import Decimal, getcontext

M64 = (1 << 64) - 1
getcontext().prec = 60
LN2 = Decimal("0.693147180559945309417232121458176568075500134360255254120680009")
INVLN2 = 1.44269504088896338700e+00


class SM:
    """splitmix64"""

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

    def uni(self, lo, hi):
        return lo + (hi - lo) * self.unit()


def w2d(w):
    return struct.unpack(">d", struct.pack(">Q", w & M64))[0]


def d2w(x):
    return struct.unpack(">Q", struct.pack(">d", x))[0]


def dec2w(v):
    """the word of the double nearest to a Decimal (positive)"""
    return d2w(float(v))


def kswitch_word(k):
    """the first positive word whose int(INVLN2 * x + 0.5) is at least k (the function is monotone in the word)"""
    lo = d2w(0.3)
    hi = d2w(800.0)
    while hi - lo > 1:
        mid = (lo + hi) >> 1
        if int(INVLN2 * w2d(mid) + 0.5) >= k:
            hi = mid
        else:
            lo = mid
    return hi


def window(c, r):
    return [c + d for d in range(-r, r + 1)]


def both_signs(ws):
    out = []
    for w in ws:
        out.append(w & ((1 << 63) - 1))
    for w in ws:
        out.append((w & ((1 << 63) - 1)) | (1 << 63))
    return out


def win_sets():
    S = []
    S.append(("w1-halfln2", both_signs(window(0x3FD62E42FEFA39EF, 2048))))
    cuts = []
    for h in (0x3FD62E42, 0x3FF0A2B2, 0x3E300000, 0x40862E42):
        cuts += window((h << 32) - 1, 64)
        cuts += window((h << 32) + 0xFFFFFFFF, 64)
    cuts += window(d2w(709.782712893383973096), 256)
    cuts += window(d2w(745.133219101941108420), 256)
    cuts += window(d2w(1.0), 64)
    cuts += window(d2w(2.0 ** -28), 64)
    cuts += window(d2w(0.5 * 0.6931471805599453), 64)
    cuts += window(d2w(1.5 * 0.6931471805599453), 64)
    S.append(("w2-cuts", both_signs(sorted(set(cuts)))))
    ks = set()
    for k in range(2, 1076):
        r = 1024 if k <= 60 else 32
        sw = kswitch_word(k)
        nw = dec2w((Decimal(k) - Decimal("0.5")) * LN2)
        ks.update(window(sw, r))
        ks.update(window(nw, r))
    S.append(("w3-kswitch", both_signs(sorted(ks))))
    rg = SM(20751)
    S.append(("w4-near", [(d2w(rg.uni(0.30, 0.40)) | (s << 63)) for s in (0, 1) for _ in range(100000)]))
    rg = SM(20752)
    S.append(("w5-reduce1", [(d2w(rg.uni(0.40, 1.04)) | (s << 63)) for s in (0, 1) for _ in range(50000)]))
    rg = SM(20753)
    ws = []
    for s in (0, 1):
        for i in range(4000):
            ws.append(d2w(708.0 + (745.2 - 708.0) * (i / 3999.0)) | (s << 63))
        for _ in range(20000):
            ws.append(d2w(rg.uni(700.0, 745.2)) | (s << 63))
        for _ in range(5000):
            ws.append(d2w(rg.uni(709.0, 709.79)) | (s << 63))
    S.append(("w6-tail", ws))
    return S


def main(out):
    os.makedirs(out, exist_ok=True)
    words = []
    sets = []
    for name, ws in win_sets():
        sets.append({"name": name, "off": len(words), "len": len(ws)})
        words.extend(w & M64 for w in ws)
    with open(os.path.join(out, "p207e_win.bin"), "wb") as f:
        f.write(b"".join(struct.pack(">Q", w) for w in words))
    with open(os.path.join(out, "p207e_win.json"), "w") as f:
        json.dump({"sets": sets, "total": len(words)}, f, indent=1)
        f.write("\n")
    print("p207e_win: %d sets, %d words" % (len(sets), len(words)))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cases/p207e")
