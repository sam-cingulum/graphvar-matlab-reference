"""Inputs of the battery ref-p207n: directed graphs for the mean first passage time.

usage: python3 -I -B tools/gen_p207n.py SEED OUTDIR
  SEED        a text without a slash
Writes the same files as tools/gen_p207mf.py: OUTDIR/bNN/p207d_mfpt1.json, OUTDIR/blocks.txt and OUTDIR/keep.txt, here empty; prints the same lines.
Everything is made up. Each graph has its own random.Random("p207n/SEED/NAME"). Only random(), whole-number draws, + - *, literals and ldexp make the
numbers, so the files are byte-identical on every machine. Rows and columns count from 1 in the tables; W(i, j) is the weight of the edge from i to j.
"""
import os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_p207mf as K  # noqa: E402


# ---- graphs, column by column ----
def ringed(r, n, p, minus=(), put=()):
    """a ring through all nodes in their order and each other edge with probability p, weights 0.1 to 1; the rows of minus with the other sign;
    then the entries of put, (row, column, value), in their order"""
    W = [0.0] * (n * n)
    for i in range(n):
        for j in range(n):
            if i != j and (j == (i + 1) % n or r.random() < p):
                x = 0.1 + 0.9 * r.random()
                W[i + j * n] = -x if i + 1 in minus else x
    for i, j, x in put:
        W[i - 1 + (j - 1) * n] = x
    return W


def tailed(r, n, edges, put=()):
    """each node but the last four has one edge of weight 1, into the last four by turns; among the last four the listed edges, nodes 1 to 4"""
    s, W = n - 4, [0.0] * (n * n)
    for i in range(s):
        for j in range(4):
            if (i + j) % 4 == 0:
                W[i + (s + j) * n] = 1.0
    for i, j, x in edges:
        W[s + i - 1 + (s + j - 1) * n] = x
    for i, j, x in put:
        W[i - 1 + (j - 1) * n] = x
    return W


def turned(r, n, c, d):
    """core of tools/gen_p207mf.py with its nodes in reverse order"""
    return K.core(r, n, c, d)[::-1]


GRAPHS = {"ringed": ringed, "tailed": tailed, "turned": turned, "listed": K.listed}


# ---- lists of single entries ----
def marks(n, last=()):
    """-0 at the rows 129, 130, 257, 258, 385 and 386 that exist, each in two columns, the second with -0.25 in row 5; three columns with -0 at 1 and 129,
    at 4, at 129 and 130; -0 at the rows of last in the last column"""
    L, j = [], 4
    for i in (129, 130, 257, 258, 385, 386):
        if i <= n:
            L += [(i, j, -0.0), (i, j + 2, -0.0), (5, j + 2, -0.25)]
            j += 4
    L += [(1, j, -0.0), (129, j, -0.0), (4, j + 2, -0.0)]
    if n >= 130:
        L += [(129, j + 4, -0.0), (130, j + 4, -0.0)]
    return L + end(n, *last)


def end(n, *rows):
    """-0 in the last column"""
    return [(i, n, -0.0) for i in rows]


def below(minus, *columns):
    """for each (column, row, more): -0 at that row, -0.5 at the rows of minus above it, then the entries (row, value) of more"""
    L = []
    for j, i, *more in columns:
        L += [(a, j, -0.5) for a in minus if a < i] + [(i, j, -0.0)] + [(a, j, x) for a, x in more]
    return L


# ---- the table: (kind, n, parameters ...); a graph's number is its place, from 1; a new line goes to the end ----
P = 0.15
M1, M2, M3 = (2, 4, 8), (2, 4, 129), (2, 4, 129, 257)
TABLE = [("ringed", n, P, (), marks(n, last)) for n, last in (
    (129, ()), (130, ()), (131, (9, 131)), (136, ()), (144, ()), (153, (10, 137)), (160, ()), (168, ()), (257, (9, 136)), (258, ()), (259, (11, 138)),
    (300, ()), (385, (10, 264)), (386, ()), (451, (9, 265)), (500, ()))]
TABLE += [("ringed", n, P, (), end(n, *rows)) for n, rows in ((33, (8,)), (33, (9, 10)), (47, (8,)), (47, (10,)), (33, (11, 20)))]
TABLE += [("ringed", 301, P, (), marks(301, last)) for last in ((8,), (131, 137))]
TABLE += [
    ("tailed", 129, ((4, 4, 0.15303516301365), (1, 4, 0.4784846923175633), (4, 1, 0.19589180477800533), (1, 1, 0.6749452185935662),
                     (2, 1, 0.738565751804817), (2, 2, 0.4697270843462025), (3, 2, 0.21355110448464432), (2, 3, 0.9526452990641294)), ((129, 127, -0.0),)),
    ("tailed", 129, ((4, 4, 0.5208175583284833), (1, 4, 0.4984119525839985), (2, 4, 0.20207279632456332), (4, 1, 0.7126243821006744),
                     (1, 1, 0.7413602659597637), (3, 2, 0.996714476357621), (2, 3, -0.21377553115676484), (3, 3, 0.752231022468406)), ((129, 128, -0.0),)),
]
TABLE += [("ringed", n, P, (), end(n, i)) for n in (13, 21, 31) for i in (8, 9, 10, 11)]
TABLE += [
    ("ringed", 35, P, M1, below(M1, (6, 2), (8, 2, (1, -0.0)), (10, 4), (35, 8))),
    ("ringed", 140, P, M2, below(M2, (6, 2), (8, 4), (10, 129), (12, 129, (4, 0.25)), (14, 130), (16, 130, (129, 0.0)), (140, 4))),
    ("ringed", 300, P, M3, below(M3, (6, 2), (8, 4), (10, 129), (12, 129, (4, 0.25)), (14, 130), (16, 130, (129, 0.0)), (18, 257), (20, 257, (4, 0.25)),
                                 (22, 258), (24, 258, (257, 0.0)), (300, 129))),
]
TABLE += [("turned", 12, 2, 0.3), ("turned", 80, 2, 0.3)]
TABLE += [      # listed: "from to weight, ..."
    ("listed", 4, "2 1 -1, 4 1 -1, 4 2 -1, 4 3 -1, 1 4 -1, 3 4 1"),
    ("listed", 5, "3 1 -1, 4 1 -2, 4 2 1, 5 2 2, 1 3 1, 2 4 -1"),
    ("listed", 5, "3 1 -1, 4 1 -2, 4 2 1, 5 2 2, 1 3 1, 5 3 -1, 2 4 -1"),
    ("listed", 7, "3 1 2, 6 1 2, 7 1 -1, 6 2 -2, 2 3 2, 7 3 2, 5 4 2, 6 4 -1, 7 4 -1, 1 5 1, 4 5 -1, 6 5 -1, 2 6 2, 7 6 -1"),
    ("listed", 8, "5 1 2, 8 2 -1, 1 3 -1, 5 3 2, 6 3 1, 8 3 -1, 6 4 1, 7 4 -2, 8 4 1, 2 5 2, 8 5 2, 2 6 1, 5 6 2, 1 7 -1, 3 7 1, 4 7 -1, 6 7 2, 8 7 1, "
        "5 8 1, 6 8 1"),
    ("listed", 8, "5 1 2, 8 2 -1, 1 3 -1, 4 3 1, 5 3 2, 8 3 -1, 2 4 1, 5 4 2, 2 5 2, 8 5 2, 4 6 1, 7 6 -2, 8 6 1, 1 7 -1, 3 7 1, 4 7 2, 6 7 -1, 8 7 1, "
        "4 8 1, 5 8 1"),
    ("listed", 8, "2 1 -1, 4 1 1, 6 1 -1, 8 1 -1, 3 2 -1, 2 3 -1, 2 4 2, 5 4 -1, 6 4 -1, 2 5 2, 3 5 2, 4 6 -1, 2 7 -1, 3 7 1, 4 7 2, 6 7 1, 8 7 2, 1 8 1, "
        "3 8 2, 4 8 -1, 5 8 -1, 7 8 -1"),
    ("listed", 8, "2 1 -1, 4 1 1, 6 1 -1, 8 1 -1, 3 2 -1, 2 3 -1, 2 4 2, 5 4 -1, 6 4 -1, 2 5 2, 3 5 2, 4 6 -1, 2 7 -1, 3 7 1, 4 7 2, 6 7 1, 8 7 2, 1 8 2, "
        "3 8 2, 4 8 -1, 5 8 -1, 7 8 -1"),
    ("listed", 19, "19 1 1, 19 2 -1, 19 3 -1, 19 4 1, 19 6 -1, 19 8 1, 19 10 -1, 19 12 -1, 19 14 1, 19 15 -1, 19 16 1, 19 17 1, 19 18 1, 1 19 -1, 2 19 1, "
        "3 19 -1, 4 19 1, 5 19 1, 6 19 1, 7 19 -1, 8 19 1, 9 19 1, 10 19 1, 11 19 1, 12 19 -1, 13 19 -1, 14 19 -1, 15 19 -1, 16 19 -1, "
        "17 19 -1, 18 19 1"),
]
TABLE += [("ringed", n, P, (), end(n, i)) for n, rows in ((33, (12, 16, 20, 32)), (131, (64, 128)), (301, (132, 137, 200, 300))) for i in rows]
TABLE += [("ringed", 301, P, (), [(i, 4 + 2 * k, -0.0) for k, i in enumerate((131, 132, 135, 136, 192, 256, 259, 260, 264, 300))])]


def cases():
    """as cases of tools/gen_p207mf.py"""
    return [("n%04d" % (k + 1), k + 1, "mfpt1", kind, n, par, ()) for k, (kind, n, *par) in enumerate(TABLE)]


def make(seed, case):
    """the n x n words of a graph, column-major"""
    name, _, _, kind, n, par, _ = case
    W = GRAPHS[kind](random.Random("p207n/%s/%s" % (seed, name)), n, *par)
    if len(W) != n * n:
        raise ValueError(name)
    return W


def write(seed, out):
    """returns (graphs, blocks, bytes of the largest file)"""
    if "/" in seed or not seed:
        raise ValueError("seed")
    C, most = cases(), 0
    B = K.blocks("m", C)
    os.makedirs(out)
    for k, (sort, cs) in enumerate(B):
        b = os.path.join(out, "b%02d" % (k + 1))
        os.mkdir(b)
        p = os.path.join(b, "p207d_%s.json" % sort)
        with open(p, "w", newline="\n") as f:
            f.write('{"%s":[' % K.KEY[sort][0] + ",".join(K.text(sort, c, make(seed, c)) for c in cs) + "]}")
        most = max(most, os.path.getsize(p))
    if most > K.LIMIT:
        raise ValueError("a file of %d bytes" % most)
    with open(os.path.join(out, "blocks.txt"), "w", newline="\n") as f:
        f.writelines("b%02d\n" % (k + 1) for k in range(len(B)))
    with open(os.path.join(out, "keep.txt"), "w", newline="\n"):
        pass
    return len(C), len(B), most


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    n, b, most = write(*argv)
    print("cases %d\nblocks %d\ngroups %d\nlargest %d\nkit %s" % (n, b, -(-b // K.GROUP), most, K.digest(argv[1])))


if __name__ == "__main__":
    main(sys.argv[1:])
