#!/usr/bin/env python3
"""P2-08 RUN 4 TRIAL kit (tools/gen_p208_r4_trial.py): a tiny made-up kit for the run-4 trial lane (.github/workflows/trial-p208-r4.yml).

usage: python3 -I tools/gen_p208_r4_trial.py OUT_DIR

Writes OUT_DIR/p208_r4_in.json and OUT_DIR/p208_r4_in.bin (the file pair drivers/ref_p208_r4.m reads as inDir; the schema and word layout
of tools/gen_p208_r4.py, trial content) and OUT_DIR/TRIAL_EXPECT_R4.json (what tools/trial_check.py holds the trial's records against).
Deterministic; synthetic data only. The trial is never scored and never touches a registered prediction. Design: lead-inbox/
P208-RUN4-DESIGN-2026-12-21.md section 9, with ruling R34 (i): the trial's GC2 nperm values are 3, 5, 8 and 11, GC3's is 5, and no trial
job uses nperm 2, 4 or 6 (or any nperm of the real kit).

Twins: one trial job of the same shape (kind, arm, algorithm, core, switches, label class, omission, hz) for every new driver branch of the
real kit (design section 9's table): env4; collect_dir's raw bytes (hz GC1, GC2 L and N, GC3); GC2 np with core G, both switches, one
proportional threshold, and one Newman job at nperm 11 for run time; GC3 np, both algorithms; core E with doMInVIn 1 and 0 and doZh 0;
the arm-E selection (omission, prefix, prefix and omission, both algorithms) with core E; the arm-E refusal; the arm-G twins of all seven
selection jobs; B9 numeric labels (negative, non-integer, above 64, and the collision pair) through Plot_HZ.
Nothing is shared with the real kits (run 4's gen_p208_r4.py, run 3's gen_p208.py and gen_p208_conf.py): job seed J 20268208, set streams
random.Random(9208000 + sum(ord(c) * (i + 7))), case ids `tr4-`, set names `tr4_`, n 9, 11 and 13.

TRIAL_EXPECT_R4.json
  battery  'p208-r4': the step names `Trial p208-r4, part <part> ...` and the draw records `trial-draw-p208-r4-<os>-<draw>-<group>-a<n>`
  groups   a: env4 np4; b: npe4 sel4 hz4 (the workflow's two groups of parts)
  parts    per part, every record `case` the driver writes, in order: kind, error (null, or the exact identifier and top frame the record
           must carry), outputs, n (job records), blobs (only when true), as_read (only when true: an AS_READ record; for env4 its load_error
           and openfig_error are allowed), optional_if_error_of (only when set)
  EXPECT_ERROR_R4 is the expected-error table. R32: between the first trial and the real run only this table (and so TRIAL_EXPECT_R4.json)
  may change. Trial 1 (run 50755350772) set it: the refusal twins' top frame p208_select:106 (the line where the error( statement starts
  in p208_select.m e9ace068) held as first guessed, and the four B9 -hz records end in GraphVar's Plot_HZ step not finding a group file
  it named. Trial 2 (run 50756443346) passed on this table, and the real run 4 (run 50757196360) was dispatched on the same commit.
"""
import json
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_p208 as G  # noqa: E402  (block_graph, add_set, job and the word layout, as gen_p208_conf.py; gen_p208.py's bytes are pinned)

J = 20268208
KIT = 'p208_r4_in'                 # the file names drivers/ref_p208_r4.m reads (the real kit's names, trial content)
ID = 'tr4-'
SET = 'tr4_'
EXPECT_FILE = 'TRIAL_EXPECT_R4.json'
NPERM_GC2 = (3, 5, 8, 11)          # R34 (i)
NPERM_GC3 = (5,)
GROUPS = {'a': ['env4', 'np4'], 'b': ['npe4', 'sel4', 'hz4']}

# ------------------------------------------------------------------------------------------------ the expected-error table (R32: may change)
REFUSAL = {'identifier': 'GV:group:moreThanTwoLabels', 'top': 'p208_select:106'}     # trial 1 (run 50755350772): as first guessed
# trial 1: GraphVar's Plot_HZ step does not find the group file it names for these labels; AS_READ (R26), recorded, unscored
HZ_B9 = {'identifier': 'MATLAB:load:couldNotReadFile', 'top': 'GraphVar_GroupCommunity_Plot_HZ:62'}
EXPECT_ERROR_R4 = {
    ID + 'sel-three-L-E': REFUSAL,
    ID + 'sel-three-N-E': REFUSAL,
    ID + 'b9-m2-2p5-L-hz': HZ_B9,
    ID + 'b9-2p5-66-L-hz': HZ_B9,
    ID + 'b9-m2-66-L-hz': HZ_B9,
    ID + 'b9-2-2p5-L-hz': HZ_B9,
}


def npd(nperm, zh=1, mv=1, core='G'):
    return {'nperm': nperm, 'doZh': zh, 'doMInVIn': mv, 'core': core, 'negz': 0}


def lab(*runs):
    """labels in file order from (label, count) pairs"""
    out = []
    for value, count in runs:
        out += [value] * count
    return out


def write_kit(out, name, d, words):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, name + '.bin'), 'wb') as f:
        f.write(b''.join(struct.pack('>d', x) for x in words))
    with open(os.path.join(out, name + '.json'), 'w') as f:
        json.dump(d, f, sort_keys=True, separators=(',', ':'))
        f.write('\n')


def rsfor9(tag):
    return random.Random(9208000 + sum(ord(c) * (i + 7) for i, c in enumerate(tag)))


def sets():
    rs = rsfor9('tr4_g9')
    G.add_set('tr4_g9', [G.block_graph(rs, 9, 3) for _ in range(4)] + [G.block_graph(rs, 9, 2) for _ in range(4)])
    rs = rsfor9('tr4_g11')
    G.add_set('tr4_g11', [G.block_graph(rs, 11, 2) for _ in range(4)] + [G.block_graph(rs, 11, 3) for _ in range(4)])
    rs = rsfor9('tr4_g13')
    G.add_set('tr4_g13', [G.block_graph(rs, 13, 3, pin=0.7) for _ in range(4)] + [G.block_graph(rs, 13, 4, pin=0.7) for _ in range(4)])
    rs = rsfor9('tr4_pA')
    G.add_set('tr4_pA', [G.block_graph(rs, 9, 3) for _ in range(4)], 'a')
    rs = rsfor9('tr4_pB')
    G.add_set('tr4_pB', [G.block_graph(rs, 9, 2) for _ in range(3)], 'b')
    rs = rsfor9('tr4_m13')
    G.add_set('tr4_m13', [G.block_graph(rs, 13, 4) for _ in range(3)])
    rs = rsfor9('tr4_s11')
    G.add_set('tr4_s11', [G.block_graph(rs, 11, 3) for _ in range(5)] + [G.block_graph(rs, 11, 2) for _ in range(5)])


def jobs():
    j = G.job
    AB44, AB53 = lab(('A', 4), ('B', 4)), lab(('A', 5), ('B', 3))
    # ---------------------------------------------------------------- np4 (group a): GC2 core G, both switches, threshold; GC3
    j(ID + 'np-L-eq-n3', 'np4', kind='gc2', set='tr4_g9', nsub=8, algo=1, labels=AB44, np=npd(3))
    j(ID + 'np-N-uneq-n5', 'np4', kind='gc2', set='tr4_g9', nsub=8, algo=0, labels=AB53, np=npd(5))
    j(ID + 'np-L-z1v0-n8', 'np4', kind='gc2', set='tr4_g11', nsub=8, algo=1, labels=AB44, np=npd(8, 1, 0))
    j(ID + 'np-N-z0v1-n8', 'np4', kind='gc2', set='tr4_g11', nsub=8, algo=0, labels=AB44, np=npd(8, 0, 1))
    j(ID + 'np-L-z0v0-n5', 'np4', kind='gc2', set='tr4_g13', nsub=8, algo=1, labels=AB44, np=npd(5, 0, 0))
    j(ID + 'np-L-thr3-n3', 'np4', kind='gc2', set='tr4_g9', nsub=8, algo=1, labels=AB44, thr=[0.3], thrType=1, np=npd(3))
    j(ID + 'np-N-n11', 'np4', kind='gc2', set='tr4_g11', nsub=8, algo=0, labels=AB44, np=npd(11))
    for an, algo in (('L', 1), ('N', 0)):
        j(ID + 'g3-%s-n5' % an, 'np4', kind='gc3', set='tr4_pA', set2='tr4_pB', nsub=4, nsub2=3, algo=algo, np=npd(5))
    # ---------------------------------------------------------------- npe4 (group b): arm E, core E, doMInVIn 1 and 0, doZh 0
    j(ID + 'npE-L-v1-n3', 'npe4', kind='gc2', set='tr4_g9', nsub=8, algo=1, labels=AB44, arm='E', np=npd(3, core='E'))
    j(ID + 'npE-N-v1-n5', 'npe4', kind='gc2', set='tr4_g11', nsub=8, algo=0, labels=AB44, arm='E', np=npd(5, core='E'))
    j(ID + 'npE-L-z0v1-n5', 'npe4', kind='gc2', set='tr4_g9', nsub=8, algo=1, labels=AB53, arm='E', np=npd(5, 0, 1, core='E'))
    j(ID + 'npE-L-z1v0-n3', 'npe4', kind='gc2', set='tr4_g9', nsub=8, algo=1, labels=AB44, arm='E', np=npd(3, 1, 0, core='E'))
    j(ID + 'npE-N-z1v0-n3', 'npe4', kind='gc2', set='tr4_g11', nsub=8, algo=0, labels=AB44, arm='E', np=npd(3, 1, 0, core='E'))
    j(ID + 'npE-L-z0v0-n5', 'npe4', kind='gc2', set='tr4_g13', nsub=8, algo=1, labels=AB44, arm='E', np=npd(5, 0, 0, core='E'))
    # ---------------------------------------------------------------- sel4 (group b): the selection, E and G twins
    CD55 = lab(('C', 5), ('D', 5))
    sel = (('sel-miss-L', 1, CD55, [2, 7]),
           ('sel-miss-N', 0, CD55, [4]),
           ('sel-prefix-L', 1, lab(('C', 5), ('CD', 5)), []),
           ('sel-prefix-N', 0, lab(('D', 4), ('DC', 6)), []),
           ('sel-missprefix-L', 1, lab(('C', 5), ('CD', 5)), [1, 9]),
           ('sel-three-L', 1, lab(('X', 3), ('Y', 3), ('Z', 4)), []),
           ('sel-three-N', 0, lab(('C', 4), ('D', 4), ('CD', 2)), []))
    for base, algo, labels, omit in sel:
        j(ID + base + '-E', 'sel4', kind='gc2', set='tr4_s11', nsub=10, algo=algo, labels=labels, omit=omit, arm='E', np=npd(3, core='E'))
        j(ID + base + '-G', 'sel4', kind='gc2', set='tr4_s11', nsub=10, algo=algo, labels=labels, omit=omit, arm='G', np=npd(3, core='G'))
    # ---------------------------------------------------------------- hz4 (group b): raw bytes, B9 names
    j(ID + 'hz-gc1-L', 'hz4', kind='gc1', set='tr4_m13', nsub=3, algo=1, hz=1)
    j(ID + 'hz-gc2-L', 'hz4', kind='gc2', set='tr4_g9', nsub=8, algo=1, labels=AB44, hz=1, np=npd(3))
    j(ID + 'hz-gc2-N', 'hz4', kind='gc2', set='tr4_g11', nsub=8, algo=0, labels=lab(('A', 3), ('B', 5)), hz=1, np=npd(3))
    j(ID + 'hz-gc3-L', 'hz4', kind='gc3', set='tr4_pA', set2='tr4_pB', nsub=4, nsub2=3, algo=1, hz=1, np=npd(5))
    for tag, a, b in (('m2-2p5', -2, 2.5), ('2p5-66', 2.5, 66), ('m2-66', -2, 66), ('2-2p5', 2, 2.5)):
        j(ID + 'b9-%s-L' % tag, 'hz4', kind='gc2', set='tr4_g9', nsub=8, algo=1, labels=lab((a, 4), (b, 4)), hz=1, np=npd(3))


def build():
    """(kit, words) from empty state"""
    del G.W[:]
    G.sets.clear()
    del G.jobs[:]
    G.J = J
    sets()
    jobs()
    d = {'J': J, 'sets': G.sets, 'jobs': G.jobs, 'cmp': [], 'rs': [], 'env4': {'id': ID + 'env4-fig'}, 'kit': 'p208-r4-trial'}
    for jb in d['jobs']:
        assert jb['id'].startswith(ID), jb['id']
        if jb['np']:
            allowed = NPERM_GC3 if jb['kind'] == 'gc3' else NPERM_GC2
            assert jb['np']['nperm'] in allowed, (jb['id'], jb['np']['nperm'])
    for name in d['sets']:
        assert name.startswith(SET), name
    return d, list(G.W)


# ------------------------------------------------------------------------------------------------ the records the driver writes for a kit
def refused(jb):
    """an arm-E GC2 job whose in-sheet subjects carry more than two distinct labels: the driver writes its job record only (R35)"""
    if jb.get('arm') != 'E' or jb['kind'] != 'gc2':
        return False
    omit = set(jb.get('omit') or [])
    return len({repr(jb['labels'][i]) for i in range(jb['nsub']) if i + 1 not in omit}) > 2


def as_read_cases(d):
    """design section 7: env4, the -hz records of the hz probes, and the job and -hz records of the B9 jobs"""
    out = {d['env4']['id']}
    for jb in d['jobs']:
        if jb['part'] == 'hz4' and jb['hz'] == 1:
            out.add(jb['id'] + '-hz')
            if '-b9-' in jb['id']:
                out.add(jb['id'])
    return out


def rec(kind, case=None, errors=None, outputs=False, optional_if_error_of=None, blobs=False, n=None, as_read=()):
    d = {'kind': kind, 'error': (errors or {}).get(case), 'outputs': bool(outputs)}
    if n is not None:
        d['n'] = n
    if blobs and d['error'] is None:
        d['blobs'] = True
    if optional_if_error_of:
        d['optional_if_error_of'] = optional_if_error_of
    if case in as_read:
        d['as_read'] = True
    return d


def records(d, errors=None):
    """{part: {case: expected record}} for a kit (trial or real), by drivers/ref_p208_r4.m's control flow (run_chain, run_np2, run_gc3,
    hz_call, do_env4). A record after a job that stops with an expected error is optional when that job carries it."""
    errors = errors or {}
    ar = as_read_cases(d)
    parts = {p: {} for g in GROUPS.values() for p in g}
    parts['env4'][d['env4']['id']] = rec('env4', d['env4']['id'], errors, as_read=ar)
    for jb in d['jobs']:
        out = parts[jb['part']]
        jid, kind = jb['id'], jb['kind']
        n = d['sets'][jb['set']]['n']
        big = n * n > 4096
        out[jid + '-begin'] = rec('begin')
        out[jid] = rec('job', jid, errors, outputs=True, n=n, blobs=big, as_read=ar)
        if refused(jb):
            continue
        dep = jid if jid in errors else None
        if jb['hz'] == 1 and kind != 'gc3':
            out[jid + '-hz-begin'] = rec('begin', optional_if_error_of=dep)
            out[jid + '-hz'] = rec('hz', jid + '-hz', errors, optional_if_error_of=dep, as_read=ar)
        elif kind == 'gc2' and jb['np']:
            nthr = 1 if sum(jb['thr']) == 0 else len(jb['thr'])
            prev = dep
            for it in range(1, nthr + 1):
                case = '%s-np%d' % (jid, it)
                out[case + '-begin'] = rec('begin', optional_if_error_of=prev)
                out[case] = rec('np', case, errors, outputs=jb['np']['core'] == 'E', optional_if_error_of=prev, blobs=big)
                prev = case if case in errors else prev
        elif kind == 'gc3':
            n2 = d['sets'][jb['set2']]['n']
            out[jid + '-B'] = rec('job', jid + '-B', errors, outputs=True, optional_if_error_of=dep, n=n2, blobs=n2 * n2 > 4096)
            if jb['hz'] == 1:
                out[jid + '-hz-begin'] = rec('begin', optional_if_error_of=dep)
                out[jid + '-hz'] = rec('hz', jid + '-hz', errors, optional_if_error_of=dep, as_read=ar)
            else:
                out[jid + '-np-begin'] = rec('begin', optional_if_error_of=dep)
                out[jid + '-np'] = rec('np', jid + '-np', errors, outputs=jb['np']['core'] == 'E', optional_if_error_of=dep)
    return parts


def expected(d):
    parts = records(d, EXPECT_ERROR_R4)
    cases = {c for part in parts.values() for c in part}
    stray = sorted(set(EXPECT_ERROR_R4) - cases)
    assert not stray, 'EXPECT_ERROR_R4 names a case no record has: %s' % stray
    return {'battery': 'p208-r4', 'kit': 'p208-r4-trial', 'driver': 'drivers/ref_p208_r4.m', 'groups': GROUPS, 'scale': [],
            'parts': {p: parts[p] for g in GROUPS.values() for p in g}}


def main(out):
    d, words = build()
    write_kit(out, KIT, d, words)
    with open(os.path.join(out, EXPECT_FILE), 'w') as f:
        json.dump(expected(d), f, indent=1)
        f.write('\n')
    parts = {}
    for jb in d['jobs']:
        parts[jb['part']] = parts.get(jb['part'], 0) + 1
    print('p208-r4 trial: jobs %d (%s), sets %d, words %d' % (len(d['jobs']), ' '.join('%s %d' % kv for kv in parts.items()),
                                                             len(d['sets']), len(words)))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: gen_p208_r4_trial.py OUT_DIR')
    main(sys.argv[1])
