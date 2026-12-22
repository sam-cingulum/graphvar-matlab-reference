#!/usr/bin/env python3
"""Self-test of tools/check_p213.py and of the hash steps in the two workflows of the P2-13 battery. No MATLAB. Every changed copy must fail with the
message that names its fault. Python 3 stdlib; PyYAML only where it is installed."""
import hashlib
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_p213 as C  # noqa: E402
import trial_check as V  # noqa: E402

FLOWS = HERE.parent / '.github' / 'workflows'
TEXT = {n: (FLOWS / n).read_text(encoding='utf-8') for n in (C.REAL, C.TRIAL)}
FOLDERS = [(C.REAL, 'p213-a', 'a'), (C.REAL, 'p213-b', 'b'), (C.TRIAL, 'p213-a-trial', 'a'), (C.TRIAL, 'p213-b-trial', 'b')]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def steps_of(text):
    return C.parts(text)[2]


class Workflows(unittest.TestCase):
    def problems(self, name=None, change=None):
        """the check's findings on a copy in which one workflow is changed"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp) / '.github' / 'workflows'
            folder.mkdir(parents=True)
            for n, text in TEXT.items():
                new = change(text) if n == name else text
                self.assertEqual(new != text, n == name, 'the change changed nothing')
                (folder / n).write_text(new, encoding='utf-8')
            return C.check(tmp)

    def red(self, name, change, *words):
        found = '\n'.join(self.problems(name, change))
        for w in words:
            self.assertIn(w, found)

    def test_the_two_workflows_pass(self):
        self.assertEqual(self.problems(), [])

    def test_one_step_changed_in_one_of_the_two(self):
        for name in TEXT:
            for old, new in (('sha256sum < cases', 'sha256sum -b < cases'), ("'p213copy')", "'p213copy2')"), ('maxNumCompThreads(1)', 'maxNumCompThreads(2)'),
                             ('xargs -r sha256sum', 'xargs sha256sum'), ('persist-credentials: false', 'persist-credentials: true')):
                with self.subTest(f'{name}: {old}'):
                    self.red(name, lambda t: t.replace(old, new, 1), 'the step differs')

    def test_environment_and_job_head(self):
        self.red(C.TRIAL, lambda t: t.replace('MKL_CBWR: COMPATIBLE', 'MKL_CBWR: AUTO'), 'environment differ')
        self.red(C.TRIAL, lambda t: t.replace('fail-fast: false', 'fail-fast: true'), 'the heads of the battery job differ')
        self.red(C.REAL, lambda t: t.replace('timeout-minutes: 150', 'timeout-minutes: 149'), 'the limit of a job is not 150', 'heads of the battery job')
        self.red(C.REAL, lambda t: t.replace(', 14, 15]', ', 14]'), 'not 30 draws')
        self.red(C.TRIAL, lambda t: t.replace('5, 6]', '5, 6, 7]'), 'not 12 draws')

    def test_the_job_limit_is_above_the_sum_of_the_step_limits(self):
        words = 'the limit of a job is not above the sum of its step limits'
        for name, text in TEXT.items():
            total = sum(int(m) for s in steps_of(text) for m in re.findall(r'timeout-minutes: (\d+)', s))
            self.assertGreaterEqual(total, sum(g[1] for g in C.GROUPS))
            with self.subTest(name):
                for limit in (90, total):
                    self.red(name, lambda t: t.replace('\n    timeout-minutes: 150\n', f'\n    timeout-minutes: {limit}\n'), f'{words}, {total} minutes')
                just = self.problems(name, lambda t: t.replace('\n    timeout-minutes: 150\n', f'\n    timeout-minutes: {total + 1}\n'))
                self.assertNotIn(words, '\n'.join(just))
                self.red(name, lambda t: t.replace('\n    timeout-minutes: 150\n', '\n'), words)
                kit = next('      - ' + s for s in steps_of(text) if C.KIT.search(s))
                self.red(name, lambda t: t.replace(kit, kit.replace('timeout-minutes: 10\n', 'timeout-minutes: 40\n')), words)

    def test_a_step_missing_doubled_or_moved(self):
        for name in TEXT:
            steps = steps_of(TEXT[name])
            by = {C.kind(s): '      - ' + s for s in steps if C.kind(s)}
            with self.subTest(name):
                self.red(name, lambda t: t.replace(by['ms'], ''), 'the order is')
                self.red(name, lambda t: t.replace(by['big'], by['big'] * 2), 'the order is')
                self.red(name, lambda t: t.replace(by['gh'] + by['sp'], by['sp'] + by['gh']), 'the order is')
                self.red(name, lambda t: t.replace(by['bad'], '').replace(by['upload a'], by['upload a'] + by['bad']), 'the order is')
                self.red(name, lambda t: t.replace(by['side'], '').replace(by['close'], by['side'] + by['close']), 'the order is')

    def test_limits_conditions_and_steps_that_may_fail(self):
        for name in TEXT:
            for s in steps_of(TEXT[name]):
                group = next((g for g in C.GROUPS if g[0] == C.kind(s)), None)
                if not group:
                    continue
                with self.subTest(f'{name}, {group[0]}'):
                    limit = f'timeout-minutes: {group[1]}\n'
                    self.red(name, lambda t: t.replace(s, s.replace(limit, 'timeout-minutes: 59\n')), f'part {group[0]}: its limit is not')
                    self.red(name, lambda t: t.replace(s, s.replace('!cancelled() && ', '')), f'part {group[0]}: it does not run')
                    if group[3]:
                        self.red(name, lambda t: t.replace(s, s.replace('        continue-on-error: true\n', '')), 'it must be a step that may fail')
                    else:
                        self.red(name, lambda t: t.replace(s, s.replace('        timeout', '        continue-on-error: true\n        timeout')),
                                 'it must not be a step that may fail')
                    other = {'a': 'b', 'b': 'a'}[group[2]]
                    self.red(name, lambda t: t.replace(s, s.replace(f'results/p213-{group[2]}', f'results/p213-{other}')), 'its driver call has other')

    def test_no_name_of_the_other_kit(self):
        self.red(C.TRIAL, lambda t: t.replace("tee results/p213-a-trial/hash_only", "tee results/p213-a/hash_only"), 'a name of the other workflow')
        self.red(C.TRIAL, lambda t: t.replace("'cases/p213-trial'", "'cases/p213'", 1), 'a name of the other workflow')
        self.red(C.TRIAL, lambda t: t.replace('gen_p213_trial.py cases', 'gen_p213.py cases'), 'a name of the other workflow')
        self.red(C.REAL, lambda t: t.replace('gen_p213.py cases', 'gen_p213_trial.py cases'), 'a name of the other workflow')

    def test_pins_attempts_and_own_steps(self):
        pin = {n: C.KIT.findall(t)[0] for n, t in TEXT.items()}
        self.red(C.TRIAL, lambda t: t.replace(pin[C.TRIAL], pin[C.REAL]), 'both pin the same kit')
        self.red(C.REAL, lambda t: t.replace(pin[C.REAL], '0' * 64), 'not pinned')
        self.red(C.REAL, lambda t: t.replace('run: test "$GITHUB_RUN_ATTEMPT" = 1', 'run: true'), 'does not stop a later attempt')
        self.red(C.TRIAL, lambda t: t.replace('      - name: Draw record', '      - name: More\n        run: true\n      - name: Draw record'),
                 'after the steps of the real run the trial has')
        self.red(C.REAL, lambda t: t.replace('on: workflow_dispatch', 'on: push'), 'by something else than a dispatch')
        self.red(C.TRIAL, lambda t: t.replace('\n  verdict:\n', '\n  second:\n'), 'the jobs beside battery')

    def test_the_trial_hashes_its_scripts_and_records_both_folders(self):
        for script in C.HASHED_TOO[1].split():
            fewer = C.HASHED_TOO[1].replace(script + ' ', '')
            self.red(C.TRIAL, lambda t: t.replace(C.HASHED_TOO[1], fewer), 'it does not hash the scripts')
        self.red(C.TRIAL, lambda t: t.replace(f'            {C.LATE_RECORD}\n', ''), 'does not hold the output hashes of the second folder')
        self.red(C.TRIAL, lambda t: t.replace(f' > {C.LATE_RECORD}', ' > /dev/null'), 'does not hold the output hashes of the second folder')
        record = next(s for s in steps_of(TEXT[C.TRIAL]) if C.title(s).startswith('Draw record'))
        self.assertEqual(sorted(re.findall(r'(?m)^            results/p213-a-trial/(\S+)$', record)), sorted([*V.RECORD_MEMBERS, V.P213_LATE]))

    def test_the_trial_pin_is_the_generated_kit(self):
        with tempfile.TemporaryDirectory() as tmp:
            done = subprocess.run([sys.executable, '-I', '-B', str(HERE / 'gen_p213_trial.py'), tmp], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(C.KIT.findall(TEXT[C.TRIAL]), [sha((pathlib.Path(tmp) / 'p213_manifest.txt').read_bytes())])

    def test_a_yaml_parser_reads_the_same_steps(self):
        try:
            import yaml
        except ImportError:
            self.skipTest('PyYAML not installed')
        for name, text in TEXT.items():
            data = yaml.safe_load(text)
            steps = data['jobs']['battery']['steps']
            self.assertEqual(len(steps), len(steps_of(text)))
            for want, got in zip(steps, steps_of(text)):
                self.assertEqual(want.get('name', got.split('\n')[0]), C.title(got))
            self.assertEqual(2 * C.DRAWS[name], len(data['jobs']['battery']['strategy']['matrix']['draw']) * 2)
            ran = [re.search(r"'(\w+)'\)$", s['with']['command'])[1] for s in steps if 'command' in s.get('with', {})]
            self.assertEqual(ran, [g[0] for g in C.GROUPS])


class HashSteps(unittest.TestCase):
    """the text of both hash steps in both workflows, run the way the runner does it, on made-up results folders"""
    SOURCES = {'ext/GenLouvain2.0/genlouvain.m': b'1', 'gui/helper/genlouvain_multislice.m': b'2', 'ext/GenLouvain2.0/privat/group_handler.mexa64': b'3'}

    def run_step(self, flow, folder, side, files, work, after=None):
        step = next(s for s in steps_of(TEXT[flow]) if C.kind(s) == 'hash ' + side)
        script = re.sub('(?m)^          ', '', step.split('        run: |\n', 1)[1])
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            runner = tmp / 'runner'
            src = runner / 'gv' / 'GraphVar_2.03a' / 'src'
            put = {src / n: d for n, d in self.SOURCES.items()}
            put[runner / 'p213copy' / 'p213_group_handler.mexa64'] = b'3'
            first = tmp / 'results' / folder.replace('-b', '-a')
            put[first / 'cpu.txt'] = b'cpu\n'
            put[first / 'graphvar_before.txt'] = ''.join(f'{sha(d)}  {n}\n' for n, d in [*self.SOURCES.items(), ('p213_group_handler.mexa64', b'3')]).encode()
            put.update({tmp / 'results' / folder / n: d for n, d in files.items()})
            put.update({runner / f'p213work-{side}' / n: d for n, d in work.items()})
            for path, data in put.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            for n, d in (after or {}).items():
                (src / n).write_bytes(d)
            (tmp / 'step.sh').write_text(script)
            done = subprocess.run(['bash', '-e', str(tmp / 'step.sh')], cwd=tmp, capture_output=True, text=True,
                                  env={'PATH': '/usr/bin:/bin', 'RUNNER_TEMP': str(runner)})
            out = tmp / 'results' / folder
            return done.returncode, {n: (out / n).read_text() if (out / n).is_file() else None for n in ('outputs_sha256.txt', 'hash_only_sha256.txt', 'cpu.txt')}

    def test_every_kind_of_results_folder(self):
        records = {'p213_gh.jsonl': b'x', 'p213_bad.jsonl': b'y', 'started.tsv': b's'}
        blobs = {'blobs/b__m1.bin': b'2', 'blobs/a__m1.bin': b'1'}
        words = {'c_m0_words.bin': b'4', 'c_m0_rows.bin': b'5'}
        kinds = {'with both': ({**records, 'timing.tsv': b't', **blobs}, words), 'without blobs': (records, words),
                 'without the hash-only list': ({**records, **blobs}, {}), 'without both': (records, {}), 'nothing at all': ({}, {})}
        for flow, folder, side in FOLDERS:
            for what, (files, work) in kinds.items():
                with self.subTest(f'{flow}, {side}, {what}'):
                    code, out = self.run_step(flow, folder, side, files, work)
                    self.assertEqual(code, 0)
                    only = ''.join(f'{sha(work[n])}  ./{n}\n' for n in sorted(work))
                    self.assertEqual(out['hash_only_sha256.txt'], only)
                    listed = {n: d for n, d in files.items() if n.endswith(('.jsonl', '.bin'))}
                    listed['hash_only_sha256.txt'] = only.encode()
                    self.assertEqual(out['outputs_sha256.txt'], ''.join(f'{sha(listed[n])}  ./{n}\n' for n in sorted(listed)))
                    self.assertEqual(out['cpu.txt'], 'cpu\n')

    def test_the_second_folders_hashes_reach_the_draw_record(self):
        step = next(s for s in steps_of(TEXT[C.TRIAL]) if C.title(s).startswith('Trial check'))
        script = re.sub('(?m)^          ', '', step.split('        run: |\n', 1)[1])
        lines = script.splitlines()
        self.assertIn('tools/trial_check.py results/p213-a-trial', lines[-1])
        script = '\n'.join(lines[:-1]) + '\n'                            # all but the check itself
        records = {'p213_bad.jsonl': b'x', 'p213_side.jsonl': b'y', 'blobs/a__m1.bin': b'1'}
        code, out = self.run_step(C.TRIAL, 'p213-b-trial', 'b', records, {'c_m0_words.bin': b'4'})
        self.assertEqual(code, 0)
        for there in (True, False):
            with tempfile.TemporaryDirectory() as tmp:
                for folder in ('p213-a-trial', 'p213-b-trial'):
                    (pathlib.Path(tmp) / 'results' / folder).mkdir(parents=True)
                if there:
                    (pathlib.Path(tmp) / 'results/p213-b-trial/outputs_sha256.txt').write_text(out['outputs_sha256.txt'])
                self.assertEqual(subprocess.run(['bash', '-c', script], cwd=tmp).returncode, 0)
                got = pathlib.Path(tmp) / C.LATE_RECORD
                self.assertEqual(got.is_file(), there)
                if there:
                    self.assertIsNone(V.late_problem(got.read_bytes(), ['p213_bad.jsonl', 'p213_side.jsonl']))
                    self.assertEqual(got.read_text().replace(V.P213_LATE_FOLDER, './'), out['outputs_sha256.txt'])

    def test_a_changed_graphvar_file_fails_the_first_hash_step(self):
        for flow, folder, side in FOLDERS:
            if side == 'a':
                code, out = self.run_step(flow, folder, side, {'p213_gh.jsonl': b'x'}, {}, after={'gui/helper/genlouvain_multislice.m': b'other'})
                self.assertNotEqual(code, 0)
                self.assertTrue(out['outputs_sha256.txt'], 'the hashes are written before the step fails')


if __name__ == '__main__':
    unittest.main()
