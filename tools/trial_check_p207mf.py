#!/usr/bin/env python3
"""The verdict on a run of trial-p207mf.yml. Python 3 stdlib.

usage: trial_check_p207mf.py verdict FOLDER RESULT
         FOLDER  artifacts.tsv (id, name and digest of each draw's artifact, as GitHub lists them) and <name>.zip for each
         RESULT  how the draws' jobs ended together, as GitHub says it
exit 0  PASS: the jobs ended with success, every draw has its artifact, at least two draws had an approved CPU, and all files of outputs/ are the same in
        all of those
exit 1  FAIL with one line per fault, or COVERAGE: nothing is at fault, but fewer than two draws had an approved CPU; another run is needed
"""
import hashlib
import io
import pathlib
import sys
import zipfile

DRAWS = ['trial-p207mf-%s-draw%d' % (o, d) for o in ('ubuntu-22.04', 'ubuntu-24.04') for d in (1, 2, 3)]


def read_draw(path, digest):
    """(None, {path below outputs/: digest}) or ("refused", None); ValueError says what is wrong"""
    if not path.is_file():
        raise ValueError('its archive is missing')
    raw = path.read_bytes()
    if digest != 'sha256:' + hashlib.sha256(raw).hexdigest():
        raise ValueError("its archive hasn't the digest that GitHub lists")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names = [n for n in z.namelist() if not n.endswith('/')]
            if len(names) != len(set(names)):
                raise ValueError('its archive holds a name twice')
            files = {n: hashlib.sha256(z.read(n)).hexdigest() for n in names if n.startswith('outputs/')}
            text = {n: z.read(n).decode('utf-8', 'replace') for n in names if n in (
                'provenance/refused.txt', 'provenance/gate/gate_close.txt', 'provenance/outputs_sha256.txt')}
    except zipfile.BadZipFile as e:
        raise ValueError('its archive is no zip: %s' % e) from None
    if 'provenance/refused.txt' in text:
        if files:
            raise ValueError('a refused CPU, and outputs all the same')
        return 'refused', None
    if text.get('provenance/gate/gate_close.txt', '').split()[:1] != ['GRAPH_GATE_PASS']:
        raise ValueError("the gate didn't close with GRAPH_GATE_PASS")
    listed = [line.split('  ', 1) for line in text.get('provenance/outputs_sha256.txt', '').splitlines()]
    if not files or any(len(p) != 2 for p in listed) or sorted((n, h) for h, n in listed) != sorted((n[8:], h) for n, h in files.items()):
        raise ValueError("outputs_sha256.txt isn't the list of the files in outputs/")
    return None, {n[8:]: h for n, h in files.items()}


def verdict(folder, result):
    """(PASS, FAIL or COVERAGE, [line])"""
    folder, faults, notes, good = pathlib.Path(folder), [], [], {}
    if result != 'success':
        faults.append("the draws' jobs ended with: %s" % result)
    listing = folder / 'artifacts.tsv'
    rows = [line.split('\t') for line in listing.read_text().splitlines()] if listing.is_file() else []
    for name in DRAWS:
        mine = [r for r in rows if len(r) == 3 and r[1] == name]
        if len(mine) != 1:
            faults.append('%s: %d artifacts with this name' % (name, len(mine)))
            continue
        try:
            state, files = read_draw(folder / (name + '.zip'), mine[0][2])
        except ValueError as e:
            faults.append('%s: %s' % (name, e))
            continue
        notes.append('%s: %s' % (name, 'CPU refused' if state else '%d files' % len(files)))
        if not state:
            good[name] = files
    first = next(iter(good), None)
    for name, files in good.items():
        for f in sorted(set(files) | set(good[first])):
            if files.get(f) != good[first].get(f):
                faults.append('%s: outputs/%s differs from that of %s' % (name, f, first))
    if faults:
        return 'FAIL', faults + notes
    if len(good) < 2:
        return 'COVERAGE', ['%d draws had an approved CPU; another run is needed' % len(good)] + notes
    return 'PASS', ['%d draws had an approved CPU; their outputs are the same' % len(good)] + notes


def main(argv):
    if len(argv) == 3 and argv[0] == 'verdict':
        word, lines = verdict(argv[1], argv[2])
        print('P207MF_TRIAL_' + word, *lines, sep='\n- ')
        return 0 if word == 'PASS' else 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
