#!/usr/bin/env python3
"""Static check of drivers/ref_g4fn.m (P2-12 sections 2 and 7). No MATLAB is needed and nothing is executed. It reads the file with
tools/check_g4_static.py (same checks of header, brackets, blocks and names, with the wider list of MATLAB functions a driver needs) and adds:
- line 10: str2double stands in typed only, once on the whole cell and once on a single text;
- functions are called by a name of the kit in run_call only, after resolve and never_start; rng stands there only;
- the only toolbox names in code are threshold_absolute and threshold_proportional (construct); names of functions that must not start are texts;
- no time, memory or runner path reaches a record (ruling E2, tools/g3_record_taint.py);
- every record goes through split_complex before it is written, and split_complex asks isreal(v) (ruling 143 section 3);
- the list of loaded files (inmem) is made in reached_files only, which touches no record (ruling 143 section 2).
Usage: check_g4fn_static.py [root]
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_g4_static as S  # noqa: E402
import g3_record_taint as T  # noqa: E402

TOOLBOX = {'threshold_absolute', 'threshold_proportional'}
HARNESS = {'g3_record', 'g3_rules', 'g4_refuse', 'g4_threshold', 'g4e_dist_bin'}
DRIVER = {'addpath', 'cell', 'copyfile', 'delete', 'dir', 'endsWith', 'fclose', 'feval', 'fieldnames', 'fileparts', 'fileread', 'fopen', 'fprintf', 'fread',
          'fullfile', 'getenv', 'hex2num', 'imag', 'inmem', 'isfile', 'isfolder', 'isreal', 'real', 'jsondecode', 'lastwarn', 'maxNumCompThreads', 'mfilename', 'mkdir', 'nargin', 'num2cell', 'num2hex', 'rand',
          'rehash', 'reshape', 'rng', 'startsWith', 'str2func', 'struct', 'tic', 'toc', 'typecast', 'unique', 'version', 'warning', 'which'}
ONLY_IN = {'feval': {'run_call'}, 'str2func': {'run_call'}, 'rng': {'run_call'}, 'rand': {'ref_g4fn'}, 'toc': {'ref_g4fn'}, 'tic': {'ref_g4fn'}, 'str2double': {'typed'},
           'threshold_absolute': {'construct'}, 'threshold_proportional': {'construct'}, 'inmem': {'reached_files'}, 'fprintf': {'reached_files'}}


def patched():
    """check_g4_static for a driver: try and catch are blocks, catch sets its variable, more MATLAB functions are allowed."""
    S.KEYWORDS.update({'try', 'catch'})
    S.OPENERS.add('try')
    S.MATLAB.update(DRIVER)
    S.TOOLBOX['ref_g4fn'] = TOOLBOX | HARNESS
    if not hasattr(S, 'plain_assigned'):
        S.plain_assigned = S.assigned

        def assigned(st):
            if st and st[0][1] == 'catch':
                return {t[1] for t in st[1:2]}
            got = S.plain_assigned(st)
            if st and st[0][0] == 'id' and st[0][1] not in S.KEYWORDS and not got:          # a.b(c).(d) = ...
                eq = [k for k, t in enumerate(st) if t[0] == 'op' and t[1] == '=']
                if eq and st[1][1] == '.':
                    return {st[0][1]}
            return got
        S.assigned = assigned


def functions(text):
    """name -> statements (lists of tokens), and the names of its calls"""
    toks, _ = S.tokens(text)
    sts, _ = S.statements(toks)
    out, cur = {}, None
    for st in sts:
        if st[0][1] == 'function':
            eq = [k for k, t in enumerate(st) if t[1] == '=']
            cur = next(t[1] for t in st[(eq[0] if eq else 0) + 1:] if t[0] == 'id')
            out[cur] = []
        elif cur:
            out[cur].append(st)
    return out


def line10(fns):
    """the arguments of str2double in typed, as text"""
    return [''.join(t[1] for t in st[k + 1:S.closing(st, k + 1) + 1]) for st in fns.get('typed', []) for k, t in enumerate(st) if t[1] == 'str2double']


def check(root):
    patched()
    path = pathlib.Path(root) / 'drivers' / 'ref_g4fn.m'
    if not path.exists():
        print('FAIL drivers/ref_g4fn.m is missing')
        return 1
    errs = S.check_file(path, set())
    text = path.read_bytes().decode('ascii', 'replace')
    fns = functions(text)
    if line10(fns) != ['(texts)', '(texts{k})']:
        errs.append('line 10 must call str2double on the whole cell and on each text: %s' % line10(fns))
    for fn, sts in fns.items():
        for st in sts:
            for k, t in enumerate(st):
                if t[0] == 'id' and t[1] in ONLY_IN and fn not in ONLY_IN[t[1]] and not (k and st[k - 1][1] == '.'):
                    errs.append('line %d: %s stands in %s' % (t[2], t[1], fn))
    order = [t[1] for st in fns.get('ref_g4fn', []) for t in st if t[0] == 'id' and t[1] in ('resolve', 'never_start', 'run_call')]
    if order != ['resolve', 'never_start', 'run_call']:
        errs.append('the main loop must run resolve, never_start and run_call once each, in this order: %s' % order)
    after = [''.join(t[1] for t in st) for st in fns.get('ref_g4fn', [])]
    after = after[next((k for k, s in enumerate(after) if 'run_call(' in s), len(after)):]
    split = next((k for k, s in enumerate(after) if s == 'rec=split_complex(rec)'), len(after))
    written = next((k for k, s in enumerate(after) if s.startswith('g3_record(emit,')), -1)
    if not split < written:
        errs.append('the main loop must split complex results before it writes the record')
    if ['if', 'isreal', '(', 'v', ')'] not in [[t[1] for t in st] for st in fns.get('split_complex', [])]:
        errs.append('split_complex must ask isreal(v) of every output')
    if any(t[1] == 'rec' for st in fns.get('reached_files', []) for t in st):
        errs.append('reached_files must not touch a record')
    errs += T.record_leaks(text, 'ref_g4fn.m', ())
    print(('FAIL ' if errs else 'ok   ') + 'drivers/ref_g4fn.m')
    for e in errs:
        print('     ' + e)
    return int(bool(errs))


if __name__ == '__main__':
    sys.exit(check(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent))
