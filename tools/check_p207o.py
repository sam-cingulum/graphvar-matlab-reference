#!/usr/bin/env python3
"""The workflow ref-p207o.yml held to the steps of ref-p207n.yml, and the text of the generator tools/gen_p207o.py. Python 3 stdlib; nothing is executed.
The rules are those of tools/check_p207n.py, which read the two files here with their names put back.

usage: check_p207o.py [root]
exit 0 if every rule holds; a refusal is printed as "file: rule: what is wrong". A value that says "to be pinned" is listed; a run whose own P207_KIT (read
from the environment) says so is refused.

names    ref-p207o.yml holds each text of ADDED once and names nothing else of ref-p207n
the others, source, same, env, numbers and public: see tools/check_p207n.py
"""
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_p207n as N  # noqa: E402

FLOW, GEN = 'ref-p207o.yml', 'tools/gen_p207o.py'
PUBLIC = {f.replace('p207n', 'p207o'): about for f, about in N.PUBLIC.items()}
# (text of ref-p207o.yml, the same place in ref-p207n.yml)
ADDED = [('          python3 -I -B tools/check_p207n.py .\n          python3 -I -B tools/check_p207o.py .\n', '          python3 -I -B tools/check_p207n.py .\n'),
         (' tools/check_p207n.py tools/check_p207o.py | tee', ' tools/check_p207n.py | tee')]


def back(text, bad):
    """the text with the names of ref-p207n.yml"""
    text = N.body(text)
    for new, old in ADDED:
        if text.count(new) != 1:
            bad(FLOW, 'names', '%d times, not once: %s' % (text.count(new), new.strip().split('\n')[-1]))
        text = text.replace(new, old.replace('p207n', 'p207o'))
    if 'p207n' in text:
        bad(FLOW, 'names', 'p207n at another place')
    return text.replace('p207o', 'p207n')


def check(root):
    """([(file, rule, what is wrong)], {SEED, KIT})"""
    root, found = pathlib.Path(root), []
    bad = lambda *what: found.append(what)
    here = lambda f, *what: bad(f.replace('p207n', 'p207o'), *what)
    read = lambda f: (root / f).read_text(encoding='utf-8')
    values = N.check_flow(read('.github/workflows/' + N.FROM), back(read('.github/workflows/' + FLOW), bad), here)
    N.check_generator(read(GEN), here)
    for f, about in PUBLIC.items():
        for m in sorted({m[0] for m in about.finditer(read(f))}):
            bad(f, 'public', 'the text holds: %s' % m)
    return found, values


if __name__ == '__main__':
    problems, pins = check(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent)
    if N.W.NOT_YET in os.environ.get('P207_KIT', ''):
        problems.append(('this run', 'env', 'P207_KIT is still to be pinned'))
    print('P207O_' + ('FAIL' if problems else 'OK'), *(': '.join(p) for p in problems), sep='\n- ')
    if pins.get('KIT') == N.W.NOT_YET:
        print('to be pinned: %s: P207_KIT' % FLOW)
    sys.exit(1 if problems else 0)
