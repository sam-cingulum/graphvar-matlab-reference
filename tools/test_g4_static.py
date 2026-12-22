"""Self-test of tools/check_g4_static.py (no MATLAB; nothing is executed): the committed files pass, and each broken copy fails with the message
that names its fault. Run: python3 -I -B tools/test_g4_static.py -v
"""
import contextlib
import io
import pathlib
import shutil
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import check_g4_static as C  # noqa: E402

A = 'arme/'
# file, old text (must occur once), new text, a part of the message
MUTATIONS = [
    (A + 'g4e_dist_bin.m', 'D = Inf(n);', 'D = distance_bin(W);', 'distance_bin is neither'),
    (A + 'g4e_eigcent.m', 'v = abs(V(:, idx));', 'v = eigenvector_centrality_und(W);', 'eigenvector_centrality_und is neither'),
    (A + 'g4e_kcoreness_bd.m', 'core = zeros(1, n);', 'core = rand(1, n);', 'rand is neither'),
    (A + 'g4e_kcoreness_bd.m', 'core = zeros(1, n);', 'core = zeros(1, n); fopen(n);', 'fopen is neither'),
    (A + 'g4e_betw_bin.m', 'BC = sum(Delta, 1);', 'BC = sum(Dleta, 1);', 'Dleta is neither'),
    (A + 'g4e_betw_bin.m', 'BC = sum(Delta, 1);', 'sum(Delta, 1);', 'the output BC is never set'),
    (A + 'g4e_floyd.m', 'P(1:n + 1:end) = 0;\nend\n', 'P(1:n + 1:end) = 0;\n', 'without end'),
    (A + 'g4e_floyd.m', 'P(1:n + 1:end) = 0;', 'P(1:n + 1:end = 0;', 'an open bracket'),
    (A + 'g4e_floyd.m', 'P(1:n + 1:end) = 0;', 'P(1:n + 1:end] = 0;', 'does not fit'),
    (A + 'g4e_path_trans.m', 'M = zeros(n);', 'M = zeros(n) + sum(W, 1);', 'must be written out'),
    (A + 'g4e_walk.m', "'GV:measure:pathWalk'", "'GV:measure:pathwalk'", 'error ids differ'),
    (A + 'g4e_walk.m', 'function p = g4e_walk(P, i, j)', 'function p = g4e_wlak(P, i, j)', 'not g4e_walk'),
    (A + 'g4e_paths.m', 'Written only from', 'Written from', 'the header does not name'),
    (A + 'g4e_clust_wei.m', 'out = clustering_coef_wd(W);\n', "out = clustering_coef_wd(W')';\n    case 'x\n", 'does not close'),
    ('g4_refuse.m', "'GV:random:zeroMean'", "'GV:random:zeromean'", 'error ids differ'),
    ('g4_refuse.m', "'GV:measure:selfLoop'", "'GV:measure:selfloop'", 'error ids differ'),
    ('g4_refuse.m', "'CPM:engine:uncoveredReduction'", "'GV:measure:uncoveredReduction'", 'error ids differ'),
    ('g4_refuse.m', "'CPM:engine:uncoveredReduction'", "'CPM:engine:uncoveredreduction'", 'error ids differ'),
    ('g4_refuse.m', "error(id, '%s', sprintf(fmt, varargin{:}));", 'eval(fmt);', 'eval is neither'),
    ('g4_threshold.m', '% Only spaces', '% Only\tspaces', 'a tab'),
    ('g4_threshold.m', '% Only spaces', '% Only \u00a0 spaces', 'not plain ASCII'),
]


def run(root):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        bad = C.check(root)
    return bad, out.getvalue()


class Static(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.dir.name)
        shutil.copytree(REPO / 'drivers' / 'g4', self.root / 'drivers' / 'g4')
        self.g4 = self.root / 'drivers' / 'g4'

    def tearDown(self):
        self.dir.cleanup()

    def test_the_committed_files_pass(self):
        bad, out = run(REPO)
        self.assertEqual(bad, 0, out)
        self.assertEqual(out.count('ok   '), len(C.ARME) + len(C.REFUSE))

    def test_every_mutation_fails_with_its_message(self):
        for name, old, new, message in MUTATIONS:
            with self.subTest(name + ': ' + message):
                p = self.g4 / name
                text = p.read_text(encoding='utf-8')
                self.assertEqual(text.count(old), 1, old)
                p.write_text(text.replace(old, new), encoding='utf-8')
                bad, out = run(self.root)
                p.write_text(text, encoding='utf-8')
                self.assertEqual(bad, 1, out)
                self.assertIn(message, out)

    def test_a_missing_and_an_extra_file(self):
        p = self.g4 / 'arme' / 'g4e_walk.m'
        text = p.read_text(encoding='utf-8')
        p.unlink()
        self.assertIn('missing', run(self.root)[1])
        p.write_text(text, encoding='utf-8')
        (self.g4 / 'arme' / 'betweenness_bin.m').write_text(text, encoding='utf-8')
        self.assertEqual(run(self.root)[0], 1)


if __name__ == '__main__':
    unittest.main()
