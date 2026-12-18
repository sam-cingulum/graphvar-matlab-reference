"""Inputs for the P2-10b battery (drivers/ref_p210.m, parts inj, c9e, S1b, S1bn, exp2; workflow ref-p210b.yml).
Synthetic only, seeded, byte-identical on every run and every Python. Writes into <out>/ (default cases/p210b):
  p210_in.json, p210_in.bin, p210_manifest.txt  as tools/gen_p210.py writes them, and the same four sets (small, dyn, mixed, big: byte for
  byte the words of gen_p210.py, so run 1's case names and seeds keep their meaning), plus
  set nz     n = 16, two static subjects, the matrix rule of gen_p210.py with the shift 0.3 replaced by -0.3: v = 0.9 * (2u - 1) - 0.3, clipped
             to [-0.95, 0.95], about 70 percent of the off-diagonal entries negative (set index 4: splitmix64 seed 20261218 * 1000 + 400 + subject)
  refs.s1b   the settings of parts S1b and S1bn (thresholds, number of random networks, weight rule, the items that need negative weights)
  fmt        {off, count}: the doubles part exp2 passes to num2str (words appended after the matrices): fixed special values, values near
             rounding boundaries, 160 splitmix64 values u * 10^e with a random sign (e = -8..12, seed 20261218 * 1000 + 900), and the
             products t * 10 for the thresholds t of the file names (P2-10 section 3 / 5)
Items, labels and arms are those of gen_p210.py (imported; this file does not compute any measure).
"""
import json, math, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_p210 as G

NZ_SHIFT = -0.3


def matrix_shift(rng, n, shift):
    R = [[0.0] * n for _ in range(n)]
    for i in range(n):
        R[i][i] = 1.0
    for i in range(n):
        for j in range(i + 1, n):
            v = 0.9 * (2.0 * rng.unit() - 1.0) + shift
            v = max(-0.95, min(0.95, v))
            R[i][j] = v
            R[j][i] = v
    return R


def fmt_values():
    nan = struct.unpack(">d", bytes.fromhex("7ff8000000000000"))[0]
    v = [0.0, -0.0, 1.0, -1.0, 2.0, 10.0, 100.0, 12345.0, 99999.0, 100000.0, 123456.0, 1e10, 1e15, 1e16, 2.0 ** 53, 2.0 ** 53 + 2.0, -3.0,
         7e20, nan, math.inf, -math.inf,
         0.5, 0.25, 0.1, 0.3, 1.0 / 3.0, 2.0 / 3.0, math.pi, math.e, 0.4, 0.41, 0.4123456789, 0.99999, 0.999995, 0.9999949999, 9.99995,
         9.999949, 99.99995, 99999.5, 123456.789, 1e-5, 1.23456789e-5, 1e-10, 1.5e-300, 2.2250738585072014e-308, 1.1125369292536007e-308,
         2.220446049250313e-16, 5e-324, 1.7976931348623157e308, -0.5, -0.0001234, 0.30000000000000004, 1.0 + 2.220446049250313e-16,
         1.0 - 1.1102230246251565e-16, 0.123455, 0.123445, 1.00005, 2.00005, 10.00005, 100.000005, 0.00012345678, 1234.56789, 12345.6789,
         0.000123456789, -123.456, 1e5 + 0.5, 1e6 + 0.5, 1e-4, 1e-3, 0.001234567, 3.0000000000000004]
    rng = G.SM(20261218 * 1000 + 900)
    for _ in range(160):
        u = rng.unit()
        e = int(rng.u64() % 21) - 8
        sgn = -1.0 if rng.u64() & 1 else 1.0
        v.append(sgn * u * 10.0 ** e)
    for t in [0.05, 0.1, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.7, 0.75, 0.8, 0.9, 0.95, 1.0, 0.300001]:
        v.append(t * 10)
    return v


def main(out):
    os.makedirs(out, exist_ok=True)
    words = []
    sets = {}
    allsets = list(G.SETS) + [("nz", 16, [("nz01", 0), ("nz02", 0)])]
    for si, (name, n, subs) in enumerate(allsets):
        lst = []
        for ji, (sname, nwin) in enumerate(subs):
            rng = G.SM(20261218 * 1000 + si * 100 + ji)
            off = len(words)
            for _ in range(max(nwin, 1)):
                M = matrix_shift(rng, n, NZ_SHIFT) if name == "nz" else G.matrix(rng, n)
                words.extend(G.d2w(x) for x in G.colmajor(M))
            lst.append({"name": sname, "n": n, "nwin": nwin, "off": off})
        sets[name] = {"n": n, "subjects": lst}
    fv = fmt_values()
    fmt = {"off": len(words), "count": len(fv)}
    words.extend(G.d2w(x) for x in fv)
    q = {"J": 20261218, "sets": sets, "items": G.items(), "fmt": fmt,
         "refs": {"thresholds": [0.3, 0.5], "nRandom": 2, "randomIter": 3, "randomFunction": "randmio_und", "collide": [0.3, 0.300001],
                  "s1b": {"set": "nz", "thr": [0.7, 0.8], "nRandom": 3, "wAdj": 1, "negItems": ["C10", "C12", "C15"]}}}
    with open(os.path.join(out, "p210_in.json"), "w") as f:
        json.dump(q, f, indent=1)
    with open(os.path.join(out, "p210_in.bin"), "wb") as f:
        f.write(struct.pack(">%dQ" % len(words), *words))
    with open(os.path.join(out, "p210_manifest.txt"), "w") as f:
        f.write("words %d\n" % len(words))
        f.write("fmt values %d at word %d\n" % (fmt["count"], fmt["off"]))
        for k, v in sets.items():
            f.write("set %s n=%d subjects=%d\n" % (k, v["n"], len(v["subjects"])))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cases/p210b")
