#!/usr/bin/env python3
"""Licence-free check that every external symbol a MEX source calls is provided by the MATLAB libraries it links.

MATLAB is never started and no licence is checked out: gcc and nm only read MATLAB's headers and shared libraries.
It catches what failed battery B (run 49880400254: `undefined reference to dtrevc3_`, libmwlapack has no such routine)
in seconds, before any MATLAB session. `mex` itself links with --no-undefined, so a symbol this check calls MISSING is a
link failure there too.

  live mode:     mex_symcheck.py --root MATLAB_ROOT SRC.c ...
                 each source is compiled to an object with MATLAB's own headers (extern/include), its undefined symbols are
                 read with `nm -u`, and each is looked up in `nm -D --defined-only` of libmwlapack, libmwblas, libmx,
                 libmex and the C library. A trial `gcc -shared -Wl,--no-undefined` link is also run and reported; it is
                 informational unless --strict-link (the `mex` step that follows is the authority on the real link line).
  offline mode:  mex_symcheck.py --evidence tools/testdata/mw_symbol_evidence.tsv SRC.c ...
                 the Fortran-style symbols (name_) declared `extern` in each source are looked up in the committed
                 evidence list (see tools/make_symbol_evidence.py for what each tag means). Used in the repo's self-test and
                 before a dispatch; it cannot see libc or MATLAB API names, which it lists as not checked.

Exit 0: every symbol resolved. 1: at least one symbol is missing (named in the output). 2: the environment is wrong
(missing library, header, gcc or nm), which is also a failure, never a skip.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

FORTRAN = re.compile(r"[a-z][a-z0-9]*_")
MW_LIBS = ("libmwlapack.so", "libmwblas.so", "libmx.so", "libmex.so")


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def source_externs(path):
    s = open(path).read()
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    s = re.sub(r"//[^\n]*", "", s)
    return set(re.findall(r"extern\s+[^;(]*?\b([A-Za-z_]\w*)\s*\(", s))


def nm_defined(lib):
    r = run(["nm", "-D", "--defined-only", lib])
    if r.returncode != 0:
        raise RuntimeError(f"nm -D failed on {lib}: {r.stderr.strip()}")
    names = set()
    for ln in r.stdout.splitlines():
        p = ln.split()
        if len(p) >= 3:
            names.add(p[-1].split("@")[0])
    return names


def nm_undefined(obj):
    r = run(["nm", "-u", obj])
    if r.returncode != 0:
        raise RuntimeError(f"nm -u failed on {obj}: {r.stderr.strip()}")
    return {ln.split()[-1].split("@")[0] for ln in r.stdout.splitlines() if ln.strip()}


def die(msg):
    print(f"MEX_SYMCHECK_ENV_ERROR: {msg}")
    sys.exit(2)


def live(args):
    root = args.root
    inc = os.path.join(root, "extern", "include")
    libdir = os.path.join(root, "bin", "glnxa64")
    if not os.path.isfile(os.path.join(inc, "mex.h")):
        die(f"no mex.h in {inc}")
    providers = {}
    for lib in MW_LIBS:
        path = os.path.join(libdir, lib)
        if not os.path.isfile(path):
            die(f"no {lib} in {libdir}")
        for n in nm_defined(path):
            providers.setdefault(n, set()).add(lib)
    have_libc = False
    for lib in ("libc.so.6", "libm.so.6"):
        r = run(["gcc", f"-print-file-name={lib}"])
        p = r.stdout.strip()
        if r.returncode == 0 and os.path.isabs(p) and os.path.isfile(p):
            have_libc = True
            for n in nm_defined(os.path.realpath(p)):
                providers.setdefault(n, set()).add(lib)
    missing = {}
    report = []
    with tempfile.TemporaryDirectory() as tmp:
        for src in args.sources:
            obj = os.path.join(tmp, os.path.basename(src) + ".o")
            c = run(["gcc", "-c", "-fPIC", "-std=gnu99", "-O0", "-w", "-DMATLAB_MEX_FILE", "-DMATLAB_DEFAULT_RELEASE=R2018a",
                     "-I", inc, src, "-o", obj])
            if c.returncode == 0:
                used = nm_undefined(obj)
                via = "gcc -c + nm -u"
            else:
                print(f"WARNING: gcc could not compile {src}; falling back to its extern declarations\n{c.stderr.strip()}")
                used = source_externs(src)
                via = "source extern declarations"
                obj = None
            for sym in sorted(used):
                prov = providers.get(sym)
                checked = prov is not None or FORTRAN.fullmatch(sym) or have_libc
                if prov:
                    report.append(f"OK       {os.path.basename(src):14s} {sym:24s} {','.join(sorted(prov))}")
                elif checked:
                    report.append(f"MISSING  {os.path.basename(src):14s} {sym:24s} (in none of {', '.join(MW_LIBS)} or libc)")
                    missing.setdefault(sym, []).append(os.path.basename(src))
                else:
                    report.append(f"UNCHECKED {os.path.basename(src):13s} {sym:24s} (no C library to look in)")
            report.append(f"-- {os.path.basename(src)}: {len(used)} undefined symbols read via {via}")
            if obj and not args.no_link_trial:
                so = os.path.join(tmp, os.path.basename(src) + ".so")
                lk = run(["gcc", "-shared", "-fPIC", obj, "-o", so, "-L", libdir, "-lmwlapack", "-lmwblas", "-lmx", "-lmex",
                          "-Wl,--no-undefined", f"-Wl,-rpath-link,{libdir}",
                          f"-Wl,-rpath-link,{os.path.join(root, 'sys', 'os', 'glnxa64')}"])
                if lk.returncode == 0:
                    report.append(f"-- {os.path.basename(src)}: trial link with --no-undefined succeeded")
                else:
                    report.append(f"-- {os.path.basename(src)}: TRIAL LINK FAILED{'' if args.strict_link else ' (informational)'}:\n"
                                  + "\n".join("     " + ln for ln in lk.stderr.strip().splitlines()[:12]))
                    if args.strict_link:
                        missing.setdefault("<trial link failed>", []).append(os.path.basename(src))
    return report, missing


def offline(args):
    ev = {}
    for ln in open(args.evidence):
        if ln.startswith("#") or not ln.strip():
            continue
        name, tags, lib = ln.rstrip("\n").split("\t")
        ev[name] = (tags, lib)
    missing = {}
    report = []
    for src in args.sources:
        names = sorted(source_externs(src))
        fort = [n for n in names if FORTRAN.fullmatch(n)]
        for n in fort:
            if n in ev:
                report.append(f"OK       {os.path.basename(src):14s} {n:24s} tags {ev[n][0]} ({ev[n][1]})")
            else:
                report.append(f"MISSING  {os.path.basename(src):14s} {n:24s} (not in the evidence list)")
                missing.setdefault(n, []).append(os.path.basename(src))
        other = [n for n in names if n not in fort]
        report.append(f"-- {os.path.basename(src)}: {len(fort)} Fortran-style symbols checked; not checked offline: {', '.join(other) or 'none'}")
    return report, missing


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--root", help="MATLAB root (the folder holding bin/glnxa64 and extern/include)")
    g.add_argument("--evidence", help="offline: tools/testdata/mw_symbol_evidence.tsv")
    ap.add_argument("--no-link-trial", action="store_true")
    ap.add_argument("--strict-link", action="store_true")
    ap.add_argument("sources", nargs="+")
    args = ap.parse_args()
    for s in args.sources:
        if not os.path.isfile(s):
            die(f"no such source {s}")
    try:
        report, missing = live(args) if args.root else offline(args)
    except (RuntimeError, OSError) as e:
        die(str(e))
    print("\n".join(report))
    if missing:
        print("\nMEX_SYMCHECK_FAILED: " + "; ".join(f"{k} (called by {', '.join(sorted(set(v)))})" for k, v in sorted(missing.items())))
        sys.exit(1)
    print("\nMEX_SYMCHECK_OK")


if __name__ == "__main__":
    main()
