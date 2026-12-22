#!/usr/bin/env python3
"""Static check of the P2-07d battery's driver drivers/ref_p207d.m. No MATLAB is needed and nothing is executed.

usage: check_p207d_static.py [root [folder of a generated kit ...]]
exit 0 if every rule holds; a refusal is printed as "rule: what is wrong". For each kit it also prints the size and the time of every part.

text     plain ASCII, brackets and blocks close, one function of each name, the first is the file's
header   says from what the driver was written
names    every name that is read is a variable set before it, a function of the driver, or one of the MATLAB functions listed here; the driver's own
         functions get as many arguments as they declare
mex      kp207d is called with the modes, arguments and outputs that the head of probes/p207d/kp207d.c states
banned   nothing that clears, changes folder, draws random numbers, starts a program or evaluates another text
capture  the calls that count are exactly those of CALLS, each inside the one captured call; what they call is called nowhere else
state    the warning state and the last warning are set to the same start directly before the capture, and read directly after it
paths    every message and captured text goes through clean; the names of folders stay in the functions that need them
outputs  the outputs are exactly STAGES and DIAGNOSIS, each written by its own function
texts    the texts are exactly those of TEXTS
fields   a record has the fields case, part, n, outputs, texts, and failed; a text has out, warn_id and err
failed   a case that failed is a new record without outputs and texts, is counted, and makes the part end with an error
order    the start mark, the case, its record, its time
words    more than 4,096 words are a big-endian file, fewer are hex words, and a file that is not whole is an error
files    every file that is opened is closed in the same function
values   no word of the kit, no digest, no name of a case, no number but NUMBERS, and nothing about results
kit      seven files; the cases of a list have the same fields in the same order (else MATLAB decodes a cell, not a struct array, and the part ends
         before its first case); n * n hex words; names that can stand in a file name and are unique over all parts
size     from the numbers of rows alone, no part files more than PART_BYTES or needs more than half of a job's limit
"""
import importlib.util
import json
import pathlib
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_g4_static as S  # noqa: E402

DRIVER, PROBE, KITS = 'drivers/ref_p207d.m', 'probes/p207d/kp207d.c', ['tools/gen_p207d.py', 'tools/gen_p207d_trial.py']
KEYWORDS = S.KEYWORDS | {'try', 'catch'}
OPENERS = S.OPENERS | {'try'}
MATLAB = {'NaN', 'abs', 'addpath', 'all', 'cell', 'cellstr', 'delete', 'diag', 'double', 'eps', 'error', 'eye', 'evalc', 'exist', 'fclose', 'fieldnames',
          'fileread', 'find', 'fopen', 'fprintf', 'fullfile', 'fwrite', 'hex2num', 'imag', 'isempty', 'isfield', 'isfile', 'isfinite', 'isfolder', 'isreal',
          'isstruct', 'jsondecode', 'jsonencode', 'lastwarn', 'min', 'mkdir', 'newline', 'norm', 'num2hex', 'numel', 'pwd', 'real', 'reshape', 'size',
          'sprintf', 'startsWith', 'strcmp', 'strrep', 'struct', 'sum', 'tic', 'toc', 'triu', 'unicode2native', 'warning', 'which', 'zeros'}
CAPTURED = {'inv', 'eig', 'rcond', 'lu', 'mean_first_passage_time', 'mean_first_passage_time2'}      # and the left division
BANNED = {'clear', 'clearvars', 'clc', 'close', 'cd', 'rmpath', 'path', 'restoredefaultpath', 'rehash', 'rng', 'rand', 'randn', 'randi', 'randperm', 'eval',
          'evalin', 'assignin', 'feval', 'system', 'unix', 'dos', 'getenv', 'setenv', 'global', 'persistent', 'exit', 'quit', 'diary', 'format'}
# function: [the captured calls, in their order]
CALLS = {
    'one_matrix': ['[X,rec.texts.call]=call(D,1,@()inv(A))', '[Y,rec.texts.rcond]=call(D,1,@()rcond(A))', "[Y,rec.texts.lu]=call(D,3,@()lu(A,'vector'))"],
    'one_graph': ['[X,rec.texts.bct]=call(D,1,@()mean_first_passage_time(W))', '[X,rec.texts.gv]=call(D,1,@()mean_first_passage_time2(W))'],
    'steps': ['[X,rec.texts.step_P]=call(D,1,@()diag(d)\\W)', '[X,rec.texts.step_eig]=call(D,2,@()eig(B))', '[X,rec.texts.step_Z]=call(D,1,@()inv(M))'],
}
EVALC = '[X, err] = guarded(nout, f);'
STATE = ['warning(D.state)', "warning('off','backtrace')", "lastwarn('','')", f"txt=evalc('{EVALC}')", '[~,id]=lastwarn']
# function: the outputs that the battery is about
STAGES = {'one_matrix': {'Z'}, 'one_graph': {'R', 'WR'}, 'steps': {'rowsum', 'P', 'wr', 'wi', 'v', 'M', 'Z'}}
# function: the outputs for diagnosis
DIAGNOSIS = {
    'one_matrix': {'rcond', 'norm1_A', 'norm1_Z', 'lu_L', 'lu_U', 'lu_p'},
    'steps': {'limit', 'eps', 'V'},
    'probe_inv': {'probe_getrf_LU', 'probe_getrf_ipiv', 'probe_getrf_info', 'probe_getri_A', 'probe_getri_info'},
    'probe_eig': {'probe_gebal_A', 'probe_gebal_scale', 'probe_gebal_ilohi', 'probe_gehrd_A', 'probe_gehrd_tau', 'probe_gehrd_info', 'probe_orghr_Q',
                  'probe_orghr_info', 'probe_hseqr_T', 'probe_hseqr_Z', 'probe_hseqr_wr', 'probe_hseqr_wi', 'probe_hseqr_info', 'probe_trevc_V',
                  'probe_trevc_info', 'probe_gebak_V', 'probe_gebak_info'},
}
# where an output that counts gets its words
SOURCES = {'one_matrix': ['rec.outputs.Z=X{1}'], 'one_graph': ['rec.outputs.R=X{1}', 'rec.outputs.WR=X{1}'],
           'steps': ['rec.outputs.rowsum=d', 'P=X{1}', 'rec.outputs.P=P', 'rec.outputs.wr=real(lam)', 'rec.outputs.wi=imag(lam)',
                     'v=real(V(:,K))', 'rec.outputs.v=v',
                     'rec.outputs.M=M', 'rec.outputs.Z=X{1}']}
TEXTS = {'one_matrix': {'call', 'rcond', 'lu'}, 'one_graph': {'bct', 'gv'}, 'steps': {'step_P', 'step_eig', 'step_Z'}, 'probe_inv': {'probe_inv'},
         'probe_eig': {'probe_eig'}}
FOLDERS = {'bctDir', 'gvDir', 'mexDir', 'inDir', 'outDir', 'logDir', 'pwd', 'which', 'mfilename', 'tempdir'}
ROOTS = "{{bctDir,'<BCT>';gvDir,'<GV>';mexDir,'<MEX>';pwd,'<RUN>'}}"
MESSAGE = "clean(D,sprintf('%s: %s',err.identifier,err.message))"
NUMBERS = {'0', '1', '2', '3', '4096', '10'}
PARTS = {'inv1': ('mats', 'A'), 'inv2': ('mats', 'A'), 'inv3': ('mats', 'A'), 'mfpt1': ('graphs', 'W'), 'mfpt2': ('graphs', 'W'),
         'mfpt3': ('graphs', 'W'), 'mfpt4': ('graphs', 'W')}
JOB_MINUTES = 240
PART_BYTES = 4 * 10 ** 9
# per case, at most: arrays of n x n words (complex vectors count twice), columns of n words, and operations / n^3 (an inverse 2, a factorization 1,
# eigenvalues with vectors 25: four times for a graph)
COST = {'mats': (5, 2, 6), 'graphs': (16, 9, 110)}
RATE = 10 ** 9              # operations per second. Assumed, and low for one core of the runners: no time of such a case in MATLAB is filed
READING = 2 * 10 ** -5      # seconds per word for reading and writing the text files. Assumed as well
ABOUT_RESULTS = re.compile(r'\b(?:expect|predict|forecast|model|mismatch|wrong|should be|certif)\w*', re.I)


def show(toks):
    out = ''
    for k, t in enumerate(toks):
        if k and t[0] in ('id', 'num') and toks[k - 1][0] in ('id', 'num'):
            out += ' '
        out += "'" + t[1] + "'" if t[0] == 'str' else t[1]
    return out


def targets(st):
    """token positions of the variables that a statement sets"""
    if st[0][1] in ('for', 'catch'):
        return [1] if len(st) > 1 else []
    depth, eq = 0, None
    for k, t in enumerate(st):
        if t[0] == 'op':
            depth += (t[1] in '([{') - (t[1] in ')]}')
            if t[1] == '=' and depth == 0:
                eq = k
                break
    if eq is None:
        return []
    if st[0][1] != '[':
        return [0]
    out, depth, first = [], 0, True
    for k in range(1, eq - 1):
        t = st[k]
        if depth == 0 and first and t[0] == 'id':
            out.append(k)
        first = depth == 0 and t[1] == ',' and t[0] == 'op'
        if t[0] == 'op':
            depth += (t[1] in '([{') - (t[1] in ')]}')
    return out


def count_args(st, k):
    """how many arguments stand in the bracket that opens at k"""
    end, depth, n = S.closing(st, k), 0, 0
    if end == k + 1:
        return 0
    for t in st[k + 1:end]:
        if t[0] == 'op':
            depth += (t[1] in '([{') - (t[1] in ')]}')
            n += t[1] == ',' and depth == 0
    return n + 1


class Function:
    def __init__(self, sts):
        head = sts[0][1:]
        eq = next((k for k, t in enumerate(head) if t[1] == '='), -1)
        self.outs = [t[1] for t in head[:eq] if t[0] == 'id'] if eq >= 0 else []
        rest = [t[1] for t in head[eq + 1:] if t[0] == 'id']
        self.name, self.args = (rest[0], rest[1:]) if rest else ('?', [])
        self.sts = sts[1:]
        self.lines = [show(s) for s in self.sts]

    def follows(self, seq):
        n = len(seq)
        return sum(self.lines[k:k + n] == seq for k in range(len(self.lines)))

    def ids(self):
        """(statement, position, name) of every name that isn't a field"""
        for s in self.sts:
            for k, t in enumerate(s):
                if t[0] == 'id' and not (k and s[k - 1][:2] == ('op', '.')):
                    yield s, k, t[1]

    def fields(self, base):
        """names that are written as <base>.<name>"""
        out = set()
        for s in self.sts:
            for p in targets(s):
                text = show(s[p:])
                m = re.match(re.escape(base) + r'\.(\w+|\()', text)
                if m:
                    out.add(m[1])
        return out


def split(toks, bad):
    sts, errs = S.statements(toks)
    for e in errs:
        bad('text', e)
    funcs, depth = [], 0
    for st in sts:
        first = st[0][1] if st[0][0] == 'id' else ''
        if first == 'function':
            if depth:
                bad('text', f'line {st[0][2]}: a function starts before the last one ended')
            funcs.append([st])
            depth = 0
        elif not funcs:
            bad('text', 'code before the first function')
            return []
        else:
            funcs[-1].append(st)
        depth += (first in OPENERS) - (first == 'end')
        if depth < 0:
            bad('text', f'line {st[0][2]}: one end too many')
            depth = 0
    if depth:
        bad('text', f'{depth} block(s) without end')
    return [Function(f) for f in funcs]


def check_names(F, bad):
    local = {f.name: f for f in F.values()}
    known = MATLAB | CAPTURED | set(local) | {'kp207d'} | BANNED               # the last two have rules of their own
    for f in F.values():
        have = set(f.args)
        for s in f.sts:
            set_here = targets(s)
            for k, t in enumerate(s):
                if t[0] != 'id' or t[1] in KEYWORDS or k in set_here or k and s[k - 1][:2] == ('op', '.'):
                    continue
                if t[1] not in have and t[1] not in known:
                    bad('names', f'line {t[2]}: {t[1]} is neither a variable set before in {f.name} nor a function')
                elif t[1] in local and t[1] not in have:
                    n = count_args(s, k + 1) if k + 1 < len(s) and s[k + 1][1] == '(' else 0
                    if n != len(local[t[1]].args):
                        bad('names', f'line {t[2]}: {t[1]} gets {n} arguments and declares {len(local[t[1]].args)}')
            have |= {s[k][1] for k in set_here}
        for o in f.outs:
            if o not in have:
                bad('names', f'{f.name}: the output {o} is never set')


def check_mex(F, source, bad):
    stated = {}
    for left, mode, args in re.findall(r"^ \*\s+(\[[^\]]*\]|\w+)\s*= kp207d\('(\w+)'((?:, *\w+)*)\)", source, re.M):
        stated[mode] = (left.count(',') + 1, args.count(',') + 1)
    for f in F.values():
        for s, k, name in f.ids():
            if name != 'kp207d':
                continue
            if s[k + 1][1] != '(' or s[k + 2][0] != 'str':
                bad('mex', f'line {s[k][2]}: kp207d is not called with the text of a mode')
                continue
            mode, got = s[k + 2][1], (len(targets(s)), count_args(s, k + 1))
            if mode not in stated or f'is(mode, "{mode}")' not in source:
                bad('mex', f'line {s[k][2]}: the MEX has no mode {mode}')
            elif got[0] > stated[mode][0] or got[1] != stated[mode][1]:
                bad('mex', f'line {s[k][2]}: {mode} with {got[0]} outputs and {got[1]} arguments, the MEX states {stated[mode][0]} and {stated[mode][1]}')


def check_calls(F, bad):
    for name, f in F.items():
        got = [l for s, l in zip(f.sts, f.lines) if any(t[:2] == ('id', 'call') and (k == 0 or s[k - 1][1] != '.') for k, t in enumerate(s))]
        if got != CALLS.get(name, []):
            bad('capture', f'the calls in {name} are {got}')
            continue
        for s, l in zip(f.sts, f.lines):
            if l in got:
                continue
            for k, t in enumerate(s):
                if t[0] == 'id' and t[1] in CAPTURED and (k == 0 or s[k - 1][1] != '.') or t[:2] == ('op', '\\'):
                    bad('capture', f'line {t[2]}: {t[1]} outside a captured call')
    for name in CALLS:
        if name not in F:
            bad('capture', f'the function {name} is missing')
    main = F['ref_p207d']
    if main.follows(["must_be_in(bctDir,'mean_first_passage_time')", "must_be_in(gvDir,'mean_first_passage_time2')"]) != 1:
        bad('capture', 'the two toolbox functions are not checked for their folders')
    g = F.get('guarded')
    if not g or g.lines != ['X=cell(1,nout)', 'err=[]', 'try', '[X{1:nout}]=f()', 'catch e', 'err=e', 'end', 'end']:
        bad('capture', 'guarded does more or less than keep the error of one call')


def check_state(F, bad):
    c = F.get('call')
    if not c or c.follows(STATE) != 1:
        bad('state', 'call does not set the state, capture and read the last warning, in this order')
    if F['ref_p207d'].follows(["warning('off','backtrace')", 'D.state=warning']) != 1:
        bad('state', 'the start state is not taken once, with the stack lines off')
    n = sum(name in ('warning', 'lastwarn', 'evalc') for f in F.values() for _, _, name in f.ids())
    if n != 7:
        bad('state', f'warning, lastwarn and evalc stand in {n} places, not in 7')


def check_paths(F, bad):
    main = F['ref_p207d']
    if not any(ROOTS in l for l in main.lines):
        bad('paths', 'the list of folders that clean takes out is another one')
    c = F.get('clean')
    if not c or 's=strrep(s,D.roots{k,1},D.roots{k,2})' not in c.lines:
        bad('paths', 'clean does not take the folders out')
    for name, f in F.items():
        for s, l in zip(f.sts, f.lines):
            rest = l.replace(MESSAGE, '').replace('clean(D,err.message)', '').replace('clean(D,txt)', '')
            if '.message' in rest or re.search(r'\btxt\b(?!=evalc)', rest) or '.stack' in rest or 'getReport' in rest:
                bad('paths', f'line {s[0][2]}: a text that does not go through clean')
            if name not in ('ref_p207d', 'must_be_in'):
                for t in s:
                    if t[0] == 'id' and t[1] in FOLDERS or t[:2] == ('id', 'roots') and name != 'clean':
                        bad('paths', f'line {t[2]}: {t[1]} stands in {name}')
    if 'must_be_in' in F and any('p' in re.findall(r'\w+', l) for l in F['must_be_in'].lines if l.startswith('error(')):
        bad('paths', 'must_be_in prints the folder that it found')


def check_record(F, bad):
    for name, f in F.items():
        want = STAGES.get(name, set()) | DIAGNOSIS.get(name, set())
        got = f.fields('rec.outputs')
        for x in sorted(got - want):
            bad('outputs', f'{name} writes {"an output with a computed name" if x == "(" else x}')
        for x in sorted(want - got):
            bad('outputs', f'{name} never writes {x}')
        for l in SOURCES.get(name, []):
            if f.lines.count(l) != 1:
                bad('outputs', f'{name} does not hold {l} once')
        want, got = TEXTS.get(name, set()), f.fields('rec.texts')
        for x in sorted(got - want):
            bad('texts', f'{name} writes the text {x}')
        for x in sorted(want - got):
            bad('texts', f'{name} never writes the text {x}')
        top = f.fields('rec') - {'outputs', 'texts'}
        if top != ({'failed'} if name == 'ref_p207d' else set()):
            bad('fields', f'{name} writes the fields {sorted(top)}')
    if 'newrec' not in F or F['newrec'].lines != ["rec=struct('case',c.name,'part',D.part,'n',c.n,'outputs',struct(),'texts',struct())", 'end']:
        bad('fields', 'newrec makes another record')
    if 'emit' not in F or [l for l in F['emit'].lines if l.startswith('rec') or 'jsonencode' in l] != ['rec.outputs=o', 'append(D.file,jsonencode(rec))']:
        bad('fields', 'emit writes something else than the record')
    c = F.get('call')
    if not c or [l for l in c.lines if re.match(r't\b', l)] != ["t=struct('out',clean(D,txt),'warn_id',id,'err',NaN)",
                                                               "t.err=struct('id',err.identifier,'msg',clean(D,err.message))"]:
        bad('fields', 'call makes another text')


def check_main(F, bad):
    main = F['ref_p207d']
    if main.follows(["failed=failed+1", 'why=' + MESSAGE]) != 1 or main.follows(['rec=newrec(D,c)', 'rec.failed=why', 'emit(D,rec)', 'end']) != 1:
        bad('failed', 'a case that failed is not counted, or not filed as a new record with nothing but its reason')
    if [l.split('(')[0] for l in main.lines[-4:]] != ['if failed', 'error', 'end', 'end']:
        bad('failed', 'the part does not end with an error after a failed case')
    if main.follows(['for k=1:numel(todo)', 'c=todo(k)', 'mark(D,c)', 't0=tic', 'try', "if strcmp(kind,'mats')", 'rec=one_matrix(D,c)', 'else',
                     'rec=one_graph(D,c)', 'end', 'emit(D,rec)', 'catch err']) != 1 or main.follows(['end', 'timing(D,c,toc(t0))', 'end']) != 1:
        bad('order', 'a case does not run as start mark, case, record, time')


def check_words(F, bad):
    e, a = F.get('enc'), F.get('append')
    if not e or not all(l in e.lines for l in (
            'v=double(v)', 'if numel(v)>4096', "fid=fopen(fullfile(D.out,'blobs',blob),'w','ieee-be')", "count=fwrite(fid,v(:),'double')",
            "if bad||count~=numel(v)", "s=struct('size',size(v),'blob',blob)", "s=struct('size',size(v),'hex',{{}})",
            "s=struct('size',size(v),'hex',{cellstr(num2hex(v(:)))'})")):
        bad('words', 'enc files the words in another form, or does not count them')
    if not a or not all(l in a.lines for l in ("count=fwrite(fid,words,'uint8')", 'if bad||count~=numel(words)')):
        bad('words', 'append does not count what it wrote')
    for name, f in F.items():
        n = [sum(x == y for _, _, x in f.ids()) for y in ('fopen', 'fclose')]
        if n[0] != n[1]:
            bad('files', f'{name}: fopen {n[0]} times, fclose {n[1]} times')


def case_names(root, bad):
    """names of the cases of both kits, from the generators; nothing is built"""
    out = set()
    for rel in KITS:
        text = (root / rel).read_text(encoding='utf-8') if (root / rel).exists() else None
        if text is None:
            bad('values', f'{rel} is missing, so the names of its cases are unknown')
            continue
        spec = importlib.util.spec_from_file_location(pathlib.Path(rel).stem, root / rel)
        mod = importlib.util.module_from_spec(spec)
        sys.path.insert(0, str((root / rel).parent))
        try:
            spec.loader.exec_module(mod)
        finally:
            sys.path.pop(0)
        for make in ('inv_cases', 'mfpt_cases'):
            out |= {c[1] for c in getattr(mod, make)()}
    return out


def check_values(root, text, toks, bad):
    for t in toks:
        if t[0] == 'num' and t[1] not in NUMBERS:
            bad('values', f'line {t[2]}: the number {t[1]}')
    for m in re.finditer(r'(?<![0-9A-Za-z])[0-9a-f]{16,}(?![0-9A-Za-z])', text):
        bad('values', f'a word or a digest: {m[0][:16]}')
    for m in ABOUT_RESULTS.finditer(text):
        bad('values', f'a text about results: {m[0]}')
    for x in sorted(case_names(root, bad) & set(re.findall(r'\w+', text))):
        bad('values', f'the name of a case: {x}')


def check_driver(root):
    """[(rule, what is wrong)]"""
    root, found = pathlib.Path(root), []

    def bad(rule, what):
        found.append((rule, what))
    if not (root / DRIVER).exists() or not (root / PROBE).exists():
        return [('text', 'the driver or the MEX source is missing')]
    raw = (root / DRIVER).read_bytes()
    text = raw.decode('ascii', 'replace')
    if '\ufffd' in text or '\t' in text or '\r' in text or not text.endswith('\n'):
        bad('text', 'not plain ASCII, or a tab, a carriage return, or no line feed at the end')
    head = ' '.join(l for l in text.split('\n')[1:8] if l.startswith('%'))
    for need in ('P2-07d battery', 'Written from the wording of P2-07 section 10', 'not from a toolbox file'):
        if need not in head:
            bad('header', f'the header lacks "{need}"')
    toks, errs = S.tokens(text)
    for e in errs:
        bad('text', e)
    funcs = split(toks, bad)
    names = [f.name for f in funcs]
    if len(set(names)) != len(names) or not names or names[0] != 'ref_p207d':
        bad('text', 'a function is declared twice, or the first one is not ref_p207d')
    if any(r == 'text' for r, _ in found):
        return found                                    # the other rules would read a broken text
    F = dict(zip(names, funcs))
    for f in funcs:
        for s, k, name in f.ids():
            if name in BANNED:
                bad('banned', f'line {s[k][2]}: {name} is not allowed')
    check_names(F, bad)
    check_mex(F, (root / PROBE).read_text(encoding='utf-8'), bad)
    check_calls(F, bad)
    check_state(F, bad)
    check_paths(F, bad)
    check_record(F, bad)
    check_main(F, bad)
    check_words(F, bad)
    check_values(root, text, toks, bad)
    return found


def check_kit(folder):
    """([(rule, what is wrong)], {part: [n, ...]}) of a generated kit"""
    folder, found, sizes, seen = pathlib.Path(folder), [], {}, {}

    def bad(rule, what):
        found.append((rule, what))
    have, want = {p.name for p in folder.glob('*')}, {f'p207d_{x}.json' for x in PARTS}
    if have != want:
        bad('kit', f'the folder does not hold exactly the seven files: {sorted(have ^ want)}')
    for part, (key, words) in PARTS.items():
        if f'p207d_{part}.json' not in have:
            continue
        kit = json.loads((folder / f'p207d_{part}.json').read_text(encoding='utf-8'))
        cases = kit.get(key) if list(kit) == [key] else None
        if not isinstance(cases, list) or not cases:
            bad('kit', f'part {part}: not one list {key} with cases')
            continue
        fields = ['name', 'group', 'n', 'seed', words]
        for q, c in enumerate(cases):
            if list(c) != fields:
                bad('kit', f'part {part}, case {q + 1}: the fields are {list(c)}')
                continue
            name, n = c['name'], c['n']
            if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,39}', name) or '__' in name:
                bad('kit', f'part {part}, case {q + 1}: the name {name!r} cannot stand in a file name')
            elif name.lower() in seen:
                bad('kit', f'part {part}: the name {name} is in part {seen[name.lower()]} as well')
            else:
                seen[name.lower()] = part
            if type(n) is not int or n < 0 or not isinstance(c[words], list) or len(c[words]) != n * n:
                bad('kit', f'part {part}, {name}: not n * n words')
            elif not all(isinstance(x, str) and re.fullmatch('[0-9a-f]{16}', x) for x in c[words]):
                bad('kit', f'part {part}, {name}: something that is not a word of 16 hex digits')
            else:
                sizes.setdefault(part, []).append(n)
    for part, ns in sizes.items():
        size, secs = cost(PARTS[part][0], ns)
        if size > PART_BYTES or secs > JOB_MINUTES * 60 / 2:
            bad('size', f'part {part}: {size / 1e9:.2f} GB and {secs / 60:.0f} minutes; split it')
    return found, sizes


def cost(key, ns):
    """(bytes in outputs/, seconds) of the cases with these numbers of rows, at most"""
    arrays, columns, work = COST[key]
    size = sum(arrays * n * n * (8 if n * n > 4096 else 19) + columns * n * 19 + 4000 for n in ns)
    secs = sum(work * n ** 3 / RATE + (arrays + 1) * n * n * READING for n in ns)
    return size, secs


def table(folder, sizes):
    total = [0, 0]
    print(f'{folder}: at most, from the numbers of rows alone; the time is an assumed rate, not a measurement')
    for part, ns in sizes.items():
        size, secs = cost(PARTS[part][0], ns)
        total = [total[0] + size, total[1] + secs]
        print(f'  {part:6} {len(ns):3} cases, n up to {max(ns):3}  {size / 1e6:7.1f} MB  {secs / 3600:6.3f} h')
    print(f'  all                             {total[0] / 1e6:7.1f} MB  {total[1] / 3600:6.3f} h')


if __name__ == '__main__':
    problems = check_driver(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent)
    for kit_folder in sys.argv[2:]:
        errors, rows = check_kit(kit_folder)
        problems += [(r, f'{kit_folder}: {w}') for r, w in errors]
        table(kit_folder, rows)
    print('P207D_STATIC_' + ('FAIL' if problems else 'OK'), *(f'{r}: {w}' for r, w in problems), sep='\n- ')
    sys.exit(1 if problems else 0)
