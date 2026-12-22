"""Inputs of the trial of ref-p207m and ref-p207f: table t of tools/gen_p207mf.py, with the seed "trial" and the attempts in tools/draws_p207t.json.

usage: python3 -I -B tools/gen_p207mf_trial.py OUTDIR
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_p207mf as K  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    K.main(["t", "trial", os.path.join(HERE, "draws_p207t.json"), sys.argv[1]])
