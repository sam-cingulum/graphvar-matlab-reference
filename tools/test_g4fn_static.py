"""Self-test of tools/check_g4fn_static.py (no MATLAB; nothing is executed): the committed driver passes, and each broken copy fails with the
message that names its fault. Run: python3 -I -B tools/test_g4fn_static.py -v
"""
import contextlib
import io
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import check_g4fn_static as C  # noqa: E402

# old text (must occur once), new text, a part of the message
MUTATIONS = [
    ('o.value = str2double(texts);', 'o.value = one;', 'line 10 must call str2double'),
    ('one(k) = str2double(texts{k});', 'one(k) = o.value(k);', 'line 10 must call str2double'),
    ('v = hex2num(a.value);', 'v = str2double(a.value);', 'str2double stands in arg_value'),
    ("    if ~isempty(wrong), error('g4fn:path', 'call %s: %s', c.id, wrong); end\n    args = arg_list(c, ctx);\n    never_start(c, args);\n",
     "    args = arg_list(c, ctx);\n    never_start(c, args);\n    if ~isempty(wrong), error('g4fn:path', 'call %s: %s', c.id, wrong); end\n    [places, wrong] = resolve({c}, ctx);\n",
     'the main loop must run'),
    ('    never_start(c, args);\n', '', 'the main loop must run'),
    ('        W = threshold_absolute(R, value);', '        W = feval(type, R, value);', 'feval stands in construct'),
    ('        o.P = A^3;', '        o.P = matching_ind(A);', 'matching_ind is neither'),
    ('    rec.notes.op = c.op;', '    rec.notes.op = c.op; rec.notes.s = seconds;', 'E2'),
    ("rec.notes.blas = version('-blas');", "rec.notes.blas = version('-blas'); rec.notes.dir = pwd;", 'pwd'),
    ('    catch err\n        rec.error = ', '        rec.error = ', 'err is neither'),
    ('    W = abs(W);', '    W = abs(V);', 'V is neither'),
    ('    if isreal(v)\n', '    if true\n', 'split_complex must ask isreal(v)'),
    ('    rec = split_complex(rec);\n', '', 'the main loop must split complex results'),
    ("    rec.notes.which = places;\n", "    rec.notes.which = inmem('-completenames');\n", 'inmem stands in ref_g4fn'),
    ("        W(P > value) = 0;\n", "        W(Q > value) = 0;\n", 'Q is neither'),
    ("[r{:}] = feval(c.fn, args{:});", "[r{:} = feval(c.fn, args{:});", 'an open bracket'),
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
        (self.root / 'drivers').mkdir()
        self.text = (REPO / 'drivers' / 'ref_g4fn.m').read_text(encoding='utf-8')

    def tearDown(self):
        self.dir.cleanup()

    def broken(self, old, new):
        self.assertEqual(self.text.count(old), 1, old)
        (self.root / 'drivers' / 'ref_g4fn.m').write_text(self.text.replace(old, new), encoding='utf-8')
        return run(self.root)

    def test_the_committed_driver_passes(self):
        bad, out = run(REPO)
        self.assertEqual(bad, 0, out)

    def test_every_mutation_fails_with_its_message(self):
        for old, new, message in MUTATIONS:
            with self.subTest(message + ': ' + new[:50]):
                bad, out = self.broken(old, new)
                self.assertEqual(bad, 1, out)
                self.assertIn(message, out)


if __name__ == '__main__':
    unittest.main()
