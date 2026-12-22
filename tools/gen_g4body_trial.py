"""G4 battery, part 1, trial of the disclosed run: writes a tiny made-up kit (cases/g4body-trial) and TRIAL_EXPECT.json beside it. Stdlib only.

    python3 -I -B tools/gen_g4body_trial.py cases/g4body-trial

The same code as tools/gen_g4body.py (tools/g4body_kit.py) on 24 and 30 nodes, with its own seed text, its own 5-node component and call ids that
start with tr-. Every line of the call table gets at least one call here too. n = 1,000 stays, because eig and the size limit of 1,000 nodes are
part of what the trial is for, and 1,200 and 1,201, the limit of R25. The graph without an edge has 1,002 nodes here and 1,001 in the disclosed run. Only here: construct against ref_phase1 (part con0) and two calls whose result is complex (part cplx).
The parts stand in the job groups of the disclosed run.
Left out: the second size of the calls that may never return (R11, R12, R13, R21 on refused weights); the first size stays.
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import g4body_kit as K  # noqa: E402

SEED = 'g4body/trial/2026-12-22'
SIZES = (24, 30)
COMPONENT = [[0.0, -0.0, 0.0, 0.96875, 0.5], [-0.0, 0.0, 0.875, 0.53125, 0.0], [0.0, 0.875, 0.0, 0.375, 0.625], [0.96875, 0.53125, 0.375, 0.0, 0.953125],
             [0.5, 0.0, 0.625, 0.953125, 0.0]]
EIG = {40: (2001, '43d682ec13964fac0b87ab74318a0809c1ba9e4c382065838bfd177ebd393c79'), 70: (2002, 'ad798ce5a4a8b28c75a796942590d615ab75f2176ac68365e372d1f4b775a3cf')}
OPT = {'density': 0.3, 'clique': (8, 10), 'walk': (8, 10), 'walkdensity': 0.2, 'sum': 1, 'component': COMPONENT, 'big': 1000, 'edgeless': 1002, 'gram': {5: 0}, 'tune': 3, 'busy': 1, 'eig': EIG}

CONS_SHA256 = '491a5e7a4149b74756f85a9adbefca801beb655f8ed201afe79aa20a6836ee47'


def cycle(n):
    """the directed cycle through n nodes: a real matrix whose eigenvalues, the n-th roots of 1, are complex"""
    return K.full(n, lambda i, j: 1.0 if j == (i + 1) % n else 0.0)


def make():
    kit = K.Kit(SEED, 'tr-', SIZES)
    K.battery(kit, OPT)
    K.cons_inputs(kit, CONS_SHA256)
    K.constructs(kit, 13)
    for n in (9, 70):                                               # 81 words in the record, 4,900 words in a blob
        kit.call(kit.step('cplx', 'a'), f'complex-{n}', kit.find('recorded', 'EIG-Q', 'eig'), 'complex:V;D', A=kit.mat(f'cycle_{n}', cycle(n)))
    left = [r for r in kit.rows if r['row'] not in kit.used]
    if left:
        raise SystemExit('lines of the call table without a call: ' + '; '.join(f"{r['row']} {r['use']} {r['set']} {r['item']} {r['form']}" for r in left))
    return kit


def expect(kit):
    groups = {}
    for p in kit.parts:
        groups.setdefault(kit.group[p], []).append(p)
    return {'battery': 'g4body', 'groups': groups, 'own': kit.own, 'busy': kit.busy,
            'parts': {p: {c: {'expect': x['expect'], 'op': x['op'], 'outs': x['outs']} for c, x in v.items()} for p, v in kit.index.items()}}


if __name__ == '__main__':
    kit = make()
    folder = pathlib.Path(sys.argv[1])
    kit.write(folder)
    (folder / 'TRIAL_EXPECT.json').write_text(json.dumps(expect(kit), separators=(',', ':')) + '\n', encoding='ascii')
    print(f"{sum(len(p) for p in kit.parts.values())} calls in {len(kit.parts)} parts, {len(kit.mats)} matrices")
