"""Tests of tools/check_p207u.py: each breaks one place in a copy of the files and names the file and the rule that must notice. The places are those of
tools/test_check_p207t.py under the names of ref-p207u, and a few of its own.

usage: python3 -I -B tools/test_check_p207u.py
"""
import os, pathlib, re, shutil, subprocess, sys, tempfile, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_p207u as U  # noqa: E402
import test_check_p207t as T  # noqa: E402

ROOT = HERE.parent
FLOW, FROM, GEN = '.github/workflows/' + U.FLOW, T.FROM, U.GEN
IMPORTS = 'import hashlib, os, random, struct, sys\n'
name = lambda x: re.compile(name(x.pattern)) if isinstance(x, re.Pattern) else x.replace('p207t', 'p207u')
# the places whose text is another one here stand in the list below
OTHER = ('tools/check_p207t.py', 'sha256sum tools/gen_p207t.py', 'import gen_p207mf as K', 'r.sample(', 'r.choice(', '0.1 + 0.9 * r.random()', 'import os, random, sys')
BREAKS = [tuple(map(name, b)) for b in T.BREAKS if not any(x in str(b[2]) for x in OTHER)] + [
    ('names', FLOW, '          python3 -I -B tools/check_p207t.py .\n', ''),
    ('names', FLOW, '          python3 -I -B tools/check_p207u.py .\n', ''),
    ('names', FLOW, ' tools/check_p207t.py tools/check_p207u.py | tee', ' tools/check_p207u.py | tee'),
    ('names', FLOW, 'sha256sum tools/gen_p207u.py tools/gen_p207t.py', 'sha256sum tools/gen_p207u.py'),
    ('same', FLOW, 'tools/gen_p207o.py tools/gen_p207mf.py', 'tools/gen_p207o.py'),
    ('names', FLOW, 'results/p207u/provenance/kit.txt', 'results/p207t/provenance/kit.txt'),
    ('names', FLOW, 'sha256sum tools/gen_p207u.py tools/gen_p207t.py tools/gen_p207o.py', 'sha256sum tools/gen_p207u.py tools/gen_p207t.py'),
    ('names', FLOW, 'tools/gen_p207u.py "$P207_SEED" cases/p207u', 'tools/gen_p207t.py "$P207_SEED" cases/p207u'),
    ('numbers', GEN, IMPORTS, 'import gen_p207mf as K\n' + IMPORTS),
    ('numbers', GEN, IMPORTS, IMPORTS + 'import time\n'),
    ('numbers', GEN, IMPORTS, 'import hashlib, os, random, struct\n'),
    ('numbers', GEN, IMPORTS, 'from os import path\n' + IMPORTS),
    ('numbers', GEN, 'r.shuffle(d)', 'r.sample(d, len(d))'),
    ('numbers', GEN, 'r.shuffle(d)', 'r.choice(d)'),
    ('numbers', GEN, 'r.shuffle(ring)', 'r.uniform(0, 1)'),
    ('numbers', GEN, 'g, x = x, g % x', 'g, x = x, g ** 0.5'),
    ('public', 'tools/check_p207u.py', '"""The workflow', '# fore' + 'cast\n"""The workflow'),
    ('public', 'tools/test_check_p207u.py', '"""Tests of', '# ver' + 'dict\n"""Tests of'),
]


class Checks(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = pathlib.Path(t.name)
        for f in {FROM, *U.PUBLIC}:
            (self.root / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / f, self.root / f)

    def test_whole(self):
        self.assertEqual(U.check(self.root)[0], [])

    def test_breaks(self):
        self.assertGreater(len(BREAKS), 45)
        for rule, f, old, new in BREAKS:
            with self.subTest(rule=rule, old=str(old)[:60]):
                p = self.root / f
                text = p.read_text()
                now = old.sub(lambda m: new, text) if isinstance(old, re.Pattern) else text.replace(old, new)
                self.assertNotEqual(now, text)
                p.write_text(now)
                self.assertIn((pathlib.PurePath(f).name if '.github' in f and rule != 'public' else f, rule), {x[:2] for x in U.check(self.root)[0]})
                p.write_text(text)

    def test_every_line_counts(self):
        """a line that is left out or comes twice is noticed, wherever it stands"""
        text = (ROOT / FLOW).read_text()
        words, lines = (ROOT / FROM).read_text(), U.N.body(text).splitlines(True)
        for k in range(1, len(lines)):
            for part in ([], [lines[k]] * 2):
                found = []
                U.check_flow(words, ''.join(lines[:k] + part + lines[k + 1:]), lambda *w: found.append(w))
                self.assertTrue(found, lines[k])

    def test_the_file_is_found_by_its_own_name(self):
        """what the check says about the workflow names ref-p207u.yml, never the file that it is held to"""
        p = self.root / FLOW
        p.write_text(p.read_text().replace('MKL_CBWR: COMPATIBLE', 'MKL_CBWR: AUTO'))
        self.assertEqual({x[0] for x in U.check(self.root)[0]}, {'ref-p207u.yml'})

    def test_not_pinned(self):
        run = lambda kit: subprocess.run([sys.executable, '-I', '-B', str(HERE / 'check_p207u.py'), str(self.root)], env={**os.environ, 'P207_KIT': kit},
                                         capture_output=True, text=True)
        self.assertEqual(run('ab' * 32).returncode, 0)
        r = run(U.N.W.NOT_YET)
        self.assertEqual((r.returncode, 'this run: env' in r.stdout), (1, True))


if __name__ == '__main__':
    unittest.main()
