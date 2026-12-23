"""Tests of tools/check_p207n.py: each breaks one place in a copy of the files and names the file and the rule that must notice.

usage: python3 -I -B tools/test_check_p207n.py
"""
import os, pathlib, re, shutil, subprocess, sys, tempfile, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_p207mf as W  # noqa: E402
import check_p207n as N  # noqa: E402

ROOT = HERE.parent
FLOW, FROM, GEN = '.github/workflows/' + N.FLOW, '.github/workflows/' + N.FROM, 'tools/gen_p207n.py'
APPROVED = "        if: ${{ steps.cpu.outputs.approved == 'true' }}\n"
PIN = '          test "$(sha256sum < results/p207n/provenance/inputs_sha256.txt)" = "$P207_KIT  -"\n'
# (rule, file, old text, new text); the old text must stand there
BREAKS = [
    ('same', FLOW, 'on: workflow_dispatch', 'on:\n  workflow_dispatch:\n  push:'),
    ('same', FLOW, 'contents: read', 'contents: write'),
    ('same', FLOW, 'MKL_CBWR: COMPATIBLE', 'MKL_CBWR: AUTO'),
    ('same', FLOW, 'P207_FOLD: "all"', 'P207_FOLD: ""'),
    ('same', FLOW, 'P207_MOST: "4"', 'P207_MOST: "5"'),
    ('same', FLOW, 'draw: [1, 2, 3, 4, 5, 6, 7, 8]', 'draw: [1, 2, 3, 4]'),
    ('same', FLOW, 'timeout-minutes: 240', 'timeout-minutes: 360'),
    ('same', FLOW, 'test "$GITHUB_RUN_ATTEMPT" = 1', 'true'),
    ('same', FLOW, 'gate/cpu_guard.sh', 'true gate/cpu_guard.sh'),
    ('same', FLOW, '          python3 -I -B tools/check_p207n.py .\n', ''),
    ('same', FLOW, '          python3 -I -B tools/check_p207mf.py .\n', ''),
    ('same', FLOW, PIN, ''),
    ('same', FLOW, 'tools/gen_p207n.py "$P207_SEED"', 'tools/gen_p207n.py other'),
    ('same', FLOW, '          python3 -I -B tools/check_p207mf_static.py . cases/p207n\n', ''),
    ('same', FLOW, 'sha256sum tools/gen_p207n.py tools/gen_p207mf.py', 'sha256sum tools/gen_p207n.py'),
    ('same', FLOW, '.github/workflows/ref-p207n.yml |', '.github/workflows/words-p207mf.yml |'),
    ('same', FLOW, '        uses: ./gate/open\n', '        uses: ./gate/close\n'),
    ('same', FLOW, "'results/p207n/provenance', 3)", "'results/p207n/provenance', 2)"),
    ('same', FLOW, "graph_release_check(); ", ""),
    ('same', FLOW, 'timeout-minutes: 20\n        uses', 'timeout-minutes: 90\n        uses'),
    ('same', FLOW, 'uses: ./gate/close', 'uses: ./gate/close\n        continue-on-error: true'),
    ('same', FLOW, 'name: ref-p207n-${{ matrix.os }}', 'name: words-p207mf-${{ matrix.os }}'),
    ('same', FLOW, '          path: results/p207n\n', '          path: results/p207n\n  more:\n    runs-on: ubuntu-24.04\n'),
    ('env', FLOW, re.compile('P207_SEED: "[^"]*"'), 'P207_SEED: "a/b"'),
    ('env', FLOW, re.compile('P207_SEED: "[^"]*"'), 'P207_SEED: "to be pinned"'),
    ('env', FLOW, re.compile('P207_KIT: "[^"]*"'), 'P207_KIT: "%s"' % ('0' * 64)),
    ('env', FLOW, re.compile('P207_KIT: "[^"]*"'), 'P207_KIT: "none"'),
    ('env', FLOW, re.compile('  P207_KIT: "[^"]*"\n'), ''),
    ('source', FROM, 'P207_NAMES: "${{ inputs.names }}"', 'P207_NAMES: "x"'),
    ('source', FROM, 'options: [m, f, t]', 'options: [m, f, t, n]'),
    ('source', FROM, APPROVED + '        run: python3 -I -B tools/check_p207mf.py .\n', '        run: python3 -I -B tools/check_p207mf.py .\n'),
    ('numbers', GEN, '0.1 + 0.9 * r.random()', 'r.uniform(0.1, 1.0)'),
    ('numbers', GEN, '0.1 + 0.9 * r.random()', '0.1 + 0.9 * r.random() ** 0.5'),
    ('numbers', GEN, 'import os, random, sys', 'import os, random, sys, time'),
    ('public', GEN, '# ---- the table', '# expected\n# ---- the table'),
    ('public', FLOW, '# At most 4', '# /home/runner\n# At most 4'),
]


class Checks(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = pathlib.Path(t.name)
        for f in {FROM, *(x for x in N.PUBLIC)}:
            (self.root / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / f, self.root / f)

    def test_whole(self):
        self.assertEqual(N.check(self.root)[0], [])

    def test_breaks(self):
        for rule, f, old, new in BREAKS:
            with self.subTest(rule=rule, old=str(old)[:60]):
                p = self.root / f
                text = p.read_text()
                now = old.sub(lambda m: new, text) if isinstance(old, re.Pattern) else text.replace(old, new)
                self.assertNotEqual(now, text)
                p.write_text(now)
                self.assertIn((pathlib.PurePath(f).name if '.github' in f and rule != 'public' else f, rule), {x[:2] for x in N.check(self.root)[0]})
                p.write_text(text)

    def test_every_line_counts(self):
        """a line that is left out or comes twice is noticed, wherever it stands"""
        text = (ROOT / FLOW).read_text()
        words, head = (ROOT / FROM).read_text(), text[:len(text) - len(N.body(text))]
        lines = N.body(text).splitlines(True)
        for k in range(len(lines)):
            for part in ([], [lines[k]] * 2):
                found = []
                N.check_flow(words, head + ''.join(lines[:k] + part + lines[k + 1:]) if k else head + 'on: x\n' + ''.join(lines[1:]), lambda *w: found.append(w))
                self.assertTrue(found, lines[k])

    def test_seed_of_another_run(self):
        """a new seed in words-p207mf.yml changes nothing here"""
        p = self.root / FROM
        p.write_text(p.read_text().replace("'to be pinned'", "'abc'"))
        self.assertEqual(N.check(self.root)[0], [])

    def test_not_pinned(self):
        run = lambda kit: subprocess.run([sys.executable, '-I', '-B', str(HERE / 'check_p207n.py'), str(self.root)], env={**os.environ, 'P207_KIT': kit},
                                         capture_output=True, text=True)
        self.assertEqual(run('ab' * 32).returncode, 0)
        r = run(W.NOT_YET)
        self.assertEqual((r.returncode, 'this run: env' in r.stdout), (1, True))


if __name__ == '__main__':
    unittest.main()
