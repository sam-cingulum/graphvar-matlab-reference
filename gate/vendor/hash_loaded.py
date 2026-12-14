"""Validate per-phase mapped-provider evidence and hash library bytes post-run.

The native probe measures mapped identity during MATLAB execution. File
digests here are post-run observations, not before/after content measurements.
Provider qualification alone does not qualify numerical or thread behavior.

Rulings of 29 Nov 2026 (Sam, after the no-MATLAB export inventory):
- The provider must be the pinned build: bin/glnxa64/mkl.so of MATLAB R2026b
  Update 1, with the in-process SHA-256 and size of the inventory (PIN_SHA256,
  PIN_SIZE) and a version string naming oneMKL 2025.3 build 20251007. Any other
  build is UNQUALIFIED (fail closed).
- Thread line: the internal getters mkl_serv_get_max_threads and
  mkl_serv_domain_get_max_threads (BLAS and LAPACK) must report 1 before and
  after, and mkl_serv_get_dynamic is recorded (0 or 1, and unchanged). MATLAB's
  mkl.so does not export the public MKL_Get_Max_Threads family. Getters only.
- CBWR line: MKL_CBWR_Get(MKL_CBWR_BRANCH) and MKL_CBWR_Get(MKL_CBWR_ALL) must
  both report MKL_CBWR_AUTO (2) before and after: the effective mode MKL runs,
  not the MKL_CBWR label requested. The label (COMPATIBLE, or unset) is only
  checked to be a supported one. The approved CPU model is a separate check
  (workflow, compare_arms.py). Raw values are recorded in effective_records.txt
  for every run, qualified or not.
The script exits 1 unless the provider evidence is qualified; the profile
verdict is in effective_profile.txt (EFFECTIVE_PROFILE_MATCH).

The probe also prints the pinned header digests and every domain/CBWR constant
it passes or compares (exact values and header lines are required here), each
queried symbol's executable mapping in the provider before and after the
queries (r-x, exact path), and an in-process SHA-256 of the provider file
before and after, which must equal each other, the pin and the post-run digest.
Which object owns the measured BLAS/LAPACK entry points (dgemm_, ddot_,
dgeqrf_, dpotrf_) is a separate verdict in backend_ownership.txt: every entry
point must resolve, through the provider handle, to an executable mapping of
the provider itself, and the global scope must either not define it or resolve
it to the same provider. Runtime execution by MKL is shown only by the verbose
arm's MKL_VERBOSE records.

structural() is the single pure validator of the raw probe phases: it reads
only the two record files and never the filesystem they describe.
arm_receipt.py imports it, and verdict_texts(), records_text() and
check_hash_listing(), so a receipt re-derives every summary byte from the same
code. Only post_run() looks at the files on disk (canonical on-disk path,
regular file, dev/inode/size equal to the probe's identity, unchanged while
hashed, post-run bytes); its refusals are written as PostRunError and cannot be
re-checked offline.
"""
import hashlib
import os
import pathlib
import re
import stat
import sys

# MATLAB R2026b's mkl.so exports the internal spellings only (inventory run
# 46253901459), by-value C ABI: int mkl_serv_get_max_threads(void),
# int mkl_serv_domain_get_max_threads(int), int mkl_serv_get_dynamic(void).
THREAD_QUERIES = {
    "mkl_serv_get_max_threads",
    "mkl_serv_domain_get_max_threads:BLAS",
    "mkl_serv_domain_get_max_threads:LAPACK",
}
DYNAMIC_QUERY = "mkl_serv_get_dynamic"
VERSION_QUERY = "MKL_Get_Version_String"
CBWR_QUERIES = {"MKL_CBWR_Get:BRANCH", "MKL_CBWR_Get:ALL"}
EXPECTED = THREAD_QUERIES | CBWR_QUERIES | {DYNAMIC_QUERY, VERSION_QUERY}
# mkl_types.h (SHA256 0039030497854ba329fe20f6a89bef50c9ab3901f44a1aaef39fbc842a1a0cc4)
# The effective mode that the CBWR line requires is MKL_CBWR_AUTO (2). The job
# label requested through MKL_CBWR is recorded, never the verdict: COMPATIBLE,
# or None (unset, "DEFAULT").
CBWR_AUTO = 2
CBWR_LABELS = {0: "OFF", 1: "BRANCH_OFF", 2: "AUTO", 3: "COMPATIBLE", 4: "SSE2", 8: "SSE4_2",
               10: "AVX2", 12: "AVX512", 14: "AVX512_E1", 15: "AVX10"}
JOB_LABELS = ("COMPATIBLE", None)
# The one build the rulings cover: MATLAB R2026b Update 1 mkl.so, identical on
# ubuntu-22.04 and ubuntu-24.04 (inventory run 46253901459, files.tsv).
PIN_PROVIDER = "bin/glnxa64/mkl.so"
PIN_SHA256 = "afbb1eb0bf3423ab2b049f10047f1d89de097848ded1dd25db060baf81427d04"
PIN_SIZE = 59532072
PIN_VERSION = "Version 2025.3-Product Build 20251007"
SYMBOLS = ("mkl_serv_get_max_threads", "mkl_serv_domain_get_max_threads", "mkl_serv_get_dynamic",
           "MKL_Get_Version_String", "MKL_CBWR_Get")
HEADERS = {"mkl_service.h": "02ff230034b626727576886decbdce2a01b76728e59b9d708e884d5bd153e2c7",
           "mkl_types.h": "0039030497854ba329fe20f6a89bef50c9ab3901f44a1aaef39fbc842a1a0cc4"}
CONSTANTS = {"MKL_DOMAIN_BLAS": ("1", "mkl_types.h:119"), "MKL_DOMAIN_LAPACK": ("5", "mkl_types.h:123"),
             "MKL_CBWR_BRANCH": ("1", "mkl_types.h:128"), "MKL_CBWR_ALL": ("-1", "mkl_types.h:129"),
             "MKL_CBWR_BRANCH_OFF": ("1", "mkl_types.h:137"), "MKL_CBWR_AUTO": ("2", "mkl_types.h:138"),
             "MKL_CBWR_COMPATIBLE": ("3", "mkl_types.h:139")}
BACKEND = ("dgemm_", "ddot_", "dgeqrf_", "dpotrf_")
EXECUTABLE = re.compile(r"r-x[ps]")
KNOWN = {"library", "query", "provider_precheck", "provider_postcheck", "query_unavailable", "header",
         "constant", "symbol", "digest", "digest_unavailable", "backend", "native_getenv", "noload_unavailable",
         "unqualified_record"}
BACKEND_OWNED = "BACKEND_PROVIDER_OWNS_ALL"
BACKEND_UNPROVEN = "BACKEND_UNPROVEN"
PROFILE_MATCH = "EFFECTIVE_PROFILE_MATCH"
PROFILE_MISMATCH = "EFFECTIVE_PROFILE_MISMATCH"
QUALIFIED = "SAME_MAPPED_PROVIDER_BEFORE_AFTER"
UNQUALIFIED = "UNQUALIFIED_PROVIDER_EVIDENCE"
MATLAB_ROOT = pathlib.PurePosixPath("/opt/hostedtoolcache/MATLAB")
PHASES = ("mkl_before.tsv", "mkl_after.tsv")


def require(condition, message):
    if not condition:
        raise ValueError(message)


class PostRunError(ValueError):
    """A refusal that depends on the files on disk after MATLAB exits."""


def identity(st):
    return st.st_dev, st.st_ino, st.st_size


def canonical(name, root):
    """Exact, absolute, dot-free path strictly inside the MATLAB root (no filesystem access)."""
    path = pathlib.PurePosixPath(name)
    return (str(path) == name and path.is_absolute() and ".." not in path.parts
            and path != root and path.is_relative_to(root))


def current_pin():
    """The pinned build, read from the module constants when called."""
    return {"provider": PIN_PROVIDER, "sha256": PIN_SHA256, "size": PIN_SIZE, "version": PIN_VERSION}


INT_VALUE = re.compile(r"-?(0|[1-9][0-9]{0,9})")


def parse_phase(data, root, pin=None):
    """Pure structural validation of one probe phase (the record file's bytes only)."""
    pin = pin or current_pin()
    text = data.decode("utf-8")
    require(text.endswith("\n") and "\r" not in text, "empty or malformed record stream")
    libraries = {}
    queries = {}
    checks = []
    headers, constants, symbols, digests, backends = {}, {}, {}, {}, {}
    for index, line in enumerate(text[:-1].split("\n")):
        row = line.split("\t")
        kind = row[0]
        require(kind in KNOWN, "unknown probe record")
        if kind == "header":
            require(len(row) == 3 and row[1] in HEADERS and row[1] not in headers, "invalid header record")
            headers[row[1]] = (index, row[2])
        elif kind == "constant":
            require(len(row) == 4 and row[1] in CONSTANTS and row[1] not in constants, "invalid constant record")
            constants[row[1]] = (index, (row[2], row[3]))
        elif kind == "symbol":
            require(len(row) == 5 and row[1] in ("precheck", "postcheck") and row[2] in SYMBOLS
                    and (row[1], row[2]) not in symbols, "invalid symbol record")
            require(EXECUTABLE.fullmatch(row[4]) is not None, "symbol not in an executable mapping")
            symbols[row[1], row[2]] = (index, row[3])
        elif kind == "digest":
            require(len(row) == 5 and row[1] in ("precheck", "postcheck") and row[1] not in digests
                    and re.fullmatch(r"[0-9a-f]{64}", row[3]) and re.fullmatch(r"[1-9][0-9]*", row[4]),
                    "invalid digest record")
            digests[row[1]] = (index, row[2], row[3], int(row[4]))
        elif kind == "digest_unavailable":
            raise ValueError("in-process provider digest unavailable")
        elif kind == "noload_unavailable":
            # A loaded MATLAB math library that cannot be re-opened without loading
            # was never searched for the query names: the provider set is incomplete.
            raise ValueError("noload_unavailable: loaded library not searched")
        elif kind == "unqualified_record":
            # Raw CBWR reads the probe takes when the provider set is unqualified.
            # They are records for effective_records.txt only and may never sit in a
            # phase that claims a qualified provider.
            raise ValueError("raw CBWR record in a phase that is not unqualified")
        elif kind == "backend":
            require(len(row) == 5 and row[1] in ("provider", "global") and row[2] in BACKEND
                    and (row[1], row[2]) not in backends, "invalid backend record")
            backends[row[1], row[2]] = (index, row[3], row[4])
        elif kind == "native_getenv":
            require(len(row) == 3, "invalid native_getenv record")
        elif kind == "library":
            require(len(row) == 5, "invalid library identity columns")
            _, name, *fields = row
            require(all(re.fullmatch(r"0|[1-9][0-9]*", value) for value in fields),
                    "invalid library identity integers")
            reported = tuple(map(int, fields))
            require(reported[1] > 0 and reported[2] > 0, "nonpositive library inode or size")
            require(canonical(name, root), "library outside canonical MATLAB root")
            require(all(seen == reported for _, seen in libraries.get(name, [])),
                    "library identity changed within the phase")
            libraries.setdefault(name, []).append((index, reported))
        elif kind == "query":
            require(len(row) == 4, "invalid query columns")
            _, name, value, provider = row
            require(name in EXPECTED and name not in queries, "unknown or duplicate query")
            if name in THREAD_QUERIES:
                require(re.fullmatch(r"[1-9][0-9]{0,9}", value) is not None
                        and int(value) <= 2147483647, "invalid positive C int thread limit")
            elif name in CBWR_QUERIES:
                require(INT_VALUE.fullmatch(value) is not None
                        and -2147483648 <= int(value) <= 2147483647, "invalid C int CBWR value")
            elif name == DYNAMIC_QUERY:
                require(value in ("0", "1"), "invalid dynamic flag")
            else:
                require(bool(value.strip()), "empty version")
            require(canonical(provider, root), "noncanonical query provider")
            queries[name] = (index, provider, value)
        elif kind in ("provider_precheck", "provider_postcheck"):
            require(row == [kind, "same_mapped_provider"], "unqualified provider check")
            checks.append((kind, index))
        elif kind == "query_unavailable":
            raise ValueError("unavailable query")
    require(set(queries) == EXPECTED, "missing query")
    require([kind for kind, _ in checks] == ["provider_precheck", "provider_postcheck"],
            "missing, duplicate or unordered provider checks")
    pre, post = (index for _, index in checks)
    positions = [index for index, _, _ in queries.values()]
    require(pre < min(positions) <= max(positions) < post, "queries outside provider checks")
    paths = {path for _, path, _ in queries.values()}
    require(len(paths) == 1, "mixed query providers")
    provider = next(iter(paths))
    require(provider in libraries, "provider has no identity in this phase")
    observations = libraries[provider]
    require({k: v for k, (_, v) in headers.items()} == HEADERS, "header pins differ")
    require({k: v for k, (_, v) in constants.items()} == CONSTANTS, "domain or CBWR constants differ")
    require(all(index < pre for index, _ in headers.values())
            and all(index < pre for index, _ in constants.values()), "pins printed after the provider check")
    require(set(symbols) == {(phase, name) for phase in ("precheck", "postcheck") for name in SYMBOLS},
            "missing symbol mapping record")
    require(all(path == provider for _, path in symbols.values()), "symbol mapped outside the query provider")
    require(all(pre < symbols["precheck", name][0] < min(positions) for name in SYMBOLS)
            and all(max(positions) < symbols["postcheck", name][0] < post for name in SYMBOLS),
            "symbol mapping records outside their checks")
    require(set(digests) == {"precheck", "postcheck"}, "missing in-process provider digest")
    require(pre < digests["precheck"][0] < min(positions) and max(positions) < digests["postcheck"][0] < post,
            "in-process digests outside their checks")
    require(all(d[1] == provider for d in digests.values()), "digest of a different provider")
    require(digests["precheck"][2:] == digests["postcheck"][2:], "provider bytes changed during the queries")
    require(digests["precheck"][3] == observations[0][1][2], "digest size differs from provider identity")
    # The pinned build, or nothing: the getters' spelling, the thread rule and the
    # AUTO expectation are rulings about this one mkl.so (fail closed otherwise).
    require(provider.endswith("/" + pin["provider"]), "provider is not the pinned mkl.so path")
    require(digests["precheck"][2] == pin["sha256"] and digests["precheck"][3] == pin["size"]
            and observations[0][1][2] == pin["size"], "provider bytes are not the pinned MKL build")
    require(pin["version"] in queries[VERSION_QUERY][2], "provider version string is not the pinned MKL build")
    require(set(backends) == {(scope, name) for scope in ("provider", "global") for name in BACKEND},
            "missing backend ownership record")
    require(all(index > post for index, _, _ in backends.values()), "backend records before the postcheck")
    require(any(pre < index < min(positions) for index, _ in observations)
            and any(max(positions) < index < post for index, _ in observations),
            "provider identity does not bracket queries")
    owners = {key: (owner, perms) for key, (_, owner, perms) in backends.items()}
    return {"provider": provider, "identity": observations[0][1],
            "libraries": {path: entries[0][1] for path, entries in libraries.items()},
            "values": {name: value for name, (_, _, value) in queries.items()},
            "digest": digests["precheck"][2], "owners": owners}


def structural(out, root=MATLAB_ROOT, pin=None):
    """Every check on the two raw phases that needs no file but the record files."""
    phases = []
    for name in PHASES:
        data = (out / name).read_bytes()
        try:
            phases.append(parse_phase(data, root, pin))
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}") from None
    before, after = phases
    require(before["provider"] == after["provider"] and before["identity"] == after["identity"],
            "provider changed across phases")
    require(before["digest"] == after["digest"], "provider bytes changed across phases")
    for path in before["libraries"].keys() & after["libraries"].keys():
        require(before["libraries"][path] == after["libraries"][path], "library changed across phases")
    return {"provider": before["provider"], "digest": before["digest"],
            "libraries": before["libraries"] | after["libraries"], "before": before, "after": after}


def post_run(evidence, root):
    """Hash every observed library after MATLAB exits; the only filesystem checks."""
    lines = []
    try:
        require(pathlib.Path(root).resolve(strict=True) == pathlib.Path(root), "MATLAB root not canonical on disk")
        for name in sorted(evidence["libraries"]):
            expected = evidence["libraries"][name]
            path = pathlib.Path(name)
            require(path.resolve(strict=True) == path, "library path not canonical on disk")
            with path.open("rb") as handle:
                st = os.fstat(handle.fileno())
                require(stat.S_ISREG(st.st_mode) and identity(st) == expected,
                        "library identity differs from post-run stat")
                digest = hashlib.sha256()
                for block in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(block)
                require(identity(os.fstat(handle.fileno())) == expected
                        and identity(path.stat()) == expected,
                        "library changed during post-run hash")
            if name == evidence["provider"]:
                require(digest.hexdigest() == evidence["digest"],
                        "post-run provider digest differs from in-process digest")
            lines.append(f"{digest.hexdigest()}\t{name}\n")
    except (OSError, ValueError) as exc:
        raise PostRunError(f"{type(exc).__name__}: {exc}") from None
    return "".join(lines)


def check_hash_listing(text, evidence):
    """The post-run listing must hold exactly the observed libraries, in order, and the in-process digest."""
    require(text.endswith("\n") and "\r" not in text, "library hash listing malformed")
    rows = [line.split("\t") for line in text[:-1].split("\n")]
    require(all(len(row) == 2 and re.fullmatch(r"[0-9a-f]{64}", row[0]) for row in rows),
            "library hash listing grammar")
    require([row[1] for row in rows] == sorted(evidence["libraries"]), "library hash listing paths")
    require(dict((row[1], row[0]) for row in rows)[evidence["provider"]] == evidence["digest"],
            "post-run provider digest differs from in-process digest")


def backend_problems(phase, owners, provider):
    problems = []
    for name in BACKEND:
        owner, perms = owners["provider", name]
        if owner != provider or EXECUTABLE.fullmatch(perms) is None:
            problems.append(f"{phase} {name} owned by {owner} ({perms})")
        # A global definition elsewhere would make the BLAS/LAPACK backend
        # ambiguous; global absence (RTLD_LOCAL loading) is acceptable.
        owner, perms = owners["global", name]
        if not ((owner, perms) == ("unresolved", "-")
                or (owner == provider and EXECUTABLE.fullmatch(perms) is not None)):
            problems.append(f"{phase} global {name} owned by {owner} ({perms})")
    return problems


def backend_summary(owners):
    return "; ".join(f"{scope} {name}={owners[scope, name][0]}" for scope in ("provider", "global") for name in BACKEND)


def cbwr_label(value):
    return CBWR_LABELS.get(int(value), "UNKNOWN")


def profile_problems(phase, values, profile):
    """Thread limits 1 and the effective CBWR mode AUTO; profile is the job label only."""
    problems = [f"{phase} {name}={values[name]}" for name in sorted(THREAD_QUERIES)
                if values[name] != "1"]
    if profile not in JOB_LABELS:
        problems.append("unsupported job MKL_CBWR profile")
    problems += [f"{phase} {name}={values[name]} ({cbwr_label(values[name])}) expected AUTO {CBWR_AUTO}"
                 for name in sorted(CBWR_QUERIES) if values[name] != str(CBWR_AUTO)]
    return problems


def raw_cbwr(data, root):
    """Raw MKL_CBWR_Get values of one phase, qualified or not (records only).

    Reads only the query and unqualified_record rows named MKL_CBWR_Get:*, each
    under the strict grammar. Returns {name: (value, provider)}, or None when
    the phase is absent, malformed, or any such row is invalid or duplicated."""
    if data is None:
        return None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not text.endswith("\n") or "\r" in text:
        return None
    found = {}
    for line in text[:-1].split("\n"):
        row = line.split("\t")
        if row[0] in ("query", "unqualified_record") and len(row) > 1 and row[1] in CBWR_QUERIES:
            if (len(row) != 4 or row[1] in found or INT_VALUE.fullmatch(row[2]) is None
                    or not -2147483648 <= int(row[2]) <= 2147483647 or not canonical(row[3], root)):
                return None
            found[row[1]] = (row[2], row[3])
    return found


def records_text(before, after, root=MATLAB_ROOT):
    """effective_records.txt: the raw CBWR values of both phases, whatever the verdict."""
    lines = []
    for phase, data in (("before", before), ("after", after)):
        found = raw_cbwr(data, root)
        for name in sorted(CBWR_QUERIES):
            if found is not None and name in found:
                value, provider = found[name]
                lines.append(f"cbwr_raw\t{phase}\t{name}\t{value}\t{cbwr_label(value)}\t{provider}\n")
            else:
                lines.append(f"cbwr_raw\t{phase}\t{name}\tunavailable\n")
    return "".join(lines)


def read_phases(out):
    """The two phase files' bytes, None where a file is absent."""
    return [(out / name).read_bytes() if (out / name).is_file() else None for name in PHASES]


def verdict_texts(evidence, profile):
    """Exact backend_ownership.txt and effective_profile.txt bytes for qualified evidence."""
    before, after, provider = evidence["before"], evidence["after"], evidence["provider"]
    ownership = (backend_problems("before", before["owners"], provider)
                 + backend_problems("after", after["owners"], provider))
    if before["owners"] != after["owners"]:
        ownership.append("backend owners changed across phases")
    backend = ((BACKEND_OWNED if not ownership else BACKEND_UNPROVEN + ": " + "; ".join(ownership))
               + " | " + backend_summary(after["owners"]) + "\n")
    problems = (profile_problems("before", before["values"], profile)
                + profile_problems("after", after["values"], profile))
    if before["values"][DYNAMIC_QUERY] != after["values"][DYNAMIC_QUERY]:
        problems.append(f"{DYNAMIC_QUERY} changed across phases: "
                        f"{before['values'][DYNAMIC_QUERY]} then {after['values'][DYNAMIC_QUERY]}")
    verdict = PROFILE_MATCH + "\n" if not problems else PROFILE_MISMATCH + ": " + "; ".join(problems) + "\n"
    return backend, verdict


def qualify(out, root=MATLAB_ROOT):
    status = out / "provider_qualification.txt"
    status.write_text(UNQUALIFIED + "\n")
    hashes = out / "loaded_library_hashes.tsv"
    hashes.write_text("")
    scope = out / "loaded_library_hash_scope.txt"
    scope.write_text("POST_RUN_FILE_BYTES_ONLY; mapped identity observed in MATLAB\n")
    error = out / "provider_qualification_error.txt"
    error.write_text("")
    records = out / "effective_records.txt"
    records.write_text(records_text(*read_phases(out), root))
    verdict = out / "effective_profile.txt"
    verdict.write_text(PROFILE_MISMATCH + ": provider evidence unqualified\n")
    backend = out / "backend_ownership.txt"
    backend.write_text(BACKEND_UNPROVEN + ": provider evidence unqualified\n")
    try:
        evidence = structural(out, root)
        listing = post_run(evidence, root)
    except (OSError, ValueError) as exc:
        error.write_text(f"{type(exc).__name__}: {exc}\n")
        print(f"{UNQUALIFIED}: {exc}", file=sys.stderr)
        return False
    hashes.write_text(listing)
    status.write_text(QUALIFIED + "\n")
    backend_text, profile_text = verdict_texts(evidence, os.environ.get("MKL_CBWR"))
    backend.write_text(backend_text)
    verdict.write_text(profile_text)
    return True


if __name__ == "__main__":
    sys.exit(0 if qualify(pathlib.Path(sys.argv[1])) else 1)
