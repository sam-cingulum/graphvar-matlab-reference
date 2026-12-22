#!/usr/bin/env python3
"""P2-08 RUN 5 TRIAL kit (tools/gen_p208_run5_trial.py): a tiny made-up kit for the run-5 trial lane (.github/workflows/trial-p208-run5.yml).

usage: python3 -I tools/gen_p208_run5_trial.py OUT_DIR

Writes OUT_DIR/p208_run5_in.json and OUT_DIR/p208_run5_in.bin (the file pair drivers/ref_p208_run5.m reads as inDir; the schema and word
layout of tools/gen_p208_run5.py, trial content) and OUT_DIR/TRIAL_EXPECT_RUN5.json (what tools/trial_check.py holds the trial's records
against). Deterministic; synthetic data only; the JSON is written with allow_nan=False. The trial is never scored and never touches a
registered prediction. Design: lead-inbox/P208-RUN5-DESIGN-2026-12-22.md section 8, with rulings R75 (1) and R80.

Twins: one trial job of the same shape for every new driver branch of the real kit (design section 8's table): the engine core at doZh 0
(GC2 and GC3, both algorithms, doMInVIn 0 and 1, equal and unequal groups); an edge-less group inside a permutation and at gamma 1000; the
numeric labels in arm E (selection, order, file names) and in arm G (Plot_HZ), NaN, Inf and a mixed column; the Modules text (GC1 and GC3);
the window after its startup (env5).
Nothing is shared with a real kit: job seed J 20267508, set streams random.Random(9508000 + sum(ord(c) * (i + 13))), case ids `trl5-`, set
names `trl5_`, n 7 to 13, nperm 3, 5 and 8 (the real kit has 2 and 15).

TRIAL_EXPECT_RUN5.json
  battery   'p208-run5': the step names `Trial p208-run5, part <part> ...`, the draw records `trial-draw-p208-run5-<os>-<draw>-<group>-a<n>`
  groups    a: rz5 env5; b: lab5 md5 (the workflow's two groups of parts)
  harness_code   the files whose functions are the harness's own: an error raised in one of them is never an allowed GraphVar error
  parts     per part, every record `case` the driver writes, in order: kind, error (null, or the exact identifier and top frame the record
            must carry), outputs, n (job records), optional_if_error_of and nested (only when set), and, only when true:
            as_read    recorded as MATLAB wrote it, unscored
            any_error  (R80 (2); as_read records only: lab5 arm G, the rz5 b1 arm-G twins, env5) the outcome is not known yet, so a
                       GraphVar error is allowed and listed; a harness error is not
            may_fail   (env5 only) a missing or failed record does not decide the verdict (design section 8)
  THE OUTCOME TABLE is EXPECT_ERROR_RUN5, EXPECT_STOP_RUN5 and EXPECT_NESTED_RUN5 below. Between the first trial and the real run only this table (and so
  TRIAL_EXPECT_RUN5.json) may change. After trial 1 every any_error case of lab5 and rz5 gets its exact outcome here, so the trial that
  clears the real run has any_error on env5 only.
"""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_p208_run5 as R5  # noqa: E402  (its helpers only: lab, npd, block_graph_lab, numeric_job, write_kit; its bytes are pinned)

R5.load_gen(HERE)
G = R5.G                           # tools/gen_p208.py: block_graph, add_set, job and the word layout
lab, npd = R5.lab, R5.npd

J = 20267508
KIT = 'p208_run5_in'               # the file names drivers/ref_p208_run5.m reads (the real kit's names, trial content)
ID = 'trl5-'
SET = 'trl5_'
ENV5 = ID + 'env5-start'
EXPECT_FILE = 'TRIAL_EXPECT_RUN5.json'
NPERM = (3, 5, 8)
GROUPS = {'a': ['rz5', 'env5'], 'b': ['lab5', 'md5']}
HARNESS_CODE = ['drivers/ref_p208_run5.m', 'drivers/p208run5/common']
B1_ZERO = 3                        # the 1-based position of the one edge-less subject of trl5_e13 (design section 8's search order: 3, 2, 4, 5)

# ------------------------------------------------------------------------------------------------ the outcome table (the only part that may change)
# case -> {'identifier': ..., 'top': ...}: the record carries exactly this error; case -> None: the record carries no error (known, exact).
# A case that is not here has no error, except the any_error cases (see any_error_cases), whose outcome trial 1 will show.
# Trial 1 (run 50951324076, on 650982b): the same outcome in every approved draw. The numeric-label -hz records end in GraphVar's own plot
# step, which looks for a group file it did not write under that name (as run 4's B9 records); NaN and the mixed column load theirs.
HZ_FILE = {'identifier': 'MATLAB:load:couldNotReadFile', 'top': 'GraphVar_GroupCommunity_Plot_HZ:62'}
EXPECT_ERROR_RUN5 = {
    ID + 'rz-b1-L-n8-v1-G': None,
    ID + 'rz-b1-L-n8-v1-G-np1': {'identifier': 'MATLAB:unassignedOutputs', 'top': 'p208_call:25'},
    ID + 'rz-b1-L-g1000-n3-v0-G': {'identifier': 'MATLAB:unassignedOutputs', 'top': 'p208_call:61'},
    ID + 'rz-b1-L-g1000-n3-v0-G-np1': None,      # absent: its job ends in the error above
    ID + 'lab-0-m0-4-G': None,
    ID + 'lab-0-m0-4-G-hz': HZ_FILE,
    ID + 'lab-2-2p0000003-G': None,
    ID + 'lab-2-2p0000003-G-hz': HZ_FILE,
    ID + 'lab-3em6-5-G': None,
    ID + 'lab-3em6-5-G-hz': HZ_FILE,
    ID + 'lab-m2p5-6-G': None,
    ID + 'lab-m2p5-6-G-hz': HZ_FILE,
    ID + 'lab-12-4-G': None,
    ID + 'lab-12-4-G-hz': HZ_FILE,
    ID + 'lab-400-5-G': None,
    ID + 'lab-400-5-G-hz': HZ_FILE,
    ID + 'lab-nan-4-G': None,
    ID + 'lab-nan-4-G-hz': None,
    ID + 'lab-inf-4-G': None,
    ID + 'lab-inf-4-G-hz': HZ_FILE,
    ID + 'lab-mix-b-4-G': None,
    ID + 'lab-mix-b-4-G-hz': None,
}
# jobs that end without an error and without success (res 0), so that the driver writes no record after the job's own
EXPECT_STOP_RUN5 = set()
# case -> [{'field': 'files_group', 'name': ..., 'identifier': ...}]: saved files of the record that MATLAB cannot load back (trial_check `nested`)
EXPECT_NESTED_RUN5 = {}


def rsfor(tag):
    return random.Random(9508000 + sum(ord(c) * (i + 13) for i, c in enumerate(tag)))


def sets(b1_zero):
    bg, add = G.block_graph, G.add_set
    rs = rsfor('trl5_g11')
    add('trl5_g11', [bg(rs, 11, 3) for _ in range(4)] + [bg(rs, 11, 2) for _ in range(4)])
    rs = rsfor('trl5_g13')
    add('trl5_g13', [bg(rs, 13, 3, pin=0.75) for _ in range(4)] + [bg(rs, 13, 2, pin=0.75) for _ in range(4)])
    rs = rsfor('trl5_pA')
    add('trl5_pA', [bg(rs, 10, 3) for _ in range(4)], 'a')
    rs = rsfor('trl5_pB')
    add('trl5_pB', [bg(rs, 10, 2) for _ in range(3)], 'b')
    rs = rsfor('trl5_e13')
    mats = [bg(rs, 13, 3) for _ in range(5)]
    mats[b1_zero - 1] = G.zeros(13)
    add('trl5_e13', mats)
    rs = rsfor('trl5_k9')
    add('trl5_k9', [bg(rs, 9, 2) for _ in range(6)])
    rs = rsfor('trl5_b9')
    add('trl5_b9', [bg(rs, 9, 3) for _ in range(4)] + [bg(rs, 9, 2) for _ in range(4)])
    rs = rsfor('trl5_m10')
    add('trl5_m10', [bg(rs, 10, 3) for _ in range(3)])
    rs = rsfor('trl5_one')
    add('trl5_one', [bg(rs, 7, 1) for _ in range(3)])
    rs = rsfor('trl5_sgl')
    add('trl5_sgl', [R5.block_graph_lab(rs, [0, 0, 0, 1, 1, 1, 2, 3], zero_nodes=(6, 7)) for _ in range(3)])
    rs = rsfor('trl5_t8')
    add('trl5_t8', [R5.block_graph_lab(rs, [i % 2 for i in range(8)]) for _ in range(3)])
    rs = rsfor('trl5_qA')
    add('trl5_qA', [bg(rs, 9, 3) for _ in range(4)], 'a')
    rs = rsfor('trl5_qB')
    add('trl5_qB', [bg(rs, 9, 2) for _ in range(3)], 'b')


def jobs():
    j = G.job
    AB44, AB53, AB35 = lab(('A', 4), ('B', 4)), lab(('A', 5), ('B', 3)), lab(('A', 3), ('B', 5))
    # ---------------------------------------------------------------- rz5 (group a): doZh 0, arm E with the engine core, arm-G twins
    for base, st, algo, labels, nperm, mv in (('rz-L-n3-v1-eq', 'trl5_g11', 1, AB44, 3, 1), ('rz-L-n5-v0-uneq', 'trl5_g11', 1, AB53, 5, 0),
                                              ('rz-N-n3-v0-eq', 'trl5_g13', 0, AB44, 3, 0), ('rz-N-n5-v1-uneq', 'trl5_g13', 0, AB35, 5, 1)):
        for arm in ('E', 'G'):
            j('%s%s-%s' % (ID, base, arm), 'rz5', kind='gc2', set=st, nsub=8, algo=algo, labels=labels, arm=arm, np=npd(nperm, 0, mv, arm))
    for base, algo, nperm, mv in (('rz-g3-L-n5-v1', 1, 5, 1), ('rz-g3-N-n3-v0', 0, 3, 0)):
        for arm in ('E', 'G'):
            j('%s%s-%s' % (ID, base, arm), 'rz5', kind='gc3', set='trl5_pA', set2='trl5_pB', nsub=4, nsub2=3, algo=algo, arm=arm,
              np=npd(nperm, 0, mv, arm))
    for arm in ('E', 'G'):
        j('%srz-b1-L-n8-v1-%s' % (ID, arm), 'rz5', kind='gc2', set='trl5_e13', nsub=5, algo=1, labels=lab(('A', 1), ('B', 4)), arm=arm,
          np=npd(8, 0, 1, arm))
    for arm in ('E', 'G'):
        j('%srz-b1-L-g1000-n3-v0-%s' % (ID, arm), 'rz5', kind='gc2', set='trl5_k9', nsub=6, algo=1, gamma=1000,
          labels=lab(('A', 3), ('B', 3)), arm=arm, np=npd(3, 0, 0, arm))
    # ---------------------------------------------------------------- lab5 (group b): numeric labels, arm G (Plot_HZ) and arm E (group step)
    for base, labels in (('lab-0-m0-4', lab((0.0, 2), (-0.0, 2), (4.0, 4))),
                         ('lab-2-2p0000003', lab((2.0, 4), (2.0000003, 4))),
                         ('lab-3em6-5', lab((3e-6, 4), (5.0, 4))),
                         ('lab-m2p5-6', lab((-2.5, 4), (6.0, 4))),
                         ('lab-12-4', lab((12.0, 4), (4.0, 4))),
                         ('lab-400-5', lab((400.0, 4), (5.0, 4)))):
        R5.numeric_job(j(ID + base + '-G', 'lab5', kind='gc2', set='trl5_b9', nsub=8, algo=1, labels=labels, arm='G', hz=1,
                         np=npd(3, 1, 1, 'G')))
        R5.numeric_job(j(ID + base + '-E', 'lab5', kind='gc2', set='trl5_b9', nsub=8, algo=1, labels=labels, arm='E'))
    for base, labels in (('lab-nan-4', lab((float('nan'), 4), (4.0, 4))),
                         ('lab-inf-4', lab((float('inf'), 4), (4.0, 4))),
                         ('lab-mix-b-4', lab(('b', 4), (4.0, 4)))):
        R5.numeric_job(j(ID + base + '-G', 'lab5', kind='gc2', set='trl5_b9', nsub=8, algo=1, labels=labels, arm='G', hz=1,
                         np=npd(3, 1, 1, 'G')))
    # ---------------------------------------------------------------- md5 (group b, arm G, hz 1): the Modules text
    j(ID + 'md-gc1-N', 'md5', kind='gc1', set='trl5_m10', nsub=3, algo=0, hz=1)
    j(ID + 'md-gc1-one-L', 'md5', kind='gc1', set='trl5_one', nsub=3, algo=1, hz=1)
    j(ID + 'md-gc1-sgl-L', 'md5', kind='gc1', set='trl5_sgl', nsub=3, algo=1, hz=1)
    j(ID + 'md-tie-L', 'md5', kind='gc1', set='trl5_t8', nsub=3, algo=1, hz=1)
    for an, algo in (('L', 1), ('N', 0)):
        j(ID + 'md-gc3-%s' % an, 'md5', kind='gc3', set='trl5_qA', set2='trl5_qB', nsub=4, nsub2=3, algo=algo, hz=1, np=npd(3, 1, 1, 'G'))


def build(b1_zero=B1_ZERO):
    """(kit, words) from empty state"""
    del G.W[:]
    G.sets.clear()
    del G.jobs[:]
    G.J = J
    sets(b1_zero)
    jobs()
    d = {'J': J, 'sets': G.sets, 'jobs': G.jobs, 'cmp': [], 'rs': [], 'env5': {'id': ENV5}, 'kit': 'p208-run5-trial'}
    assert len({jb['id'] for jb in d['jobs']}) == len(d['jobs'])
    for jb in d['jobs']:
        assert jb['id'].startswith(ID), jb['id']
        assert not jb['np'] or jb['np']['nperm'] in NPERM, jb['id']
    for name in d['sets']:
        assert name.startswith(SET), name
    return d, list(G.W)


# ------------------------------------------------------------------------------------------------ the records the driver writes for a kit
def arm_g_unknown(jb):
    """the arm-G jobs whose outcome is only recorded: numeric labels through GraphVar, and the b1 twins (design sections 2.3 and 3.4)"""
    return jb['arm'] == 'G' and (jb['part'] == 'lab5' or (jb['part'] == 'rz5' and '-rz-b1-' in jb['id']))


def any_error_cases(d):
    """R80 (2): env5, lab5 arm G and the rz5 b1 arm-G twins, each with the record that follows the job"""
    out = {d['env5']['id']}
    for jb in d['jobs']:
        if arm_g_unknown(jb):
            out |= {jb['id'], jb['id'] + ('-hz' if jb['hz'] == 1 else '-np1')}
    return out


def as_read_cases(d):
    """the any_error cases, and the -hz records of md5 (design section 4.2)"""
    return any_error_cases(d) | {jb['id'] + '-hz' for jb in d['jobs'] if jb['part'] == 'md5'}


def records(d, errors=None, stops=()):
    """{part: {case: expected record}} for a kit (trial or real), by drivers/ref_p208_run5.m's control flow (run_chain, run_np2, run_gc3,
    hz_call, do_env5). errors: the outcome table; an any_error case in it has its exact outcome and is not any_error any more."""
    errors = errors or {}
    ar, unknown = as_read_cases(d), any_error_cases(d) - set(errors)

    def rec(kind, case=None, outputs=False, n=None, dep=None):
        r = {'kind': kind, 'error': errors.get(case), 'outputs': bool(outputs)}
        if n is not None:
            r['n'] = n
        if dep:
            r['optional_if_error_of'] = dep
        if case in ar:
            r['as_read'] = True
        if case in unknown:
            r['any_error'] = True
        return r

    parts = {p: {} for g in GROUPS.values() for p in g}
    env = d['env5']['id']
    parts['env5'][env] = dict(rec('env5', env), may_fail=True)
    for jb in d['jobs']:
        out, jid, kind, np = parts[jb['part']], jb['id'], jb['kind'], jb['np']
        assert jb['thr'] == [0], jid
        core_e = bool(np) and np['core'] == 'E'
        out[jid + '-begin'] = rec('begin')
        out[jid] = rec('job', jid, outputs=True, n=d['sets'][jb['set']]['n'])
        if jid in stops:
            continue
        dep = jid if errors.get(jid) or jid in unknown else None
        if kind == 'gc3':
            out[jid + '-B'] = rec('job', jid + '-B', outputs=True, n=d['sets'][jb['set2']]['n'], dep=dep)
        if jb['hz'] == 1:
            out[jid + '-hz-begin'] = rec('begin', dep=dep)
            out[jid + '-hz'] = rec('hz', jid + '-hz', dep=dep)
        elif np:
            case = jid + ('-np' if kind == 'gc3' else '-np1')
            out[case + '-begin'] = rec('begin', dep=dep)
            out[case] = rec('np', case, outputs=core_e, dep=dep)
    return parts


def expected(d):
    parts = records(d, EXPECT_ERROR_RUN5, EXPECT_STOP_RUN5)
    cases = {c for part in parts.values() for c in part}
    stray = sorted((set(EXPECT_ERROR_RUN5) | set(EXPECT_STOP_RUN5) | set(EXPECT_NESTED_RUN5)) - cases)
    assert not stray, 'the outcome table names a case no record has: %s' % stray
    for part in parts.values():
        for case in set(part) & set(EXPECT_NESTED_RUN5):
            part[case]['nested'] = EXPECT_NESTED_RUN5[case]
    return {'battery': 'p208-run5', 'kit': 'p208-run5-trial', 'driver': 'drivers/ref_p208_run5.m', 'harness_code': HARNESS_CODE,
            'groups': GROUPS, 'scale': [], 'parts': {p: parts[p] for g in GROUPS.values() for p in g}}


def main(out):
    d, words = build()
    R5.write_kit(out, KIT, d, words)
    with open(os.path.join(out, EXPECT_FILE), 'w') as f:
        json.dump(expected(d), f, indent=1, allow_nan=False)
        f.write('\n')
    parts = {}
    for jb in d['jobs']:
        parts[jb['part']] = parts.get(jb['part'], 0) + 1
    print('p208-run5 trial: jobs %d (%s) + env5, sets %d, words %d' % (len(d['jobs']), ' '.join('%s %d' % kv for kv in parts.items()),
                                                                      len(d['sets']), len(words)))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: gen_p208_run5_trial.py OUT_DIR')
    main(sys.argv[1])
