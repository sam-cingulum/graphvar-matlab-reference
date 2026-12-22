#!/usr/bin/env python3
"""Self-test of tools/check_p207d_static.py: the driver as it is passes, and every changed copy is refused by the one rule that it breaks, and by no
other. A made-up kit does the same for the rules kit and size. Nothing is executed but the check."""
import copy
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_p207d_static as C  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
NEWREC = "'outputs', struct(), 'texts', struct());"
STATE_LINES = "warning(D.state);\nwarning('off', 'backtrace');\nlastwarn('', '');\n"
CAPTURE = "txt = evalc('[X, err] = guarded(nout, f);');\n"
FAILED = '        rec = newrec(D, c);\n        rec.failed = why;\n'
Z_INV = "if worked(rec.texts.call), rec.outputs.Z = X{1}; end\n"
RCOND = "if worked(rec.texts.rcond), rec.outputs.rcond = Y{1}; end\n"
GV = '[X, rec.texts.gv] = call(D, 1, @() mean_first_passage_time2(W));'

# rule: [(what is changed, [(text, replacement), ...], a part of the refusal)]
RED = {
    'text': [
        ('a letter outside ASCII', [('% one line, in UTF-8', '% \u00e9ine line, in UTF-8')], 'not plain ASCII'),
        ('one bracket too many', [('X = cell(1, nout);\nerr = [];\nwarning', 'X = cell(1, nout));\nerr = [];\nwarning')], 'does not fit'),
        ('one end too few', [("rec = probe_inv(D, rec, A);\nend\n", 'rec = probe_inv(D, rec, A);\n')], 'a function starts before'),
        ('a function twice', [('function yes = worked(t)\n', 'function yes = worked(t)\nyes = true;\nend\n\nfunction yes = worked(t)\n')], 'declared twice')],
    'header': [
        ('no source', [('Written from the wording of P2-07 section 10', 'Written')], 'P2-07 section 10'),
        ('no word on toolbox files', [(', not from a toolbox file.', '.')], 'not from a toolbox file')],
    'names': [
        ('a misspelt variable', [('B = P.\';', 'B = Q.\';')], 'Q is neither'),
        ('a function that does not exist', [('yes = ~isstruct(t.err);', 'yes = ~is_struct(t.err);')], 'is_struct is neither'),
        ('a variable before it is set', [("w = v ./ sum(v);\nM = (eye(n) - P) + w.';\n", "M = (eye(n) - P) + w.';\nw = v ./ sum(v);\n")], 'w is neither'),
        ('an argument too few', [('rec = steps(D, rec, W, n);\nend', 'rec = steps(D, rec, W);\nend')], 'steps gets 3 arguments'),
        ('an output that is never set', [('yes = ~isstruct(t.err);', 'no = ~isstruct(t.err);')], 'the output yes is never set')],
    'mex': [
        ('an unknown mode', [("kp207d('getrf', A)", "kp207d('getrg', A)")], 'no mode getrg'),
        ('an output too many', [("[Ai, info] = kp207d('getri', LU, ip);", "[Ai, info, x] = kp207d('getri', LU, ip);")], 'getri with 3 outputs'),
        ('an argument too few', [("kp207d('gehrd', Ab, ilo, ihi)", "kp207d('gehrd', Ab, ilo)")], 'gehrd with 3 outputs and 3 arguments')],
    'banned': [
        ('clear', [('W = square(c.W, n);\n', "W = square(c.W, n);\nclear('X');\n")], 'clear is not allowed'),
        ('random numbers', [('d = sum(W, 2);', 'd = sum(W, 2); rng(1);')], 'rng is not allowed')],
    'capture': [
        ('a warning of the wrapper not captured', [(GV, GV + ' mean_first_passage_time2(W);')], 'outside a captured call'),
        ('an inverse outside', [('rec.outputs.M = M;', 'rec.outputs.M = M; Q = inv(M);')], 'inv outside a captured call'),
        ('another function for the wrapper', [(GV, GV.replace('time2', 'time'))], 'the calls in one_graph are'),
        ('the wrapper is not called', [(GV, 'rec.texts.gv = rec.texts.bct;')], 'the calls in one_graph are'),
        ('the folder is not checked', [("    must_be_in(gvDir, 'mean_first_passage_time2');\n", '')], 'not checked for their folders'),
        ('the error is lost', [('catch e\n    err = e;\nend', 'catch\nend')], 'guarded does more or less')],
    'state': [
        ('the state is not reset', [(STATE_LINES, STATE_LINES.replace('warning(D.state);\n', ''))], 'call does not set the state'),
        ('the last warning is not reset', [(STATE_LINES, STATE_LINES.replace("lastwarn('', '');\n", ''))], 'call does not set the state'),
        ('stack lines stay on', [("warning('off', 'backtrace');\nD.state", 'D.state')], 'the start state is not taken once'),
        ('the reset after the call', [(STATE_LINES, ''), (CAPTURE, CAPTURE + STATE_LINES)], 'call does not set the state'),
        ('a warning switched off', [('d = sum(W, 2);', "d = sum(W, 2); warning('off', 'all');")], 'in 8 places')],
    'paths': [
        ('a message as it is', [("rec.texts.probe_inv = clean(D, sprintf('%s: %s', err.identifier, err.message));", 'rec.texts.probe_inv = err.message;')],
         'does not go through clean'),
        ('a folder in a record', [("rec.texts.probe_eig = '';", 'rec.texts.probe_eig = pwd;')], 'pwd stands in probe_eig'),
        ('a folder is not taken out', [("gvDir, '<GV>'; ", '')], 'the list of folders'),
        ('clean does nothing', [('s = strrep(s, D.roots{k, 1}, D.roots{k, 2});', 's = strrep(s, D.roots{k, 1}, D.roots{k, 1});')],
         'clean does not take'),
        ('the found folder is printed', [("'%s is not the one of the fetched toolbox', name)", "'%s is not the one of the fetched toolbox', p)")],
         'prints the folder')],
    'outputs': [
        ('an output with another name', [('rec.outputs.wr = real(lam);', 'rec.outputs.wr = real(lam); rec.outputs.re = real(lam);')], 'steps writes re'),
        ('an output less', [('rec.outputs.V = V;\n', '')], 'steps never writes V'),
        ('a computed name', [("rec.outputs.V = V;\n", "rec.outputs.V = V; rec.outputs.(D.part) = V;\n")], 'a computed name'),
        ('other words', [(Z_INV, Z_INV.replace('X{1}', 'X{1}.\''))], 'does not hold rec.outputs.Z=X{1} once'),
        ('a complex vector', [('v = real(V(:, K));', 'v = V(:, K);')], 'does not hold v=real(V(:,K)) once')],
    'texts': [
        ('a text more', [(RCOND, RCOND + "rec.texts.note = '';\n")], 'one_matrix writes the text note'),
        ('a text less', [('rec.texts.probe_eig = no_probe(D); return', 'return'), ("rec.texts.probe_eig = '';\n", ''),
                         ("rec.texts.probe_eig = clean(D, sprintf('%s: %s', err.identifier, err.message));", 'return')], 'never writes the text probe_eig')],
    'fields': [
        ('a field more in newrec', [(NEWREC, NEWREC[:-2] + ", 'when', 1);")], 'newrec makes another record'),
        ('a field more in a case', [(RCOND, RCOND + 'rec.note = 1;\n')], "one_matrix writes the fields ['note']"),
        ('a field more in emit', [('rec.outputs = o;\n', 'rec.outputs = o;\nrec.when = 1;\n')], 'emit writes'),
        ('a text without its id', [("'warn_id', id, ", '')], 'call makes another text')],
    'failed': [
        ('the half record is filed', [(FAILED, FAILED.replace('        rec = newrec(D, c);\n', ''))], 'nothing but its reason'),
        ('not counted', [('        failed = failed + 1;\n', '')], 'is not counted'),
        ('the part ends well', [("    error('ref_p207d:failed',", "    fprintf('%s',")], 'does not end with an error')],
    'order': [
        ('no start mark', [('    mark(D, c);\n', '')], 'start mark'),
        ('the start mark after the case', [('    mark(D, c);\n', ''), ('    timing(D, c, toc(t0));\n', '    mark(D, c);\n    timing(D, c, toc(t0));\n')],
         'start mark')],
    'words': [
        ('another byte order', [("'w', 'ieee-be'", "'w', 'ieee-le'")], 'enc files'),
        ('another limit', [('if numel(v) > 4096', 'if numel(v) > 10')], 'enc files'),
        ('a short file goes unseen', [('if bad || count ~= numel(v)', 'if bad')], 'enc files'),
        ('a short line goes unseen', [('if bad || count ~= numel(words)', 'if bad')], 'append does not count')],
    'files': [('a file stays open', [('count = fwrite(fid, words, \'uint8\');\nbad = fclose(fid);', 'count = fwrite(fid, words, \'uint8\');\nbad = 0;')],
               'append: fopen 1 times, fclose 0 times')],
    'values': [
        ('a word', [('% diagnosis\n[Y', '% diagnosis 3ff0000000000000\n[Y')], 'a word or a digest'),
        ('a number', [('rec.outputs.limit = 10 ^ (-3);', 'rec.outputs.limit = 0.001;')], 'the number 0.001'),
        ('a text about results', [('% diagnosis\n[Y', '% diagnosis, as predicted\n[Y')], 'a text about results'),
        ('the name of a case', [('% diagnosis\n[Y', '% diagnosis, see ring500\n[Y')], 'the name of a case: ring500')],
}


def made_up():
    """a kit with two cases per part"""
    kit = {}
    for q, (part, (key, words)) in enumerate(C.PARTS.items()):
        kit[part] = {key: [{'name': f'x{q}_{n}', 'group': 'G', 'n': n, 'seed': None if n == 1 else 5, words: ['3ff0000000000000'] * (n * n)}
                           for n in (1, 2)]}
    return kit


def swapped(c):
    c['n'] = c.pop('n')                                 # the same fields in another order


KIT = [
    ('a field less', lambda k: k['inv2']['mats'][1].pop('seed'), 'part inv2, case 2: the fields are'),
    ('a field more', lambda k: k['mfpt1']['graphs'][0].update(note=1), 'part mfpt1, case 1: the fields are'),
    ('another order', lambda k: swapped(k['mfpt4']['graphs'][1]), 'part mfpt4, case 2: the fields are'),
    ('a name twice in a part', lambda k: k['inv1']['mats'][1].update(name='x0_1'), 'the name x0_1 is in part inv1 as well'),
    ('a name in two parts', lambda k: k['mfpt3']['graphs'][1].update(name='X0_1'), 'the name X0_1 is in part inv1 as well'),
    ('a slash in a name', lambda k: k['inv3']['mats'][0].update(name='x/1'), "the name 'x/1' cannot stand in a file name"),
    ('the mark between case and output', lambda k: k['inv3']['mats'][0].update(name='x__1'), "the name 'x__1' cannot stand in a file name"),
    ('a word less', lambda k: k['inv3']['mats'][1]['A'].pop(), 'not n * n words'),
    ('a short word', lambda k: k['inv3']['mats'][1]['A'].__setitem__(0, '3ff'), 'not a word of 16 hex digits'),
    ('no cases', lambda k: k['mfpt2'].update(graphs=[]), 'part mfpt2: not one list graphs with cases'),
    ('a part less', lambda k: k.pop('inv1'), "['p207d_inv1.json']"),
]


class Static(unittest.TestCase):
    def folder(self):
        base = os.environ.get('P207D_TEST_DIR') or os.environ.get('RUNNER_TEMP') or None
        tmp = tempfile.TemporaryDirectory(prefix='p207d-static-', dir=base)
        self.addCleanup(tmp.cleanup)
        return pathlib.Path(tmp.name)

    def test_the_driver_passes(self):
        self.assertEqual(C.check_driver(ROOT), [])

    def test_every_red_copy(self):
        plain, root = (ROOT / C.DRIVER).read_text(encoding='ascii'), self.folder()
        for rel in [C.DRIVER, C.PROBE, *C.KITS]:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, root / rel)
        for rule, cases in RED.items():
            for what, changes, refusal in cases:
                with self.subTest(rule=rule, what=what):
                    text = plain
                    for old, new in changes:
                        self.assertEqual(text.count(old), 1, old)
                        text = text.replace(old, new)
                    (root / C.DRIVER).write_text(text, encoding='utf-8')
                    found = C.check_driver(root)
                    self.assertEqual({r for r, _ in found}, {rule}, found)
                    self.assertTrue(any(refusal in w for _, w in found), found)

    def test_missing_files(self):
        root = self.folder()
        self.assertEqual(C.check_driver(root), [('text', 'the driver or the MEX source is missing')])
        for rel in (C.DRIVER, C.PROBE):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, root / rel)
        self.assertEqual([r for r, _ in C.check_driver(root)], ['values', 'values'])

    def kit(self, change):
        kit, folder = copy.deepcopy(made_up()), self.folder()
        change(kit)
        for part, doc in kit.items():
            (folder / f'p207d_{part}.json').write_text(json.dumps(doc), encoding='utf-8')
        return C.check_kit(folder)

    def test_kit(self):
        found, sizes = self.kit(lambda k: None)
        self.assertEqual((found, sizes), ([], {p: [1, 2] for p in C.PARTS}))
        for what, change, refusal in KIT:
            with self.subTest(what=what):
                found, _ = self.kit(change)
                self.assertEqual([r for r, _ in found], ['kit'], found)
                self.assertIn(refusal, found[0][1])

    def test_size(self):
        for name, low in (('PART_BYTES', 10), ('JOB_MINUTES', 0)):
            keep = getattr(C, name)
            try:
                setattr(C, name, low)
                found, _ = self.kit(lambda k: None)
            finally:
                setattr(C, name, keep)
            self.assertEqual([r for r, _ in found], ['size'] * 7)
        self.assertGreater(C.cost('graphs', [500])[0], 16 * 500 * 500 * 8)

    def test_every_rule_has_a_red_case(self):
        rules = set(re.findall(r"\bbad\('(\w+)'", pathlib.Path(C.__file__).read_text(encoding='utf-8')))
        self.assertEqual(rules, set(RED) | {'kit', 'size'})
        self.assertEqual(rules, set(re.findall(r'(?m)^(\w+) +(?=\S)', C.__doc__.split('every part.\n')[1])))


if __name__ == '__main__':
    unittest.main()
