#!/usr/bin/env python3
"""P2-08 RUN 6 TRIAL kit (tools/gen_p208_run6_trial.py): a tiny made-up kit for the run-6 trial lane (.github/workflows/trial-p208-run6.yml).

usage: python3 -I tools/gen_p208_run6_trial.py OUT_DIR

Writes OUT_DIR/p208_run6_in.json and OUT_DIR/p208_run6_in.bin (the file pair drivers/ref_p208_run6.m reads as inDir; the schema and word
layout of tools/gen_p208_run6.py, trial content) and OUT_DIR/TRIAL_EXPECT_RUN6.json (what tools/trial_check.py holds the trial's records
against). Deterministic; synthetic data only; the JSON is written with allow_nan=False, NaN and -0 occur only as words in the .bin. The trial
is never scored and never touches a registered prediction. Design: lead-inbox/P208-RUN6-DESIGN-2026-12-22.md sections 1 and 11, with rulings
107, 110 and 117.

Twins: one trial job for every job of the real kit, with the same fields (TWIN names the ones whose id differs), and four direct calls,
the last of which is large enough to write blob files. Nothing is shared with a real kit: job seed J 20266208, set streams
random.Random(11208000 + sum(ord(c) * (i + 19))), direct-call seeds 4000000 s + c, case ids `trl6-`, set names `trl6_`, 2 or 3 regions in rb6
and 7 to 10 elsewhere, at most 9 subjects, nperm 3. Every subject name has four characters.

Two inputs differ from their real twins in kind, only so that no matrix is a real kit's:
  - the edges of the rb6 graphs, of the single-module graph and of the separate pairs weigh 0.55 (RULING 117, point 2);
  - the second subject of trl6_x2 has no edge but a NON-ZERO DIAGONAL (RULING 110, question 3). A 2-by-2 matrix without an edge is otherwise
    all zeros, and that matrix is in the real kit, so tools/trial_check.py's overlap check would rightly refuse the trial kit. The diagonal
    makes the matrix the trial's own, and the checker stays as it is. No two regions are joined, but the matrix is not all zeros: the trial
    has no rb6 subject of that kind, and the coverage note says so.

TRIAL_EXPECT_RUN6.json
  battery   'p208-run6': the step names `Trial p208-run6, part <part> ...`, the draw records `trial-draw-p208-run6-<os>-<draw>-<group>-a<n>`
  groups    a: rs6 rb6 as6 th6 rc6 pv6 sh6; b: md6 bg6 (the workflow's two groups of parts)
  harness_code   the files whose functions are the harness's own: an error raised in one of them is never an allowed GraphVar error
  parts     per part, every record `case` the driver writes, in order: kind, error (null, or the exact identifier and top frame the record
            must carry), outputs, n (job records), optional_if_error_of, blobs and nested (only when set), and, only when true:
            as_read    recorded as MATLAB wrote it, unscored
            any_error  (as_read records only) the outcome is not known yet, so a GraphVar error is allowed and listed; a harness error is not
  THE OUTCOME TABLE is EXPECT_ERROR_RUN6, EXPECT_STOP_RUN6 and EXPECT_NESTED_RUN6 below. Between the first trial and the real run only this
  table (and so TRIAL_EXPECT_RUN6.json) may change. After trial 1 every any_error case gets its exact outcome here, so the trial that clears
  the real run has none left.
"""
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_p208_run6 as R6  # noqa: E402  (its helpers only: graphs, p-value matrices, checks, add, write_kit; its bytes are pinned)

R6.load_gen(HERE)
G = R6.G                           # tools/gen_p208.py: add_set, job and the word layout
bg, lab, plant, copy = R6.bg, R6.lab, R6.plant, R6.copy

J = 20266208
KIT = 'p208_run6_in'               # the file names drivers/ref_p208_run6.m reads (the real kit's names, trial content)
ID = 'trl6-'
SET = 'trl6_'
EXPECT_FILE = 'TRIAL_EXPECT_RUN6.json'
NPERM = 3
W = 0.55                           # the weight of every edge of a graph with equal weights
GROUPS = {'a': ['rs6', 'rb6', 'as6', 'th6', 'rc6', 'pv6', 'sh6'], 'b': ['md6', 'bg6']}
HARNESS_CODE = ['drivers/ref_p208_run6.m', 'drivers/p208run5/common', 'drivers/p208run6/wraprec']
DIRECT = (15, 16, 301, 4200)       # the populations of the direct calls
# the real job (without its prefix) whose trial twin has another id; every other twin has the real job's id with the trial's prefix
TWIN = {'md-n379-L': 'md-n10a-L', 'md-n268-L': 'md-n10b-L', 'bg-L-1000-E': 'bg-L-9-E', 'bg-L-1000-G': 'bg-L-9-G'}
used = {}                          # set name -> the letter its stream took

# ------------------------------------------------------------------------------------------------ the outcome table (the only part that may change)
# case -> {'identifier': ..., 'top': ...}: the record carries exactly this error; case -> None: the record carries no error (known, exact).
# A case that is not here has no error, except the any_error cases (see any_error_cases), whose outcome trial 1 will show.
# Trial 1 (run 51000666066, on 6483fffe): the same outcome in every approved draw (7 of group a, 5 of group b).
RB_X = {'identifier': 'MATLAB:randperm:inputKTooLarge', 'top': 'randmio_und_signed:54'}
EXPECT_ERROR_RUN6 = {
    ID + 'rb-x2-E': RB_X,
    ID + 'rb-x2-G': RB_X,
    ID + 'rb-x3-E': RB_X,
    ID + 'rb-x3-G': RB_X,
    ID + 'th-empty-G': {'identifier': 'MATLAB:UndefinedFunction', 'top': 'GroupCommunity:370'},
    ID + 'rc-gc1-L-G': {'identifier': 'stats:dummyvar:InputSizeMismatch', 'top': 'dummyvar:41'},
    ID + 'rc-gc2-L-G': None,
    ID + 'rc-gc2-L-G-hz': {'identifier': 'MATLAB:subsassigndimmismatch', 'top': 'GraphVar_GroupCommunity_Plot_HZ:63'},
    ID + 'rc-gc3-cnt-L-G-hz': {'identifier': 'MATLAB:badsubscript', 'top': 'GraphVar_GroupCommunity_Plot_HZ:230'},
    ID + 'rc-gc3-mask-hz-L-G-hz': None,
    # GraphVar returns before it assigns its outputs; MATLAB reports that at the caller's line (as run 5's rz-b1 records at p208_call)
    ID + 'pv-miss-L-G': {'identifier': 'MATLAB:unassignedOutputs', 'top': 'call_group:469'},
    ID + 'pv-size-L-G': None,
    ID + 'sh-emptytxt-L-G': None,
    ID + 'sh-emptynum-L-G': None,
    ID + 'sh-longid-L-G': None,
    ID + 'sh-tworows-L-G': None,
    ID + 'sh-numid-L-G': None,
    ID + 'sh-mixid-L-G': {'identifier': 'MATLAB:badsubscript', 'top': 'GroupCommunity:337'},
    ID + 'sh-field-L-G': None,
    ID + 'md-n10a-L-hz': None,
    ID + 'md-n10b-L-hz': None,
    ID + 'md-many-L-hz': None,
    ID + 'md-one-L-hz': None,
    ID + 'md-one-N-hz': None,
    ID + 'md-thr-p-L-hz': None,
    ID + 'md-thr-p2-L-hz': None,
    ID + 'md-thr-a-N-hz': None,
    ID + 'md-gc2-thr-L-hz': None,
    ID + 'md-gc2-thr2-L-hz': {'identifier': 'MATLAB:load:couldNotReadFile', 'top': 'GroupCommunity_nonpar_Q:7'},
    ID + 'md-x-gc1-L-hz': None,
    ID + 'md-x-gc1-N-hz': None,
    ID + 'md-x-pairs-L-hz': None,
    ID + 'md-x-few-L-hz': None,
    ID + 'md-x-few-N-hz': None,
    ID + 'md-gc3-few-L-hz': None,
}
# jobs that end without an error and without success (res 0), so that the driver writes no record after the job's own
EXPECT_STOP_RUN6 = set()
# case -> [{'field': 'files_group', 'name': ..., 'identifier': ...}]: saved files of the record that MATLAB cannot load back (trial_check `nested`)
EXPECT_NESTED_RUN6 = {}


# ------------------------------------------------------------------------------------------------ sets
def rsfor(tag):
    return random.Random(11208000 + sum(ord(c) * (i + 19) for i, c in enumerate(tag)))


def drawn(name, draw, check=None):
    """gen_p208_run6.drawn on the trial's streams: draw(rs) -> (R list, P list or None), again with the next letter until every subject has an
    edge and the check holds"""
    for t in R6.LETTERS:
        R, P = draw(rsfor(name + t))
        if all(R6.count(M) for M in R) and (check is None or check(R, P)):
            used[name] = t
            return R, P
    sys.exit('STOP: %s fails its checks with every letter' % name)


def plain(name, sizes_list, check=None, names=None, prefix='s', **kw):
    R, _ = drawn(name, lambda rs: ([bg(rs, z, **kw) for z in sizes_list], None), check)
    R6.add(name, R, names=names, prefix=prefix)
    return R


def with_p(name, sizes_list, scale, plants, check, signed=False, pm=None):
    def draw(rs):
        R, P = [], []
        for z in sizes_list:
            R.append(bg(rs, z, signed=signed))
            P.append((pm or R6.pmat)(rs, z, scale))
        if plants:
            plants(R[0], P[0])
        return R, P
    return drawn(name, draw, check)


def equal_weights(M):
    return [[W * x for x in r] for r in M]


def edge_12(n):
    M = G.zeros(n)
    plant(M, 1, 2, W)
    return M


def cut_and_asymmetric(R, P):
    m = R6.half_up(9 * 8 * 0.15)
    return all(R6.count(M) > m and R6.asym(R6.strongest(M, m)) for M in R)


def kept_at(*cuts):
    """no negative entry and no -0, and at least one edge left at every absolute threshold"""
    return lambda R, P: all(all(x >= 0 and math.copysign(1.0, x) > 0 for r in M for x in r) and
                            all(R6.count(M, lambda x: x >= c) for c in cuts) for M in R)


def proportional_cuts(R, P):
    return all(R6.count(M) // 2 > R6.half_up(len(M) * (len(M) - 1) * p / 2) for M in R for p in (0.12, 0.2))


def edge_outside(*masks):
    """every subject keeps an edge between the regions no mask names"""
    def keeps(M, mask):
        k = [i for i in range(len(M)) if i + 1 not in mask]
        return any(M[i][j] for i in k for j in k if i != j)
    return lambda R, P: all(keeps(M, mask) for M in R for mask in masks)


def positive_edge(R, P):
    return all(R6.count(R6.at_alpha(r, p, 0.04), lambda x: x > 0) for r, p in zip(R, P))


def cut_one_way(R, P):
    return R6.k3((0.04, ()))(R, P) and all(R6.asym(R6.at_alpha(r, p, 0.04)) for r, p in zip(R, P))


def bg_labels():
    out = lab(('A', 4), ('B', 5))
    rsfor('bg6_lab').shuffle(out)
    return out


def make_sets():
    for n in (2, 3):
        R6.add('trl6_c%d' % n, [equal_weights(G.complete_graph(n)) for _ in range(2)])
    edgeless = G.zeros(2)
    edgeless[0][0], edgeless[1][1] = 0.35, 0.65        # no edge: only the diagonal is not zero (the header says why)
    R6.add('trl6_x2', [edge_12(2), edgeless])
    R6.add('trl6_x3', [edge_12(3), edge_12(3)])

    R, _ = drawn('trl6_a9', lambda rs: ([R6.dirg(rs, z) for z in [[3, 3, 3]] * 2 + [[5, 4]] * 3], None), cut_and_asymmetric)
    R6.add('trl6_a9', R)
    plain('trl6_h10', [[4, 3, 3]] * 3, kept_at(0.2, 0.45, 0.6))
    plain('trl6_g1', [[3, 3, 3]] * 2 + [[4, 4]])
    plain('trl6_g2', [[3, 3, 3]] * 2 + [[4, 4]] * 2)
    plain('trl6_rA', [[3, 3, 3]] * 3, prefix='a')
    plain('trl6_rB', [[4, 4]] * 3, prefix='b')
    plain('trl6_mA', [[5, 4]] * 4, edge_outside((2, 5)), prefix='a')
    plain('trl6_mB', [[3, 3, 3]] * 3, edge_outside((3, 7)), prefix='b')

    def p8(R, P):
        for i, j, v in ((1, 2, 0.52), (1, 3, 0.62), (1, 4, 0.72), (2, 3, 0.82), (2, 4, 0.92), (3, 4, 0.57)):
            plant(R, i, j, v)
        for i, j, v in ((1, 2, 0.04), (1, 3, math.nextafter(0.04, 1.0)), (1, 4, math.nextafter(0.04, 0.0)), (2, 3, 0.0), (2, 4, 1.0),
                        (3, 4, 0.02)):
            plant(P, i, j, v)
        R[7][7] = 0.85
        P[7][7] = 0.0

    def ps(R, P):
        plant(R, 1, 2, 0.52)
        plant(P, 1, 2, 2e-8)

    def pn(R, P):
        plant(R, 1, 8, -0.0)
        plant(P, 1, 8, 0.0)
        plant(R, 1, 2, -0.52)
        plant(P, 1, 2, 0.0)

    two = [[4, 4]] * 3
    R8, P8 = with_p('trl6_p8', two, 0.048, p8, R6.k3((0.04, ()), (0.02, ()), (0.04, (2, 7))))
    R6.add('trl6_p8', R8, P8)
    R6.add('trl6_ps', *with_p('trl6_ps', two, 3e-8, ps, R6.k3((2e-8, ()))))
    R6.add('trl6_pn', *with_p('trl6_pn', two, 0.048, pn, positive_edge, signed=True))
    Rq, Pq = [copy(M) for M in R8], [copy(M) for M in P8]
    plant(Rq[0], 1, 5, 0.27)
    for i, j in ((1, 2), (5, 6), (1, 5)):
        plant(Pq[0], i, j, math.nan)
    R6.add('trl6_pq', Rq, Pq)
    R6.add('trl6_pd', *with_p('trl6_pd', two, 0.048, None, cut_one_way, pm=R6.pmat_dir))
    R6.add('trl6_pz', R8, [[r[:7] for r in M[:7]] for M in P8])
    R6.add('trl6_pg', *with_p('trl6_pg', [[4, 4]] * 2 + [[5, 3]] * 3, 0.048, None, R6.k3((0.04, ()))))

    s7 = plain('trl6_s7', [[4, 3]] * 2 + [[3, 2, 2]] * 2)
    R6.add('trl6_s7n', s7, names=['0001', '0002', '0004', '4e00'])
    R6.add('trl6_s7x', s7, names=['s001', '0002', '0003', '0004'])

    plain('trl6_n10a', [[4, 3, 3]])
    plain('trl6_n10b', [[5, 3, 2]])
    plain('trl6_i10', [[3] + [1] * 7] * 3, zero_nodes=range(3, 10))
    R6.add('trl6_o9', [equal_weights(G.complete_graph(9)) for _ in range(3)])
    plain('trl6_t10', [[5, 5]] * 3, lambda R, P: proportional_cuts(R, P) and kept_at(0.35)(R, P))
    plain('trl6_u10', [[5, 5]] * 3 + [[6, 4]] * 3, proportional_cuts)
    plain('trl6_x10', [[5, 3, 2]] * 3, pin=0.9, pout=0.05)
    plain('trl6_x9', [[4, 3, 2]] * 3, pin=0.9, pout=0.05)
    R6.add('trl6_x8', [equal_weights(G.clique_graph(8, 2)) for _ in range(3)])
    plain('trl6_f10', [[3, 3, 2, 2]] * 3 + [[5, 5]] * 3, pin=0.9, pout=0.05)
    plain('trl6_fA', [[3, 3, 2, 2]] * 3, prefix='a', pin=0.9, pout=0.05)
    plain('trl6_fB', [[5, 5]] * 3, prefix='b', pin=0.9, pout=0.05)
    plain('trl6_b9', [[5, 4] if x == 'A' else [3, 3, 3] for x in bg_labels()], names=['s%03d' % i for i in range(9)])


# ------------------------------------------------------------------------------------------------ jobs, in the real kit's order
def npt(core):
    return {'nperm': NPERM, 'doZh': 1, 'doMInVIn': 1, 'core': core, 'negz': 0}


def job(jid, part, **kw):
    for k in ('recW', 'noP', 'thrEmpty'):
        kw.setdefault(k, 0)
    return G.job(ID + jid, part, **kw)


def make_jobs():
    for t in ('c2', 'c3', 'x2', 'x3'):
        for arm in 'EG':
            job('rb-%s-%s' % (t, arm), 'rb6', set=SET + t, nsub=2, algo=1, doRandom=1, nRandom=2, arm=arm)

    for arm in 'EG':
        job('as-gc2-L-' + arm, 'as6', kind='gc2', set='trl6_a9', nsub=5, algo=1, thr=[0.15], thrType=1, labels=lab(('A', 2), ('B', 3)),
            arm=arm, np=npt(arm))

    for t, arm, thr in (('neg2', 'G', [-0.2, 0.2]), ('neg3', 'G', [-0.2, 0.2, 0.6]), ('neg3', 'E', [-0.2, 0.2, 0.6]), ('00', 'G', [0, 0]),
                        ('twice', 'G', [0.45, 0.45]), ('once', 'G', [0.45]), ('empty', 'G', [])):
        job('th-%s-%s' % (t, arm), 'th6', set='trl6_h10', nsub=3, algo=1, thr=thr, thrType=2, arm=arm, recW=int(arm == 'G'),
            thrEmpty=int(not thr))

    job('rc-gc1-L-G', 'rc6', set='trl6_g1', nsub=3, algo=1, recW=1)
    job('rc-gc2-L-G', 'rc6', kind='gc2', set='trl6_g2', nsub=4, algo=1, labels=lab(('A', 2), ('B', 2)), hz=1, np=npt('G'), recW=1)
    job('rc-gc3-cnt-L-G', 'rc6', kind='gc3', set='trl6_rA', set2='trl6_rB', nsub=3, nsub2=3, algo=1, hz=1, np=npt('G'), recW=1)
    pair = dict(kind='gc3', set='trl6_mA', set2='trl6_mB', nsub=4, nsub2=3, algo=1, mask=[2, 5], mask2=[3, 7])
    for arm in 'EG':
        job('rc-gc3-mask-L-' + arm, 'rc6', arm=arm, np=npt(arm), recW=int(arm == 'G'), **pair)
    job('rc-gc3-mask-hz-L-G', 'rc6', hz=1, np=npt('G'), recW=1, **pair)

    def pv(jid, st, thr, algo=1, **kw):
        kw.setdefault('nsub', 3)
        kw.setdefault('recW', 1)
        job('pv-' + jid, 'pv6', set=st, algo=algo, thr=thr, thrType=3, **kw)
    pv('eq-L-G', 'trl6_p8', [0.04])
    pv('eq-L-norec-G', 'trl6_p8', [0.04], recW=0)
    pv('two-L-G', 'trl6_p8', [0.04, 0.02])
    pv('small-L-G', 'trl6_ps', [2e-8])
    pv('asym-L-G', 'trl6_pd', [0.04])
    pv('mask-L-G', 'trl6_p8', [0.04], mask=[2, 7])
    pv('neg-L-G', 'trl6_pn', [0.04], wAdj=2)
    pv('eq-N-G', 'trl6_p8', [0.04], algo=0)
    for arm in 'GE':
        pv('gc2-L-' + arm, 'trl6_pg', [0.04], kind='gc2', nsub=5, labels=lab(('A', 2), ('B', 3)), arm=arm, np=npt(arm), recW=int(arm == 'G'))
    pv('nan-L-G', 'trl6_pq', [0.04])
    pv('miss-L-G', 'trl6_p8', [0.04], noP=1)
    pv('size-L-G', 'trl6_pz', [0.04])

    s = ['s%03d' % i for i in range(1, 5)]
    cd = lab(('C', 2), ('D', 2))
    for t, st, ids, labels, kw in (
            ('emptytxt', 'trl6_s7', s, ['C', '', 'D', 'D'], {}),
            ('emptynum', 'trl6_s7', s, ['3', '', '4', '4'], {}),
            ('longid', 'trl6_s7', ['s0011'] + s, ['D'] + cd, {}),
            ('tworows', 'trl6_s7', s + ['s002'], cd + ['D'], {}),
            ('numid', 'trl6_s7n', ['1', '2', '4'], ['C', 'C', 'D'], {}),
            ('mixid', 'trl6_s7x', ['s001', '2', '3', '4'], cd, {}),
            ('field', 'trl6_s7', s, cd, {'field': 'grp', 'selField': 'gr'})):
        assert len(ids) == len(labels), t
        job('sh-%s-L-G' % t, 'sh6', kind='gc2', set=st, nsub=4, algo=1, row_ids=ids, row_labels=labels, **kw)

    ab = lab(('A', 3), ('B', 3))

    def md(jid, st, nsub, algo, **kw):
        job('md-' + jid, 'md6', set=st, nsub=nsub, algo=algo, hz=1, **kw)
    md('n10a-L', 'trl6_n10a', 1, 1)
    md('n10b-L', 'trl6_n10b', 1, 1)
    md('many-L', 'trl6_i10', 3, 1)
    md('one-L', 'trl6_o9', 3, 1)
    md('one-N', 'trl6_o9', 3, 0)
    md('thr-p-L', 'trl6_t10', 3, 1, thr=[0.2], thrType=1)
    md('thr-p2-L', 'trl6_t10', 3, 1, thr=[0.12, 0.2], thrType=1)
    md('thr-a-N', 'trl6_t10', 3, 0, thr=[0.35], thrType=2)
    md('gc2-thr-L', 'trl6_u10', 6, 1, thr=[0.2], thrType=1, kind='gc2', labels=ab, np=npt('G'))
    md('gc2-thr2-L', 'trl6_u10', 6, 1, thr=[0.12, 0.2], thrType=1, kind='gc2', labels=ab, np=npt('G'))
    md('x-gc1-L', 'trl6_x10', 3, 1)
    md('x-gc1-N', 'trl6_x9', 3, 0, regionNames=['R Zone-%d' % k if k % 2 else 'L_Zone.%d' % k for k in range(1, 10)])
    md('x-pairs-L', 'trl6_x8', 3, 1)
    for an, algo in (('L', 1), ('N', 0)):
        md('x-few-' + an, 'trl6_f10', 6, algo, kind='gc2', labels=ab, np=npt('G'))
    md('gc3-few-L', 'trl6_fA', 3, 1, kind='gc3', set2='trl6_fB', nsub2=3, np=npt('G'))

    labels = bg_labels()
    rows = [(x['name'], y) for x, y in zip(G.sets['trl6_b9']['subjects'], labels)]
    in_file_order = list(rows)
    rsfor('bg6_rows').shuffle(rows)
    assert rows != in_file_order and sorted(rows) == in_file_order, 'the sheet of bg6 must hold every subject once, in another order'
    for arm in 'EG':
        job('bg-L-9-' + arm, 'bg6', kind='gc2', set='trl6_b9', nsub=9, algo=1, labels=labels, arm=arm, np=npt(arm),
            row_ids=[r[0] for r in rows], row_labels=[r[1] for r in rows])


def direct_calls():
    return [{'id': '%srs-c%d-s1' % (ID, c), 'c': c, 'seed': 4000000 + c} for c in DIRECT]


def build():
    """(kit, words) from empty state"""
    del G.W[:]
    G.sets.clear()
    del G.jobs[:]
    used.clear()
    G.J = J
    make_sets()
    make_jobs()
    d = {'J': J, 'sets': G.sets, 'jobs': G.jobs, 'cmp': [], 'rs': direct_calls(), 'kit': 'p208-run6-trial'}
    assert len({jb['id'] for jb in d['jobs']}) == len(d['jobs'])
    for jb in d['jobs']:
        assert jb['id'].startswith(ID) and len(d['sets'][jb['set']]['subjects']) == jb['nsub'], jb['id']
        assert 'set2' not in jb or len(d['sets'][jb['set2']]['subjects']) == jb['nsub2'], jb['id']
        assert jb['kind'] != 'gc2' or 'row_ids' in jb or len(jb['labels']) == jb['nsub'], jb['id']
    for name, s in d['sets'].items():
        assert name.startswith(SET) and s['n'] <= 10 and len(s['subjects']) <= 9, name
    return d, list(G.W)


# ------------------------------------------------------------------------------------------------ the records the driver writes for a kit
def twin_of(real_case):
    """the trial job's id for a real job's id"""
    base = real_case[len(R6.ID):]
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
    """the records that are only recorded: every display step, the two rc6 jobs whose region counts differ inside a job, the p-value matrix
    that is missing or of another size, the empty threshold list, the sheet; and, for the trial only, the rb6 graphs without a full set of
    edges (RULING 117, point 1)"""
    out = set()
    for jb in d['jobs']:
        base = jb['id'].split('-', 1)[1]
        if jb['part'] == 'sh6' or base.startswith(('rb-x2-', 'rb-x3-')) or \
                base in ('rc-gc1-L-G', 'rc-gc2-L-G', 'pv-miss-L-G', 'pv-size-L-G', 'th-empty-G'):
            out.add(jb['id'])
        if jb['hz'] == 1:
            out.add(jb['id'] + '-hz')
    return out


def any_error_cases(d):
    """before trial 1 nobody has seen how any of the as_read records ends"""
    return as_read_cases(d)


def records(d, errors=None, stops=()):
    """{part: {case: expected record}} for a kit (trial or real), by drivers/ref_p208_run6.m's control flow (do_rs, run_chain, run_np2,
    run_gc3, hz_call). errors: the outcome table; an any_error case in it has its exact outcome and is not any_error any more."""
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
    for c in d['rs']:
        parts['rs6'][c['id']] = rec('rs', c['id'], outputs=True)
        if c['c'] > 4096:
            parts['rs6'][c['id']]['blobs'] = True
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
    parts = records(d, EXPECT_ERROR_RUN6, EXPECT_STOP_RUN6)
    cases = {c for part in parts.values() for c in part}
    stray = sorted((set(EXPECT_ERROR_RUN6) | set(EXPECT_STOP_RUN6) | set(EXPECT_NESTED_RUN6)) - cases)
    assert not stray, 'the outcome table names a case no record has: %s' % stray
    for part in parts.values():
        for case in set(part) & set(EXPECT_NESTED_RUN6):
            part[case]['nested'] = EXPECT_NESTED_RUN6[case]
    return {'battery': 'p208-run6', 'kit': 'p208-run6-trial', 'driver': 'drivers/ref_p208_run6.m', 'harness_code': HARNESS_CODE,
            'groups': GROUPS, 'scale': [], 'parts': parts}


def main(out):
    d, words = build()
    R6.write_kit(out, KIT, d, words)
    with open(os.path.join(out, EXPECT_FILE), 'w') as f:
        json.dump(expected(d), f, indent=1, allow_nan=False)
        f.write('\n')
    print('p208-run6 trial: jobs %d, direct calls %d, sets %d, words %d' % (len(d['jobs']), len(d['rs']), len(d['sets']), len(words)))
    print('streams with a letter: %s' % (', '.join('%s %s' % kv for kv in sorted(used.items()) if kv[1]) or 'none'))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: gen_p208_run6_trial.py OUT_DIR')
    main(sys.argv[1])
