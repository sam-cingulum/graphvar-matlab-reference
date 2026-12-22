"""G4 battery, part 1, disclosed run: writes the kit (cases/g4body). Python 3 stdlib.

    python3 -I -B tools/gen_g4body.py cases/g4body

Inputs only: made by tools/g4body_kit.py from the call table of graphvar-spec P2-12 section 9 (tools/g4/p212_calls.tsv) and the seed text below.
Every line of that table gets at least one call; the generator stops if one has none.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import g4body_kit as K  # noqa: E402

SEED = 'g4body/disclosed/2026-12-22'
SIZES = (268, 379)
# a 5-node component whose only -0 is the pair (3, 5); weights are multiples of 1/64
COMPONENT = [[0.0, 0.359375, 0.421875, 0.21875, 0.84375], [0.359375, 0.0, 0.59375, 0.265625, 0.0], [0.421875, 0.59375, 0.0, 0.0, -0.0],
             [0.21875, 0.265625, 0.0, 0.0, 0.671875], [0.84375, 0.0, -0.0, 0.671875, 0.0]]
# eig: size -> seed of Python's generator, chosen outside this repository, and the sha256 of the words it must give
EIG = {537: (10, '6dff5a60ffda297e56447c74488f05b2d4f5f90dc818cf28df86d5514692f743'), 665: (88, '0481f5855f113086488c56fcd2d5db03f860a83df3e28212bc27910e83e7e010'),
       793: (1, '498755cdd5fb95e95a6702a1de944dfd2138635144a5f1b9a7f03bca45d74859'), 921: (47, 'd3ecb22da548adf270fd1db17b42141be2c6af5a6cb88250c8e4c10347633bbd')}
# X.' * X with 10 rows: number of columns -> number of the draw, chosen outside this repository
GRAM = {2: 8, 3: 270, 4: 942, 5: 811, 6: 193, 7: 45, 8: 351, 9: 295, 10: 685, 11: 646}
OPT = {'density': 0.15, 'clique': (80, 100), 'walk': (1, 1), 'walkdensity': 0.03, 'sum': 1, 'component': COMPONENT, 'big': 1000, 'edgeless': 1001, 'gram': GRAM, 'tune': 373, 'busy': 2, 'eig': EIG}

CONS_SHA256 = '11fef5c6a64954448bcf689f838ae4419ccf170b90af4f5f152e6a2ec4e330cb'


def make():
    kit = K.Kit(SEED, '', SIZES)
    K.battery(kit, OPT)
    K.cons_inputs(kit, CONS_SHA256)
    left = [r for r in kit.rows if r['row'] not in kit.used]
    if left:
        raise SystemExit('lines of the call table without a call: ' + '; '.join(f"{r['row']} {r['use']} {r['set']} {r['item']} {r['form']}" for r in left))
    return kit


if __name__ == '__main__':
    kit = make()
    kit.write(sys.argv[1])
    print(f"{sum(len(p) for p in kit.parts.values())} calls in {len(kit.parts)} parts, {len(kit.mats)} matrices")
