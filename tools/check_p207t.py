#!/usr/bin/env python3
"""The workflow ref-p207t.yml held to the steps of ref-p207o.yml, and the text of the generator tools/gen_p207t.py. Python 3 stdlib; nothing is executed.
The rules are those of tools/check_p207o.py, which read the two files here with their names put back.

usage: check_p207t.py [root]
exit 0 if every rule holds; a refusal is printed as "file: rule: what is wrong". A value that says "to be pinned" is listed; a run whose own P207_KIT (read
from the environment) says so is refused.

names    ref-p207t.yml holds each text of ADDED once and names nothing else of ref-p207o
numbers  tools/gen_p207t.py draws with random(), randint, randrange, shuffle, sample and choice only and imports only the modules of MODULES
the others, source, same, env and public: see tools/check_p207n.py
"""
import ast
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_p207o as O  # noqa: E402

N = O.N
FLOW, GEN = 'ref-p207t.yml', 'tools/gen_p207t.py'
MODULES = N.MODULES
PUBLIC = {f.replace('p207o', 'p207t'): about for f, about in O.PUBLIC.items()}
# (text of ref-p207t.yml, the same place in ref-p207o.yml)
ADDED = [('          python3 -I -B tools/check_p207o.py .\n          python3 -I -B tools/check_p207t.py .\n', '          python3 -I -B tools/check_p207o.py .\n'),
         (' tools/check_p207o.py tools/check_p207t.py | tee', ' tools/check_p207o.py | tee'),
         ('sha256sum tools/gen_p207t.py tools/gen_p207o.py ', 'sha256sum tools/gen_p207o.py ')]


def back(text, bad):
    """the text with the names of ref-p207o.yml"""
    text = N.body(text)
    for new, old in ADDED:
        if text.count(new) != 1:
            bad(FLOW, 'names', '%d times, not once: %s' % (text.count(new), new.strip().split('\n')[-1]))
        text = text.replace(new, old.replace('p207o', 'p207t'))
    if 'p207o' in text:
        bad(FLOW, 'names', 'p207o at another place')
    return text.replace('p207t', 'p207o')


def check_flow(words, text, bad):
    """returns the values {SEED, KIT}"""
    here = lambda f, *what: bad(f.replace('p207n', 'p207t').replace('p207o', 'p207t'), *what)
    return N.check_flow(words, O.back(back(text, bad), here), here)


def check_generator(text, bad):
    N.S.check_numbers(text, lambda rule, what: None if what.startswith('the modules are') or what.endswith((': r.sample', ': r.choice')) else bad(GEN, rule, what))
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
    print('P207T_' + ('FAIL' if problems else 'OK'), *(': '.join(p) for p in problems), sep='\n- ')
    if pins.get('KIT') == N.W.NOT_YET:
        print('to be pinned: %s: P207_KIT' % FLOW)
    sys.exit(1 if problems else 0)
