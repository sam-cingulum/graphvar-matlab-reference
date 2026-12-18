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
  registered from the timing smoke's outcomes with `--outcomes` (`{job id: {class, stop_at, identifier, dialog, k,
  k_prime}}`), never from its words. The freeze needs none left open (contract_check, E3).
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
