#!/usr/bin/env python3
"""P2-08 RUN 7 TRIAL kit (tools/gen_p208_run7_trial.py): a tiny made-up kit for the run-7 trial lane (.github/workflows/trial-p208-run7.yml).

usage: python3 -I tools/gen_p208_run7_trial.py OUT_DIR

Writes OUT_DIR/p208_run6_in.json and OUT_DIR/p208_run6_in.bin (the file pair drivers/ref_p208_run6.m reads as inDir: run 7 uses run 6's
driver, so the names stay run 6's; the schema and word layout of tools/gen_p208_run7.py, trial content) and
OUT_DIR/TRIAL_EXPECT_RUN7.json (what tools/trial_check.py holds the trial's records against). Deterministic; synthetic data only; the JSON is
written with allow_nan=False. The trial is never scored and never touches a registered run.

Twins: one trial job for every job of the real kit, in the same order and with the same fields (TWIN names the ones whose id differs).
Nothing is shared with a real kit: job seed J 20271208, set streams random.Random(13208000 + sum(ord(c) * (i + 29))), case ids `trl7-`,
set names `trl7_`, 2 to 24 regions, at most 4 subjects, nperm 3, thresholds and region names of its own. Every edge of a set of fixed
blocks weighs 0.55, and 0.65 in the set with two regions, so that no matrix is a real kit's.

TRIAL_EXPECT_RUN7.json
  battery   'p208-run7': the step name `Trial p208-run7, part md6 ...`, the draw records `trial-draw-p208-run7-<os>-<draw>-<group>-a<n>`
  groups    a: md6 (the workflow's one group of parts)
  harness_code   the files whose functions are the harness's own: an error raised in one of them is never an allowed GraphVar error
  parts     per part, every record `case` the driver writes, in order: kind, error (null, or the exact identifier and top frame the record
            must carry), outputs, n (job records), nested (only when set), and, only when true:
            as_read    recorded as MATLAB wrote it, unscored: every display step
            any_error  (as_read records only) the outcome is not known yet, so a GraphVar error is allowed and listed; a harness error is not
            A job's own record carries neither mark: an error in one fails the trial.
  THE OUTCOME TABLE is EXPECT_ERROR_RUN7, EXPECT_STOP_RUN7 and EXPECT_NESTED_RUN7 below. Between the first trial and the real run only this
  table (and so TRIAL_EXPECT_RUN7.json) may change. After trial 1 every any_error case gets its exact outcome here, so the trial that clears
  the real run has none left.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_p208_run7 as R7  # noqa: E402  (its helpers only: the kinds of sets, the checks, md, npt; its bytes are pinned)

R7.load_run6(HERE)
K = R7.K                           # tools/gen_p208_run6.py: add, lab, write_kit and the kit's file name
G = K.G                            # tools/gen_p208.py: the sets, the jobs and the word layout

J = 20271208
ID = 'trl7-'
SET = 'trl7_'
KIT = 'p208-run7-trial'
EXPECT_FILE = 'TRIAL_EXPECT_RUN7.json'
NPERM = 3
W = 0.55                           # the weight of every edge of a set of fixed blocks
THR_P = [0.12, 0.35]               # proportional
THR_A = [0.25, 0.8]                # absolute
LETTER = {}                        # set name -> the letter its stream starts from (absent: none), as in tools/gen_p208_run7.py
GROUPS = {'a': ['md6']}
HARNESS_CODE = ['drivers/ref_p208_run6.m', 'drivers/p208run5/common', 'drivers/p208run6/wraprec']
# the real job (without its prefix) whose trial twin has another id; every other twin has the real job's id with the trial's prefix
TWIN = {'md-c21-L': 'md-c7-L', 'md-c21e-L': 'md-c7e-L', 'md-c13-L': 'md-c8-L', 'md-c22-L': 'md-c12-L', 'md-m9-L': 'md-m14-L',
        'md-m9-N': 'md-m14-N', 'md-c212-L': 'md-c11-L', 'md-q5-L': 'md-q4-L', 'md-o13-N': 'md-o7-N', 'md-o19-L': 'md-o8-L',
        'md-l24-L': 'md-l8-L'}
TNAMES = ['a1', 'Q', 'Left Area 3', 'R_x.4', 'n-5', '6', 'Some longer name of a region - 40 letter', 'Area 8b', 'z.9']
TNAMESX = ['5% b', 'in\\out', '\'q\' "w"', 'c, d; e', ' front', 'Same', 'Same', '%f', 'last ']

# ------------------------------------------------------------------------------------------------ the outcome table (the only part that may change)
# case -> {'identifier': ..., 'top': ...}: the record carries exactly this error; case -> None: the record carries no error (known, exact).
# A case that is not here has no error, except the any_error cases (see any_error_cases), whose outcome trial 1 will show.
EXPECT_ERROR_RUN7 = {
    'trl7-md-c7-L-hz': None,
    'trl7-md-c7e-L-hz': None,
    'trl7-md-c8-L-hz': None,
    'trl7-md-c12-L-hz': None,
    'trl7-md-iso-L-hz': None,
    'trl7-md-m14-L-hz': None,
    'trl7-md-m14-N-hz': None,
    'trl7-md-gc2-m-L-hz': None,
    'trl7-md-c11-L-hz': None,
    'trl7-md-thr-p2-L-hz': None,
    'trl7-md-thr-a2-L-hz': None,
    'trl7-md-o2-L-hz': None,
    'trl7-md-q4-L-hz': None,
    'trl7-md-o5-L-hz': None,
    'trl7-md-o7-N-hz': None,
    'trl7-md-o8-L-hz': None,
    'trl7-md-l8-L-hz': None,
    'trl7-md-names-L-hz': None,
    'trl7-md-namesx-L-hz': None,
}
# jobs that end without an error and without success (res 0), so that the driver writes no record after the job's own
EXPECT_STOP_RUN7 = set()
# case -> [{'field': 'files_group', 'name': ..., 'identifier': ...}]: saved files of the record that MATLAB cannot load back (trial_check `nested`)
EXPECT_NESTED_RUN7 = {}


# ------------------------------------------------------------------------------------------------ sets
rsfor = R7.stream(13208000, 29)


def fixed(name, sizes, count, shuffle=False, w=W, **kw):
    """`count` subjects with the same fixed blocks"""
    s = R7.shuffled(rsfor, SET + name, sizes) if shuffle else sizes
    K.add(SET + name, [R7.cl(s, w=w, **kw) for _ in range(count)])


def drawn(name, sizes_list, **kw):
    R7.random_set(rsfor, SET + name, sizes_list, letter=LETTER, **kw)


def make_sets():
    fixed('c7', [3, 3, 2, 2, 2, 2, 2], 2, shuffle=True)
    fixed('c7e', [2] * 7, 2)
    fixed('c8', [4, 3, 2, 2, 2, 2, 2, 2], 2, shuffle=True)
    fixed('c12', [2] * 12, 2)
    drawn('i9', [[4, 3, 1, 1]] * 3, zero_nodes=(7, 8), pin=0.9, pout=0.05)
    drawn('m14', [[4, 4, 3, 3]] * 3, pin=0.9, pout=0.03)
    drawn('q12', [[3, 3, 3, 3]] * 2 + [[4, 4, 4]] * 2, pin=0.95, pout=0.02)
    drawn('c11', [[6, 3, 2]], pin=0.8, pout=0.1)
    drawn('t12', [[4, 4, 4]] * 3, cuts=((THR_P, 1), (THR_A, 2)), pin=0.8, pout=0.35)
    fixed('o2', [2], 2, w=0.65)
    fixed('q4', [2], 2, isolated=2)
    for n in (5, 7, 8):
        fixed('o%d' % n, [n], 3)
    K.add(SET + 'l8', [R7.cl([4, 4], w=W)] + [R7.cl([8], w=W) for _ in range(3)])


# ------------------------------------------------------------------------------------------------ jobs, in the real kit's order
def make_jobs():
    def job(jid, st, **kw):
        R7.md(ID, jid, SET + st, 1 if jid.endswith('-L') else 0, **kw)
    job('c7-L', 'c7')
    job('c7e-L', 'c7e')
    job('c8-L', 'c8')
    job('c12-L', 'c12')
    job('iso-L', 'i9')
    job('m14-L', 'm14')
    job('m14-N', 'm14')
    job('gc2-m-L', 'q12', kind='gc2', labels=K.lab(('A', 2), ('B', 2)), np=R7.npt(NPERM))
    job('c11-L', 'c11')
    job('thr-p2-L', 't12', thr=THR_P, thrType=1)
    job('thr-a2-L', 't12', thr=THR_A, thrType=2)
    job('o2-L', 'o2')
    job('q4-L', 'q4')
    job('o5-L', 'o5')
    job('o7-N', 'o7')
    job('o8-L', 'o8')
    job('l8-L', 'l8')
    job('names-L', 'i9', regionNames=TNAMES)
    job('namesx-L', 'i9', regionNames=TNAMESX)


def build():
    """(kit, words) from empty state"""
    R7.clear(J)
    make_sets()
    make_jobs()
    R7.check_kit(19, 15)
    d = {'J': J, 'sets': G.sets, 'jobs': G.jobs, 'cmp': [], 'rs': [], 'kit': KIT}
    assert all(jb['id'].startswith(ID) for jb in d['jobs'])
    for name, s in d['sets'].items():
        assert name.startswith(SET) and s['n'] <= 24 and len(s['subjects']) <= 4, name
    return d, list(G.W)


# ------------------------------------------------------------------------------------------------ the records the driver writes for a kit
def twin_of(real_case):
    """the trial job's id for a real job's id"""
    base = real_case[len(R7.ID):]
    return ID + TWIN.get(base, base)


def follow_up(jb):
    """the cases of the records that follow the job's own, in the driver's order (run_chain, run_np2, run_gc3, hz_call)"""
    out = [jb['id'] + '-B'] if jb['kind'] == 'gc3' else []
    if jb['hz'] == 1:
        return out + [jb['id'] + '-hz']
    if jb['np']:
        out += [jb['id'] + '-np'] if jb['kind'] == 'gc3' else ['%s-np%d' % (jb['id'], k + 1) for k in range(len(jb['thr']))]
    return out


def as_read_cases(d):
    """the records that are only recorded: every display step"""
    return {jb['id'] + '-hz' for jb in d['jobs'] if jb['hz'] == 1}


def any_error_cases(d):
    """before trial 1 nobody has seen how any of the as_read records ends"""
    return as_read_cases(d)


def records(d, errors=None, stops=()):
    """{part: {case: expected record}} for a kit (trial or real), by drivers/ref_p208_run6.m's control flow (run_chain, run_np2, run_gc3,
    hz_call). errors: the outcome table; an any_error case in it has its exact outcome and is not any_error any more."""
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
    for jb in d['jobs']:
        out, jid = parts[jb['part']], jb['id']
        out[jid + '-begin'] = rec('begin')
        out[jid] = rec('job', jid, outputs=True, n=d['sets'][jb['set']]['n'])
        if jid in stops:
            continue
        dep = jid if errors.get(jid) or jid in unknown else None
        for case in follow_up(jb):
            if case.endswith('-B'):
                out[case] = rec('job', case, outputs=True, n=d['sets'][jb['set2']]['n'], dep=dep)
                continue
            out[case + '-begin'] = rec('begin', dep=dep)
            out[case] = rec('hz' if case.endswith('-hz') else 'np', case, dep=dep,
                            outputs=not case.endswith('-hz') and jb['np']['core'] == 'E')
    return parts


def expected(d):
    parts = records(d, EXPECT_ERROR_RUN7, EXPECT_STOP_RUN7)
    cases = {c for part in parts.values() for c in part}
    stray = sorted((set(EXPECT_ERROR_RUN7) | set(EXPECT_STOP_RUN7) | set(EXPECT_NESTED_RUN7)) - cases)
    assert not stray, 'the outcome table names a case no record has: %s' % stray
    for part in parts.values():
        for case in set(part) & set(EXPECT_NESTED_RUN7):
            part[case]['nested'] = EXPECT_NESTED_RUN7[case]
    return {'battery': 'p208-run7', 'kit': KIT, 'driver': 'drivers/ref_p208_run6.m', 'harness_code': HARNESS_CODE,
            'groups': GROUPS, 'scale': [], 'parts': parts}


def main(out):
    d, words = build()
    K.write_kit(out, K.KIT, d, words)
    with open(os.path.join(out, EXPECT_FILE), 'w') as f:
        json.dump(expected(d), f, indent=1, allow_nan=False)
        f.write('\n')
    print('p208-run7 trial: jobs %d, sets %d, words %d' % (len(d['jobs']), len(d['sets']), len(words)))
    print('streams with a letter: %s' % (', '.join('%s %s' % kv for kv in sorted(R7.used.items()) if kv[1]) or 'none'))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: gen_p208_run7_trial.py OUT_DIR')
    main(sys.argv[1])
