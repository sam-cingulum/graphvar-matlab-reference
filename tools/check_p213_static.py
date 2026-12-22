#!/usr/bin/env python3
"""Static check of the P2-13 battery's driver drivers/ref_p213.m, and of the stand-ins that it shares with the probe N4. No MATLAB is needed and
nothing is executed. The rules are those of tools/check_p213_n4_static.py (plain ASCII, brackets, blocks, names, no arithmetic on matrix values,
no time, memory or runner path in a record), and for this driver:
- random numbers stand in one_run only: rng(r.stream, 'twister') and rand(1, 4);
- the only text evaluated is the one call of genlouvain_multislice, in one_run;
- the compiled part is called in one_sequence only: assign, move, return, once each;
- the start of a case is written before the case runs, and every file that is opened is closed in the same function.
Usage: check_p213_static.py [root]
"""
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_p213_n4_static as N  # noqa: E402

DRIVER = 'drivers/ref_p213.m'
EVALC = ['S = genlouvain_multislice(W{:});']
RANDOM = ['rng(r.stream,twister)', 'rand(1,4)']


def check_driver(path):
    N.S.MATLAB.update({'nnz', 'nzmax', 'isfield', 'regexp'})
    errs, toks = N.check_one(path, {'group_handler'})
    where = N.function_of(toks)
    ids = [(k, t[1], where[k]) for k, t in enumerate(toks) if t[0] == 'id']

    def called(k):
        return ''.join(x[1] for x in toks[k:N.S.closing(toks, k + 1) + 1])

    for k, name, f in ids:
        if name in ('rng', 'rand', 'evalc') and f != 'one_run' or name == 'group_handler' and f != 'one_sequence':
            errs.append(f'line {toks[k][2]}: {name} stands in {f}')
    got = [called(k) for k, name, _ in ids if name in ('rng', 'rand')]
    if got != RANDOM:
        errs.append(f'the random calls are {got}')
    got = [toks[k + 2][1] for k, name, _ in ids if name == 'evalc']
    if got != EVALC:
        errs.append(f'the calls of GraphVar are {got}')
    got = [toks[k + 2][1] for k, name, _ in ids if name == 'group_handler']
    if got != ['assign', 'move', 'return']:
        errs.append(f'the calls of the compiled part are {got}')
    main = [name for _, name, f in ids if f == 'ref_p213' and name in ('mark', 'one_sequence', 'one_run')]
    if main != ['mark', 'one_sequence', 'one_run']:
        errs.append(f'the order of a case is {main}')
    for f in sorted({f for _, _, f in ids}):
        n = [sum(name == x and g == f for _, name, g in ids) for x in ('fopen', 'fclose')]
        if n[0] != n[1]:
            errs.append(f'{f}: fopen {n[0]} times, fclose {n[1]} times')
    return errs


def check(root):
    root = pathlib.Path(root)
    bad = N.check(root)                                 # the stand-ins, and the probe's driver
    path = root / DRIVER
    errs = check_driver(path) if path.exists() else ['missing']
    print(('FAIL ' if errs else 'ok   ') + DRIVER)
    for e in errs:
        print('     ' + e)
    return bad + bool(errs)


if __name__ == '__main__':
    sys.exit(1 if check(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent) else 0)
