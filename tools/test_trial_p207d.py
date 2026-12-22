#!/usr/bin/env python3
"""The P2-07d trial's check (tools/trial_check.py, battery p207d) on made-up results folders. Python 3 stdlib, no MATLAB; no number here is a result.

usage: python3 -I -B tools/test_trial_p207d.py [-v]
The made-up draw has the kit's cases and arrays of zeros in the right sizes. It passes; every changed copy is refused, each for its own reason.
"""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
import zipfile

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_p207d_static as S  # noqa: E402
import gen_p207d_trial as G  # noqa: E402
import trial_check as C  # noqa: E402

FILE = HERE / 'TRIAL_EXPECT_P207D.json'
EXPECT = json.loads(FILE.read_text(encoding='utf-8'))
SHORT = dict(EXPECT, parts={p: {c: s for c, s in cases.items() if s['n'] < 100} for p, cases in EXPECT['parts'].items()})   # quick to make
FINE = {'out': '', 'warn_id': '', 'err': None}
ERROR = {'out': '', 'warn_id': '', 'err': {'id': 'made:up', 'msg': 'made up'}}
MATRIX, GRAPH, SMALL, LARGE = 't_g21', 't_dir37', 't_ratio4_1', 't_g70'      # cases of the trial kit


FUNCTIONS = {'mats': ('one_matrix', 'probe_inv'), 'graphs': ('one_graph', 'steps', 'probe_inv', 'probe_eig')}       # of the driver


def static_names(what, kind):
    """the names that the static check holds the driver to"""
    tables = {'outputs': (S.STAGES, S.DIAGNOSIS), 'texts': (S.TEXTS,)}[what]
    return set().union(*(t.get(f, set()) for t in tables for f in FUNCTIONS[kind]))


class Draw:
    """one made-up results folder; close() writes the records, the two lists of cases and the digests"""

    def __init__(self, root, expect):
        self.root, self.out, self.prov = pathlib.Path(root), pathlib.Path(root) / 'outputs', pathlib.Path(root) / 'provenance'
        (self.out / 'blobs').mkdir(parents=True)
        self.prov.mkdir()
        self.records = {p: [self.record(p, c, s) for c, s in cases.items()] for p, cases in expect['parts'].items()}
        self.started = [f"{p}\t{c}\t{s['n']}" for p, cases in expect['parts'].items() for c, s in cases.items()]
        self.timing = [line + '\t0.001' for line in self.started]

    def array(self, case, name, size, word='0' * 16):
        count = size[0] * size[1]
        if count <= 4096:
            return {'size': size, 'hex': [word] * count}
        with open(self.out / 'blobs' / f'{case}__{name}.bin', 'wb') as f:
            f.write(bytes.fromhex(word) * count)
        return {'size': size, 'blob': f'{case}__{name}.bin'}

    def record(self, part, case, spec):
        kind, n = spec['kind'], spec['n']
        probed = spec.get('finite', True)
        outputs = {name: self.array(case, name, [{'n': n, 'n-1': n - 1}.get(x, x) for x in (r, c)])
                   for name, (r, c, _) in EXPECT['outputs'][kind].items() if probed or not name.startswith('probe_')}
        texts = {t: ('' if probed else C.P207D_NOT_FINITE) if t.startswith('probe_') else dict(FINE) for t in EXPECT['texts'][kind]}
        return {'case': case, 'part': part, 'n': n, 'outputs': outputs, 'texts': texts}

    def get(self, case):
        return next(r for rs in self.records.values() for r in rs if r['case'] == case)

    def drop(self, r, *names):
        for name in names:
            blob = r['outputs'].pop(name).get('blob')
            if blob:
                os.remove(self.out / 'blobs' / blob)

    def digests(self):
        lines = [f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(self.out).as_posix()}' for p in sorted(self.out.rglob('*')) if p.is_file()]
        (self.prov / 'outputs_sha256.txt').write_text('\n'.join(lines) + '\n')

    def close(self):
        for part, records in self.records.items():
            (self.out / f'p207d_{part}.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in records))
        (self.prov / 'started.tsv').write_text('\n'.join(self.started) + '\n')
        (self.prov / 'timing.tsv').write_text('\n'.join(self.timing) + '\n')
        self.digests()


class TrialTest(unittest.TestCase):
    def judge(self, change=None, after=None, expect=SHORT):
        """(exit code, printed text, problems) of a made-up draw, changed before or after its files are closed"""
        with tempfile.TemporaryDirectory() as tmp:
            d = Draw(tmp, expect)
            if change:
                change(d)
            d.close()
            if after:
                after(d)
            text, file = io.StringIO(), pathlib.Path(tmp) / 'expect.json'
            file.write_text(json.dumps(expect))
            with contextlib.redirect_stdout(text):
                code = C.main([tmp, str(file), '--group', 'a'])
            reasons = text.getvalue().split('\nMAY_BE_MISSING')[0].partition(' problem(s):\n')[2]
            return code, text.getvalue(), [line[2:] for line in reasons.splitlines() if line.startswith('- ')]

    def refused(self, *reasons, change=None, after=None):
        code, text, problems = self.judge(change, after)
        self.assertEqual((code, text.split()[0]), (1, 'TRIAL_CHECK_FAIL'))
        self.assertEqual(len(problems), len(reasons), problems)
        for want, got in zip(reasons, problems):
            self.assertIn(want, got)

    def passes(self, change=None, expect=SHORT):
        code, text, problems = self.judge(change, expect=expect)
        self.assertEqual((code, text.split()[0], problems), (0, 'TRIAL_CHECK_PASS', []))
        return text

    # the expectation file
    def test_expectation_is_the_kit(self):
        with tempfile.TemporaryDirectory() as tmp:
            G.main(tmp)
            want = {}
            for part, (kind, words) in S.PARTS.items():
                want[part] = {}
                for c in json.loads((pathlib.Path(tmp) / f'p207d_{part}.json').read_text())[kind]:
                    want[part][c['name']] = {'kind': kind, 'n': c['n']}
                    if kind == 'mats':
                        want[part][c['name']]['finite'] = all(int(w[:3], 16) & 0x7ff != 0x7ff for w in c[words])
        self.assertEqual({p: list(c.items()) for p, c in EXPECT['parts'].items()}, {p: list(c.items()) for p, c in want.items()})
        self.assertEqual(EXPECT['groups'], {'a': list(S.PARTS)})
        self.assertEqual(EXPECT['record_files'], [f'p207d_{p}.jsonl' for p in S.PARTS])

    def test_expectation_has_the_names_of_the_static_check(self):
        self.assertEqual({f for table in (S.STAGES, S.DIAGNOSIS, S.TEXTS) for f in table}, {f for fs in FUNCTIONS.values() for f in fs})
        for what in ('outputs', 'texts'):
            self.assertEqual(set(EXPECT[what]), set(FUNCTIONS))
            for kind in FUNCTIONS:
                self.assertEqual(set(EXPECT[what][kind]), static_names(what, kind))

    # draws that pass
    def test_whole_draw(self):
        self.assertIn('MAY_BE_MISSING (1 record(s)', self.passes(expect=EXPECT))             # the matrix with a NaN: no probe

    def test_complex_vectors(self):
        def change(d):
            r = d.get(GRAPH)
            r['outputs']['V_re'] = r['outputs']['V_im'] = r['outputs'].pop('V')
        self.passes(change)

    def test_what_may_be_missing_is_printed(self):
        def error(d):
            r = d.get(SMALL)
            d.drop(r, 'R')
            r['texts']['bct'] = ERROR
        self.assertIn(f'- mfpt1: {SMALL}: R, error in bct: made:up', self.passes(error))

        def not_chosen(d):
            r = d.get(SMALL)
            d.drop(r, 'v', 'M', 'Z', *[x for x in r['outputs'] if x.startswith('probe_get')])
            del r['texts']['step_Z'], r['texts']['probe_inv']
        self.assertIn('text step_Z, text probe_inv', self.passes(not_chosen))

        def singular(d):
            r = d.get(MATRIX)
            d.drop(r, 'probe_getri_A', 'probe_getri_info')
            r['outputs']['probe_getrf_info'] = d.array(MATRIX, 'probe_getrf_info', [1, 1], '4000000000000000')
        self.assertIn(f': {MATRIX}: probe_getri_A, probe_getri_info', self.passes(singular))

        def not_finite(d):
            r = d.get(SMALL)
            r['outputs']['M'] = d.array(SMALL, 'M', [4, 4], 'fff8000000000000')
            d.drop(r, *[x for x in r['outputs'] if x.startswith('probe_get')])
            r['texts']['probe_inv'] = C.P207D_NOT_FINITE
        self.passes(not_finite)

    # records
    def test_record_missing(self):
        self.refused(f'inv1: {MATRIX}: no record', change=lambda d: (
            d.records['inv1'].remove(d.get(MATRIX))))

    def test_one_record_too_many(self):
        self.refused('more: a record that is not expected', change=lambda d: d.records['inv1'].append(dict(d.get(MATRIX), case='more')))
        self.refused(f'{MATRIX}: two records', change=lambda d: d.records['inv1'].append(d.get(MATRIX)))

    def test_record_in_another_part(self):
        def change(d):
            r = d.get(MATRIX)
            d.records['inv1'].remove(r)
            d.records['inv2'].append(r)
        self.refused(f'inv1: {MATRIX}: no record', f'inv2: {MATRIX}: a record that is not expected', change=change)

    def test_failed(self):
        def change(d):
            r = d.get(MATRIX)
            r.update(outputs={}, texts={}, failed='made up')
        self.refused(f'{MATRIX}: filed as failed: made up', change=change)

    def test_other_n(self):
        self.refused('and n 22, not', change=lambda d: d.get(MATRIX).update(n=22))

    # names
    def test_name_that_is_not_listed(self):
        self.refused('output more: not a name', change=lambda d: d.get(GRAPH)['outputs'].update(more=d.array(GRAPH, 'more', [1, 1])))
        self.refused('text more: not a name', change=lambda d: d.get(GRAPH)['texts'].update(more=dict(FINE)))

    def test_complex_where_only_v_may_be(self):
        for name in ('R', 'WR', 'Z'):
            def change(d, name=name):
                o = d.get(GRAPH)['outputs']
                o[name + '_re'] = o[name + '_im'] = o.pop(name)
            with self.subTest(name):
                self.refused(f'output {name}_im: filed as complex', f'output {name}_re: filed as complex', change=change)

    def test_half_of_v(self):
        def change(d):
            o = d.get(GRAPH)['outputs']
            o['V_re'] = o.pop('V')
        self.refused('output V_im is missing', change=change)

        def both(d):
            o = d.get(GRAPH)['outputs']
            o['V_re'] = o['V']
        self.refused('output V_re: filed as complex', change=both)

    def test_output_or_text_missing(self):
        self.refused('output R is missing', change=lambda d: d.drop(d.get(GRAPH), 'R'))
        self.refused('output M is missing', change=lambda d: d.drop(d.get(GRAPH), 'M'))
        self.refused('output WR is there, but', 'text gv is missing', change=lambda d: d.get(GRAPH)['texts'].pop('gv'))
        self.refused('text step_Z is missing', change=lambda d: (d.drop(d.get(GRAPH), 'Z'), d.get(GRAPH)['texts'].pop('step_Z')))

    def test_output_after_an_error(self):
        self.refused('output R is there, but', change=lambda d: d.get(GRAPH)['texts'].update(bct=ERROR))

    def test_harness_error(self):
        def change(d):
            r = d.get(GRAPH)
            d.drop(r, 'R')
            r['texts']['bct'] = {'out': '', 'warn_id': '', 'err': {'id': 'MATLAB:UndefinedFunction', 'msg': ''}}
        self.refused('an error of the harness', change=change)

    # arrays and files
    def test_size_and_form(self):
        self.refused('Z: size [21, 20], not [21, 21]', change=lambda d: d.get(MATRIX)['outputs'].update(Z=d.array(MATRIX, 'Z', [21, 20])))
        self.refused('Z: its hex words do not fit', change=lambda d: d.get(MATRIX)['outputs']['Z']['hex'].pop())

        def large(d):
            os.remove(d.out / 'blobs' / f'{LARGE}__Z.bin')
            d.get(LARGE)['outputs']['Z'] = {'size': [70, 70], 'hex': ['0' * 16] * 4900}
        self.refused('Z: 4900 words kept in the wrong form', change=large)

    def test_cut_blob(self):
        self.refused(f'blobs/{LARGE}__Z.bin holds 39192 bytes, not 39200', change=lambda d: os.truncate(d.out / 'blobs' / f'{LARGE}__Z.bin', 39192))

    def test_blob_missing(self):
        self.refused(f'blobs/{LARGE}__Z.bin is missing', change=lambda d: os.remove(d.out / 'blobs' / f'{LARGE}__Z.bin'))

    def test_file_that_nobody_names(self):
        for name in ('blobs/more__Z.bin', 'more.txt'):
            self.refused(f'outputs/{name}: no record names this file', change=lambda d, name=name: (d.out / name).write_bytes(bytes(8)))

    def test_digests(self):
        def other(d):
            with open(d.out / 'blobs' / f'{LARGE}__Z.bin', 'r+b') as f:
                f.write(b'\x01')

        def lines(change):
            def after(d):
                p = d.prov / 'outputs_sha256.txt'
                p.write_text('\n'.join(change(p.read_text().splitlines())) + '\n')
            return after
        self.refused('not the bytes that outputs_sha256.txt lists', after=other)
        for change in (lambda x: x[1:], lambda x: x + x[:1], lambda x: x + ['0' * 64 + '  more.txt']):
            self.refused('does not list every file of outputs/ once', after=lines(change))

    # the lists of cases
    def test_case_not_started(self):
        for name in ('started', 'timing'):
            for change in (lambda x: x.pop(3), lambda x: x.append(x[-1]), lambda x: x.reverse()):
                self.refused(f'{name}.tsv does not name every case once', change=lambda d, name=name, change=change: change(getattr(d, name)))

    # the probe
    def test_without_the_mex(self):
        def change(d):
            for records in d.records.values():
                for r in records:
                    d.drop(r, *[x for x in r['outputs'] if x.startswith('probe_')])
                    r['texts'].update({t: C.P207D_NO_MEX for t in r['texts'] if t.startswith('probe_')})
        self.refused("the probe's MEX was not there in ", change=change)

    def test_probe_of_one_record(self):
        def without(text, case, probe, start):
            def change(d):
                r = d.get(case)
                d.drop(r, *[x for x in r['outputs'] if x.startswith(start)])
                r['texts'][probe] = text
            return change
        eig = ('probe_geb', 'probe_geh', 'probe_o', 'probe_h', 'probe_t')
        self.refused("MEX was not there in 1 record(s)", change=without(C.P207D_NO_MEX, MATRIX, 'probe_inv', 'probe_'))
        for case, probe, start in ((MATRIX, 'probe_inv', 'probe_'), (GRAPH, 'probe_inv', 'probe_get'), (GRAPH, 'probe_eig', eig)):
            self.refused('was not called, but its matrix is finite', change=without(C.P207D_NOT_FINITE, case, probe, start))
            self.refused("the probe ended with 'made:up", change=without('made:up: made up', case, probe, start))
        self.refused('output probe_orghr_Q is missing', change=lambda d: d.drop(d.get(GRAPH), 'probe_orghr_Q'))


    # the verdict over the draws
    def verdict(self, *lists):
        """(exit code, printed text) for approved draws with these outputs_sha256.txt"""
        with tempfile.TemporaryDirectory() as tmp:
            t, jobs, listing = pathlib.Path(tmp), [], []
            (t / 'zips').mkdir()
            for d, text in enumerate(lists, 1):
                name = f'trial-draw-p207d-ubuntu-24.04-{d}-a-a1'
                with zipfile.ZipFile(t / 'zips' / f'{name}.zip', 'w') as z:
                    for member, body in (('cpu.txt', 'CPU approved: made up\n'), ('gate/gate_open.txt', 'x\n'), ('gate/gate_close.txt', 'GRAPH_GATE_PASS\n'),
                                         ('trial_check.txt', 'TRIAL_CHECK_PASS group=a\n'), ('outputs_sha256.txt', text)):
                        z.writestr(member, body)
                digest = hashlib.sha256((t / 'zips' / f'{name}.zip').read_bytes()).hexdigest()
                jobs.append({'name': f'battery (ubuntu-24.04, {d}, a)', 'conclusion': 'success', 'steps': []})
                listing.append({'id': d, 'name': name, 'digest': f'sha256:{digest}', 'expired': False, 'workflow_run': {'id': 7, 'head_sha': 'a' * 40}})
            for file, rows in (('jobs', jobs), ('artifacts', listing)):
                (t / file).write_text(''.join(json.dumps(x) + '\n' for x in rows))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(C.main(['fetch-list', str(t / 'artifacts'), '7', '1', 'p207d']), 0)
                self.assertEqual(out.getvalue().splitlines(), [f"{x['id']} {x['name']}" for x in listing])
                code = C.main(['verdict', str(t / 'jobs'), str(t / 'artifacts'), str(t / 'zips'), '7', '1', 'a' * 40, 'success', str(FILE)])
            return code, out.getvalue()

    def test_verdict(self):
        keep = os.environ.pop('GITHUB_STEP_SUMMARY', None)                      # the self-test's own summary gets no made-up verdict
        self.addCleanup(lambda: keep is None or os.environ.update(GITHUB_STEP_SUMMARY=keep))
        good = ''.join(f"{'0' * 64}  {n}\n" for n in ['blobs/t__Z.bin'] + EXPECT['record_files'])
        for lists, code, word in (((good, good), 0, 'PASS'), ((good,), 3, 'COVERAGE'), ((good, '1' + good[1:]), 1, 'FAIL'),
                                  ((good, good.replace('p207d_mfpt4', 'other')), 1, 'FAIL')):
            with self.subTest(word):
                got, out = self.verdict(*lists)
                self.assertEqual((got, out.split()[-1]), (code, 'TRIAL_VERDICT_' + word), out)
        self.assertIn('differs from ubuntu-24.04 draw 1 group a in blobs/t__Z.bin', self.verdict(good, '1' + good[1:])[1])


if __name__ == '__main__':
    unittest.main()
