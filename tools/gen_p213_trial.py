#!/usr/bin/env python3
"""Inputs of the TRIAL of the P2-13 battery (multislice communities). All data are made up, small and never scored: the trial asks whether every step
works and every record is there. Written from the wording of the P2-13 battery design, sections 2 and 6. It computes no result.

usage: gen_p213_trial.py OUTDIR

Writes the same files with the same fields as tools/gen_p213.py: OUTDIR/p213.json, OUTDIR/<name>.bin, OUTDIR/p213_manifest.txt; and beside them, not in
the manifest, OUTDIR/TRIAL_EXPECT_P213.json for tools/trial_check.py: which cases each group must record, in which folder, and the sizes that follow from
the inputs alone. It holds no number of the method. The data rules and the
writing are those of tools/gen_p213.py, called from here; the lists of cases, their seeds and every hand-written number are this file's own.

Nothing is shared with the battery or the probe N4 (tools/p213_overlap.py): data seeds are 2001 to 2099, streams 10 * seed + r with r = 1, 2, 3, so
20011 to 20993, and every name starts with t_.
Every group of drivers/ref_p213.m has an entry: gh, sp, ms, big, side; bad (part bad, keep_b 0), overflow (part bad, keep_b above 0), unread (the
sequences of part bad). The stand-ins none, record and script all occur, script also with a plan of two levels, and keep_b takes 0, 1 and 2.
t_sp_45x2_two has more than 64 communities after its first level, so its record holds a matrix of more than 4,096 words (m1), whatever the numbers are.
"""
import array
import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gen_p213 as G  # noqa: E402

SEEDS = range(2001, 2100)
W = G.BIG
TWIN_OF = {'t_bad_one_ulp': 't_ms_30x5_x2'}             # the same windows and stream, but for one word


def sequences():
    """id, part, family, sparse, start, nodes, columns"""
    for ident, family, sparse, seed, n, whole in (('t_gh_order_10_sparse', 'order', 1, 2001, 10, 0), ('t_gh_order_10_full', 'order', 0, 2002, 10, 0),
                                                  ('t_gh_ties_12_sparse', 'ties', 1, 2003, 12, 1), ('t_gh_ties_12_full', 'ties', 0, 2004, 12, 1)):
        yield (ident, 'gh', family, sparse) + G.gh_drawn(seed, n, sparse, whole)
    yield 't_gh_read_sparse', 'gh', 'read', 1, [1, 2, 2, 1], [1, 3], [[-2.0, 2.0, 1.5, -1.0], [W, -W, 2.0, 1.0]]
    yield 't_gh_single_full', 'gh', 'single', 0, [2, 1, 3, 3, 1], [4, 2], [[0.5, -0.0, 0.25, -1.5, 0.75], [1.25, -2.0, 0.0, 0.5, 0.5]]
    yield 't_gh_own_absent_last', 'bad', 'unread', 1, [2, 1, 4, 3], [4], [[0.5, 0.0, 1.5, 0.0]]
    yield 't_gh_empty_column', 'bad', 'unread', 1, [1, 2, 2, 3], [3], [[0.0, 0.0, 0.0, 0.0]]


def sp_cases():
    """name, N, T, seed, windows, plan1, plan2, stand-in, keep_b"""
    def drawn(name, N, T, seed, density, K, singles=0, K2=0, keep=1, cut=None):
        draw = G.draws(seed)
        windows = G.weights(draw, N, T, density)
        if cut:
            windows = G.without_edges(windows, N, *cut)
        one = G.partition(draw, N * T, K, singles)
        return name, N, T, seed, windows, one, G.partition(draw, max(one), K2) if K2 else [], 'script', keep

    yield drawn('t_sp_4x3', 4, 3, 2005, 1.0, 3)
    yield drawn('t_sp_12x3_cut', 12, 3, 2006, 0.6, 6, cut=((1, 10), (0, 1)))
    yield drawn('t_sp_20x4_hashed', 20, 4, 2007, 0.5, 10, 5, keep=2)
    yield drawn('t_sp_45x2_two', 45, 2, 2008, 0.4, 60, 50, K2=6)
    yield 't_sp_16x4_real', 16, 4, 2009, G.blocks(G.draws(2009), 16, 4, 2, 0.5), [], [], 'record', 1


def ms_cases():
    """name, N, T, seed, windows, number of streams"""
    def w(N, T, seed, density, q=0, d=1.0):
        return G.weights(G.draws(seed), N, T, density, q, d)

    yield 't_ms_4x3', 4, 3, 2010, w(4, 3, 2010, 1.0), 3
    yield 't_ms_10x1', 10, 1, 2011, w(10, 1, 2011, 1.0), 3
    yield 't_ms_10x5_ones', 10, 5, 2012, w(10, 5, 2012, 0.5, 1), 3
    yield 't_ms_14x4_eighths', 14, 4, 2013, w(14, 4, 2013, 0.5, 8, 8.0), 3
    yield 't_ms_30x5_x2', 30, 5, 2014, G.scaled(w(30, 5, 2014, 0.5), 2.0), 3
    yield 't_ms_15x4_minus0', 15, 4, 2015, [array.array('d', [x if x else -0.0 for x in a]) for a in w(15, 4, 2015, 0.5)], 3
    yield 't_ms_15x6_cut2to4', 15, 6, 2016, G.without_edges(w(15, 6, 2016, 0.5), 15, (2, 14), (1, 2, 3)), 3
    yield 't_ms_20x6_blocks', 20, 6, 2017, G.blocks(G.draws(2017), 20, 6, 2, 0.5), 3


def bad_cases(ms):
    """name, N, T, seed, windows, number of streams, stand-in, keep_b"""
    yield 't_bad_few_negative', 30, 5, 2018, G.signed(2018, 'few'), 1, 'none', 0
    yield 't_bad_sum_near_zero', 30, 5, 2019, G.signed(2019, 'near0'), 1, 'none', 0
    yield 't_bad_all_negative', 30, 5, 2020, G.signed(2020, 'all'), 1, 'none', 0
    yield 't_bad_one_ulp', 30, 5, 2014, G.one_unit_more(ms['t_ms_30x5_x2'], 30), 1, 'none', 0
    yield 't_bad_directed', 12, 4, 2021, G.directed(2021, 12, 4), 1, 'none', 0
    windows = G.weights(G.draws(2022), 12, 4, 0.5)
    windows[1] = array.array('d', bytes(8 * 144))
    yield 't_bad_empty_window', 12, 4, 2022, windows, 1, 'none', 0
    yield 't_bad_12x4_cut_all', 12, 4, 2023, G.without_edges(G.weights(G.draws(2023), 12, 4, 0.5), 12, (1, 10), range(4)), 3, 'none', 0
    yield 't_bad_overflow', 12, 4, 2024, G.scaled(G.weights(G.draws(2024), 12, 4, 0.5), float(1 << 509)), 1, 'record', 1


def big_cases():
    """name, part, N, T, seed, blocks"""
    yield 't_big_40x8', 'big', 40, 8, 2025, 4
    yield 't_big_60x8', 'big', 60, 8, 2026, 4
    yield 't_side_30x12', 'side', 30, 12, 2027, 4


OWN = {'TWIN_OF': TWIN_OF, 'sequences': sequences, 'sp_cases': sp_cases, 'ms_cases': ms_cases, 'big_cases': big_cases, 'bad_cases': bad_cases}


GROUPS = {'gh': 'first', 'sp': 'first', 'ms': 'first', 'big': 'first', 'bad': 'first', 'overflow': 'late', 'unread': 'late', 'side': 'late'}


def expect(kit):
    """what tools/trial_check.py holds the records against: names and sizes of the inputs, no result"""
    size = {c['name']: c['N'] * c['T'] for c in kit['cases']}
    parts = {g: {} for g in GROUPS}
    for s in kit['gh']:
        parts['gh' if s['part'] == 'gh' else 'unread'][s['id']] = {'part': s['part'], 'nodes': s['n'], 'visits': len(s['nodes'])}
    for r in kit['runs']:
        g = r['part'] if r['part'] != 'bad' else 'overflow' if r['keep_b'] else 'bad'
        parts[g][r['id']] = {'part': r['part'], 'nodes': size[r['kit_case']], 'standin': r['standin'], 'keep_b': r['keep_b']}
    parts['sp']['t_sp_45x2_two']['blobs'] = True
    return {'battery': 'p213', 'groups': {'a': list(GROUPS)}, 'folders': GROUPS, 'parts': parts,
            'record_files': sorted({'p213_%s.jsonl' % s['part'] for g, where in GROUPS.items() if where == 'first' for s in parts[g].values()})}


def main(out):
    """gen_p213.main with this file's lists in place of the battery's, which are put back"""
    battery = {name: getattr(G, name) for name in OWN}
    try:
        for name, mine in OWN.items():
            setattr(G, name, mine)
        G.main(out)
    finally:
        for name, theirs in battery.items():
            setattr(G, name, theirs)
    out = pathlib.Path(out)
    kit = json.loads((out / 'p213.json').read_text(encoding='ascii'))
    (out / 'TRIAL_EXPECT_P213.json').write_text(json.dumps(expect(kit), separators=(',', ':')) + '\n', encoding='ascii')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
