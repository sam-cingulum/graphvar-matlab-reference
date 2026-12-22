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
OPT = {'density': 0.15, 'clique': (80, 100), 'walk': (1, 1), 'walkdensity': 0.03, 'sum': 1, 'component': COMPONENT, 'big': 1000, 'busy': 2, 'eig': (537, 665, 793, 921)}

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
