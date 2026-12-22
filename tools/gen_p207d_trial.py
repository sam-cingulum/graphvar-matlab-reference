"""Trial inputs for the battery ref-p207d. Same seven files, same format, same builders as tools/gen_p207d.py; no input is shared with it:
other seeds (280001 to 280099), other sizes for the drawn matrices, other words for the fixed ones. The trial is never scored.

usage: python3 -I -B tools/gen_p207d_trial.py OUTDIR
The matrices are dealt over the three inv files and the graphs over the four mfpt files, so that every step of the workflow has something to do. Two cases have 70 nodes.
One matrix has 410 rows and one graph 420 nodes: large input files and large outputs, time and memory are tried here first.
Inputs only: no predicted value and no expected result is in this file or in what it writes.
"""
import math, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_p207d as K  # noqa: E402

A6 = [('3ffdd5592e1763ae', '3cddd5592e1763af'), ('3ff1c04b9d68a1e5', '3fe299a15d727a5c', '3c81c04b9d68a1e5')]


def inv_cases():
    S = []
    add = lambda g, nm, n, sd, f: S.append((g, nm, n, sd, f))
    for q, (g, n) in enumerate((g, n) for g, ns in (("A1", (21, 22)), ("A2", (49, 57)), ("A3", (43, 44)), ("A4", (47, 53)), ("A5", (59, 60))) for n in ns):
        add(g, "t_g%d" % n, n, 280001 + q, lambda r, n=n: K.gauss(r, n))
    for d in A6:
        add("A6", "t_perm%d" % len(d), len(d), None, lambda r, d=d: K.perm([K.unhx(x) for x in d]))
    add("A7", "t_near40", 40, 280013, lambda r: K.near(r, 40))
    add("A8", "t_nan11", 11, 280014, lambda r: K.one_entry(r, 11, math.nan))
    add("A9", "t_piv2", 2, None, lambda r: K.perm([2.0, 3e-311]))
    add("A10", "t_sym13", 13, 280015, lambda r: K.symm(r, 13))
    add("A5", "t_g70", 70, 280016, lambda r: K.gauss(r, 70))
    add("A5", "t_g410", 410, 280041, lambda r: K.gauss(r, 410))
    return S


def mfpt_cases():
    S = []
    add = lambda g, nm, n, sd, f: S.append((g, nm, n, sd, f))
    add("B1", "t_ratio4_1", 4, None, lambda r: K.ratio(4, 2.0 ** -50))
    add("B1", "t_ratio4_2", 4, None, lambda r: K.ratio(4, 2.0 ** -55))
    add("C1", "t_dir37", 37, 280021, lambda r: K.dirw(r, 37, 0.3))
    add("C2", "t_ring60", 60, 280022, lambda r: K.dring(r, 60))
    add("C3", "t_copy10", 10, 280023, lambda r: K.copies(K.und(r, 5, 0.7), 5, 2))
    add("C4", "t_bin44", 44, 280024, lambda r: K.und(r, 44, 0.3, True))
    add("C5", "t_src9", 9, 280025, lambda r: K.sources(r, 9, 2, False, 0.4))
    add("C6", "t_neg14", 14, 280026, lambda r: K.signed(r, 14))
    add("C7", "t_few7", 7, None, lambda r: K.edges(7, ((1, 2), (2, 3), (3, 1), (3, 5), (5, 6), (6, 7), (7, 1), (6, 2))))
    add("C8", "t_self2", 2, None, lambda r: K.rows((1, 3), (2, 2)))
    add("C9", "t_bal4", 4, 280034, lambda r: K.balance(r, 4, 13))
    add("C10", "t_path45", 45, 280027, lambda r: K.family("path", 45, r))
    add("C4", "t_wei70", 70, 280028, lambda r: K.und(r, 70, 0.3))
    add("C1", "t_dir420", 420, 280042, lambda r: K.dirw(r, 420, 0.3))
    return S


def main(out):
    os.makedirs(out, exist_ok=True)
    for part, key, a, cases, files in (("inv", "mats", "A", inv_cases(), 3), ("mfpt", "graphs", "W", mfpt_cases(), 4)):
        D = [K.make(c, a) for c in cases]
        for k in range(files):
            K.write(out, "%s%d" % (part, k + 1), key, D[k::files])


if __name__ == "__main__":
    main(sys.argv[1])
