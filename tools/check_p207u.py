#!/usr/bin/env python3
"""The workflow ref-p207u.yml held to the steps of ref-p207t.yml, and the text of the generator tools/gen_p207u.py. Python 3 stdlib; nothing is executed.
The rules are those of tools/check_p207t.py, which read the two files here with their names put back. The generator of ref-p207u makes everything itself: it
imports no other generator.

usage: check_p207u.py [root]
exit 0 if every rule holds; a refusal is printed as "file: rule: what is wrong". A value that says "to be pinned" is listed; a run whose own P207_KIT (read
from the environment) says so is refused.

names    ref-p207u.yml holds each text of ADDED once and names nothing else of ref-p207t
numbers  tools/gen_p207u.py draws with whole-number draws and shuffle only and imports only the modules of MODULES, none of them a generator
public   as in tools/check_p207n.py and tools/check_p207t.py, for the files of ref-p207u
the others, source, same and env: see tools/check_p207n.py
"""
import ast
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_p207t as Q  # noqa: E402

N = Q.N
FLOW, GEN = 'ref-p207u.yml', 'tools/gen_p207u.py'
MODULES = {'hashlib', 'os', 'random', 'struct', 'sys'}
PUBLIC = {f.replace('p207t', 'p207u'): about for f, about in Q.PUBLIC.items()}
PUBLIC.update({'tools/check_p207u.py': N.S.ABOUT, 'tools/test_check_p207u.py': N.S.ABOUT})
# (text of ref-p207u.yml, the same place in ref-p207t.yml)
ADDED = [('          python3 -I -B tools/check_p207t.py .\n          python3 -I -B tools/check_p207u.py .\n', '          python3 -I -B tools/check_p207t.py .\n'),
         (' tools/check_p207t.py tools/check_p207u.py | tee', ' tools/check_p207t.py | tee'),
         ('sha256sum tools/gen_p207u.py tools/gen_p207t.py ', 'sha256sum tools/gen_p207t.py ')]


def back(text, bad):
    """the text with the names of ref-p207t.yml"""
    text = N.body(text)
    for new, old in ADDED:
        if text.count(new) != 1:
            bad(FLOW, 'names', '%d times, not once: %s' % (text.count(new), new.strip().split('\n')[-1]))
        text = text.replace(new, old.replace('p207t', 'p207u'))
    if 'p207t' in text:
        bad(FLOW, 'names', 'p207t at another place')
    return text.replace('p207u', 'p207t')


def check_flow(words, text, bad):
    """returns the values {SEED, KIT}"""
    here = lambda f, *what: bad(f.replace('p207t', 'p207u'), *what)
    return Q.check_flow(words, back(text, bad), here)


def check_generator(text, bad):
    N.S.check_numbers(text, lambda rule, what: None if what.startswith('the modules are') else bad(GEN, rule, what))
    names = {a.name for x in ast.walk(ast.parse(text)) if isinstance(x, ast.Import) for a in x.names}
    if names != MODULES:
        bad(GEN, 'numbers', 'the modules are %s' % sorted(names))


def check(root):
    """([(file, rule, what is wrong)], {SEED, KIT})"""
    root, found = pathlib.Path(root), []
    bad = lambda *what: found.append(what)
    read = lambda f: (root / f).read_text(encoding='utf-8')
    values = check_flow(read('.github/workflows/' + N.FROM), read('.github/workflows/' + FLOW), bad)
    check_generator(read(GEN), bad)
    for f, about in PUBLIC.items():
        for m in sorted({m[0] for m in about.finditer(read(f))}):
            bad(f, 'public', 'the text holds: %s' % m)
    return found, values


if __name__ == '__main__':
    problems, pins = check(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent)
    if N.W.NOT_YET in os.environ.get('P207_KIT', ''):
        problems.append(('this run', 'env', 'P207_KIT is still to be pinned'))
    print('P207U_' + ('FAIL' if problems else 'OK'), *(': '.join(p) for p in problems), sep='\n- ')
    if pins.get('KIT') == N.W.NOT_YET:
        print('to be pinned: %s: P207_KIT' % FLOW)
    sys.exit(1 if problems else 0)
