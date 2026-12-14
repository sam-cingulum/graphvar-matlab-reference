"""The graph harness's pins file reader and gate verdicts. Python 3 standard library only; run with python3 -I.

usage:
  pins.py check                      the pins file is well formed, the vendored gate files are the recorded
                                     bytes, and their own constants agree with the pins file; the job's MKL/OMP
                                     environment is the gated one (exit 1 otherwise)
  pins.py value KEY                  print one value: release, version, mkl_version, toolcache
  pins.py files-sha256 MATLAB_ROOT   sha256sum -c lines for every pinned MATLAB file under MATLAB_ROOT
  pins.py files-size MATLAB_ROOT     "SIZE  PATH" lines for every pinned file that carries a size
  pins.py bundles-sha256 ACTIONS_DIR sha256sum -c lines for every pinned action bundle under ACTIONS_DIR
  pins.py open OUT                   judge OUT/mkl_before.tsv and OUT/wrapper_before.tsv (the opening in-MATLAB
                                     probes) on their own
  pins.py close OUT                  judge the opening and closing probes together and the two warm-up files

The open and close verdicts use the vendored CPM validator (vendor/hash_loaded.py, byte for byte) with the pin
taken from this file: structural() for the probe records, post_run() for the files on disk after MATLAB exits,
verdict_texts() for the effective profile (thread getters 1, MKL_CBWR_Get BRANCH and ALL = AUTO 2, dynamic flag
unchanged). Then the backend rule WRAPPER_TO_PROVIDER (Sam's CPM rule of 30 Nov 2026, as the CPM V1433
verify_effective.py enforces it): the global dgemm_/ddot_/dgeqrf_/dpotrf_ are MATLAB's libmwblas.so and
libmwlapack.so, and the vendored CPM wrapper-target reader (vendor/wrapper_target.py, byte for byte) proves from
wrapper_<phase>.tsv that each of the four wrappers dispatches into the qualified mkl.so, with equal chains in both
phases; the wrapper files are the pinned bytes and the files the records name. The opening probes are judged
alone (staged as both phases) so a wrong build, profile or wrapper target stops the job before its battery runs.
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
# Backend rule WRAPPER_TO_PROVIDER (Sam's CPM rule of 30 Nov 2026, the CPM V1433 verify_effective.py backend()):
# each global BLAS/LAPACK entry point is MATLAB's own wrapper, and the CPM wrapper-target reader proves that the
# wrapper dispatches into the qualified mkl.so, in both gate sessions, with equal chains.
BACKEND_RULE = "WRAPPER_TO_PROVIDER"
WRAPPER_OF = {"dgemm_": "libmwblas.so", "ddot_": "libmwblas.so", "dgeqrf_": "libmwlapack.so", "dpotrf_": "libmwlapack.so"}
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


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_validator(vendor=VENDOR):
    return load_module("graph_gate_hash_loaded", pathlib.Path(vendor) / "hash_loaded.py")


def load_wrapper_reader(vendor=VENDOR):
    return load_module("graph_gate_wrapper_target", pathlib.Path(vendor) / "wrapper_target.py")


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
    if load_wrapper_reader(vendor).ENTRY != WRAPPER_OF:
        problems.append("vendor/wrapper_target.py entry points differ from the gate's WRAPPER_OF")
    return problems


def env_problems(environ=None):
    environ = os.environ if environ is None else environ
    problems = [f"{key}={environ.get(key)!r}, expected {value!r}" for key, value in GATED_ENV.items()
                if environ.get(key) != value]
    for key in ("MKL_VERBOSE", "MKL_DOMAIN_NUM_THREADS", "MKL_DYNAMIC", "MKL_ENABLE_INSTRUCTIONS", "LD_PRELOAD"):
        if key in environ:
            problems.append(f"{key} is set")
    return problems


def matlab_root(out, pins):
    """The canonical MATLAB root that enforce_pins.sh found and wrote to OUT/matlab_root.txt."""
    text = (out / "matlab_root.txt").read_text()
    require(text.endswith("\n") and text.count("\n") == 1 and "\r" not in text, "matlab_root.txt malformed")
    root = pathlib.PurePosixPath(text[:-1])
    require(root.is_absolute() and str(root) == text[:-1] and pathlib.PurePosixPath(pins["toolcache"]) in root.parents,
            f"MATLAB root {text[:-1]!r} is not under the pinned toolcache")
    return root


def file_record(path):
    """(path, device, inode, size, sha256) of a file, refused if it changes while it is hashed (CPM file_record)."""
    with open(path, "rb") as handle:
        first = os.fstat(handle.fileno())
        digest = hashlib.sha256()
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
        last = os.fstat(handle.fileno())
    require((first.st_dev, first.st_ino, first.st_size) == (last.st_dev, last.st_ino, last.st_size)
            and os.stat(path).st_ino == first.st_ino, f"{path} changed while hashing")
    return str(path), str(first.st_dev), str(first.st_ino), str(first.st_size), digest.hexdigest()


def backend_owner_problems(evidence, root, module):
    """WRAPPER_TO_PROVIDER, ownership half: in each phase the provider handle's dgemm_/ddot_/dgeqrf_/dpotrf_ are
    executable code of the qualified provider, and the global ones are MATLAB's wrapper (libmwblas.so,
    libmwlapack.so under the MATLAB root), as in the CPM verify_effective.py backend()."""
    problems = []
    for phase in ("before", "after"):
        owners = evidence[phase]["owners"]
        for name, library in WRAPPER_OF.items():
            owner, perms = owners["provider", name]
            if owner != evidence["provider"] or not module.EXECUTABLE.fullmatch(perms):
                problems.append(f"{phase}: provider-handle {name} owned by {owner} ({perms})")
            owner, perms = owners["global", name]
            if owner != str(root / "bin" / "glnxa64" / library) or not module.EXECUTABLE.fullmatch(perms):
                problems.append(f"{phase}: global {name} owned by {owner} ({perms}), not MATLAB's {library}")
    return problems


def wrapper_proof(out, records, root, evidence, pins, vendor, scratch_parent):
    """WRAPPER_TO_PROVIDER, dispatch half: the CPM wrapper-target reader (vendor/wrapper_target.py, byte for byte)
    on the given (mkl record, wrapper record) pair of each phase must prove that all four wrappers reach the
    qualified provider (same path, device:inode, size and in-process SHA-256 as the CPM validator found), with
    equal chains in both phases. The wrapper files the records name must be the files on disk, and those files
    must be the pinned bytes. Returns the reader's verdict line."""
    reader = load_wrapper_reader(vendor)
    with tempfile.TemporaryDirectory(prefix="graph-gate-wrapper-", dir=scratch_parent) as scratch:
        scratch = pathlib.Path(scratch)
        for (mkl, wrapper), phase in zip(records, ("before", "after")):
            shutil.copyfile(out / mkl, scratch / f"mkl_{phase}.tsv")
            shutil.copyfile(out / wrapper, scratch / f"wrapper_{phase}.tsv")
        verdict = reader.compute(scratch, str(root))
    dev, inode, size = evidence["before"]["identity"]
    head = f"{reader.PROVEN} | {evidence['provider']} {dev}:{inode} size={size} sha256={evidence['digest']} | "
    require(verdict.startswith(head), f"backend rule {BACKEND_RULE}: {verdict.strip()[:400]}")
    on_disk = {}
    for library in sorted(set(WRAPPER_OF.values())):
        relative = f"bin/glnxa64/{library}"
        path, dev, inode, size, digest = file_record(pathlib.Path(str(root)) / relative)
        require(digest == pins["files"][relative][0], f"{library} on disk is not the pinned bytes")
        on_disk[path] = (dev, inode, size)
    for _, wrapper in records:
        for row in (out / wrapper).read_text().splitlines():
            row = row.split("\t")
            if row[0] == "wrapper":
                require(len(row) == 6 and row[2] in on_disk and tuple(row[3:6]) == on_disk[row[2]],
                        f"{wrapper}: wrapper {row[1]} identity differs from the file on disk")
    return verdict


def judge(out, phases, pins, vendor=VENDOR, environ=None):
    """Validate probe phases with the vendored validator and the pins-file pin, then the backend rule
    WRAPPER_TO_PROVIDER with the vendored wrapper-target reader. phases: (mkl record, wrapper record) for the
    before and after phase. Returns the report text and the wrapper-target verdict line."""
    environ = os.environ if environ is None else environ
    module = load_validator(vendor)
    base = pathlib.PurePosixPath(pins["toolcache"])
    root = matlab_root(out, pins)
    scratch_parent = environ.get("RUNNER_TEMP") or None
    with tempfile.TemporaryDirectory(prefix="graph-gate-", dir=scratch_parent) as scratch:
        scratch = pathlib.Path(scratch)
        for (source, _), name in zip(phases, module.PHASES):
            shutil.copyfile(out / source, scratch / name)
        evidence = module.structural(scratch, base, mkl_pin(pins))
        listing = module.post_run(evidence, str(base))
    backend, profile = module.verdict_texts(evidence, environ.get("MKL_CBWR"))
    (out / ("loaded_library_hashes_" + phases[-1][0].removeprefix("mkl_"))).write_text(listing)
    require(profile == module.PROFILE_MATCH + "\n", "effective profile: " + profile.rstrip("\n"))
    problems = backend_owner_problems(evidence, root, module)
    require(not problems, f"backend rule {BACKEND_RULE}: " + "; ".join(problems))
    wrappers = wrapper_proof(out, phases, root, evidence, pins, vendor, scratch_parent)
    values = evidence["after"]["values"]
    return (f"provider\t{evidence['provider']}\t{evidence['digest']}\t{evidence['before']['identity'][2]}\n"
            f"profile\t{profile.rstrip()}\n"
            f"dynamic\t{values[module.DYNAMIC_QUERY]}\n"
            f"version\t{values[module.VERSION_QUERY]}\n"
            f"backend_rule\t{BACKEND_RULE}\n"
            f"wrapper_target\t{wrappers.rstrip()}\n"
            # Record only: the CPM validator's OWNS_ALL verdict, which MATLAB's wrappers are expected to fail.
            f"backend_record\t{backend.rstrip()}\n"), wrappers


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
    before = ("mkl_before.tsv", "wrapper_before.tsv")
    text, wrappers = judge(out, (before, before), pins, vendor, environ)
    (out / "wrapper_target_open.txt").write_text(wrappers)
    size = (out / "warmup_before.bin").stat().st_size
    require(size == WARMUP_BYTES, f"warmup_before.bin has {size} bytes, expected {WARMUP_BYTES}")
    return OPEN_OK + "\n" + text


def run_close(out, pins, vendor=VENDOR, environ=None):
    before, after = (out / "warmup_before.bin").read_bytes(), (out / "warmup_after.bin").read_bytes()
    require(len(before) == WARMUP_BYTES and before == after,
            "warm-up words differ between the opening and closing MATLAB sessions")
    problems = session_problems(out)
    require(not problems, "; ".join(problems))
    text, wrappers = judge(out, (("mkl_before.tsv", "wrapper_before.tsv"), ("mkl_after.tsv", "wrapper_after.tsv")),
                           pins, vendor, environ)
    (out / "wrapper_target.txt").write_text(wrappers)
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
