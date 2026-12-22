#!/usr/bin/env python3
"""G4 battery, part 1 (drivers/ref_g4fn.m on the kits of tools/g4body_kit.py): the checks of the trial and of the disclosed run. Stdlib; python3 -I.

usage:
  check_g4body.py draw RESULTS KIT --group G [--reached DIR]
      One trial job against KIT/TRIAL_EXPECT.json. Exit 0 only if
        - every part of the group has its g4fn_<part>.jsonl, and every call its `<id>-begin` record and its own record, no other record; a part
          listed under `busy` (a call that may never return) may lack the call's own record, never the begin record;
        - every outcome is the expected one: ok (no error), error:<identifier>, either:<identifier> (none or this one), any (an error of the
          called function), complex:<outputs>. An identifier that starts with g4fn: or g3:, and an error of a function call whose top stack
          entry is in ref_g4fn, is always a fault of the harness;
        - a record without an error has exactly the outputs of the call table; a complex one stands as <name>_re and <name>_im, and its name in
          notes.complex; every blob a record names is there with 8 bytes a word, and no other file;
        - line 10: `value` and `single` are the same words, and for the accepted texts the binary64 nearest to the exact fraction;
        - part env: no wrong place, no str2double inside GraphVar;
        - no reached file of BCT, GraphVar or drivers is a function of the call table from another place than the one env recorded;
        - every pair of KIT/pairs.json marked `must` (construct against ref_phase1) has the same words.
      Listed, not a fault: reached files of BCT and GraphVar that no line of the table names in `needs`; the other pairs; complex results.
      RESULTS/reached.txt gets the reached files (all parts of the job; not hashed, as it may differ from draw to draw).
  check_g4body.py records RESULTS KIT --group G [--reached DIR]
      The same reading for one job of the disclosed run, from KIT/index.json and KIT/plan.json. Exit 1 only for a missing record (as above) and
      a fault of the harness; every other difference from the expected outcome is listed: it is a result of the run.
      In both, a call without a record is named as stopped by the step limit when its step ran as long as the workflow lets it: the time from the
      creation of its g4fn_<part>.jsonl, at the first call, to that of the next file of a later step. Without these times it is only `no record`.
  check_g4body.py fetch-list ARTIFACTS.jsonl RUN ATTEMPT
  check_g4body.py verdict JOBS.jsonl ARTIFACTS.jsonl ZIPS RUN ATTEMPT SHA BATTERY_RESULT TRIAL_EXPECT.json
      The trial's verdict, by the rules of tools/trial_check.py (whose readers it uses): TRIAL_VERDICT_PASS (exit 0) needs 2 approved draws or
      more in every group, every approved draw passed, and identical outputs_sha256.txt within a group, parts under `busy` left out;
      TRIAL_VERDICT_COVERAGE (exit 3) means too few approved draws and nothing else; TRIAL_VERDICT_FAIL is exit 1.
"""
import array
import collections
import json
import math
import os
import pathlib
import re
import struct
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import trial_check as T  # noqa: E402

BATTERY = 'g4body'
REACHED = 'results/session/reached'
FLOWS = HERE.parent / '.github' / 'workflows'
MIN_APPROVED = 2


def word(x):
    return struct.pack('>d', x).hex()


def is_nan(h):
    return int(h, 16) & 0x7fffffffffffffff > 0x7ff0000000000000


# ------------------------------------------------------------------------------------------------ records
class Words:
    """the outputs of one job: get(reference) -> list of 16-digit words, or a string that says why there are none"""

    def __init__(self, results):
        self.dir = pathlib.Path(results)
        self.records, self.old = {}, {}

    def value(self, node, folder):
        if not isinstance(node, dict) or 'size' not in node:
            return 'error ' + str(node.get('error', '?')) if isinstance(node, dict) else 'no value'
        if 'blob' in node:
            path = folder / 'blobs' / node['blob']
            if not path.is_file():
                return 'no blob'
            a = array.array('Q')
            a.frombytes(path.read_bytes())
            if sys.byteorder == 'little':
                a.byteswap()
            return [f'{x:016x}' for x in a]
        h = node.get('hex', [])
        return [h] if isinstance(h, str) else list(h)

    def load_old(self, kind):
        """ref_phase1's records: old -> phase1m/measures.jsonl, oldc -> phase1c/construct.jsonl"""
        if kind not in self.old:
            path = self.dir / {'old': 'phase1m/measures.jsonl', 'oldc': 'phase1c/construct.jsonl'}[kind]
            self.old[kind] = {r['case']: r for r in T.jsonl(path)} if path.is_file() else {}
        return self.old[kind]

    def get(self, ref):
        kind = ref.split(':')[0]
        if kind in ('old', 'oldc'):
            _, case, field = ref.split(':')
            r, folder = self.load_old(kind).get(case), self.dir / ('phase1m' if kind == 'old' else 'phase1c')
        else:
            case, field = ref.split(':')
            r, folder = self.records.get(case), self.dir
        if r is None:
            return 'no record'
        if T.has_error(r):
            return 'error ' + T.error_text(r)[:60]
        out = r.get('outputs')
        return self.value(out[field], folder) if isinstance(out, dict) and field in out else 'no output ' + field


def read_part(path):
    """(records by case, problems)"""
    if not path.is_file():
        return None, [f'{path.name} is missing']
    records, problems = {}, []
    for number, line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
        try:
            r = json.loads(line)
            case = r['case']
        except (ValueError, KeyError, TypeError):
            problems.append(f'{path.name} line {number}: not a record')
            continue
        if case in records:
            problems.append(f'{case}: two records')
        records[case] = r
    return records, problems


def outcome(r, spec):
    """(fault of the harness or None, difference from the expected outcome or None)"""
    kind, _, want = spec['expect'].partition(':')
    if not T.has_error(r):
        return None, f'no error, expected {want!r}' if kind == 'error' else None
    e = r['error'] if isinstance(r['error'], dict) else {}
    ident, top = str(e.get('identifier', '')), str(e.get('top', ''))
    if ident.startswith(('g4fn:', 'g3:')) or spec['op'] == 'fn' and 'ref_g4fn' in top:
        return f'fault of the harness: {T.error_text(r)} at {top}', None
    if kind == 'any' or kind in ('error', 'either') and ident == want:
        return None, None
    return None, f'error {T.error_text(r)}, expected {spec["expect"]}'


def output_problems(r, spec, words, named):
    """names, complex note, blobs of one record"""
    out = r.get('outputs') if isinstance(r.get('outputs'), dict) else {}
    problems = []
    cplx = (r.get('notes') or {}).get('complex') or []
    cplx = [cplx] if isinstance(cplx, str) else list(cplx)
    if not T.has_error(r):
        want = set()
        for o in spec['outs']:
            want |= {o + '_re', o + '_im'} if o in cplx else {o}
        if set(out) != want:
            problems.append(f'outputs {sorted(out)}, expected {sorted(want)}')
        if spec['expect'].startswith('complex:') and sorted(cplx) != sorted(spec['expect'][8:].split(';')):
            problems.append(f'complex outputs {sorted(cplx)}, expected {spec["expect"][8:]}')
    for name, node in out.items():
        if not isinstance(node, dict) or not isinstance(node.get('size'), list):
            problems.append(f'output {name} has no size')
            continue
        count = math.prod(node['size'])
        if 'blob' in node:
            named[node['blob']] = r['case']
            path = words.dir / 'blobs' / node['blob']
            if not path.is_file() or path.stat().st_size != 8 * count:
                problems.append(f'blob {node["blob"]} is missing or has not 8 x {count} bytes')
        elif len(words.value(node, words.dir)) != count:
            problems.append(f'output {name}: {len(words.value(node, words.dir))} words for size {node["size"]}')
    return problems, cplx


def same_words(a, b):
    return len(a) == len(b) and all(x == y or is_nan(x) and is_nan(y) for x, y in zip(a, b))


def table_places(env):
    """function name -> the places where part env found it"""
    places = collections.defaultdict(set)
    which = (env.get('notes') or {}).get('which') or []
    for entry in [which] if isinstance(which, str) else which:
        fn, _, path = entry.partition(' ')
        places[fn].add(path)
    return places


def reached(folder, parts):
    """part -> the reached files of BCT, GraphVar and drivers, as the driver listed them; None if there is no list"""
    out = {}
    for part in parts:
        found = sorted(pathlib.Path(folder).glob(f'*g4fn_{part}.txt'))
        found = [p for p in found if p.name == f'g4fn_{part}.txt' or p.name.endswith(f'_g4fn_{part}.txt')]
        out[part] = [ln for ln in found[0].read_text(encoding='utf-8').splitlines() if ln and not ln.startswith('#')] if found else None
    return out


def step_limits(trial):
    """part -> minutes, as the workflow has them"""
    text = (FLOWS / f"{'trial' if trial else 'ref'}-{BATTERY}.yml").read_text(encoding='utf-8')
    return {m[1]: int(m[2]) for m in re.finditer(r'(?m)^      - name: "\w+ g4body, part (\w+) .*\n(?:        .*\n)*?        timeout-minutes: (\d+)$', text)}


def created(results):
    """file name -> second of its creation, for the record files and the gate's; empty where the file system does not keep it"""
    files = sorted(pathlib.Path(results).glob('g4fn_*.jsonl')) + sorted(p for p in (pathlib.Path(results) / 'gate').glob('*') if p.is_file())
    if not files:
        return {}
    run = subprocess.run(['stat', '-c', '%W %n', *map(str, files)], capture_output=True, text=True)
    rows = [ln.split(' ', 1) for ln in run.stdout.splitlines()]
    return {pathlib.Path(n).name: int(t) for t, n in rows if t.isdigit() and int(t) > 0}


def stopped(part, born, limits):
    """the words for a call without a record whose step ran to its limit, else ''. Both times are taken after MATLAB has started, so their distance is
    the limit give or take the difference of two starts: a quarter of the limit, 2 minutes at most, is allowed for that"""
    start, minutes = born.get(f'g4fn_{part}.jsonl'), limits.get(part)
    later = [t for t in born.values() if start is not None and t > start]
    if not later or minutes is None:
        return ''
    slack = min(15 * minutes, 120)
    return f': stopped by the step limit of {minutes} minutes' if abs(min(later) - start - 60 * minutes) <= slack else ''


def examine(results, kit, group, reached_dir, expect, born=None, limits=None):
    """(faults, differences, notes, text lines): faults always fail; differences fail the trial only"""
    results, kit = pathlib.Path(results), pathlib.Path(kit)
    words, named = Words(results), {}
    born, limits = created(results) if born is None else born, limits or {}
    faults, differ, notes, lines = [], [], [], []
    parts = expect['groups'][group]
    lines.append(f"{'part':<34} {'calls':>5} {'records':>7} {'errors':>6} {'faults':>6} {'differ':>6}")
    for part in parts:
        specs, before = expect['parts'][part], (len(faults), len(differ))
        records, bad = read_part(results / f'g4fn_{part}.jsonl')
        faults += [f'{part}: {b}' for b in bad]
        records = records or {}
        errors = 0
        why = stopped(part, born, limits) if any(c not in records for c in specs) else ''
        for case, spec in specs.items():
            r = records.get(case)
            if case + '-begin' not in records:
                faults.append(f'{part}: {case}: never started{why}')
            if r is None:
                (notes if part in expect['busy'] else faults).append(f'{part}: {case}: no record{why}' + (' (this call may never return)' if part in expect['busy'] else ''))
                continue
            errors += T.has_error(r)
            fault, other = outcome(r, spec)
            if fault:
                faults.append(f'{part}: {case}: {fault}')
            if other:
                differ.append(f'{part}: {case}: {other}')
            bad, cplx = output_problems(r, spec, words, named)
            faults += [f'{part}: {case}: {b}' for b in bad]
            if cplx and not spec['expect'].startswith('complex:'):
                notes.append(f'{part}: {case}: complex result in {", ".join(cplx)}')
            words.records[case] = r
        for case in sorted(set(records) - set(specs) - {c + '-begin' for c in specs}):
            faults.append(f'{part}: {case}: not a call of the kit')
        lines.append(f'{part:<34} {len(specs):>5} {sum(c in records for c in specs):>7} {errors:>6} {len(faults) - before[0]:>6} {len(differ) - before[1]:>6}')
    folder = results / 'blobs'
    for name in sorted({p.name for p in folder.iterdir()} - set(named)) if folder.is_dir() else []:
        faults.append(f'blobs/{name}: no record names it')
    line10(kit, parts, expect, words, faults, notes)
    # ---- places
    env, bad = read_part(results / 'g4fn_env.jsonl')
    env = (env or {}).get('g4fn-env')
    places = {}
    if env is None:
        faults.append('env: no record')
    else:
        places = table_places(env)
        wrong = (env.get('notes') or {}).get('wrong')
        if wrong:
            faults.append(f'env: wrong place: {wrong}')
        if words.value((env.get('outputs') or {}).get('own_str2double', {}), results) != [word(0.0)]:
            faults.append('env: GraphVar brings a str2double of its own, or it was not counted')
    lists = reached(reached_dir, parts)
    files, unnamed = set(), collections.defaultdict(list)
    for part, got in lists.items():
        if got is None:
            if part not in expect['own']:
                faults.append(f'{part}: no list of reached files')
            continue
        for path in got:
            files.add(path)
            fn = re.sub(r'\.\w+$', '', path.rsplit('/', 1)[-1])
            if fn in places and path not in places[fn]:
                faults.append(f'{part}: reached {path}, but the table takes {fn} from {", ".join(sorted(places[fn]))}')
            elif fn not in places and path.startswith(('<BCT>/', '<GV>/')):
                unnamed[path].append(part)
    (results / 'reached.txt').write_text(''.join(p + '\n' for p in sorted(files)), encoding='utf-8')
    lines += ['', f'REACHED {len(files)} files of BCT, GraphVar and drivers; {len(unnamed)} of BCT and GraphVar that no line of the table names:']
    lines += [f'- {p} ({len(v)} part(s): {", ".join(v)})' for p, v in sorted(unnamed.items())]
    pairs(json.loads((kit / 'pairs.json').read_text()), expect, parts, words, faults, notes, lines)
    return faults, differ, notes, lines


def line10(kit, parts, expect, words, faults, notes):
    """value, single and the exact fraction of every accepted text (Python's float is the nearest binary64)"""
    for part in parts:
        if not any(s['op'] == 'typed' for s in expect['parts'][part].values()):
            continue
        for c in json.loads((kit / part / 'g4fn.json').read_text())['calls']:
            if c['op'] != 'typed' or c['id'] not in words.records:
                continue
            value, single = words.get(c['id'] + ':value'), words.get(c['id'] + ':single')
            accepted = expect['parts'][part][c['id']]['expect'] == 'ok'
            if value != single:
                (faults if accepted else notes).append(f"{part}: {c['id']}: str2double gives other words on one text than on the cell of all texts")
            if accepted:
                texts = next(a['value'] for a in c['args'] if a['kind'] == 'texts')
                texts = [texts] if isinstance(texts, str) else texts
                want = [word(float(t)) for t in texts]
                bad = [t for t, w, v in zip(texts, want, value) if w != v] if isinstance(value, list) and len(value) == len(want) else texts
                if bad:
                    faults.append(f"{part}: {c['id']}: {len(bad)} text(s) are not the nearest binary64: {bad[:5]}")


def pairs(todo, expect, parts, words, faults, notes, lines):
    mine = {c for p in parts for c in expect['parts'][p]}
    count = collections.Counter()
    for p in todo:
        if p['a'].split(':')[0] not in mine:
            continue
        a, b = words.get(p['a']), words.get(p['b'])
        if isinstance(a, str) or isinstance(b, str):
            how = 'not compared' if a != b else 'same outcome'
            what = f"{a if isinstance(a, str) else 'words'} / {b if isinstance(b, str) else 'words'}"
        else:
            how = 'same' if (a == b if p['must'] else same_words(a, b)) else 'DIFFERENT'
            what = f'{sum(x != y for x, y in zip(a, b))} of {len(a)} words' if len(a) == len(b) else f'{len(a)} and {len(b)} words'
        count[p['why'], how] += 1
        if how not in ('same', 'same outcome') or p['must'] and how != 'same':
            (faults if p['must'] else notes).append(f"{p['a']} and {p['b']}: {how}, {what}")
    lines += ['', 'PAIRS'] + [f'- {why}: {how} {n}' for (why, how), n in sorted(count.items())]


def seconds(parts):
    """the driver's own clock, from its timing file beside the reached folder; never part of a record"""
    total = collections.Counter()
    for path in pathlib.Path(REACHED).parent.glob('timing/*.tsv'):
        for ln in path.read_text(encoding='utf-8', errors='replace').splitlines():
            f = ln.split('\t')
            f = f[1:] if f[0] == 'G3' else f
            if len(f) >= 4 and f[1][5:] in parts:
                try:
                    total[f[1][5:]] += float(f[3])
                except ValueError:
                    continue
    return ['', 'seconds (the calls only)'] + [f'{p:<34} {s:>9.1f}' for p, s in total.most_common()] if total else []


def expectation(kit, trial):
    kit = pathlib.Path(kit)
    if trial:
        return json.loads((kit / 'TRIAL_EXPECT.json').read_text())
    index, plan = (json.loads((kit / f).read_text()) for f in ('index.json', 'plan.json'))
    return {'battery': BATTERY, **plan, 'parts': index}


def check(argv, trial):
    results, kit, group, folder = argv[0], argv[1], None, REACHED
    rest = argv[2:]
    while len(rest) >= 2:
        if rest[0] == '--group':
            group = rest[1]
        elif rest[0] == '--reached':
            folder = rest[1]
        else:
            raise ValueError(f'unknown option {rest[0]}')
        rest = rest[2:]
    faults, differ, notes, lines = examine(results, kit, group, folder, expectation(kit, trial), limits=step_limits(trial))
    head = 'TRIAL_CHECK' if trial else 'RECORDS_CHECK'
    bad = faults + differ if trial else faults
    print(f"{head}_{'FAIL' if bad else 'PASS'} group={group} faults={len(faults)} differ={len(differ)}", '', *lines, sep='\n')
    for title, items in (('FAULTS of the harness or of the run', faults), ('Outcomes that differ from the expected one', differ), ('Listed, not a fault', notes)):
        if items:
            print('', f'{title} ({len(items)}):', *[f'- {x}' for x in items[:300]], sep='\n')
    print(*seconds(expectation(kit, trial)['groups'][group]), sep='\n')
    return 1 if bad else 0


# ------------------------------------------------------------------------------------------------ the verdict
def hashes(data, busy):
    """outputs_sha256.txt without the parts that may hang"""
    out = {}
    for ln in (data or b'').decode('utf-8', errors='replace').splitlines():
        h, _, name = ln.partition(' ')
        if name.strip() and name.strip() not in {f'g4fn_{p}.jsonl' for p in busy}:
            out[name.strip()] = h
    return out


def judge(jobs_file, artifacts_file, zips, run, attempt, sha, battery_result, expect):
    rv = T.run_verdict_module()
    problems, coverage, rows, records = [], [], [], {}
    prefix, groups = T.draw_prefix(BATTERY), sorted(expect['groups'])
    draws, steps = {}, {}
    for job in T.jsonl(jobs_file):
        m = T.JOB.fullmatch(job.get('name') or '')
        if m:
            key = (m[1], int(m[2]), m[3])
            if key in draws or m[3] not in groups:
                problems.append(f'{key}: two jobs, or a group that is not in TRIAL_EXPECT')
            draws[key], steps[key] = job.get('conclusion'), T.step_seconds(job.get('steps'), T.step_re(BATTERY))
    if not draws or battery_result != 'success':
        problems.append(f"{len(draws)} draws, and they ended '{battery_result}'")
    try:
        listed = T.this_attempt(rv, T.jsonl(artifacts_file), run, attempt, sha, T.draw_record_re(BATTERY))
    except rv.VerdictError as exc:
        problems.append(str(exc))
        listed = {}
    names = {f'{prefix}{o}-{d}-{g}-a{attempt}': (o, d, g) for o, d, g in draws}
    problems += [f'draw record {n} matches no draw' for n in sorted(set(listed) - set(names))]
    for name in sorted(set(listed) & set(names)):
        try:
            records[names[name]] = rv.read_archive(pathlib.Path(zips) / f'{name}.zip', listed[name][1], set(T.RECORD_MEMBERS))
        except (rv.VerdictError, OSError) as exc:
            problems.append(str(exc))
    passed, approved = collections.defaultdict(list), collections.Counter()
    for key in sorted(draws):
        o, d, g = key
        label, end, rec = f'{o} draw {d} group {g}', draws[key], records.get(key)
        if rec is None:
            problems.append(f"{label}: no readable draw record (job ended '{end}')")
            rows.append((label, '?', 'NO RECORD', end))
            continue
        refused = (rv.first_line(rec.get('refused.txt')) or '').startswith('REFUSED\t')
        cpu = re.search(r'(?m)^CPU approved: (.*)$', rec.get('cpu.txt', b'').decode('utf-8', errors='replace'))
        if refused:
            if cpu or end != 'success' or rec.get('trial_check.txt') is not None:
                problems.append(f"{label}: a refused draw that ended '{end}' or carries an approval or a check")
            rows.append((label, 'refused', 'refused', end))
            continue
        why = []
        if not cpu:
            why.append('no approved CPU in its record')
        else:
            approved[g] += 1
        if end != 'success':
            why.append(f"the job ended '{end}'")
        if rv.first_line(rec.get('gate/gate_close.txt')) != 'GRAPH_GATE_PASS':
            why.append('the gate did not close with GRAPH_GATE_PASS')
        first = rv.first_line(rec.get('trial_check.txt')) or 'missing'
        if not first.startswith('TRIAL_CHECK_PASS'):
            why.append(f'trial_check.txt says {first[:80]}')
        h = hashes(rec.get('outputs_sha256.txt'), expect['busy'])
        want = {f'g4fn_{p}.jsonl' for p in expect['groups'][g] if p not in expect['busy']} | {'g4fn_env.jsonl'}
        if not want <= set(h):
            why.append(f'outputs_sha256.txt lacks {sorted(want - set(h))[:4]}')
        problems += [f'{label}: {w}' for w in why]
        if not why:
            passed[g].append((label, h, steps[key]))
        rows.append((label, cpu[1].strip() if cpu else '?', 'pass' if not why else 'FAILED', end))
    for g in groups:
        if approved[g] < MIN_APPROVED:
            coverage.append(f'group {g}: {approved[g]} approved draw(s), {MIN_APPROVED} needed')
        for label, h, _ in passed[g][1:]:
            other = sorted(k for k in set(h) | set(passed[g][0][1]) if h.get(k) != passed[g][0][1].get(k))
            if other:
                problems.append(f'group {g}: {label} and {passed[g][0][0]} differ in {", ".join(other[:8])}')
    state = 'FAIL' if problems else 'COVERAGE' if coverage else 'PASS'
    out = [f'## G4 trial verdict ({BATTERY})', '', f"**{state}**: {sum(approved.values())} approved draw(s) of {len(draws)} in attempt {attempt}", '',
           '| Draw | CPU | Result | Job |', '|---|---|---|---|'] + [f'| {" | ".join(map(str, r))} |' for r in rows]
    for g in groups:
        times = {p: [s[p] for _, _, s in passed[g] if p in s] for p in expect['groups'][g]}
        out += ['', f'### Seconds per step, group {g} (approved draws that passed)', '', '| Part | Min | Max |', '|---|---|---|']
        out += [f'| {p} | {min(v)} | {max(v)} |' for p, v in sorted(times.items(), key=lambda kv: -max(kv[1], default=0)) if v]
    for title, items in (('COVERAGE (not a failure)', coverage), ('Why it failed', problems)):
        if items:
            out += ['', f'### {title}', ''] + [f'- {x}' for x in items]
    return state, '\n'.join(out) + '\n'


def main(argv):
    if argv[:1] in (['draw'], ['records']) and len(argv) >= 5:
        return check(argv[1:], argv[0] == 'draw')
    if argv[:1] == ['fetch-list'] and len(argv) == 4:
        return T.main(['fetch-list', *argv[1:], BATTERY])
    if argv[:1] == ['verdict'] and len(argv) == 9:
        run, attempt, sha = argv[4:7]
        if not (re.fullmatch('[1-9][0-9]*', run) and re.fullmatch('[1-9][0-9]*', attempt) and re.fullmatch('[0-9a-f]{40}', sha)):
            raise ValueError('run, attempt or sha malformed')
        state, text = judge(*argv[1:8], json.loads(pathlib.Path(argv[8]).read_text()))
        print(text)
        if os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as fh:
                fh.write(text)
        print(f'TRIAL_VERDICT_{state}')
        return {'PASS': 0, 'FAIL': 1, 'COVERAGE': 3}[state]
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as exc:                                        # a check that cannot be formed is a failure, never a pass
        print(f"TRIAL_{'VERDICT' if sys.argv[1:2] == ['verdict'] else 'CHECK'}_FAIL: {type(exc).__name__}: {exc}")
        sys.exit(1)
