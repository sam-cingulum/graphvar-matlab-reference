#!/usr/bin/env python3
"""Static check of the files of the P2-07d batteries ref-p207m and ref-p207f and of a generated kit. No MATLAB is needed and nothing is executed.

usage: check_p207mf_static.py [root [folder of a generated kit]]
exit 0 if every rule holds; a refusal is printed as "rule: what is wrong".

driver   drivers/ref_p207d.m has the pinned digest
group    drivers/ref_p207mf.m: plain ASCII, one function, brackets and blocks close, only the names of NAMES, one call of ref_p207d inside try and catch,
         and the last error after the loop
numbers  tools/gen_p207mf.py draws with random(), randint, randrange and shuffle only, uses of math only ldexp and nan, and no power but of whole numbers
public   no folder of a machine and nothing about results in the files of PUBLIC
kit      blocks.txt names every block, each has one file of at most 33,000,000 bytes with n * n hex words per case, names are unique and can stand in a
         file name, keep.txt names cases of their block, and nothing else is in the folder
"""
import ast
import hashlib
import pathlib
import re
import sys

PIN = '6398eeed5f868b4bdb4144a2b9c00e4e74895bace17ba0e094fa84a5b332c18b'
LIMIT = 33_000_000
PUBLIC = ['drivers/ref_p207mf.m', 'tools/gen_p207mf.py', 'tools/gen_p207mf_trial.py', 'tools/fold_p207mf.py',
          'tools/test_gen_p207mf.py', 'tools/test_fold_p207mf.py']
ABOUT = re.compile(r'\b(?:expect|predict|forecast|mismatch|certif|verdict|refuted)\w*|/home/|/Users/', re.I)
KEYWORDS = {'function', 'if', 'for', 'try', 'catch', 'end', 'while', 'switch', 'else', 'elseif'}
NAMES = {'ref_p207mf', 'ref_p207d', 'bctDir', 'gvDir', 'mexDir', 'inDir', 'outDir', 'logDir', 'group', 'all', 'mine', 'bad', 'k', 'b', 't0', 'f', 'err', 'identifier',
         'message', 'name', 'splitlines', 'strtrim', 'fileread', 'fullfile', 'min', 'numel', 'isempty', 'error', 'tic', 'toc', 'dir', 'fprintf', 'strjoin'}
OUTPUTS = {'inv1': {'Z'}, 'mfpt1': {'probe_gehrd_A'}}


def check_group(text, bad):
    if not text.isascii():
        bad('group', 'a character that is not ASCII')
    code = '\n'.join(re.sub(r"'(?:[^'\n]|'')*'", "''", line).split('%')[0] for line in text.split('\n'))
    names = set(re.findall(r'[A-Za-z_]\w*', code)) - KEYWORDS
    if names - NAMES:
        bad('group', 'other names: %s' % sorted(names - NAMES))
    depth, blocks, back = 0, 0, {')': '(', ']': '[', '}': '{'}
    stack = []
    for t in re.findall(r'[A-Za-z_]\w*|[()\[\]{}]', code):
        if t in '([{':
            stack.append(t)
        elif t in back:
            if not stack or stack.pop() != back[t]:
                bad('group', 'a bracket does not close')
                return
        elif not stack and t in ('function', 'if', 'for', 'try', 'while', 'switch'):
            blocks += 1
        elif not stack and t == 'end':
            blocks -= 1
            depth += blocks < 0
    if stack or blocks or depth:
        bad('group', 'a bracket or a block does not close')
    if len(re.findall(r'\bfunction\b', code)) != 1 or not re.search(r'(?m)^function ref_p207mf\(bctDir, gvDir, mexDir, inDir, outDir, logDir, group\)$', code):
        bad('group', 'not one function with the seven arguments')
    call = '        ref_p207d(bctDir, gvDir, mexDir, fullfile(inDir, b), fullfile(outDir, b), logDir, f.name(7:end - 5));\n    catch err\n        bad{end + 1} = b;'
    if text.count(call) != 1 or len(re.findall(r'\bref_p207d\(', code)) != 1 or code.find('try') > code.find('ref_p207d('):
        bad('group', 'ref_p207d is called in another way')
    if not re.search(r"\nend\nif ~isempty\(bad\), error\('ref_p207mf:failed', [^\n]*\); end\nend\n*$", text):
        bad('group', 'the error after the last block is another one')


def check_numbers(text, bad):
    whole = lambda x: isinstance(x, ast.Constant) and type(x.value) is int
    names = set()
    for x in ast.walk(ast.parse(text)):
        if isinstance(x, ast.Import):
            names |= {a.name for a in x.names}
        elif isinstance(x, ast.ImportFrom):
            bad('numbers', 'from %s import' % x.module)
        elif isinstance(x, ast.BinOp) and isinstance(x.op, ast.Pow) and not whole(x.right):
            bad('numbers', 'line %d: a power that is not a whole number' % x.lineno)
        elif isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name):
            if x.value.id == 'r' and x.attr not in ('random', 'randint', 'randrange', 'shuffle') or x.value.id == 'math' and x.attr not in ('ldexp', 'nan') \
                    or x.value.id == 'random' and x.attr != 'Random':
                bad('numbers', 'line %d: %s.%s' % (x.lineno, x.value.id, x.attr))
    if names != {'hashlib', 'json', 'math', 'os', 'random', 'struct', 'sys'}:
        bad('numbers', 'the modules are %s' % sorted(names))


def check_kit(folder, bad):
    """returns (cases, blocks, bytes)"""
    folder = pathlib.Path(folder)
    order = (folder / 'blocks.txt').read_text().split('\n')
    if order != ['b%02d' % (k + 1) for k in range(len(order) - 1)] + [''] or len(order) < 2:
        bad('kit', 'blocks.txt')
        return 0, 0, 0
    order.pop()
    want, where, total = {'blocks.txt', 'keep.txt'}, {}, 0
    for b in order:
        fs = [p.name for p in (folder / b).iterdir()] if (folder / b).is_dir() else []
        if len(fs) != 1 or fs[0] not in ('p207d_inv1.json', 'p207d_mfpt1.json'):
            bad('kit', '%s holds %s' % (b, fs))
            continue
        want.add(b + '/' + fs[0])
        sort = fs[0][6:-5]
        key, a = {'inv1': ('mats', 'A'), 'mfpt1': ('graphs', 'W')}[sort]
        text = (folder / b / fs[0]).read_bytes()
        total += len(text)
        if len(text) > LIMIT:
            bad('kit', '%s has %d bytes' % (b, len(text)))
        start, end, at = b'{"%s":[' % key.encode(), b']}', 0
        if not text.startswith(start) or not text.endswith(end):
            bad('kit', '%s is no list of %s' % (b, key))
            continue
        at, stop = len(start), len(text) - len(end)
        head = re.compile(rb'\{"name":"([A-Za-z0-9_]{1,40})","n":([1-9][0-9]*),"%s":\[' % a.encode())
        while at < stop:
            m = head.match(text, at)
            if not m:
                bad('kit', '%s: no case at byte %d' % (b, at))
                break
            n2, at = int(m[2]) ** 2, m.end()
            words = text[at:at + 19 * n2 - 1]
            if len(words) != 19 * n2 - 1 or words.translate(None, b'0123456789abcdef') != b'""' + b',""' * (n2 - 1) or words[17::19].strip(b'"') \
                    or words[18::19].strip(b',') or text[at + len(words):at + len(words) + 2] != b']}':
                bad('kit', '%s: %s has other words than n * n' % (b, m[1].decode()))
                break
            at += len(words) + 2
            if m[1].decode() in where:
                bad('kit', '%s comes twice' % m[1].decode())
            where[m[1].decode()] = (b, sort)
            if at < stop:
                if text[at:at + 1] != b',' or at + 1 == stop:
                    bad('kit', '%s: no comma at byte %d' % (b, at))
                    break
                at += 1
    for line in (folder / 'keep.txt').read_text().splitlines():
        p = line.split('\t')
        if len(p) != 3 or where.get(p[1], ('', ''))[0] != p[0] or p[2] not in OUTPUTS[where[p[1]][1]]:
            bad('kit', 'keep.txt: %r' % line)
    got = {p.relative_to(folder).as_posix() for p in folder.rglob('*') if not p.is_dir()}
    if got != want:
        bad('kit', 'other files: %s' % sorted(got ^ want)[:5])
    return len(where), len(order), total


def check(root, kit=None):
    root, found = pathlib.Path(root), []
    bad = lambda rule, what: found.append((rule, what))
    if hashlib.sha256((root / 'drivers/ref_p207d.m').read_bytes()).hexdigest() != PIN:
        bad('driver', 'drivers/ref_p207d.m is not the pinned file')
    check_group((root / 'drivers/ref_p207mf.m').read_text(encoding='utf-8'), bad)
    check_numbers((root / 'tools/gen_p207mf.py').read_text(encoding='utf-8'), bad)
    for f in PUBLIC:
        for m in sorted({m[0] for m in ABOUT.finditer((root / f).read_text(encoding='utf-8'))}):
            bad('public', '%s holds: %s' % (f, m))
    if kit is not None:
        print('kit: %d cases, %d blocks, %d bytes' % check_kit(kit, bad))
    return found


if __name__ == '__main__':
    problems = check(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent, sys.argv[2] if len(sys.argv) > 2 else None)
    print('P207MF_STATIC_' + ('FAIL' if problems else 'OK'), *(': '.join(p) for p in problems), sep='\n- ')
    sys.exit(1 if problems else 0)
