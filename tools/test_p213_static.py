#!/usr/bin/env python3
"""Self-test of tools/check_p213_static.py: the driver as it is passes, and every changed copy is refused by the one rule that it breaks. The whole
list of refusals is compared, so a copy that another rule refuses, or a second rule as well, fails this test. Nothing is executed but the check."""
import contextlib
import inspect
import io
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_p213_static as C  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OTHERS = [*C.N.STANDINS, C.N.DRIVER]
RNG, RAND = "rng(r.stream, 'twister');", 'after = rand(1, 4);'
CALL = "txt = evalc('S = genlouvain_multislice(W{:});');"
ASSIGN, RETURN = "group_handler('assign', s.start(:));", "rec.outputs.numbering = group_handler('return');"
MARK, COUNT = '    mark(D, todo(k));\n', '    if ~ok, failed = failed + 1; end\n'
ONE_RUN = 'function ok = one_run(D, r, c)\n'
MARKED = "fprintf(fid, '%s\\t%s\\n', r.part, r.id);\nfclose(fid);\n"
LAST = "s = struct('size', size(v), 'hex', {cellstr(num2hex(v(:)))'});\nend\nend\n"
AFTER = 'rec.outputs.after = after;'

# rule: [(what is changed, [(text, replacement), ...], the refusal without its line number)]
OWN = {
    'place': [
        ('rng in another function', [(RNG, 'begin_stream(r);'), (ONE_RUN, f'function begin_stream(r)\n{RNG}\nend\n\n{ONE_RUN}')],
         'rng stands in begin_stream'),
        ('rand in another function', [(RAND, 'after = four_more();'), (LAST, f'{LAST}\nfunction after = four_more()\n{RAND}\nend\n')],
         'rand stands in four_more'),
        ('evalc in another function', [(CALL, '[S, txt] = quiet(W);'), (LAST, f'{LAST}\nfunction [S, txt] = quiet(W)\nS = [];\n{CALL}\nend\n')],
         'evalc stands in quiet'),
        ('the compiled part in another function', [(RETURN, 'rec = last_call(rec);'), (ONE_RUN, f'function rec = last_call(rec)\n{RETURN}\nend\n\n{ONE_RUN}')],
         'group_handler stands in last_call')],
    'random': [
        ('another start', [(RNG, 'rng(7);')], "the random calls are ['rng(7)', 'rand(1,4)']"),
        ('no start', [(RNG, '')], "the random calls are ['rand(1,4)']"),
        ('one more draw', [(RAND, f'{RAND} {RAND}')], "the random calls are ['rng(r.stream,twister)', 'rand(1,4)', 'rand(1,4)']")],
    'graphvar': [
        ('another call', [(CALL, "txt = evalc('S = genlouvain(W{1});');")], "the calls of GraphVar are ['S = genlouvain(W{1});']"),
        ('the call twice', [(CALL, f'{CALL} {CALL}')],
         "the calls of GraphVar are ['S = genlouvain_multislice(W{:});', 'S = genlouvain_multislice(W{:});']")],
    'compiled': [
        ('no assign', [(ASSIGN, '')], "the calls of the compiled part are ['move', 'return']"),
        ('assign twice', [(ASSIGN, f'{ASSIGN} {ASSIGN}')], "the calls of the compiled part are ['assign', 'assign', 'move', 'return']"),
        ('return first', [(RETURN, ''), (ASSIGN, f'{RETURN} {ASSIGN}')], "the calls of the compiled part are ['return', 'assign', 'move']")],
    'order': [
        ('no start mark', [(MARK, '')], "the order of a case is ['one_sequence', 'one_run']"),
        ('the start mark after the case', [(MARK, ''), (COUNT, COUNT + MARK)], "the order of a case is ['one_sequence', 'one_run', 'mark']")],
    'files': [
        ('a file stays open', [(MARKED, MARKED.replace('fclose(fid);\n', ''))], 'mark: fopen 1 times, fclose 0 times'),
        ('a file is closed twice', [(MARKED, MARKED + 'fclose(fid);\n')], 'mark: fopen 1 times, fclose 2 times')],
}
# the rules that the check takes over from tools/check_p213_n4_static.py, on this driver
SHARED = {
    'header': [(f'without "{x}"', [(x, 'and so on')], f'the header lacks "{x}"')
               for x in ('P2-13 battery design section', 'Written only from', 'not from any toolbox file')],
    'ascii': [('a letter outside ASCII', [('% no folder of the runner', '% n\u00f3 folder of the runner')], 'not plain ASCII')],
    'brackets': [('one bracket too many', [('rehash;', 'rehash);')], ') does not fit')],
    'blocks': [
        ('one end too many', [('rehash;\nend\n', 'rehash;\nend\nend\n')], 'one end too many'),
        ('one end too few', [(LAST, LAST[:-len('end\n')])], '1 block(s) without end')],
    'names': [
        ('an unknown name', [('rehash;', 'refresh_all;')], 'refresh_all is neither a variable of use_standin nor an allowed function'),
        ('GraphVar called without evalc', [(RAND, f'S = genlouvain_multislice(W{{:}}); {RAND}')],
         'genlouvain_multislice is neither a variable of one_run nor an allowed function')],
    'arithmetic': [
        ('a product', [('rec.outputs.labels = S;', 'rec.outputs.labels = S * 2;')], 'arithmetic *'),
        ('a sum of two values', [('failed = failed + 1;', 'failed = failed + k;')], '+ before something other than the number 1'),
        ('the function sum', [('rec.outputs.labels = S;', 'rec.outputs.labels = sum(S);')], 'sum is not allowed here')],
    'record': [
        ('a time', [(AFTER, f'{AFTER} rec.notes.t = toc(t0);')], 'E2: ref_p213.m one_run: the record field rec.notes.t is assigned from t0, toc'),
        ('the peak memory', [('kb = tok{1}; end\n', 'kb = tok{1}; end\nrec.notes.peak = kb;\n')],
         'E2: ref_p213.m timing: the record field rec.notes.peak is assigned from kb'),
        ('a time as JSON', [(AFTER, f'{AFTER} line = jsonencode(t0);')], 'E2: ref_p213.m one_run: jsonencode of a time or memory value: line = jsonencode(t0)'),
        ('a path of the runner', [(AFTER, f"{AFTER} rec.notes.w = which('path');")],
         "E2: ref_p213.m one_run: the record field rec.notes.w holds a which(...) path that does not go through clean_path or g3_record('path')")],
}


def run(root):
    """number of refused files, {file: its refusals without line numbers}"""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        bad = C.check(root)
    said = {}
    for line in out.getvalue().splitlines():
        if line.startswith(('ok   ', 'FAIL ')):
            errs = said.setdefault(line[5:], [])
        else:
            errs.append(re.sub(r'^line \d+: ', '', line[5:]))
    return bad, said


class Static(unittest.TestCase):
    def copies(self):
        """an empty folder with the stand-ins and the probe's driver, which the check reads as well"""
        base = os.environ.get('P213_TEST_DIR') or os.environ.get('RUNNER_TEMP') or None
        tmp = tempfile.TemporaryDirectory(prefix='p213-static-', dir=base)
        self.addCleanup(tmp.cleanup)
        for rel in OTHERS:
            to = pathlib.Path(tmp.name) / rel
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, to)
        return pathlib.Path(tmp.name)

    def refused(self, rules):
        plain, root = (ROOT / C.DRIVER).read_text(encoding='ascii'), self.copies()
        for rule, cases in rules.items():
            for what, changes, refusal in cases:
                with self.subTest(rule=rule, what=what):
                    text = plain
                    for old, new in changes:
                        self.assertEqual(text.count(old), 1, old)
                        text = text.replace(old, new)
                    (root / C.DRIVER).write_text(text, encoding='utf-8')
                    self.assertEqual(run(root), (1, {**{rel: [] for rel in OTHERS}, C.DRIVER: [refusal]}))

    def test_the_driver_passes(self):
        self.assertEqual(run(ROOT), (0, {rel: [] for rel in [*OTHERS, C.DRIVER]}))

    def test_own_rules(self):
        self.refused(OWN)

    def test_shared_rules(self):
        self.refused(SHARED)

    def test_no_driver(self):
        self.assertEqual(run(self.copies()), (1, {**{rel: [] for rel in OTHERS}, C.DRIVER: ['missing']}))

    def test_every_own_rule_is_listed(self):
        """a rule added to check_driver needs its red cases in OWN"""
        self.assertEqual(inspect.getsource(C.check_driver).count('errs.append('), len(OWN))


if __name__ == '__main__':
    unittest.main()
