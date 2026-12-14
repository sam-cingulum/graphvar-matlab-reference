# GraphVar reference runs on genuine MATLAB

Synthetic-only reference outputs from GraphVar 2.03a running on genuine MathWorks MATLAB R2026b in GitHub Actions.

- GraphVar 2.03a (GPL-3, Charité Berlin / TU Dresden, https://www.nitrc.org/projects/graphvar/) is downloaded from NITRC at run time and checked against its SHA-256. Its source is not stored in this repository.
- Jobs run only on AMD EPYC 7763 or 9V45 runners, with `MKL_CBWR=COMPATIBLE` and one thread. They run serially, with fixed seeds.
- Inputs are synthetic matrices generated from fixed seeds. There is no patient data.
- Outputs are recorded as IEEE-754 hex words and uploaded as workflow artifacts.

- The Brain Connectivity Toolbox release 2019-03-03 (GPL, https://sites.google.com/site/bctnet/) is also fetched at run time and checked against its SHA-256. Like GraphVar, it is never committed.

- Since 15 Dec 2026 the reference workflows run through `gate/` and accept only one MATLAB build: R2026b Update 1, with every binary and action pinned in `gate/pins.tsv`. They also require an exact-model CPU, an in-process MKL check and proof that MATLAB's BLAS/LAPACK wrappers dispatch into the pinned `mkl.so`, and refuse to run otherwise. `gate/README.md` explains what is enforced and which historical workflows are left as they were.

Layout: `drivers/` holds the MATLAB driver scripts for this repository, `tools/` holds the fetch, CPU-gate and assembly scripts, `gate/` holds the gate, and `cases/` holds the synthetic case definitions.
