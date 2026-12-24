"""Inputs of the battery ref-p207u: made-up undirected graphs for the mean first passage time, networks in which every node has the same number of neighbours.

usage: python3 -I -B tools/gen_p207u.py SEED OUTDIR
  SEED        a text without a slash
Writes the same files as tools/gen_p207t.py and prints the same lines.
Everything is made up. Each network has its own random.Random("p207u/SEED/N/K/NUMBER"), where N is its number of nodes, K the number of distances in it and
NUMBER the number of the draw. Only whole-number draws and shuffles make the numbers, and every weight is 1, so the files are byte-identical on every machine.
Rows and columns count from 1 in the tables; W(i, j) is the weight of the edge from i to j. The networks stand in TABLE, once, in the order of N and then NUMBER.
"""
import hashlib, os, random, struct, sys

LIMIT = 33_000_000                       # bytes of one input file
GROUP, MAX_BLOCKS = 4, 96                # blocks in a group; blocks in all
WORK = 2_350_000_000                     # the most that the cubes of the sizes in a group may add up to
SORT = "mfpt1"
KEY = {SORT: ("graphs", "W")}


# ---- the networks ----
def regular(r, n, k):
    """undirected, every weight 1, every node with the same number of neighbours: k distances drawn from 1 to n // 2, and every node joined to the nodes at these
    distances along a ring that goes through all nodes in a drawn order. The draws are repeated until the distances and n have no common divisor but 1, so that
    the network is connected"""
    while True:
        d = list(range(1, n // 2 + 1))
        r.shuffle(d)
        d = d[:k]
        g = n
        for x in d:
            while x:
                g, x = x, g % x
        if g == 1:
            break
    ring = list(range(n))
    r.shuffle(ring)
    W = [0.0] * (n * n)
    for x in d:
        for a in range(n):
            i, j = ring[a], ring[(a + x) % n]
            W[i + j * n] = 1.0
            W[j + i * n] = 1.0
    return W


# ---- the table: the networks, as (N, K, NUMBER) ----
TABLE = [
    (100, 10, 55),
    (100, 10, 419),
    (100, 10, 1110),
    (100, 10, 2465),
    (100, 10, 2532),
    (100, 10, 2924),
    (100, 10, 2979),
    (268, 40, 19),
    (268, 40, 128),
    (268, 40, 238),
    (268, 40, 420),
    (268, 40, 588),
    (379, 1, 1),
    (379, 1, 4),
    (454, 60, 189),
    (454, 60, 261),
]


def text_seed(seed, n, k, number):
    """the text that seeds one network"""
    return "p207u/%s/%d/%d/%d" % (seed, n, k, number)


def cases(seed):
    """(name, number in the list, sort, kind, N, [K, NUMBER], files kept): the case of a network, named u0001 on in the order of TABLE"""
    return [("u%04d" % (q + 1), q + 1, SORT, "regular", n, [k, number], ()) for q, (n, k, number) in enumerate(TABLE)]


def make(seed, case):
    """the n x n words of a network, column-major"""
    n, (k, number) = case[4], case[5]
    W = regular(random.Random(text_seed(seed, n, k, number)), n, k)
    if len(W) != n * n:
        raise ValueError(case[0])
    return W


# ---- the files ----
def text(case, X):
    return '{"name":"%s","n":%d,"%s":["%s"]}' % (case[0], case[4], KEY[SORT][1], struct.pack(">%dd" % len(X), *X).hex(" ", 8).replace(" ", '","'))


def length(case):
    """the bytes of the text of a case"""
    return len(text(case, [0.0])) + 19 * (case[4] ** 2 - 1) + 1


def fill(C):
    """[(sort, [case, ...])]: the cases in their order, a new file where the next case would not fit in LIMIT bytes"""
    B, size = [], LIMIT
    for c in C:
        if not B or size + length(c) > LIMIT:
            B.append((SORT, []))
            size = 20
        B[-1][1].append(c)
        size += length(c)
    if len(B) > MAX_BLOCKS:
        raise ValueError("%d blocks" % len(B))
    return B


def blocks(C):
    """as fill; but if the n^3 in a group of blocks add up to more than WORK, then no block gets more than its share of WORK"""
    B = fill(C)
    if all(sum(c[4] ** 3 for _, cs in B[k:k + GROUP] for c in cs) <= WORK for k in range(0, len(B), GROUP)):
        return B
    runs, work = [], WORK
    for c in C:
        if work + c[4] ** 3 > WORK // GROUP:
            runs.append([])
            work = 0
        runs[-1].append(c)
        work += c[4] ** 3
    return [b for run in runs for b in fill(run)]


def digest(out):
    """sha256 over the lines "sha256  path" of all files, sorted by path"""
    L = []
    for d, _, fs in os.walk(out):
        for f in fs:
            p = os.path.join(d, f)
            h = hashlib.sha256()
            with open(p, "rb") as g:
                while b := g.read(1 << 20):
                    h.update(b)
            L.append((os.path.relpath(p, out), h.hexdigest()))
    return hashlib.sha256("".join("%s  %s\n" % (h, p) for p, h in sorted(L)).encode()).hexdigest()


def write(seed, out):
    """returns (cases, blocks, bytes of the largest file)"""
    if "/" in seed or not seed:
        raise ValueError("seed")
    C, most = cases(seed), 0
    B = blocks(C)
    os.makedirs(out)
    for k, (sort, cs) in enumerate(B):
        b = os.path.join(out, "b%02d" % (k + 1))
        os.mkdir(b)
        p = os.path.join(b, "p207d_%s.json" % sort)
        with open(p, "w", newline="\n") as f:
            f.write('{"%s":[' % KEY[sort][0] + ",".join(text(c, make(seed, c)) for c in cs) + "]}")
        most = max(most, os.path.getsize(p))
    if most > LIMIT:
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
    print("cases %d\nblocks %d\ngroups %d\nlargest %d\nkit %s" % (n, b, -(-b // GROUP), most, digest(argv[1])))


if __name__ == "__main__":
    main(sys.argv[1:])
