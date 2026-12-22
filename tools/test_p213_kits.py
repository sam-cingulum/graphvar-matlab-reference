#!/usr/bin/env python3
"""Both kits of the P2-13 battery, the trial's (tools/gen_p213_trial.py) and the real one (tools/gen_p213.py), have the form that drivers/ref_p213.m
reads. MATLAB's jsondecode makes a struct array only of entries with the same keys, and the driver joins one field over all entries, so:
- gh, runs and cases: the same keys in every entry, and the fields that the driver selects by are there;
- keep_b and stream: one number in every entry;
- part, standin, kit_case and id: text in every entry;
- every kit_case stands exactly once in cases.
Every rule has a changed copy of each kit that it must refuse. Checks the inputs only. usage: test_p213_kits.py [-v]"""
import copy
import json
import os
import pathlib
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gen_p213 as G  # noqa: E402
import gen_p213_trial as T  # noqa: E402

NUMBERS = {'gh': (), 'runs': ('keep_b', 'stream'), 'cases': ()}
TEXTS = {'gh': ('id', 'part'), 'runs': ('id', 'part', 'standin', 'kit_case'), 'cases': ('name',)}


def faults(kit):
    """what the driver could not read, one text per fault"""
    out = []
    for name in ('gh', 'runs', 'cases'):
        first = list(kit[name][0])
        out += [f'{name}: no {f}' for f in NUMBERS[name] + TEXTS[name] if f not in first]
        for k, e in enumerate(kit[name]):
            if list(e) != first:                                                # in the same order, too
                out.append(f'{name} {k}: other keys')
            out += [f'{name} {k}: {f} is not one number' for f in NUMBERS[name] if f in e and type(e[f]) not in (int, float)]
            out += [f'{name} {k}: {f} is not text' for f in TEXTS[name] if f in e and type(e[f]) is not str]
    names = [c.get('name') for c in kit['cases']]
    for k, r in enumerate(kit['runs']):
        if type(r.get('kit_case')) is str and names.count(r['kit_case']) != 1:
            out.append(f'runs {k}: kit_case stands {names.count(r["kit_case"])} times in cases')
    return out


def put(name, field, value):
    """another value in the last entry"""
    def change(kit):
        kit[name][-1][field] = value
    return change


def drop(name, field):
    def change(kit):
        del kit[name][-1][field]
    return change


def drop_all(kit):
    for r in kit['runs']:
        del r['keep_b']


def twice(kit):
    kit['cases'].append(copy.deepcopy(kit['cases'][0]))


# the change, the only fault it may give; {gh}, {runs}, {cases} are the numbers of the last entries
RED = [
    (drop('gh', 'family'), 'gh {gh}: other keys'),
    (drop('runs', 'stream'), 'runs {runs}: other keys'),
    (drop('cases', 'plan2'), 'cases {cases}: other keys'),
    (put('gh', 'more', 1), 'gh {gh}: other keys'),
    (put('runs', 'more', 1), 'runs {runs}: other keys'),
    (put('cases', 'more', 1), 'cases {cases}: other keys'),
    (drop_all, 'runs: no keep_b'),
    (put('runs', 'keep_b', []), 'runs {runs}: keep_b is not one number'),
    (put('runs', 'keep_b', [0, 1]), 'runs {runs}: keep_b is not one number'),
    (put('runs', 'keep_b', None), 'runs {runs}: keep_b is not one number'),
    (put('runs', 'keep_b', '0'), 'runs {runs}: keep_b is not one number'),
    (put('runs', 'stream', [1, 2]), 'runs {runs}: stream is not one number'),
    (put('runs', 'stream', '1'), 'runs {runs}: stream is not one number'),
    (put('gh', 'part', 1), 'gh {gh}: part is not text'),
    (put('gh', 'id', 1), 'gh {gh}: id is not text'),
    (put('runs', 'part', None), 'runs {runs}: part is not text'),
    (put('runs', 'standin', 0), 'runs {runs}: standin is not text'),
    (put('runs', 'kit_case', 1), 'runs {runs}: kit_case is not text'),
    (put('runs', 'id', 1), 'runs {runs}: id is not text'),
    (put('runs', 'kit_case', 'nowhere'), 'runs {runs}: kit_case stands 0 times in cases'),
    (twice, 'runs 0: kit_case stands 2 times in cases'),
]


class Kits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = os.environ.get('P213_TEST_DIR') or os.environ.get('RUNNER_TEMP') or None
        cls.kits = {}
        for which, gen in (('trial', T), ('real', G)):
            with tempfile.TemporaryDirectory(prefix='p213k-', dir=base) as tmp:
                gen.main(pathlib.Path(tmp))
                cls.kits[which] = json.loads((pathlib.Path(tmp) / 'p213.json').read_text(encoding='ascii'))

    def test_both_kits_pass(self):
        for which, kit in self.kits.items():
            with self.subTest(kit=which):
                self.assertEqual(faults(kit), [])

    def test_the_kits_are_two(self):
        ids = [{e['id'] for e in kit['gh'] + kit['runs']} for kit in self.kits.values()]
        self.assertTrue(ids[0] and ids[1] and not ids[0] & ids[1])

    def test_every_changed_copy_is_refused(self):
        for which, kit in self.kits.items():
            last = {name: len(kit[name]) - 1 for name in ('gh', 'runs', 'cases')}
            for k, (change, fault) in enumerate(RED):
                with self.subTest(kit=which, red=k, fault=fault):
                    other = copy.deepcopy(kit)
                    change(other)
                    self.assertEqual(faults(other), [fault.format(**last)])


if __name__ == '__main__':
    unittest.main()
