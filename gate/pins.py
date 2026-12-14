"""The graph harness's pins file reader and gate verdicts. Python 3 standard library only; run with python3 -I.

usage:
  pins.py check                      the pins file is well formed, the vendored gate files are the recorded
                                     bytes, and their own constants agree with the pins file; the job's MKL/OMP
                                     environment is the gated one (exit 1 otherwise)
  pins.py value KEY                  print one value: release, version, mkl_version, toolcache
  pins.py files-sha256 MATLAB_ROOT   sha256sum -c lines for every pinned MATLAB file under MATLAB_ROOT
  pins.py files-size MATLAB_ROOT     "SIZE  PATH" lines for every pinned file that carries a size
  pins.py bundles-sha256 ACTIONS_DIR sha256sum -c lines for every pinned action bundle under ACTIONS_DIR
  pins.py open OUT                   judge OUT/mkl_before.tsv (the opening in-MATLAB probe) on its own
  pins.py close OUT                  judge the opening and closing probes together and the two warm-up files

The open and close verdicts use the vendored CPM validator (vendor/hash_loaded.py, byte for byte) with the pin
taken from this file: structural() for the probe records, post_run() for the files on disk after MATLAB exits,
verdict_texts() for the effective profile (thread getters 1, MKL_CBWR_Get BRANCH and ALL = AUTO 2, dynamic flag
unchanged). The opening probe is judged alone (staged as both phases) so a wrong build or profile stops the
job before its battery runs.
"""
import hashlib
import importlib.util
import os
import pathlib
import re
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True  # never leave __pycache__ beside the vendored files
HERE = pathlib.Path(__file__).resolve().parent
PINS = HERE / "pins.tsv"
VENDOR = HERE / "vendor"
HEX = re.compile(r"[0-9a-f]{64}")
SHA = re.compile(r"[0-9a-f]{40}")
REQUIRED_FILES = ("bin/glnxa64/MATLAB", "bin/glnxa64/libmwmathspec.so", "bin/glnxa64/libmwlapack.so", "bin/glnxa64/libmwblas.so",
                  "bin/glnxa64/mkl.so")
REQUIRED_ACTIONS = ("actions/checkout", "matlab-actions/setup-matlab", "matlab-actions/run-command",
                    "actions/upload-artifact")
GATED_ENV = {"MKL_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_CBWR": "COMPATIBLE"}
WARMUP_BYTES = 42085 * 8  # effective_warmup.m writes exactly 42085 binary64 words
OPEN_OK = "GRAPH_GATE_OPEN_OK"
CLOSE_OK = "GRAPH_GATE_PASS"
REFUSED = "GRAPH_GATE_REFUSED"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_pins(path=PINS):
    """Parse the pins file strictly. Returns a dict; raises ValueError on any malformed or missing row."""
    data = pathlib.Path(path).read_bytes().decode("utf-8")
    require(data.endswith("\n") and "\r" not in data, "pins file must be LF lines ending in LF")
    pins = {"files": {}, "actions": {}, "bundles": []}
    for number, line in enumerate(data[:-1].split("\n"), 1):
        if not line or line.startswith("#"):
            continue
        row = line.split("\t")
        kind = row[0]
        where = f"pins line {number}"
        if kind in ("release", "version", "mkl_version", "toolcache"):
            require(len(row) == 2 and row[1] and row[1] == row[1].strip() and kind not in pins, f"{where}: {kind}")
            pins[kind] = row[1]
        elif kind == "file":
            require(len(row) == 4 and HEX.fullmatch(row[2]) and (row[3] == "-" or re.fullmatch(r"[1-9][0-9]*", row[3]))
                    and row[1] not in pins["files"] and not row[1].startswith("/") and ".." not in row[1].split("/"),
                    f"{where}: file")
            pins["files"][row[1]] = (row[2], None if row[3] == "-" else int(row[3]))
        elif kind == "action":
            require(len(row) == 4 and SHA.fullmatch(row[2]) and row[3] == "-" and row[1] not in pins["actions"],
                    f"{where}: action")
            pins["actions"][row[1]] = row[2]
        elif kind == "bundle":
            require(len(row) == 4 and HEX.fullmatch(row[3]) and ".." not in row[2].split("/")
                    and not row[2].startswith("/"), f"{where}: bundle")
            pins["bundles"].append((row[1], row[2], row[3]))
        else:
            raise ValueError(f"{where}: unknown kind {kind!r}")
    for key in ("release", "version", "mkl_version", "toolcache"):
        require(key in pins, f"pins file has no {key} row")
    require(pins["toolcache"].startswith("/") and pins["toolcache"] == os.path.normpath(pins["toolcache"]),
            "toolcache must be an absolute normal path")
    require(set(REQUIRED_FILES) <= set(pins["files"]), "pins file misses a required MATLAB file")
    require(pins["files"]["bin/glnxa64/mkl.so"][1] is not None, "mkl.so pin carries no size")
    require(set(REQUIRED_ACTIONS) <= set(pins["actions"]), "pins file misses a required action")
    for owner_repo, _, _ in pins["bundles"]:
        require(owner_repo in pins["actions"], f"bundle of an unpinned action {owner_repo}")
    require(pins["bundles"], "pins file has no action bundle rows")
    return pins


def mkl_pin(pins):
    sha, size = pins["files"]["bin/glnxa64/mkl.so"]
    return {"provider": "bin/glnxa64/mkl.so", "sha256": sha, "size": size, "version": pins["mkl_version"]}


def load_validator(vendor=VENDOR):
    spec = importlib.util.spec_from_file_location("graph_gate_hash_loaded", pathlib.Path(vendor) / "hash_loaded.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def vendored_problems(pins, vendor=VENDOR):
    """Recorded bytes of the vendored files, and their own constants against the pins file."""
    vendor = pathlib.Path(vendor)
    problems = []
    listed = {}
    for line in (vendor / "VENDORED.txt").read_text().splitlines():
        if line.startswith("#") or not line:
            continue
        parts = line.split("  ")
        if len(parts) != 4 or parts[2] != "<-" or not HEX.fullmatch(parts[0]):
            problems.append(f"VENDORED.txt line not understood: {line[:60]}")
            continue
        listed[parts[1]] = parts[0]
    present = sorted(p.name for p in vendor.iterdir() if p.name != "VENDORED.txt" and p.name != "__pycache__")
    if sorted(listed) != present:
        problems.append(f"vendored file set {present} differs from VENDORED.txt {sorted(listed)}")
    for name, digest in sorted(listed.items()):
        path = vendor / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            problems.append(f"vendor/{name} is not the recorded bytes")
    module = load_validator(vendor)
    pin = mkl_pin(pins)
    if module.current_pin() != pin:
        problems.append(f"vendor/hash_loaded.py pin {module.current_pin()} differs from pins.tsv {pin}")
    if str(module.MATLAB_ROOT) != pins["toolcache"]:
        problems.append(f"vendor/hash_loaded.py MATLAB_ROOT {module.MATLAB_ROOT} differs from pins.tsv toolcache")
    if f"'{pins['mkl_version']}'" not in (vendor / "check_effective_mkl.m").read_text():
        problems.append("vendor/check_effective_mkl.m does not require the pinned mkl_version")
    return problems


def env_problems(environ=None):
    environ = os.environ if environ is None else environ
    problems = [f"{key}={environ.get(key)!r}, expected {value!r}" for key, value in GATED_ENV.items()
                if environ.get(key) != value]
    for key in ("MKL_VERBOSE", "MKL_DOMAIN_NUM_THREADS", "MKL_DYNAMIC", "MKL_ENABLE_INSTRUCTIONS", "LD_PRELOAD"):
        if key in environ:
            problems.append(f"{key} is set")
    return problems


def judge(out, phases, pins, vendor=VENDOR, environ=None):
    """Validate probe phases with the vendored validator and the pins-file pin. Returns the report text."""
    environ = os.environ if environ is None else environ
    module = load_validator(vendor)
    root = pathlib.PurePosixPath(pins["toolcache"])
    with tempfile.TemporaryDirectory(prefix="graph-gate-", dir=environ.get("RUNNER_TEMP") or None) as scratch:
        scratch = pathlib.Path(scratch)
        for source, name in zip(phases, module.PHASES):
            shutil.copyfile(out / source, scratch / name)
        evidence = module.structural(scratch, root, mkl_pin(pins))
        listing = module.post_run(evidence, str(root))
    backend, profile = module.verdict_texts(evidence, environ.get("MKL_CBWR"))
    (out / ("loaded_library_hashes_" + phases[-1].removeprefix("mkl_"))).write_text(listing)
    require(profile == module.PROFILE_MATCH + "\n", "effective profile: " + profile.rstrip("\n"))
    values = evidence["after"]["values"]
    return (f"provider\t{evidence['provider']}\t{evidence['digest']}\t{evidence['before']['identity'][2]}\n"
            f"profile\t{profile.rstrip()}\n"
            f"dynamic\t{values[module.DYNAMIC_QUERY]}\n"
            f"version\t{values[module.VERSION_QUERY]}\n"
            # Record only: which object owns dgemm_/ddot_/dgeqrf_/dpotrf_. MATLAB's own wrapper libraries
            # (libmwblas, libmwlapack) own the global names; the CPM wrapper-to-provider proof is not ported.
            f"backend_record\t{backend.rstrip()}\n")


def session_problems(out):
    """The two MATLAB gate sessions must report the same release, BLAS, LAPACK, root and thread limit."""
    import json
    sessions = [json.loads((out / f"session_{phase}.json").read_text()) for phase in ("before", "after")]
    problems = []
    for key in ("release", "blas", "lapack", "matlabroot", "provider", "dynamic"):
        if sessions[0].get(key) != sessions[1].get(key):
            problems.append(f"MATLAB gate sessions differ in {key}")
    for phase, session in zip(("before", "after"), sessions):
        if session.get("maxNumCompThreads") != 1:
            problems.append(f"{phase} session maxNumCompThreads={session.get('maxNumCompThreads')}")
    return problems


def run_open(out, pins, vendor=VENDOR, environ=None):
    text = judge(out, ("mkl_before.tsv", "mkl_before.tsv"), pins, vendor, environ)
    size = (out / "warmup_before.bin").stat().st_size
    require(size == WARMUP_BYTES, f"warmup_before.bin has {size} bytes, expected {WARMUP_BYTES}")
    return OPEN_OK + "\n" + text


def run_close(out, pins, vendor=VENDOR, environ=None):
    before, after = (out / "warmup_before.bin").read_bytes(), (out / "warmup_after.bin").read_bytes()
    require(len(before) == WARMUP_BYTES and before == after,
            "warm-up words differ between the opening and closing MATLAB sessions")
    problems = session_problems(out)
    require(not problems, "; ".join(problems))
    text = judge(out, ("mkl_before.tsv", "mkl_after.tsv"), pins, vendor, environ)
    return CLOSE_OK + "\n" + text + f"warmup\t{hashlib.sha256(before).hexdigest()}\t{len(before)}\n"


def main(argv):
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    command, args = argv[0], argv[1:]
    try:
        pins = read_pins()
        if command == "check" and not args:
            problems = vendored_problems(pins) + env_problems()
            require(not problems, "; ".join(problems))
            print(f"pins and vendored gate agree: MATLAB {pins['version']}, MKL {pins['mkl_version']}")
        elif command == "value" and len(args) == 1:
            require(args[0] in ("release", "version", "mkl_version", "toolcache"), "unknown key")
            print(pins[args[0]])
        elif command == "files-sha256" and len(args) == 1:
            for path, (digest, _) in sorted(pins["files"].items()):
                print(f"{digest}  {args[0]}/{path}")
        elif command == "files-size" and len(args) == 1:
            for path, (_, size) in sorted(pins["files"].items()):
                if size is not None:
                    print(f"{size}  {args[0]}/{path}")
        elif command == "bundles-sha256" and len(args) == 1:
            for owner_repo, path, digest in pins["bundles"]:
                print(f"{digest}  {args[0]}/{owner_repo}/{pins['actions'][owner_repo]}/{path}")
        elif command in ("open", "close") and len(args) == 1:
            out = pathlib.Path(args[0])
            verdict = out / f"gate_{command}.txt"
            verdict.write_text(REFUSED + ": not judged\n")
            try:
                text = (run_open if command == "open" else run_close)(out, pins)
            except (OSError, ValueError, KeyError) as exc:
                verdict.write_text(f"{REFUSED}: {type(exc).__name__}: {exc}\n")
                raise
            verdict.write_text(text)
            print(text, end="")
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except (OSError, ValueError, KeyError) as exc:
        print(f"{REFUSED}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
