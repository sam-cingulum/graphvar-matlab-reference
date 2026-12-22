#!/usr/bin/env python3
"""P2-08 RUN 7 kit (tools/gen_p208_run7.py): the inputs of the run-7 battery (.github/workflows/ref-p208-run7.yml).

usage: python3 -I -B gen_p208_run7.py OUT_DIR [--gen DIR]
  --gen DIR    the folder holding tools/gen_p208_run6.py and tools/gen_p208.py (default: this file's folder). The sha256 of both is
               checked. It does not change the output.

Writes OUT_DIR/p208_run6_in.json and OUT_DIR/p208_run6_in.bin. The two files keep the names of run 6, because run 6's driver
(drivers/ref_p208_run6.m) reads them, and their format is that of tools/gen_p208_run6.py. The field `kit` says p208-run7.

Sets, three kinds:
  cl            contiguous blocks; every pair inside a block has the weight w, every other pair 0; then regions without an edge.
  cl, shuffled  the same, with the listed sizes first put in another order by the set's own stream.
  bg            gen_p208_run6.bg: random blocks. One stream per set, subject after subject.
Streams: random.Random(12208000 + sum(ord(c) * (i + 23))) per tag (rsfor7). A set's tag is its name. LETTER adds a letter to the tag of a
bg set; if a check of a set fails, the next letter is taken and the whole set is drawn again, up to j.
Checks: C1 every subject has an edge; C2 every subject of run7_t32 loses at least one edge and keeps at least one at each threshold used;
C3 the jobs, the sets, the subject counts, the labels and the region names fit together.
19 jobs, all in part md6. Deterministic; synthetic data only. gen_p208_run6.py and gen_p208.py are not changed.
"""
import hashlib
import importlib.util
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUN6_SHA = '4342c4b7964de23f8766b5475d42d21ddd36f7353a2522652868243be12527d8'   # tools/gen_p208_run6.py

J = 20270208
ID = 'run7-'
SET = 'run7_'
KIT = 'p208-run7'
LETTERS = ('', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j')
LETTER = {}           # set name -> the letter its stream starts from (absent: none)
THR_P = [0.06, 0.3]   # proportional
THR_A = [0.2, 0.85]   # absolute

K = None              # gen_p208_run6
used = {}             # bg set name -> the letter used

NAMES = ['V1', 'M', 'IPL', 'Pole', 'Insula', 'L Hippocampus', 'R Hippocampus', 'L_Amygdala', 'R_Amygdala', 'Lobule VIIb',
         'ctx-lh-bankssts', 'ctx-rh-bankssts', 'ctx.lh.G_front_sup', '7Networks_LH_Vis_1', '7Networks_RH_Default_PFC_12', 'Area 44',
         'Area 45.2', '1', '007', 'L-Thalamus proper', 'Cerebellum Crus 2 R', 'Brain-Stem', 'Left Inferior Frontal Gyrus pars orbital',
         'X_2.0-b', 'Frontal_Sup_Medial_L']
NAMESX = ['100% Area', '%d', '%s_1', 'a%%b', 'back\\\\slash', 'Area\\tail', 'Left\\nucleus', "it's", "'quoted'", 'say "x"', '"quoted"', 'V1, left',
          'V1; left', ' leading', 'trailing ', 'two  spaces', 'Twice', 'Twice', 'x_{1}^2', '=1+1', '(L) [R] {M}', '<b>&amp;', ' both ',
          '#1 @a !b ~c', 'end ']


def load_run6(gdir):
    """gen_p208_run6 as the module K, and through it gen_p208 as K.G"""
    global K
    p = os.path.join(gdir, 'gen_p208_run6.py')
    h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    if h != RUN6_SHA:
        sys.exit('STOP: %s has sha256 %s, expected %s' % (p, h, RUN6_SHA))
    spec = importlib.util.spec_from_file_location('gen_p208_run6', p)
    K = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(K)
    K.load_gen(gdir)


def stream(base, k):
    return lambda tag: random.Random(base + sum(ord(c) * (i + k) for i, c in enumerate(tag)))


rsfor7 = stream(12208000, 23)


# ---------------------------------------------------------------------------------------------------- the three kinds of sets
def cl(sizes, isolated=0, w=1.0):
    lab = K.labels_of(sizes)
    M = K.G.zeros(len(lab) + isolated)
    for i in range(len(lab)):
        for j in range(len(lab)):
            if i != j and lab[i] == lab[j]:
                M[i][j] = w
    return M


def shuffled(rsfor, name, sizes):
    s = list(sizes)
    rsfor(name).shuffle(s)
    return s


def edges(M):
    n = len(M)
    return sorted((M[i][j] for i in range(n) for j in range(i + 1, n) if M[i][j] != 0), reverse=True)


def cut_ok(M, thr, typ):
    """C2 for one symmetric subject: at each threshold at least one edge goes and at least one stays"""
    e, n = edges(M), len(M)
    for t in thr:
        left = int(math.floor(n * (n - 1) * t / 2 + 0.5)) if typ == 1 else sum(1 for x in e if x >= t)
        if not 0 < left < len(e):
            return False
    return True


def random_set(rsfor, name, sizes_list, cuts=(), letter=None, **kw):
    """a bg set, drawn again with the next letter until C1 and C2 hold; cuts: (thresholds, threshold type) pairs"""
    for t in LETTERS[LETTERS.index((LETTER if letter is None else letter).get(name, '')):]:
        rs = rsfor(name + t)
        R = [K.bg(rs, z, **kw) for z in sizes_list]
        if all(edges(M) for M in R) and all(cut_ok(M, thr, typ) for M in R for thr, typ in cuts):
            used[name] = t
            K.add(name, R)
            return
    sys.exit('STOP: %s fails its checks with every letter' % name)


# ---------------------------------------------------------------------------------------------------- sets
def make_sets():
    s21 = [7, 6, 6, 5, 5, 4, 4, 4, 3, 3, 3, 3, 3, 2, 2, 2, 2, 2, 2, 2, 2]
    s13 = [8, 7, 6, 6, 5, 5, 4, 4, 3, 3, 2, 2, 2]
    K.add('run7_c21', [cl(shuffled(rsfor7, 'run7_c21', s21)) for _ in range(2)])
    K.add('run7_c21e', [cl([3] * 21) for _ in range(2)])
    K.add('run7_c13', [cl(shuffled(rsfor7, 'run7_c13', s13)) for _ in range(2)])
    K.add('run7_c22', [cl([3] * 22) for _ in range(2)])
    random_set(rsfor7, 'run7_i25', [[7, 6, 5, 4, 1, 1, 1]] * 3, zero_nodes=(22, 23, 24), pin=0.9, pout=0.05)
    random_set(rsfor7, 'run7_m9', [[9, 8, 8, 7, 6, 6, 5, 5, 4]] * 3, pin=0.9, pout=0.03)
    random_set(rsfor7, 'run7_q40', [[7, 6, 6, 5, 5, 4, 4, 3]] * 3 + [[5, 5, 4, 4, 4, 4, 3, 3, 3, 3, 2]] * 4, pin=0.95, pout=0.02)
    random_set(rsfor7, 'run7_c212', [[130, 45, 25, 12]], pin=0.35, pout=0.02)
    random_set(rsfor7, 'run7_t32', [[9, 8, 8, 7]] * 3, cuts=((THR_P, 1), (THR_A, 2)), pin=0.8, pout=0.35)
    K.add('run7_o2', [cl([2], w=0.75) for _ in range(2)])
    K.add('run7_q5', [cl([2], isolated=3) for _ in range(2)])
    for n in (5, 13, 19):
        K.add('run7_o%d' % n, [cl([n]) for _ in range(3)])
    K.add('run7_l24', [cl([12, 12])] + [cl([24]) for _ in range(9)])


# ---------------------------------------------------------------------------------------------------- jobs
def md(prefix, jid, st, algo, **kw):
    """one job of part md6: arm G with the display step; every field not named has gen_p208.job()'s default"""
    K.G.job(prefix + 'md-' + jid, 'md6', set=st, nsub=len(K.G.sets[st]['subjects']), algo=algo, hz=1, recW=0, noP=0, thrEmpty=0, **kw)


def npt(nperm):
    return {'nperm': nperm, 'doZh': 1, 'doMInVIn': 1, 'core': 'G', 'negz': 0}


def make_jobs():
    def job(jid, st, **kw):
        md(ID, jid, SET + st, 1 if jid.endswith('-L') else 0, **kw)
    job('c21-L', 'c21')
    job('c21e-L', 'c21e')
    job('c13-L', 'c13')
    job('c22-L', 'c22')
    job('iso-L', 'i25')
    job('m9-L', 'm9')
    job('m9-N', 'm9')
    job('gc2-m-L', 'q40', kind='gc2', labels=K.lab(('A', 3), ('B', 4)), np=npt(2))
    job('c212-L', 'c212')
    job('thr-p2-L', 't32', thr=THR_P, thrType=1)
    job('thr-a2-L', 't32', thr=THR_A, thrType=2)
    job('o2-L', 'o2')
    job('q5-L', 'q5')
    job('o5-L', 'o5')
    job('o13-N', 'o13')
    job('o19-L', 'o19')
    job('l24-L', 'l24')
    job('names-L', 'i25', regionNames=NAMES)
    job('namesx-L', 'i25', regionNames=NAMESX)


def check_kit(njobs, nsets):
    """C1 on every subject, and C3"""
    G = K.G
    for name, s in G.sets.items():
        for x in s['subjects']:
            if not any(G.W[x['off']:x['off'] + x['n'] ** 2]):
                sys.exit('STOP: C1: %s %s has no edge' % (name, x['name']))
    if len(G.jobs) != njobs or len(G.sets) != nsets or len(set(j['id'] for j in G.jobs)) != njobs or any(j['part'] != 'md6' for j in G.jobs):
        sys.exit('STOP: C3: %d jobs, %d sets' % (len(G.jobs), len(G.sets)))
    for j in G.jobs:
        s = G.sets[j['set']]
        if j['nsub'] != len(s['subjects']) or (j['kind'] == 'gc2' and len(j['labels']) != j['nsub']):
            sys.exit('STOP: C3: subjects or labels of %s' % j['id'])
        r = j.get('regionNames')
        if r is not None and (len(r) != s['n'] or any(not x or not x.isascii() or set(x) & set('\t\r\n') for x in r)):
            sys.exit('STOP: C3: region names of %s' % j['id'])
    if {j['set'] for j in G.jobs} != set(G.sets):
        sys.exit('STOP: C3: a set without a job')


def clear(seed):
    G = K.G
    del G.W[:]
    G.sets.clear()
    del G.jobs[:]
    used.clear()
    G.J = seed


def build():
    clear(J)
    make_sets()
    make_jobs()
    check_kit(19, 15)
    G = K.G
    return {'J': J, 'sets': G.sets, 'jobs': G.jobs, 'cmp': [], 'rs': [], 'kit': KIT}, list(G.W)


def main(argv):
    if len(argv) not in (2, 4) or (len(argv) == 4 and argv[2] != '--gen'):
        sys.exit('usage: gen_p208_run7.py OUT_DIR [--gen DIR]')
    load_run6(argv[3] if len(argv) == 4 else HERE)
    d, words = build()
    K.write_kit(argv[1], K.KIT, d, words)
    print('p208-run7: jobs %d, sets %d, words %d' % (len(d['jobs']), len(d['sets']), len(words)))
    print('streams with a letter: %s' % (', '.join('%s %s' % kv for kv in sorted(used.items()) if kv[1]) or 'none'))


if __name__ == '__main__':
    main(sys.argv)
