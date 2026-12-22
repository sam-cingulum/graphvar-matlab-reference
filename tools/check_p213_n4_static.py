#!/usr/bin/env python3
"""Static check of the P2-13 probe N4: drivers/ref_p213_n4.m and the stand-ins drivers/p213/{script,record}/group_handler.m. No MATLAB is
needed and nothing is executed. It reads the files with tools/check_g4_static.py (plain ASCII, brackets, blocks, names) and
tools/g3_record_taint.py (ruling E2: no time, memory or runner path in a record), and adds:
- the header names the P2-13 battery design and says that no toolbox file was used;
- no arithmetic on matrix values: no * / ^ in any form, no sum, prod or the like; + and - stand only before the number 1;
- the stand-ins call nothing of GraphVar but, in "record", the byte copy, exactly once per kind of call;
- random numbers stand in one_run only: rng(c.seed, 'twister') and rand(1, 4); the two calls of GraphVar stand there once each.
Usage: check_p213_n4_static.py [root]
"""
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_g4_static as S  # noqa: E402
import g3_record_taint as T  # noqa: E402

DRIVER = 'drivers/ref_p213_n4.m'
STANDINS = {'drivers/p213/script/group_handler.m': set(), 'drivers/p213/record/group_handler.m': {'p213_group_handler'}}
ALLOWED = {'addpath', 'cell', 'cellfun', 'cellstr', 'clear', 'contains', 'delete', 'evalc', 'fclose', 'fieldnames', 'fileparts', 'fileread',
           'fopen', 'fprintf', 'fread', 'fullfile', 'fwrite', 'isfile', 'isfolder', 'issparse', 'jsondecode', 'jsonencode', 'linspace',
           'mfilename', 'mkdir', 'num2hex', 'path', 'pathsep', 'rand', 'rehash', 'reshape', 'rmpath', 'rng', 'round', 'sparse', 'strrep',
           'strsplit', 'struct', 'tic', 'toc', 'unique', 'vertcat', 'warning', 'which'}
BANNED = {'sum', 'prod', 'cumsum', 'cumprod', 'diff', 'dot', 'cross', 'kron', 'mean', 'norm', 'trace', 'accumarray', 'plus', 'minus', 'times',
          'mtimes', 'rdivide', 'mrdivide', 'power', 'mpower', 'bsxfun', 'arrayfun', 'eval', 'feval', 'str2func'}
EVALC = ['[S, q] = genlouvain(B);', 'S = genlouvain_multislice(W{:});']


def patched():
    """check_g4_static for these files: try, catch and global are known, and the list of MATLAB functions is wider"""
    S.KEYWORDS.update({'try', 'catch', 'global'})
    S.OPENERS.add('try')
    S.MATLAB.update(ALLOWED)
    if hasattr(S, 'plain_assigned_p213'):
        return
    S.plain_assigned_p213 = S.assigned

    def assigned(st):
        if st and st[0][1] in ('catch', 'global'):
            return {t[1] for t in st[1:] if t[0] == 'id'}
        got = S.plain_assigned_p213(st)
        got = got | {t[1] for k, t in enumerate(st) if t[0] == 'id' and k > 1 and st[k - 1][1] == '(' and st[k - 2][1] == '@'}   # @(p) ...
        if st and len(st) > 1 and st[0][0] == 'id' and st[0][1] not in S.KEYWORDS and st[1][1] in ('.', '(', '{'):   # a.b{c}.(d) = ...
            depth = 0
            for t in st:
                if t[0] == 'op':
                    depth += (t[1] in '([{') - (t[1] in ')]}')
                    if t[1] == '=' and depth == 0:
                        return got | {st[0][1]}
        return got
    S.assigned = assigned


def function_of(toks):
    """[(function, token index)] by position: the name that the last function statement declares"""
    out, cur, k = [], '', 0
    while k < len(toks):
        if toks[k][1] == 'function' and toks[k][0] == 'id':
            j = k
            while toks[j][0] != 'nl':
                j += 1
            head = toks[k + 1:j]
            eq = [i for i, t in enumerate(head) if t[1] == '=']
            cur = next(t[1] for t in head[(eq[0] if eq else -1) + 1:] if t[0] == 'id')
        out.append(cur)
        k += 1
    return out


def check_one(path, extra):
    errs = [e for e in S.check_file(path, extra) if not e.startswith('the header does not name P2-12')]
    text = path.read_bytes().decode('ascii', 'replace')
    head = ' '.join(line for line in text.split('\n')[1:8] if line.startswith('%'))
    for need in ('P2-13 battery design section', 'Written only from', 'not from any toolbox file'):
        if need not in head:
            errs.append(f'the header lacks "{need}"')
    toks, _ = S.tokens(text)
    for k, t in enumerate(toks):
        if t[0] == 'op' and t[1] in ('*', '/', '\\', '^', '.*', './', '.^'):
            errs.append(f'line {t[2]}: arithmetic {t[1]}')
        if t[0] == 'op' and t[1] in '+-' and toks[k + 1][:2] != ('num', '1'):
            errs.append(f'line {t[2]}: {t[1]} before something other than the number 1')
        if t[0] == 'id' and t[1] in BANNED:
            errs.append(f'line {t[2]}: {t[1]} is not allowed here')
    errs += T.record_leaks(text, path.name, ())
    return errs, toks


def check(root):
    patched()
    root, bad = pathlib.Path(root), 0
    results = []
    for rel, extra in STANDINS.items():
        path = root / rel
        if not path.exists():
            results.append((rel, ['missing']))
            continue
        errs, toks = check_one(path, extra)
        calls = [toks[k + 2][1] for k, t in enumerate(toks) if t[1] == 'p213_group_handler' and toks[k + 1][1] == '(']
        if calls != (['assign', 'move', 'return'] if extra else []):
            errs.append(f'the calls of the byte copy are {calls}')
        if [t[1] for t in toks if t[0] == 'id' and t[1] in ('rng', 'rand', 'fopen', 'evalc')]:
            errs.append('a stand-in draws, writes or evaluates')
        results.append((rel, errs))
    path = root / DRIVER
    if path.exists():
        errs, toks = check_one(path, set())
        where = function_of(toks)
        for k, t in enumerate(toks):
            if t[0] == 'id' and t[1] in ('rng', 'rand', 'evalc') and where[k] != 'one_run':
                errs.append(f'line {t[2]}: {t[1]} stands in {where[k]}')
        after = [''.join(x[1] for x in toks[k:S.closing(toks, k + 1) + 1]) for k, t in enumerate(toks) if t[1] in ('rng', 'rand') and t[0] == 'id']
        if after != ['rng(c.seed,twister)', 'rand(1,4)']:
            errs.append(f'the random calls are {after}')
        got = [toks[k + 2][1] for k, t in enumerate(toks) if t[1] == 'evalc']
        if got != EVALC:
            errs.append(f'the calls of GraphVar are {got}')
    else:
        errs = ['missing']
    results.append((DRIVER, errs))
    for rel, errs in results:
        print(('FAIL ' if errs else 'ok   ') + rel)
        for e in errs:
            print('     ' + e)
        bad += bool(errs)
    return bad


if __name__ == '__main__':
    sys.exit(1 if check(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent) else 0)
