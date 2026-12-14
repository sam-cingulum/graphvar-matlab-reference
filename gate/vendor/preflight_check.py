"""Judge the no-MATLAB ABI preflight (lead's ruling of 29 Nov 2026, before the one dispatch).

Before MATLAB starts, a query job builds mkl_probe.c with -DCPM_PREFLIGHT (the same run_probe
code, a standalone main) and runs it twice, as a process that is not MATLAB, against MATLAB's own
bin/glnxa64/mkl.so (size and SHA-256 pinned in hash_loaded.py from the inventory). The caller
sets the two environments below and nothing else that matters to MKL; they are recorded in
preflight-env.txt. The getters read back what was set, so a wrong C ABI (a crash, a garbled
argument, a constant answer) cannot pass:

  run a: MKL_NUM_THREADS=1, MKL_CBWR=AUTO         -> all thread getters 1, both CBWR values AUTO (2)
  run b: MKL_NUM_THREADS=2, MKL_CBWR=COMPATIBLE   -> all thread getters 2, both CBWR values 3

Each run's two phases (before, after) must pass the very structural validator the gate uses (pinned
build, same mapped provider, exact record grammar) and the provider is hashed post-run. Run a is
also the gate's own verdict (EFFECTIVE_PROFILE_MATCH). Any crash, dlopen failure, wrong value or
validator refusal exits 1 and the job stops before MATLAB. This file only reads; it never calls
MKL. The result file lists the SHA-256 of every raw preflight file so the arm receipt can bind them.

    python3 preflight_check.py MATLAB_ROOT OUT_DIR     (writes OUT_DIR/preflight_result.txt)
"""
import argparse
import hashlib
import importlib.util
import pathlib
import re
import sys
import tempfile

OK = "PREFLIGHT_ABI_OK"
REFUSED = "PREFLIGHT_ABI_REFUSED"
RUNS = {"a": {"MKL_NUM_THREADS": "1", "MKL_CBWR": "AUTO", "threads": "1", "cbwr": "2"},
        "b": {"MKL_NUM_THREADS": "2", "MKL_CBWR": "COMPATIBLE", "threads": "2", "cbwr": "3"}}
PHASE_FILES = tuple(f"preflight-{run}-{phase}.tsv" for run in RUNS for phase in ("before", "after"))
RAW_FILES = PHASE_FILES + ("preflight-env.txt", "preflight-ldd.txt", "preflight-objdump.txt", "preflight-dlopen.txt")
RESULT = "preflight_result.txt"


def load_validator(path=None):
    path = pathlib.Path(path) if path else pathlib.Path(__file__).with_name("hash_loaded.py")
    spec = importlib.util.spec_from_file_location("cpm_hash_loaded_preflight", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def judge(out, root=None, module=None):
    """The exact result text for the preflight files in out, or ValueError."""
    module = module or load_validator()
    root = pathlib.Path(root) if root else module.MATLAB_ROOT
    out = pathlib.Path(out)
    for name in RAW_FILES:
        require((out / name).is_file(), f"missing {name}")
    for name in ("preflight-env.txt", "preflight-ldd.txt", "preflight-objdump.txt", "preflight-dlopen.txt"):
        require((out / name).stat().st_size > 0, f"empty {name}")
    lines = [OK]
    provider = None
    for run, expect in RUNS.items():
        with tempfile.TemporaryDirectory(prefix="cpm-preflight-") as scratch:
            scratch = pathlib.Path(scratch)
            for phase, name in zip(("before", "after"), module.PHASES):
                (scratch / name).write_bytes((out / f"preflight-{run}-{phase}.tsv").read_bytes())
            try:
                evidence = module.structural(scratch, root)
                module.post_run(evidence, str(root))
            except ValueError as exc:
                raise ValueError(f"run {run}: {exc}") from None
        provider = provider or (evidence["provider"], evidence["digest"])
        require(provider == (evidence["provider"], evidence["digest"]), f"run {run}: provider differs from run a")
        threads = sorted(name for name in evidence["before"]["values"] if name in module.THREAD_QUERIES)
        require(len(threads) == 3, f"run {run}: thread getters missing")
        for phase in ("before", "after"):
            values = evidence[phase]["values"]
            for name in threads:
                require(values[name] == expect["threads"],
                        f"run {run} {phase} {name}={values[name]}, expected {expect['threads']} (MKL_NUM_THREADS)")
            for name in sorted(module.CBWR_QUERIES):
                require(values[name] == expect["cbwr"],
                        f"run {run} {phase} {name}={values[name]}, expected {expect['cbwr']} (MKL_CBWR={expect['MKL_CBWR']})")
        dynamic = {evidence[phase]["values"][module.DYNAMIC_QUERY] for phase in ("before", "after")}
        require(len(dynamic) == 1 and dynamic <= {"0", "1"}, f"run {run}: dynamic flag {sorted(dynamic)}")
        if run == "a":
            backend, verdict = module.verdict_texts(evidence, None)
            require(verdict == module.PROFILE_MATCH + "\n", "run a: " + verdict.rstrip("\n"))
        lines.append(f"run\t{run}\tMKL_NUM_THREADS={expect['MKL_NUM_THREADS']}\tMKL_CBWR={expect['MKL_CBWR']}"
                     f"\tthreads={expect['threads']}\tcbwr={expect['cbwr']}\tdynamic={dynamic.pop()}")
    lines.insert(1, f"provider\t{provider[0]}\t{provider[1]}")
    lines += [f"file\t{name}\t{digest(out / name)}" for name in RAW_FILES]
    return "\n".join(lines) + "\n"


GRAMMAR = [re.compile(OK), re.compile(r"provider\t/[^\t\n]+\t[0-9a-f]{64}"),
           re.compile(r"run\ta\tMKL_NUM_THREADS=1\tMKL_CBWR=AUTO\tthreads=1\tcbwr=2\tdynamic=[01]"),
           re.compile(r"run\tb\tMKL_NUM_THREADS=2\tMKL_CBWR=COMPATIBLE\tthreads=2\tcbwr=3\tdynamic=[01]")]


def check_result(out):
    """Receipt side: the stored result is OK, has exactly the grammar, and every listed file's bytes
    are the bytes in out. Returns the fields to record. Raises ValueError otherwise."""
    out = pathlib.Path(out)
    require((out / RESULT).is_file(), "missing preflight result")
    data = (out / RESULT).read_bytes().decode("utf-8")
    require(data.endswith("\n") and "\r" not in data, "preflight result malformed")
    lines = data[:-1].split("\n")
    require(len(lines) == len(GRAMMAR) + len(RAW_FILES), "preflight result is not the expected record")
    for line, pattern in zip(lines, GRAMMAR):
        require(pattern.fullmatch(line) is not None, f"preflight result line not accepted: {line[:80]}")
    for line, name in zip(lines[len(GRAMMAR):], RAW_FILES):
        require(re.fullmatch(r"file\t" + re.escape(name) + r"\t[0-9a-f]{64}", line) is not None,
                f"preflight file line for {name}")
        require((out / name).is_file(), f"missing {name}")
        require(line.split("\t")[2] == digest(out / name), f"{name} differs from the preflight result")
    # a and b must agree on the dynamic flag only per run; the provider line is bound to the gate's pin below.
    provider = lines[1].split("\t")
    return {"result": OK, "provider": provider[1], "provider_sha256": provider[2],
            "runs": [line.split("\t")[1:] for line in lines[2:4]],
            "result_sha256": hashlib.sha256(data.encode()).hexdigest(),
            "files": {name: digest(out / name) for name in RAW_FILES}}


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=pathlib.Path)
    parser.add_argument("out", type=pathlib.Path)
    args = parser.parse_args(argv)
    try:
        text = judge(args.out, args.root)
    except (OSError, ValueError) as exc:
        (args.out / RESULT).write_text(f"{REFUSED}: {type(exc).__name__}: {exc}\n")
        print(f"{REFUSED}: {exc}", file=sys.stderr)
        return 1
    (args.out / RESULT).write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
