#!/usr/bin/env python3
"""The check of one draw's records and the verdict on a run of trial-p207mf.yml. Python 3 stdlib.

usage: trial_check_p207mf.py RESULTS
         RESULTS  a draw's folder; the records in outputs/ are held to tools/TRIAL_EXPECT_P207MF.json: the outputs with their size and form, the texts
                  with error, number of warnings and last warning, each block's counts and files, and each kind of text in REQUIRED at least once
exit 0  PASS. exit 1  FAIL with one line per difference. Both say of each other kind of text whether it was seen, and list what came where
        MATLAB's own result decides: ids and counts, no word of an output

usage: trial_check_p207mf.py verdict FOLDER RESULT
         FOLDER  artifacts.tsv (id, name and digest of each draw's artifact, as GitHub lists them) and <name>.zip for each
         RESULT  how the draws' jobs ended together, as GitHub says it
exit 0  PASS: the jobs ended with success, every draw has its artifact, at least two draws had an approved CPU, and all files of outputs/ are the same in
        all of those
exit 1  FAIL with one line per fault, or COVERAGE: nothing is at fault, but fewer than two draws had an approved CPU; another run is needed
"""
import hashlib
import io
import json
import pathlib
import re
import sys
import zipfile

DRAWS = ['trial-p207mf-%s-draw%d' % (o, d) for o in ('ubuntu-22.04', 'ubuntu-24.04') for d in (1, 2, 3)]
FORM = pathlib.Path(__file__).resolve().parent / 'TRIAL_EXPECT_P207MF.json'
NOT_CALLED = 'not called: fewer than two rows, or an entry that is not finite'
# kind of text: is it there, from (error, warnings, last warning) and the captured output
KINDS = {
    'a singular matrix': lambda t, out: 'Matrix is singular to working precision' in out,
    'a nearly singular matrix': lambda t, out: 'Matrix is close to singular or badly scaled' in out,
    'RCOND = NaN': lambda t, out: 'RCOND = NaN' in out,
    'two warnings': lambda t, out: t[1] == 2,
    'an error without an id': lambda t, out: t[0] == '',
    'the size error': lambda t, out: t[0] == 'MATLAB:sizeDimensionsMustMatch',
    'no error and no warning': lambda t, out: t[0] == 'none' and t[1] == 0,
}
REQUIRED = ('a singular matrix', 'RCOND = NaN', 'no error and no warning')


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


def there(cond, outs, texts):
    """True, False, or None if both are right"""
    what, _, name = cond.partition(':')
    if what == 'text':
        return isinstance(texts.get(name), dict) and texts[name].get('err') is None
    if what == 'probe':
        return texts.get(name) == ''
    if what == 'zero':
        return outs.get(name, {}).get('hex') in (['0' * 16], '0' * 16)
    return name in outs if what == 'with' else True if what == 'always' else None


def read_text(t):
    """(id of the error or none, number of warnings, id of the last one); ValueError if it isn't the text of a call"""
    if not isinstance(t, dict) or set(t) != {'out', 'warn_id', 'err'} or not isinstance(t['out'], str) or not isinstance(t['warn_id'], str):
        raise ValueError('not the text of a call')
    e, k = t['err'], t['out'].count('Warning: ')
    if e is not None and (not isinstance(e, dict) or set(e) != {'id', 'msg'} or not all(isinstance(x, str) for x in e.values())):
        raise ValueError('its error is not an id and a message')
    if (k == 0) != (t['warn_id'] == ''):
        raise ValueError('%d warnings, and the id of the last one is %r' % (k, t['warn_id']))
    return 'none' if e is None else e['id'], k, t['warn_id']


def show(got):
    e, k, last = got
    return '%s, %d warnings%s' % ('no error' if e == 'none' else 'error ' + (e or 'without an id'), k, ', the last ' + last if last else '')


def read_output(o, size, name, keep, words, folder):
    """None or what is wrong with it"""
    count = size[0] * size[1]
    form = {'size'} | ({'sha256'} if keep or count > words['hex'] else set())
    form |= {'blob' if count > words['record'] else 'hex'} if keep or count <= words['hex'] else set()
    if not isinstance(o, dict) or o.get('size') != size:
        return 'size %s in the place of %s' % (o.get('size') if isinstance(o, dict) else None, size)
    if set(o) - {'nan_other'} != form:
        return 'it holds %s in the place of %s' % (sorted(o), sorted(form))
    if 'sha256' in o and not re.fullmatch('[0-9a-f]{64}', str(o['sha256'])):
        return 'its sha256 is no digest'
    raw = None
    if 'hex' in o:
        h = [o['hex']] if isinstance(o['hex'], str) else o['hex']
        if len(h) != count or not all(re.fullmatch('[0-9a-f]{16}', str(w)) for w in h):
            return 'not %d hex words' % count
        raw = bytes.fromhex(''.join(h))
    if 'blob' in o:
        p = folder / 'blobs' / name
        if o['blob'] != name or not p.is_file():
            return 'its blob is missing or has another name'
        raw = p.read_bytes()
        if len(raw) != 8 * count:
            return 'its blob has %d bytes in the place of %d' % (len(raw), 8 * count)
    if raw is not None and 'sha256' in o and hashlib.sha256(raw).hexdigest() != o['sha256']:
        return "its sha256 isn't that of its words"
    return None


def check_record(r, case, c, E, folder, bad, came, seen):
    """one record; bad and came take a line, seen the kinds of texts"""
    if set(r) != {'case', 'part', 'n', 'outputs', 'texts'} or not isinstance(r['outputs'], dict) or not isinstance(r['texts'], dict):
        return bad('%s: its fields are %s' % (case, sorted(r)))
    if (r['part'], r['n']) != (c['sort'], c['n']):
        bad('%s: part %s and n %s' % (case, r['part'], r['n']))
    outs, texts = dict(r['outputs']), r['texts']
    for name, cond in E['texts'][c['sort']].items():
        want = there(cond, outs, texts)
        if want is not None and (name in texts) != want:
            bad('%s: the text %s is %s' % (case, name, 'missing' if want else 'there'))
        if name not in texts:
            continue
        want, t = c['texts'][name], texts[name]
        if isinstance(want, str):
            got = 'called' if t == '' else 'not called' if t == NOT_CALLED else None
            if got is None or want not in ('any', got):
                bad('%s %s: %s in the place of %s' % (case, name, got or 'a probe that ended in another way', want))
            elif want == 'any':
                came('%s %s: %s' % (case, name, got))
            continue
        try:
            got = read_text(t)
        except ValueError as e:
            bad('%s %s: %s' % (case, name, e))
            continue
        if any(w not in ('any', g) for w, g in zip(want, got)):
            bad('%s %s: %s; it should be %s' % (case, name, show(got), want))
        elif 'any' in want:
            came('%s %s: %s' % (case, name, show(got)))
        seen |= {k for k, f in KINDS.items() if f(got, t['out'])}
    extra = set(texts) - set(E['texts'][c['sort']])
    size = lambda s: {'n': c['n'], 'n-1': c['n'] - 1}.get(s, s)
    absent, split = [], 'V_re' in outs and 'V_im' in outs and 'V' not in outs
    for name, (rows, cols, cond) in E['outputs'][c['sort']].items():
        want = there(cond, r['outputs'], texts)
        for k in ('V_re', 'V_im') if name == 'V' and split else (name,):
            if want is not None and (k in outs) != want:
                bad('%s: the output %s is %s' % (case, k, 'missing' if want else 'there'))
            if k not in outs:
                absent.append(k)
                continue
            o = outs.pop(k)
            why = read_output(o, [size(rows), size(cols)], '%s__%s.bin' % (case, k), name in c['keep'], E['words'], folder)
            if why:
                bad('%s %s: %s' % (case, k, why))
            elif 'nan_other' in o:
                came('%s %s: nan_other %s' % (case, k, o['nan_other']))
    if extra or outs:
        bad('%s: outputs or texts that the driver has not: %s' % (case, sorted(extra | set(outs))))
    if absent:
        came('%s: not there: %s' % (case, ' '.join(absent)))


def check_block(folder, cases, E, bad, came, seen):
    sort = next(iter(cases.values()))['sort']
    counts = {'cases': len(cases), 'records': len(cases), 'failed': [], 'bad_lines': 0, 'missing': [], 'loose': []}
    try:
        got = json.loads((folder / 'fold.json').read_text(encoding='utf-8'))
        if got != counts:
            bad('%s: fold.json says %s' % (folder.name, got))
    except (OSError, ValueError):
        bad('%s: no fold.json that can be read' % folder.name)
    try:
        records = [json.loads(line) for line in (folder / ('p207d_%s.jsonl' % sort)).read_text(encoding='utf-8').splitlines()]
        names = [r['case'] for r in records]
    except (OSError, ValueError, KeyError, TypeError):
        return bad('%s: no records that can be read' % folder.name)
    if sorted(map(str, names)) != sorted(cases):
        bad('%s: the cases are %s' % (folder.name, names))
    for r in records:
        if r['case'] in cases:
            check_record(r, r['case'], cases[r['case']], E, folder, bad, came, seen)
    blobs = {'blobs/' + o['blob'] for r in records if isinstance(r.get('outputs'), dict) for o in r['outputs'].values() if isinstance(o, dict) and 'blob' in o}
    files = {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()}
    if files != blobs | {'fold.json', 'p207d_%s.jsonl' % sort}:
        bad('%s: files that no record names, or not all of them: %s' % (folder.name, sorted(files ^ (blobs | {'fold.json', 'p207d_%s.jsonl' % sort}))))


def check(results):
    """([what is wrong], [what came where the written form says any], [seen or not seen, for each kind of text that isn't required])"""
    E = json.loads(FORM.read_text(encoding='utf-8'))
    faults, notes, seen, out = [], [], set(), pathlib.Path(results) / 'outputs'
    got = sorted(p.name for p in out.iterdir()) if out.is_dir() else []
    if got != sorted(E['blocks']):
        faults.append('outputs/ holds %s' % got)
    for b, cases in E['blocks'].items():
        check_block(out / b, cases, E, faults.append, notes.append, seen)
    faults += ['no call gave: %s' % k for k in KINDS if k in REQUIRED and k not in seen]
    return faults, notes, ['%s: %s' % (k, 'seen' if k in seen else 'not seen') for k in KINDS if k not in REQUIRED]


def main(argv):
    if len(argv) == 3 and argv[0] == 'verdict':
        word, lines = verdict(argv[1], argv[2])
        print('P207MF_TRIAL_' + word, *lines, sep='\n- ')
        return 0 if word == 'PASS' else 1
    if len(argv) == 1 and argv[0] != 'verdict':
        faults, notes, kinds = check(argv[0])
        print('P207MF_RECORDS_' + ('FAIL' if faults else 'PASS'), *faults, sep='\n- ')
        print('kinds of text:', *kinds, sep='\n  ')
        print('what came:', *notes, sep='\n  ')
        return 1 if faults else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
