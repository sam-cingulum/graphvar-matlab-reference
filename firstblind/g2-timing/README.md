# G2 TIMING SMOKE: not a firstblind, not scored

Measures what G2 will cost, so that G2's cohort sizes, shard count and the stamp's draw count come from numbers
(G2-DESIGN sections 2 and 4, lead ruling 7). There is no forecast and nothing is scored. Its outputs are never used
to score or tune G2.

- `SEED`: the smoke's seed (drawn at random for it). It is not G2's seed, which is chosen at G2's freeze.
- `MANIFEST.txt`: sha256 of every case file `firstblind/g2/make_input.py --seed $(cat SEED) --profile smoke` writes.
  The workflow regenerates the kit and requires these exact bytes.
- `g2_step.m`: one step = one family on one atlas, timed per driver call (seconds, peak memory VmHWM). After every
  call of the step has been timed, each `ref_phase1` call's case records are read; a call that returned no words
  (no file, no record, or every record refused or empty) fails that step only (`G2T:nothing_returned`), so the
  later steps still time.
- `outcomes.py`: after the run, names every case RETURNED, REFUSED, EMPTY, MISSING, ... from its own record, against
  the kit's `n<n>/expect.json` (RETURNED, or ANY for the four deliberate refusal inputs), into `timing/outcomes.tsv`,
  and copies the small case-record files into the draw record (`outputs/n<n>/<step>/<file>.txt`). The run verdict
  judges the table (`gate/run_verdict.py --outcomes`). Run 49406141318 timed ~170-byte refusals as measures; that
  can no longer pass.
  - Per measure (lead ruling Q2, 15 Dec): every measure of every measures case is a line of its own
    (`measures.jsonl:measure`, `<case>/<measure>`), since a record can return while some of its measures refused and
    the big records are only kept as a digest. The ruled refusals are in expect.json with their ruling: on mwd's
    signed graph, the 24 measures of graphvar-spec DEVIATIONS 18 and 22 must refuse with
    `GV:measure:negativeWeights` (written `REFUSED:GV:measure:negativeWeights`); every other measure must return.
  - nm2 (lead ruling Q1, 15 Dec): small-world propensity runs on `drivers/ref_nm2.m`, whose input contract is learnt
    black-box. Its folder `n<n>/nm2/` holds `nm.json` (battery 1's keys, the two graphs, the 4 calls) and `nm2.json`
    (battery 2's published input, verbatim). Each call must return under option a and option b (`<call>#a`,
    `<call>#b`); every other record (env, state, words, craft, seeds) is ANY, one line each under
    `nm2.jsonl:<kind>`, so the verdict counts records per kind and the table lists every label.
- `watch_nm2.sh`: ref_nm2 times nothing per record, so this logs the nm2.jsonl files' sizes every 0.5 s beside MATLAB
  (it only stats them). `outcomes.py` turns the log into `timing/nm2_records.tsv`: each small-world propensity
  record's bytes and seconds, per atlas, run and option, so the cost of option b alone is known.
- M76/M77 (`cm`) run in ref-p2c.yml's tree, `n<n>/cm/{phase1,p103,p2c}`: run 49406141318 showed `p2cmeasures`
  reading `<folder>/../p103/../phase1/matrices.json`, which the old kit did not have.
- Workflow: `.github/workflows/ref-g2-timing.yml` (dispatch only), gated and paired exactly as a G2 shard will be.

Per atlas (n = 268 and 379): 130 constructions, 9 measure cases (338 measure calls: subject 1 on every graph
setting, subject 2 on proportional 0.1 only), M76 + M77, 14 null-model calls (R = 1) and 2 smallworldness cases,
sum/mean over dim 3 at n x n x 24, one random_shuffle, and 4 small-world propensity calls on ref_nm2 (each under
options a and b) with battery 2's 1,345 randperm records.

Limits:
- The null-model and M76/M77 graphs are thresholded in Python, not built by GraphVar (G2-DESIGN section 8, Q1).
- Iterations (5) and R (1) are placeholders until GraphVar's menu values are known (section 8, Q2).
- The drivers write hex and digests, not G2's raw `.bin` words (section 8, Q3): output sizes are an upper-bound proxy.
- Timing is per driver call within a step (one family on one atlas), not per measure.
