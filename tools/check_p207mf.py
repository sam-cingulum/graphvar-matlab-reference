#!/usr/bin/env python3
"""The four workflows of the P2-07d batteries, ref-p207m.yml, ref-p207f.yml, trial-p207mf.yml and words-p207mf.yml, held to their rules and to each
other. Python 3 stdlib; nothing is executed.

usage: check_p207mf.py [root]
exit 0 if every rule holds; a refusal is printed as "file: rule: what is wrong". Values that say "to be pinned" are listed; a run whose own P207_SEED or
P207_KIT (read from the environment) says so is refused.

start    a dispatch and nothing else starts it, it may only read, and MATLAB's environment is the harness's
env      the P207_ values: run, seed, draws, number of groups; words-p207mf.yml has the seeds of the other three
folders  every path in cases/ and results/ is in the file's own folder; in the rules below that folder and the file's name are written X
draws    the number of draws on each of two images, a failed draw doesn't stop the others, and the job's limit
order    the steps are those of ORDER, each once, and in the trial the step records after counts; MATLAB runs in no other step
steps    each step holds the lines of LINES, and has the condition and the limit that stand there
groups   every group has its three steps, the same text but for its number: is there one and is there time (200 minutes), MATLAB, digests; a group that
         wasn't started isn't folded
lists    inputs_sha256.txt and drivers_sha256.txt are each written once, in the step kit, before the first MATLAB step
script   no ${{ }} inside a script or a MATLAB command
same     a step that several workflows have is the same text in all of them
kit      gate-selftest.yml has the step that makes a kit of full size and compares its digest
verdict  the trial has the job that reads the draws of its run, whatever became of them, and no other file has a second job
words    nothing about results, no folder of a machine
"""
import os
import pathlib
import re
import sys

# run, folder, draws, groups
FLOWS = {'ref-p207m': ('m', 'p207m', 15, 24), 'ref-p207f': ('f', 'p207f', 15, 24), 'trial-p207mf': (None, 'p207mf-trial', 3, 24),
         'words-p207mf': ('${{ inputs.run }}', 'p207w', 4, 4)}
WORDS, TRIAL = 'words-p207mf', 'trial-p207mf'
TRIAL_SEED = 'trial'                      # the seed in tools/gen_p207mf_trial.py
NOT_YET = 'to be pinned'
HEX = re.compile('[0-9a-f]{64}')
ABOUT_RESULTS = re.compile(r'\b(?:expect|predict|forecast|model|mismatch|wrong|should be|certif|refuted|verified by)\w*|/home/|/Users/', re.I)
PERMISSIONS = ('permissions:\n  contents: read\nenv:\n  MKL_CBWR: COMPATIBLE\n  MKL_NUM_THREADS: "1"\n  OMP_NUM_THREADS: "1"\n')
INPUTS = ('on:\n  workflow_dispatch:\n    inputs:\n      run:\n        description: Which kit (m, f, or t for the trial)\n        type: choice\n        options: [m, f, t]\n'
          '        required: true\n      names:\n        description: Names of cases, with spaces between\n        type: string\n        required: true\n')
KINDS = [('First attempt only', 'attempt'), ('uses: actions/checkout@', 'checkout'), ('Approved CPU only', 'cpu'), ('Static check of the four', 'flows'),
         ('Make the inputs', 'kit'), ('Fetch and verify GraphVar', 'gv'), ('Fetch and verify BCT', 'bct'), ('Genuine MATLAB R2026b, gated (exact', 'open'),
         ('MEX symbol check', 'symcheck'), ("Build the probe's MEX", 'mex'), ('No MATLAB process left', 'reap'),
         ('Genuine MATLAB R2026b, gated (closing', 'close'), ('Every block has its counts', 'counts'), ('Every record is as', 'records'), ("Put the gate's two verdicts", 'hash'), ('Upload (', 'upload')]
BEFORE = ['attempt', 'checkout', 'cpu', 'flows', 'kit', 'gv', 'bct', 'open', 'symcheck', 'mex']
AFTER = ['reap', 'close', 'counts', 'hash', 'upload']
PROV = 'results/X/provenance'
RUNCMD = 'matlab-actions/run-command@bfa857648f4895aa98a446fe41c85e0788421ed5'
START = "addpath('gate'); graph_release_check(); rmpath('gate'); maxNumCompThreads(1); "
TEMP = "fullfile(getenv('RUNNER_TEMP'),"
APPROVED = "${{ steps.cpu.outputs.approved == 'true' }}"
OPENED = "${{ !cancelled() && steps.cpu.outputs.approved == 'true' && steps.setup.outcome == 'success' }}"
ALWAYS = "${{ always() && steps.cpu.outputs.approved == 'true' }}"
LISTED = "find . -type f -printf '%P\\n' | LC_ALL=C sort | xargs -r -d '\\n' sha256sum)"
STRICT = '          set -euo pipefail\n'
# step: (condition, limit in minutes, [lines, in this order])
LINES = {
    'attempt': (None, None, ['          test "$GITHUB_RUN_ATTEMPT" = 1\n', '          echo "P207_BEGAN=$(date +%s)" >> "$GITHUB_ENV"\n']),
    'checkout': (None, None, ['uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683\n        with:\n          persist-credentials: false\n']),
    'cpu': (None, None, ['id: cpu\n', '          rc=0\n          gate/cpu_guard.sh ' + PROV + '/cpu.txt 2> "$RUNNER_TEMP/cpu_guard_stderr.txt" || rc=$?\n',
                         'if [ "$rc" = 0 ]; then\n            echo "approved=true" >> "$GITHUB_OUTPUT"\n', 'elif [ "$rc" = 86 ]; then\n',
                         '| tee ' + PROV + '/refused.txt\n            echo "approved=false" >> "$GITHUB_OUTPUT"\n', '            exit "$rc"\n          fi\n']),
    'flows': (APPROVED, None, ['        run: python3 -I -B tools/check_p207mf.py .\n']),
    'kit': (APPROVED, 20, ['id: kit\n', STRICT, '          python3 -I -B MAKER cases/X',
                           '          (cd cases/X && ' + LISTED + ' | tee ' + PROV + '/inputs_sha256.txt\n',
                           '          sha256sum drivers/ref_p207d.m drivers/ref_p207mf.m probes/p207d/kp207d.c tools/fold_p207mf.py .github/workflows/X.yml | tee '
                           + PROV + '/drivers_sha256.txt\n',
                           '          sha256sum SCRIPTS | tee ' + PROV + '/generators_sha256.txt\n',
                           '          groups="$(sed -n \'s/^groups //p\' ' + PROV + '/kit.txt)"\n          test "$groups" -ge 1\n          test "$groups" -le "$P207_MOST"\n'
                           '          python3 -I -B tools/check_p207mf_static.py . cases/X\n          echo "P207_MADE=$groups" >> "$GITHUB_ENV"\n']),
    'gv': (APPROVED, None, ['        run: tools/fetch_graphvar.sh "$RUNNER_TEMP/gv"\n']),
    'bct': (APPROVED, None, ['        run: tools/fetch_bct.sh "$RUNNER_TEMP/bct"\n']),
    'open': (APPROVED, None, ['id: setup\n', '        uses: ./gate/open\n        with:\n          record: results/X/provenance/cpu.txt\n'
                              '          out: results/X/provenance/gate\n']),
    'symcheck': (OPENED, None, ['id: symcheck\n', STRICT + '          python3 -I -B tools/mex_symcheck.py --root "$(cat ' + PROV + '/gate/matlab_root.txt)" probes/p207d/kp207d.c ']),
    'mex': ("${{ !cancelled() && steps.setup.outcome == 'success' && steps.symcheck.outcome == 'success' }}", 15,
            ['        uses: ' + RUNCMD + '\n        with:\n          command: ' + START + "d = " + TEMP + "'p207dmex'); mkdir(d); "
             "mex('-R2018a','-silent','-outdir',d,'probes/p207d/kp207d.c','-lmwlapack','-lmwblas')\n"]),
    'reap': (ALWAYS, None, ['        run: python3 -I -B gate/matlab_reaper.py reap ' + PROV + '/matlab_orphans.tsv clean last || [ $? -eq 1 ]\n']),
    'close': (OPENED, None, ['        uses: ./gate/close\n        with:\n          out: results/X/provenance/gate\n']),
    'counts': (ALWAYS, None, [STRICT, '          while read -r b; do test -f "results/X/outputs/$b/fold.json" || { echo "block $b has none" >&2; exit 1; }; done '
                              '< cases/X/blocks.txt\n']),
    'records': (ALWAYS, None, [STRICT + '          python3 -I -B tools/trial_check_p207mf.py results/X | tee ' + PROV + '/trial_check.txt\n']),
    'hash': (ALWAYS, None, [STRICT + '          for f in gate_open.txt gate_close.txt; do\n            if [ -f "' + PROV + '/gate/$f" ]; then cp "' + PROV + '/gate/$f" "' + PROV
                            + '/$f"; fi\n          done\n          mkdir -p results/X/outputs\n          (cd results/X/outputs && ' + LISTED + ' > ' + PROV
                            + '/outputs_sha256.txt\n']),
    'upload': ("${{ always() && steps.cpu.outputs.approved != '' }}", None,
               ['        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02\n        with:\n          name: X-${{ matrix.os }}-draw'
                '${{ matrix.draw }}\n          path: results/X\n']),
}
PINNED = '          test "$(sha256sum < ' + PROV + '/inputs_sha256.txt)" = "$P207_KIT  -"\n'
NAMES = ('          printf \'%s\\n\' "$P207_NAMES" | tr -s \' ,\' \'\\n\\n\' > "$RUNNER_TEMP/names.txt"\n'
         '          if grep -Evx \'[mft][0-9]{4}|\' "$RUNNER_TEMP/names.txt"; then echo "not a name of a case" >&2; exit 1; fi\n'
         '          LC_ALL=C sort -u "$RUNNER_TEMP/names.txt" | sed \'/^$/d\' > ' + PROV + '/names.txt\n')
CHECKS = ' tools/check_p207mf.py tools/check_p207mf_static.py'
MAKER = {True: 'tools/gen_p207mf_trial.py', False: 'tools/gen_p207mf.py "$P207_RUN" "$P207_SEED" "$P207_DRAWS"'}      # by: is it the trial
SCRIPTS = {True: 'tools/gen_p207mf_trial.py tools/gen_p207mf.py tools/draws_p207t.json' + CHECKS + ' tools/trial_check_p207mf.py tools/TRIAL_EXPECT_P207MF.json',
           False: 'tools/gen_p207mf.py "$P207_DRAWS"' + CHECKS}
SELFTEST = '''\
        run: |
          set -euo pipefail
          python3 -I -B tools/gen_p207mf.py m kitcheck tools/draws_p207k.json "$RUNNER_TEMP/p207mf-kit" | tee "$RUNNER_TEMP/p207mf-kit.txt"
          grep -Fqx "kit $KIT" "$RUNNER_TEMP/p207mf-kit.txt"
          rm -rf "${RUNNER_TEMP:?}/p207mf-kit"
'''
VERDICT = '''\
verdict:
    needs: battery
    if: ${{ always() }}
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    permissions:
      contents: read
      actions: read
    steps:
      - name: First attempt only
        run: test "$GITHUB_RUN_ATTEMPT" = 1
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683
        with:
          persist-credentials: false
      - name: Fetch this run's draws (this repository's own run API)
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          set -euo pipefail
          v="$RUNNER_TEMP/verdict"
          mkdir -p "$v"
          gh api --paginate "repos/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID/artifacts?per_page=100" \\
            --jq '.artifacts[] | select(.name | test("^X-ubuntu-2[24][.]04-draw[1-3]$")) | [.id, .name, .digest] | @tsv' > "$v/artifacts.tsv"
          while IFS=$'\\t' read -r id name digest; do
            gh api "repos/$GITHUB_REPOSITORY/actions/artifacts/$id/zip" > "$v/$name.zip"
          done < "$v/artifacts.tsv"
          cat "$v/artifacts.tsv"
      - name: Verdict (each archive's bytes are compared with the provider's digest before they are read)
        if: ${{ always() }}
        env:
          BATTERY_RESULT: ${{ needs.battery.result }}
        run: |
          set -euo pipefail
          mkdir -p "$RUNNER_TEMP/verdict"
          python3 -I -B tools/trial_check_p207mf.py verdict "$RUNNER_TEMP/verdict" "$BATTERY_RESULT" | tee "$RUNNER_TEMP/verdict/verdict.txt"
      - name: Upload the verdict
        if: ${{ always() }}
        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02
        with:
          name: X-verdict
          path: ${{ runner.temp }}/verdict/verdict.txt
          if-no-files-found: error
'''
# the three steps of group K; G is the number with two digits
GROUP = {
    't': (OPENED, None, ['id: tG\n', STRICT + '          spent=$(( $(date +%s) - P207_BEGAN ))\n          go=no\n'
                         '          if [ K -le "$P207_MADE" ] && [ "$spent" -lt 12000 ]; then go=yes; fi\n'
                         "          printf 'G\\t%s\\t%s\\n' \"$go\" \"$spent\" | tee -a " + PROV + '/groups.tsv\n          echo "go=$go" >> "$GITHUB_OUTPUT"\n']),
    'g': ("${{ !cancelled() && steps.tG.outputs.go == 'yes' }}", 20,
          ['id: gG\n', '        uses: ' + RUNCMD + '\n        with:\n          command: ' + START + "addpath('drivers'); ref_p207mf(" + TEMP + "'bct','2019_03_03_BCT'), " + TEMP
           + "'gv','GraphVar_2.03a'), " + TEMP + "'p207dmex'), 'cases/X', 'results/X/outputs', 'results/X/provenance', K)\n"]),
    'f': ("${{ !cancelled() && (steps.gG.outcome == 'success' || steps.gG.outcome == 'failure') }}", 10,
          ['id: fG\n', STRICT + '          rc=0\n          python3 -I -B gate/matlab_reaper.py reap ' + PROV + '/matlab_orphans.tsv clean gG || rc=$?\n          test "$rc" -le 1\n'
           '          python3 -I -B tools/fold_p207mf.py cases/X results/X/outputs K ${P207_FOLD:+"$P207_FOLD"}\n']),
}


def split(text):
    """(trigger and permissions, [(name, value) of P207_], head of the battery job, its steps, {name: text} of the other jobs)"""
    top, body = text.split('\njobs:\n', 1)
    top = top[re.search(r'(?m)^on:', top).start():] + '\n'
    env = re.findall(r'(?m)^  P207_(\w+): "([^"\n]*)"\n', top)
    top = re.sub(r'(?m)^  P207_\w+: "[^"\n]*"\n', '', top)
    jobs = re.split(r'(?m)^  (?=[A-Za-z0-9_-]+:\n)', body)
    head, steps = jobs[1].split('\n    steps:\n', 1)
    return top, env, head, re.split(r'(?m)^      - ', steps)[1:], {re.match(r'[\w-]+', j)[0]: j for j in jobs[2:]}


def title(step):
    m = re.search(r'(?:^|\n        )name: "?([^"\n]*)', step)
    return m[1] if m and not step.startswith('uses:') else step.split('\n')[0]


def kind(step):
    m = re.match(r'id: ([tgf]\d\d)\n', step)
    return m[1] if m else next((k for start, k in KINDS if title(step).startswith(start)), None)


def check_step(step, rule, bad, what):
    cond, limit, lines = rule
    got = re.findall(r'(?m)^        if: (.*)$', step), [int(x) for x in re.findall(r'(?m)^        timeout-minutes: (\d+)$', step)]
    if got[0] != ([cond] if cond else []):
        bad(what, 'another condition: %s' % got[0])
    if got[1] != ([limit] if limit else []):
        bad(what, 'another limit: %s' % got[1])
    at = 0
    for line in lines:
        k = step.find(line, at)
        if k < 0 or step.count(line) != 1:
            bad(what, 'not once, or not in its place: %s' % line.strip().split('\n')[0][:120])
        else:
            at = k + len(line)
    if 'continue-on-error' in step:
        bad(what, 'a failure is hidden')


def check_env(flow, env, seeds, bad):
    run, _, _, groups = FLOWS[flow]
    want = [] if flow == TRIAL else [('RUN', run), ('SEED', None), ('DRAWS', 'tools/draws_p207%s.json' % run)]
    want += [('NAMES', '${{ inputs.names }}'), ('FOLD', 'all')] if flow == WORDS else [('KIT', None), ('FOLD', '')]
    want += [('MOST', str(groups))]
    if [k for k, _ in env] != [k for k, _ in want] or any(b is not None and a != b for (_, a), (_, b) in zip(env, want)):
        bad('env', 'the P207_ values are %s' % env)
        return
    env = dict(env)
    if flow == WORDS:
        if env['SEED'] != "${{ inputs.run == 'm' && '%s' || inputs.run == 'f' && '%s' || '%s' }}" % tuple(seeds):
            bad('env', "the seeds aren't those of the three runs")
    elif not (HEX.fullmatch(env['KIT']) and len(set(env['KIT'])) > 1 or env['KIT'] == NOT_YET) or '/' in env.get('SEED', 'x') or not env.get('SEED', 'x'):
        bad('env', 'the seed or the digest of the kit is no seed or no digest')


def check_one(flow, text, seeds, bad):
    """returns {kind: step} if the order is right"""
    _, own, draws, groups = FLOWS[flow]
    for m in sorted(set(re.findall(r'\b(?:cases|results)/([A-Za-z0-9_.-]*)', text)) - {own}):
        bad('folders', 'a path in the folder %r' % m)
    text = re.sub(r'\b(cases|results)/%s(?![A-Za-z0-9_.-])' % own, r'\1/X', text).replace(flow, 'X')
    top, env, head, steps, others = split(text)
    if top != (INPUTS if flow == WORDS else 'on: workflow_dispatch\n') + PERMISSIONS:
        bad('start', 'trigger, permissions or environment are others')
    check_env(flow, env, seeds, bad)
    if head != ('battery:\n    name: battery (${{ matrix.os }}, ${{ matrix.draw }})\n    strategy:\n      fail-fast: false\n      matrix:\n        os: [ubuntu-22.04, ubuntu-24.04]\n'
                '        draw: [%s]\n    runs-on: ${{ matrix.os }}\n    timeout-minutes: 240' % ', '.join(str(k + 1) for k in range(draws))):
        bad('draws', 'not %d draws on each image that run on their own, or another limit of the job' % draws)
    for m in sorted({m[0] for m in ABOUT_RESULTS.finditer(text)}):
        bad('words', 'the text holds: %s' % m)
    if others != ({'verdict': VERDICT} if flow == TRIAL else {}):
        bad('verdict', 'the other jobs are %s, or the text of the verdict is another one' % sorted(others))
    after = [y for x in AFTER for y in ([x, 'records'] if x == 'counts' and flow == TRIAL else [x])]
    order = BEFORE + ['%s%02d' % (x, k + 1) for k in range(groups) for x in 'tgf'] + after
    if [kind(s) for s in steps] != order:
        bad('order', 'the steps are %s' % [kind(s) or title(s) for s in steps])
        return {}
    S = dict(zip(order, steps))
    for k in BEFORE + after:
        cond, limit, lines = LINES[k]
        lines = [x.replace('MAKER', MAKER[flow == TRIAL]).replace('SCRIPTS', SCRIPTS[flow == TRIAL]) for x in lines]
        check_step(S[k], (cond, limit, lines), bad, 'steps, ' + k)
    end = ' ' + PROV + '/names.txt' if flow == WORDS else ''
    if S['kit'].count(' cases/X' + end + ' | tee ' + PROV + '/kit.txt\n') != 1 or (NAMES in S['kit'], PINNED in S['kit']) != (flow == WORDS, flow != WORDS):
        bad('steps, kit', "the kit isn't compared with its pin, or the names aren't checked")
    for g in range(1, groups + 1):
        for x, (cond, limit, lines) in GROUP.items():
            f = lambda s: re.sub(r'(?<=[tgf])G\b|\bG(?=\\t)', '%02d' % g, re.sub(r'\bK\b', str(g), s))
            check_step(S['%s%02d' % (x, g)], (f(cond), limit, [f(s) for s in lines]), bad, 'groups, %s%02d' % (x, g))
    for name in ('inputs', 'drivers'):
        got = [k for k, s in S.items() for _ in range(s.count('%s_sha256.txt' % name)) if not (k == 'kit' and name == 'inputs')]
        if name == 'inputs' and (got or S['kit'].count('| tee ' + PROV + '/inputs_sha256.txt\n') != 1) or name == 'drivers' and got != ['kit']:
            bad('lists', '%s_sha256.txt is written elsewhere too, or not at all' % name)
    for k, s in S.items():
        if k not in ('open', 'close', 'upload') and '${{' in re.sub(r'(?m)^        if: .*$|^          DRAW: .*$', '', s):
            bad('script', 'a value of GitHub stands in the text of the step %s' % k)
        if ('matlab-actions/' in s or './gate/' in s) != (k in ('open', 'mex', 'close') or k[0] == 'g' and k != 'gv'):
            bad('order', 'MATLAB runs in %s, or not where it must' % k)
    return S


def check(root):
    """([(file, rule, what is wrong)], [values that are to be pinned])"""
    found, flows = [], pathlib.Path(root) / '.github' / 'workflows'
    texts = {n: (flows / (n + '.yml')).read_text(encoding='utf-8') for n in FLOWS}
    envs = {n: dict(split(t)[1]) for n, t in texts.items()}
    seeds = [envs[n].get('SEED') for n in ('ref-p207m', 'ref-p207f')] + [TRIAL_SEED]
    steps = {n: check_one(n, t, seeds, lambda rule, what, n=n: found.append((n + '.yml', rule, what))) for n, t in texts.items()}
    first = steps['ref-p207m']
    for n, S in steps.items():
        for k, s in S.items():
            if first and s != first.get(k) and not (n in (WORDS, TRIAL) and k == 'kit' or n == TRIAL and k == 'records'):
                found.append((n + '.yml', 'same', "the step %s isn't that of ref-p207m.yml" % k))
    if len(set(seeds)) != 3:
        found.append(('all', 'env', 'two runs have the same seed'))
    test = (flows / 'gate-selftest.yml').read_text(encoding='utf-8')
    if test.count(SELFTEST) != 1 or not re.search(r'\n        env:\n          KIT: "[0-9a-f]{64}"\n$', test.split(SELFTEST)[0]):
        found.append(('gate-selftest.yml', 'kit', 'the kit of full size is made in another way, or not at all'))
    pins = [envs[n].get('KIT') for n in FLOWS if n != WORDS]
    if len({p for p in pins if p != NOT_YET}) != len([p for p in pins if p != NOT_YET]):
        found.append(('all', 'env', 'two runs pin the same kit'))
    return found, ['%s.yml: P207_%s' % (n, k) for n, e in envs.items() for k, v in e.items() if NOT_YET in v]


if __name__ == '__main__':
    problems, later = check(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent)
    for k in ('P207_SEED', 'P207_KIT'):
        if NOT_YET in os.environ.get(k, ''):
            problems.append(('this run', 'env', '%s is still to be pinned' % k))
    print('P207MF_WORKFLOWS_' + ('FAIL' if problems else 'OK'), *(': '.join(p) for p in problems), sep='\n- ')
    print(*('to be pinned: ' + x for x in later), sep='\n')
    sys.exit(1 if problems else 0)
