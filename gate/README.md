# The gate: one pinned MATLAB build for every graph run

Added 15 Dec 2026. Until then this harness only recorded the `libmwmathspec.so` hash and checked the CPU with a
prefix regex. On 15 Dec the hosted runner's setup-matlab began installing a newer R2026b update, which the CPM
harness's enforced pin caught. An ungated graph run would have used that build without anything in the run
saying so.

`gate/pins.tsv` is the one pins file. A gated job refuses before its battery runs unless all of the
following hold, and its closing step fails the job if anything changed.

## What a gated job enforces (it refuses otherwise)

| When | Check | Where |
|---|---|---|
| first step after checkout | CPU model is exactly `AMD EPYC 7763` or `AMD EPYC 9V45` (plus plain words), one model only; exit 86 | `cpu_guard.sh` (workflow step, again in `open`) |
| `open`, before MATLAB | pins file well formed; vendored CPM files are the recorded bytes; their own pin constants equal the pins file; `MKL_NUM_THREADS=1`, `OMP_NUM_THREADS=1`, `MKL_CBWR=COMPATIBLE`, no `MKL_VERBOSE`/`MKL_DYNAMIC`/`LD_PRELOAD` and similar | `pins.py check` |
| `open` | MATLAB installed by `matlab-actions/setup-matlab@f9e43010…` with `release: R2026bU1` (the exact update; plain `R2026b` installs the latest one) | `open/action.yml` |
| `open`, before MATLAB | one MATLAB install under the toolcache; `matlab` on PATH is that install's; `sha256sum -c` of `bin/glnxa64/MATLAB`, `libmwmathspec.so`, `libmwlapack.so`, `libmwblas.so`, `mkl.so`; `mkl.so` size 59532072; `sha256sum -c` of the setup-matlab and run-command bundles and run-matlab-command helper; the job environment again; exit 87 | `enforce_pins.sh` |
| `open`, before MATLAB | a process that is not MATLAB loads the pinned `mkl.so` and its getters read back two environments correctly (CPM no-MATLAB ABI preflight) | `vendor/preflight.sh`, `vendor/preflight_check.py` |
| `open`, MATLAB session 1 | `version()` is the pinned text; `maxNumCompThreads` 1; no shadowed built-ins; fixed BLAS/LAPACK warm-up; CPM in-process MKL probe (MEX) on the loaded `mkl.so`: thread getters 1, `MKL_CBWR_Get` BRANCH and ALL = AUTO (2), pinned MKL version string, one mapped provider | `graph_effective_gate.m`, `vendor/mkl_probe.c`, `vendor/check_effective_mkl.m` |
| `open`, MATLAB session 1 | after the MKL probe, the CPM wrapper-target probe (MEX, read only): follows `dgemm_`/`ddot_` in `libmwblas.so` and `dgeqrf_`/`dpotrf_` in `libmwlapack.so` through their machine-code dispatch chain (MATLAB's shape is `mov GOT(<name>vector)(%rip),%rax; jmp *(%rax)`) to the code they reach | `graph_effective_gate.m`, `vendor/wrapper_target.c` |
| `open`, after session 1 | the probe record judged by the CPM validator with the pins-file pin: in-process SHA-256 and size of `mkl.so` equal the pin, before and after the queries; the file on disk still those bytes | `pins.py open`, `vendor/hash_loaded.py` |
| `open`, after session 1 | **backend rule `WRAPPER_TO_PROVIDER`** (Sam's CPM rule of 30 Nov 2026, as CPM V1433 `verify_effective.py` enforces it): the provider handle's four entry points are executable code of the qualified `mkl.so`; the global ones are MATLAB's `libmwblas.so`/`libmwlapack.so` under the MATLAB root; the CPM reader proves all four wrappers reach that `mkl.so` (path, device:inode, size, in-process SHA-256); the wrapper files the record names are the files on disk, and those are the pinned bytes. The verdict line is `gate/wrapper_target_open.txt` | `pins.py open`, `vendor/wrapper_target.py` |
| every battery session | first thing in the command: `version()` is the pinned text (then `rmpath`; nothing numeric runs) | `graph_release_check.m` |
| `close`, after the last battery step | `sha256sum -c` of the five MATLAB files again; MATLAB session 2 repeats session 1; both sessions report the same release, BLAS and LAPACK strings, root, provider and dynamic flag; equal warm-up words (42,085 binary64); the CPM validator on both probes together; `WRAPPER_TO_PROVIDER` on both sessions' wrapper records, which must also be equal chains (every hop, slot, vector, target and export) and equal wrapper identities. The verdict line is `gate/wrapper_target.txt` | `close/action.yml`, `pins.py close` |

Every action is pinned by full SHA: checkout `11bd7190…`, setup-matlab `f9e43010…`, run-command `bfa85764…`,
upload-artifact `ea165f8d…` (the CPM harness's pins; the graph runs of 26-28 Nov resolved the same setup-matlab,
run-command and upload-artifact SHAs from their tags).

## What is recorded only

- `lscpu`, `uname -a`, run id, attempt, commit: `<results>/gate/cpu.txt`, plus the approved model in the workflow's `cpu.txt`.
- The SHA-256 of all five pinned MATLAB files and of the `matlab` launcher, appended to the workflow's `cpu.txt` (the old
  "Record MathWorks binary provenance" line, extended).
- `VersionInfo.xml` fields, the MATLAB root and the workflow environment: `gate/binaries.txt`.
- `version('-blas')`, `version('-lapack')`, `getenv('MKL_NUM_THREADS')` (MATLAB clears it; the in-process getters are the
  proof), the dynamic flag: `gate/session_before.json`, `gate/session_after.json`.
- The CPM validator's own `OWNS_ALL` backend verdict (`backend_record` in `gate_open.txt`/`gate_close.txt`). MATLAB's
  wrappers own the global names, so it is expected to read `BACKEND_UNPROVEN`; the enforced rule is `WRAPPER_TO_PROVIDER`.
- A static look at the two wrapper libraries before MATLAB starts (`readelf`, `objdump`; CPM `wrapper_static.sh`):
  `gate/wrapper-static.txt`. No verdict reads it.
- The ABI preflight files: `gate/abi/`.

## Limits

- In the gated reference workflows without paired runs, the MKL and wrapper-target probes run in their own MATLAB
  sessions, one just before and one just after the battery. They are launched like the battery's sessions and enforce
  the same pins, but they are not the battery's process. Only the release check runs inside the battery's own
  sessions. The lead accepted this for **reference batteries** only (15 Dec 2026). Firstblinds use paired runs.

## Required for every firstblind (G2, job-v1, the stamp)

Ruled by the lead on 15 Dec 2026; a firstblind kit or workflow that skips any of this is not a certification run:

1. The effective-MKL probe (`vendor/mkl_probe.c`) and the wrapper-target probe (`vendor/wrapper_target.c`) run **inside
   the battery's own MATLAB process**: warm-up, probes and the battery in one session, probes before and after the
   battery, as the CPM V1433 `run_v1433.m` does. Bracketing sessions (`gate/open` and `gate/close` alone) are not enough.
2. **CPM-style paired runs**: in the same job, a clean run (the battery with no warm-up, MEX compile, probe or `addpath`)
   beside the probed run, with the same inputs, and a check that every output word of the two runs is equal, as CPM's
   `pair_gate.py` does. A difference refuses the job.
3. Everything `gate/open` and `gate/close` enforce still applies, the backend rule `WRAPPER_TO_PROVIDER` included.

Items 1 and 2 are built as the shared pieces below ("Paired runs"), added 15 Dec 2026 and proved on the known G1 smoke
battery by `ref-g1-paired.yml`. A G2 or job-v1 workflow uses them as that workflow does; until such a workflow exists,
its kit is not ready to dispatch.

## Paired runs: the battery's own process, clean and probed (`gate/session/`, `gate/pair_gate.py`)

The graph harness's port of the CPM V1433 suite (sam-cingulum/cpm-matlab-reference-validation @ 8848110b:
`run_v1433.m`, `run_v1433_clean.m`, `capture_entry.m`, `clean_entry.m`, `run_receipt.m`, `pair_gate.py`), for a battery
of one or more steps, each step in its own MATLAB process as the ungated workflow ran it. A gated job runs, in order:

1. `gate/open` (unchanged).
2. `pair_gate.py begin-clean PAIR RUN GATE_OUT OS DRAW WATCHED...`: the start record (machine, job environment, pinned
   MATLAB files, SHA-256 of everything under WATCHED, such as the kit, drivers, gate and BCT).
3. The clean run: per step, `graph_session_clean(PAIR/clean, STEP, @() <battery call>)`. It records entry and exit
   (`entry.tsv`, `session.json`, `receipt.tsv`) and runs the battery call; it never names the vendor folder, compiles,
   warms up or probes.
4. `pair_gate.py begin-probed PAIR RUN GATE_OUT SEALED`: the clean run's files go to `SEALED` at mode 000, outside the
   checkout, and `RUN` is empty again, so the battery writes to the same path in both runs.
5. The probed run: per step, `graph_session_probed(PAIR/probed, STEP, @() <same battery call>)`, in the battery's own
   process: warm-up, CPM MKL probe and wrapper-target proof, the battery, the probes again, the warm-up again.
6. `pair_gate.py reopen PAIR RUN SEALED` (always; it records whether the seal held), then `gate/close`.
7. `pair_gate.py finish PAIR RUN GATE_OUT`, only if every earlier step passed. It refuses unless the seal held; both
   start records describe one job on one machine; nothing watched or pinned changed; each session ran in its own
   process, inside its own run, in the same step order in both runs; every session started 1/1/COMPATIBLE with one
   thread and the same argv census; every session reports the pinned release and the gated MATLAB root; the clean
   sessions show no probe (loaded, mapped, on the path or in tempdir) and the probed ones show both probes mapped;
   each probed session's probes pass `pins.py`'s own judge (CPM validator, effective profile, `WRAPPER_TO_PROVIDER`)
   with warm-up words equal before and after the battery and equal to `gate/open`'s; and the two runs' battery output
   trees hold the same files with the same bytes. Then `PAIR/side_effects.txt` = `NO_OBSERVED_WORD_EFFECT`, last.

`PAIR/pair_verdict.txt` says `PAIR_MATCH NO_OBSERVED_WORD_EFFECT` or why it refused. Neither file prints a battery word:
only names, sizes and digests. The clean run's raw outputs stay out of the uploaded artifact (their digests are in
`PAIR/clean_receipt.json`).

When the two output trees differ, the refusal lists EVERY differing file, not only the first. Its first line keeps the form
`PAIR_REFUSED: GateError: WORD_EFFECT_OBSERVED: <file> differs between the clean and the probed run` (or `... files in one run only: [...]`),
which is the line the run verdict reads. The lines after it give, per differing file, both sizes; for a `.jsonl` also each differing line
(line number, the record's `case`, and the JSON key paths that differ, such as `notes.seconds_x1000`); a list of scalars is named once with
how many elements differ and the first index. Names only, never a value. The lists are capped (`DIFF_FILE_CAP` 40 files,
`DIFF_RECORD_CAP` 10 lines per file, `DIFF_PATH_CAP` 12 key paths per line) and each says how many more there are.
- A new MATLAB or MKL build means new values in `pins.tsv` and in the two vendored files that carry their own constants
  (`vendor/hash_loaded.py` `PIN_*`, `vendor/check_effective_mkl.m`'s version text). `pins.py check` refuses the job until
  they agree. It is a new registered harness revision.

## Reading a run: refused draws and the run verdict (`ref-g1-gated.yml`)

Hosted runners land on many CPUs, so the G1 gated workflow runs 12 draws (6 per Ubuntu image) and only those on an
approved CPU do any work. Until 15 Dec 2026 a refused draw failed its job, so every run was red whether or not a gate
failed (smoke run 49371537555: 8 of 12 refused, 4 gate passes, run "failure"). Now:

- **A refused draw ends as success.** The `Approved CPU only` step treats `cpu_guard.sh` exit 86 as a refusal. It writes
  `refused.txt` (`REFUSED`, the draw, the guard's reason, run/attempt/sha) next to `cpu.txt`, and every later step is
  skipped. Any other guard exit fails the job.
- **Every draw uploads a small record**, `draw-<os>-<draw>-a<attempt>`: `cpu.txt` plus `refused.txt`, or `cpu.txt` plus
  `gate/gate_open.txt` and `gate/gate_close.txt` (and, in `ref-g1-paired.yml`, `pair/pair_verdict.txt`,
  `pair/side_effects.txt` and `known_outputs.txt`). The full results artifact `g1-<os>-<draw>` is unchanged.
- **The `verdict` job decides the run** (`gate/run_verdict.py`, shared by `ref-g1-gated.yml` and `ref-g1-paired.yml`).
  It needs every draw and always runs. It reads this attempt's job results and the provider's artifact listing through
  the repository's own run API (`actions: read`; its only action is the pinned checkout), fetches this attempt's
  draw-record archives by id, and reads a record only after checking that the archive's bytes have the SHA-256 digest
  the provider lists, that the artifact belongs to this run and commit and has not expired, and that the archive holds
  only known members (regular files, stored or deflated, unencrypted, CRC checked). Until 15 Dec 2026 the archives
  were unzipped unchecked. It fails if any archive check fails, if any approved-CPU draw did not end with every
  required verdict (`GRAPH_GATE_PASS`; in the paired workflow also `NO_OBSERVED_WORD_EFFECT` and, for the smoke kit,
  `KNOWN_OUTPUTS_MATCH`) and job success, if any draw has neither a refusal record nor an approved CPU (or both), if
  any draw's job did not succeed, or if no draw landed on an approved CPU. It writes an OS x CPU coverage table and a
  per-draw table to the step summary. Coverage is reported, not required.
- **`--outcomes MEMBER` (since #7, used by `ref-g2-timing.yml`)** judges a case-outcome table each approved draw must
  carry (`firstblind/g2-timing/outcomes.py`: one line per case, its outcome read from the case record itself). The
  draw fails if the table is missing or malformed, or if a case is MISSING, UNEXPECTED, DUPLICATE or UNREADABLE, or
  did not return where the kit expects it to. The summary counts outcomes per atlas, step and file and lists every
  distinct refusal. Run 49406141318 had timed ~170-byte refusals as measures because only output sizes were kept.

So a green G1 gated run means at least one approved draw passed the gate and nothing failed. The other gated
workflows still fail refused draws (red run, read each job); the same change can be made to them as a new revision.

## Which workflows are gated

Gated (future runs): `ref-g1-gated.yml` (new: the G1 kit runner of `ref-g1.yml`, same steps, gated),
`ref-g1-paired.yml` (new: the same G1 battery calls through paired clean/probed sessions; with `kit=smoke` its outputs
must also equal the digests of the gated G1 smoke run 49371537555, four approved draws, two per CPU, all equal),
`ref-phase1-gated.yml` and `ref-p103-gated.yml` (new: `ref-phase1.yml` and `ref-p103.yml`, same steps, gated, for
step 0c; `ref-phase1-gated.yml` also adds `maxNumCompThreads(1)` to its three battery commands, which the original
never set, so it measures under one thread like every other gated battery),
`ref-nm.yml`, `ref-nm2.yml` (its R2026b job; the `old` job is evidence on R2021b-R2023a, so it has no CPU gate or pins, but
its actions are SHA-pinned), `ref-nm3.yml`, `ref-nm4.yml`, `ref-nm5.yml`, `ref-nm-rank.yml`, `ref-p2.yml`, `ref-p2b.yml`,
`ref-p2c.yml`, `ref-p2d.yml`, and (16 Dec 2026, new) `ref-p207a.yml`, the P2-07 battery A (eigenvector and subgraph centrality, vector `exp`, strengths, k-core, GTOM, flow coefficient, Floyd, route efficiency; one MATLAB step per part, each skipped only on cancellation), and `ref-p207b.yml`, the P2-07 battery B (non-symmetric eig stages, inv, diagonal mldivide, mean first passage time, distance_wei_floyd log, k-core special k, and the n = 268 symmetric eig stage cases through `probe_eig6`). In each, the battery commands, inputs, drivers and timeouts are unchanged. The changes
are: the gate steps, the release check at the start of each command, SHA-pinned actions, `persist-credentials: false`,
and the gate directory added to the upload where the upload did not already take the whole results folder.

Left byte-identical (the self-test checks their hashes against harness main `fa2b8471`):
- `ref-g1.yml` backs the scored G1 firstblind; its gated successor is `ref-g1-gated.yml`.
- `ref-phase1.yml`, `ref-p103.yml`: they back the phase1 and p103 references as recorded (phase-1 outputs were partly
  re-filed from the one-thread replay inside `ref-p2.yml`, which is gated). Their gated successors are
  `ref-phase1-gated.yml` and `ref-p103-gated.yml`.
- `phase0-mex-probe.yml`, `probe-eig*.yml`: one-off probes behind recorded results (eig release ref-eig-v6).
- `tools/cpu_gate.sh` stays because those workflows call it.

Any of them can be gated later the same way, as a new file or an edit, by a new registered revision.

The private job-v1 workflow is not in this repository. To gate it, it can call this repository's actions at a pinned
commit (`sam-cingulum/graphvar-matlab-reference/gate/open@<sha>` and `…/gate/close@<sha>`). Its battery commands then
need `addpath(<gate dir>); graph_release_check(); rmpath(<gate dir>);` with the gate directory from
`<out>/gate_dir.txt`. job-v1 is a firstblind, so it also needs everything under "Required for every firstblind".

## Trial runs: every new MATLAB battery runs on a tiny made-up kit first (`trial-<battery>.yml`)

**The rule (Sam, 21 Dec 2026).** A spec writer cannot run MATLAB, so a new reference battery's driver first runs in MATLAB on its ONE
registered run (attempt 1, never rerun). Two P2-08 runs went to plain harness bugs (a missing path, a crash in a logger, setup bugs in
the GC2 and GC3 jobs). So **each new MATLAB reference battery gets a short trial run on tiny made-up inputs, in a separate workflow,
before its one real run. The trial is never scored, may be repeated until it passes, and never touches the locked predictions. The
real run is dispatched only after the trial passes, on the same driver bytes.**

What a trial lane is (first instance: `trial-p208.yml`, kit `tools/gen_p208_trial.py`, check `tools/trial_check.py`):
- `trial-p208.yml` is `ref-p208.yml`'s battery, step for step: the same gate (`cpu_guard`, `gate/open`, `gate/close`), the same MATLAB
  release and products, the same fetched GraphVar and BCT, the same logged copy, the same driver call per part. Only the kit
  (`cases/p208-trial`), the results folder (`results/p208-trial`), the step timeouts (short; 60 minutes for `np1k`, which holds the two nperm-1000 scale jobs) and the draws (6 per OS per group, as many as the real run, because a group needs two approved CPUs) differ.
- The kit is written in exactly the schema of the battery's own generator, so the driver runs unchanged with `inDir = cases/p208-trial`:
  every part, every job shape, small n, few subjects, few permutations. It also holds the edge cases that broke real runs. A part with a kit
  of its own (P2-08 `conf`: `p208_conf_in.json/.bin`) gets a trial kit of its own, written by the same generator. `TRIAL_EXPECT.json` beside
  it lists, per part, every record `case` the driver writes with its EXACT outcome (`error`: `null`, no error allowed, or the
  `identifier` and the top stack frame `top` of the one error the record must carry; taken from a trial run, never a permission), the node count `n`
  of every job record, and which cases must write blob files (`blobs`); and the `scale` jobs (nperm 100 and 1000).
- **No input of any kind is shared with a registered run (Lead, 21 Dec 2026).** Not a matrix, a cmp partition or partition pair, a
  randsample (c, seed) or any seed, a case id, a set name, nor the job seed J, against every kit of the real run (main and conf). The trial's ids
  start with `tr-` and its set names with `tr_`. `python3 -I tools/trial_check.py overlap TRIAL_KIT_DIR REAL_KIT_DIR` prints the table and
  exits 1 on any overlap; `TrialKitTest` runs it on the generated kits and mutates each kind of input to see it fail.
- A trial kit also makes the driver write blob files (arrays of more than 4,096 words): rs cases with that many words, and two n = 70 jobs
  (`tr-sh-L-n70-s2`, `tr-g2-n70-L`) whose job records and permutation-test record (`tr-g2-n70-L-np1`) must name blobs. `trial_check` holds
  each blob to the driver's name rule: a blob named by a record starts with that record's case id and `__` (the case id with
  each character outside `A-Za-z0-9_-` written as `_`), no two records name one blob file, every file in `blobs/` is named by some record, and every
  named file is there. A blob name without its case id was the way two cases could share one file (P2-08 bundle 4, defect 6). Each blob file
  also has 8 bytes x prod(size) (the driver writes binary64 whatever the class of the stored variable), and where the variable gives its class and
  size, the blob's size is that size.
- Per job, `tools/trial_check.py RESULTS TRIAL_EXPECT.json --group G` passes only if every expected record exists, none unexpected, and
  - (T1) every record has its exact outcome: no error where `error` is `null`, and exactly the expected identifier and top frame where it is set
    (no error, or another one, fails; the message is not compared);
  - (T3) no fault below the top level of any record: `notes.files_*[].error` (a saved file that failed to load), `notes.rp_error`,
    `notes.rs_scalar_error`, the env record's `load_error` and `openfig_error`, a non-empty `which_get.shadowed`, `eig.conflicts` > 0. Nothing
    allows these, with one exception (the lead's ruling 7, a known recording gap: `collect_dir` reads GraphVar's Modules text export with `load`,
    which cannot parse it): 5 saved-file errors `MATLAB:load:numColumnsNotSame` in `notes.files_group` of the 3 hz records `tr-hz-gc1-L-hz`
    (`All_subjects_Modules_GroupCommunity_0.txt`), `tr-hz-gc2-L-hz` and `tr-hz-gc2-N-hz` (`A_` and `B_Modules_GroupCommunity_0.txt`) are
    REQUIRED (the record's `nested` list in `TRIAL_EXPECT.json`: field, file name, identifier); no other file may error, in these records or any other;
  - (T4) every job record whose `outputs.res` is 1 on a set of 2 or more nodes shows `notes.counts(2) > 0` (the wrappers were engaged);
  - every job record has non-empty `outputs`.
  Its output ends with the seconds of each part (`timing_<part>.jsonl`, the driver's clock around each job's group call) and, for the scale jobs,
  the seconds and the record sizes in bytes. The driver does not time the permutation-test stage, so the wall time of a whole part is the provider's
  step time: the verdict summary lists it per part (min, max, slowest draw) and every draw's job summary ends with the seconds table.
  Per run, the `verdict` job (`trial_check.py verdict`, modelled on `ref-g1-gated.yml`'s) is the answer, never the colour of single draws.
  **PASS only if** every group of parts has at least 2 approved-CPU draws (T5), every approved draw's MATLAB steps, gate close and
  `trial_check` passed, and the approved draws of one group wrote identical `outputs_sha256.txt` (a run-dependent field, such as a clock
  reading, shows there). A group with fewer than 2 approved draws is **COVERAGE** (last line `TRIAL_VERDICT_COVERAGE`, exit 3): a shortfall
  of the run, listed apart from real failures (`TRIAL_VERDICT_FAIL`); dispatch the trial again. A refused CPU ends its draw as success and
  is not counted. Read the summary table of the verdict job; each failed draw's `trial_check.txt` lists its reasons.
- The scale jobs (gap A): `np-L-n100` and `np-N-n100` in part `np`, `np-L-n1000` and `np-N-n1000` in part `np1k`, the shape of the real
  jobs of the same name (equal groups, nperm 100 and 1000, core G) on the 9-node, 8-subject set of the other np jobs. The trial's `np1k` step
  holds exactly the real `np1k` step's two jobs, so its wall time is the estimate for the real step (cap 120 minutes there, 60 here).
- `gate/tests/test_gate.py` classifies it as `TRIAL`: the gated-file checks of `GATED` apply (actions pinned by SHA, open before and close
  after MATLAB, release check in every command, refused-draw handling), the driver calls must equal the real workflow's with the
  paths swapped, and `test_trial_workflows_never_touch_a_registered_kit` fails if a trial names a path without the `-trial` ending, an
  artifact not named `trial-...`, a generator that is not `tools/gen_*_trial.py`, or if a gated workflow names a `-trial` path.

**The lead's dispatch check before the real run.** The real run is dispatched on a commit whose driver files are byte-identical to those
of a passing trial run: `drivers/ref_<battery>.m`, `drivers/<battery>/**`, and every `tools/*` file the real workflow hashes (P2-08:
`tools/p208_make_logged.py`). Compare the driver lines of the two `inputs_sha256.txt` (the kit generator lines differ on purpose):

    grep -E '  (drivers/|tools/p208_make_logged\.py$)' trial-p208-.../inputs_sha256.txt > trial.txt
    grep -E '  (drivers/|tools/p208_make_logged\.py$)' p208-.../inputs_sha256.txt > real.txt
    cmp trial.txt real.txt

or, before the dispatch, `git diff --stat <trial commit> <real commit> -- drivers/ref_p208.m drivers/p208 tools/p208_make_logged.py` is empty. Any driver change after a passing trial needs a new trial.

**Adding `trial-<battery>.yml` for the next battery** (copy the P2-08 pattern; touch no `ref-*.yml`, driver or generator of the battery):
1. `tools/gen_<battery>_trial.py OUT_DIR`: a tiny kit in the schema of `tools/gen_<battery>.py`, plus `TRIAL_EXPECT.json` (`groups`, and per part
   each record's `kind`, exact `error`, `outputs`, `n` for a job record, optional `optional_if_error_of`, `blobs`; and the `scale` jobs), derived from the driver's own record-writing flow. Nothing
   shared with the battery's real kits (`trial_check.py overlap`, see above). Never edit the battery's own generator.
2. `.github/workflows/trial-<battery>.yml`: copy `trial-p208.yml`, take the battery steps from `ref-<battery>.yml` with the trial paths, keep the gate
   exactly, name every artifact `trial-...`, and keep the `trial check` step and the `verdict` job (it reads `TRIAL_EXPECT.json`, so the groups come from the kit).
3. `gate/tests/test_gate.py`: add the file to `TRIAL` and `("trial-<battery>.yml", "verdict")` to `VERDICT_JOBS`; add the battery's kit and driver-call tests beside
   `TrialKitTest` and `TrialWorkflowShapeTest` (they pin the p208 files today).
4. Dispatch the trial (it may be repeated), read the verdict, then run the lead's check above, then dispatch the real run.

**The second lane: P2-08 run 4 (`trial-p208-r4.yml` before `ref-p208-r4.yml`).** Design `P208-RUN4-DESIGN-2026-12-21` with the lead's rulings
R22 to R42. Driver `drivers/ref_p208_r4.m` (a copy of `ref_p208.m`, which stays byte-identical, with the run-4 changes), helpers in
`drivers/p208` (shared, unchanged) and `drivers/p208r4` (`common/p208_select.m`, the clean-room arm-E selection; `wrapE`; `wrapsel`).
Real kit `tools/gen_p208_r4.py` (`cases/p208-r4`, artifacts `p208-r4-<os>-<draw>-<group>`, 2 groups x 2 OS x 10 draws); trial kit
`tools/gen_p208_r4_trial.py` (`cases/p208-r4-trial`, 2 x 2 x 6) with `TRIAL_EXPECT_R4.json`. What differs from the P2-08 lane above:
- `TRIAL_EXPECT_R4.json` has `battery: p208-r4`. `trial_check.py` takes the battery from it: the step names are `Trial p208-r4, part ...`
  and the draw records `trial-draw-p208-r4-<os>-<draw>-<group>-a<attempt>`; the verdict job calls `fetch-list ... p208-r4` (R38). A
  `TRIAL_EXPECT.json` without `battery` (the P2-08 lane) is read exactly as before.
- A record marked `as_read` (the `env4` window dump) may carry `load_error` and `openfig_error`: they are listed under `AS_READ` in
  `trial_check.txt`, not counted as faults. The driver records a saved file whose name does not end in `.mat` as its raw bytes (`raw_n`,
  `raw_hex`), so the ruling-7 `nested` entries are gone; a `raw_error` is a fault.
- The verdict's seconds table times each part only from its own group's approved draws that passed, and lists every part, with `0` draws
  and no min or max when it has none (R27).
- R32: between the first trial and the real run only `TRIAL_EXPECT_R4.json` and the trial generator's `EXPECT_ERROR_R4` table that writes it
  may change. The driver check above applies with `drivers/ref_p208_r4.m drivers/p208 drivers/p208r4 tools/p208_make_logged.py`.
- `gate/tests/test_gate.py`: `P208R4FrozenAndDriverTest` (run 3's 39 files byte-identical to 14ae996, `p208_select.m` sha256 e9ace068...,
  every unchanged driver function byte-identical, the arm-E hook's order, labels and catch), `P208R4KitTest`, `P208R4WorkflowShapeTest`,
  `TrialCheckR4Test`, `TrialVerdictR4Test`. A trial generator's name may hold `_` (`gen_p208_r4_trial`).

**The third lane: P2-08 run 5 (`trial-p208-run5.yml` before `ref-p208-run5.yml`).** Design `P208-RUN5-DESIGN-2026-12-22` with the lead's
rulings R58 to R80. Driver `drivers/ref_p208_run5.m` (a copy of `ref_p208_r4.m`, which stays byte-identical, with the run-5 changes), helpers
in `drivers/p208` and `drivers/p208r4` (shared, unchanged) and `drivers/p208run5` (`common`: the clean-room `p208_label_name.m` and
`p208_select_num.m`, and the label formatter `p208_num_text.m`; `wrapE`: the arm-E group step with the naming hook). Real kit
`tools/gen_p208_run5.py` (`cases/p208-run5`, artifacts `p208-run5-<os>-<draw>-<group>`, 2 groups x 2 OS x 10 draws; group a: `rz5 env5`, group b:
`lab5 md5`); trial kit `tools/gen_p208_run5_trial.py` (`cases/p208-run5-trial`, 2 x 2 x 6) with `TRIAL_EXPECT_RUN5.json` (battery `p208-run5`).
What differs from the run-4 lane:
- **`any_error` (R80 (2)).** Before trial 1 nobody knows how GraphVar ends on the numeric labels in arm G (`lab5`), on the arm-G twins of the
  edge-less-group jobs (`rz5` `b1`) and in `env5`. Those records, all `as_read`, are marked `any_error`: a GraphVar error is allowed and listed.
  A harness error never is: an identifier starting with `P208:`, or a top frame in a function of `drivers/ref_p208_run5.m` or
  `drivers/p208run5/common` (`harness_code` in `TRIAL_EXPECT_RUN5.json`), is a problem. `trial_check.txt` prints `ANY_ERROR_SPECS <n>` and, per
  such record, the identifier and top frame, or `none`. A record that is missing because its job stopped has `optional_if_error_of`.
- **After trial 1 the outcome table takes the exact outcomes** (`EXPECT_ERROR_RUN5`, an exact error or `None`; `EXPECT_STOP_RUN5`, a job that ends
  without an error and without success; `EXPECT_NESTED_RUN5`, a saved file that cannot be loaded back). **The trial that clears the real run may have
  `any_error` on `env5` only**: its verdict summary must read `ANY_ERROR_SPECS 1`. A trial that passes with a larger number clears nothing.
- **`env5` never decides the verdict** (`may_fail`). It runs last in group a, in a step and MATLAB process of its own with `continue-on-error`. The
  check prints `ENV5_OK`, `ENV5_ERROR_RECORDED` or `ENV5_NO_RECORD` with the step's outcome and seconds (`env5_step.txt`), the verdict lists the
  line per draw, and `p208_env5.jsonl` is left out of the identical-outputs comparison. Only a harness error in its record is a problem. The lead decides
  from that line whether the real run keeps the step.
- Between the first trial and the real run only the outcome table (and so `TRIAL_EXPECT_RUN5.json`) may change, on the branch `p208-run5-trial`, never
  on main. The driver check above applies with `drivers/ref_p208_run5.m drivers/p208 drivers/p208r4 drivers/p208run5 tools/p208_make_logged.py`.
- **Record of the lane (22 Dec 2026).** Trial 1, run 50951324076 on `650982b`: pass, `ANY_ERROR_SPECS 23`; it set the outcome table. Trial 2, run
  50952611078 on `896e82e`: pass, `ANY_ERROR_SPECS 1`, the same output bytes. Real run 50953639284, attempt 1, on that same commit: 19 approved draws,
  every output file identical across them. `env5` recorded an error in all three: GraphVar's window stops during its own start, at a folder path
  saved in the release. `TrialCheckRun5Test` and `TrialVerdictRun5Test` test the `any_error` rules on the empty table and pin the committed one.
- `gate/tests/test_gate.py`: `P208Run5FrozenAndDriverTest` (run 4's lane and the pinned files by sha256, every unchanged driver function
  byte-identical), `P208Run5KitTest` (the pinned real kit, a trial twin for every real job shape, no shared input), `P208Run5WorkflowShapeTest`,
  `TrialCheckRun5Test`, `TrialVerdictRun5Test`.

**The fourth lane: P2-08 run 6 (`trial-p208-run6.yml` before `ref-p208-run6.yml`).** Design `P208-RUN6-DESIGN-2026-12-22` with the lead's
rulings 107 to 117. Driver `drivers/ref_p208_run6.m` (a copy of `ref_p208_run5.m`, which stays byte-identical, with the run-6 changes), helpers
in `drivers/p208`, `drivers/p208r4` and `drivers/p208run5` (shared, unchanged) and `drivers/p208run6/wraprec` (the matrix recorder: it stores
the matrix a helper is called with and hands everything on unchanged). Real kit `tools/gen_p208_run6.py` (`cases/p208-run6`, artifacts
`p208-run6-<os>-<draw>-<group>`, 2 groups x 2 OS x 10 draws; group a: `rs6 rb6 as6 th6 rc6 pv6 sh6`, group b: `md6 bg6`); trial kit
`tools/gen_p208_run6_trial.py` (`cases/p208-run6-trial`, 2 x 2 x 6) with `TRIAL_EXPECT_RUN6.json` (battery `p208-run6`). What differs from the
run-5 lane:
- **Every part is a step and a MATLAB process of its own**, and a part that fails or runs out of time ends no other part. No part is `may_fail`, and
  no step has `continue-on-error`. Job limits: 150 minutes for group a and 90 for group b; in the trial 20 minutes a part at most and 120 a job.
- **Every job of the real kit has one trial job with the same fields**, in the same order; the direct calls have four, the largest of which writes
  blob files. The second subject of `trl6_x2` has a non-zero diagonal, only so that no matrix is shared with the real kit (`trial_check.py overlap`).
- **`any_error`** is on every `as_read` record of the first table: the display steps, the sheet jobs, and the few jobs that are only recorded.
  The rules are run 5's; `harness_code` is `drivers/ref_p208_run6.m`, `drivers/p208run5/common` and `drivers/p208run6/wraprec`. The recorder's two
  functions carry the names of the GraphVar helpers they stand in front of, so an error whose top frame is one of those names is refused under
  `any_error` and needs its exact entry in the table.
- **After trial 1 the outcome table takes the exact outcomes** (`EXPECT_ERROR_RUN6`, `EXPECT_STOP_RUN6`, `EXPECT_NESTED_RUN6`, as run 5's three). **The
  trial that clears the real run has no `any_error` left**: its verdict summary must read `ANY_ERROR_SPECS 0`.
- Between the first trial and the real run only the outcome table (and so `TRIAL_EXPECT_RUN6.json`) may change, on the branch `p208-run6-trial`, never
  on main. The driver check above applies with `drivers/ref_p208_run6.m drivers/p208 drivers/p208r4 drivers/p208run5 drivers/p208run6
  tools/p208_make_logged.py`. Compare `tools/gen_p208_run6.py`, `tools/gen_p208.py` and `ref-p208-run6.yml` with `git diff` between the two
  commits: a trial workflow names no real generator, so its `inputs_sha256.txt` does not list them.
- `gate/tests/test_gate.py`: `P208Run6FrozenAndDriverTest` (run 5's lane by sha256, every unchanged driver function byte-identical),
  `P208Run6KitTest` (the pinned real kit, the pinned first expectation, a trial twin for every real job, no shared input), `TrialCheckRun6Test`,
  `TrialVerdictRun6Test`, `P208Run6WorkflowShapeTest`.

**The fifth lane: P2-08 run 7 (`trial-p208-run7.yml` before `ref-p208-run7.yml`).** The run-7 design with the lead's rulings 131 to 138. **Run 7
has no driver of its own: it runs `drivers/ref_p208_run6.m` and its helpers unchanged**, on a new kit and only on part `md6` (the display step). So
the kit files (`p208_run6_in.json`, `p208_run6_in.bin`) and the record file (`p208_md6.jsonl`) keep run 6's names; the folders, the artifacts and
the battery are run 7's. Real kit `tools/gen_p208_run7.py` (`cases/p208-run7`, artifacts `p208-run7-<os>-<draw>-a`, 2 OS x 15 draws, one group of
parts, a: `md6`); trial kit `tools/gen_p208_run7_trial.py` (`cases/p208-run7-trial`, 2 x 6) with `TRIAL_EXPECT_RUN7.json` (battery `p208-run7`).
What differs from the run-6 lane:
- **One part, one group, one MATLAB step** (20 minutes at most; the real job is limited to 60 minutes). There are no direct calls.
- **Every job of the real kit has one trial job with the same fields**, in the same order. The generator of the trial kit imports
  `tools/gen_p208_run7.py`, which checks `tools/gen_p208_run6.py` and, through it, `tools/gen_p208.py` by sha256 before it uses them.
- **`any_error`** is on every display step (`-hz` record) of the first table, and on nothing else: an error in a job's own record fails the trial.
  `harness_code` is run 6's.
- **After trial 1 the outcome table takes the exact outcomes** (`EXPECT_ERROR_RUN7`, `EXPECT_STOP_RUN7`, `EXPECT_NESTED_RUN7`, as run 6's three). **The
  trial that clears the real run has no `any_error` left**: its verdict summary must read `ANY_ERROR_SPECS 0`.
- Between the first trial and the real run only the outcome table (and so `TRIAL_EXPECT_RUN7.json`) may change, on the branch `p208-run7-trial`, never
  on main. The driver check above applies with run 6's list of files. Compare `tools/gen_p208_run7.py`, `tools/gen_p208_run6.py`,
  `tools/gen_p208.py` and `ref-p208-run7.yml` with `git diff` between the two commits.
- `gate/tests/test_gate.py`: `P208Run7FrozenTest` (run 6's lane by sha256, the pinned generator), `P208Run7KitTest` (the pinned real kit, the pinned
  first expectation, a trial twin for every real job, no shared input), `TrialCheckRun7Test`, `TrialVerdictRun7Test`, `P208Run7WorkflowShapeTest`
  (the one driver call is run 6's on run 7's folders).

### G4 part 1, the direct calls: `trial-g4body.yml` and `ref-g4body.yml`

- **Battery.** `drivers/ref_g4fn.m` runs single calls of BCT 2019, GraphVar 2.03a, MATLAB and the bodies of the engine's rules, one record per call.
  Which calls: `tools/g4/p212_calls.tsv`, the call table of graphvar-spec P2-12, verbatim. `tools/g4body_kit.py` refuses any other sha256, so a change
  to the table is a new spec version and a change of that pin.
- **Kits.** `tools/gen_g4body.py` (disclosed run, 268 and 379 nodes) and `tools/gen_g4body_trial.py` (trial, 24 and 30 nodes) run the same code with
  their own seed text, set names and call ids. Every line of the table has at least one call in both. Each part has a kit folder of its own.
- **Steps.** One per part. A step with `continue-on-error` holds only calls that are recorded and not compared (and, in the trial and the real run, the
  fine-tuning call on 20 nodes); parts under `busy` in the kit's `plan.json` hold one call that may never return, with a short time limit.
  The trial has the job groups of the disclosed run, so that every step after the battery meets the same kinds of results folder.
- **Check.** `tools/check_g4body.py`: `draw` and `verdict` for the trial (its rules are in its header; `tools/trial_check.py` is used, not changed), and
  `records` for the disclosed run, which fails only for a missing record or a fault of the harness. A call without a record is named as stopped by the
  step limit when its step ran that long. Scoring is not done here.
- **Files outside the compared results:** `results/session/timing` (seconds) and `results/session/reached` (which BCT, GraphVar and driver files MATLAB
  had loaded). The trial lists every reached file that no line of the table names. The table is completed from that list before the trial that
  clears the disclosed run.
- **Between that trial and the disclosed run nothing of the driver, the kit code, the table or the check changes.** A changed expectation is a change in
  `tools/g4body_kit.py` and needs a new trial.
- `tools/test_g4body.py` checks the kits, that the steps of both workflows are the parts of their kit, the text of their step "Hash outputs" on every
  kind of results folder, and the check tool on broken records.

## Self-test

`.github/workflows/gate-selftest.yml` runs `python3 -I gate/tests/test_gate.py` on every pull request, with no MATLAB.
It covers the pins file, the vendored bytes and constants, CPU guard cases, binary-pin enforcement on a fake install,
the probe verdicts, the G1 refusal step, the run verdict on fixture draw-record archives (digest, run, member and
CRC checks), the paired workflow's shape, the trial lane (kit, check, verdict, workflow shape; "Trial runs"), the pair gate's full cycle and each refusal on fabricated session records, `WRAPPER_TO_PROVIDER` on mock `libmwblas.so`/`libmwlapack.so` in MATLAB's recorded shape (built with
the CPM suite's fixtures, copied verbatim into `tests/wrapper_fixtures.py` and checked against the vendored suite), the
CPM ABI preflight on fake `mkl.so` builds, and every workflow's shape. On ubuntu-24.04 it also runs the CPM
wrapper-target suite itself (`vendor/test_wrapper_target.py`, byte for byte; it needs Python 3.12, and ubuntu-22.04 has
3.10) against the vendored reader and C. The
probe and wrapper tests need a filesystem where `stat` and `/proc/self/maps` agree on device numbers (ext4 or tmpfs),
so the gate's skip on btrfs and the CPM suite fails there; both run on the hosted runners.
