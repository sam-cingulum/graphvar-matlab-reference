#!/usr/bin/env python3
"""Self-test of tools/gen_p213_trial.py and of the P2-13 mode of tools/trial_check.py. The results here are made up in the driver's format (every word
is 0); nothing is computed. That the kit shares nothing with the battery and the probe is the job of tools/p213_overlap.py, which needs their kits.
usage: test_gen_p213_trial.py [-v]"""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_p213 as G  # noqa: E402
import gen_p213_trial as T  # noqa: E402
import trial_check as C  # noqa: E402

SHA = 'a' * 40


def results(expect, first, late):
    """two result folders as drivers/ref_p213.m and the workflow leave them"""
    for where, folder in (('first', first), ('late', late)):
        (folder / 'blobs').mkdir(parents=True)
        hashed = []

        def enc(case, name, n, only=False):
            if only:
                hashed.append('%s_%s.bin' % (case, name))
                return {'size': [n, 1], 'hash_only': hashed[-1]}
            if n > 4096:
                blob = '%s__%s.bin' % (case, name)
                (folder / 'blobs' / blob).write_bytes(bytes(8 * n))
                return {'size': [n, 1], 'blob': blob}
            return {'size': [n, 1], 'hex': ['0' * 16] * n}

        for g, w in expect['folders'].items():
            if w != where:
                continue
            for case, s in expect['parts'][g].items():
                m, kind = s['nodes'], s.get('standin')
                notes = {'handler_which': ['<GV>/x' if kind in (None, 'none') else '<DRV>/p213/%s/group_handler.m' % kind]}
                if kind is None:
                    outs = {'numbering': enc(case, 'numbering', m), 'gains': enc(case, 'gains', s['visits'])}
                else:
                    notes.update(standin=kind, genlouvain_which=['<GV>/x'], multislice_which=['<GV>/x'])
                    outs = {'labels': enc(case, 'labels', m), 'after': enc(case, 'after', 4), 'forced': enc(case, 'forced', 1)}
                    if kind != 'none':
                        levels = notes['level_nodes'] = [m, 70 if s.get('blobs') else 2]
                        for k, n in enumerate(levels):
                            outs['num%d' % (k + 1)] = enc(case, 'num%d' % (k + 1), n)
                        outs['m1'] = enc(case, 'm1', levels[1] ** 2)
                        for name in ('m0_rows', 'm0_counts', 'm0_words', 'nzmax', 'nnz') if s['keep_b'] else ():
                            outs[name] = enc(case, name, m, s['keep_b'] == 2 and name in ('m0_rows', 'm0_words'))
                with open(folder / 'started.tsv', 'a') as f:
                    f.write('%s\t%s\n' % (s['part'], case))
                with open(folder / ('p213_%s.jsonl' % s['part']), 'a') as f:
                    f.write(json.dumps({'case': case, 'part': s['part'], 'outputs': outs, 'notes': notes}) + '\n')
        (folder / 'hash_only_sha256.txt').write_text(''.join('%s  ./%s\n' % ('0' * 64, x) for x in hashed))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = os.environ.get('P213_TEST_DIR') or os.environ.get('RUNNER_TEMP') or None
        cls.tmp = tempfile.TemporaryDirectory(prefix='p213t-', dir=base)
        cls.dir = pathlib.Path(cls.tmp.name)
        cls.battery = {name: getattr(G, name) for name in T.OWN}
        T.main(cls.dir / 'kit')
        T.main(cls.dir / 'again')
        cls.file = cls.dir / 'kit' / 'TRIAL_EXPECT_P213.json'
        cls.kit = json.loads((cls.dir / 'kit' / 'p213.json').read_text())
        cls.expect = json.loads(cls.file.read_text())
        results(cls.expect, cls.dir / 'a', cls.dir / 'b')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def call(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = C.main([str(x) for x in argv])
        return code, out.getvalue()


class Kit(Base):
    def test_bytes_and_manifest(self):
        a, b = self.dir / 'kit', self.dir / 'again'
        names = sorted(p.name for p in a.iterdir())
        self.assertEqual(names, sorted(p.name for p in b.iterdir()))
        for n in names:
            self.assertEqual((a / n).read_bytes(), (b / n).read_bytes(), n)
        listed = dict(reversed(x.split('  ')) for x in (a / 'p213_manifest.txt').read_text().splitlines())
        self.assertEqual(sorted(listed), [n for n in names if n not in ('p213_manifest.txt', 'TRIAL_EXPECT_P213.json')])
        for n, h in listed.items():
            self.assertEqual(hashlib.sha256((a / n).read_bytes()).hexdigest(), h)

    def test_the_battery_lists_are_put_back(self):
        for name, theirs in self.battery.items():
            self.assertIs(getattr(G, name), theirs)

    def test_every_group_stand_in_and_keep_b(self):
        self.assertEqual({g: len(v) for g, v in self.expect['parts'].items()},
                         {'gh': 6, 'sp': 5, 'ms': 24, 'big': 2, 'bad': 9, 'overflow': 1, 'unread': 2, 'side': 1})
        self.assertEqual({r['standin'] for r in self.kit['runs']}, {'none', 'record', 'script'})
        self.assertEqual({r['keep_b'] for r in self.kit['runs']}, {0, 1, 2})
        two = [c for c in self.kit['cases'] if c['plan2']]
        self.assertEqual([c['name'] for c in two], ['t_sp_45x2_two'])
        self.assertGreater(max(two[0]['plan1']) ** 2, 4096)

    def test_seeds_and_names(self):
        for c in self.kit['cases']:
            self.assertIn(c['seed'], range(2001, 2100))
        for r in self.kit['runs']:
            self.assertIn(r['stream'], range(20011, 20994))
        for x in [c['name'] for c in self.kit['cases']] + [r['id'] for r in self.kit['runs']] + [s['id'] for s in self.kit['gh']]:
            self.assertTrue(x.startswith('t_'), x)


class Check(Base):
    def run_with(self, edit=None):
        """the check on a copy of the good results that edit(first folder, late folder) has changed"""
        with tempfile.TemporaryDirectory(dir=self.dir) as t:
            a, b = pathlib.Path(t) / 'a', pathlib.Path(t) / 'b'
            shutil.copytree(self.dir / 'a', a)
            shutil.copytree(self.dir / 'b', b)
            if edit:
                edit(a, b)
            return self.call(a, self.file, '--group', 'a', '--late', b)

    def red(self, edit, text):
        code, out = self.run_with(edit)
        self.assertEqual((code, out.split()[0]), (1, 'TRIAL_CHECK_FAIL'))
        self.assertIn(text, out)

    @staticmethod
    def record(file, case, change):
        """change(record) for one case; None takes the record away"""
        rs = [json.loads(x) for x in file.read_text().splitlines()]
        r = next(x for x in rs if x['case'] == case)
        if change is None:
            rs.remove(r)
        else:
            change(r)
        file.write_text(''.join(json.dumps(x) + '\n' for x in rs))

    def test_good(self):
        code, out = self.run_with()
        self.assertEqual((code, out.split()[0]), (0, 'TRIAL_CHECK_PASS'), out)

    def test_records(self):
        for case, file in (('t_side_30x12', 'p213_side.jsonl'), ('t_bad_overflow', 'p213_bad.jsonl'), ('t_gh_empty_column', 'p213_bad.jsonl')):
            self.red(lambda a, b: self.record(b / file, case, None), case + ': no record')
        self.red(lambda a, b: self.record(a / 'p213_ms.jsonl', 't_ms_4x3_2', None), 't_ms_4x3_2: no record')
        self.red(lambda a, b: self.record(b / 'p213_side.jsonl', 't_side_30x12', lambda r: r.update(case='one_more')), 'one_more: not expected here')
        self.red(lambda a, b: shutil.copy(a / 'p213_ms.jsonl', b), 'p213_ms.jsonl is not expected here')
        self.red(lambda a, b: (b / 'p213_side.jsonl').write_text((b / 'p213_side.jsonl').read_text() * 2), 'two records')
        self.red(lambda a, b: (b / 'started.tsv').unlink(), 'started.tsv')

    def test_errors(self):
        def err(text, where):
            def change(r):
                r.update(error=text, outputs={})
                r['notes']['error_in'] = where
            return change
        self.red(lambda a, b: self.record(a / 'p213_big.jsonl', 't_big_40x8', err('X:y: z', 'genlouvain')), 'error X:y: z')
        code, out = self.run_with(lambda a, b: self.record(a / 'p213_bad.jsonl', 't_bad_directed', err('X:y: z', 'genlouvain')))
        self.assertEqual(code, 0, out)
        for text, where in (('X:y: z', 'windows'), ('p213:open: z', 'genlouvain'), ('MATLAB:UndefinedFunction: z', 'genlouvain')):
            self.red(lambda a, b: self.record(a / 'p213_bad.jsonl', 't_bad_directed', err(text, where)), 'an error of the harness')

    def test_format(self):
        sp, case = 'p213_sp.jsonl', 't_sp_20x4_hashed'
        self.red(lambda a, b: self.record(a / sp, case, lambda r: r['outputs'].pop('nnz')), "missing ['nnz']")
        self.red(lambda a, b: self.record(a / sp, case, lambda r: r['outputs'].update(m0_words=r['outputs']['m0_counts'])), 'kept as hex')
        self.red(lambda a, b: self.record(a / sp, case, lambda r: r['outputs']['after']['hex'].pop()), 'do not fit size')
        self.red(lambda a, b: self.record(a / sp, case, lambda r: r['notes'].update(handler_which=['<GV>/x'])), 'first group_handler')
        self.red(lambda a, b: (a / 'hash_only_sha256.txt').write_text(''), 'hash_only_sha256.txt')
        self.red(lambda a, b: (a / 'blobs' / 't_sp_45x2_two__m1.bin').write_bytes(bytes(8)), 'does not hold')
        self.red(lambda a, b: (b / 'blobs' / 'extra.bin').write_bytes(bytes(8)), 'blobs/')


class Verdict(Base):
    def verdict(self, outputs, late=None):
        """verdict and fetch-list for approved draws with these outputs_sha256.txt and these lines of the second folder (None: no such file)"""
        with tempfile.TemporaryDirectory(dir=self.dir) as t:
            t = pathlib.Path(t)
            (t / 'zips').mkdir()
            jobs, listing = [], []
            for d, (text, second) in enumerate(zip(outputs, late or [self.late()] * len(outputs), strict=True), 1):
                name = 'trial-draw-p213-ubuntu-24.04-%d-a-a1' % d
                with zipfile.ZipFile(t / 'zips' / (name + '.zip'), 'w') as z:
                    for member, body in (('cpu.txt', 'CPU approved: made up\n'), ('gate/gate_open.txt', 'x\n'), ('gate/gate_close.txt', 'GRAPH_GATE_PASS\n'),
                                         ('trial_check.txt', 'TRIAL_CHECK_PASS group=a\n'), ('outputs_sha256.txt', text), (C.P213_LATE, second)):
                        if body is not None:
                            z.writestr(member, body)
                digest = hashlib.sha256((t / 'zips' / (name + '.zip')).read_bytes()).hexdigest()
                jobs.append({'name': 'battery (ubuntu-24.04, %d, a)' % d, 'conclusion': 'success', 'steps': []})
                listing.append({'id': d, 'name': name, 'digest': 'sha256:' + digest, 'expired': False, 'workflow_run': {'id': 7, 'head_sha': SHA}})
            for file, rows in (('jobs', jobs), ('artifacts', listing)):
                (t / file).write_text(''.join(json.dumps(x) + '\n' for x in rows))
            self.assertEqual(self.call('fetch-list', t / 'artifacts', 7, 1, 'p213')[1].splitlines(), ['%d %s' % (x['id'], x['name']) for x in listing])
            return self.call('verdict', t / 'jobs', t / 'artifacts', t / 'zips', 7, 1, SHA, 'success', self.file)

    @staticmethod
    def late(names=('hash_only_sha256.txt', 'p213_bad.jsonl', 'p213_side.jsonl'), folder='p213-b-trial/'):
        return ''.join('%s  %s%s\n' % ('0' * 64, folder, n) for n in names)

    def test_the_late_folder_is_compared_too(self):
        good, late = ''.join('%s  ./%s\n' % ('0' * 64, n) for n in self.expect['record_files']), self.late()
        self.assertEqual(C.late_files(self.expect), ['p213_bad.jsonl', 'p213_side.jsonl'])
        code, out = self.verdict([good] * 2, [late] * 2)
        self.assertEqual((code, out.split()[-1]), (0, 'TRIAL_VERDICT_PASS'), out)
        for name in ('p213_side.jsonl', 'p213_bad.jsonl', 'hash_only_sha256.txt'):       # the draws differ in one late file only
            other = late.replace('0' * 64 + '  p213-b-trial/' + name, '1' * 64 + '  p213-b-trial/' + name)
            self.assertNotEqual(other, late)
            code, out = self.verdict([good] * 2, [late, other])
            self.assertEqual((code, out.split()[-1]), (1, 'TRIAL_VERDICT_FAIL'))
            self.assertIn('differs from ubuntu-24.04 draw 1 group a in p213-b-trial/%s\n' % name, out)
        more = late + self.late(['blobs/t__m1.bin'])
        self.assertIn('p213-b-trial/blobs/t__m1.bin', self.verdict([good] * 2, [late, more])[1])
        for second, words in ((None, 'is missing'), ('', 'is missing'), (late.replace('p213-b-trial/', './'), 'has a line that is not a hash of a file in'),
                              (self.late(['p213_bad.jsonl']), 'does not list p213-b-trial/p213_side.jsonl')):
            for pair in ([late, second], [second, second]):
                code, out = self.verdict([good] * 2, pair)
                self.assertEqual((code, out.split()[-1]), (1, 'TRIAL_VERDICT_FAIL'))
                self.assertIn(C.P213_LATE + ' ' + words, out)

    def test_verdict(self):
        good = ''.join('%s  ./%s\n' % ('0' * 64, n) for n in self.expect['record_files'])
        self.assertEqual(self.expect['record_files'], ['p213_bad.jsonl', 'p213_big.jsonl', 'p213_gh.jsonl', 'p213_ms.jsonl', 'p213_sp.jsonl'])
        code, out = self.verdict([good, good])
        self.assertEqual((code, out.split()[-1]), (0, 'TRIAL_VERDICT_PASS'), out)
        self.assertEqual(self.verdict([good, good.replace('0' * 64, '1' * 64, 1)])[0], 1)
        self.assertEqual(self.verdict([good.replace('p213_ms', 'other')] * 2)[0], 1)
        self.assertEqual(self.verdict([good])[0], 3)


if __name__ == '__main__':
    unittest.main()
