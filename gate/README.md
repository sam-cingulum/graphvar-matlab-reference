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

- The MKL and wrapper-target probes run in their own MATLAB sessions, one just before and one just after the battery.
  They are launched like the battery's sessions and enforce the same pins, but they are not the battery's process. Only
  the release check runs inside the battery's own sessions. The lead accepted this for **reference batteries** only
  (15 Dec 2026).

## Required for every firstblind (G2, job-v1, the stamp)

Ruled by the lead on 15 Dec 2026; a firstblind kit or workflow that skips any of this is not a certification run:

1. The effective-MKL probe (`vendor/mkl_probe.c`) and the wrapper-target probe (`vendor/wrapper_target.c`) run **inside
   the battery's own MATLAB process**: warm-up, probes and the battery in one session, probes before and after the
   battery, as the CPM V1433 `run_v1433.m` does. Bracketing sessions (`gate/open` and `gate/close` alone) are not enough.
2. **CPM-style paired runs**: in the same job, a clean run (the battery with no warm-up, MEX compile, probe or `addpath`)
   beside the probed run, with the same inputs, and a check that every output word of the two runs is equal, as CPM's
   `pair_gate.py` does. A difference refuses the job.
3. Everything `gate/open` and `gate/close` enforce still applies, the backend rule `WRAPPER_TO_PROVIDER` included.

This is not built yet. The G2 and job-v1 kits must build it, as a new registered harness revision, before their first
dispatch.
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
  `gate/gate_open.txt` and `gate/gate_close.txt`. The full results artifact `g1-<os>-<draw>` is unchanged.
- **The `verdict` job decides the run.** It needs every draw, always runs, and reads this attempt's job results and
  draw records through the repository's own run API (`actions: read`, no extra action). It fails if any approved-CPU
  draw did not end `GRAPH_GATE_PASS` with job success, if any draw has neither a refusal record nor a gate pass (or
  both), if any draw's job did not succeed, or if no draw landed on an approved CPU. It writes an OS x CPU coverage
  table and a per-draw table to the step summary. Coverage is reported, not required.

So a green G1 gated run means at least one approved draw passed the gate and nothing failed. The other gated
workflows still fail refused draws (red run, read each job); the same change can be made to them as a new revision.

## Which workflows are gated

Gated (future runs): `ref-g1-gated.yml` (new: the G1 kit runner of `ref-g1.yml`, same steps, gated),
`ref-phase1-gated.yml` and `ref-p103-gated.yml` (new: `ref-phase1.yml` and `ref-p103.yml`, same steps, gated, for
step 0c; `ref-phase1-gated.yml` also adds `maxNumCompThreads(1)` to its three battery commands, which the original
never set, so it measures under one thread like every other gated battery),
`ref-nm.yml`, `ref-nm2.yml` (its R2026b job; the `old` job is evidence on R2021b-R2023a, so it has no CPU gate or pins, but
its actions are SHA-pinned), `ref-nm3.yml`, `ref-nm4.yml`, `ref-nm5.yml`, `ref-nm-rank.yml`, `ref-p2.yml`, `ref-p2b.yml`,
`ref-p2c.yml`, `ref-p2d.yml`. In each, the battery commands, inputs, drivers and timeouts are unchanged. The changes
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

## Self-test

`.github/workflows/gate-selftest.yml` runs `python3 -I gate/tests/test_gate.py` on every pull request, with no MATLAB.
It covers the pins file, the vendored bytes and constants, CPU guard cases, binary-pin enforcement on a fake install,
the probe verdicts, the G1 refusal step and run verdict on fixture draw records, `WRAPPER_TO_PROVIDER` on mock `libmwblas.so`/`libmwlapack.so` in MATLAB's recorded shape (built with
the CPM suite's fixtures, copied verbatim into `tests/wrapper_fixtures.py` and checked against the vendored suite), the
CPM ABI preflight on fake `mkl.so` builds, and every workflow's shape. On ubuntu-24.04 it also runs the CPM
wrapper-target suite itself (`vendor/test_wrapper_target.py`, byte for byte; it needs Python 3.12, and ubuntu-22.04 has
3.10) against the vendored reader and C. The
probe and wrapper tests need a filesystem where `stat` and `/proc/self/maps` agree on device numbers (ext4 or tmpfs),
so the gate's skip on btrfs and the CPM suite fails there; both run on the hosted runners.
