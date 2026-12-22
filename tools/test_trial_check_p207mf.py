"""Tests of tools/trial_check_p207mf.py on made-up artifacts: each breaks one thing and names the line that must come.

usage: python3 -I -B tools/test_trial_check_p207mf.py
"""
import contextlib, hashlib, io, os, pathlib, shutil, sys, tempfile, unittest, zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import trial_check_p207mf as C  # noqa: E402

OUT = {'b01/p207d_inv1.jsonl': b'{"case":"x"}\n', 'b01/fold.json': b'{}\n'}
PASS = b'GRAPH_GATE_PASS\n'


def sha(b):
    return hashlib.sha256(b).hexdigest()


def draw(out=OUT, close=PASS, listed=None, refused=False):
    """{member: bytes} of a draw's artifact"""
    if refused:
        return {'provenance/cpu.txt': b'x\n', 'provenance/refused.txt': b'REFUSED\n'}
    text = ''.join('%s  %s\n' % (sha(b), n) for n, b in sorted(out.items())) if listed is None else listed
    return dict({'outputs/' + n: b for n, b in out.items()}, **{'provenance/gate/gate_close.txt': close, 'provenance/outputs_sha256.txt': text.encode()})


class Verdict(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp(dir=os.environ.get('P207MF_SCRATCH')))
        self.addCleanup(shutil.rmtree, self.d)

    def run_with(self, draws, result='success', rows=None):
        """draws: {place in DRAWS: members}; the others are draws with a refused CPU. rows changes the listing."""
        L = []
        for k, name in enumerate(C.DRAWS):
            b = io.BytesIO()
            with zipfile.ZipFile(b, 'w') as z:
                for n, x in draws.get(k, draw(refused=True)).items():
                    z.writestr(n, x)
            (self.d / (name + '.zip')).write_bytes(b.getvalue())
            L.append('%d\t%s\tsha256:%s\n' % (k, name, sha(b.getvalue())))
        (self.d / 'artifacts.tsv').write_text(''.join(rows(L) if rows else L))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = C.main(['verdict', str(self.d), result])
        return code, out.getvalue()

    def refused(self, line, *args, **more):
        code, text = self.run_with(*args, **more)
        self.assertEqual(code, 1, text)
        self.assertIn('P207MF_TRIAL_FAIL\n', text)
        self.assertIn(line, text)

    def test_two_equal_draws_pass(self):
        code, text = self.run_with({0: draw(), 4: draw()})
        self.assertEqual((code, text.split('\n')[0]), (0, 'P207MF_TRIAL_PASS'), text)
        self.assertEqual(text.count('CPU refused'), 4)

    def test_fewer_than_two(self):
        for draws in ({}, {3: draw()}):
            code, text = self.run_with(draws)
            self.assertEqual((code, text.split('\n')[0]), (1, 'P207MF_TRIAL_COVERAGE'), text)
            self.assertIn('another run is needed', text)

    def test_a_failed_draw(self):
        for result in ('failure', 'cancelled', ''):
            self.refused("the draws' jobs ended with", {0: draw(), 1: draw()}, result=result)

    def test_a_file_that_differs(self):
        self.refused('draw2: outputs/b01/p207d_inv1.jsonl differs', {0: draw(), 1: draw(dict(OUT, **{'b01/p207d_inv1.jsonl': b'y'}))})
        self.refused('draw2: outputs/b01/fold.json differs', {0: draw(), 1: draw({k: v for k, v in OUT.items() if 'fold' not in k})})
        self.refused('draw3: outputs/b02 differs', {0: draw(), 1: draw(), 5: draw(dict(OUT, b02=b''))})

    def test_an_artifact_that_is_missing_or_changed(self):
        self.refused('draw1: 0 artifacts', {0: draw(), 1: draw()}, rows=lambda L: L[1:])
        self.refused('draw1: 2 artifacts', {0: draw(), 1: draw()}, rows=lambda L: L + L[:1])
        self.refused("draw1: its archive hasn't the digest", {0: draw(), 1: draw()}, rows=lambda L: [L[0].replace('sha256:', 'sha256:0')] + L[1:])

    def test_a_draw_that_is_not_whole(self):
        self.refused("the gate didn't close", {0: draw(), 1: draw(close=b'GRAPH_GATE_FAIL\n')})
        self.refused("outputs_sha256.txt isn't the list", {0: draw(), 1: draw(listed='%s  b01/fold.json\n' % sha(OUT['b01/fold.json']))})
        self.refused("outputs_sha256.txt isn't the list", {0: draw(), 1: draw({})})
        self.refused('a refused CPU, and outputs', {0: draw(), 1: dict(draw(), **draw(refused=True))})

    def test_usage(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(C.main(['verdict']), 2)


if __name__ == '__main__':
    unittest.main()
