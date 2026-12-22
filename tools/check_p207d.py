#!/usr/bin/env python3
"""The two workflows of the P2-07d battery, .github/workflows/ref-p207d.yml (the one real run) and trial-p207d.yml, held to their rules and to each
other. Python 3 stdlib; nothing is executed.

usage: check_p207d.py [root]
exit 0 if every rule holds; a refusal is printed as "file: rule: what is wrong".

start    a dispatch and nothing else starts it, it may only read, and MATLAB's environment is the harness's
draws    15 draws on each of two images for the real run, 6 for the trial, and a failed draw doesn't stop the others
attempt  the first step stops every later attempt of a run
order    the steps are those of ORDER, each once, and no other step runs MATLAB: the inputs are compared and checked before MATLAB starts
cpu      the guard's record is the first text in cpu.txt; a refusal is recorded and ends the draw as success, any other failure of the guard as failure
kit      the inputs are made by the generator, compared with one pinned hash, and read by check_p207d_static.py
fetch    the checkout keeps no token, and both toolboxes come from the harness's scripts, into the folders that the driver reads
lists    inputs_sha256.txt lists the seven input files, drivers_sha256.txt the three files of the driver, both nothing else
gate     the gate writes to provenance/, and its two verdicts are put beside the other records
probe    the MEX file is built only after its symbol check
parts    every part runs whenever the gate has opened, may not hide a failure, and calls the driver with its folders and its own name
limits   the limit of each step, and a job limit of JOB_MINUTES that is above their sum
hashes   every file of outputs/ is listed with its path in outputs/ and no ./ before it, also after a failed step
upload   the whole draw is uploaded under its name, also after a failed step
trial    the trial hashes the scripts that it uses beside the generator, its check and its draw record are there, and the real run has neither
words    nothing about results
names    no kit, folder or generator of one workflow stands in the other
same     every step that both have is the same text once the names in SAME are undone
"""
import importlib.util
import pathlib
import re
import sys

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location('check_p207d_static', pathlib.Path(__file__).resolve().parent / 'check_p207d_static.py')
T = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(T)
JOB_MINUTES = T.JOB_MINUTES

REAL, TRIAL = 'ref-p207d.yml', 'trial-p207d.yml'
DRAWS = {REAL: 15, TRIAL: 6}                                      # on each of two images
PARTS = {'inv1': 20, 'inv2': 20, 'inv3': 20, 'mfpt1': 20, 'mfpt2': 30, 'mfpt3': 40, 'mfpt4': 40}
LIMITS = {'kit': 10, 'mex': 15, **PARTS}                          # minutes; the other steps have no limit of their own
KINDS = [('First attempt only', 'attempt'), ('uses: actions/checkout@', 'checkout'), ('Approved CPU only', 'cpu'), ('Static check of the two', 'flows'),
         ('Make the inputs', 'kit'), ('Fetch and verify GraphVar', 'gv'), ('Fetch and verify BCT', 'bct'), ('Genuine MATLAB R2026b, gated (exact', 'open'),
         ('MEX symbol check', 'symcheck'), ("Build the probe's MEX", 'mex'), ('No MATLAB process left', 'reap'),
         ('Genuine MATLAB R2026b, gated (closing', 'close'), ("Put the gate's two verdicts", 'hash'), ('Upload (', 'upload'),
         ('Trial check (', 'check'), ('Draw record (', 'record')]
ORDER = ['attempt', 'checkout', 'cpu', 'flows', 'kit', 'gv', 'bct', 'open', 'symcheck', 'mex', *PARTS, 'reap', 'close', 'hash', 'upload']
ONLY_TRIAL = ['check', 'record']
ENVIRONMENT = '\non: workflow_dispatch\npermissions:\n  contents: read\nenv:\n  MKL_CBWR: COMPATIBLE\n  MKL_NUM_THREADS: "1"\n  OMP_NUM_THREADS: "1"'
INPUTS = ' '.join(f'p207d_{p}.json' for p in PARTS)
DRIVERS = 'drivers/ref_p207d.m probes/p207d/kp207d.c .github/workflows/ref-p207d.yml'
HASHED_TOO = ' tools/gen_p207d.py tools/trial_check.py gate/run_verdict.py tools/TRIAL_EXPECT_P207D.json .github/workflows/trial-p207d.yml'
RECORD = ['cpu.txt', 'refused.txt', 'gate/gate_open.txt', 'gate/gate_close.txt', 'trial_check.txt', 'outputs_sha256.txt']
# the text of the trial -> the text of the real run
SAME = [('results/p207d-trial', 'results/p207d'), ('cases/p207d-trial', 'cases/p207d'), ('tools/gen_p207d_trial.py', 'tools/gen_p207d.py'),
        ('name: "Trial p207d, part ', 'name: "Battery p207d, part '),
        ('          name: trial-p207d-', '          name: p207d-')]
HASHED = re.compile(r'(?m)^          sha256sum tools/gen_p207d.* \| tee \S+/generators_sha256\.txt\n')      # held by the rules kit and trial
KIT = re.compile(r'\n          KIT: "([^"]*)"\n')
APPROVED = "        if: ${{ steps.cpu.outputs.approved == 'true' }}\n"
OPENED = "        if: ${{ !cancelled() && steps.cpu.outputs.approved == 'true' && steps.setup.outcome == 'success' }}\n"
ALWAYS = "        if: ${{ always() && steps.cpu.outputs.approved == 'true' }}\n"
PROBED = "        if: ${{ !cancelled() && steps.setup.outcome == 'success' && steps.symcheck.outcome == 'success' }}\n"
RECORDED = "        if: ${{ always() && steps.cpu.outputs.approved != '' }}\n"
START = "addpath('gate'); graph_release_check(); rmpath('gate'); maxNumCompThreads(1); "


def split(text):
    """(text before the jobs without the title and its comments, head of the battery job, its steps, the names of the other jobs)"""
    top, body = text.split('\njobs:\n', 1)
    jobs = re.split(r'(?m)^  (?=[A-Za-z0-9_-]+:\n)', body)
    head, steps = jobs[1].split('\n    steps:\n', 1)
    steps = [re.sub(r'(?m)^  #.*\n', '', s) for s in re.split(r'(?m)^      - ', steps)[1:]]
    return top[top.index('\non: '):], head, steps, [re.match(r'[\w-]+', j)[0] for j in jobs[2:]]


def title(step):
    m = re.search(r'(?:^|\n        )name: "?([^"\n]*)', step)
    return m[1] if m and not step.startswith('uses:') else step.split('\n')[0]


def kind(step):
    t = title(step)
    m = re.match(r'(?:Battery|Trial) p207d, part (\w+) \(', t)
    return m[1] if m else next((k for start, k in KINDS if t.startswith(start)), None)


def without_limit(step):
    return re.sub(r'(?m)^        timeout-minutes: \d+\n', '', step)


def once(step, *texts):
    return all(step.count(t) == 1 for t in texts)


def check_steps(S, tail, bad):
    """the rules for single steps; S: kind -> text, tail: '' or '-trial'"""
    res, cases = f'results/p207d{tail}', f'cases/p207d{tail}'
    prov, gen = f'{res}/provenance', f'tools/gen_p207d{"_trial" if tail else ""}.py'
    run = '\n        run: |\n          set -euo pipefail\n'
    if not re.search(r'\n        run: test "\$GITHUB_RUN_ATTEMPT" = 1\n$', S['attempt']) or '\n        if:' in S['attempt'] or 'continue-on-error' in S['attempt']:
        bad('attempt', 'the first step does not stop a later attempt')

    guard = f'          mkdir -p {prov}\n          rc=0\n          gate/cpu_guard.sh {prov}/cpu.txt 2> "$RUNNER_TEMP/cpu_guard_stderr.txt" || rc=$?\n'
    if not once(S['cpu'], guard, 'if [ "$rc" = 0 ]; then\n            echo "approved=true" >> "$GITHUB_OUTPUT"\n', 'elif [ "$rc" = 86 ]; then\n',
                f'| tee {prov}/refused.txt\n            echo "approved=false" >> "$GITHUB_OUTPUT"\n', '            exit "$rc"\n          fi\n') \
            or S['cpu'].count('cpu.txt') != 1 or 'id: cpu\n' not in S['cpu']:
        bad('cpu', "the guard's record or its refusal is handled in another way")

    kit = S['kit']
    pins = KIT.findall(kit)
    if len(pins) != 1 or not re.fullmatch('[0-9a-f]{64}', pins[0]) or len(set(pins[0])) == 1:
        bad('kit', 'the inputs are not pinned by one hash')
    if not once(kit, APPROVED, run + f'          python3 -I -B {gen} {cases}\n', f'          sha256sum {gen}' + (' ' if tail else f' | tee {prov}/generators_sha256.txt\n')) or 'continue-on-error' in kit \
            or not kit.endswith(f'          test "$(sha256sum < {prov}/inputs_sha256.txt)" = "$KIT  -"\n          python3 -I -B tools/check_p207d_static.py . {cases}\n'):
        bad('kit', 'the inputs are not made, hashed, compared with the pin and then checked')
    if not once(S['flows'], APPROVED, '\n        run: python3 -I -B tools/check_p207d.py\n') or 'continue-on-error' in S['flows']:
        bad('kit', 'the two workflows are not checked before the inputs are made')

    if not once(S['checkout'], 'uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683\n        with:\n          persist-credentials: false\n'):
        bad('fetch', 'the checkout is another one or keeps a token')
    for k, script, folder in (('gv', 'fetch_graphvar.sh', 'gv'), ('bct', 'fetch_bct.sh', 'bct')):
        if without_limit(S[k]).split('\n', 1)[1] != APPROVED + f'        run: tools/{script} "$RUNNER_TEMP/{folder}"\n':
            bad('fetch', f'the step {k} fetches in another way')

    for name, line in (('inputs', f'          (cd {cases} && sha256sum {INPUTS}) | tee {prov}/inputs_sha256.txt\n'),
                       ('drivers', f'          sha256sum {DRIVERS} | tee {prov}/drivers_sha256.txt\n')):
        n = sum(len(re.findall(rf'(?:tee|>) ?(?:-a )?\S*{name}_sha256\.txt', s)) for s in S.values())
        if kit.count(line) != 1 or n != 1:
            bad('lists', f'{name}_sha256.txt does not hold exactly its files')

    if not once(S['open'], APPROVED, '\n        uses: ./gate/open\n', f'\n          record: {prov}/cpu.txt\n', f'\n          out: {prov}/gate\n') or 'id: setup\n' not in S['open']:
        bad('gate', 'the opening does not write to provenance/')
    if not once(S['close'], OPENED, '\n        uses: ./gate/close\n', f'\n          out: {prov}/gate\n'):
        bad('gate', 'the closing does not run after every part, or reads another folder')
    copies = (f'          for f in gate_open.txt gate_close.txt; do\n            if [ -f "{prov}/gate/$f" ]; then cp "{prov}/gate/$f" "{prov}/$f"; fi\n          done\n')
    if S['hash'].count(copies) != 1:
        bad('gate', "the gate's two verdicts are not put beside the other records")

    if not once(S['symcheck'], OPENED, f'tools/mex_symcheck.py --root "$(cat {prov}/gate/matlab_root.txt)" probes/p207d/kp207d.c ', run) or 'id: symcheck\n' not in S['symcheck']:
        bad('probe', 'the symbol check is another one')
    want = (f"          command: {START}d = fullfile(getenv('RUNNER_TEMP'),'p207dmex'); mkdir(d); "
            "mex('-R2018a','-silent','-outdir',d,'probes/p207d/kp207d.c','-lmwlapack','-lmwblas')\n")
    if not once(S['mex'], PROBED, want):
        bad('probe', 'the MEX file is built without its symbol check, or in another way')

    for p in PARTS:
        temp = "fullfile(getenv('RUNNER_TEMP'),"
        want = (OPENED + '        uses: matlab-actions/run-command@bfa857648f4895aa98a446fe41c85e0788421ed5\n        with:\n          command: ' + START
                + f"addpath('drivers'); ref_p207d({temp}'bct','2019_03_03_BCT'), {temp}'gv','GraphVar_2.03a'), {temp}'p207dmex'), "
                f"'{cases}', '{res}/outputs', '{prov}', '{p}')\n")
        if without_limit(S[p]).split('\n', 1)[1] != want:
            bad('parts', f'part {p} has another condition, call or folder, or may fail unseen')
    if not once(S['reap'], ALWAYS, f'        run: python3 -I -B gate/matlab_reaper.py reap {prov}/matlab_orphans.tsv clean last || [ $? -eq 1 ]\n'):
        bad('parts', 'a MATLAB process that outlived its step could still write while the outputs are hashed')

    for k, s in S.items():
        got = [int(m) for m in re.findall(r'(?m)^        timeout-minutes: (\d+)$', s)]
        if got != ([LIMITS[k]] if k in LIMITS else []):
            bad('limits', f'the step {k} has the limit {got}, not {LIMITS.get(k, "none")}')

    line = f"          (cd {res}/outputs && find . -type f -printf '%P\\n' | LC_ALL=C sort | xargs -r -d '\\n' sha256sum) | tee {prov}/outputs_sha256.txt\n"
    if not once(S['hash'], ALWAYS, run, f'          mkdir -p {res}/outputs\n' + line) or S['hash'].count('outputs_sha256.txt') != 1:
        bad('hashes', 'not every output is listed by its path in outputs/, or only if no step failed')

    name = f"          name: {'trial-' if tail else ''}p207d-${{{{ matrix.os }}}}-draw${{{{ matrix.draw }}}}\n"
    if not once(S['upload'], RECORDED, '\n        uses: actions/upload-artifact@', name + f'          path: {res}\n'):
        bad('upload', 'the draw is not uploaded whole, under its name, whatever failed')


def check_one(name, text, bad):
    trial = name == TRIAL
    tail = '-trial' if trial else ''
    top, head, steps, others = split(text)
    if top != ENVIRONMENT:
        bad('start', 'trigger, permissions or environment are others')
    if head != (f"battery:\n    name: battery (${{{{ matrix.os }}}}, ${{{{ matrix.draw }}}}{', a' if trial else ''})\n    strategy:\n      fail-fast: false\n"
                f"      matrix:\n        os: [ubuntu-22.04, ubuntu-24.04]\n        draw: [{', '.join(str(k + 1) for k in range(DRAWS[name]))}]\n"
                '    runs-on: ${{ matrix.os }}' + (re.search(r'\n    timeout-minutes: \d+$', head) or [''])[0]):
        bad('draws', f'not {2 * DRAWS[name]} draws that run on their own')
    job = re.search(r'\n    timeout-minutes: (\d+)$', head)
    if not job or int(job[1]) != JOB_MINUTES or JOB_MINUTES <= sum(LIMITS.values()):
        bad('limits', f'the limit of a job is not {JOB_MINUTES} minutes, or not above the sum of its step limits, {sum(LIMITS.values())}')
    got = [kind(s) for s in steps]
    own = got[len(ORDER):]
    hidden = [title(s) for s in steps if ('matlab-actions/' in s or './gate/' in s) and kind(s) not in ['open', 'mex', *PARTS, 'close']]
    if got[:len(ORDER)] != ORDER or hidden or not trial and own:
        bad('order', f'the steps are {got}' + (f'; MATLAB runs in {hidden}' if hidden else ''))
        return                                          # the rules for single steps need every step once
    S = dict(zip(ORDER, steps))
    check_steps(S, tail, bad)
    if own != (ONLY_TRIAL if trial else []) or others != (['verdict'] if trial else []):
        bad('trial', f'after the upload stand the steps {own} and the jobs {others}')
    elif trial:
        prov = 'results/p207d-trial/provenance'
        check, record = steps[len(ORDER):]
        if S['kit'].count(f'          sha256sum tools/gen_p207d_trial.py{HASHED_TOO} | tee {prov}/generators_sha256.txt\n') != 1:
            bad('trial', 'it does not hash the scripts that it uses')
        if not once(check, ALWAYS, '          set -euo pipefail\n          python3 -I -B tools/trial_check.py results/p207d-trial tools/TRIAL_EXPECT_P207D.json --group a '
                    f'| tee {prov}/trial_check.txt\n'):
            bad('trial', 'its check is another one')
        if re.findall(rf'(?m)^            {prov}/(\S+)$', record) != RECORD or RECORDED not in record \
                or '          name: trial-draw-p207d-${{ matrix.os }}-${{ matrix.draw }}-a-a${{ github.run_attempt }}\n' not in record:
            bad('trial', 'its draw record holds other files or has another name')
    for m in sorted({m[0] for m in T.ABOUT_RESULTS.finditer(text)}):
        bad('words', f'a text about results: {m}')
    wrong = r'(?:results|cases)/p207d(?!-trial\b)(?![\w-])' if trial else r'-trial\b|gen_p207d_trial'
    for m in sorted(set(re.findall(wrong, '\n'.join([head, *steps])))):
        bad('names', f'a name of the other workflow: {m}')


def compare(real, trial, bad):
    a, b = split(real)[2], split(trial)[2]
    pins = [KIT.findall(t) for t in (real, trial)]
    if pins[0] and pins[0] == pins[1]:
        bad('kit', 'both pin the same inputs')
    for x, y in zip(a, b):
        for old, new in SAME:
            y = y.replace(old, new)
        x, y = (HASHED.sub('', KIT.sub('\n', t)) for t in (x, y))
        if x != y:
            bad('same', f'the step differs: {title(x)}')


def check(root):
    """[(file, rule, what is wrong)]"""
    flows, found = pathlib.Path(root) / '.github' / 'workflows', []
    texts = {n: (flows / n).read_text(encoding='utf-8') for n in (REAL, TRIAL)}
    for n in texts:
        check_one(n, texts[n], lambda rule, what, n=n: found.append((n, rule, what)))
    compare(texts[REAL], texts[TRIAL], lambda rule, what: found.append((f'{REAL} and {TRIAL}', rule, what)))
    return found


if __name__ == '__main__':
    problems = check(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent)
    print('P207D_WORKFLOWS_' + ('FAIL' if problems else 'OK'), *(': '.join(p) for p in problems), sep='\n- ')
    sys.exit(1 if problems else 0)
