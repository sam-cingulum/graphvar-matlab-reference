# Negative-zero battery 2

Question (graphvar-spec `P1-01-negzero.md`, v1.0 and the brief of 20 Dec 2026): for every menu item that GraphVar 2.03a's own job runs, does a
negative zero (-0, word `8000000000000000`) in the thresholded matrix the item receives change a word the item stores, and which words.

How. Every measurement is a pair of jobs, `…-Z` and `…-E`: the same item(s), the same `J` (the seed base of P2-10 section 4), the same number of
subjects, the same threshold; the Z job runs subjects that hold -0 words, the E job runs the same matrices with every -0 replaced by +0.
`tools/gen_negzero2.py` writes the kit (a G3 kit: schema `g3-jobs-1`, `jobs.json` and `sets/<set>.json`); `drivers/ref_negzero2.m` runs it through
the G3 driver's path and `drivers/g3/g3_job.m`, unchanged, so each item resolves exactly as in G3 (arm G GraphVar's own function, arm E the
engine's rule, the P2-10 seeding wrappers). The driver adds only recording wrappers (`nz2_log.m`) for the menu functions no G3 wrapper covers
(they log the matrix the item receives and call the original) and `rng(J)` before each job.

Parts (workflow steps): `env`, `b10`, `w10`, `g10`, `e10`, `l10`, `p10`, `n5`, `mm`, `net`, `big268`, `big268m`, `big268h`, `big379`, `big379h`.
The kit and the part table are in `cases/negzero2/` after `python3 -I tools/gen_negzero2.py cases/negzero2` (954 jobs: see `negzero2_manifest.txt`).

Self-tests (no MATLAB): `python3 -I -B tools/test_gen_negzero2.py`, `python3 -I -B gate/tests/test_gate.py`, `python3 -I -B tools/check_g3_static.py`.
