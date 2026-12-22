"""Tests of tools/trial_check_p207mf.py RESULTS and of tools/TRIAL_EXPECT_P207MF.json. The records are made up: every array holds one word again and again,
and tools/fold_p207mf.py folds them as in the trial. Each test breaks one thing and names the line that must come.

usage: python3 -I -B tools/test_trial_records_p207mf.py
"""
import contextlib, io, json, os, pathlib, re, shutil, struct, sys, tempfile, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_p207d_static as S  # noqa: E402
import fold_p207mf as F  # noqa: E402
import gen_p207mf as G  # noqa: E402
import trial_check_p207mf as C  # noqa: E402

E = json.loads((HERE / 'TRIAL_EXPECT_P207MF.json').read_text(encoding='utf-8'))
WORD, ZERO = '3fe23456789abcde', '0' * 16
SINGULAR = ('Matrix is singular to working precision.', 'MATLAB:singularMatrix')
NEARLY = ('Matrix is close to singular or badly scaled. Results may be inaccurate. RCOND =  1.0e-17.', 'MATLAB:nearlySingularMatrix')
NO_RCOND = ('Matrix is singular, close to singular or badly scaled. Results may be inaccurate. RCOND = NaN.', 'MATLAB:illConditionedMatrix')
SECRET = 'words of a message'
OTHERS = ('a nearly singular matrix', 'two warnings', 'an error without an id', 'the size error')


def said(*warnings, err=None):
    """the text of a call: its warnings, and the id of its error"""
    return {'out': ''.join('Warning: %s \n' % w for w, _ in warnings), 'warn_id': warnings[-1][1] if warnings else '',
            'err': None if err is None else {'id': err, 'msg': SECRET}}


def made_up(case, c):
    """(texts, outputs that aren't there) of a case"""
    n, kind = c['n'], c['kind']
    if c['sort'] == 'inv1':
        T = {'call': said(*{'gap': [SINGULAR], 'one_nan': [NO_RCOND], 'near': [NEARLY]}.get(kind, [])), 'rcond': said(), 'lu': said(),
             'probe_inv': C.NOT_CALLED if kind == 'one_nan' else ''}
        return T, {k for k in E['outputs']['inv1'] if k.startswith('probe_') and kind == 'one_nan' or k.startswith('probe_getri') and kind == 'gap'}
    T = {'bct': said(), 'gv': said(), 'step_P': said(*[SINGULAR] * (kind in ('stripped', 'listed'))), 'step_eig': said(), 'probe_eig': '' if n > 1 else C.NOT_CALLED,
         'step_Z': said(), 'probe_inv': '' if n > 1 else C.NOT_CALLED}
    gone = set() if n > 1 else {k for k in E['outputs']['mfpt1'] if k.startswith('probe_')}
    if case == 't0025':
        T['bct'] = said(NEARLY, NEARLY)
    if case == 't0024':
        T['gv'], gone = said(err='MATLAB:sizeDimensionsMustMatch'), {'WR'}
    if case == 't0023':                                              # no v
        T['bct'], gone = said(err=''), {'R', 'v', 'M', 'Z'} | {k for k in E['outputs']['mfpt1'] if k.startswith('probe_get')}
        del T['step_Z'], T['probe_inv']
    if case == 't0007':                                              # it ends at step_eig
        T['step_eig'], T['probe_eig'] = said(err='MATLAB:eig:matrixWithNaNInf'), C.NOT_CALLED
        gone = set(E['outputs']['mfpt1']) - {'R', 'WR', 'limit', 'eps', 'rowsum', 'P'}
        del T['step_Z'], T['probe_inv']
    return T, gone


def raw(case, c, folder):
    """the record as the driver writes it"""
    T, gone = made_up(case, c)
    outs, size = {}, lambda s: {'n': c['n'], 'n-1': c['n'] - 1}.get(s, s)
    for name, (rows, cols, _) in E['outputs'][c['sort']].items():
        for k in () if name in gone else ('V_re', 'V_im') if name == 'V' and c['kind'] == 'directed' else (name,):
            m, w = size(rows) * size(cols), WORD
            if k.endswith('info') and k not in ('probe_trevc_info',):
                w = ZERO if (k, c['kind']) != ('probe_getrf_info', 'gap') else WORD
            outs[k] = {'size': [size(rows), size(cols)]}
            if m > 4096:
                outs[k]['blob'] = '%s__%s.bin' % (case, k)
                (folder / 'blobs' / outs[k]['blob']).write_bytes(bytes.fromhex(w) * m)
            else:
                outs[k]['hex'] = [w] * m
    return {'case': case, 'part': c['sort'], 'n': c['n'], 'outputs': outs, 'texts': T}


class Form(unittest.TestCase):
    """the written form against the generator and the driver's names"""
    def test_cases(self):
        want = {'b%02d' % (k + 1): [(c[0], c[2], c[3], c[4], list(c[6])) for c in cs] for k, (_, cs) in enumerate(G.blocks('t', G.cases('t', 'trial')))}
        self.assertEqual({b: [(k, c['sort'], c['kind'], c['n'], c['keep']) for k, c in cs.items()] for b, cs in E['blocks'].items()}, want)
        self.assertEqual(sum(map(len, want.values())), 28)

    def test_names(self):
        names = lambda D, *fs: set().union(*(D[f] for f in fs))
        for sort, fs in (('inv1', ('one_matrix', 'probe_inv')), ('mfpt1', ('one_graph', 'steps', 'probe_inv', 'probe_eig'))):
            both = {f: S.STAGES.get(f, set()) | S.DIAGNOSIS.get(f, set()) for f in fs}
            self.assertEqual(set(E['outputs'][sort]), names(both, *fs))
            self.assertEqual(set(E['texts'][sort]), names(S.TEXTS, *fs))
            for c in (c for cs in E['blocks'].values() for c in cs.values() if c['sort'] == sort):
                self.assertEqual(set(c['texts']), set(E['texts'][sort]))
                self.assertLessEqual(set(c['keep']), set(E['outputs'][sort]))

    def test_sizes(self):
        old = json.loads((HERE / 'TRIAL_EXPECT_P207D.json').read_text(encoding='utf-8'))
        for sort, o in (('inv1', 'mats'), ('mfpt1', 'graphs')):
            self.assertEqual({k: v[:2] for k, v in E['outputs'][sort].items()}, {k: v[:2] for k, v in old['outputs'][o].items()})
        self.assertEqual(E['words'], {'hex': F.MOST, 'record': 4096})

    def test_required_kinds(self):
        calls = [t for cs in E['blocks'].values() for c in cs.values() for t in c['texts'].values() if isinstance(t, list)]
        for t in (['none', 1, SINGULAR[1]], ['none', 1, NO_RCOND[1]], ['none', 0, '']):
            self.assertIn(t, calls)
        self.assertEqual(set(C.KINDS) - set(C.REQUIRED), set(OTHERS))


class Records(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = pathlib.Path(tempfile.mkdtemp(dir=os.environ.get('P207MF_SCRATCH')))
        cls.addClassCleanup(shutil.rmtree, cls.top)
        kit, out = cls.top / 'kit', cls.top / 'base' / 'outputs'
        for b, cs in E['blocks'].items():
            sort = next(iter(cs.values()))['sort']
            (kit / b).mkdir(parents=True)
            (out / b / 'blobs').mkdir(parents=True)
            (kit / b / ('p207d_%s.json' % sort)).write_text('[%s]' % ','.join('{"name":"%s"}' % k for k in cs))
            (out / b / ('p207d_%s.jsonl' % sort)).write_text(''.join(json.dumps(raw(k, c, out / b)) + '\n' for k, c in cs.items()))
        (kit / 'blocks.txt').write_text(''.join(b + '\n' for b in E['blocks']))
        (kit / 'keep.txt').write_text(''.join('%s\t%s\t%s\n' % (b, k, o) for b, cs in E['blocks'].items() for k, c in cs.items() for o in c['keep']))
        with contextlib.redirect_stdout(io.StringIO()):
            assert all([F.fold(str(kit), str(out), g) for g in (1, 2)])

    def look(self, change=None, files=None):
        """(exit code, [fault], all that is printed). change gets {case: record}, files the folder outputs/"""
        d = pathlib.Path(tempfile.mkdtemp(dir=self.top))
        out = d / 'outputs'
        shutil.copytree(self.top / 'base' / 'outputs', out)
        if change:
            paths = sorted(out.glob('*/*.jsonl'))
            R = {r['case']: (p, r) for p in paths for r in map(json.loads, p.read_text().splitlines())}
            change({k: r for k, (_, r) in R.items()})
            for p in paths:
                p.write_text(''.join(json.dumps(r) + '\n' for q, r in R.values() if q == p))
        if files:
            files(out)
        with contextlib.redirect_stdout(io.StringIO()) as f:
            code = C.main([str(d)])
        text = f.getvalue()
        self.assertIsNone(re.search('[0-9a-f]{16}', text), 'a word of an output, or a digest')
        self.assertNotIn(SECRET, text)
        faults = [x[2:] for x in text.split('kinds of text:')[0].splitlines()[1:]]
        self.assertEqual((code, text.split('\n')[0]), (1, 'P207MF_RECORDS_FAIL') if faults else (0, 'P207MF_RECORDS_PASS'), text)
        return code, faults, text

    def one(self, line, change=None, files=None):
        """this fault and no other"""
        self.assertEqual(self.look(change, files)[1], [line])

    def among(self, line, change=None, files=None):
        faults = self.look(change, files)[1]
        self.assertTrue(any(line in x for x in faults), (line, faults))

    def out_text(self, old, new):
        def change(R):
            for r in R.values():
                for t in r['texts'].values():
                    if isinstance(t, dict):
                        t['out'] = t['out'].replace(old, new)
        return change

    # ---- what passes, and what is printed then
    def test_whole_records_pass(self):
        code, faults, text = self.look()
        self.assertEqual((code, faults), (0, []), text)
        for k in OTHERS:
            self.assertIn('\n  %s: seen\n' % k, text)
        for line in ('t0014 call: no error, 1 warnings, the last MATLAB:nearlySingularMatrix', 't0023 bct: error without an id, 0 warnings',
                     't0007 probe_eig: not called', 't0024: not there: WR'):
            self.assertIn('\n  %s\n' % line, text)

    def test_nan_other_is_listed(self):
        code, _, text = self.look(lambda R: R['t0017']['outputs']['Z'].update(nan_other=5))
        self.assertEqual(code, 0)
        self.assertIn('t0017 Z: nan_other 5\n', text)

    # ---- the kinds of text
    def test_a_required_kind_is_missing(self):
        self.one('no call gave: a singular matrix', self.out_text('Matrix is singular to working precision', 'x'))
        self.one('no call gave: RCOND = NaN', self.out_text('RCOND = NaN', 'x'))

        def loud(R):
            for r in R.values():
                for t in r['texts'].values():
                    if isinstance(t, dict) and not t['out'] and t['err'] is None:
                        t.update(said(SINGULAR))
        self.among('no call gave: no error and no warning', loud)

    def test_another_kind_is_missing(self):
        for kind, change in (
                ('a nearly singular matrix', self.out_text('Matrix is close to singular', 'x')),
                ('two warnings', lambda R: R['t0025']['texts'].update(bct=said(NEARLY))),
                ('an error without an id', lambda R: R['t0023']['texts'].update(bct=said(err='a:b'))),
                ('the size error', lambda R: R['t0024']['texts'].update(gv=said(err='a:b')))):
            with self.subTest(kind):
                code, faults, text = self.look(change)
                self.assertEqual((code, faults), (0, []), text)
                self.assertEqual([k for k in OTHERS if '\n  %s: not seen\n' % k in text], [kind])
                self.assertEqual([k for k in OTHERS if '\n  %s: seen\n' % k in text], [k for k in OTHERS if k != kind])

    # ---- texts
    def test_the_result_of_a_call(self):
        self.one("t0003 call: no error, 1 warnings, the last a:b; it should be ['none', 1, 'MATLAB:singularMatrix']",
                 lambda R: R['t0003']['texts']['call'].update(warn_id='a:b'))
        self.one("t0003 call: no error, 2 warnings, the last MATLAB:singularMatrix; it should be ['none', 1, 'MATLAB:singularMatrix']",
                 lambda R: R['t0003']['texts'].update(call=said(SINGULAR, SINGULAR)))
        self.among("t0011 rcond: error a:b, 0 warnings; it should be ['none', 0, '']", lambda R: R['t0011']['texts'].update(rcond=said(err='a:b')))

    def test_the_form_of_a_text(self):
        self.one('t0011 lu: not the text of a call', lambda R: R['t0011']['texts']['lu'].pop('warn_id'))
        self.among('t0011 lu: its error is not an id and a message', lambda R: R['t0011']['texts']['lu'].update(err={'id': 'a:b'}))
        self.one("t0001 call: 0 warnings, and the id of the last one is 'a:b'", lambda R: R['t0001']['texts']['call'].update(warn_id='a:b'))
        self.one("t0014 call: 1 warnings, and the id of the last one is ''", lambda R: R['t0014']['texts']['call'].update(warn_id=''))

    def test_which_texts_are_there(self):
        self.one('t0008: the text gv is missing', lambda R: (R['t0008']['texts'].pop('gv'), R['t0008']['outputs'].pop('WR')))
        self.one('t0023: the text step_Z is there', lambda R: (R['t0023']['texts'].update(step_Z=said(err='a:b')),
                                                               R['t0023']['texts'].update(step_Z=dict(said(err='a:b'), err=None)),
                                                               R['t0023']['outputs'].update(Z=dict(R['t0013']['outputs']['Z']))))
        self.one("t0011: outputs or texts that the driver has not: ['x']", lambda R: R['t0011']['texts'].update(x=said()))

    def test_probes(self):
        self.among('t0011 probe_inv: not called in the place of called', lambda R: R['t0011']['texts'].update(probe_inv=C.NOT_CALLED))
        self.among('t0017 probe_inv: called in the place of not called', lambda R: R['t0017']['texts'].update(probe_inv=''))
        self.among('t0002 probe_eig: a probe that ended in another way in the place of any', lambda R: R['t0002']['texts'].update(probe_eig='a:b: ' + SECRET))

    # ---- outputs
    def test_which_outputs_are_there(self):
        self.one('t0011: the output norm1_A is missing', lambda R: R['t0011']['outputs'].pop('norm1_A'))
        self.one("t0011: outputs or texts that the driver has not: ['x']", lambda R: R['t0011']['outputs'].update(x=1))
        self.one('t0024: the output WR is there', lambda R: R['t0024']['outputs'].update(WR=R['t0024']['outputs']['R']))
        self.one('t0002: the output M is missing', lambda R: R['t0002']['outputs'].pop('M'))
        self.one('t0011: the output probe_getrf_LU is missing', lambda R: R['t0011']['outputs'].pop('probe_getrf_LU'))
        self.one('t0017: the output probe_getrf_ipiv is there', lambda R: R['t0017']['outputs'].update(probe_getrf_ipiv={'size': [9, 1], 'hex': [WORD] * 9}))
        self.one('t0011: the output probe_getri_A is missing', lambda R: R['t0011']['outputs'].pop('probe_getri_A'))
        self.one('t0003: the output probe_getri_info is there', lambda R: R['t0003']['outputs'].update(probe_getri_info=R['t0011']['outputs']['probe_getri_info']))
        self.among('t0015: the output V is missing', lambda R: R['t0015']['outputs'].pop('V_im'))

    def test_the_form_of_an_output(self):
        Z, long = (lambda R: R['t0003']['outputs']['Z']), (lambda R: R['t0028']['outputs']['Z'])
        self.one('t0003 Z: size [7, 6] in the place of [7, 7]', lambda R: Z(R).update(size=[7, 6]))
        self.one("t0003 Z: it holds ['hex', 'sha256', 'size'] in the place of ['hex', 'size']", lambda R: Z(R).update(sha256='0' * 64))
        self.one("t0028 Z: it holds ['hex', 'size'] in the place of ['sha256', 'size']", lambda R: (long(R).pop('sha256'), long(R).update(hex=[WORD] * 4096)))
        self.one('t0028 Z: its sha256 is no digest', lambda R: long(R).update(sha256='0' * 63))
        self.one('t0003 Z: not 49 hex words', lambda R: Z(R)['hex'].pop())
        self.one('t0003 Z: not 49 hex words', lambda R: Z(R)['hex'].__setitem__(4, WORD.upper()))

    def test_a_kept_output(self):
        blob = 'b02/blobs/t0016__Z.bin'
        Z = lambda R: R['t0016']['outputs']['Z']
        self.one("t0016 Z: it holds ['blob', 'size'] in the place of ['blob', 'sha256', 'size']", lambda R: Z(R).pop('sha256'))
        self.one("t0016 Z: its sha256 isn't that of its words", lambda R: Z(R).update(sha256='0' * 64))
        self.one("t0016 Z: its sha256 isn't that of its words", files=lambda d: (d / blob).write_bytes(struct.pack('>4225d', *range(4225))))
        self.one('t0016 Z: its blob has 8 bytes in the place of 33800', files=lambda d: (d / blob).write_bytes(bytes(8)))
        self.among('t0016 Z: its blob is missing or has another name', files=lambda d: (d / blob).unlink())
        self.among('t0016 Z: its blob is missing or has another name', lambda R: Z(R).update(blob='x.bin'))
        self.one('t0016 Z: its blob is missing or has another name', lambda R: Z(R).update(blob='x.bin'), lambda d: (d / blob).rename(d / 'b02/blobs/x.bin'))

    # ---- records, blocks and files
    def test_the_fields_of_a_record(self):
        self.one("t0011: its fields are ['case', 'failed', 'n', 'outputs', 'part', 'texts']", lambda R: R['t0011'].update(failed='x'))
        self.one('t0011: part inv1 and n 45', lambda R: R['t0011'].update(n=45))
        self.one('t0011: part inv2 and n 44', lambda R: R['t0011'].update(part='inv2'))

    def test_the_records_of_a_block(self):
        path = 'b01/p207d_inv1.jsonl'
        lines = lambda d: (d / path).read_text().splitlines(True)
        self.one("b01: the cases are ['t0001', 't0003', 't0006', 't0011']", files=lambda d: (d / path).write_text(''.join(lines(d)[:4])))
        self.one("b01: the cases are ['t0001', 't0003', 't0006', 't0011', 't0014', 't0014']", files=lambda d: (d / path).write_text(''.join(lines(d) + lines(d)[4:])))
        self.among("b01: the cases are ['x', 't0003'", lambda R: R['t0001'].update(case='x'))
        self.one('b01: no records that can be read', files=lambda d: (d / path).write_text('x\n'))
        self.one('b01: no records that can be read', files=lambda d: (d / path).unlink())

    def test_the_counts_of_a_block(self):
        def counts(**new):
            return lambda d: (d / 'b01/fold.json').write_text(json.dumps(dict(json.loads((d / 'b01/fold.json').read_text()), **new)))
        for new in ({'records': 4}, {'bad_lines': 1}, {'missing': ['t0001']}, {'loose': ['x']}, {'failed': ['t0001']}):
            self.among('b01: fold.json says ', files=counts(**new))
        self.among('b01: no fold.json that can be read', files=lambda d: (d / 'b01/fold.json').write_text('x'))
        self.among('b01: no fold.json that can be read', files=lambda d: (d / 'b01/fold.json').unlink())

    def test_the_files_of_a_block(self):
        self.one("b01: files that no record names, or not all of them: ['x']", files=lambda d: (d / 'b01/x').write_text(''))
        self.one("b02: files that no record names, or not all of them: ['blobs/x.bin']", files=lambda d: (d / 'b02/blobs/x.bin').write_text(''))

    def test_the_blocks(self):
        self.among("outputs/ holds ['b01', 'b02', 'b03', 'b04', 'b05']", files=lambda d: shutil.rmtree(d / 'b06'))
        self.one("outputs/ holds ['b01', 'b02', 'b03', 'b04', 'b05', 'b06', 'b07']", files=lambda d: (d / 'b07').mkdir())
        self.among('outputs/ holds []', files=shutil.rmtree)

    def test_usage(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual((C.main([]), C.main(['a', 'b'])), (2, 2))


if __name__ == '__main__':
    unittest.main()
