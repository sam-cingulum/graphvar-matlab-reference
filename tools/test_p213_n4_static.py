#!/usr/bin/env python3
"""Self-test of tools/check_p213_n4_static.py: the files as they are pass, and every broken copy fails with the message that names its fault."""
import contextlib
import io
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_p213_n4_static as C  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT, RECORD = C.STANDINS
# file, text, replacement, part of the message
BROKEN = [
    (SCRIPT, 'varargout{1} = 0;', 'varargout{1} = sum(varargin{2});', 'sum is not allowed'),
    (SCRIPT, 'varargout{1} = 0;', 'varargout{1} = varargin{2} * 2;', 'arithmetic *'),
    (SCRIPT, 'P213.passes(P213.level) + 1;', 'P213.passes(P213.level) + m;', 'other than the number 1'),
    (SCRIPT, 'P213.numbering{P213.level} = y;', 'P213.numbering{P213.level} = z;', 'z is neither a variable'),
    (RECORD, "p213_group_handler('assign', y);", "p213_group_handler('assign', y); p213_group_handler('assign', y);", 'the calls of the byte copy'),
    (RECORD, "y = p213_group_handler('return');", 'y = rand(1, 4);', 'draws, writes or evaluates'),
    (RECORD, 'not from any toolbox file', 'after the original', 'the header lacks'),
    (C.DRIVER, "rec.outputs.after = after;", 'rec.outputs.after = after; rec.notes.t = toc(t0);', 'E2'),
    (C.DRIVER, 'rec.outputs.labels = S;', "rec.outputs.labels = S; rec.notes.w = which('path');", 'E2'),
    (C.DRIVER, "'S = genlouvain_multislice(W{:});'", "'S = genlouvain(W{1});'", 'the calls of GraphVar'),
    (C.DRIVER, "rng(c.seed, 'twister');", 'rng(7);', 'the random calls'),
    (C.DRIVER, 'rec.outputs.(name) = J;', "rec.outputs.(name) = J';\n        end", 'one end too many'),
]


def run(root):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        bad = C.check(root)
    return bad, out.getvalue()


class Static(unittest.TestCase):
    def test_the_files_pass(self):
        bad, out = run(ROOT)
        self.assertEqual(bad, 0, out)

    def test_every_broken_copy_fails(self):
        base = os.environ.get('P213_TEST_DIR') or os.environ.get('RUNNER_TEMP') or None
        for rel, old, new, message in BROKEN:
            with self.subTest(new=new), tempfile.TemporaryDirectory(prefix='p213-static-', dir=base) as tmp:
                for r in [*C.STANDINS, C.DRIVER]:
                    (pathlib.Path(tmp) / r).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / r, pathlib.Path(tmp) / r)
                path = pathlib.Path(tmp) / rel
                text = path.read_text()
                self.assertEqual(text.count(old), 1, old)
                path.write_text(text.replace(old, new))
                bad, out = run(tmp)
                self.assertEqual(bad, 1, out)
                self.assertIn(message, out)


if __name__ == '__main__':
    unittest.main()
