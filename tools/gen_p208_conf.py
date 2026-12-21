#!/usr/bin/env python3
"""P2-08 confirmation kit `conf` (tools/gen_p208_conf.py): fresh inputs for two post-hoc rules found after run 1 and run 2 of the battery.

usage: python3 -I tools/gen_p208_conf.py OUT_DIR

Writes OUT_DIR/p208_conf_in.json and OUT_DIR/p208_conf_in.bin in the format of tools/gen_p208.py (same field names; the part of every job is "conf").
The pinned kit files p208_in.json and p208_in.bin come from tools/gen_p208.py and are not touched. Deterministic; synthetic data only.

What it holds (spec P2-08, section 11, part conf)
  rs   22 randsample cases: populations and seeds that no earlier case used (earlier: c in 1 2 3 4 5 8 10 12 13 30 40 41 100 268, seeds 1000 s + c).
       Confirms post-hoc rule 1 (the permutation is the stable argsort of c uniform draws) on inputs where it and spec 8.3's randperm route give different words.
  jobs 2 jobs of GraphVar's own random-network box (arm G), nRandom 4 (Louvain) and nRandom 6 (Newman), on sets that no earlier job used.
       Confirms post-hoc rule 2 (the replicates run in descending order) at nRandom >= 4, where "descending" differs from a rotation, a pairwise swap
       and every other permutation of the replicates.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_p208 as G  # noqa: E402


def main(out):
    rs = G.rsfor('cf20')
    G.add_set('cf20', [G.block_graph(rs, 20, 4) for _ in range(3)])
    rs = G.rsfor('cf24')
    G.add_set('cf24', [G.block_graph(rs, 24, 3) for _ in range(3)])
    G.job('cf-pf4-L', 'conf', set='cf20', nsub=3, algo=1, doRandom=1, nRandom=4, arm='G')
    G.job('cf-pf6-N', 'conf', set='cf24', nsub=3, algo=0, doRandom=1, nRandom=6, arm='G')
    pops = [6, 7, 9, 11, 14, 17, 25, 50, 97, 150, 267]
    cases = [{'id': 'cf-rs-c%d-s%d' % (c, s), 'c': c, 'seed': 5000 * s + c} for c in pops for s in (1, 2)]
    d = {'J': G.J, 'sets': G.sets, 'jobs': G.jobs, 'cmp': [], 'rs': cases}
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'p208_conf_in.bin'), 'wb') as f:
        f.write(b''.join(struct.pack('>d', x) for x in G.W))
    with open(os.path.join(out, 'p208_conf_in.json'), 'w') as f:
        json.dump(d, f, sort_keys=True, separators=(',', ':'))
        f.write('\n')
    print('conf: jobs %d, sets %d, words %d, rs %d' % (len(G.jobs), len(G.sets), len(G.W), len(cases)))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: gen_p208_conf.py OUT_DIR')
    main(sys.argv[1])
