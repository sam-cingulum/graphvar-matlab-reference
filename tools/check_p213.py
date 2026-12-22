#!/usr/bin/env python3
"""The two workflows of the P2-13 battery, .github/workflows/ref-p213.yml (the one real run) and trial-p213.yml, held to each other and to the order
of the battery design. Python 3 stdlib; nothing is executed.

usage: check_p213.py [root]

Exit 0 only if
  - the two differ in the kit and its folders, the number of draws, the names, and what the trial's verdict needs (the steps `Trial check` and
    `Draw record` at the end of a job, the job `verdict`), and in nothing else: every other step is the same text after the names in SAME are undone;
  - the trial hashes every script that its generator and its check use, and its draw record holds the output hashes of both folders;
  - no name of one workflow's kit, folders or generator stands in the other;
  - the groups of drivers/ref_p213.m run in the order of GROUPS, each once, with its time limit, results folder and work folder. A scored group can't
    hide a failure; one that is only recorded has continue-on-error;
  - between the groups stand, in this order: the gate's closing, the hashes and upload of folder a, the late groups, the hashes and upload of folder b;
  - the limit of a job is above the sum of the limits of its steps, so that it can't cut a step that is inside its own limit;
  - a later attempt of a run stops at the first step, and both kits are pinned, each by its own hash.
"""
import pathlib
import re
import sys

REAL, TRIAL = 'ref-p213.yml', 'trial-p213.yml'
DRAWS = {REAL: 15, TRIAL: 6}                                      # on each of two images
# group, minutes, folder and work folder, only recorded after the gate
GROUPS = [('gh', 10, 'a', False), ('sp', 15, 'a', False), ('ms', 10, 'a', False), ('big', 20, 'a', False), ('bad', 10, 'a', False),
          ('overflow', 10, 'b', True), ('unread', 10, 'b', True), ('side', 40, 'b', True)]
JOB_MINUTES = 150
ORDER = [g[0] for g in GROUPS[:5]] + ['close', 'hash a', 'upload a'] + [g[0] for g in GROUPS[5:]] + ['hash b', 'upload b']
# the text of the trial -> the text of the real run
SAME = [('results/p213-a-trial', 'results/p213-a'), ('results/p213-b-trial', 'results/p213-b'), ('cases/p213-trial', 'cases/p213'),
        ('tools/gen_p213_trial.py', 'tools/gen_p213.py'), ('name: "Trial p213, part ', 'name: "Battery p213, part '),
        ('          name: trial-p213-', '          name: p213-')]
ONLY_TRIAL = ['Trial check', 'Draw record']
# the scripts that only the trial hashes into inputs_sha256.txt: its generator imports the real one, its check imports the verdict's reader
HASHED_TOO = ('sha256sum tools/gen_p213_trial.py ', 'tools/gen_p213.py tools/trial_check.py gate/run_verdict.py ')
LATE_RECORD = 'results/p213-a-trial/outputs_sha256_p213-b-trial.txt'      # the second folder's hashes in the draw record
KIT = re.compile(r'\n          KIT: "([^"]*)"\n')
CONDITION = "        if: ${{ !cancelled() && steps.cpu.outputs.approved == 'true' && steps.setup.outcome == 'success' }}\n"


def parts(text):
    """(text before the jobs without the title and its comments, head of the battery job, its steps, the other jobs)"""
    top, body = text.split('\njobs:\n', 1)
    jobs = re.split(r'(?m)^  (?=[A-Za-z0-9_-]+:\n)', body)
    head, steps = jobs[1].split('\n    steps:\n', 1)
    steps = re.split(r'(?m)^      - ', steps)
    others = [re.match(r'[\w-]+', j)[0] for j in jobs[2:]]
    return top[top.index('\non: '):], head, steps[1:], others


def title(step):
    m = re.search(r'(?:^|\n        )name: "?([^"\n]*)', step)
    return m[1] if m and not step.startswith('uses:') else step.split('\n')[0]


def kind(step):
    m = re.search(r'name: "\w+ p213, part (\w+) ', step)
    if m:
        return m[1]
    if 'uses: ./gate/close\n' in step:
        return 'close'
    m = re.search(r'> *results/p213-([ab])(?:-trial)?/outputs_sha256\.txt|tee results/p213-([ab])(?:-trial)?/outputs_sha256\.txt', step)
    if m:
        return 'hash ' + (m[1] or m[2])
    m = re.search(r'uses: actions/upload-artifact@.*\n(?:.*\n)*?          path: results/p213-([ab])(?:-trial)?\n', step)
    return 'upload ' + m[1] if m else None


def as_real(text):
    for trial, real in SAME:
        text = text.replace(trial, real)
    return text


def check_group(step, group, minutes, folder, late, trial):
    """problems of one MATLAB step"""
    tail = '-trial' if trial else ''
    want = f"'cases/p213{tail}', 'results/p213-{folder}{tail}', fullfile(getenv('RUNNER_TEMP'),'p213work-{folder}'), '{group}')\n"
    out = []
    if CONDITION not in step:
        out.append('it does not run whenever the gate has opened')
    if f'\n        timeout-minutes: {minutes}\n' not in step:
        out.append(f'its limit is not {minutes} minutes')
    if ('\n        continue-on-error: true\n' in step) != late or step.count('continue-on-error') != late:
        out.append('it must be a step that may fail' if late else 'it must not be a step that may fail')
    if want not in step or step.count('ref_p213(') != 1:
        out.append('its driver call has other folders or another group')
    return [f'part {group}: {x}' for x in out]


def check_one(name, text):
    trial = name == TRIAL
    bad = []
    if trial:
        if text.count(''.join(HASHED_TOO)) != 1:
            bad.append('it does not hash the scripts that its generator and its check use')
        text = text.replace(''.join(HASHED_TOO), HASHED_TOO[0])
        if f'\n            {LATE_RECORD}\n' not in text or f' > {LATE_RECORD}\n' not in text:
            bad.append('the draw record does not hold the output hashes of the second folder')
    top, head, steps, others = parts(text)
    if others != (['verdict'] if trial else []):
        bad.append(f'the jobs beside battery are {others}')
    if f"draw: [{', '.join(str(k) for k in range(1, DRAWS[name] + 1))}]\n" not in head or 'os: [ubuntu-22.04, ubuntu-24.04]\n' not in head:
        bad.append(f'not {2 * DRAWS[name]} draws')
    if f'\n    timeout-minutes: {JOB_MINUTES}' not in head:
        bad.append(f'the limit of a job is not {JOB_MINUTES} minutes')
    job = re.search(r'\n    timeout-minutes: (\d+)(?:\n|$)', head)
    limits = sum(int(m) for s in steps for m in re.findall(r'\n        timeout-minutes: (\d+)(?=\n|$)', s))
    if not job or int(job[1]) <= limits:
        bad.append(f'the limit of a job is not above the sum of its step limits, {limits} minutes')
    if '\non: workflow_dispatch\n' not in top:
        bad.append('it can start by something else than a dispatch')
    if not re.search(r'\n        run: test "\$GITHUB_RUN_ATTEMPT" = 1\n$', steps[0]):
        bad.append('the first step does not stop a later attempt')
    got = [k for k in map(kind, steps) if k]
    if got != ORDER:
        bad.append(f'the order is {got}')
    for step in steps:
        for g in GROUPS:
            if kind(step) == g[0]:
                bad += check_group(step, *g, trial)
        if 'matlab-actions/run-command@' in step and kind(step) is None:
            bad.append(f'a MATLAB step without a group: {title(step)}')
    wrong = r'(?:results/p213-[ab]|cases/p213)(?!-trial\b)(?![\w-])|gen_p213\.py' if trial else r'-trial\b|gen_p213_trial'
    bad += [f'a name of the other workflow: {x}' for x in sorted(set(re.findall(wrong, '\n'.join([head] + steps))))]
    pin = KIT.findall(text)
    if len(pin) != 1 or not re.fullmatch('[0-9a-f]{64}', pin[0]) or len(set(pin[0])) == 1:
        bad.append('the kit is not pinned by one hash')
    return bad


def compare(real, trial):
    """what the two have different beyond the named differences"""
    top, head, steps, _ = parts(real)
    trial = trial.replace(''.join(HASHED_TOO), HASHED_TOO[0])
    top2, head2, steps2, _ = parts(trial)
    bad = []
    if top != top2:
        bad.append('trigger, permissions or environment differ')
    head2 = head2.replace("matrix.draw }}, a)", "matrix.draw }})")

    def without_draws(h):
        return re.sub(r'\n        draw: \[[^\]]*\]', '', h)
    if without_draws(head) != without_draws(head2):
        bad.append('the heads of the battery job differ beyond its name and its draws')
    own = [title(s) for s in steps2[len(steps):]]
    if [t.split(' (')[0] for t in own] != ONLY_TRIAL:
        bad.append(f'after the steps of the real run the trial has {own}')
    if any('matlab-actions/' in s or './gate/' in s for s in steps2[len(steps):]):
        bad.append("one of the trial's own steps runs MATLAB")
    pins = [KIT.findall(t) for t in (real, trial)]
    if pins[0] == pins[1]:
        bad.append('both pin the same kit')
    for a, b in zip(steps, steps2):
        if KIT.sub('\n', a.rstrip('\n') + '\n') != KIT.sub('\n', as_real(b).rstrip('\n') + '\n'):
            bad.append(f'the step differs: {title(a)}')
    return bad


def check(root):
    flows = pathlib.Path(root) / '.github' / 'workflows'
    texts = {n: (flows / n).read_text(encoding='utf-8') for n in (REAL, TRIAL)}
    bad = [f'{n}: {b}' for n in texts for b in check_one(n, texts[n])]
    return bad + [f'{REAL} and {TRIAL}: {b}' for b in compare(texts[REAL], texts[TRIAL])]


if __name__ == '__main__':
    problems = check(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent)
    print('P213_WORKFLOWS_' + ('FAIL' if problems else 'OK'), *problems, sep='\n- ')
    sys.exit(1 if problems else 0)
