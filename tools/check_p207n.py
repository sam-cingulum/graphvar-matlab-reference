#!/usr/bin/env python3
"""The workflow ref-p207n.yml held to the steps of words-p207mf.yml, and the text of the generator tools/gen_p207n.py. Python 3 stdlib; nothing is executed.
tools/check_p207mf.py holds words-p207mf.yml itself to its rules.

usage: check_p207n.py [root]
exit 0 if every rule holds; a refusal is printed as "file: rule: what is wrong". A value that says "to be pinned" is listed; a run whose own P207_KIT (read
from the environment) says so is refused.

source   words-p207mf.yml holds each old text of CHANGES as often as it says
same     from the line "on:" on, ref-p207n.yml is words-p207mf.yml with CHANGES made and with a seed and a digest in the places of SEED and KIT
env      the seed is a text without a slash and the digest is one or "to be pinned"
numbers  tools/gen_p207n.py draws with random(), randint, randrange and shuffle only and imports only the modules of MODULES
public   no folder of a machine and nothing about results in the files of PUBLIC
"""
import ast
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_p207mf as W  # noqa: E402
import check_p207mf_static as S  # noqa: E402

FLOW, FROM = 'ref-p207n.yml', 'words-p207mf.yml'
MODULES = {'os', 'random', 'sys', 'gen_p207mf'}
PUBLIC = {'tools/gen_p207n.py': S.ABOUT, 'tools/test_gen_p207n.py': S.ABOUT, '.github/workflows/' + FLOW: W.ABOUT_RESULTS}
CHECKS = 'tools/check_p207mf.py tools/check_p207mf_static.py'
PROV = 'results/p207w/provenance'
MAKE = '          python3 -I -B tools/gen_p207mf.py "$P207_RUN" "$P207_SEED" "$P207_DRAWS" cases/p207w ' + PROV + '/names.txt | tee ' + PROV + '/kit.txt\n'
LIST = ' | tee ' + PROV + '/inputs_sha256.txt\n'
STATIC = '      - name: Static check of the four workflows (no MATLAB)\n        if: ' + W.APPROVED + '\n        run: '
# (old text, new text, how often the old one stands there), made in this order
CHANGES = [
    (W.INPUTS, 'on: workflow_dispatch\n', 1),
    ('  P207_RUN: "${{ inputs.run }}"\n', '', 1),
    ("  P207_SEED: \"${{ inputs.run == 'm' && '20261223' || inputs.run == 'f' && 'to be pinned' || 'trial' }}\"\n", '  P207_SEED: "SEED"\n', 1),
    ('  P207_DRAWS: "tools/draws_p207${{ inputs.run }}.json"\n', '  P207_KIT: "KIT"\n', 1),
    ('  P207_NAMES: "${{ inputs.names }}"\n', '', 1),
    (STATIC + 'python3 -I -B tools/check_p207mf.py .\n', STATIC.replace('four ', '')
     + '|\n          set -euo pipefail\n          python3 -I -B tools/check_p207mf.py .\n          python3 -I -B tools/check_p207n.py .\n', 1),
    ('name: Make the inputs of the chosen cases and check', 'name: Make the inputs, compare their digest with the pinned one and check', 1),
    (W.NAMES.replace('results/X', 'results/p207w'), '', 1),
    (MAKE, '          python3 -I -B tools/gen_p207n.py "$P207_SEED" cases/p207w | tee ' + PROV + '/kit.txt\n', 1),
    (LIST, LIST + W.PINNED.replace('results/X', 'results/p207w'), 1),
    ('sha256sum tools/gen_p207mf.py "$P207_DRAWS" ' + CHECKS, 'sha256sum tools/gen_p207n.py tools/gen_p207mf.py ' + CHECKS + ' tools/check_p207n.py', 1),
    ('        draw: [1, 2, 3, 4]\n', '        draw: [1, 2, 3, 4, 5, 6, 7, 8]\n', 1),
    ('words-p207mf', 'ref-p207n', 2),
    ('p207w', 'p207n', None),
]


def body(text):
    """from the line "on:" on"""
    return text[re.search(r'(?m)^on:', text).start():]


def derive(words, bad):
    """the text that ref-p207n.yml must have, with SEED and KIT in the places of its two values"""
    text = body(words)
    for k, (old, new, times) in enumerate(CHANGES):
        # the seed of ref-p207f.yml is pinned later, so its text may change
        if k == 2:
            old = next(iter(re.findall(r'(?m)^  P207_SEED: "[^"\n]*"\n', text)), old)
        if text.count(old) != times and (times is not None or old not in text):
            bad(FROM, 'source', '%d times, not %s: %s' % (text.count(old), times, old.strip().split('\n')[0][:100]))
        text = text.replace(old, new)
    return text


def check_flow(words, text, bad):
    """returns the values {SEED, KIT}"""
    want = derive(words, bad)
    text, values = body(text), {}
    for k in ('SEED', 'KIT'):
        m = re.findall(r'(?m)^  P207_%s: "([^"\n]*)"$' % k, text)
        if len(m) != 1:
            bad(FLOW, 'env', 'P207_%s stands there %d times' % (k, len(m)))
            return {}
        values[k] = m[0]
        text = text.replace('  P207_%s: "%s"\n' % (k, m[0]), '  P207_%s: "%s"\n' % (k, k))
    if text != want:
        a, b = text.split('\n'), want.split('\n')
        k = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        bad(FLOW, 'same', 'line %d from "on:" is another one: %s' % (k + 1, (a + [''] * len(b))[k].strip()[:120]))
    if not values['SEED'] or '/' in values['SEED'] or values['SEED'] == W.NOT_YET:
        bad(FLOW, 'env', 'the seed is no seed')
    if not (W.HEX.fullmatch(values['KIT']) and len(set(values['KIT'])) > 1 or values['KIT'] == W.NOT_YET):
        bad(FLOW, 'env', 'the digest of the kit is no digest')
    return values


def check_generator(text, bad):
    f = 'tools/gen_p207n.py'
    S.check_numbers(text, lambda rule, what: None if what.startswith('the modules are') else bad(f, rule, what))
    names = {a.name for x in ast.walk(ast.parse(text)) if isinstance(x, ast.Import) for a in x.names}
    if names != MODULES:
        bad(f, 'numbers', 'the modules are %s' % sorted(names))


def check(root):
    """([(file, rule, what is wrong)], {SEED, KIT})"""
    root, found = pathlib.Path(root), []
    bad = lambda *what: found.append(what)
    read = lambda f: (root / f).read_text(encoding='utf-8')
    values = check_flow(read('.github/workflows/' + FROM), read('.github/workflows/' + FLOW), bad)
    check_generator(read('tools/gen_p207n.py'), bad)
    for f, about in PUBLIC.items():
        for m in sorted({m[0] for m in about.finditer(read(f))}):
            bad(f, 'public', 'the text holds: %s' % m)
    return found, values


if __name__ == '__main__':
    problems, pins = check(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent)
    if W.NOT_YET in os.environ.get('P207_KIT', ''):
        problems.append(('this run', 'env', 'P207_KIT is still to be pinned'))
    print('P207N_' + ('FAIL' if problems else 'OK'), *(': '.join(p) for p in problems), sep='\n- ')
    if pins.get('KIT') == W.NOT_YET:
        print('to be pinned: %s: P207_KIT' % FLOW)
    sys.exit(1 if problems else 0)
