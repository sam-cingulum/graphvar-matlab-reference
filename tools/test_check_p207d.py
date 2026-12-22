#!/usr/bin/env python3
"""Self-test of tools/check_p207d.py and of the hash step in the two workflows of the P2-07d battery. No MATLAB. Every changed copy must be refused by the
rule that it breaks and by no other. Python 3 stdlib; PyYAML only where it is installed. Temporary folders go to P207D_TEST_DIR if it is set."""
import hashlib
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_p207d as C  # noqa: E402

FLOWS = HERE.parent / '.github' / 'workflows'
TEXT = {n: (FLOWS / n).read_text(encoding='utf-8') for n in (C.REAL, C.TRIAL)}
NAMES = {C.REAL: {'@R@': 'results/p207d', '@C@': 'cases/p207d', '@G@': 'tools/gen_p207d.py', '@L@': 'Battery'},
         C.TRIAL: {'@R@': 'results/p207d-trial', '@C@': 'cases/p207d-trial', '@G@': 'tools/gen_p207d_trial.py', '@L@': 'Trial'}}
BOTH = (C.REAL, C.TRIAL)


def folder():
    return tempfile.TemporaryDirectory(dir=os.environ.get('P207D_TEST_DIR'))


def own(name, text):
    for k, v in NAMES[name].items():
        text = text.replace(k, v)
    return text


def step(name, kind):
    return next('      - ' + s for s in C.split(TEXT[name])[2] if C.kind(s) == kind)


def swap(*pairs, at=None):
    """a change of one workflow: each old text once by the new one; at: only in the step of this kind"""
    def change(name, text):
        whole = text
        if at:
            text = step(name, at)
        for old, new in pairs:
            old, new = own(name, old), own(name, new)
            if text.count(old) != 1:
                raise AssertionError(f'{name}: {text.count(old)} times: {old}')
            text = text.replace(old, new)
        return whole.replace(step(name, at), text) if at else text
    return change


def move(kind, behind):
    def change(name, text):
        a, b = step(name, kind), step(name, behind)
        return text.replace(a, '').replace(b, b + a)
    return change


def add(kind, more):
    return lambda name, text: text.replace(step(name, kind), step(name, kind) + more)


def drop(kind):
    return lambda name, text: text.replace(step(name, kind), '')


# rule, the workflows that are changed, the change
RED = [
    ('start', BOTH, swap(('on: workflow_dispatch', 'on: push'))),
    ('start', BOTH, swap(('MKL_CBWR: COMPATIBLE', 'MKL_CBWR: AUTO'))),
    ('draws', BOTH, swap(('fail-fast: false', 'fail-fast: true'))),
    ('draws', (C.REAL,), swap((', 14, 15]', ', 14]'))),
    ('draws', (C.TRIAL,), swap((', 5, 6]', ', 5, 6, 7]'))),
    ('attempt', BOTH, swap(('run: test "$GITHUB_RUN_ATTEMPT" = 1', 'run: true'))),
    ('attempt', BOTH, swap(('        run: test "$G', '        continue-on-error: true\n        run: test "$G'))),
    ('order', BOTH, drop('mfpt2')),
    ('order', BOTH, move('kit', 'open')),
    ('order', BOTH, move('inv1', 'inv2')),
    ('order', BOTH, move('hash', 'upload')),
    ('order', BOTH, add('mfpt4', '      - name: More\n        uses: matlab-actions/run-command@x\n')),
    ('cpu', BOTH, swap(('elif [ "$rc" = 86 ]', 'elif [ "$rc" = 87 ]'), at='cpu')),
    ('cpu', BOTH, swap(('          rc=0\n', '          date > @R@/provenance/cpu.txt\n          rc=0\n'), at='cpu')),
    ('cpu', BOTH, swap((' | tee @R@/provenance/refused.txt', ''), at='cpu')),
    ('kit', (C.TRIAL,), lambda name, text: text.replace(C.KIT.findall(text)[0], C.KIT.findall(TEXT[C.REAL])[0])),
    ('kit', (C.REAL,), lambda name, text: text.replace(C.KIT.findall(text)[0], '0' * 64)),
    ('kit', BOTH, swap((' = "$KIT  -"\n', ' = "$KIT  -" || true\n'), at='kit')),
    ('kit', BOTH, swap(('check_p207d_static.py . @C@\n', 'check_p207d_static.py .\n'), at='kit')),
    ('kit', BOTH, swap(('run: python3 -I -B tools/check_p207d.py', 'run: true'), at='flows')),
    ('kit', (C.REAL,), swap(('sha256sum @G@ |', 'sha256sum @G@ gate/pins.py |'), at='kit')),
    ('fetch', BOTH, swap(('persist-credentials: false', 'persist-credentials: true'), at='checkout')),
    ('fetch', BOTH, swap(('"$RUNNER_TEMP/bct"', '"$RUNNER_TEMP/bct2"'), at='bct')),
    ('lists', BOTH, swap((' p207d_mfpt4.json) |', ' p207d_mfpt4.json ../../LICENSE) |'), at='kit')),
    ('lists', BOTH, swap((' .github/workflows/ref-p207d.yml |', ' |'), at='kit')),
    ('lists', BOTH, swap(('          test "$(', '          sha256sum gate/pins.py | tee -a @R@/provenance/drivers_sha256.txt\n          test "$('), at='kit')),
    ('gate', BOTH, swap(('@R@/provenance/cpu.txt', '@R@/cpu.txt'), at='open')),
    ('gate', BOTH, swap(('@R@/provenance/gate', '@R@/gate'), at='close')),
    ('gate', BOTH, swap(('!cancelled() && ', ''), at='close')),
    ('gate', BOTH, swap(('gate_open.txt gate_close.txt', 'gate_open.txt'), at='hash')),
    ('probe', BOTH, swap((" && steps.symcheck.outcome == 'success'", ''), at='mex')),
    ('probe', BOTH, swap(("'-R2018a',", ''), at='mex')),
    ('probe', BOTH, swap(('!cancelled() && ', ''), at='symcheck')),
    ('parts', BOTH, swap(("steps.setup.outcome == 'success'", "steps.mex.outcome == 'success'"), at='inv1')),
    ('parts', BOTH, swap(('maxNumCompThreads(1)', 'maxNumCompThreads(2)'), at='mfpt3')),
    ('parts', BOTH, swap(("'mfpt4')", "'mfpt3')"), at='mfpt4')),
    ('parts', BOTH, swap(("'@R@/provenance'", "'@R@/outputs'"), at='inv2')),
    ('parts', BOTH, swap((' || [ $? -eq 1 ]', ' || true'), at='reap')),
    ('limits', BOTH, swap((f'timeout-minutes: {C.JOB_MINUTES}\n', 'timeout-minutes: 150\n'))),
    ('limits', BOTH, swap(('        run: tools', '        timeout-minutes: 5\n        run: tools'), at='gv')),
    ('hashes', BOTH, swap(("'%P\\n'", "'%p\\n'"), at='hash')),
    ('hashes', BOTH, swap(('find . -type f', "find . -type f -name '*.jsonl'"), at='hash')),
    ('hashes', BOTH, swap(('always() && ', ''), at='hash')),
    ('hashes', BOTH, swap(('          cat @R@', '          date >> @R@/provenance/outputs_sha256.txt\n          cat @R@'), at='hash')),
    ('upload', BOTH, swap(("always() && steps.cpu.outputs.approved != ''", "steps.cpu.outputs.approved != ''"), at='upload')),
    ('upload', BOTH, swap(('-draw${{', '-${{'), at='upload')),
    ('upload', BOTH, swap(('path: @R@\n', 'path: @R@/outputs\n'), at='upload')),
    ('trial', (C.TRIAL,), swap(('            @R@/provenance/refused.txt\n', ''), at='record')),
    ('trial', (C.TRIAL,), swap(('--group a', '--group b'), at='check')),
    ('trial', (C.TRIAL,), swap(('\n  verdict:\n', '\n  second:\n'))),
    ('trial', (C.TRIAL,), drop('check')),
    ('words', BOTH, lambda name, text: text.replace('\n# ', '\n# (a wrong word) ', 1)),
    ('names', (C.TRIAL,), swap(('Draw record (', 'Draw record (as cases/p207d, '), at='record')),
    ('names', BOTH, swap(('Upload (', 'Upload (as in no-trial, '), at='upload')),
    ('same', (C.REAL,), swap(('Upload (', 'Upload (whole, '), at='upload')),
    ('same', (C.TRIAL,), swap(('          cat @R@/provenance/timing.tsv || true\n', ''), at='hash')),
]
RED += [('limits', BOTH, swap((f'timeout-minutes: {m}\n', f'timeout-minutes: {m + 1}\n'), at=k)) for k, m in C.LIMITS.items()]
RED += [('parts', BOTH, swap(('!cancelled() && ', ''), at=p)) for p in C.PARTS]
RED += [('parts', BOTH, swap(('        uses:', '        continue-on-error: true\n        uses:'), at=p)) for p in C.PARTS]
RED += [('trial', (C.TRIAL,), swap((' ' + x + ' ', ' '), at='kit')) for x in C.HASHED_TOO.split()]


def refused_by(names=(), change=None):
    with folder() as tmp:
        flows = pathlib.Path(tmp) / '.github' / 'workflows'
        flows.mkdir(parents=True)
        for n, text in TEXT.items():
            new = change(n, text) if n in names else text
            if (new != text) != (n in names):
                raise AssertionError('the change changed nothing')
            (flows / n).write_text(new, encoding='utf-8')
        return C.check(tmp)


class Workflows(unittest.TestCase):
    def test_the_two_workflows_pass(self):
        self.assertEqual(refused_by(), [])

    def test_every_red_copy_is_refused_by_its_own_rule_only(self):
        for k, (rule, names, change) in enumerate(RED):
            with self.subTest(f'{k}: {rule}'):
                found = refused_by(names, change)
                self.assertEqual({r for _, r, _ in found}, {rule}, found)

    def test_every_rule_has_a_red_copy(self):
        rules = re.findall(r'(?m)^([a-z]+) {2,}\S', C.__doc__)
        self.assertEqual(set(rules), {r for r, _, _ in RED})
        self.assertEqual(set(rules), set(re.findall(r"bad\('(\w+)'", (HERE / 'check_p207d.py').read_text(encoding='utf-8'))))

    def test_the_job_limit_is_the_static_checks(self):
        self.assertGreater(C.JOB_MINUTES, sum(C.LIMITS.values()))
        self.assertNotRegex((HERE / 'check_p207d.py').read_text(encoding='utf-8'), r'JOB_MINUTES = \d')

    def test_a_yaml_parser_reads_the_same_steps(self):
        try:
            import yaml
        except ImportError:
            self.skipTest('PyYAML not installed')
        for name, text in TEXT.items():
            steps = yaml.safe_load(text)['jobs']['battery']['steps']
            self.assertEqual([s.get('name', 'uses: ' + s.get('uses', '')) for s in steps], [C.title(s) for s in C.split(text)[2]])
            self.assertEqual([re.search(r"'(\w+)'\)$", s['with']['command'])[1] for s in steps if 'ref_p207d(' in s.get('with', {}).get('command', '')], list(C.PARTS))


class Kits(unittest.TestCase):
    def pinned(self, name, generator):
        with folder() as tmp:
            done = subprocess.run([sys.executable, '-I', '-B', str(HERE / generator), tmp], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            lines = ''.join(f'{hashlib.sha256((pathlib.Path(tmp) / f).read_bytes()).hexdigest()}  {f}\n' for f in C.INPUTS.split())
            self.assertEqual(C.KIT.findall(TEXT[name]), [hashlib.sha256(lines.encode()).hexdigest()])

    def test_the_real_pin_is_the_generated_kit(self):
        self.pinned(C.REAL, 'gen_p207d.py')

    def test_the_trial_pin_is_the_generated_kit(self):
        self.pinned(C.TRIAL, 'gen_p207d_trial.py')


class HashStep(unittest.TestCase):
    """the text of the hash step, run the way the runner does it, on made-up results"""
    KINDS = {'all': {'outputs/p207d_inv1.jsonl': b'x', 'outputs/blobs/b__Z.bin': b'2', 'outputs/blobs/a__Z.bin': b'1', 'provenance/gate/gate_open.txt': b'o',
                     'provenance/gate/gate_close.txt': b'c', 'provenance/timing.tsv': b't', 'provenance/started.tsv': b's'},
             'the gate never closed': {'outputs/p207d_inv1.jsonl': b'x', 'provenance/gate/gate_open.txt': b'o'},
             'the gate never opened': {'provenance/cpu.txt': b'p'}}

    def test_every_kind_of_results(self):
        for name in TEXT:
            script = re.sub('(?m)^          ', '', step(name, 'hash').split('        run: |\n', 1)[1])
            for what, files in self.KINDS.items():
                with self.subTest(f'{name}: {what}'), folder() as tmp:
                    draw = pathlib.Path(tmp) / own(name, '@R@')
                    (draw / 'provenance').mkdir(parents=True)
                    for n, data in files.items():
                        (draw / n).parent.mkdir(parents=True, exist_ok=True)
                        (draw / n).write_bytes(data)
                    done = subprocess.run(['bash', '-e', '-c', script], cwd=tmp, capture_output=True, text=True, env={'PATH': '/usr/bin:/bin'})
                    self.assertEqual(done.returncode, 0, done.stderr)
                    listed = sorted(n[8:] for n in files if n.startswith('outputs/'))
                    self.assertEqual((draw / 'provenance/outputs_sha256.txt').read_text(),
                                     ''.join(f'{hashlib.sha256(files["outputs/" + n]).hexdigest()}  {n}\n' for n in listed))
                    for v in ('gate_open.txt', 'gate_close.txt'):
                        kept = (draw / 'provenance' / v).read_bytes() if (draw / 'provenance' / v).exists() else None
                        self.assertEqual(kept, files.get('provenance/gate/' + v))


if __name__ == '__main__':
    unittest.main()
