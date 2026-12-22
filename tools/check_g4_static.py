#!/usr/bin/env python3
"""Static check of the G4 bodies and refusals (drivers/g4/arme, drivers/g4/g4_refuse.m, drivers/g4/g4_threshold.m). No MATLAB is needed and
nothing is executed. Follows P2-12 sections 4 and 5.

Per file: plain ASCII without tabs; the first line declares the function of the file's name; the header says from which spec sections it was
written and that no toolbox file was used; brackets and blocks close; every name that is read is a variable of its function, a function of
these files, or one of the MATLAB functions listed here. So a toolbox call, a random draw, a file access or a misspelt variable fails.
Per folder: exactly the bodies of P2-12; the only toolbox call is clustering_coef_wd in g4e_clust_wei; the files whose additions must run
strictly left to right use no sum and no prod; the error ids are the ruled ones.
Prints one line per file and exits 1 on any failure. Usage: check_g4_static.py [root]
"""
import pathlib
import re
import sys

ARME = ['g4e_betw_bin', 'g4e_betw_wei', 'g4e_clust_wei', 'g4e_dist_bin', 'g4e_eigcent', 'g4e_floyd', 'g4e_kcoreness_bd', 'g4e_path_trans',
        'g4e_paths', 'g4e_search_info', 'g4e_walk']
REFUSE = ['g4_refuse', 'g4_threshold']
TOOLBOX = {'g4e_clust_wei': {'clustering_coef_wd'}}
NO_SUM = {'g4e_betw_wei', 'g4e_floyd', 'g4e_walk', 'g4e_path_trans'}
KEYWORDS = {'function', 'end', 'if', 'else', 'elseif', 'for', 'while', 'switch', 'case', 'otherwise', 'break', 'continue', 'return', 'true', 'false'}
OPENERS = {'function', 'if', 'for', 'while', 'switch'}
MATLAB = {'abs', 'all', 'any', 'char', 'diag', 'double', 'eig', 'error', 'eye', 'false', 'find', 'floor', 'full', 'ind2sub', 'isempty', 'iscell',
          'isequal', 'isfinite', 'isinf', 'isnan', 'log2', 'max', 'min', 'nnz', 'numel', 'ones', 'regexp', 'repmat', 'size', 'sprintf',
          'str2double', 'strcmp', 'sum', 'tril', 'triu', 'true', 'zeros', 'Inf', 'NaN', 'varargin'}
IDS = {
    'g4_refuse': {'GV:construct:notSquare', 'GV:construct:nonFinite', 'GV:construct:pvalues', 'GV:construct:regions', 'GV:measure:negativeWeights',
                  'GV:measure:lengthOverflow', 'GV:measure:asymmetric', 'GV:measure:tooLarge', 'GV:measure:badPartition', 'GV:random:noSwap',
                  'GV:random:zeroMean', 'GV:measure:swpNoWeight', 'GV:measure:notBinary', 'GV:measure:selfLoop',
                  'CPM:engine:uncoveredReduction'},
    'g4_threshold': {'GV:construct:threshold'},
    'g4e_walk': {'GV:measure:pathWalk'},
}


def tokens(text):
    """[(kind, value, line)] with kind id, num, str, op, nl. Comments are dropped, a line that ends in ... goes on."""
    out, errs = [], []
    for no, line in enumerate(text.split('\n'), 1):
        i, n, cont = 0, len(line), False
        while i < n:
            c = line[i]
            if c == '%':
                break
            if line.startswith('...', i):
                cont = True
                break
            if c in ' \t':
                i += 1
                continue
            m = re.match(r'[A-Za-z]\w*', line[i:])
            if m:
                out.append(('id', m.group(), no))
                i += m.end()
                continue
            m = re.match(r'(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?(?!\w)', line[i:])
            if m:
                out.append(('num', m.group(), no))
                i += m.end()
                continue
            if c == "'":
                glued = i > 0 and line[i - 1] not in ' \t' and (line[i - 1].isalnum() or line[i - 1] in "_)]}.'")
                if glued:
                    out.append(('op', "'", no))
                    i += 1
                    continue
                j = i + 1
                while j < n and (line[j] != "'" or line[j + 1:j + 2] == "'"):
                    j += 2 if line[j] == "'" else 1
                if j >= n:
                    errs.append(f'line {no}: a text does not close')
                    break
                out.append(('str', line[i + 1:j].replace("''", "'"), no))
                i = j + 1
                continue
            two = line[i:i + 2]
            if two in ('==', '~=', '<=', '>=', '&&', '||', './', '.*', '.^', ".'"):
                out.append(('op', two, no))
                i += 2
                continue
            if c not in '()[]{},;:=<>&|~+-*/\\^.@':
                errs.append(f'line {no}: unexpected character {c!r}')
            out.append(('op', c, no))
            i += 1
        if not cont:
            out.append(('nl', '', no))
    return out, errs


def statements(toks):
    """Split at line ends, semicolons and commas outside brackets; checks the brackets on the way."""
    pair, stack, cur, out, errs = {')': '(', ']': '[', '}': '{'}, [], [], [], []
    for t in toks:
        if t[0] == 'op' and t[1] in '([{':
            stack.append(t[1])
        elif t[0] == 'op' and t[1] in pair:
            if not stack or stack.pop() != pair[t[1]]:
                errs.append(f'line {t[2]}: {t[1]} does not fit')
        if not stack and (t[0] == 'nl' or (t[0] == 'op' and t[1] in ';,')):
            if cur:
                out.append(cur)
            cur = []
        elif t[0] == 'nl':
            errs.append(f'line {t[2]}: an open bracket at the end of the line')
            stack = []
            cur = []
        else:
            cur.append(t)
    return out, errs


def closing(st, k):
    d = 0
    for i in range(k, len(st)):
        if st[i][0] == 'op':
            d += (st[i][1] in '([{') - (st[i][1] in ')]}')
            if d == 0:
                return i
    return len(st) - 1


def assigned(st):
    """Names that a statement sets."""
    if not st:
        return set()
    if st[0][1] == 'for':
        return {st[1][1]}
    if st[0][1] == '[':
        e = closing(st, 0)
        if e + 1 < len(st) and st[e + 1][1] == '=':
            return {t[1] for t in st[1:e] if t[0] == 'id'}
    if st[0][0] == 'id' and st[0][1] not in KEYWORDS:
        k = 1
        while k < len(st) and st[k][0] == 'op' and st[k][1] in '({':
            k = closing(st, k) + 1
        if k < len(st) and st[k][0] == 'op' and st[k][1] == '=':
            return {st[0][1]}
    return set()


def check_file(path, known):
    name, errs = path.stem, []
    raw = path.read_bytes()
    try:
        text = raw.decode('ascii')
    except UnicodeDecodeError:
        return ['not plain ASCII']
    if '\t' in text or '\r' in text or not text.endswith('\n'):
        errs.append('a tab, a carriage return or no line feed at the end')
    head = []
    for line in text.split('\n')[1:]:
        if not line.startswith('%'):
            break
        head.append(line)
    head = ' '.join(head)
    if 'P2-12 section' not in head or 'Written only from' not in head or 'not from any toolbox file' not in head:
        errs.append('the header does not name P2-12, the source sections and "not from any toolbox file"')
    toks, e1 = tokens(text)
    sts, e2 = statements(toks)
    errs += e1 + e2
    # split into functions: a function statement opens one; blocks are counted
    funcs, depth = [], 0
    for st in sts:
        first = st[0][1] if st[0][0] == 'id' else ''
        if first == 'function':
            if depth:
                errs.append(f'line {st[0][2]}: a function starts before the last one ended')
                depth = 0
            funcs.append([st])
        elif funcs:
            funcs[-1].append(st)
        else:
            errs.append('code before the first function')
            return errs
        if first in OPENERS:
            depth += 1
        elif first == 'end':
            depth -= 1
            if len(st) > 1:
                errs.append(f'line {st[0][2]}: text after end')
            if depth < 0:
                errs.append(f'line {st[0][2]}: one end too many')
                depth = 0
    if depth:
        errs.append(f'{depth} block(s) without end')
    sigs = []
    for f in funcs:
        ids = [t[1] for t in f[0][1:] if t[0] == 'id']
        eq = [k for k, t in enumerate(f[0]) if t[1] == '=']
        fn = next((t[1] for t in f[0][(eq[0] if eq else 0) + 1:] if t[0] == 'id'), '?')
        sigs.append((fn, set(ids) - {fn}))
    if not sigs or sigs[0][0] != name:
        errs.append(f'the first function is {sigs[0][0] if sigs else "missing"}, not {name}')
    local = {s[0] for s in sigs}
    if len(local) != len(sigs):
        errs.append('a function is declared twice')
    allowed = MATLAB | local | known | TOOLBOX.get(name, set())
    used_all = set()
    for f, (fn, params) in zip(funcs, sigs):
        names = set(params)
        for st in f[1:]:
            names |= assigned(st)
        for st in f[1:]:
            for k, t in enumerate(st):
                if t[0] != 'id' or t[1] in KEYWORDS:
                    continue
                if k and st[k - 1][1] == '.' and st[k - 1][0] == 'op':
                    continue                                              # a field
                used_all.add(t[1])
                if t[1] not in names and t[1] not in allowed:
                    errs.append(f'line {t[2]}: {t[1]} is neither a variable of {fn} nor an allowed function')
        for out in f[0][1:] if any(t[1] == '=' for t in f[0]) else []:
            if out[1] == '=':
                break
            if out[0] == 'id' and not any(out[1] in assigned(st) for st in f[1:]):
                errs.append(f'{fn}: the output {out[1]} is never set')
    if name in NO_SUM and used_all & {'sum'}:
        errs.append('sum in a file whose additions must be written out')
    for extra in TOOLBOX.get(name, set()) - used_all:
        errs.append(f'{extra} is not called')
    ids = {t[1] for t in toks if t[0] == 'str' and t[1].startswith(('GV:', 'CPM:'))}
    if ids != IDS.get(name, set()):
        errs.append(f'the error ids differ from the ruled ones: {sorted(ids ^ IDS.get(name, set()))}')
    return errs


def check(root):
    g4 = pathlib.Path(root) / 'drivers' / 'g4'
    bad = 0
    have = sorted(p.stem for p in (g4 / 'arme').glob('*'))
    if have != ARME:
        print(f'FAIL drivers/g4/arme holds {have}')
        bad += 1
    for folder, names in ((g4 / 'arme', ARME), (g4, REFUSE)):
        for n in names:
            p = folder / (n + '.m')
            errs = check_file(p, set(ARME) if folder.name == 'arme' else set()) if p.exists() else ['missing']
            print(('FAIL ' if errs else 'ok   ') + str(p.relative_to(root)))
            for e in errs:
                print('     ' + e)
            bad += bool(errs)
    return bad


if __name__ == '__main__':
    sys.exit(1 if check(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent) else 0)
