# G3 kit generator (H8)

`make_input.py` writes the whole-job graph firstblind's kit (P2-11 v0.2 section 3). Pure Python, synthetic only, no
patient data, no libm in any word. `python3 -I -B firstblind/g3/make_input.py --seed N --profile g3|timing|dev
--label SEED|SMOKE_SEED|TIMING_SEED|dev1 --out DIR [--outcomes FILE]`. The seed is required and has no default.
`python3 -I -B firstblind/g3/test_make_input.py -v` is its self-test (about 40 s).

| Profile | What | Sets |
|---|---|---|
| `g3` | the firstblind's kit (also the kit smoke's, on `SMOKE_SEED`) | the real sizes: X268, X379, X64, NZ, D268, D64, P64, P268, N24 |
| `timing` | the timing smoke's kit: `g3` plus the part `fn` and its 18 `fn_calls` | the real sizes |
| `dev` | a miniature of the same job table, for the driver's development and the tests; not for any certification | n = 14 to 34 |

## Files written

- `jobs.json`: `schema g3-jobs-1`, `menu` (129 rows), `sets`, `jobs` (199: F1 2, F2 1, F3 2, F4 3, F5 3, F6 1, F7 1, F8 2,
  F9 8, F9b 5, F10 8, F11 14, F12 119, F13 5, F14 25), `parts`, `fn_calls` (timing and dev only), `contracts`.
- `expect.json`: per job `class` (`finish`, `prefix`, `engine-refusal`, or `open`), `stop_at`, `k`, `k_prime` (registered
  from the job's own fields for a job that finishes), and per item the arm; arm E pairs carry `item_e_min` 1 (K8).
  An `open` class is a job whose outcome the random networks' values decide (normalisation: F10 small, F12, F13); it is
  registered from the timing smoke's outcomes with `--outcomes` (`TIMING_OUTCOMES.json`: `{job id: {class, identifier, dialog,
  k, k_prime}}`), never from its words; `g3_outcomes.py` refuses a registered id the kit does not have, an unknown class and an empty entry. The freeze needs none left open (contract_check, E3).
- `sets/<set>.json`, one per set, each loaded with `jsondecode`: `{"name", "n", "nwin", "order": [subject names],
  "subjects": {"s01": {"R": [matrix per window], "P": matrix or null}, ...}}`, a matrix `{"size": [r, c], "hex": [16-hex
  binary64 words, column major]}`. A static subject has one window. The driver writes subject `s01` of set `X64` as
  `X64_s01.mat` with the matrix field `R` (a square matrix, or a 1 x nwin cell of them for a dynamic set) and `PValMatrix`
  where `P` is set (the `file` of `jobs.json` sets, P2-10 section 1.3).
- `MANIFEST.txt`: `sha256  path` for every file.

## Choices this file makes (the spec leaves them open)

- `jobs.json` items of an engine-only job may carry `pos: null` (an id asked on a list that does not offer it).
- A job's graph facts are in `contracts.graphs`, keyed `set|s<subject>|w<window>|t<type>|<threshold text>|r<rule>|
  <binary|weighted>|<mask id or ->`; `contracts.jobs[job id]` lists the keys the job sends. A fact is `symmetric`,
  `n_edges` (nonzero entries of the upper triangle), `min_abs_nonzero` (a hex word), `connected`, `diameter` (binary
  graphs of jobs with binary items; K2), `n` (after the region mask). `contracts.si1_nanprod` is 0 for each SI1 job
  by K7's derivation (a symmetric input has no NaN-product pair); the generator refuses an asymmetric one.
- `fn_calls` use `X64`, subject 1, proportional `0.30`; a weighted call receives the weight rule 1 matrix (absolute
  values), so the 18 calls meet K1 to K6.
- G3's atlases have no pure-noise regions, so every proportional cut keeps its graph connected; where a job runs random
  networks or small-worldness the generator checks that, and raises a proportional threshold to the smallest 0.01 step that
  connects every subject (`contracts.raised`) rather than failing the freeze.
- `menu_arm_table.tsv` is graphvar-spec `models/p211_arm_table.tsv` (v0.2) verbatim; the generator refuses any other file.

## The run tools (H9, H10)

| File | What it is |
|---|---|
| `.github/workflows/ref-g3-timing.yml` | the timing smoke (not scored): profile `timing` (the g3 kit plus the part `fn`), label `TIMING_SEED`, 60 draws per OS (run 50319345983 refused 9 of 24 draws for their CPU and run 50356364567 approved 14 of 40 on 24.04; `register` needs at least 12 approved draws per OS, and at a 35% yield 60 draws give fewer than 12 about once in 270 runs, 40 draws once in 5), every part twice (clean, probed) through the paired session. Seed and manifest are `firstblind/g3-timing/SEED` and `MANIFEST.txt` (change both together; the gate self-test rebuilds the kit and compares). Leaves, per draw: `timing/outcomes.tsv` (each job's outcome against `expect.json`), `timing/observed.tsv` (per job: outcome, identifier, counts, dialog titles, `item_e` totals, SI1 NaN counts; no word), `timing/steps.tsv`, `timing/matlab_orphans.tsv` (see below), and the clean run's `g3_*.jsonl` without blobs as `records-<os>-<draw>` (disclosed-seed data) |
| `.github/workflows/ref-g3-firstblind.yml` | the kit smoke (`kit = smoke`, `firstblind/g3/SMOKE`, label `SMOKE_SEED`) and G3 itself (`kit = holdout`, `firstblind/g3/HOLDOUT`, label `SEED`); main only, attempt 1 only; matrix jobs `reference (<os>, <draw>)`, records `draw-<os>-<draw>-a1`, words `words-<os>-<draw>-a1-<k>`; the verdict job is `gate/run_verdict.py` plus `words.py check-sizes` |
| `words.py` | `plan`, `kit-txt`, `pack` (the clean run's `results/g3`, bytes unchanged, into parts of at most 1.4e9 bytes with `words/manifest.tsv`), `check-tree` and `pack` (with the kit: also refuse a `g3_<part>.jsonl` of a part the kit does not run), `check-parts` (the kit's RUNNABLE parts, those with at least one matlab job, and their timeouts equal the workflow's steps), `steps` (writes `timing/steps.tsv`), `check-sizes`; `STEPS` is the table of the 20 steps (and `fn`) with the paired session's step names and timeouts, `budget` prints the timeout arithmetic. F14 is all engine-only (the driver skips it): it has no step and no file |
| `g3_outcomes.py` | each job's outcome, read from its record (`RETURNED`, `REFUSED:<identifier>`, `MISSING`, ...), as the table `gate/run_verdict.py --outcomes` judges. The timing profile may expect `ANY` (never accepting EMPTY); the kit smoke and the holdout have NO `ANY`: every matlab job has an exact outcome, from `expect.json` or from `TIMING_OUTCOMES.json` (`--registered`, required), and a job without one is an error. `check` (before any MATLAB step), `plan` (the timing run's draw record: run, head sha, each draw's CPU, gate line and `observed.tsv` sha256, from the provider's listings and digest-checked archives; the timing workflow uploads it as `timing-plan-a<attempt>`) and `register` (writes `TIMING_OUTCOMES.json`, and `TIMING_RUN.json` beside it with the run id, head sha, the approved draws and each `observed.tsv` sha256, from that record and exactly one `observed.tsv` per approved draw, named `<os>/<draw>=FILE`: at least 12 approved draws per OS, no missing, extra or repeated draw or file, each file the sha256 the record holds; a lost draw or any job whose outcome, identifier or dialog differs between draws refuses, listing it, and writes nothing) |
| `g3_rederive.py` | `g3_rederive.py RUN ATTEMPT [--registered DIR]`: re-derives the timing smoke's registration from the run API by run id (the run must be a run of `ref-g3-timing.yml`; jobs, artifact listing and every draw-record archive through `gh api`, each call tried 3 times, 10 s and 30 s apart, into a temporary name that is moved into place only on success), judges the run as the timing workflow's verdict job does (`RUN_VERDICT_PASS` needed), runs `plan`, rebuilds the kit from `firstblind/g3-timing/SEED` (MANIFEST must equal the committed one), takes each approved draw's `timing/observed.tsv` from its digest-checked archive and runs `register` into a scratch folder. It requires both outputs to be byte-identical to `TIMING_OUTCOMES.json` and `TIMING_RUN.json` under `--registered` (default: the committed pair; the private repository's copies by naming their folder), the plan's head sha to equal `TIMING_RUN.json`'s, and prints every sha256. `REDERIVE_PASS` or `REDERIVE_FAIL: <why>` (exit 1; every refusal, including a kit file `register` cannot read, ends as `REDERIVE_FAIL`, never a traceback). The scratch folder is `--work DIR` (kept) or, by default, a new folder under the current directory that is deleted afterwards; it never defaults to `$TMPDIR` or `/tmp` (RAM on the CI and development machines), so run it from a folder on disk or pass `--work`. `register` refuses an `observed.tsv` that lists a job id twice. Needs `GH_TOKEN` |
| `test_words.py`, `test_g3_outcomes.py`, `test_g3_rederive.py`, `test_workflow.py` | tests; the gate self-test runs them and the plan job of the firstblind workflow runs the first two |

- One step per part of the kit, except `inj`: the driver writes the `env` and the `inj` records in one run of the part `env`
  (`g3_env.jsonl`; `ref_g3.m` has no code for a part `inj`, which would write nothing and fail `G3:nothing_returned`), so the
  step `env` stands for both. The kit budgets 90 minutes for them together (`timeout_s` 30 + 60), the step has 150 (`words.py` `ENV_STEP_MINUTES`; run 50319345983's env took 110 minutes and hit the old 90). `check-parts` still requires the kit's env + inj to be 90 (`KIT_STEP_MINUTES`) and every other step's timeout to equal the kit's, so `make_input.py` (pinned by the private repository) and the kits' manifests are unchanged. The paired session wants step names `^[a-z][a-z0-9_]{0,31}$`, so `F10-268` runs as session step `f10_268`
  and the driver gets the part's own name (`g3_step('clean', 'F10-268')`). A step's `timeout-minutes` is the kit's `timeout_s`
  for the part divided by 60.
- The driver's scratch folder (`G3_WORK`) is `$RUNNER_TEMP/g3work`, outside `results/g3`. After the clean run
  `words.py check-tree results/g3` refuses anything but `g3_<part>.jsonl` and `blobs/<name>.bin`; if it fails the probed run
  does not start. It also reads every blob name the records carry: each must begin with its record's case (the job id) and `__`,
  be named once in the whole tree, and have its file. The driver writes the same way (`g3_record.m`: a blob is named
  `<job id>__<file>__<variable>.bin`, and a name written twice in a part stops the run, `g3:record:blob_twice`). The kit smoke
  of 20 Dec named a stored variable's blob after its file alone, so three jobs overwrote each other's words.
- `timing/steps.tsv` (first line `g3-steps-v1`, then `<part><TAB><outcome><TAB><timed_out>` for each part in `STEPS` order; the
  outcome is that clean step's `success`, `failure`, `cancelled` or `skipped`, and `timed_out` is 1 for `cancelled`) is in every
  approved draw's record. The private scorer reads only the outcome (a step timeout most likely ends as `failure`, a manual cancel looks like a
  timeout: `timed_out` is informational): jobs absent from a part whose step did not succeed, and any step that did not succeed,
  make the draw INCONCLUSIVE, not an engine failure.
- The kit smoke and the holdout REQUIRE `firstblind/g3/TIMING_OUTCOMES.json` (a byte copy of the private repository's registered
  timing outcomes: the private kit is built with them, and `MANIFEST.txt` covers `expect.json`) and `firstblind/g3/TIMING_RUN.json`
  (the timing run that registered them: run id, head sha, at least 12 approved draws per OS with their `observed.tsv` sha256, and
  the sha256 of `TIMING_OUTCOMES.json` itself); the workflow refuses without them and runs `g3_outcomes.py check` before any MATLAB step. Both are the timing smoke 4 registration (run 50442457964, head b153b212, 37 approved draws, 133 jobs); its verdict job died on a GitHub API 504, so they were re-derived off-runner, and `g3_rederive.py 50442457964 1` re-derives them again, byte for byte, from the run's own API data. The verdict job's fetch step (both G3 workflows) now tries each `gh api` call 3 times, 10 s and 30 s apart. `SMOKE` and `HOLDOUT` are not committed here: they carry the
  manifest of the outcomes-built kit, which exists only after the timing smoke.
- **The registration is timing-seed evidence (lead ruling E3).** `TIMING_OUTCOMES.json` records what the jobs the random networks
  decide did on the timing smoke's own kit (its seed, `firstblind/g3-timing/SEED`). On another seed the same job can come out
  differently (the 9-seed census: of the 128 open jobs, 126 are identical on every seed; F12-B-C18 stops on the timing seed only and
  F12-W-M60 on seed 5 only), so the registration is exact for that seed and for nothing else. The harness never compares a registered
  dialog or k, k' (only RETURNED or REFUSED:<identifier>, and a registered prefix without an identifier is RETURNED); the private
  repository's forecast check holds the other seeds to a valid class.
- **R29 (P2-11 section 8 ruling 3).** `make_input.py` tags every job that holds M76 or M77 `R29`: a value-dependent
  `MATLAB:badsubscript` there is outside the claim. At the kit smoke and the holdout (profile g3, exact outcomes) such a job's
  expectation is `RETURNED|REFUSED:MATLAB:badsubscript` when its exact outcome is RETURNED or `REFUSED:MATLAB:badsubscript`
  (F14p-row26 is one: registered `REFUSED:MATLAB:badsubscript`, so it also accepts a return), and `gate/run_verdict.py` passes
  that token for a RETURNED case and for a case REFUSED with exactly `MATLAB:badsubscript`, nothing else (another identifier, EMPTY,
  MISSING, UNEXPECTED, DUPLICATE and UNREADABLE fail). Any other token, `ANY` and the exact `RETURNED` / `REFUSED:<identifier>`
  judge as before, the timing profile never takes it, and F14p-row37 (`MATLAB:math:mustBeReal`) stays exact. G1 and G2 are untouched.
- H10: the public kit's pins (`PUBLIC.sha256` in the private repository) are the sha256 of `make_input.py` and
  `menu_arm_table.tsv` here (unchanged by this work); `gate/pins.tsv` is unchanged.

## No MATLAB process outlives its step; the budget (both workflows)

- `gate/matlab_reaper.py` brackets every MATLAB step, clean and probed. A step before it (`pre_<id>`, `check`) asserts that no
  process named `MATLAB` or `matlab` is running (it waits up to 20 s for one that is still exiting), and the MATLAB step runs only
  if that passed. A step after it (`post_<id>`, `reap`, `always()`, so also after a failure or a timeout) finds every MATLAB process
  still running, sends TERM, waits 10 s, sends KILL to what is left, and fails the job if it found any (the probed run then does not
  start, like after any failed clean step). Before it signals anything, `reap` waits up to 20 s for a MATLAB that is still exiting
  normally to leave by itself: one that left is not recorded and does not fail the step. It signals only inside GitHub Actions and
  reads `comm`, never a command line.
- The census: after `gate/open` (step id `setup`) a `reap` with role `gate` and step `open` (`gate_open`, `always()` and approved)
  records and kills whatever the gate's probes left behind. It fails the job only when something survives KILL (exit 2); exit 1
  (found, gone) is recorded and does not fail. `check` never takes role `gate`.
  `matlab_reaper.py` never uses exit 1 for its own failures: usage, a refusal (bad role or step, `GITHUB_ACTIONS` not true, a
  malformed log) and any unexpected exception end with exit 3 (message or traceback on stderr), so `|| [ $? -eq 1 ]` accepts only
  "found and gone". The module is also kept free of Python 3.12-only syntax (ubuntu-22.04 runs 3.10); a test checks it.
- `results/session/timing/matlab_orphans.tsv` (first line `matlab-orphans-v1`; one line per process found:
  `phase  role  step  pid  comm  kill_needed  result`, phase `before` or `after`, role `clean`, `probed` or `gate`, result `present`, `terminated`, `killed` or
  `survived`) is uploaded with the timing records, is a member of the draw record and of the run verdict, and is in
  `g3_outcomes.TIMING_MEMBERS`. It exists only if a process was found.
- `timing/steps.tsv` keeps the scorer's format exactly (3 columns, the four outcomes, `timed_out` 1 only for `cancelled`). The one
  change: a clean step that GitHub reports as `success` but that left a process behind (an `after` line of the clean role in
  `matlab_orphans.tsv`) is written as `failure` (`words.py steps ... --orphans results/session/timing/matlab_orphans.tsv`). A step
  that did not succeed keeps its own outcome. The scorer then treats that part as a step that did not succeed (INCONCLUSIVE, not an
  engine failure); the process itself is in `matlab_orphans.tsv`.
- Budget: the job `timeout-minutes` is 360, the most GitHub-hosted runners allow (was 330). The step `Timeout arithmetic (recorded)`
  writes `words.py budget` to `results/session/budget.txt`: the step timeouts sum to 525 minutes per run for G3 (555 with `fn` for
  the timing smoke), 1,050 (1,110) for clean plus probed, against 360. The step timeouts are ceilings, not an estimate: the job
  fits only while the steps' actual times stay below them. A draw that hits the 360-minute cap is a measured result, not a harness fault.
