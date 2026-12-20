"""Self-test of the graph harness gate, without MATLAB.  python3 -I gate/tests/test_gate.py -v

Covers the pins file, the vendored CPM gate files and their agreement with the pins file, the exact-model CPU
guard, the binary-pin enforcement on a fake MATLAB install, the opening/closing verdicts (effective profile and
backend rule WRAPPER_TO_PROVIDER, with mock libmwblas/libmwlapack wrappers in MATLAB's recorded shape built by the
vendored CPM wrapper-target fixtures) and the CPM ABI
preflight on a fake mkl.so (these need cc, and a filesystem whose stat and /proc/self/maps device numbers agree:
ext4 or tmpfs, as on a hosted runner, not btrfs), and the shape of every workflow: gated ones call the gate and
pin every action by SHA, historical ones are byte-identical to the harness at fa2b847.
"""
import hashlib
import importlib.util
import io
import itertools
import json
import mmap
import os
import pathlib
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

sys.dont_write_bytecode = True
GATE = pathlib.Path(__file__).resolve().parents[1]
REPO = GATE.parent
WORKFLOWS = REPO / ".github" / "workflows"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pins = load("graph_gate_pins", GATE / "pins.py")
pair_gate = load("graph_gate_pair_gate", GATE / "pair_gate.py")
run_verdict = load("graph_gate_run_verdict", GATE / "run_verdict.py")
PINS = pins.read_pins()
# The CPM wrapper-target suite's fixtures (copied verbatim into wrapper_fixtures.py, which says why): its Build
# (wrapper_target.c with a stub mex.h and a test main) and its mock wrappers in MATLAB's recorded shape. The suite's
# own tests run as a separate self-test step.
wtt = load("graph_gate_wrapper_fixtures", GATE / "tests" / "wrapper_fixtures.py")
WRAPPERS = {"libmwblas.so": ["dgemm_", "ddot_"], "libmwlapack.so": ["dgeqrf_", "dpotrf_"]}

# Workflows that future runs use: they must call gate/open and gate/close.
GATED = {"ref-g1-gated.yml", "ref-g1-paired.yml", "ref-phase1-gated.yml", "ref-p103-gated.yml", "ref-nm.yml", "ref-nm2.yml", "ref-nm3.yml", "ref-nm4.yml", "ref-nm5.yml", "ref-nm6.yml", "ref-nm6b.yml", "ref-nm6c.yml",
         "ref-nm-rank.yml", "ref-p2.yml", "ref-p2b.yml", "ref-p2c.yml", "ref-p2d.yml", "ref-g2-timing.yml",
         "ref-g2-firstblind.yml", "ref-g3-timing.yml", "ref-g3-firstblind.yml", "ref-p207a.yml", "ref-p207b.yml", "ref-p207c.yml", "ref-p207e.yml", "ref-p209.yml", "ref-p210.yml", "ref-p210b.yml", "ref-negzero.yml", "ref-negzero2.yml", "ref-negzero3.yml", "ref-p208.yml"}
# Jobs inside gated workflows that are deliberately not on R2026b (evidence on old releases, no CPU gate).
UNGATED_JOBS = {("ref-nm2.yml", "old")}
# Jobs that never run MATLAB (no gate of their own): verdict jobs judge the run from the gated draws' records, and
# ref-g2-firstblind.yml's and ref-g3-firstblind.yml's plan jobs only read the committed kit file and write the draw matrix.
VERDICT_JOBS = {("ref-g1-gated.yml", "verdict"), ("ref-g1-paired.yml", "verdict"), ("ref-g2-timing.yml", "verdict"),
                ("ref-g2-firstblind.yml", "verdict"), ("ref-g2-firstblind.yml", "plan"),
                ("ref-g3-timing.yml", "verdict"), ("ref-g3-firstblind.yml", "verdict"), ("ref-g3-firstblind.yml", "plan")}
# Byte-identical to harness main fa2b8471 (28 Nov 2026): these back recorded runs (G1 is scored) and stay as
# they were. A change here is a new workflow file, never an edit.
HISTORICAL = {
    "phase0-mex-probe.yml": "288262831b98b3fd9ee17d3735dd9c50d31fc7047102c9b54b128f160eae6c36",
    "probe-eig.yml": "c6c8fe03127169f44452f4e4b0edd556f80433f057ce62756d8bf65978e041f5",
    "probe-eig2.yml": "032c7a6a001b7bba84bbdaee70b54f6d1c560949c307b0e2288454065b0c68a3",
    "probe-eig3.yml": "5ab3bc35b1bfbd44f1b56b0d60295b0a67f75c981e89ef40fc19c3b368934383",
    "probe-eig4.yml": "5b665c2c2e475ff395044aff8cdaed69640db7aca1428dfd9e28158c38726daa",
    "probe-eig5.yml": "4eed15e45891f0ac90845c74eb80e2caed8d4867ed2ba17a61033b383f2ac80e",
    "probe-eig6.yml": "b4b67395b9332444e5bd104a294bb25bb4e4ed28ae83123270f9ea31e6bb7014",
    "probe-eig6b.yml": "be01c18426a0edda2b97bcb993a1e59dc47277e01c73c0c623892ea4c8be90e6",
    "probe-eig6c.yml": "2c27ab2f2df7c4e403ba04229366b82ec22944cfeee5ec18c8df7cb69362f779",
    "ref-g1.yml": "ef5bf23260982e0d08241c9563615ef50b136cdaea8e2ac66f16906769b3ebf5",
    "ref-p103.yml": "872f3b18d27c0491af8adb8f6938f0777c076f7ba0e1336782538eb0b2a76621",
    "ref-phase1.yml": "1b839cfe40a3fae09a2dc9a84818b5923f65e415a96bf1e1640c65401748350a",
}
HISTORICAL_TOOLS = {"tools/cpu_gate.sh": "53b27ad940328c832350d8192fce3afe33e36675b82211f949a7629f2603c0cb"}
SELFTEST = {"gate-selftest.yml"}
RELEASE_CHECK = "addpath('gate'); graph_release_check(); rmpath('gate'); "

# Fake MKL providers (the CPM harness's test fixtures, effective_mkl_v1427_v1428/test_preflight.py and
# test_probe_abi.py): getters that read back the environment, so a wrong ABI cannot pass.
MKL_VERSION = ("Intel(R) oneAPI Math Kernel Library Version 2025.3-Product Build 20251007 "
               "for Intel(R) 64 architecture applications")
GOOD_MKL = """#include <stdlib.h>
#include <string.h>
#include <stdio.h>
static int nt(void){const char*e=getenv("MKL_NUM_THREADS");return e?atoi(e):4;}
int mkl_serv_get_max_threads(void){return nt();}
int mkl_serv_domain_get_max_threads(int d){return d==1||d==5?nt():9;}
int mkl_serv_get_dynamic(void){return 1;}
void MKL_Get_Version_String(char *s,int n){snprintf(s,n,"%s","__VERSION__");}
int MKL_CBWR_Get(int o){const char*e=getenv("MKL_CBWR");
  int v=!e?1:!strcmp(e,"AUTO")?2:!strcmp(e,"COMPATIBLE")?3:10; return o==1||o==~0?v:-2;}
void dgemm_(void){}
void ddot_(void){}
void dgeqrf_(void){}
void dpotrf_(void){}
""".replace("__VERSION__", MKL_VERSION)
CONSTANT_THREADS = GOOD_MKL.replace('static int nt(void){const char*e=getenv("MKL_NUM_THREADS");return e?atoi(e):4;}',
                                    "static int nt(void){return 1;}")


def device_numbers_agree(directory):
    path = pathlib.Path(directory) / "device-check"
    path.write_bytes(b"x" * 4096)
    try:
        with path.open("rb") as handle:
            view = mmap.mmap(handle.fileno(), 0, prot=mmap.PROT_READ)
            st = os.stat(path)
            with open("/proc/self/maps") as maps_file:
                maps = [line.split() for line in maps_file if line.rstrip().endswith(str(path))]
            view.close()
    finally:
        path.unlink()
    return bool(maps) and maps[0][3] == "%02x:%02x" % (os.major(st.st_dev), os.minor(st.st_dev))


def scratch_dir():
    base = os.environ.get("RUNNER_TEMP") or None
    return tempfile.TemporaryDirectory(prefix="graph-gate-test-", dir=base)


def write_pins(path, toolcache, files, mkl_version=None, bundles=None):
    """A pins file like the real one, with this test's toolcache, file hashes and bundle hashes."""
    lines = [f"release\t{PINS['release']}", f"version\t{PINS['version']}",
             f"mkl_version\t{mkl_version or PINS['mkl_version']}", f"toolcache\t{toolcache}"]
    for rel, (digest, size) in files.items():
        lines.append(f"file\t{rel}\t{digest}\t{size if size is not None else '-'}")
    for owner_repo, sha in PINS["actions"].items():
        lines.append(f"action\t{owner_repo}\t{sha}\t-")
    for owner_repo, rel, digest in (bundles if bundles is not None else PINS["bundles"]):
        lines.append(f"bundle\t{owner_repo}\t{rel}\t{digest}")
    pathlib.Path(path).write_text("\n".join(lines) + "\n")


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


class PinsFileTest(unittest.TestCase):
    def test_values_are_the_old_build(self):
        self.assertEqual(PINS["release"], "R2026bU1")
        self.assertEqual(PINS["files"]["bin/glnxa64/MATLAB"][0],
                         "65c14851fcf1b43a0dc505567c110acd0c8bb68f8294678a1cef8ca25a244460")
        self.assertEqual(PINS["files"]["bin/glnxa64/libmwlapack.so"][0],
                         "8924853d749f3443c1f4f459c6059bd8d94b5befa317b30f95584e5c8a6c2120")
        self.assertEqual(PINS["files"]["bin/glnxa64/libmwblas.so"][0],
                         "54ad67e42605d349a6dbedf2dccf6b14a38f2feb2de69a41ae26681efa865881")
        self.assertEqual(PINS["version"], "26.2.0.3433840 (R2026b) Update 1")
        self.assertEqual(PINS["files"]["bin/glnxa64/libmwmathspec.so"][0],
                         "625bc659a790963d52dca039c66bcbde68c319caba37f89b85dd977c6a3be848")
        self.assertEqual(PINS["files"]["bin/glnxa64/mkl.so"],
                         ("afbb1eb0bf3423ab2b049f10047f1d89de097848ded1dd25db060baf81427d04", 59532072))
        self.assertEqual(PINS["actions"]["matlab-actions/setup-matlab"], "f9e43010f1ae678f7cfa0542fe2a4f60f7d1ad8d")

    def test_malformed_files_are_refused(self):
        text = (GATE / "pins.tsv").read_text()
        bad = {
            "duplicate version": text + "version\tother\n",
            "mkl without size": re.sub(r"(file\tbin/glnxa64/mkl.so\t[0-9a-f]{64}\t)[0-9]+", r"\1-", text),
            "short hash": text.replace("625bc659a790963d", "625bc659", 1),
            "missing lapack": re.sub(r"file\tbin/glnxa64/libmwlapack.so[^\n]*\n", "", text),
            "tag not sha": text.replace("f9e43010f1ae678f7cfa0542fe2a4f60f7d1ad8d", "v3", 1),
            "unknown kind": text + "extra\tx\n",
            "CRLF": text.replace("\n", "\r\n"),
        }
        with scratch_dir() as tmp:
            for label, content in bad.items():
                path = pathlib.Path(tmp) / "pins.tsv"
                path.write_bytes(content.encode())
                with self.assertRaises(ValueError, msg=label):
                    pins.read_pins(path)


class VendoredTest(unittest.TestCase):
    def test_vendored_files_agree_with_the_pins_file(self):
        self.assertEqual(pins.vendored_problems(PINS), [])

    def test_a_changed_vendored_byte_is_refused(self):
        with scratch_dir() as tmp:
            vendor = pathlib.Path(tmp) / "vendor"
            shutil.copytree(GATE / "vendor", vendor)
            path = vendor / "preflight_check.py"
            path.write_bytes(path.read_bytes() + b"\n")
            self.assertTrue(any("preflight_check.py" in p for p in pins.vendored_problems(PINS, vendor)))

    def test_a_pin_that_the_vendored_validator_does_not_carry_is_refused(self):
        other = dict(PINS, files=dict(PINS["files"]))
        other["files"]["bin/glnxa64/mkl.so"] = ("0" * 64, 59532072)
        self.assertTrue(any("hash_loaded.py pin" in p for p in pins.vendored_problems(other)))
        other = dict(PINS, mkl_version="Version 2026.0-Product Build 20260101")
        problems = pins.vendored_problems(other)
        self.assertTrue(any("check_effective_mkl.m" in p for p in problems))

    def test_copied_wrapper_fixtures_are_verbatim(self):
        copied = (GATE / "tests" / "wrapper_fixtures.py").read_text().split("import subprocess\n\n", 1)[1]
        copied = copied.replace("def __init__(self, base, source_dir, cflags=()):",
                                "def __init__(self, base, source_dir=HERE, cflags=()):")
        vendored = (GATE / "vendor" / "test_wrapper_target.py").read_text()
        blocks = [block.strip("\n") for block in copied.split("\n\n") if block.strip()]
        self.assertGreaterEqual(len(blocks), 8)
        for block in blocks:
            self.assertIn(block, vendored)

    def test_job_environment(self):
        good = {"MKL_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_CBWR": "COMPATIBLE"}
        self.assertEqual(pins.env_problems(good), [])
        self.assertTrue(pins.env_problems(dict(good, MKL_CBWR="AUTO")))
        self.assertTrue(pins.env_problems(dict(good, MKL_NUM_THREADS="2")))
        self.assertTrue(pins.env_problems(dict(good, MKL_VERBOSE="1")))
        self.assertTrue(pins.env_problems({}))


class CpuGuardTest(unittest.TestCase):
    def guard(self, lscpu_text):
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            fake = tmp / "bin"
            fake.mkdir()
            (fake / "lscpu.txt").write_text(lscpu_text)
            (fake / "lscpu").write_text(f"#!/bin/sh\ncat '{fake / 'lscpu.txt'}'\n")
            (fake / "lscpu").chmod(0o755)
            env = dict(os.environ, PATH=f"{fake}:/usr/bin:/bin")
            run = subprocess.run(["bash", str(GATE / "cpu_guard.sh"), str(tmp / "out" / "cpu.txt")],
                                 env=env, capture_output=True, text=True)
            return run.returncode

    def test_approved_models(self):
        for model in ("AMD EPYC 7763 64-Core Processor", "AMD EPYC 9V45 96-Core Processor", "AMD EPYC 7763"):
            self.assertEqual(self.guard(f"Architecture: x86_64\nModel name:          {model}\n"), 0, model)

    def test_refused_models(self):
        for model in ("AMD EPYC 77630 64-Core Processor", "AMD EPYC 9V45X 96-Core Processor", "AMD EPYC 7B13",
                      "AMD EPYC 9V74 80-Core Processor", "Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz",
                      "AMD EPYC 7763 64-Core Processor (fake)", "XAMD EPYC 7763", "AMD EPYC  7763"):
            self.assertEqual(self.guard(f"Model name: {model}\n"), 86, model)
        self.assertEqual(self.guard("Architecture: x86_64\n"), 86)
        self.assertEqual(self.guard("Model name: AMD EPYC 7763 64-Core Processor\n"
                                    "Model name: AMD EPYC 9V74 80-Core Processor\n"), 86)


class EnforcePinsTest(unittest.TestCase):
    """enforce_pins.sh on a fake toolcache with fake libraries, a fake matlab and fake action bundles."""

    def setUp(self):
        self.tmp = scratch_dir()
        self.addCleanup(self.tmp.cleanup)
        base = pathlib.Path(self.tmp.name).resolve()
        self.toolcache = base / "toolcache"
        self.root = self.toolcache / "2026.2.999" / "x64"
        (self.root / "bin" / "glnxa64").mkdir(parents=True)
        self.files = {}
        for index, rel in enumerate(pins.REQUIRED_FILES):
            (self.root / rel).write_bytes(f"fake {rel} {index}".encode() * (index + 1))
            size = (self.root / rel).stat().st_size if rel.endswith("mkl.so") else None
            self.files[rel] = (sha(self.root / rel), size)
        (self.root / "bin" / "matlab").write_text("#!/bin/sh\nexit 0\n")
        (self.root / "bin" / "matlab").chmod(0o755)
        self.actions = base / "actions"
        self.bundles = []
        for owner_repo, rel, _ in PINS["bundles"]:
            path = self.actions / owner_repo / PINS["actions"][owner_repo] / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"bundle {owner_repo} {rel}\n")
            self.bundles.append((owner_repo, rel, sha(path)))
        self.suite = base / "gate"
        self.suite.mkdir()
        for name in ("pins.py", "enforce_pins.sh"):
            shutil.copy(GATE / name, self.suite / name)
        self.out = base / "out"
        self.record = base / "cpu.txt"
        self.env = dict(os.environ, PATH=f"{self.root / 'bin'}:/usr/bin:/bin", MKL_NUM_THREADS="1",
                        OMP_NUM_THREADS="1", MKL_CBWR="COMPATIBLE", RUNNER_WORKSPACE=str(base / "work" / "repo"))
        for key in ("MKL_VERBOSE", "MKL_DOMAIN_NUM_THREADS", "MKL_DYNAMIC", "MKL_ENABLE_INSTRUCTIONS", "LD_PRELOAD"):
            self.env.pop(key, None)

    def run_enforce(self, files=None, bundles=None, env=None):
        write_pins(self.suite / "pins.tsv", self.toolcache, files or self.files,
                   bundles=self.bundles if bundles is None else bundles)
        return subprocess.run(["bash", str(self.suite / "enforce_pins.sh"), str(self.record), str(self.out),
                               str(self.actions)], env=env or self.env, capture_output=True, text=True)

    def test_the_pinned_build_passes_and_is_recorded(self):
        run = self.run_enforce()
        self.assertEqual(run.returncode, 0, run.stderr)
        record = self.record.read_text()
        for rel in pins.REQUIRED_FILES:
            self.assertIn(f"{self.files[rel][0]}  {self.root / rel}", record)
        self.assertIn("MATLAB build pinned: " + PINS["version"], record)
        self.assertEqual((self.out / "matlab_root.txt").read_text(), f"{self.root}\n")

    def test_each_changed_library_is_refused(self):
        for rel in pins.REQUIRED_FILES:
            original = (self.root / rel).read_bytes()
            (self.root / rel).write_bytes(original[:-1] + b"!")
            files = dict(self.files)
            if files[rel][1] is not None:
                files[rel] = (files[rel][0], len(original))
            self.assertEqual(self.run_enforce(files).returncode, 87, rel)
            (self.root / rel).write_bytes(original)

    def test_wrong_mkl_size_is_refused(self):
        files = dict(self.files)
        files["bin/glnxa64/mkl.so"] = (files["bin/glnxa64/mkl.so"][0], files["bin/glnxa64/mkl.so"][1] + 1)
        self.assertEqual(self.run_enforce(files).returncode, 87)

    def test_changed_action_bundle_is_refused(self):
        bundles = list(self.bundles)
        bundles[0] = (bundles[0][0], bundles[0][1], "0" * 64)
        self.assertEqual(self.run_enforce(bundles=bundles).returncode, 87)

    def test_second_install_is_refused(self):
        other = self.toolcache / "2026.2.998" / "x64" / "bin" / "glnxa64"
        other.mkdir(parents=True)
        shutil.copy(self.root / "bin/glnxa64/libmwmathspec.so", other / "libmwmathspec.so")
        self.assertEqual(self.run_enforce().returncode, 87)

    def test_matlab_from_elsewhere_is_refused(self):
        elsewhere = pathlib.Path(self.tmp.name) / "elsewhere"
        elsewhere.mkdir()
        shutil.copy(self.root / "bin" / "matlab", elsewhere / "matlab")
        self.assertEqual(self.run_enforce(env=dict(self.env, PATH=f"{elsewhere}:/usr/bin:/bin")).returncode, 87)

    def test_job_environment_is_enforced(self):
        self.assertEqual(self.run_enforce(env=dict(self.env, MKL_CBWR="AUTO")).returncode, 87)
        self.assertEqual(self.run_enforce(env=dict(self.env, MKL_VERBOSE="1")).returncode, 87)
        env = dict(self.env)
        del env["OMP_NUM_THREADS"]
        self.assertEqual(self.run_enforce(env=env).returncode, 87)


def tools_ready():
    return all(shutil.which(tool) for tool in ("cc", "objdump", "ldd", "timeout"))


class ProbeTestBase(unittest.TestCase):
    """A fake MATLAB root holding a fake mkl.so; the vendored probe compiled as the CPM ABI preflight binary."""

    def setUp(self):
        if not tools_ready():
            self.skipTest("cc, objdump, ldd and timeout needed")
        self.tmp = scratch_dir()
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name).resolve()
        if not device_numbers_agree(self.base):
            self.skipTest(f"{self.base}: stat and /proc/self/maps device numbers differ (btrfs); runs in CI")
        self.toolcache = self.base / "toolcache"
        self.root = self.toolcache / "2026.2.999" / "x64"
        (self.root / "bin" / "glnxa64").mkdir(parents=True)
        (self.root / "sys" / "os" / "glnxa64").mkdir(parents=True)
        self.provider = self.root / "bin" / "glnxa64" / "mkl.so"

    def compile_provider(self, code):
        source = self.base / "mkl.c"
        source.write_text(code)
        run = subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC", str(source), "-o",
                              str(self.provider)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    def pins_for_provider(self, **overrides):
        files = {rel: ("0" * 64, None) for rel in pins.REQUIRED_FILES}
        data = self.provider.read_bytes()
        files["bin/glnxa64/mkl.so"] = (hashlib.sha256(data).hexdigest(), len(data))
        for library in WRAPPERS:
            path = self.root / "bin" / "glnxa64" / library
            if path.exists() and "wrapper_sha256" not in overrides:
                files[f"bin/glnxa64/{library}"] = (sha(path), None)
        path = self.base / "pins.tsv"
        write_pins(path, self.toolcache, files, overrides.get("mkl_version"))
        result = pins.read_pins(path)
        if "mkl_sha256" in overrides:
            result["files"]["bin/glnxa64/mkl.so"] = (overrides["mkl_sha256"], len(data))
        return result


class VerdictTest(ProbeTestBase):
    """pins.py open/close on probe records made by the vendored mkl_probe.c (standalone build) on a fake mkl.so.
    The in-MATLAB probe is the same run_probe code compiled as a MEX file."""

    def setUp(self):
        super().setUp()
        self.binary = self.base / "probe"
        run = subprocess.run(["cc", "-O1", "-std=gnu11", "-DCPM_PREFLIGHT", "-o", str(self.binary),
                              str(GATE / "vendor" / "mkl_probe.c"), "-ldl"], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.out = self.base / "gate"
        self.out.mkdir()
        (self.out / "matlab_root.txt").write_text(f"{self.root}\n")
        # Genuine MATLAB R2026b's mkl.so reports AUTO whatever the job's MKL_CBWR label; the fake reads it back.
        self.label = {"MKL_CBWR": "COMPATIBLE", "RUNNER_TEMP": str(self.base)}
        # The vendored wrapper_target.c, built as the CPM suite builds it, and MATLAB's two wrapper libraries in
        # the recorded shape (mov GOT(<name>vector)(%rip),%rax; jmp *(%rax)), filled from the fake mkl.so.
        self.wt_dir = self.base / "wrapper-target"
        self.wt_dir.mkdir()
        self.wt = wtt.Build(self.wt_dir, GATE / "vendor")
        self.install_wrappers()

    def wrapper(self, library):
        return self.root / "bin" / "glnxa64" / library

    def install_wrappers(self, target=None, only=None):
        """Build libmwblas.so and libmwlapack.so (or only one of them) dispatching into target (default the
        qualified provider's path)."""
        target = target or self.provider
        for library, names in WRAPPERS.items():
            if only in (None, library):
                self.wt.lib(self.wrapper(library), wtt.real_wrapper(names, fill=wtt.fill_each(target, names)), "-O0")

    def probe(self, phase, threads="1", cbwr="AUTO", globals_from_wrappers=True):
        """The CPM probe and the CPM wrapper-target probe for one phase. In MATLAB both run in one process that
        has the wrappers loaded globally; here the wrappers are preloaded into the MKL probe's process so the
        global names resolve to them, and the wrapper-target test main loads them itself."""
        scratch = self.base / f"probe-{phase}"
        scratch.mkdir()
        env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "MKL_NUM_THREADS": threads, "OMP_NUM_THREADS": threads,
               "MKL_CBWR": cbwr}
        libraries = [str(self.wrapper(library)) for library in WRAPPERS]
        if globals_from_wrappers:
            env["LD_PRELOAD"] = ":".join(libraries)
        run = subprocess.run([str(self.binary), str(self.root), str(self.provider), str(scratch / "a.tsv"),
                              str(scratch / "b.tsv")], env=env, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        shutil.copy(scratch / "a.tsv", self.out / f"mkl_{phase}.tsv")
        run = subprocess.run([str(self.wt_dir / "probe"), str(self.root), str(self.provider), "0", *libraries],
                             env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        (self.out / f"wrapper_{phase}.tsv").write_text(run.stdout)

    def session(self, phase, **changes):
        record = {"phase": phase, "release": PINS["version"], "blas": "Intel(R) oneAPI Math Kernel Library",
                  "lapack": "Intel(R) oneAPI Math Kernel Library", "matlabroot": str(self.root),
                  "provider": str(self.provider), "dynamic": "1", "maxNumCompThreads": 1}
        record.update(changes)
        (self.out / f"session_{phase}.json").write_text(json.dumps(record) + "\n")
        (self.out / f"warmup_{phase}.bin").write_bytes(b"\x01" * pins.WARMUP_BYTES)

    def test_pinned_provider_opens_and_closes(self):
        self.compile_provider(GOOD_MKL)
        p = self.pins_for_provider()
        self.probe("before"); self.session("before")
        text = pins.run_open(self.out, p, environ=self.label)
        self.assertTrue(text.startswith(pins.OPEN_OK + "\n"), text)
        self.assertIn("profile\tEFFECTIVE_PROFILE_MATCH", text)
        self.assertIn("backend_rule\tWRAPPER_TO_PROVIDER\n", text)
        self.assertIn(f"wrapper_target\tWRAPPER_TARGETS_PROVIDER | {self.provider} ", text)
        self.assertTrue((self.out / "wrapper_target_open.txt").read_text().startswith("WRAPPER_TARGETS_PROVIDER | "))
        self.probe("after"); self.session("after")
        text = pins.run_close(self.out, p, environ=self.label)
        self.assertTrue(text.startswith(pins.CLOSE_OK + "\n"), text)
        verdict = (self.out / "wrapper_target.txt").read_text()
        self.assertTrue(verdict.startswith(f"WRAPPER_TARGETS_PROVIDER | {self.provider} "), verdict)
        for name in ("dgemm_", "ddot_", "dgeqrf_", "dpotrf_"):
            self.assertIn(f"{name}={name} (export", verdict)

    def test_a_wrapper_that_dispatches_elsewhere_is_refused_before_the_battery(self):
        self.compile_provider(GOOD_MKL)
        decoy = self.wt.lib(self.root / "bin" / "glnxa64" / "libother_blas.so", wtt.OTHER, "-O0")
        self.install_wrappers(target=decoy, only="libmwlapack.so")
        p = self.pins_for_provider()
        self.probe("before"); self.session("before")
        with self.assertRaisesRegex(ValueError, "backend rule WRAPPER_TO_PROVIDER: WRAPPER_TARGET_UNPROVEN"):
            pins.run_open(self.out, p, environ=self.label)

    def test_global_names_that_are_not_matlabs_wrappers_are_refused(self):
        self.compile_provider(GOOD_MKL)
        p = self.pins_for_provider()
        self.probe("before", globals_from_wrappers=False); self.session("before")
        with self.assertRaisesRegex(ValueError, "global dgemm_ owned by unresolved"):
            pins.run_open(self.out, p, environ=self.label)

    def test_wrapper_bytes_that_are_not_pinned_are_refused(self):
        self.compile_provider(GOOD_MKL)
        p = self.pins_for_provider(wrapper_sha256=True)
        self.probe("before"); self.session("before")
        with self.assertRaisesRegex(ValueError, "libmwblas.so on disk is not the pinned bytes"):
            pins.run_open(self.out, p, environ=self.label)

    def test_close_refuses_a_wrapper_replaced_after_the_opening_probe(self):
        self.compile_provider(GOOD_MKL)
        p = self.pins_for_provider()
        self.probe("before"); self.session("before")
        pins.run_open(self.out, p, environ=self.label)
        # Same bytes at the same path, another inode (the old file is kept, so its inode cannot be reused).
        self.wrapper("libmwblas.so").rename(self.base / "libmwblas.so.replaced")
        self.install_wrappers(only="libmwblas.so")
        self.assertEqual(sha(self.wrapper("libmwblas.so")), sha(self.base / "libmwblas.so.replaced"))
        self.probe("after"); self.session("after")
        # The wrapper is a loaded library, so the CPM validator refuses first; the wrapper checks would refuse too.
        with self.assertRaisesRegex(ValueError, "library changed across phases|wrapper"):
            pins.run_close(self.out, p, environ=self.label)

    def test_close_refuses_when_the_closing_wrapper_record_is_missing(self):
        self.compile_provider(GOOD_MKL)
        p = self.pins_for_provider()
        self.probe("before"); self.session("before")
        self.probe("after"); self.session("after")
        (self.out / "wrapper_after.tsv").unlink()
        with self.assertRaises(OSError):
            pins.run_close(self.out, p, environ=self.label)

    def test_two_threads_are_refused(self):
        self.compile_provider(GOOD_MKL)
        p = self.pins_for_provider()
        self.probe("before", threads="2"); self.session("before")
        with self.assertRaisesRegex(ValueError, "effective profile"):
            pins.run_open(self.out, p, environ=self.label)

    def test_compatible_mode_in_process_is_refused(self):
        # The CPM rulings: the effective mode must be AUTO (2); COMPATIBLE (3) in process is another profile.
        self.compile_provider(GOOD_MKL)
        p = self.pins_for_provider()
        self.probe("before", cbwr="COMPATIBLE"); self.session("before")
        with self.assertRaisesRegex(ValueError, "effective profile"):
            pins.run_open(self.out, p, environ=self.label)

    def test_unpinned_mkl_is_refused(self):
        self.compile_provider(GOOD_MKL)
        p = self.pins_for_provider(mkl_sha256="0" * 64)
        self.probe("before"); self.session("before")
        with self.assertRaisesRegex(ValueError, "not the pinned MKL build"):
            pins.run_open(self.out, p, environ=self.label)
        p = self.pins_for_provider(mkl_version="Version 2026.0-Product Build 20260101")
        with self.assertRaisesRegex(ValueError, "version string"):
            pins.run_open(self.out, p, environ=self.label)

    def test_close_refuses_a_session_difference(self):
        self.compile_provider(GOOD_MKL)
        p = self.pins_for_provider()
        self.probe("before"); self.session("before")
        self.probe("after"); self.session("after", blas="another BLAS")
        with self.assertRaisesRegex(ValueError, "blas"):
            pins.run_close(self.out, p, environ=self.label)

    def test_close_refuses_different_warmup_words(self):
        self.compile_provider(GOOD_MKL)
        p = self.pins_for_provider()
        self.probe("before"); self.session("before")
        self.probe("after"); self.session("after")
        (self.out / "warmup_after.bin").write_bytes(b"\x01" * (pins.WARMUP_BYTES - 1) + b"\x02")
        with self.assertRaisesRegex(ValueError, "warm-up"):
            pins.run_close(self.out, p, environ=self.label)

    def test_close_refuses_a_changed_provider(self):
        self.compile_provider(GOOD_MKL)
        p = self.pins_for_provider()
        self.probe("before"); self.session("before")
        self.compile_provider(GOOD_MKL + "int extra_symbol(void){return 0;}\n")
        self.probe("after"); self.session("after")
        with self.assertRaises(ValueError):
            pins.run_close(self.out, p, environ=self.label)


class AbiPreflightTest(ProbeTestBase):
    """The vendored CPM preflight.sh, with its validator re-pinned to the fake provider (as the CPM tests do)."""

    def run_preflight(self, code):
        self.compile_provider(code)
        suite = self.base / "suite"
        suite.mkdir(exist_ok=True)
        for name in ("mkl_probe.c", "preflight.sh", "preflight_check.py"):
            shutil.copy(GATE / "vendor" / name, suite / name)
        data = self.provider.read_bytes()
        source = (GATE / "vendor" / "hash_loaded.py").read_text().replace("/opt/hostedtoolcache/MATLAB",
                                                                           str(self.toolcache))
        for pattern, value in ((r'PIN_SHA256 = "[0-9a-f]{64}"', f'PIN_SHA256 = "{hashlib.sha256(data).hexdigest()}"'),
                               (r"PIN_SIZE = [0-9]+", f"PIN_SIZE = {len(data)}")):
            source, count = re.subn(pattern, value, source)
            self.assertEqual(count, 1)
        (suite / "hash_loaded.py").write_text(source)
        out = self.base / "abi"
        out.mkdir(exist_ok=True)
        run = subprocess.run(["bash", str(suite / "preflight.sh"), str(self.root), str(out)],
                             env=dict(os.environ, RUNNER_TEMP=str(self.base)), capture_output=True, text=True)
        return run, (out / "preflight_result.txt").read_text()

    def test_good_provider_passes(self):
        run, result = self.run_preflight(GOOD_MKL)
        self.assertEqual(run.returncode, 0, run.stderr + result)
        self.assertTrue(result.startswith("PREFLIGHT_ABI_OK\n"), result)

    def test_constant_thread_answer_is_refused(self):
        run, result = self.run_preflight(CONSTANT_THREADS)
        self.assertNotEqual(run.returncode, 0)
        self.assertTrue(result.startswith("PREFLIGHT_ABI_REFUSED"), result)


class WorkflowTest(unittest.TestCase):
    USES = re.compile(r"^\s*(?:- )?uses: (\S+)\s*$", re.M)

    def jobs(self, text):
        """Split a workflow into its jobs by the two-space job keys under 'jobs:'."""
        body = text.split("\njobs:\n", 1)[1]
        parts = re.split(r"(?m)^  ([A-Za-z0-9_-]+):\n", body)
        return dict(zip(parts[1::2], parts[2::2]))

    def test_every_workflow_is_classified(self):
        present = {p.name for p in WORKFLOWS.glob("*.yml")}
        self.assertEqual(present, GATED | set(HISTORICAL) | SELFTEST)
        self.assertFalse(GATED & set(HISTORICAL))

    def test_historical_workflows_are_byte_identical(self):
        for name, digest in HISTORICAL.items():
            self.assertEqual(sha(WORKFLOWS / name), digest, name)
        for rel, digest in HISTORICAL_TOOLS.items():
            self.assertEqual(sha(REPO / rel), digest, rel)

    def test_every_action_in_gated_files_is_pinned_by_sha(self):
        allowed = {f"{owner_repo}@{sha_}" for owner_repo, sha_ in PINS["actions"].items()}
        allowed |= {"./gate/open", "./gate/close"}
        files = [WORKFLOWS / n for n in sorted(GATED | SELFTEST)] + [GATE / "open" / "action.yml",
                                                                    GATE / "close" / "action.yml"]
        for path in files:
            uses = self.USES.findall(path.read_text())
            self.assertTrue(uses, path.name)
            for use in uses:
                self.assertIn(use, allowed, f"{path.name}: {use}")

    def test_gated_jobs_open_before_and_close_after_matlab(self):
        for name in sorted(GATED):
            text = (WORKFLOWS / name).read_text()
            self.assertNotIn("tools/cpu_gate.sh", text, name)
            for key in ("MKL_CBWR: COMPATIBLE", 'MKL_NUM_THREADS: "1"', 'OMP_NUM_THREADS: "1"'):
                self.assertIn(key, text.split("\njobs:\n")[0], f"{name}: {key}")
            for job, body in self.jobs(text).items():
                if (name, job) in UNGATED_JOBS:
                    self.assertNotIn("./gate/", body)
                    continue
                if (name, job) in VERDICT_JOBS:
                    self.assertNotIn("./gate/", body)
                    self.assertNotIn("matlab-actions/", body)
                    continue
                self.assertNotIn("matlab-actions/setup-matlab", body, f"{name}/{job} installs MATLAB ungated")
                opening = body.find("        uses: ./gate/open\n")
                closing = body.find("        uses: ./gate/close\n")
                runs = [m.start() for m in re.finditer(r"uses: matlab-actions/run-command@", body)]
                self.assertTrue(runs, f"{name}/{job}")
                self.assertTrue(0 < opening < runs[0] <= runs[-1] < closing, f"{name}/{job} gate order")
                self.assertIn("      - id: setup\n", body[:opening])
                self.assertEqual(body.count("./gate/open"), 1)
                self.assertEqual(body.count("./gate/close"), 1)
                res = re.search(r"\n          out: (results/[a-z0-9_-]+)/gate\n", body[opening:]).group(1)
                self.assertIn(f"gate/cpu_guard.sh {res}/cpu.txt", body)
                self.assertIn(f"record: {res}/cpu.txt", body)
                upload = body[body.find("actions/upload-artifact@"):]
                self.assertTrue(re.search(rf"\n          path: {res}\n", upload) or f"{res}/gate/" in upload,
                                f"{name}/{job}: the upload drops the gate records")
                # Every battery session checks the release in process before it computes anything.
                commands = re.findall(r"\n          command: ([^\n]+)", body)
                self.assertTrue(commands, f"{name}/{job}")
                for command in commands:
                    self.assertTrue(command.startswith(RELEASE_CHECK + "maxNumCompThreads(1);"), f"{name}/{job}: {command}")

    def test_open_action_installs_the_pinned_release(self):
        text = (GATE / "open" / "action.yml").read_text()
        self.assertEqual(re.findall(r"\n        release: (\S+)\n", text), [PINS["release"]])

    def test_workflows_parse_as_yaml(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML not installed")
        for path in sorted(WORKFLOWS.glob("*.yml")) + [GATE / "open" / "action.yml", GATE / "close" / "action.yml"]:
            data = yaml.safe_load(path.read_text())
            self.assertIsInstance(data, dict, path.name)


def run_block(text, marker):
    """The `run: |` script of the step that starts with `marker`, de-indented as YAML would."""
    start = text.index(marker)
    start = text.index("        run: |\n", start) + len("        run: |\n")
    lines = []
    for line in text[start:].split("\n"):
        if line.strip() and not line.startswith("          "):
            break
        lines.append(line[10:])
    return "\n".join(lines).rstrip() + "\n"


VERDICT_WORKFLOWS = {name: (WORKFLOWS / name).read_text() for name in ("ref-g1-gated.yml", "ref-g1-paired.yml")}


class G1VerdictTest(unittest.TestCase):
    """ref-g1-gated.yml: a refused CPU ends its draw as success with a refusal record, and the `verdict` job, not the
    colour of single draws, says whether the run passed."""
    TEXT = (WORKFLOWS / "ref-g1-gated.yml").read_text()
    APPROVED = "steps.cpu.outputs.approved == 'true'"

    def reference_steps(self):
        body = WorkflowTest.jobs(None, self.TEXT)["reference"]
        return re.split(r"\n      - ", body.split("\n    steps:\n", 1)[1])

    def test_every_step_after_the_cpu_guard_is_skipped_on_refusal(self):
        steps = self.reference_steps()
        cpu = [i for i, s in enumerate(steps) if s.startswith("id: cpu\n")]
        self.assertEqual(len(cpu), 1)
        self.assertIn("gate/cpu_guard.sh results/g1/cpu.txt", steps[cpu[0]])
        later = steps[cpu[0] + 1:]
        self.assertGreater(len(later), 8)
        for step in later[:-1]:
            cond = re.search(r"\n        if: \$\{\{ (.*) \}\}\n", "\n" + step)
            self.assertTrue(cond and self.APPROVED in cond.group(1), step.splitlines()[0])
            self.assertNotIn("always()", cond.group(1))
        record = later[-1]
        self.assertTrue(record.startswith("name: Draw record"), record)
        self.assertIn("if: ${{ always() && steps.cpu.outputs.approved != '' }}", record)
        self.assertIn("name: draw-${{ matrix.os }}-${{ matrix.draw }}-a${{ github.run_attempt }}", record)
        for path in ("cpu.txt", "refused.txt", "gate/gate_open.txt", "gate/gate_close.txt"):
            self.assertIn(f"            results/g1/{path}\n", record)

    def test_verdict_job_needs_every_draw_and_always_runs(self):
        for name, text in VERDICT_WORKFLOWS.items():
            body = "\n" + WorkflowTest.jobs(None, text)["verdict"]
            self.assertIn("\n    needs: reference\n", body, name)
            self.assertIn("\n    if: ${{ always() }}\n", body, name)
            self.assertIn("\n    permissions:\n      contents: read\n      actions: read\n", body, name)
            # The only action is the pinned checkout (for gate/run_verdict.py); no download action, no MATLAB.
            self.assertEqual(WorkflowTest.USES.findall(body), ["actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683"])
            self.assertNotIn("download-artifact", body, name)
            fetch = run_block(text, "      - name: Fetch this attempt's jobs")
            self.assertIn('python3 -I gate/run_verdict.py fetch-list "$v/artifacts.jsonl" "$RUN" "$ATTEMPT"', fetch)
            self.assertIn('gh api "repos/$REPO/actions/artifacts/$id/zip" > "$v/zips/$name.zip"', fetch)
            self.assertNotIn("unzip", fetch)
            judge = body[body.index("      - name: Verdict"):]
            self.assertIn("python3 -I gate/run_verdict.py judge", judge)
            self.assertIn('"$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" "$GITHUB_SHA" "$REFERENCE_RESULT"', judge)
            self.assertIn("--require gate/gate_close.txt=GRAPH_GATE_PASS", judge)
        paired = VERDICT_WORKFLOWS["ref-g1-paired.yml"]
        self.assertIn("--require pair/side_effects.txt=NO_OBSERVED_WORD_EFFECT", paired)
        self.assertIn("'--require known_outputs.txt=KNOWN_OUTPUTS_MATCH'", paired)

    # The CPU step itself, run against the real cpu_guard.sh with a fake lscpu.
    def cpu_step(self, tmp, model, guard=None):
        tmp = pathlib.Path(tmp)
        (tmp / "gate").mkdir()
        if guard is None:
            shutil.copy(GATE / "cpu_guard.sh", tmp / "gate" / "cpu_guard.sh")
        else:
            (tmp / "gate" / "cpu_guard.sh").write_text(guard)
        (tmp / "gate" / "cpu_guard.sh").chmod(0o755)
        fake = tmp / "bin"
        fake.mkdir()
        (fake / "lscpu").write_text(f"#!/bin/sh\nprintf 'Architecture: x86_64\\nModel name: {model}\\n'\n")
        (fake / "lscpu").chmod(0o755)
        (tmp / "out.txt").write_text("")
        env = dict(os.environ, PATH=f"{fake}:/usr/bin:/bin", GITHUB_OUTPUT=str(tmp / "out.txt"),
                   DRAW="ubuntu-24.04 draw 3", RUNNER_TEMP=str(tmp), GITHUB_RUN_ID="7", GITHUB_RUN_ATTEMPT="1", GITHUB_SHA="abc")
        script = run_block(self.TEXT, "      - id: cpu\n")
        run = subprocess.run(["bash", "-e", "-c", script], cwd=tmp, env=env, capture_output=True, text=True)
        return run, (tmp / "out.txt").read_text(), tmp / "results" / "g1"

    def test_cpu_step_approved_refused_and_broken(self):
        with scratch_dir() as tmp:
            run, out, res = self.cpu_step(tmp, "AMD EPYC 9V45 96-Core Processor")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(out, "approved=true\n")
            self.assertFalse((res / "refused.txt").exists())
            self.assertIn("CPU approved: AMD EPYC 9V45", (res / "cpu.txt").read_text())
            self.assertEqual(sorted(p.name for p in res.iterdir()), ["cpu.txt"])
        with scratch_dir() as tmp:
            run, out, res = self.cpu_step(tmp, "AMD EPYC 9V74 80-Core Processor")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(out, "approved=false\n")
            self.assertEqual((res / "refused.txt").read_text(),
                             "REFUSED\tubuntu-24.04 draw 3\tCPU rejected: AMD EPYC 9V74 80-Core Processor\t"
                             "run=7 attempt=1 sha=abc\n")
            self.assertIn("Model name: AMD EPYC 9V74", (res / "cpu.txt").read_text())
            self.assertEqual(sorted(p.name for p in res.iterdir()), ["cpu.txt", "refused.txt"])
        with scratch_dir() as tmp:
            run, out, res = self.cpu_step(tmp, "AMD EPYC 7763", guard="#!/bin/sh\necho broken >&2\nexit 3\n")
            self.assertEqual(run.returncode, 3)
            self.assertEqual(out, "")
            self.assertFalse((res / "refused.txt").exists())

    # gate/run_verdict.py, run on draw-record archives shaped like the uploaded ones, with a provider listing.
    RUN, SHA = "4242", "a" * 40

    def verdict(self, draws, reference_result="success", attempt="1", extra=(), tamper=None, requires=None,
                member_flags=("pair/side_effects.txt",), outcomes=None):
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            zips = tmp / "zips"
            zips.mkdir()
            jobs = [{"name": "verdict", "conclusion": None}]
            listing = []
            names = [(f"draw-{o}-{d}-a{attempt}", (o, d, c, k)) for o, d, c, k in draws] + [(n, None) for n in extra]
            for number, (name, draw) in enumerate(names, 1):
                members = {}
                if draw is not None:
                    os_, d, conclusion, kind = draw
                    jobs.append({"name": f"reference ({os_}, {d})", "conclusion": conclusion})
                    if kind == "none":
                        continue
                    model = {"pass": "AMD EPYC 7763 64-Core Processor"}.get(kind, "AMD EPYC 9V45 96-Core Processor")
                    cpu = ""
                    if kind in ("refused", "both"):
                        cpu += "Model name: Intel(R) Xeon(R) 6975P-C\n"
                        members["refused.txt"] = (f"REFUSED\t{os_} draw {d}\tCPU rejected: Intel(R) Xeon(R) 6975P-C\t"
                                                  "run=7 attempt=1 sha=abc\n")
                    if kind in ("pass", "gatefail", "approved_nogate", "both"):
                        cpu += f"Model name: {model}\nCPU approved: {model}\n"
                    members["cpu.txt"] = cpu
                    if kind in ("pass", "gatefail", "both"):
                        members["gate/gate_open.txt"] = "GRAPH_GATE_OPEN_OK\n"
                        members["gate/gate_close.txt"] = ("GRAPH_GATE_PASS\n" if kind != "gatefail"
                                                          else "GRAPH_GATE_FAIL\nwarmup words differ\n")
                        members["pair/side_effects.txt"] = "NO_OBSERVED_WORD_EFFECT\n"
                else:
                    members["cpu.txt"] = "Model name: AMD EPYC 7763 64-Core Processor\n"
                artifact = {"id": number, "name": name, "expired": False,
                            "workflow_run": {"id": int(self.RUN), "head_sha": self.SHA}}
                if tamper:
                    tamper(name, members, artifact)
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                    for member, text in members.items():
                        archive.writestr(member, text)
                raw = artifact.pop("raw", None) or buffer.getvalue()
                artifact.setdefault("digest", "sha256:" + hashlib.sha256(raw).hexdigest())
                if name.endswith(f"-a{attempt}"):     # the workflow fetches only this attempt's records
                    (zips / f"{name}.zip").write_bytes(raw)
                listing.append(artifact)
            (tmp / "jobs.jsonl").write_text("".join(json.dumps(j) + "\n" for j in jobs))
            (tmp / "artifacts.jsonl").write_text("".join(json.dumps(a) + "\n" for a in listing))
            summary = tmp / "summary.md"
            flags = []
            for member, text in requires or [("gate/gate_close.txt", "GRAPH_GATE_PASS")]:
                flags += ["--require", f"{member}={text}"]
            run = subprocess.run([sys.executable, "-I", str(GATE / "run_verdict.py"), "judge", str(tmp / "jobs.jsonl"),
                                  str(tmp / "artifacts.jsonl"), str(zips), self.RUN, attempt, self.SHA,
                                  reference_result, "G1 gated", *flags,
                                  *[arg for member in member_flags for arg in ("--member", member)],
                                  *(["--outcomes", outcomes] if outcomes else [])],
                                 capture_output=True, text=True, env=dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)))
            fetch = subprocess.run([sys.executable, "-I", str(GATE / "run_verdict.py"), "fetch-list",
                                    str(tmp / "artifacts.jsonl"), self.RUN, attempt], capture_output=True, text=True)
            self.last_fetch = fetch.stdout
            return run.returncode, run.stdout, summary.read_text() if summary.exists() else ""

    SMOKE = [("ubuntu-22.04", 1, "success", "refused"), ("ubuntu-22.04", 2, "success", "pass"),
             ("ubuntu-24.04", 1, "success", "refused"), ("ubuntu-24.04", 6, "success", "pass")]

    def test_refusals_and_gate_passes_pass_with_a_coverage_table(self):
        code, out, summary = self.verdict(self.SMOKE)
        self.assertEqual(code, 0, out)
        self.assertIn("RUN_VERDICT_PASS", out)
        self.assertIn("**PASS**: 2 approved-CPU draw(s) checked, 2 refused, 4 draw(s) in attempt 1.", summary)
        self.assertIn("| OS | AMD EPYC 7763 64-Core Processor | Intel(R) Xeon(R) 6975P-C |", summary)
        self.assertIn("| ubuntu-22.04 | 1 pass | 1 refused |", summary)
        self.assertIn("| ubuntu-24.04 | 1 pass | 1 refused |", summary)

    def test_every_failure_the_lead_named_fails_the_run(self):
        cases = {
            "an approved draw whose gate did not pass": self.SMOKE[:1] + [("ubuntu-22.04", 2, "success", "gatefail")],
            "an approved draw whose job failed after the gate passed": self.SMOKE[:1] + [("ubuntu-22.04", 2, "failure", "pass")],
            "an approved draw with no gate record": self.SMOKE[:1] + [("ubuntu-22.04", 2, "failure", "approved_nogate")],
            "a draw with neither a refusal nor a gate pass": self.SMOKE + [("ubuntu-24.04", 2, "failure", "none")],
            "a draw with both a refusal and a gate pass": self.SMOKE + [("ubuntu-24.04", 2, "success", "both")],
            "a refused draw whose job did not succeed": self.SMOKE + [("ubuntu-24.04", 2, "failure", "refused")],
            "zero approved draws": [d for d in self.SMOKE if d[3] == "refused"],
            "no draws at all": [],
        }
        for why, draws in cases.items():
            code, out, summary = self.verdict(draws)
            self.assertEqual(code, 1, why)
            self.assertIn("RUN_VERDICT_FAIL", out, why)
            self.assertIn("### Why it failed", summary, why)

    def test_a_failed_or_cancelled_matrix_fails_even_with_good_records(self):
        for result in ("failure", "cancelled", "skipped"):
            code, out, _ = self.verdict(self.SMOKE, reference_result=result)
            self.assertEqual(code, 1, result)

    def test_records_of_another_attempt_are_not_counted(self):
        code, out, _ = self.verdict(self.SMOKE, attempt="2", extra=("draw-ubuntu-22.04-5-a2",))
        self.assertEqual(code, 1)
        self.assertIn("matches no draw of this attempt", out)
        code, out, _ = self.verdict(self.SMOKE, attempt="2", extra=("draw-ubuntu-22.04-2-a1",))
        self.assertEqual(code, 0, out)           # an earlier attempt's record is listed but never read
        self.assertNotIn("draw-ubuntu-22.04-2-a1", self.last_fetch)

    def test_fetch_list_names_only_this_attempts_draw_records(self):
        self.verdict(self.SMOKE)
        self.assertEqual(sorted(line.split()[1] for line in self.last_fetch.splitlines()),
                         sorted(f"draw-{o}-{d}-a1" for o, d, _, _ in self.SMOKE))

    def test_archive_checks_fail_the_run(self):
        """Nit 4 of the job-v1 review, here too: an archive is read only if its bytes have the provider's digest,
        it belongs to this run and commit, and it holds only known members."""
        target = "draw-ubuntu-22.04-2-a1"

        def only(change):
            return lambda name, members, artifact: change(members, artifact) if name == target else None

        def set_raw(members, artifact):
            artifact["raw"] = b"not a zip archive at all"
        cases = {
            "archive bytes differ from the provider digest": only(lambda m, a: a.update(digest="sha256:" + "0" * 64)),
            "provider digest": only(lambda m, a: a.update(digest="md5:" + "0" * 32)),
            "not an artifact of this run and commit": only(lambda m, a: a.update(workflow_run={"id": 1, "head_sha": self.SHA})),
            "unexpected member": only(lambda m, a: m.update({"gate/extra.txt": "x"})),
            "unexpected member '../cpu.txt'": only(lambda m, a: m.update({"../cpu.txt": "x"})),
            "no readable draw record": only(set_raw),
        }
        for why, tamper in cases.items():
            code, out, _ = self.verdict(self.SMOKE, tamper=tamper)
            self.assertEqual(code, 1, why)
            self.assertIn(why, out, why)
        code, out, _ = self.verdict(self.SMOKE, tamper=only(lambda m, a: a.update(expired=True)))
        self.assertEqual(code, 1)
        self.assertIn("provider digest", out)

    def test_a_required_pair_verdict_must_be_there(self):
        requires = [("gate/gate_close.txt", "GRAPH_GATE_PASS"), ("pair/side_effects.txt", "NO_OBSERVED_WORD_EFFECT")]
        code, out, _ = self.verdict(self.SMOKE, requires=requires)
        self.assertEqual(code, 0, out)
        code, out, _ = self.verdict(self.SMOKE, requires=requires,
                                    tamper=lambda n, m, a: m.pop("pair/side_effects.txt", None))
        self.assertEqual(code, 1)
        self.assertIn("pair/side_effects.txt is 'missing'", out)

    TIMING = ("timing/clean.tsv", "timing/probed.tsv", "timing/outputs.tsv")

    def test_tsv_members_are_allowed(self):
        """Run 49402546748: the G2 timing records are .tsv and the verdict refused the argument itself."""
        def add_timing(name, members, artifact):
            if "gate/gate_close.txt" in members:
                members.update({m: "0.5\tc\t268\n" for m in self.TIMING})
        code, out, _ = self.verdict(self.SMOKE, tamper=add_timing, member_flags=("pair/side_effects.txt", *self.TIMING))
        self.assertEqual(code, 0, out)
        self.assertIn("RUN_VERDICT_PASS", out)
        # Named as a member is allowed, not required: a record without them still passes.
        code, out, _ = self.verdict(self.SMOKE, member_flags=("pair/side_effects.txt", *self.TIMING))
        self.assertEqual(code, 0, out)
        # Not named, a .tsv in a record is still an unexpected member.
        code, out, _ = self.verdict(self.SMOKE, tamper=add_timing)
        self.assertEqual(code, 1)
        self.assertIn("unexpected member 'timing/clean.tsv'", out)

    def test_bad_member_arguments_are_refused(self):
        positional = ["j", "a", "z", self.RUN, "1", self.SHA, "success", "t"]
        good = positional + ["--member", "timing/clean.tsv", "--require", "gate/gate_close.txt=GRAPH_GATE_PASS"]
        self.assertEqual(run_verdict.parse_judge(good)[2], ["timing/clean.tsv"])
        self.assertIsNone(run_verdict.parse_judge(good)[3])
        self.assertEqual(run_verdict.parse_judge(good + ["--outcomes", "timing/outcomes.tsv"])[3], "timing/outcomes.tsv")
        for flag, value in [("--member", "timing/clean.csv"), ("--member", "../cpu.tsv"), ("--member", "/cpu.txt"),
                            ("--member", "Timing/clean.tsv"), ("--member", "timing/clean.tsv=x"),
                            ("--require", "timing/clean.tsv=0.5"), ("--require", "gate/gate_close.txt"),
                            ("--require", "gate/gate_close.txt="), ("--other", "cpu.txt"),
                            ("--outcomes", "timing/outcomes.txt"), ("--outcomes", "timing/outcomes.tsv=x"),
                            ("--outcomes", "../outcomes.tsv")]:
            with self.assertRaises(run_verdict.VerdictError, msg=f"{flag} {value}"):
                run_verdict.parse_judge(positional + [flag, value])
        with self.assertRaises(run_verdict.VerdictError):
            run_verdict.parse_judge(positional + ["--member"])
        with self.assertRaises(run_verdict.VerdictError):       # one outcome table, not two
            run_verdict.parse_judge(positional + ["--outcomes", "a.tsv", "--outcomes", "b.tsv"])

    # The case-outcome table firstblind/g2-timing/outcomes.py writes (run 49406141318: ~170-byte refusals were
    # timed as measures because nothing judged what the records said).
    HEADER = "atlas\tstep\tfile\tcase\texpect\toutcome\twords\tidentifier\tmessage\n"
    GOOD_ROWS = ("268\tc\tconstruct.jsonl\tg2t-268-construct-0001\tRETURNED\tRETURNED\t71824\t\t\n"
                 "268\tc\tconstruct.jsonl\tg2t-268-construct-0130\tANY\tREFUSED\t0\tGraphVar:nan\tNaN input\n"
                 "379\tmb\tmeasures.jsonl\tg2t-379-measure-0001\tRETURNED\tRETURNED\t14023\t\t\n")

    def with_outcomes(self, rows):
        def tamper(name, members, artifact):
            if "gate/gate_close.txt" in members:
                members["timing/outcomes.tsv"] = rows if rows is None else self.HEADER + rows
                if rows is None:
                    del members["timing/outcomes.tsv"]
        return tamper

    def test_case_outcomes_pass_when_every_case_does_what_the_kit_expects(self):
        code, out, summary = self.verdict(self.SMOKE, tamper=self.with_outcomes(self.GOOD_ROWS),
                                          outcomes="timing/outcomes.tsv")
        self.assertEqual(code, 0, out)
        self.assertIn("### Case outcomes (2 approved draw(s) with an outcome table)", summary)
        self.assertIn("| 268 | c | construct.jsonl | 2 | 2 | 0 | 0 | 0 | 0 | 0 |", summary)
        self.assertIn("| 379 | mb | measures.jsonl | 2 | 0 | 0 | 0 | 0 | 0 | 0 |", summary)
        self.assertIn("| 268 | c | construct.jsonl | GraphVar:nan | NaN input | 2 |", summary)

    def test_a_refused_or_missing_case_that_must_return_fails_the_run(self):
        refused = "379\tmb\tmeasures.jsonl\tg2t-379-measure-0002\tRETURNED\tREFUSED\t0\tGraphVar:id\tunknown M34\n"
        cases = {
            "REFUSED GraphVar:id: unknown M34": refused,
            "EMPTY": "379\tmb\tmeasures.jsonl\tg2t-379-measure-0002\tRETURNED\tEMPTY\t0\t\t\n",
            "MISSING: no file": "268\tcm\tmeasures.jsonl\tg2t-268-cmeasure-0001\tRETURNED\tMISSING\t0\t\tno file\n",
            "UNEXPECTED": "268\tcm\tmeasures.jsonl\tg2t-268-cm-phase1-0001\t-\tUNEXPECTED\t9\t\t\n",
            "DUPLICATE": "268\tc\tconstruct.jsonl\tg2t-268-construct-0001\tRETURNED\tDUPLICATE\t1\t\t\n",
            "UNREADABLE": "268\tc\tconstruct.jsonl\t-\t-\tUNREADABLE\t0\t\tnot JSON\n",
            "MISSING (ANY)": "268\tc\tconstruct.jsonl\tg2t-268-construct-0129\tANY\tMISSING\t0\t\tno record\n",
        }
        for why, row in cases.items():
            code, out, summary = self.verdict(self.SMOKE, tamper=self.with_outcomes(self.GOOD_ROWS + row),
                                              outcomes="timing/outcomes.tsv")
            self.assertEqual(code, 1, why)
            self.assertIn("did not do what the kit expects in timing/outcomes.tsv", out, why)
            self.assertIn(why.split(" (")[0], out, why)
            self.assertIn("FAILED", summary, why)
        _, _, summary = self.verdict(self.SMOKE, tamper=self.with_outcomes(self.GOOD_ROWS + refused),
                                     outcomes="timing/outcomes.tsv")
        self.assertIn("| 379 | mb | measures.jsonl | GraphVar:id | unknown M34 | 2 |", summary)

    def test_a_missing_or_malformed_outcome_table_fails_the_run(self):
        cases = {
            "timing/outcomes.tsv is missing": None,
            "has no cases": "",
            "6 fields, not 9": "268\tc\tconstruct.jsonl\tx\tRETURNED\tRETURNED\n",
            "malformed expect, outcome or words": "268\tc\tconstruct.jsonl\tx\tRETURNED\tFINE\t1\t\t\n",
            "malformed names": "268\tc/../x\tconstruct.jsonl\tx\tRETURNED\tRETURNED\t1\t\t\n",
        }
        for why, rows in cases.items():
            code, out, _ = self.verdict(self.SMOKE, tamper=self.with_outcomes(rows), outcomes="timing/outcomes.tsv")
            self.assertEqual(code, 1, why)
            self.assertIn(why, out, why)
        def no_header(name, members, artifact):
            if "gate/gate_close.txt" in members:
                members["timing/outcomes.tsv"] = self.GOOD_ROWS
        code, out, _ = self.verdict(self.SMOKE, tamper=no_header, outcomes="timing/outcomes.tsv")
        self.assertEqual(code, 1)
        self.assertIn("has no outcome header", out)
        # Not named with --outcomes, the table is an unexpected member, and nothing is judged without the flag.
        code, out, _ = self.verdict(self.SMOKE, tamper=self.with_outcomes(self.GOOD_ROWS))
        self.assertEqual(code, 1)
        self.assertIn("unexpected member 'timing/outcomes.tsv'", out)
        code, out, summary = self.verdict(self.SMOKE)
        self.assertEqual(code, 0, out)
        self.assertNotIn("Case outcomes", summary)


def folded_run(step):
    """The command of a `run: >-` step, folded as YAML folds it (lines of one indentation joined by spaces)."""
    lines = step.split("\n        run: >-\n", 1)[1].split("\n")
    body = []
    for line in lines:
        if not line.startswith("          "):
            break
        body.append(line[10:])
    return " ".join(body)


def env_alternatives(step):
    """{NAME: [value, ...]} of a step's env: each `${{ ... && 'A' || 'B' }}` gives A and B; `${{ x }}` a stand-in."""
    env = {}
    block = step.split("\n        env:\n", 1)[1].split("\n        run:", 1)[0]
    for line in block.split("\n"):
        name, value = line.strip().split(": ", 1)
        choice = re.fullmatch(r"\$\{\{ .* && '([^']*)' \|\| '([^']*)' \}\}", value)
        env[name] = list(choice.groups()) if choice else ["success"] if value.startswith("${{") else [value]
    return env


class JudgeArgumentsTest(unittest.TestCase):
    """Every workflow's real `run_verdict.py judge` command goes through the verdict's own parser, and the draw record
    it uploads holds only members that command allows and every member it requires. Run 49402546748 died in the
    verdict job on `--member timing/clean.tsv`, an argument no test had ever parsed."""
    SHELL = {"RUNNER_TEMP": "/home/runner/work/_temp", "GITHUB_RUN_ID": "49402546748", "GITHUB_RUN_ATTEMPT": "1",
             "GITHUB_SHA": "1d52b9b5a011d0a359eb1887e72b0cb55b92b424"}

    def commands(self, text):
        """Each expansion of the workflow's judge command, as argv after `judge`."""
        body = WorkflowTest.jobs(None, text)["verdict"]
        steps = [s for s in re.split(r"\n      - ", body) if "gate/run_verdict.py judge" in s]
        self.assertEqual(len(steps), 1)
        command, env = folded_run("\n" + steps[0]), env_alternatives("\n" + steps[0])
        names = sorted(env)
        out = []
        for values in itertools.product(*(env[n] for n in names)):
            shell = dict(self.SHELL, **dict(zip(names, values)))
            for value in shell.values():
                self.assertIsNone(re.search(r"[\"'$\\`*?\[]", value), value)   # plain words only: no quoting to mimic
            expanded = re.sub(r"\$([A-Z_]+)", lambda m: shell[m[1]], command)
            argv = shlex.split(expanded)
            self.assertEqual(argv[:4], ["python3", "-I", "gate/run_verdict.py", "judge"])
            out.append(argv[4:])
        return out

    def record_members(self, text):
        """The member names of the draw record the reference job uploads (paths below their common folder)."""
        body = WorkflowTest.jobs(None, text)["reference"]
        step = body[body.index("      - name: Draw record"):]
        paths = re.findall(r"(?m)^            (results/\S+)$", step.split("\n          path: |\n", 1)[1].split("\n          if-", 1)[0])
        root = os.path.commonpath([os.path.dirname(p) for p in paths])
        return [os.path.relpath(p, root) for p in paths]

    def test_every_judge_command_parses_and_matches_its_draw_record(self):
        judged = {name for name in sorted(GATED) if "gate/run_verdict.py judge" in (WORKFLOWS / name).read_text()}
        self.assertEqual(judged, {name for name, job in VERDICT_JOBS})
        for name in sorted(judged):
            text = (WORKFLOWS / name).read_text()
            record = self.record_members(text)
            for args in self.commands(text):
                with self.subTest(workflow=name, args=args[8:]):
                    _, requires, members, outcomes = run_verdict.parse_judge(args)
                    allowed = set(run_verdict.BASE_MEMBERS) | {"gate/gate_open.txt"} | {m for m, _ in requires} \
                        | set(members) | ({outcomes} if outcomes else set())
                    self.assertEqual(sorted(set(record) - allowed), [])
                    self.assertEqual(sorted({m for m, _ in requires} - set(record)), [])
                    if outcomes:
                        self.assertIn(outcomes, record)

    def test_the_g2_timing_records_are_judged_members(self):
        text = (WORKFLOWS / "ref-g2-timing.yml").read_text()
        (args,) = self.commands(text)
        _, _, members, outcomes = run_verdict.parse_judge(args)
        for member in ("timing/clean.tsv", "timing/probed.tsv", "timing/outputs.tsv"):
            self.assertIn(member, members)
            self.assertIn(member, self.record_members(text))
        # Each case's outcome is judged, and the small case-record files of every step are in the record.
        self.assertEqual(outcomes, "timing/outcomes.tsv")
        self.assertIn(outcomes, self.record_members(text))
        sys.path.insert(0, str(REPO / "firstblind" / "g2"))
        sys.path.insert(0, str(REPO / "firstblind" / "g2-timing"))
        try:
            import make_input
            import outcomes as g2_outcomes
        finally:
            del sys.path[:2]
        # The null-model record files are judged case by case but not kept (outcomes.NO_COPY).
        small = sorted(f"outputs/n{n}/{step}/{name.rsplit('.', 1)[0]}.txt"
                       for n in (268, 379) for step, name in make_input.STEP_FILES
                       if f"{step}/{name}" not in g2_outcomes.NO_COPY)
        self.assertEqual(sorted(m for m in members if m.startswith("outputs/")), small)
        self.assertEqual(sorted(m for m in self.record_members(text) if m.startswith("outputs/")), small)


FAKE_CURL = r"""#!/usr/bin/env bash
out=""; url=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2;;
    --retry|--retry-delay|--proto|--proto-redir) shift 2;;
    -*) shift;;
    *) url="$1"; shift;;
  esac
done
echo "$url" >> "$FAKE_LOG"
case "$url" in
  https://github.com/sam-cingulum/graphvar-matlab-reference/releases/download/graphvar-2.03a/GraphVar_2.03a.zip) how="$FAKE_MIRROR";;
  https://www.nitrc.org/frs/download.php/24261/GraphVar_2.03a.zip) how="$FAKE_NITRC";;
  *) echo "unexpected url $url" >&2; exit 99;;
esac
case "$how" in
  html) cp "$FAKE_HTML" "$out";;
  good) printf 'GOOD-ZIP' > "$out";;
  fail) exit 22;;
esac
"""
# Stand-in for sha256sum -c in the flow tests only (the real pinned bytes are not in this repository): the file
# "matches" when it holds GOOD-ZIP. The bot-check test uses the real sha256sum.
FAKE_SHA256SUM = r"""#!/usr/bin/env bash
read -r want path
[ "$(cat "$path")" = "GOOD-ZIP" ] && [ "$want" = "81d6a889aa8ec5a4c4604edfd98f2388d71cbba8cc93ce3ca982b3309894fb88" ]
"""
FAKE_SLEEP = "#!/usr/bin/env bash\n:\n"      # the retry pauses (5 s, 20 s) are not waited for in these tests
FAKE_UNZIP = r"""#!/usr/bin/env bash
echo "unzip $*" >> "$FAKE_LOG"
mkdir -p "$4/GraphVar_2.03a/src"
"""
# The shape of what NITRC served in run 49402546748 (an Anubis proof-of-work page, HTTP 200, text/html).
BOT_CHECK = ("<!doctype html><html lang=\"en\"><head><title>Making sure you&#39;re not a bot!</title></head>"
             "<body><h1>Making sure you&#39;re not a bot!</h1><p>Protected by Anubis</p></body></html>\n")
MIRROR = "https://github.com/sam-cingulum/graphvar-matlab-reference/releases/download/graphvar-2.03a/GraphVar_2.03a.zip"
NITRC = "https://www.nitrc.org/frs/download.php/24261/GraphVar_2.03a.zip"


class FetchGraphvarTest(unittest.TestCase):
    """tools/fetch_graphvar.sh: the mirror first, NITRC second, the pinned SHA-256 after either, and fail closed."""
    SCRIPT = REPO / "tools" / "fetch_graphvar.sh"

    def fetch(self, mirror, nitrc, fake_sha=True):
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            bin_ = tmp / "bin"
            bin_.mkdir()
            fakes = {"curl": FAKE_CURL, "unzip": FAKE_UNZIP, "sleep": FAKE_SLEEP}
            if fake_sha:
                fakes["sha256sum"] = FAKE_SHA256SUM
            for name, body in fakes.items():
                (bin_ / name).write_text(body)
                (bin_ / name).chmod(0o755)
            (tmp / "page.html").write_text(BOT_CHECK)
            log = tmp / "log.txt"
            log.touch()
            dest = tmp / "gv"
            env = dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", FAKE_LOG=str(log), FAKE_MIRROR=mirror,
                       FAKE_NITRC=nitrc, FAKE_HTML=str(tmp / "page.html"))
            run = subprocess.run(["bash", str(self.SCRIPT), str(dest)], capture_output=True, text=True, env=env)
            calls = log.read_text().splitlines()
            left = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*")) if dest.exists() else []
            return run, calls, left

    def test_a_bot_check_page_from_every_source_is_refused(self):
        run, calls, left = self.fetch("html", "html", fake_sha=False)
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(calls, [MIRROR, NITRC])           # no unzip
        self.assertEqual(left, [])                          # the refused page is not left behind
        self.assertIn(f"from {MIRROR}: refused", run.stderr)
        self.assertIn(f"from {NITRC}: refused", run.stderr)
        self.assertIn("no source gave GraphVar_2.03a.zip", run.stderr)

    def test_failed_or_wrong_sources_fail_closed(self):
        # a failed transfer is tried 3 times before the next source; a wrong page (bad hash) is not tried again
        tries = {"fail": 3, "html": 1}
        for mirror, nitrc in [("fail", "fail"), ("fail", "html"), ("html", "fail")]:
            run, calls, left = self.fetch(mirror, nitrc)
            self.assertNotEqual(run.returncode, 0, (mirror, nitrc))
            self.assertEqual(calls, [MIRROR] * tries[mirror] + [NITRC] * tries[nitrc], (mirror, nitrc))
            self.assertEqual(left, [], (mirror, nitrc))

    def test_the_mirror_is_tried_first_and_nitrc_only_after_it_is_refused(self):
        run, calls, _ = self.fetch("good", "html")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(calls[:1], [MIRROR])
        self.assertNotIn(NITRC, calls)
        self.assertTrue(calls[1].startswith("unzip "))
        for mirror, tries in (("html", 1), ("fail", 3)):
            run, calls, _ = self.fetch(mirror, "good")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(calls[:tries + 1], [MIRROR] * tries + [NITRC])
            self.assertIn(f"from {NITRC}: sha256 81d6a889", run.stdout)

    def test_the_pin_and_sources_are_fixed_in_the_script(self):
        text = self.SCRIPT.read_text()
        self.assertEqual(re.findall(r'(?m)^want="([0-9a-f]{64})"$', text),
                         ["81d6a889aa8ec5a4c4604edfd98f2388d71cbba8cc93ce3ca982b3309894fb88"])
        self.assertEqual(re.findall(r'"(https://[^"]+)"', text), [MIRROR, NITRC])
        self.assertIn("--proto '=https' --proto-redir '=https'", text)
        self.assertNotIn("${GRAPHVAR", text)               # no environment override of where bytes come from


class PairedWorkflowTest(unittest.TestCase):
    """ref-g1-paired.yml: the G1 battery calls of ref-g1-gated.yml, each run clean and then probed, with the pair
    gate's steps in the CPM order (begin-clean, clean, begin-probed, probed, reopen, finish)."""
    TEXT = (WORKFLOWS / "ref-g1-paired.yml").read_text()
    APPROVED = "steps.cpu.outputs.approved == 'true'"

    def steps(self):
        body = WorkflowTest.jobs(None, self.TEXT)["reference"]
        return re.split(r"\n      - ", body.split("\n    steps:\n", 1)[1])

    def index(self, prefix):
        found = [i for i, step in enumerate(self.steps()) if prefix in step.split("\n", 2)[0] + step.split("\n", 2)[1]]
        self.assertEqual(len(found), 1, prefix)
        return found[0]

    def battery_calls(self, text):
        calls = []
        for command in re.findall(r"\n          command: ([^\n]+)", text):
            m = re.fullmatch(re.escape(RELEASE_CHECK) + r"maxNumCompThreads\(1\); addpath\('drivers'\); (.+)", command)
            if m:
                calls.append(m.group(1))
        return calls

    def test_each_battery_call_is_g1s_and_runs_clean_then_probed(self):
        g1 = self.battery_calls((WORKFLOWS / "ref-g1-gated.yml").read_text())
        self.assertEqual(len(g1), 3)
        commands = re.findall(r"\n          command: ([^\n]+)", self.TEXT)
        self.assertEqual(len(commands), 6)
        prefix = RELEASE_CHECK + "maxNumCompThreads(1); addpath('gate/session'); addpath('drivers'); "
        steps = ("construct", "g1measures", "gemm")
        for role, half in (("clean", commands[:3]), ("probed", commands[3:])):
            for command, step, call in zip(half, steps, g1):
                self.assertEqual(command, f"{prefix}graph_session_{role}('results/session/pair/{role}', '{step}', "
                                          f"@() {call})")

    def test_pair_steps_are_in_the_cpm_order(self):
        steps = self.steps()
        order = [self.index(p) for p in ("id: setup", "id: begin_clean", "Clean run: construction",
                                         "Clean run: matrix multiply", "id: begin_probed", "Probed run: construction",
                                         "Probed run: matrix multiply", "Pair: reopen", "closing effective-MKL",
                                         "Pair: verdict", "name: Digest", "Known outputs", "name: Upload",
                                         "name: Draw record")]
        self.assertEqual(order, sorted(order))
        self.assertIn("pair_gate.py begin-clean results/session/pair results/g1 results/session/gate", steps[order[1]])
        self.assertIn('pair_gate.py begin-probed results/session/pair results/g1 results/session/gate "$RUNNER_TEMP/', steps[order[4]])
        self.assertIn("pair_gate.py reopen results/session/pair results/g1", steps[order[7]])
        self.assertIn("pair_gate.py finish results/session/pair results/g1 results/session/gate", steps[order[9]])

    def test_conditions(self):
        steps = self.steps()
        for i, step in enumerate(steps):
            cond = re.search(r"\n        if: \$\{\{ (.*) \}\}\n", "\n" + step)
            head = step.split("\n", 1)[0]
            if i == 0 or head == "id: cpu":
                continue
            self.assertTrue(cond, head)
            if head.startswith("name: Draw record"):
                self.assertEqual(cond.group(1), "always() && steps.cpu.outputs.approved != ''")
                continue
            self.assertIn(self.APPROVED, cond.group(1), head)
            self.assertNotIn("always()", cond.group(1), head)
            if any(k in step for k in ("pair_gate.py finish", "pair_gate.py begin", "graph_session_", "name: Digest",
                                       "Known outputs")):
                # Only if every earlier step passed (no status function, so success() is implied).
                self.assertNotIn("cancelled()", cond.group(1), head)
        reopen = steps[self.index("Pair: reopen")]
        self.assertIn("(steps.begin_probed.outcome == 'success' || steps.begin_probed.outcome == 'failure')", reopen)

    def test_known_outputs_are_the_g1_smoke_digests_and_the_record_carries_every_verdict(self):
        known = run_block(self.TEXT, "      - name: Known outputs")
        self.assertEqual(re.findall(r"'([0-9a-f]{64})  ([a-z]+\.jsonl?)'", known), [
            ("bc2488ee6189cd01301edfeff59e41421ffa7187574c7730e4c5f3780e3dc16a", "construct.json"),
            ("fb15a4debe36dfc3c63ff656890f421463fd59f88fc5d3af48bb21ba78cea9c7", "gemm.jsonl"),
            ("f29d0f8d3ec6999457140c2325acaaca65c60f29c7c386a62dcb54a1ac4a4046", "measures.json")])
        record = self.steps()[self.index("name: Draw record")]
        for path in ("cpu.txt", "refused.txt", "known_outputs.txt", "gate/gate_open.txt", "gate/gate_close.txt",
                     "pair/pair_verdict.txt", "pair/side_effects.txt"):
            self.assertIn(f"            results/session/{path}\n", record)
        upload = self.steps()[self.index("name: Upload")]
        self.assertIn("!results/session/pair/clean_run/", upload)

    def test_the_session_files_keep_the_clean_run_free_of_probes(self):
        clean = (GATE / "session" / "graph_session_clean.m").read_text()
        entry = (GATE / "session" / "graph_session_entry.m").read_text()
        receipt = (GATE / "session" / "graph_session_receipt.m").read_text()
        code = lambda text: "\n".join(line.split("%", 1)[0] for line in text.splitlines())
        for name, text in (("clean", clean), ("entry", entry), ("receipt", receipt)):
            for word in ("vendor", "mex(", "mkl_probe(", "wrapper_target(", "effective_warmup(", "addpath"):
                self.assertNotIn(word, code(text), f"{name}: {word}")
        probed = code((GATE / "session" / "graph_session_probed.m").read_text())
        order = [probed.index(k) for k in ("graph_session_entry(", "effective_warmup(fullfile(folder,'warmup_before",
                                           "mkl_probe(matlabroot,fullfile(folder,'mkl_before", "battery();",
                                           "mkl_probe(matlabroot,fullfile(folder,'mkl_after",
                                           "effective_warmup(fullfile(folder,'warmup_after", "graph_session_receipt(")]
        self.assertEqual(order, sorted(order))
        self.assertEqual(probed.count("battery();"), 1)
        self.assertEqual(code(clean).count("battery();"), 1)


class ProbedSessionPathTest(unittest.TestCase):
    """graph_session_probed.m, read as text (no MATLAB runs here, so the behaviour is checked statically only): the battery
    runs on the path the clean run's battery sees. Smoke 3 of G3 (run 50397289242) refused every draw because the probed
    run's g3-env0 record listed the vendor and probe folders that the clean run's did not."""
    CODE = "\n".join(line.split("%", 1)[0] for line in
                      (GATE / "session" / "graph_session_probed.m").read_text().splitlines())

    def at(self, needle, start=0):
        found = self.CODE.find(needle, start)
        self.assertGreaterEqual(found, 0, needle)
        return found

    def test_the_path_at_entry_is_recorded_before_any_addpath(self):
        entry = self.at("entry_path=path;")
        self.assertLess(entry, self.at("addpath("))
        self.assertLess(entry, self.at("graph_session_entry("))
        self.assertEqual(self.CODE.count("entry_path=path"), 1)

    def test_vendor_and_probe_folders_are_off_the_path_for_the_battery_and_the_path_is_asserted_equal(self):
        battery = self.at("battery();")
        last_probe = self.at("wrapper_target(matlabroot,provider_before")
        removed = [self.at("rmpath(probe_dir)", last_probe), self.at("rmpath(vendor)", last_probe)]
        check = self.at("assert(strcmp(path,entry_path), 'GRAPH:session:path'", last_probe)
        self.assertLess(max(removed), check)
        self.assertLess(check, battery)
        between = self.CODE[check:battery]
        for word in ("addpath", "rmpath", "path(", "restoredefaultpath", "cd("):
            self.assertNotIn(word, between.replace("strcmp(path,entry_path)", ""), word)
        self.assertEqual(self.CODE.count("battery();"), 1)

    def test_both_folders_come_back_and_the_shadow_asserts_are_repeated_before_the_closing_probes(self):
        battery = self.at("battery();")
        closing = self.at("mkl_probe(matlabroot,fullfile(folder,'mkl_after", battery)
        window = self.CODE[battery:closing]
        self.assertEqual(window.count("addpath(vendor)"), 1)
        self.assertEqual(window.count("addpath(probe_dir)"), 1)
        back = max(window.index("addpath(vendor)"), window.index("addpath(probe_dir)"))
        for name, where in (("effective_warmup", "vendor"), ("check_effective_mkl", "vendor"),
                            ("mkl_probe", "probe_dir"), ("wrapper_target", "probe_dir")):
            asserted = re.search(r"assert\(strcmp\(which\('" + name + r"'\),fullfile\(" + where + r",", window)
            self.assertTrue(asserted, name)
            self.assertGreater(asserted.start(), back, name)
        for closing_call in ("effective_warmup(fullfile(folder,'warmup_after", "wrapper_target(matlabroot,provider_after"):
            self.assertGreater(self.at(closing_call, battery), window.rindex("which('"), closing_call)

    def test_the_probe_records_keep_their_names(self):
        for name in ("warmup_before.bin", "mkl_before.tsv", "wrapper_before.tsv", "mkl_after.tsv", "wrapper_after.tsv",
                     "warmup_after.bin", "session.json"):
            self.assertIn(name, self.CODE)
        self.assertIn("graph_session_receipt(folder,'probed')", self.CODE)


class PairGateTest(unittest.TestCase):
    """gate/pair_gate.py on fabricated session records (no MATLAB): the full cycle, and each refusal."""
    HZ = os.sysconf("SC_CLK_TCK")

    def setUp(self):
        self.tmp = scratch_dir()
        self.addCleanup(self.tmp.cleanup)
        base = pathlib.Path(self.tmp.name).resolve()
        self.base = base
        self.root = base / "toolcache" / "2026.2.999" / "x64"
        for rel in pins.REQUIRED_FILES:
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_bytes(rel.encode())
        self.gate_out = base / "gate"
        self.gate_out.mkdir()
        (self.gate_out / "matlab_root.txt").write_text(f"{self.root}\n")
        (self.gate_out / "warmup_before.bin").write_bytes(b"\x01" * pins.WARMUP_BYTES)
        self.kit = base / "kit"
        self.kit.mkdir()
        (self.kit / "matrices.json").write_text("{}")
        self.pair, self.run, self.sealed = base / "pair", base / "g1", base / "temp" / "sealed"
        self.clock = iter(["100.00", "200.00"])
        patches = {"lscpu": lambda: "Architecture: x86_64\nModel name: AMD EPYC 7763 64-Core Processor\nCPU MHz: 1\n",
                   "matlab_root": lambda gate_out: self.root, "uptime": lambda: next(self.clock),
                   "probe_folders": lambda: [], "judge_probes": self.fake_judge}
        for name, value in patches.items():
            original = getattr(pair_gate, name)
            setattr(pair_gate, name, value)
            self.addCleanup(setattr, pair_gate, name, original)
        self.judged = []

    def fake_judge(self, folder, judged, gate_out, pins_):
        judged.mkdir(parents=True)
        self.judged.append(folder.name)
        return "stub judge\n"

    def session(self, role, step, start, outputs, mapped=None, loaded=()):
        folder = self.pair / role / step
        folder.mkdir()
        hexed = lambda v: v.encode().hex()
        flags = "".join(f"flag\t{f}\t{1 if f == '-batch' else 0}\n" for f in pair_gate.CENSUS_FLAGS)
        (folder / "entry.tsv").write_text(
            f"entry\tv1\nrole\t{role}\nstep\t{step}\ncmdline\tOK\nargc\t3\n{flags}other\t1\n"
            + "".join(f"initial\t{k}\t{hexed(v)}\n" for k, v in pair_gate.JOB_ENV.items())
            + "".join(f"current\t{k}\t{hexed('' if k == 'MKL_NUM_THREADS' else v)}\n" for k, v in pair_gate.JOB_ENV.items())
            + "threads\t1\nentry_end\n")
        stat_line = f"{start + 7} (MATLAB) S " + " ".join(["0"] * 18) + f" {start} 0 0"
        if mapped is None:
            mapped = ["mkl_probe.mexa64", "wrapper_target.mexa64"] if role == "probed" else []
        probe = (1, 1) if role == "probed" else (0, 0)
        (folder / "receipt.tsv").write_text(
            f"receipt\tv1\nrole\t{role}\nstat\t{stat_line}\nrelease\t{PINS['version']}\ncmdline\tOK\nargc\t3\n{flags}"
            f"other\t1\nprobe_dirs\t{probe[0]}\nprobe_on_path\t{probe[1]}\ngate_probe_dirs\t1\n"
            + "".join(f"loaded_m\t{n}\n" for n in ("ref_phase1", *loaded))
            + "".join(f"mapped_mex\t{n}\n" for n in mapped) + "receipt_end\n")
        session = {"role": role, "step": step, "release": PINS["version"], "blas": "b", "lapack": "l",
                   "matlabroot": str(self.root), "maxNumCompThreads": 1, "run_id": "7", "run_attempt": "1",
                   "commit": "abc", "job": "reference"}
        if role == "probed":
            session.update(provider=str(self.root / "bin/glnxa64/mkl.so"), dynamic="1")
            for name in ("warmup_before.bin", "warmup_after.bin", "mkl_before.tsv", "mkl_after.tsv",
                         "wrapper_before.tsv", "wrapper_after.tsv"):
                (folder / name).write_text("x")
        (folder / "session.json").write_text(json.dumps(session) + "\n")
        for rel, data in outputs.items():
            (self.run / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.run / rel).write_bytes(data)

    OUT = {"construct": {"construct.jsonl": b"{}\n", "blobs/c1.bin": b"\0" * 16},
           "gemm": {"gemm.jsonl": b"[1]\n"}}

    def cycle(self, probed_out=None, clean_extra=None, probed_mapped=None, open_seal=False, touch=False,
              probed_start=20001, clean_out=None, finish=True):
        pair_gate.begin_clean(self.pair, self.run, self.gate_out, "ubuntu-24.04", "3", str(self.kit))
        self.session("clean", "construct", 10001, (clean_out or self.OUT)["construct"], **(clean_extra or {}))
        self.session("clean", "gemm", 10002, (clean_out or self.OUT)["gemm"])
        pair_gate.begin_probed(self.pair, self.run, self.gate_out, self.sealed)
        self.assertEqual(stat.S_IMODE(self.sealed.lstat().st_mode), 0)
        self.assertEqual(list(self.run.iterdir()), [])
        self.session("probed", "construct", probed_start, (probed_out or self.OUT)["construct"], mapped=probed_mapped)
        self.session("probed", "gemm", probed_start + 1, (probed_out or self.OUT)["gemm"])
        if open_seal:
            self.sealed.chmod(0o700)
        if touch:
            (self.kit / "matrices.json").write_text("{ }")
        pair_gate.reopen(self.pair, self.run, self.sealed)
        if not finish:
            return None
        return pair_gate.finish(self.pair, self.run, self.gate_out)

    def refused(self, why, **kw):
        with self.assertRaises(pair_gate.GateError) as caught:
            self.cycle(**kw)
        self.assertIn(why, str(caught.exception))
        self.assertFalse((self.pair / "side_effects.txt").exists())

    def test_a_matching_pair_passes(self):
        text = self.cycle()
        self.assertTrue(text.startswith(pair_gate.PAIR_OK + "\nsteps\tconstruct gemm\nfiles\t3\n"), text)
        self.assertEqual((self.pair / "side_effects.txt").read_text(), "NO_OBSERVED_WORD_EFFECT\n")
        receipt = json.loads((self.pair / "clean_receipt.json").read_text())
        self.assertEqual(receipt["steps"], ["construct", "gemm"])
        self.assertEqual(sorted(receipt["results_sha256"]), ["blobs/c1.bin", "construct.jsonl", "gemm.jsonl"])
        self.assertEqual(sorted(self.judged), ["construct", "gemm"])
        self.assertEqual((self.pair / "seal.txt").read_text(), "SEALED\n")

    def test_a_different_word_is_refused(self):
        changed = {"construct": {"construct.jsonl": b"{}\n", "blobs/c1.bin": b"\0" * 15 + b"\1"}, "gemm": self.OUT["gemm"]}
        self.refused("WORD_EFFECT_OBSERVED: blobs/c1.bin differs", probed_out=changed)

    @staticmethod
    def records(rows):
        """A .jsonl of records {case, notes: {...}} as the driver writes them: one JSON object per line."""
        return b"".join(json.dumps(row).encode() + b"\n" for row in rows)

    def refusal(self, clean_out, probed_out):
        """The text of the refusal of a pair whose runs wrote clean_out and probed_out."""
        with self.assertRaises(pair_gate.GateError) as caught:
            self.cycle(clean_out=clean_out, probed_out=probed_out)
        self.assertFalse((self.pair / "side_effects.txt").exists())
        return str(caught.exception)

    def test_a_refusal_lists_every_differing_file_with_the_key_paths_of_a_record_and_no_value(self):
        clean_rows = [{"case": "J1-begin", "part": "begin", "outputs": {}},
                      {"case": "J1", "outputs": {"res": {"size": [1, 3], "hex": ["3ff0", "4000", "4008"]}},
                       "notes": {"seconds_x1000": 8123, "vmhwm_kb": "SECRETRSS111", "job": "J1", "which": "SECRETPATH/a.m"}},
                      {"case": "J2", "outputs": {"res": {"size": [1, 1], "hex": ["3ff0"]}}, "notes": {"seconds_x1000": 77}}]
        probed_rows = [clean_rows[0],
                       {"case": "J1", "outputs": {"res": {"size": [1, 3], "hex": ["3ff0", "4001", "4009"]}},
                        "notes": {"seconds_x1000": 9999, "vmhwm_kb": "SECRETRSS222", "job": "J1", "which": "SECRETPATH/a.m", "extra": 1}},
                      {"case": "J2", "outputs": {"res": {"size": [1, 1], "hex": ["3ff0"]}}, "notes": {"seconds_x1000": 78}}]
        clean = {"construct": {"construct.jsonl": self.records(clean_rows), "blobs/c1.bin": b"\0" * 16}, "gemm": {"gemm.jsonl": b"[1]\n"}}
        probed = {"construct": {"construct.jsonl": self.records(probed_rows), "blobs/c1.bin": b"\0" * 15 + b"\1"},
                  "gemm": {"gemm.jsonl": b"[2]\n"}}
        text = self.refusal(clean, probed)
        lines = text.split("\n")
        self.assertEqual(lines[0], "WORD_EFFECT_OBSERVED: blobs/c1.bin differs between the clean and the probed run")
        self.assertIn("differing files: 3 of 3 compared, 0 in one run only (names, sizes and key paths; no value)", lines[1])
        for name in ("blobs/c1.bin", "construct.jsonl", "gemm.jsonl"):
            self.assertIn(f"  {name}: clean ", text)
        self.assertIn("  blobs/c1.bin: clean 16 bytes, probed 16 bytes", text)
        self.assertIn("2 of 3 lines differ", text)
        self.assertIn("line 2 case J1: notes.extra (probed run only), notes.seconds_x1000, notes.vmhwm_kb, "
                      "outputs.res.hex: 2 of 3 elements differ, the first at index 1", text)
        self.assertIn("line 3 case J2: notes.seconds_x1000", text)
        for value in ("SECRETRSS", "SECRETPATH", "8123", "9999", "4001", "4009"):
            self.assertNotIn(value, text)

    def test_the_verdict_file_keeps_its_first_line_and_holds_the_whole_diagnosis(self):
        clean_rows = [{"case": "J1", "notes": {"seconds_x1000": 1}}]
        clean = {"construct": {"construct.jsonl": self.records(clean_rows), "blobs/c1.bin": b"\0" * 16}, "gemm": self.OUT["gemm"]}
        probed = {"construct": {"construct.jsonl": self.records([{"case": "J1", "notes": {"seconds_x1000": 2}}]),
                                "blobs/c1.bin": b"\0" * 16}, "gemm": self.OUT["gemm"]}
        self.cycle(clean_out=clean, probed_out=probed, finish=False)
        with self.assertRaises(pair_gate.GateError):
            pair_gate.main(["pair_gate.py", "finish", str(self.pair), str(self.run), str(self.gate_out)])
        verdict = (self.pair / "pair_verdict.txt").read_text()
        self.assertEqual(verdict.split("\n")[0], "PAIR_REFUSED: GateError: WORD_EFFECT_OBSERVED: construct.jsonl differs between the clean and the probed run")
        self.assertIn("    line 1 case J1: notes.seconds_x1000\n", verdict)
        self.assertTrue(verdict.endswith("\n"))
        first = [line for line in verdict.splitlines() if line][0]
        self.assertRegex(first, r"^PAIR_REFUSED: [A-Za-z]+: WORD_EFFECT_OBSERVED: \S+ differs between the clean and the probed run$")

    def test_one_differing_file_keeps_the_old_first_line(self):
        changed = {"construct": {"construct.jsonl": b"{}\n", "blobs/c1.bin": b"\0" * 15 + b"\1"}, "gemm": self.OUT["gemm"]}
        text = self.refusal(self.OUT, changed)
        self.assertEqual(text.split("\n")[0], "WORD_EFFECT_OBSERVED: blobs/c1.bin differs between the clean and the probed run")
        self.assertIn("differing files: 1 of 3 compared", text)

    def test_files_in_one_run_only_and_differing_files_are_both_listed(self):
        probed = {"construct": {"construct.jsonl": b"{}\n", "blobs/c1.bin": b"\1" * 16, "extra.txt": b"t"}, "gemm": self.OUT["gemm"]}
        text = self.refusal(self.OUT, probed)
        self.assertEqual(text.split("\n")[0], "WORD_EFFECT_OBSERVED: files in one run only: ['extra.txt']")
        self.assertIn("only in the probed run: extra.txt", text)
        self.assertIn("  blobs/c1.bin: clean 16 bytes, probed 16 bytes", text)
        self.assertIn("1 in one run only", text)

    def test_the_lists_are_capped_and_say_how_many_more(self):
        n = pair_gate.DIFF_FILE_CAP + 5
        clean = {"construct": {f"blobs/b{i:03d}.bin": b"a" for i in range(n)}, "gemm": self.OUT["gemm"]}
        probed = {"construct": {f"blobs/b{i:03d}.bin": b"b" for i in range(n)}, "gemm": self.OUT["gemm"]}
        text = self.refusal(clean, probed)
        self.assertEqual(text.count("bytes, probed 1 bytes"), pair_gate.DIFF_FILE_CAP)
        self.assertIn(f"differing files: {n} of {n + 1} compared", text)
        self.assertIn("  ... and 5 more differing file(s)", text)
        self.setUp()
        rows = lambda tag: [{"case": f"J{i}", "notes": {f"k{j:02d}": f"{tag}{j}" for j in range(pair_gate.DIFF_PATH_CAP + 8)}}
                            for i in range(pair_gate.DIFF_RECORD_CAP + 3)]
        text = self.refusal({"construct": {"a.jsonl": self.records(rows("x"))}, "gemm": self.OUT["gemm"]},
                            {"construct": {"a.jsonl": self.records(rows("y"))}, "gemm": self.OUT["gemm"]})
        self.assertEqual(len(re.findall(r"^    line [0-9]+ case J[0-9]+: ", text, re.M)), pair_gate.DIFF_RECORD_CAP)
        self.assertIn("    ... and 3 more differing line(s)", text)
        self.assertIn(", and 8 more\n", text)
        self.assertIn(f"{pair_gate.DIFF_RECORD_CAP + 3} of {pair_gate.DIFF_RECORD_CAP + 3} lines differ", text)

    def test_a_jsonl_refusal_names_the_odd_cases(self):
        clean = b'{"case": "A", "n": [1, 2]}\n{"case": "B"}\nnot json\n{"case": "D", "k": 1}\n'
        probed = b'{"case": "A", "n": [1]}\n{ "case":"B" }\nstill not json\n{"case": "D", "k": "1"}\n{"case": "E"}\n'
        text = self.refusal({"construct": {"a.jsonl": clean}, "gemm": self.OUT["gemm"]},
                            {"construct": {"a.jsonl": probed}, "gemm": self.OUT["gemm"]})
        self.assertIn("line 1 case A: n (list lengths 2 and 1)", text)
        self.assertIn("line 2 case B: the same JSON in different bytes (spacing or key order)", text)
        self.assertIn("line 3: not valid JSON in one of the two runs", text)
        self.assertIn("line 4 case D: k", text)
        self.assertIn("one run has more lines: the probed run's file is longer", text)

    def test_names_in_a_refusal_are_cleaned(self):
        left, right = {"case": "J\n1 SECRET space", "bad key\t\x00": 1}, {"case": "J\n1 SECRET space", "bad key\t\x00": 2}
        text = self.refusal({"construct": {"a.jsonl": self.records([left])}, "gemm": self.OUT["gemm"]},
                            {"construct": {"a.jsonl": self.records([right])}, "gemm": self.OUT["gemm"]})
        self.assertIn("line 1 case J?1?SECRET?space: bad?key??", text)

    def test_differing_paths_unit(self):
        found = []
        pair_gate.differing_paths({"a": {"b": [1, {"c": 2}]}, "d": None}, {"a": {"b": [1, {"c": 3}]}, "d": 0}, "", found)
        self.assertEqual(found, ["a.b[1].c", "d"])
        found = []
        pair_gate.differing_paths(1, True, "", found)
        self.assertEqual(found, ["(record)"])

    def test_a_file_in_one_run_only_is_refused(self):
        extra = {"construct": dict(self.OUT["construct"], **{"extra.txt": b"t"}), "gemm": self.OUT["gemm"]}
        self.refused("WORD_EFFECT_OBSERVED: files in one run only: ['extra.txt']", probed_out=extra)

    def test_a_probe_in_the_clean_run_is_refused(self):
        self.refused("clean/construct: probe trace ['mkl_probe.mexa64']", clean_extra={"mapped": ["mkl_probe.mexa64"]})
        self.setUp()
        self.refused("clean/construct: probe trace ['effective_warmup']", clean_extra={"loaded": ("effective_warmup",)})

    def test_probes_missing_from_the_probed_process_are_refused(self):
        self.refused("probed/construct: the probes were not in the battery's process", probed_mapped=["mkl_probe.mexa64"])

    def test_an_opened_seal_is_refused(self):
        self.refused("seal was opened", open_seal=True)

    def test_a_changed_input_is_refused(self):
        self.refused("a watched file changed", touch=True)

    def test_a_probed_session_before_its_run_began_is_refused(self):
        self.refused("did not start inside its own run", probed_start=10003)

    def test_begin_probed_refuses_an_incomplete_clean_run(self):
        pair_gate.begin_clean(self.pair, self.run, self.gate_out, "ubuntu-24.04", "3", str(self.kit))
        self.session("clean", "construct", 10001, self.OUT["construct"])
        (self.pair / "clean" / "construct" / "receipt.tsv").unlink()
        with self.assertRaises(pair_gate.GateError) as caught:
            pair_gate.begin_probed(self.pair, self.run, self.gate_out, self.sealed)
        self.assertIn("missing ['receipt.tsv']", str(caught.exception))
        self.assertFalse(self.sealed.exists())

    def test_begin_clean_refuses_an_existing_run_folder(self):
        self.run.mkdir()
        with self.assertRaises(pair_gate.GateError):
            pair_gate.begin_clean(self.pair, self.run, self.gate_out, "ubuntu-24.04", "3", str(self.kit))

    def test_the_command_line_records_a_refusal(self):
        self.pair.mkdir()
        run = subprocess.run([sys.executable, "-I", str(GATE / "pair_gate.py"), "finish", str(self.pair), str(self.run),
                              str(self.gate_out)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn("PAIR_REFUSED", run.stderr)
        self.assertTrue((self.pair / "pair_verdict.txt").read_text().startswith("PAIR_REFUSED: "))


if __name__ == "__main__":
    unittest.main()
