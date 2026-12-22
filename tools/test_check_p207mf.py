"""Tests of tools/check_p207mf.py and tools/check_p207mf_static.py: each breaks one place in a copy of the files and names the rule that must notice.

usage: python3 -I -B tools/test_check_p207mf.py
"""
import contextlib, io, os, pathlib, re, shutil, subprocess, sys, tempfile, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_p207mf as W  # noqa: E402
import check_p207mf_static as S  # noqa: E402
import gen_p207mf as K  # noqa: E402

FLOW = '.github/workflows/%s.yml'
M, F, T, X = (FLOW % n for n in W.FLOWS)
ALL = (M, F, T, X)
SELF = FLOW % 'gate-selftest'
STARTED = "if: ${{ !cancelled() && (steps.g02.outcome == 'success' || steps.g02.outcome == 'failure') }}"
# (rule, files, old text, new text); the old text must stand there
FLOWS = [
    ('start', ALL, 'on:', 'on:\n  push:'),
    ('start', (M,), 'contents: read', 'contents: write'),
    ('env', (F,), 'P207_RUN: "f"', 'P207_RUN: "m"'),
    ('env', (X,), "'20261223'", "'20261224'"),
    ('env', (F,), 'P207_SEED: "to be pinned"', 'P207_SEED: "20261223"'),
    ('draws', (M,), '14, 15]', '14]'),
    ('draws', ALL, 'timeout-minutes: 240', 'timeout-minutes: 360'),
    ('steps, attempt', ALL, 'test "$GITHUB_RUN_ATTEMPT" = 1', 'true'),
    ('steps, cpu', ALL, 'gate/cpu_guard.sh', 'true gate/cpu_guard.sh'),
    ('steps, kit', (M,), '          test "$(sha256sum < results/p207m/provenance/inputs_sha256.txt)" = "$P207_KIT  -"\n', ''),
    ('steps, kit', ALL, ' tools/fold_p207mf.py .github', ' .github'),
    ('steps, kit', (X,), "grep -Evx '[mft][0-9]{4}|'", "grep -Evx '.*'"),
    ('steps, kit', ALL, ' && find . -type f', ' && find . -name "p207d_*"'),
    ('steps, kit', (T,), 'python3 -I -B tools/gen_p207mf_trial.py cases', 'python3 -I -B tools/gen_p207mf.py t trial tools/draws_p207t.json cases'),
    ('steps, kit', (T,), ' tools/trial_check_p207mf.py tools/TRIAL_EXPECT_P207MF.json | tee', ' tools/trial_check_p207mf.py | tee'),
    ('steps, kit', (F,), '.github/workflows/ref-p207f.yml', '.github/workflows/ref-p207m.yml'),
    ('folders', (F,), 'results/p207f/provenance/groups.tsv', 'results/p207m/provenance/groups.tsv'),
    ('folders', (T,), 'cases/p207mf-trial', 'cases/p207mf'),
    ('groups, g02', (M,), "'cases/p207m', 'results/p207m/outputs', 'results/p207m/provenance', 2)", "'cases/p207m', 'results/p207m/output', 'results/p207m/provenance', 2)"),
    ('lists', ALL, '/provenance/groups.tsv', '/provenance/groups.tsv drivers_sha256.txt'),
    ('steps, counts', ALL, 'exit 1; }; done', 'true; }; done'),
    ('steps, records', (T,), 'trial_check_p207mf.py results/p207mf-trial | tee', 'trial_check_p207mf.py results/p207mf-trial || true | tee'),
    ('order', (T,), '      - name: Every record is as', '      - name: No record is as'),
    ('steps, upload', ALL, "always() && steps.cpu.outputs.approved != ''", "success() && steps.cpu.outputs.approved != ''"),
    ('steps, hash', ALL, "if: ${{ always() && steps.cpu.outputs.approved == 'true' }}\n        run: |\n          set -euo pipefail\n          for f in", "run: |\n          set -euo pipefail\n          for f in"),
    ('groups, f02', ALL, STARTED, 'if: ${{ always() }}'),
    ('groups, f02', ALL, STARTED, "if: ${{ !cancelled() && steps.setup.outcome == 'success' }}"),
    ('groups, f02', ALL, '/outputs 2 ', '/outputs 1 '),
    ('groups, g03', ALL, "steps.t03.outputs.go == 'yes'", "steps.t02.outputs.go == 'yes'"),
    ('groups, g03', ALL, "/provenance', 3)", "/provenance', 2)"),
    ('groups, t04', ALL, '[ 4 -le "$P207_MADE" ] && [ "$spent" -lt 12000 ]', '[ 4 -le "$P207_MADE" ]'),
    ('groups, g01', ALL, "outputs.go == 'yes' }}\n        timeout-minutes: 20", "outputs.go == 'yes' }}\n        timeout-minutes: 60"),
    ('order', ALL, '      - name: Every block has its counts\n', '      - run: matlab -batch x\n      - name: Every block has its counts\n'),
    ('script', ALL, 'wc -l results', 'echo ${{ github.actor }}; wc -l results'),
    ('same', (F,), 'wc -l results', 'wc -c results'),
    ('kit', (SELF,), 'm kitcheck', 'm 20261223'),
    ('kit', (SELF,), '          grep -Fqx "kit $KIT" "$RUNNER_TEMP/p207mf-kit.txt"\n', ''),
    ('verdict', (T,), '    needs: battery\n    if: ${{ always() }}\n', '    needs: battery\n'),
    ('verdict', (T,), '"$RUNNER_TEMP/verdict" "$BATTERY_RESULT"', '"$RUNNER_TEMP/verdict" success'),
    ('verdict', (M,), '          path: results/p207m\n', '          path: results/p207m\n  more:\n    runs-on: ubuntu-24.04\n'),
    ('words', (M,), '# Every group', '# As predicted. Every group'),
]
D, G, N = 'drivers/ref_p207d.m', 'drivers/ref_p207mf.m', 'tools/gen_p207mf.py'
FILES = [
    ('driver', D, 'function', 'function '),
    ('group', G, "        bad{end + 1} = b; %#ok<AGROW>\n", ''),
    ('group', G, 't0 = tic;', 't0 = tic; if k,'),
    ('group', G, 'b = all{k};', 'b = all{k}; system(b);'),
    ('group', G, "if ~isempty(bad), error('ref_p207mf:failed'", "if ~isempty(bad), fprintf('ref_p207mf:failed'"),
    ('numbers', N, 'return 0.05 + 0.95 * r.random()', 'return r.gauss(0, 1)'),
    ('numbers', N, 'return float("1e%d" % e)', 'return 10.0 ** (0.5 * e)'),
    ('numbers', N, 'return 0.05 + 0.95 * r.random()', 'return math.sqrt(r.random())'),
    ('public', N, '# ---- pieces ----', '# predicted'),
]
KIT = [
    ('b01/p207d_inv1.json', '"n":', '"n":1'),
    ('b01/p207d_inv1.json', ',"', ',"g'),
    ('b01/p207d_inv1.json', ']}]}', ']},]}'),
    ('b02/p207d_inv1.json', '"name":"t', '"name":"/t'),
    ('blocks.txt', 'b02\n', ''),
    ('keep.txt', 'b0', 'b1'),
]


class Broken(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp(dir=os.environ.get('P207MF_SCRATCH')))
        self.addCleanup(shutil.rmtree, self.d)

    def copy(self, names):
        for n in names:
            (self.d / n).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(HERE.parent / n, self.d / n)

    def change(self, name, old, new):
        """changes the first place; returns what puts the file back"""
        p = self.d / name
        text = p.read_text()
        self.assertIn(old, text, name)
        p.write_text(text.replace(old, new, 1))
        return lambda: p.write_text(text)

    def test_workflows(self):
        self.copy(ALL + (SELF,))
        self.assertEqual(W.check(self.d)[0], [])
        for rule, names, old, new in FLOWS:
            with self.subTest(rule=rule, old=old):
                back = [self.change(n, old, new) for n in names]
                self.assertIn(rule, {r for _, r, _ in W.check(self.d)[0]})
                for f in back:
                    f()
        self.assertEqual(W.check(self.d)[0], [])

    def test_files(self):
        self.copy([D] + S.PUBLIC)
        self.assertEqual(S.check(self.d), [])
        for rule, name, old, new in FILES:
            with self.subTest(rule=rule, old=old):
                back = self.change(name, old, new)
                self.assertIn(rule, {r for r, _ in S.check(self.d)})
                back()

    def test_trial_kit(self):
        """the trial's own generator makes table t with the seed that the check knows, and the kit has the digest in the trial's workflow"""
        def made(*args):
            p = subprocess.run([sys.executable, '-I', '-B'] + [str(a) for a in args], capture_output=True, text=True, check=True)
            return p.stdout
        text = made(HERE / 'gen_p207mf_trial.py', self.d / 'a')
        self.assertEqual(text, made(HERE / 'gen_p207mf.py', 't', W.TRIAL_SEED, HERE / 'draws_p207t.json', self.d / 'b'))
        (pin,) = re.findall(r'P207_KIT: "([0-9a-f]{64})"', (HERE.parent / T).read_text())
        self.assertIn('kit %s\n' % pin, text)

    def test_kit(self):
        self.copy([D] + S.PUBLIC)
        K.write('t', 'trial', {}, str(self.d / 'kit'))

        def rules():
            with contextlib.redirect_stdout(io.StringIO()):
                return [r for r, _ in S.check(self.d, self.d / 'kit')]
        self.assertEqual(rules(), [])
        for name, old, new in KIT:
            with self.subTest(name=name, old=old):
                back = self.change('kit/' + name, old, new)
                self.assertIn('kit', rules())
                back()
        (self.d / 'kit' / 'more.txt').write_text('')
        self.assertEqual(rules(), ['kit'])


if __name__ == '__main__':
    unittest.main()
