#!/usr/bin/env python3
"""P2-08 RUN 4 kit (tools/gen_p208_r4.py): the inputs of the run-4 battery (.github/workflows/ref-p208-r4.yml, drivers/ref_p208_r4.m).

usage: python3 -I tools/gen_p208_r4.py OUT_DIR

Writes OUT_DIR/p208_r4_in.json and OUT_DIR/p208_r4_in.bin in the format of tools/gen_p208.py (same field names, same word layout: every
matrix entry a big-endian binary64 word, column-major), plus a field `env4` (the case id of the env4 record). It imports gen_p208 as G for
block_graph, add_set, job and the word layout, as gen_p208_conf.py does; gen_p208.py itself is not changed. Deterministic; synthetic data
only. Design: lead-inbox/P208-RUN4-DESIGN-2026-12-21.md, sections 1 to 6.

Fresh inputs (design section 1): job seed J 20262208; set streams random.Random(4208000 + sum(ord(c) * (i + 5))) per set tag (run 3 used
208000 and (i + 1)); case ids `r4-`, set names `r4_`; GC2 n 14, 16, 20; GC2 nperm 4, 7, 9, 13, 40 and the hz and B9 probes' 2 and 4; GC3
nperm 6. Nothing is shared with run 3's kits or with the run-4 trial kit (tools/trial_check.py overlap).

Parts (one workflow step each): env4 (group a), np4 (group a), npe4 (group b), sel4 (group b), hz4 (group b).
"""
import json
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_p208 as G  # noqa: E402

J = 20262208
ID = 'r4-'
SET = 'r4_'
KIT = 'p208_r4_in'


def rsfor4(tag):
    return random.Random(4208000 + sum(ord(c) * (i + 5) for i, c in enumerate(tag)))


def npd(nperm, zh=1, mv=1, core='G'):
    return {'nperm': nperm, 'doZh': zh, 'doMInVIn': mv, 'core': core, 'negz': 0}


def lab(*runs):
    """labels in file order from (label, count) pairs"""
    out = []
    for value, count in runs:
        out += [value] * count
    return out


def sets():
    rs = rsfor4('r4_g14')
    G.add_set('r4_g14', [G.block_graph(rs, 14, 3) for _ in range(6)] + [G.block_graph(rs, 14, 4) for _ in range(6)])
    rs = rsfor4('r4_g16')
    G.add_set('r4_g16', [G.block_graph(rs, 16, 2) for _ in range(5)] + [G.block_graph(rs, 16, 4) for _ in range(5)])
    rs = rsfor4('r4_g20')
    G.add_set('r4_g20', [G.block_graph(rs, 20, 3, pin=0.7) for _ in range(5)] + [G.block_graph(rs, 20, 5, pin=0.7) for _ in range(4)])
    rs = rsfor4('r4_pA')
    G.add_set('r4_pA', [G.block_graph(rs, 14, 3) for _ in range(5)], 'a')
    rs = rsfor4('r4_pB')
    G.add_set('r4_pB', [G.block_graph(rs, 14, 4) for _ in range(4)], 'b')
    rs = rsfor4('r4_m30')
    G.add_set('r4_m30', [G.block_graph(rs, 30, 5) for _ in range(3)])
    rs = rsfor4('r4_s14')
    G.add_set('r4_s14', [G.block_graph(rs, 14, 3) for _ in range(6)] + [G.block_graph(rs, 14, 4) for _ in range(6)])


def jobs():
    j = G.job
    AB66, AB84, AB55, AB54 = lab(('A', 6), ('B', 6)), lab(('A', 8), ('B', 4)), lab(('A', 5), ('B', 5)), lab(('A', 5), ('B', 4))
    # ---------------------------------------------------------------- np4 (group a, arm G, core G): rule 1 in the permutation stage (section 2)
    for an, algo in (('L', 1), ('N', 0)):
        j('r4-np-%s-eq-n4' % an, 'np4', kind='gc2', set='r4_g14', nsub=12, algo=algo, labels=AB66, np=npd(4))
    for an, algo in (('L', 1), ('N', 0)):
        j('r4-np-%s-uneq-n7' % an, 'np4', kind='gc2', set='r4_g14', nsub=12, algo=algo, labels=AB84, np=npd(7))
    j('r4-np-L-n13-z1v0', 'np4', kind='gc2', set='r4_g16', nsub=10, algo=1, labels=AB55, np=npd(13, 1, 0))
    j('r4-np-N-n13-z0v1', 'np4', kind='gc2', set='r4_g16', nsub=10, algo=0, labels=AB55, np=npd(13, 0, 1))
    for an, algo in (('L', 1), ('N', 0)):
        j('r4-np-%s-n40' % an, 'np4', kind='gc2', set='r4_g16', nsub=10, algo=algo, labels=AB55, np=npd(40))
    j('r4-np-L-g20-n7-z0v0', 'np4', kind='gc2', set='r4_g20', nsub=9, algo=1, labels=AB54, np=npd(7, 0, 0))
    j('r4-np-L-thr4-n4', 'np4', kind='gc2', set='r4_g14', nsub=12, algo=1, labels=AB66, thr=[0.4], thrType=1, np=npd(4))
    for an, algo in (('L', 1), ('N', 0)):
        j('r4-g3-%s-n6' % an, 'np4', kind='gc3', set='r4_pA', set2='r4_pB', nsub=5, nsub2=4, algo=algo, np=npd(6))
    # ---------------------------------------------------------------- npe4 (group b, arm E, core E): R11 content, doMInVIn 0 (section 3)
    j('r4-npE-L-n4-v1', 'npe4', kind='gc2', set='r4_g14', nsub=12, algo=1, labels=AB66, arm='E', np=npd(4, core='E'))
    j('r4-npE-N-n9-v1', 'npe4', kind='gc2', set='r4_g16', nsub=10, algo=0, labels=AB55, arm='E', np=npd(9, core='E'))
    j('r4-npE-L-uneq-n9-z0v1', 'npe4', kind='gc2', set='r4_g14', nsub=12, algo=1, labels=AB84, arm='E', np=npd(9, 0, 1, core='E'))
    j('r4-npE-L-n4-z1v0', 'npe4', kind='gc2', set='r4_g14', nsub=12, algo=1, labels=AB66, arm='E', np=npd(4, 1, 0, core='E'))
    j('r4-npE-N-n4-z1v0', 'npe4', kind='gc2', set='r4_g16', nsub=10, algo=0, labels=AB55, arm='E', np=npd(4, 1, 0, core='E'))
    j('r4-npE-L-g20-n7-z0v0', 'npe4', kind='gc2', set='r4_g20', nsub=9, algo=1, labels=AB54, arm='E', np=npd(7, 0, 0, core='E'))
    # ---------------------------------------------------------------- sel4 (group b): arm-E selection and its arm-G twins (section 6.1)
    sel = (('r4-sel-miss-L', 1, AB66, [3, 8]),
           ('r4-sel-miss-N', 0, AB66, [5]),
           ('r4-sel-prefix-L', 1, lab(('A', 6), ('AB', 6)), []),
           ('r4-sel-prefix-N', 0, lab(('B', 4), ('BA', 8)), []),
           ('r4-sel-missprefix-L', 1, lab(('A', 6), ('AB', 6)), [2, 11]),
           ('r4-sel-three-L', 1, lab(('A', 4), ('B', 4), ('C', 4)), []),
           ('r4-sel-three-N', 0, lab(('A', 5), ('B', 5), ('AB', 2)), []))
    for base, algo, labels, omit in sel:
        j(base + '-E', 'sel4', kind='gc2', set='r4_s14', nsub=12, algo=algo, labels=labels, omit=omit, arm='E', np=npd(4, core='E'))
        j(base + '-G', 'sel4', kind='gc2', set='r4_s14', nsub=12, algo=algo, labels=labels, omit=omit, arm='G', np=npd(4, core='G'))
    # ---------------------------------------------------------------- hz4 (group b, arm G, hz 1): Modules bytes, B9 names (section 4)
    j('r4-hz-gc1-L', 'hz4', kind='gc1', set='r4_m30', nsub=3, algo=1, hz=1)
    j('r4-hz-gc2-L', 'hz4', kind='gc2', set='r4_g14', nsub=12, algo=1, labels=AB66, hz=1, np=npd(4))
    j('r4-hz-gc2-N', 'hz4', kind='gc2', set='r4_g16', nsub=10, algo=0, labels=lab(('A', 4), ('B', 6)), hz=1, np=npd(4))
    j('r4-hz-gc3-L', 'hz4', kind='gc3', set='r4_pA', set2='r4_pB', nsub=5, nsub2=4, algo=1, hz=1, np=npd(4))
    for tag, a, b in (('m1-1p5', -1, 1.5), ('1p5-65', 1.5, 65), ('m1-65', -1, 65), ('1-1p5', 1, 1.5)):
        j('r4-b9-%s-L' % tag, 'hz4', kind='gc2', set='r4_g14', nsub=12, algo=1, labels=lab((a, 6), (b, 6)), hz=1, np=npd(2))


def build():
    del G.W[:]
    G.sets.clear()
    del G.jobs[:]
    G.J = J
    sets()
    jobs()
    d = {'J': J, 'sets': G.sets, 'jobs': G.jobs, 'cmp': [], 'rs': [], 'env4': {'id': ID + 'env4-fig'}, 'kit': 'p208-r4'}
    for jb in G.jobs:
        assert jb['id'].startswith(ID), jb['id']
    for name in G.sets:
        assert name.startswith(SET), name
    return d, list(G.W)


def write_kit(out, name, d, words):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, name + '.bin'), 'wb') as f:
        f.write(b''.join(struct.pack('>d', x) for x in words))
    with open(os.path.join(out, name + '.json'), 'w') as f:
        json.dump(d, f, sort_keys=True, separators=(',', ':'))
        f.write('\n')


def main(out):
    d, words = build()
    write_kit(out, KIT, d, words)
    parts = {}
    for jb in d['jobs']:
        parts[jb['part']] = parts.get(jb['part'], 0) + 1
    print('p208-r4: jobs %d (%s), sets %d, words %d' % (len(d['jobs']), ' '.join('%s %d' % kv for kv in parts.items()), len(d['sets']),
                                                       len(words)))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: gen_p208_r4.py OUT_DIR')
    main(sys.argv[1])
