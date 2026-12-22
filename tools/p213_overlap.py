#!/usr/bin/env python3
"""The rule for the trial kit of the P2-13 battery: it shares no input with the battery or with the probe N4.

usage: p213_overlap.py TRIAL_DIR BATTERY_DIR PROBE_DIR

The folders are written by tools/gen_p213_trial.py, tools/gen_p213.py and tools/gen_p213_n4.py. Compared, each against the battery and the probe
together: every number used as a data seed or a stream seed (the seeds of the sequences too, which the kit files do not name: they are caught while the
trial's and the battery's lists are made), names, whole files, windows, columns of sequences, starting numberings and prescribed partitions.
Prints P213_OVERLAP_NONE or P213_OVERLAP_FOUND first, then a table. Exit 0 only if nothing is shared, the trial's seeds lie in 2001 to 2099 and its
streams in 20011 to 20993.
"""
import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gen_p213 as G  # noqa: E402
import gen_p213_trial as T  # noqa: E402

KINDS = ('seeds and streams', 'names', 'files', 'windows', 'columns', 'starts', 'partitions')


def sequence_seeds(make):
    """the seeds a list of sequences starts"""
    seen, plain = set(), G.draws

    def noted(seed):
        seen.add(seed)
        return plain(seed)
    G.draws = noted
    try:
        for _ in make():
            pass
    finally:
        G.draws = plain
    return seen


def inputs(folder, index, seeds=()):
    """({kind: set}, data seeds, streams) of one kit folder"""
    folder = pathlib.Path(folder)
    kit = json.loads((folder / index).read_text(encoding='ascii'))
    out = {k: set() for k in KINDS}
    data = set(seeds) | {c['seed'] for c in kit['cases']}
    # the probe has no stream field: the seed of its case sets the stream
    streams = {r['stream'] for r in kit['runs'] if 'stream' in r}
    out['seeds and streams'] = data | streams
    out['names'] = {c['name'] for c in kit['cases']} | {r['id'] for r in kit['runs']} | {s['id'] for s in kit.get('gh', [])}
    for c in kit['cases']:
        raw = (folder / c['file']).read_bytes()
        out['files'].add(raw)
        n = 8 * c['N'] ** 2
        out['windows'].update((c['N'], raw[k:k + n]) for k in range(0, len(raw), n) if any(raw[k:k + n]))     # an empty window is the same everywhere
        for p in (c.get('plan1'), c.get('plan2'), c.get('partition')):
            if p:
                out['partitions'].add(tuple(p))
    for s in kit.get('gh', []):
        raw = (folder / s['file']).read_bytes()
        out['files'].add(raw)
        n = 8 * s['n']
        out['columns'].update(raw[k:k + n] for k in range(0, len(raw), n) if any(raw[k:k + n]))
        out['starts'].add(tuple(s['start']))
    return out, data, streams


def compare(trial, battery, probe):
    """(problems, table)"""
    mine, data, streams = inputs(trial, 'p213.json', sequence_seeds(T.sequences))
    others = [inputs(battery, 'p213.json', sequence_seeds(G.sequences))[0], inputs(probe, 'p213_n4.json')[0]]
    problems = []
    table = ['%-18s %7s %8s %7s %7s' % ('input', 'trial', 'battery', 'probe', 'shared')]
    for k in KINDS:
        shared = mine[k] & (others[0][k] | others[1][k])
        table.append('%-18s %7d %8d %7d %7d' % (k, len(mine[k]), len(others[0][k]), len(others[1][k]), len(shared)))
        if shared:
            problems.append('shared %s: %s' % (k, ', '.join(sorted(repr(x)[:60] for x in shared)[:5])))
    if data & streams:
        problems.append('a number is a data seed and a stream of the trial')
    if not data <= set(T.SEEDS):
        problems.append('a data seed of the trial is outside 2001 to 2099')
    if not all(20011 <= s <= 20993 and s % 10 in (1, 2, 3) for s in streams):
        problems.append('a stream of the trial is outside 20011 to 20993')
    table.append('trial data seeds %d to %d, streams %d to %d' % (min(data), max(data), min(streams), max(streams)))
    return problems, table


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    found, lines = compare(*sys.argv[1:])
    print('\n'.join(['P213_OVERLAP_FOUND' if found else 'P213_OVERLAP_NONE'] + found + lines))
    sys.exit(1 if found else 0)
