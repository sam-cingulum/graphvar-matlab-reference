#!/usr/bin/env python3
"""Self-test of tools/mex_symcheck.py and of the MEX sources' symbols. Needs gcc and nm; never MATLAB.

A fake MATLAB root is built from the committed evidence list (tools/testdata/mw_symbol_evidence.tsv): stub libmwlapack.so,
libmwblas.so, libmx.so, libmex.so that define exactly the names the evidence list says exist (and not dtrevc3_), and a stub
mex.h with only the API the five MEX files use. Then:
  * every MEX source passes the offline check and the live check against the fake root, and links with --no-undefined;
  * a source that calls dtrevc3_ (battery B's defect) fails both checks and names dtrevc3_;
  * the stub environment reproduces the real failure text, `undefined reference to `dtrevc3_'`.
usage: python3 -I tools/test_mex_symcheck.py -v
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(REPO, "tools", "mex_symcheck.py")
EVIDENCE = os.path.join(REPO, "tools", "testdata", "mw_symbol_evidence.tsv")
SOURCES = [os.path.join(REPO, "probes", "p207d", "kp207d.c")] + [os.path.join(REPO, "probes", "eig", f"kpeig{s}.c") for s in ("", "2", "3", "4")]
MX_API = ["mexErrMsgIdAndTxt", "mxCalloc", "mxCreateDoubleMatrix", "mxCreateDoubleScalar", "mxCreateNumericArray", "mxDestroyArray",
          "mxDuplicateArray", "mxFree", "mxGetM", "mxGetN", "mxGetNumberOfElements", "mxGetPr", "mxGetScalar", "mxGetString",
          "mxIsChar", "mxIsComplex", "mxIsDouble", "mxMalloc"]
MEX_H = r"""
#ifndef STUB_MEX_H
#define STUB_MEX_H
#include <stddef.h>
typedef struct mxArray_tag mxArray;
typedef size_t mwSize;
typedef enum { mxREAL = 0, mxCOMPLEX = 1 } mxComplexity;
typedef enum { mxDOUBLE_CLASS = 6 } mxClassID;
void mexErrMsgIdAndTxt(const char *, const char *, ...);
void *mxCalloc(size_t, size_t);
void *mxMalloc(size_t);
void mxFree(void *);
mxArray *mxCreateDoubleMatrix(mwSize, mwSize, mxComplexity);
mxArray *mxCreateDoubleScalar(double);
mxArray *mxCreateNumericArray(mwSize, const mwSize *, mxClassID, mxComplexity);
void mxDestroyArray(mxArray *);
mxArray *mxDuplicateArray(const mxArray *);
size_t mxGetM(const mxArray *);
size_t mxGetN(const mxArray *);
size_t mxGetNumberOfElements(const mxArray *);
double *mxGetPr(const mxArray *);
double mxGetScalar(const mxArray *);
int mxGetString(const mxArray *, char *, mwSize);
int mxIsChar(const mxArray *);
int mxIsComplex(const mxArray *);
int mxIsDouble(const mxArray *);
void mexFunction(int, mxArray **, int, const mxArray **);
#endif
"""
BAD_SOURCE = r"""
#include "mex.h"
extern void dtrevc3_(const char *, const char *, long *, const long *, double *, const long *, double *, const long *, double *,
                     const long *, const long *, long *, double *, const long *, long *);
void mexFunction(int nlhs, mxArray **plhs, int nrhs, const mxArray **prhs) {
    long n = 0, info = 0, m = 0, sel = 0;
    double w = 0;
    dtrevc3_("R", "B", &sel, &n, &w, &n, &w, &n, &w, &n, &n, &m, &w, &n, &info);
}
"""


def slurp(path):
    with open(path) as f:
        return f.read()


def spit(path, text):
    with open(path, "w") as f:
        f.write(text)


def read_evidence():
    out = {}
    for ln in slurp(EVIDENCE).splitlines():
        if ln.startswith("#") or not ln.strip():
            continue
        name, tags, lib = ln.rstrip("\n").split("\t")
        out[name] = (tags, lib)
    return out


def build_lib(path, names, tmp):
    c = os.path.join(tmp, os.path.basename(path) + ".c")
    spit(c, "".join(f"int {n}(void) {{ return 0; }}\n" for n in sorted(names)))
    r = subprocess.run(["gcc", "-shared", "-fPIC", "-w", "-o", path, c], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


class SymcheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        t = cls.tmp = cls._tmp.name
        cls.root = os.path.join(t, "matlab")
        inc = os.path.join(cls.root, "extern", "include")
        lib = os.path.join(cls.root, "bin", "glnxa64")
        os.makedirs(inc)
        os.makedirs(lib)
        os.makedirs(os.path.join(cls.root, "sys", "os", "glnxa64"))
        spit(os.path.join(inc, "mex.h"), MEX_H)
        ev = read_evidence()
        assert "dtrevc3_" not in ev
        build_lib(os.path.join(lib, "libmwlapack.so"), [n for n, (_, l) in ev.items() if l == "lapack"], t)
        build_lib(os.path.join(lib, "libmwblas.so"), [n for n, (_, l) in ev.items() if l == "blas"], t)
        build_lib(os.path.join(lib, "libmx.so"), MX_API, t)
        build_lib(os.path.join(lib, "libmex.so"), [], t)
        cls.bad = os.path.join(t, "bad_dtrevc3.c")
        spit(cls.bad, BAD_SOURCE)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def check(self, *args):
        return subprocess.run([sys.executable, "-I", TOOL, *args], capture_output=True, text=True)

    def test_sources_exist(self):
        for s in SOURCES:
            self.assertTrue(os.path.isfile(s), s)

    def test_no_source_calls_the_absent_routine(self):
        for src in SOURCES:
            code = re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", slurp(src), flags=re.S))
            self.assertNotIn("dtrevc3", code, src)

    def test_offline_passes_for_every_source(self):
        r = self.check("--evidence", EVIDENCE, *SOURCES)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("MEX_SYMCHECK_OK", r.stdout)

    def test_offline_catches_dtrevc3(self):
        r = self.check("--evidence", EVIDENCE, self.bad)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("dtrevc3_", r.stdout)
        self.assertIn("MEX_SYMCHECK_FAILED", r.stdout)

    def test_live_passes_for_every_source_and_links(self):
        r = self.check("--root", self.root, "--strict-link", *SOURCES)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("MEX_SYMCHECK_OK", r.stdout)
        self.assertNotIn("TRIAL LINK FAILED", r.stdout)
        self.assertEqual(r.stdout.count("trial link with --no-undefined succeeded"), len(SOURCES), r.stdout)

    def test_live_catches_dtrevc3(self):
        r = self.check("--root", self.root, self.bad)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"MISSING\s+bad_dtrevc3\.c\s+dtrevc3_")
        self.assertIn("MEX_SYMCHECK_FAILED: dtrevc3_ (called by bad_dtrevc3.c)", r.stdout)

    def test_stub_reproduces_the_observed_link_error(self):
        obj = os.path.join(self.tmp, "bad.o")
        inc = os.path.join(self.root, "extern", "include")
        libdir = os.path.join(self.root, "bin", "glnxa64")
        subprocess.run(["gcc", "-c", "-fPIC", "-w", "-I", inc, self.bad, "-o", obj], check=True)
        r = subprocess.run(["gcc", "-shared", "-o", os.path.join(self.tmp, "bad.so"), obj, "-L", libdir, "-lmwlapack", "-lmwblas",
                            "-lmx", "-lmex", "-Wl,--no-undefined"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertRegex(r.stderr, r"undefined reference to [`']dtrevc3_'")

    def test_missing_library_is_an_error_not_a_skip(self):
        r = self.check("--root", os.path.join(self.tmp, "nowhere"), SOURCES[0])
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("MEX_SYMCHECK_ENV_ERROR", r.stdout)


if __name__ == "__main__":
    unittest.main()
