#!/usr/bin/env python3
"""Self-test of the G4 battery, part 1: the two kits, the two workflows and tools/check_g4body.py. No MATLAB; the records are made up, and every
broken copy must fail with the message that names its fault. Python 3 stdlib."""
import copy
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_g4body as C  # noqa: E402
import g4body_kit as K  # noqa: E402
import gen_g4body as REAL  # noqa: E402
import gen_g4body_trial as TRIAL  # noqa: E402

FLOWS = HERE.parent / '.github' / 'workflows'
ZERO = '0' * 16
SHA, RUN = 'a' * 40, '77'


def digest(m):
    return hashlib.sha256(repr(m[:2]).encode() + m[2].tobytes()).hexdigest()


def plain(m):
    """a matrix with fewer than 20 different values (zeros, masks, single edges, cycles, labels) says nothing about a shared draw"""
    return len(set(m[2])) < 20


class Kits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.real, cls.trial = REAL.make(), TRIAL.make()

    def test_the_table_is_pinned(self):
        self.assertEqual(hashlib.sha256(K.TABLE.read_bytes()).hexdigest(), K.TABLE_SHA256)
        old = K.TABLE_SHA256
        K.TABLE_SHA256 = '0' * 64
        try:
            with self.assertRaises(SystemExit):
                K.table()
        finally:
            K.TABLE_SHA256 = old

    def test_the_consensus_inputs_are_the_checked_ones(self):
        for gen, kit in ((REAL, self.real), (TRIAL, self.trial)):
            K.cons_inputs(kit, gen.CONS_SHA256)
            calls = [c for p in kit.parts.values() for c in p if c['fn'] == 'consensus_und']
            self.assertEqual(len(calls), 4)
            for c in calls:
                c['seed'] += 1
                with self.assertRaises(SystemExit):
                    K.cons_inputs(kit, gen.CONS_SHA256)
                c['seed'] -= 1
                flat = kit.mats[c['args'][0]['value']][2]
                old, flat[1] = flat[1], flat[1] + 1
                with self.assertRaises(SystemExit):
                    K.cons_inputs(kit, gen.CONS_SHA256)
                flat[1] = old
            K.cons_inputs(kit, gen.CONS_SHA256)

    def test_every_line_of_the_table_has_a_call_in_both_kits(self):
        for kit in (self.real, self.trial):
            self.assertEqual({r['row'] for r in kit.rows}, kit.used & {r['row'] for r in kit.rows})
            self.assertEqual(len(kit.rows), 493)

    def test_the_older_calls_are_unchanged(self):
        """every call of the kits for table v0.2.6 is still there: id, order, part, arguments, seed, expected outcome and the bytes of its matrices.
        `needs` is not part of it: it only says which further functions a call reaches, and the table now names seven more of them. NAMED lists them
        with the functions whose calls they stand in, and the number of older calls that name them in the disclosed run and in the trial.
        The matrices of part own_eig have new seeds, so their bytes are left out; test_the_seeds_of_own_eig looks at them. The fine-tuning call on
        20 nodes has another matrix and is left out; the trial's calls counted as group a, before its parts got the groups of the disclosed run."""
        directed = [d + 'In' for d in ('In', 'Out')] + [d + 'Out' for d in ('In', 'Out')]
        NAMED = {'gtom': (['gtom2'], (2, 2)),
                 'assortativity_bin': (['assortativity_' + x for x in ['bin2'] + directed], (28, 28)),
                 'assortativity_wei': (['assortativity_wei' + x for x in ['2'] + directed], (36, 36)),
                 'betweenness_wei': (['betweenness_wei_length'], (12, 12)),
                 'edge_betweenness_wei': (['edge_betweenness_wei_length'], (12, 12)),
                 'path_transitivity': (['path_transitivity2'], (70, 59)),
                 'strengths_und_sign': (['strengths_und_sign_' + x for x in ('Spos', 'Sneg', 'vpos', 'vneg')], (16, 16))}
        for at, (kit, want) in enumerate(((self.real, (1937, '0d326555b65e7b5f863e280a973f1b06c42697804795ebe420823e86c7c4e579')),
                                          (self.trial, (1988, 'efffab69ea3bc6fcbfcffc8b404f42a0ad26030e9756e9b2acedd54b3f7f5d23')))):
            h, count, named = hashlib.sha256(), 0, dict.fromkeys(NAMED, 0)
            for part, calls in kit.parts.items():
                for c in calls if part not in kit.added and part != 'own_tune' else ():
                    x, needs = kit.index[part][c['id']], {n['fn'] for n in c['needs']}
                    for fn, (callers, _) in NAMED.items():
                        self.assertEqual(fn in needs, c['fn'] in callers, c['id'])
                        named[fn] += fn in needs
                    h.update(json.dumps([{f: v for f, v in c.items() if f != 'needs'}, x['expect'], 'a' if at else kit.group[part], part in kit.own, part in kit.busy]).encode())
                    for a in c['args']:
                        if a['kind'] in ('mat', 'columns', 'distances') and part != 'own_eig':
                            r, k, flat = kit.mats[a['value']]
                            h.update(repr((r, k)).encode() + hashlib.sha256(flat.tobytes()).digest())
                    count += 1
            self.assertEqual((count, h.hexdigest()), want)
            self.assertEqual(named, {fn: numbers[at] for fn, (_, numbers) in NAMED.items()})

    def test_the_added_calls_break_one_rule_and_no_other(self):
        for kit in (self.real, self.trial):
            calls = {c['id'][len(kit.prefix):]: c for p in kit.added for c in kit.parts[p]}
            self.assertEqual(len(calls), 220 if kit is self.real else 211)

            def W(cid):
                r, k, flat = kit.mats[next(a['value'] for a in calls[cid]['args'] if a['kind'] == 'mat')]
                return r, k, flat, [flat[i * r:(i + 1) * r] for i in range(k)]                 # the last one: columns
            for case, n, edge, same in (('R24-r1-C1', 1001, True, True), ('R24-r1-C17', 1001, True, False), ('R24-r2-C1', 1001, True, True), ('R17-r3-C1', 1001, True, False),
                                        ('R24-a1-C1', 1000, True, True), ('R24-a1-C17', 1000, True, False), ('R24-a2-C1', 1001 if kit is self.real else 1002, False, True),
                                        ('R25-r1-M38', 1201, True, False), ('R25-a1-M54', 1200, True, False)):
                r, k, flat, cols = W(case)
                self.assertEqual((r, k, any(flat), all(cols[i][j] == cols[j][i] for i in range(n) for j in range(i))), (n, n, edge, same), case)
            for n in kit.sizes:
                self.assertFalse(any(W(f'R23-r1-{n}-SWP-B')[2]))
                self.assertLess(sum(W(f'R23-r2-{n}-SWP-W')[2]), 0)
                self.assertEqual(sorted(W(f'R23-a1-{n}-SWP-W')[2])[-3:], [0.0, 5e-324, 5e-324])
                for case, values, diagonal in (('R26-r1', {0.0, 0.5, 1.0}, 0), ('R26-r2', {0.0, 0.5, 1.0}, 1), ('R26-a1', {0.0, 1.0}, 0), ('R26-a2', {0.0, 1.0}, 0), ('R27-r1', {0.0, 1.0}, 1)):
                    _, _, flat, cols = W(f'{case}-{n}-M81')
                    self.assertEqual((set(flat), sum(cols[i][i] for i in range(n))), (values, diagonal), case)
                self.assertEqual(sum(struct.pack('>d', x).hex() == '8' + '0' * 15 for x in W(f'R26-a2-{n}-M81')[2]), 2)

    def test_the_seeds_of_own_eig(self):
        """the generator pins the words of these matrices, so a kit that was made has them; a wrong pin stops it"""
        self.assertFalse({s for s, _ in REAL.EIG.values()} & {s for s, _ in TRIAL.EIG.values()})
        for gen, kit in ((REAL, self.real), (TRIAL, self.trial)):
            got = [kit.mats[c['args'][0]['value']] for c in kit.parts['own_eig']]
            self.assertEqual([m[:2] for m in got], [(n, n) for n in gen.EIG])
            for (n, (_, want)), (_, _, flat) in zip(gen.EIG.items(), got):
                self.assertEqual(hashlib.sha256(struct.pack(f'>{n * n}d', *flat)).hexdigest(), want)
        with self.assertRaises(SystemExit):
            K.python_gauss(40, TRIAL.EIG[40][0] + 1, TRIAL.EIG[40][1])

    def test_the_products_with_10_rows(self):
        for kit, widths in ((self.real, list(range(2, 12))), (self.trial, [5])):
            calls = kit.parts['gram']
            self.assertEqual([kit.mats[c['args'][0]['value']][:2] for c in calls], [(10, w) for w in widths])
            self.assertTrue(all((c['op'], c['fn'], c['outs'], c['seed']) == ('prim', 'gram', ['G'], None) and kit.index['gram'][c['id']]['use'] == 'recorded' for c in calls))

    def test_the_fine_tuning_call_has_an_asymmetric_network(self):
        for kit in (self.real, self.trial):
            (c,) = kit.parts['own_tune']
            r, k, flat = kit.mats[c['args'][0]['value']]
            self.assertEqual((c['id'], c['fn'], r, k), (kit.prefix + 'R18-a2-20-run', 'modularity_finetune_und_sign', 20, 20))
            self.assertTrue(min(flat) < 0 < max(flat) and any(flat[20 * j + i] != flat[20 * i + j] for i in range(20) for j in range(i)))
            self.assertFalse(any(flat[21 * i] for i in range(20)))

    def test_the_trial_has_every_group_of_the_disclosed_run(self):
        """a step after the battery sees in the trial the same kinds of results folder as in the run"""
        self.assertEqual(set(self.trial.group.values()), set(self.real.group.values()))
        self.assertEqual({p: self.real.group[p] for p in self.real.group if p in self.trial.group and self.real.group[p] != self.trial.group[p]}, {})

    def test_nothing_is_shared_between_the_kits(self):
        a, b = self.trial, self.real
        self.assertTrue(all(c.startswith('tr-') for p in a.index.values() for c in p))
        self.assertTrue(all(n.startswith('tr_') for n in a.mats if n != K.EMPTY))
        self.assertFalse(any(c.startswith('tr-') for p in b.index.values() for c in p))
        self.assertFalse(set(a.seeds) & set(b.seeds))
        self.assertFalse({digest(m) for m in a.mats.values() if not plain(m)} & {digest(m) for m in b.mats.values() if not plain(m)})
        self.assertNotEqual(REAL.COMPONENT, TRIAL.COMPONENT)

    def test_blob_names_stay_unique(self):
        for kit in (self.real, self.trial):
            ids = [c for p in kit.index.values() for c in p]
            self.assertEqual(len({re.sub(r'[^A-Za-z0-9_-]', '_', c) for c in ids}), len(ids))

    def test_only_recorded_calls_stand_in_steps_that_may_fail(self):
        for kit in (self.real, self.trial):
            for part in kit.own:
                for c, x in kit.index[part].items():
                    self.assertTrue(x['use'] == 'recorded' or part in ('own_tune', 'own_r24_none'), c)
            self.assertTrue(set(kit.busy) <= set(kit.own))

    def test_the_workflow_steps_are_the_parts_of_the_kit(self):
        for name, kit, folder, word in (('ref-g4body.yml', self.real, 'g4body', 'Battery'), ('trial-g4body.yml', self.trial, 'g4body-trial', 'Trial')):
            text = (FLOWS / name).read_text(encoding='utf-8')
            steps = [s for s in re.split(r'\n      - ', text) if 'uses: matlab-actions/run-command@' in s]
            got = []
            for s in steps:
                part = re.match(r'name: "' + word + r' g4body, part (\w+) \(', s)[1]
                group = re.search(r"matrix\.group == '(\w)'", s)
                minutes = int(re.search(r'\n        timeout-minutes: (\d+)\n', s)[1])
                if part.startswith('phase1'):
                    self.assertIn(f"'cases/{folder}/{part}', 'results/{folder}/{part}', '{ {'phase1m': 'g1measures', 'phase1c': 'construct'}[part] }')", s)
                    continue
                self.assertIn(f"'cases/{folder}/{part}', 'results/{folder}', '{part}', '{folder.replace('-', '_')}')", s)
                self.assertEqual('\n        continue-on-error: true\n' in s, part in kit.own, part)
                self.assertTrue(part not in kit.busy or minutes <= 10, part)
                got.append((part, group and group[1]))
            self.assertEqual(got[0], ('env', None))
            self.assertEqual(sorted(got[1:]), sorted((p, kit.group[p]) for p in kit.parts))
            self.assertEqual('part phase1c ' in text, bool(kit.old_construct))
            self.assertIn(f"group: [{', '.join(sorted(set(kit.group.values())))}]", text)


class HashOutputs(unittest.TestCase):
    """the text of the step itself, run the way the runner does it, on made-up results folders"""

    def run_step(self, flow, folder, files):
        text = (FLOWS / flow).read_text(encoding='utf-8')
        block = re.search(r'\n      - name: Hash outputs\n(?:        if: .*\n)        run: \|\n((?:          .*\n)+)', text)[1]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / 'results' / folder).mkdir(parents=True)
            for name, data in files.items():
                path = tmp / 'results' / folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            (tmp / 'step.sh').write_text(re.sub('(?m)^          ', '', block))
            done = subprocess.run(['bash', '-e', str(tmp / 'step.sh')], cwd=tmp, capture_output=True, text=True)
            out = tmp / 'results' / folder / 'outputs_sha256.txt'
            return done.returncode, out.read_text().splitlines() if out.is_file() else None

    def test_every_kind_of_results_folder(self):
        def sha(data):
            return hashlib.sha256(data).hexdigest()
        blobs = {'blobs/b.bin': b'2', 'blobs/a.bin': b'1'}
        kinds = {'without phase1m': {'g4fn_x.jsonl': b'x', **blobs}, 'without any blob': {'g4fn_x.jsonl': b'x'},
                 'phase1m without blobs': {'g4fn_x.jsonl': b'x', 'phase1m/measures.jsonl': b'm', **blobs},
                 'phase1m with blobs': {'g4fn_x.jsonl': b'x', 'phase1m/measures.jsonl': b'm', 'phase1m/blobs/c.bin': b'3', **blobs}}
        for flow, folder in (('ref-g4body.yml', 'g4body'), ('trial-g4body.yml', 'g4body-trial')):
            for kind, files in kinds.items():
                with self.subTest(f'{flow}, {kind}'):
                    code, lines = self.run_step(flow, folder, files)
                    want = [f'{sha(files[n])}  {n}' for n in ('g4fn_x.jsonl', 'phase1m/measures.jsonl') if n in files]
                    joined = b''.join(files[n] for n in sorted(files) if n.endswith('.bin'))
                    self.assertEqual(lines, want + [f'{sha(joined)}   blobs (concatenated, sorted by name)'])
                    self.assertEqual(code, 0, 'the step ends with an error although every line is written')


def made_up(kit, expect, folder):
    """records that pass: one zero word per output, the expected error where there is one, MATLAB's own number where the check knows it"""
    results, session = folder / 'results', folder / 'reached'
    for d in (results / 'blobs', results / 'phase1c', session):
        d.mkdir(parents=True)
    one = {'size': [1, 1], 'hex': [ZERO]}
    for part, specs in expect['parts'].items():
        texts = {c['id']: next(a['value'] for a in c['args'] if a['kind'] == 'texts') for c in kit.parts[part] if c['op'] == 'typed'}
        with open(results / f'g4fn_{part}.jsonl', 'w') as fh:
            for case, s in specs.items():
                r = {'case': case, 'part': part, 'outputs': {o: one for o in s['outs']}, 'notes': {'fn': 'x'}}
                kind, _, want = s['expect'].partition(':')
                if kind == 'error':
                    r.update(outputs={}, error={'identifier': want, 'message': 'm', 'top': 'g4_refuse:1'})
                if kind == 'complex':
                    r['outputs'] = {o + t: one for o in s['outs'] for t in ('_re', '_im')}
                    r['notes']['complex'] = s['outs']
                if case in texts and kind == 'ok':
                    w = {'size': [1, len(texts[case])], 'hex': [C.word(float(t)) for t in texts[case]]}
                    r['outputs'].update(value=w, single=w)
                fh.write(json.dumps({'case': case + '-begin', 'part': 'begin', 'outputs': {}, 'notes': {}}) + '\n' + json.dumps(r) + '\n')
        (session / f'g4body_trial_g4fn_{part}.txt').write_text(f'# part {part}\n<BCT>/degrees_und.m\n<GV>/helper.m\n<DRV>/ref_g4fn.m\n# other files: 3\n')
    env = {'case': 'g4fn-env', 'part': 'env', 'outputs': {'own_str2double': one}, 'notes': {'which': ['degrees_und <BCT>/degrees_und.m'], 'wrong': []}}
    (results / 'g4fn_env.jsonl').write_text(json.dumps(env) + '\n')
    (results / 'phase1c' / 'construct.jsonl').write_text(''.join(json.dumps({'case': c['case'], 'outputs': {'W': one}, 'error': [], 'warnings': []}) + '\n'
                                                                 for c in kit.old_construct))
    return results, session


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit, cls.tmp = TRIAL.make(), pathlib.Path(tempfile.mkdtemp())
        cls.expect = json.loads(json.dumps(TRIAL.expect(cls.kit)))
        cls.kit.write(cls.tmp / 'kit')
        made_up(cls.kit, cls.expect, cls.tmp / 'good')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def look(self, change=None, groups=None, born=None, limits=None):
        """(faults, differences, notes) of a copy of the good records after one change, over all groups or those named"""
        d = self.tmp / 'copy'
        shutil.copytree(self.tmp / 'good', d)
        try:
            if change:
                change(d)
            got = [C.examine(d / 'results', self.tmp / 'kit', g, d / 'reached', self.expect, born, limits) for g in groups or sorted(self.expect['groups'])]
            return tuple(sorted({x for r in got for x in r[k]}) for k in range(3))
        finally:
            shutil.rmtree(d)

    def edit(self, part, pick, f):
        """a change of the first record of a part for which pick(record) holds; f may return False to delete it"""
        def change(d):
            path = d / 'results' / f'g4fn_{part}.jsonl'
            rows = [json.loads(ln) for ln in path.read_text().splitlines()]
            k = next(k for k, r in enumerate(rows) if not r['case'].endswith('-begin') and pick(r))
            if f(rows[k]) is False:
                del rows[k]
            path.write_text(''.join(json.dumps(r) + '\n' for r in rows))
        return change

    def test_good_records_pass(self):
        faults, differ, notes = self.look()
        self.assertEqual((faults, differ), ([], []))

    def test_a_file_without_a_line_is_listed_with_all_its_parts(self):
        lines = C.examine(self.tmp / 'good/results', self.tmp / 'kit', 'a', self.tmp / 'good/reached', self.expect)[3]
        parts = self.expect['groups']['a']
        self.assertIn(f"- <GV>/helper.m ({len(parts)} part(s): {', '.join(parts)})", lines)

    def test_each_fault_is_named(self):
        def anyone(r):
            return True

        def error(ident, top='somewhere:1'):
            return lambda r: r.update(outputs={}, error={'identifier': ident, 'message': 'm', 'top': top})

        def outputs(**kw):
            return lambda r: r['outputs'].update(kw)

        def bad_blob(r):
            r['outputs']['W'] = {'size': [70, 70], 'blob': 'x__W.bin'}
        word1 = {'size': [1, 1], 'hex': ['3ff0000000000000']}
        cases = [
            ('no record', 0, self.edit('std1', anyone, lambda r: False)),
            ('is missing', 0, lambda d: (d / 'results/g4fn_std1.jsonl').unlink()),
            ('never started', 0, lambda d: (d / 'results/g4fn_own_r11_r1_1.jsonl').write_text('')),
            ('fault of the harness', 0, self.edit('std1', anyone, error('g4fn:path'))),
            ('fault of the harness', 0, self.edit('own_r14_m78', anyone, error('MATLAB:UndefinedFunction', 'ref_g4fn>run_call:81'))),
            ('expected', 1, self.edit('std1', anyone, error('MATLAB:other'))),
            ('no error, expected', 1, self.edit('ref1', lambda r: 'error' in r, lambda r: r.pop('error') and None)),
            ('expected', 0, self.edit('std1', anyone, outputs(more=word1))),
            ('complex outputs', 0, self.edit('cplx', anyone, lambda r: r.update(outputs={'V': word1, 'D': word1}, notes={}))),
            ('words for size', 0, self.edit('con1', anyone, outputs(W={'size': [2, 2], 'hex': [ZERO]}))),
            ('is missing or has not', 0, self.edit('con1', anyone, bad_blob)),
            ('no record names it', 0, lambda d: (d / 'results/blobs/stray.bin').write_bytes(b'')),
            ('not a call of the kit', 0, lambda d: self.add(d, '{"case": "tr-unknown"}\n')),
            ('nearest binary64', 0, self.edit('txt', lambda r: 'text-' in r['case'], lambda r: [r['outputs'][k]['hex'].__setitem__(0, ZERO) for k in ('value', 'single')] and None)),
            ('other words on one text', 0, self.edit('txt', lambda r: 'text-' in r['case'], lambda r: r['outputs'].update(single=word1))),
            ('DIFFERENT', 0, self.edit('con0', anyone, outputs(W=word1))),
            ('not compared', 0, lambda d: (d / 'results/phase1c/construct.jsonl').unlink()),
            ('but the table takes degrees_und from', 0, lambda d: (d / 'reached/g4body_trial_g4fn_std1.txt').write_text('<GV>/BCT/degrees_und.m\n')),
            ('no list of reached files', 0, lambda d: (d / 'reached/g4body_trial_g4fn_std1.txt').unlink()),
            ('wrong place', 0, lambda d: self.env(d, notes={'which': [], 'wrong': ['degrees_und']})),
            ('str2double of its own', 0, lambda d: self.env(d, outputs={'own_str2double': word1})),
        ]
        for message, where, change in cases:
            with self.subTest(message):
                got = self.look(change)[where]
                self.assertTrue(any(message in x for x in got), got[:3])

    def add(self, d, line):
        with open(d / 'results/g4fn_std1.jsonl', 'a') as fh:
            fh.write(line)

    def env(self, d, **kw):
        path = d / 'results/g4fn_env.jsonl'
        path.write_text(json.dumps({**json.loads(path.read_text()), **kw}) + '\n')

    def test_what_is_only_listed(self):
        def hang(d):
            path = d / 'results/g4fn_own_r11_r1_1.jsonl'
            path.write_text(path.read_text().splitlines()[0] + '\n')
            (d / 'reached/g4body_trial_g4fn_own_r11_r1_1.txt').unlink()
        faults, differ, notes = self.look(hang)
        self.assertEqual((faults, differ), ([], []))
        self.assertTrue(any('may never return' in n for n in notes))
        faults, differ, notes = self.look(self.edit('own_r14_m78', lambda r: True, lambda r: r.update(outputs={}, error={'identifier': 'MATLAB:x', 'message': '', 'top': 'eig:1'})))
        self.assertEqual((faults, differ), ([], []))

    def test_a_call_stopped_by_the_step_limit_is_named_as_that(self):
        def cut(part, lines):
            def change(d):
                path = d / f'results/g4fn_{part}.jsonl'
                path.write_text(''.join(path.read_text().splitlines(True)[:lines]))
            return change
        limits = C.step_limits(True)
        said = f"stopped by the step limit of {limits['own_tune']} minutes"
        for seconds, later, named in ((0, 1000, True), (40, 1000, True), (-250, 1000, False), (3600, 5000, False), (0, None, False)):
            born = {'gate_open.txt': 100, 'g4fn_env.jsonl': 200, 'g4fn_own_tune.jsonl': 1000}
            if later:
                born.update({'g4fn_own_r19a_x.jsonl': 1000 + 60 * limits['own_tune'] + seconds, 'gate_close.txt': 90000})
            faults, _, _ = self.look(cut('own_tune', 1), 'c', born, limits)
            self.assertEqual(faults, ['own_tune: tr-R18-a2-20-run: no record' + (': ' + said if named else '')], (seconds, later))
        # a part of several calls: the one that ran and those that never began; a call that may never return is listed, not a fault
        part = next(p for p in self.expect['own'] if len(self.expect['parts'][p]) > 1 and p not in self.expect['busy'])
        born = {f'g4fn_{part}.jsonl': 1000, 'gate_close.txt': 1000 + 60 * limits[part]}
        faults, _, _ = self.look(cut(part, 1), 'c', born, limits)
        self.assertEqual(len(faults), 2 * len(self.expect['parts'][part]) - 1)
        self.assertTrue(all('stopped by the step limit' in x for x in faults))
        born = {'g4fn_own_r11_r1_1.jsonl': 1000, 'gate_close.txt': 1000 + 60 * limits['own_r11_r1_1']}
        faults, _, notes = self.look(cut('own_r11_r1_1', 1), 'b', born, limits)
        self.assertEqual(faults, [])
        self.assertTrue(any('stopped by the step limit' in n and 'may never return' in n for n in notes))

    def test_the_step_limits_are_read_from_the_workflows(self):
        for trial, gen in ((True, TRIAL), (False, REAL)):
            limits = C.step_limits(trial)
            self.assertLessEqual({'env', *gen.make().parts}, set(limits))
        self.assertEqual((C.step_limits(False)['own_tune'], C.step_limits(True)['own_tune']), (20, 5))

    def test_creation_times(self):
        born = C.created(self.tmp / 'good/results')
        self.assertTrue(set(born) <= {f'g4fn_{p}.jsonl' for p in ['env', *self.expect['parts']]})
        self.assertEqual(C.created(self.tmp / 'nothing'), {})

    def test_the_verdict(self):
        def passing(g):
            return {'cpu.txt': 'CPU approved: X\n', 'gate/gate_close.txt': 'GRAPH_GATE_PASS\n', 'trial_check.txt': f'TRIAL_CHECK_PASS group={g}\n',
                    'outputs_sha256.txt': ''.join(f'{"b" * 64}  g4fn_{p}.jsonl\n' for p in ['env', *self.expect['groups'][g]])}
        B = next(g for g, parts in self.expect['groups'].items() if self.expect['busy'][0] in parts)          # the group of the calls that may hang
        good = passing(B)
        refused = {'cpu.txt': 'x\n', 'refused.txt': 'REFUSED\tdraw\tCPU rejected: Y\n'}
        busy = f"g4fn_{self.expect['busy'][0]}.jsonl"

        def state(draws, ends=None, others=2):
            """draws: of group B; every other group has `others` draws that pass"""
            d = self.tmp / 'verdict'
            (d / 'zips').mkdir(parents=True)
            try:
                jobs, arts = [], []
                every = [(k, B, m, (ends or {}).get(k, 'success')) for k, m in enumerate(draws, 1)]
                every += [(k, g, passing(g), 'success') for g in self.expect['groups'] if g != B for k in range(1, others + 1)]
                for k, g, members, end in every:
                    jobs.append({'name': f'battery (ubuntu-22.04, {k}, {g})', 'conclusion': end, 'steps': []})
                    buf = io.BytesIO()
                    with zipfile.ZipFile(buf, 'w') as z:
                        for name, text in members.items():
                            z.writestr(name, text)
                    name = f'trial-draw-g4body-ubuntu-22.04-{k}-{g}-a1'
                    (d / 'zips' / f'{name}.zip').write_bytes(buf.getvalue())
                    arts.append({'id': len(arts) + 1, 'name': name, 'expired': False, 'digest': 'sha256:' + hashlib.sha256(buf.getvalue()).hexdigest(),
                                 'workflow_run': {'id': int(RUN), 'head_sha': SHA}})
                for name, rows in (('jobs', jobs), ('arts', arts)):
                    (d / name).write_text(''.join(json.dumps(r) + '\n' for r in rows))
                return C.judge(d / 'jobs', d / 'arts', d / 'zips', RUN, '1', SHA, 'success', self.expect)
            finally:
                shutil.rmtree(d)
        self.assertEqual(state([good, good, refused])[0], 'PASS')
        self.assertEqual(state([good, refused])[0], 'COVERAGE')
        self.assertEqual(state([good, good], others=1)[0], 'COVERAGE')
        for name, text in (('trial_check.txt', 'TRIAL_CHECK_FAIL\n'), ('gate/gate_close.txt', 'no\n'), ('outputs_sha256.txt', good['outputs_sha256.txt'].replace('b', 'c', 3)),
                           ('outputs_sha256.txt', '')):
            self.assertEqual(state([good, good, {**good, name: text}])[0], 'FAIL', name)
        self.assertEqual(state([good, good], {2: 'failure'})[0], 'FAIL')
        self.assertEqual(state([good, {**good, 'refused.txt': refused['refused.txt']}])[0], 'FAIL')
        other = good['outputs_sha256.txt'].replace(f'{"b" * 64}  {busy}', f'{"c" * 64}  {busy}')
        self.assertNotEqual(other, good['outputs_sha256.txt'])
        self.assertEqual(state([good, {**good, 'outputs_sha256.txt': other}])[0], 'PASS')


if __name__ == '__main__':
    unittest.main()
