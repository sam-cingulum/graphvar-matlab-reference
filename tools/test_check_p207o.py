"""Tests of tools/check_p207o.py: each breaks one place in a copy of the files and names the file and the rule that must notice. The places are those of
tools/test_check_p207n.py under the names of ref-p207o, and a few of its own.

usage: python3 -I -B tools/test_check_p207o.py
"""
import os, pathlib, re, shutil, subprocess, sys, tempfile, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_p207o as O  # noqa: E402
import test_check_p207n as T  # noqa: E402

ROOT = HERE.parent
FLOW, FROM = '.github/workflows/' + O.FLOW, T.FROM
name = lambda x: re.compile(name(x.pattern)) if isinstance(x, re.Pattern) else x.replace('p207n', 'p207o')
# the places whose text is another one here stand in the list below
OTHER = ('tools/check_p207n.py', 'sha256sum tools/gen_p207n.py', '# At most 4')
BREAKS = [tuple(map(name, b)) for b in T.BREAKS if not any(x in str(b[2]) for x in OTHER)] + [
    ('public', FLOW, '# Made-up', '# expected\n# Made-up'),
    ('names', FLOW, '          python3 -I -B tools/check_p207n.py .\n', ''),
    ('names', FLOW, '          python3 -I -B tools/check_p207o.py .\n', ''),
    ('names', FLOW, ' tools/check_p207n.py tools/check_p207o.py | tee', ' tools/check_p207o.py | tee'),
    ('names', FLOW, 'path: results/p207o', 'path: results/p207n'),
    ('names', FLOW, "'cases/p207o', 'results/p207o/outputs'", "'cases/p207n', 'results/p207o/outputs'"),
    ('same', FLOW, 'sha256sum tools/gen_p207o.py tools/gen_p207mf.py', 'sha256sum tools/gen_p207o.py'),
]


class Checks(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = pathlib.Path(t.name)
        for f in {FROM, *O.PUBLIC}:
            (self.root / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / f, self.root / f)

    def test_whole(self):
        self.assertEqual(O.check(self.root)[0], [])

    def test_breaks(self):
        self.assertGreater(len(BREAKS), 35)
        for rule, f, old, new in BREAKS:
            with self.subTest(rule=rule, old=str(old)[:60]):
                p = self.root / f
                text = p.read_text()
                now = old.sub(lambda m: new, text) if isinstance(old, re.Pattern) else text.replace(old, new)
                self.assertNotEqual(now, text)
                p.write_text(now)
                self.assertIn((pathlib.PurePath(f).name if '.github' in f and rule != 'public' else f, rule), {x[:2] for x in O.check(self.root)[0]})
                p.write_text(text)

    def test_every_line_counts(self):
        """a line that is left out or comes twice is noticed, wherever it stands"""
        text = (ROOT / FLOW).read_text()
        words, lines = (ROOT / FROM).read_text(), O.N.body(text).splitlines(True)
        for k in range(1, len(lines)):
            for part in ([], [lines[k]] * 2):
                found = []
                bad = lambda *w: found.append(w)
                O.N.check_flow(words, O.back(''.join(lines[:k] + part + lines[k + 1:]), bad), bad)
                self.assertTrue(found, lines[k])

    def test_not_pinned(self):
        run = lambda kit: subprocess.run([sys.executable, '-I', '-B', str(HERE / 'check_p207o.py'), str(self.root)], env={**os.environ, 'P207_KIT': kit},
                                         capture_output=True, text=True)
        self.assertEqual(run('ab' * 32).returncode, 0)
        r = run(O.N.W.NOT_YET)
        self.assertEqual((r.returncode, 'this run: env' in r.stdout), (1, True))


if __name__ == '__main__':
    unittest.main()
