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
import math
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
GATED = {"ref-g1-gated.yml", "probe-p213-n4.yml", "ref-g1-paired.yml", "ref-phase1-gated.yml", "ref-p103-gated.yml", "ref-nm.yml", "ref-nm2.yml", "ref-nm3.yml", "ref-nm4.yml", "ref-nm5.yml", "ref-nm6.yml", "ref-nm6b.yml", "ref-nm6c.yml",
         "ref-nm-rank.yml", "ref-p2.yml", "ref-p2b.yml", "ref-p2c.yml", "ref-p2d.yml", "ref-g2-timing.yml",
         "ref-g2-firstblind.yml", "ref-g3-timing.yml", "ref-g3-firstblind.yml", "ref-p207a.yml", "ref-p207b.yml", "ref-p207c.yml", "ref-p207e.yml", "ref-p209.yml", "ref-p210.yml", "ref-p210b.yml", "ref-negzero.yml", "ref-negzero2.yml", "ref-negzero3.yml", "ref-p208.yml", "ref-p208-r4.yml", "ref-p208-run5.yml", "ref-p208-run6.yml", "ref-p208-run7.yml", "ref-g4body.yml", "ref-p213.yml", "ref-p207d.yml", "ref-p207m.yml", "ref-p207f.yml", "words-p207mf.yml", "ref-p207n.yml", "ref-p207o.yml", "ref-p207q.yml", "ref-p207r.yml", "ref-p207s.yml", "ref-p207t.yml", "ref-p207u.yml",
         "ref-g4-firstblind.yml"}
# Jobs inside gated workflows that are deliberately not on R2026b (evidence on old releases, no CPU gate).
UNGATED_JOBS = {("ref-nm2.yml", "old")}
# Jobs that never run MATLAB (no gate of their own): verdict jobs judge the run from the gated draws' records, and
# the plan jobs of ref-g2-firstblind.yml, ref-g3-firstblind.yml and ref-g4-firstblind.yml only read the committed kit file and write the draw matrix.
VERDICT_JOBS = {("ref-g1-gated.yml", "verdict"), ("ref-g1-paired.yml", "verdict"), ("ref-g2-timing.yml", "verdict"),
                ("trial-p208.yml", "verdict"), ("trial-p208-r4.yml", "verdict"), ("trial-p208-run5.yml", "verdict"),
                ("trial-p208-run6.yml", "verdict"), ("trial-p208-run7.yml", "verdict"),
                ("trial-g4body.yml", "verdict"), ("trial-p213.yml", "verdict"),
                ("trial-p207d.yml", "verdict"), ("trial-p207mf.yml", "verdict"),
                ("ref-g2-firstblind.yml", "verdict"), ("ref-g2-firstblind.yml", "plan"),
                ("ref-g3-timing.yml", "verdict"), ("ref-g3-firstblind.yml", "verdict"), ("ref-g3-firstblind.yml", "plan"),
                ("ref-g4-firstblind.yml", "verdict"), ("ref-g4-firstblind.yml", "plan")}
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
# Trial lanes (gate/README.md, "Trial runs"): a copy of a battery's workflow on a tiny made-up kit, run before the battery's one registered run.
# They get every gated-file check GATED gets, and they never touch a registered kit or result (WorkflowTest.test_trial_workflows_...).
TRIAL = {"trial-p208.yml", "trial-p208-r4.yml", "trial-p208-run5.yml", "trial-p208-run6.yml", "trial-p208-run7.yml", "trial-g4body.yml", "trial-p213.yml", "trial-p207d.yml", "trial-p207mf.yml"}
# The only MATLAB steps that may stand after gate/close, by workflow and exact step name (P2-13 battery): recorded, never scored, and uploaded
# apart from the results that the gate covers. late_step_problems() says what they must be; every other workflow has none.
LATE_STEPS = {name: tuple(f"{word} p213, part {part} (recorded after the gate, may fail)" for part in ("overflow", "unread", "side"))
              for name, word in (("ref-p213.yml", "Battery"), ("trial-p213.yml", "Trial"))}
# The P2-07d workflows keep the CPU record and the gate's folder in provenance/ below the results folder, beside outputs/, and upload the whole folder.
PROVENANCE = {"ref-p207d.yml", "trial-p207d.yml", "ref-p207m.yml", "ref-p207f.yml", "words-p207mf.yml", "ref-p207n.yml", "ref-p207o.yml", "ref-p207q.yml", "ref-p207r.yml", "ref-p207s.yml", "ref-p207t.yml", "ref-p207u.yml", "trial-p207mf.yml"}
LATE_KEEPS_OUT_OF = "results/p213-a"                             # the folder of the first upload, in the trial with -trial behind it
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


# A registered kit's generator that a trial workflow may name in one place only: as an argument of the sha256sum line that records the scripts in use
# (the trial's own generator imports it). It is hashed there, never run.
HASHED_ONLY = {"trial-p213.yml": "tools/gen_p213.py", "trial-p207d.yml": "tools/gen_p207d.py", "trial-p207mf.yml": "tools/gen_p207mf.py"}
HASHED_INTO = {"trial-p213.yml": r"tee -a results/[a-z0-9-]+-trial/inputs_sha256\.txt",       # the end of that line
               "trial-p207d.yml": r"tee results/p207d-trial/provenance/generators_sha256\.txt",
               "trial-p207mf.yml": r"tee results/p207mf-trial/provenance/generators_sha256\.txt"}


def without_hashed_only(name, text):
    """the workflow's text without that one argument, if it stands in exactly one line that does nothing but hash scripts into its list"""
    script = HASHED_ONLY.get(name)
    lines = re.findall(r"(?m)^          sha256sum(?: [A-Za-z0-9_.][A-Za-z0-9_./-]*)+ \| " + HASHED_INTO.get(name, "none") + "$", text)
    lines = [x for x in lines if script and x.count(f" {script} ") == 1]
    return text.replace(lines[0], lines[0].replace(f" {script} ", " ")) if len(lines) == 1 else text


def late_step_problems(name, body):
    """What is wrong with the MATLAB steps of a job of a workflow in LATE_STEPS: exactly the named ones stand after the gate's closing and after the
    first upload, each may fail, has a limit of its own and keeps out of the first upload's folder; every other one stands inside the gate."""
    steps = re.split(r"(?m)^      - ", body)
    closing = [i for i, s in enumerate(steps) if "        uses: ./gate/close\n" in s]
    opening = [i for i, s in enumerate(steps) if "        uses: ./gate/open\n" in s]
    upload = [i for i, s in enumerate(steps) if "uses: actions/upload-artifact@" in s]
    if len(opening) != 1 or len(closing) != 1 or not upload:
        return ["not one opening, one closing and an upload"]
    problems, late = [], []
    for i, step in enumerate(steps):
        if "uses: matlab-actions/run-command@" not in step:
            continue
        title = re.match(r'(?:id: \S+\n        )?name: "?([^"\n]*)', step)
        title = title[1] if title else step.split("\n")[0]
        command = re.search(r"\n          command: ([^\n]+)", step)
        if not command or not command[1].startswith(RELEASE_CHECK):
            problems.append(f"{title}: the release check does not begin its command")
        if title not in LATE_STEPS[name]:
            if not opening[0] < i < closing[0]:
                problems.append(f"{title}: not one of the late steps, but outside the gate")
            continue
        late.append(title)
        if i < closing[0]:
            problems.append(f"{title}: before the gate's closing")
        if i < upload[0]:
            problems.append(f"{title}: before the first upload")
        if "\n        continue-on-error: true\n" not in step:
            problems.append(f"{title}: not a step that may fail")
        if not re.search(r"\n        timeout-minutes: [1-9][0-9]*\n", step):
            problems.append(f"{title}: no time limit of its own")
        if LATE_KEEPS_OUT_OF in step:
            problems.append(f"{title}: writes into the folder of the first upload")
    if sorted(late) != sorted(LATE_STEPS[name]):
        problems.append(f"the late steps are {late}")
    return problems


class LateStepsTest(unittest.TestCase):
    """The exception for the two P2-13 workflows: each demand of late_step_problems() has a changed copy that breaks it alone."""

    def each(self):
        for name in sorted(LATE_STEPS):
            body = WorkflowTest.jobs(None, (WORKFLOWS / name).read_text())["battery"]
            steps = re.split(r"(?m)^      - ", body)

            def find(words, steps=steps):
                got = [i for i, s in enumerate(steps) if words in s]
                self.assertEqual(len(got), 1, f"{name}: {words}")
                return got[0]
            with self.subTest(name):
                yield name, steps, find

    def broken(self, name, steps, *want):
        found = late_step_problems(name, "      - ".join(steps))
        self.assertEqual(len(found), len(want), found)
        for w, f in zip(want, found):
            self.assertIn(w, f)

    @staticmethod
    def moved(steps, i, before):
        """a copy with step i standing in front of step `before`"""
        out = [s for k, s in enumerate(steps) if k != i]
        out.insert(before - (i < before), steps[i])
        return out

    def test_only_these_two_workflows_have_late_steps(self):
        self.assertEqual(set(LATE_STEPS), {"ref-p213.yml", "trial-p213.yml"})
        self.assertEqual({len(v) for v in LATE_STEPS.values()}, {3})
        for name, steps, _ in self.each():
            self.assertEqual(late_step_problems(name, "      - ".join(steps)), [])

    def test_a_scored_step_behind_the_close(self):
        for name, steps, find in self.each():
            self.broken(name, self.moved(steps, find("part big ("), find("./gate/close") + 1), "outside the gate")

    def test_a_scored_step_before_the_opening(self):
        for name, steps, find in self.each():
            self.broken(name, self.moved(steps, find("part gh ("), find("./gate/open")), "outside the gate")

    def test_a_fourth_late_step(self):
        for name, steps, find in self.each():
            i = find("part side (")
            self.broken(name, steps[:i + 1] + [steps[i].replace("part side (", "part more (")] + steps[i + 1:], "outside the gate")
            self.broken(name, steps[:i + 1] + [steps[i]] + steps[i + 1:], "the late steps are")

    def test_a_late_step_missing(self):
        for name, steps, find in self.each():
            i = find("part unread (")
            self.broken(name, steps[:i] + steps[i + 1:], "the late steps are")

    def test_a_late_step_before_the_first_upload(self):
        for name, steps, find in self.each():
            self.broken(name, self.moved(steps, find("part overflow ("), find("First upload")), "before the first upload")

    def test_a_late_step_before_the_close(self):
        for name, steps, find in self.each():
            self.broken(name, self.moved(steps, find("part overflow ("), find("./gate/close")), "before the gate's closing", "before the first upload")

    def test_a_late_step_that_writes_into_the_first_folder(self):
        for name, steps, find in self.each():
            i = find("part side (")
            self.broken(name, steps[:i] + [steps[i].replace("results/p213-b", "results/p213-a")] + steps[i + 1:], "the folder of the first upload")

    def test_a_late_step_that_stops_the_job_or_has_no_limit(self):
        for name, steps, find in self.each():
            i = find("part side (")
            self.broken(name, steps[:i] + [steps[i].replace("        continue-on-error: true\n", "")] + steps[i + 1:], "not a step that may fail")
            self.broken(name, steps[:i] + [re.sub(r"        timeout-minutes: \d+\n", "", steps[i])] + steps[i + 1:], "no time limit")

    def test_a_command_without_the_release_check(self):
        for name, steps, find in self.each():
            for part in ("ms", "side"):
                i = find(f"part {part} (")
                self.broken(name, steps[:i] + [steps[i].replace("graph_release_check(); ", "")] + steps[i + 1:], "the release check")


class WorkflowTest(unittest.TestCase):
    USES = re.compile(r"^\s*(?:- )?uses: (\S+)\s*$", re.M)

    def jobs(self, text):
        """Split a workflow into its jobs by the two-space job keys under 'jobs:'."""
        body = text.split("\njobs:\n", 1)[1]
        parts = re.split(r"(?m)^  ([A-Za-z0-9_-]+):\n", body)
        return dict(zip(parts[1::2], parts[2::2]))

    def test_every_workflow_is_classified(self):
        present = {p.name for p in WORKFLOWS.glob("*.yml")}
        self.assertEqual(present, GATED | set(HISTORICAL) | SELFTEST | TRIAL)
        self.assertFalse(GATED & set(HISTORICAL))
        self.assertFalse(TRIAL & (GATED | set(HISTORICAL) | SELFTEST))

    def test_historical_workflows_are_byte_identical(self):
        for name, digest in HISTORICAL.items():
            self.assertEqual(sha(WORKFLOWS / name), digest, name)
        for rel, digest in HISTORICAL_TOOLS.items():
            self.assertEqual(sha(REPO / rel), digest, rel)

    def test_every_action_in_gated_files_is_pinned_by_sha(self):
        allowed = {f"{owner_repo}@{sha_}" for owner_repo, sha_ in PINS["actions"].items()}
        allowed |= {"./gate/open", "./gate/close"}
        files = [WORKFLOWS / n for n in sorted(GATED | SELFTEST | TRIAL)] + [GATE / "open" / "action.yml",
                                                                    GATE / "close" / "action.yml"]
        for path in files:
            uses = self.USES.findall(path.read_text())
            self.assertTrue(uses, path.name)
            for use in uses:
                self.assertIn(use, allowed, f"{path.name}: {use}")

    def test_gated_jobs_open_before_and_close_after_matlab(self):
        for name in sorted(GATED | TRIAL):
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
                if name in LATE_STEPS:
                    self.assertEqual(late_step_problems(name, body), [], f"{name}/{job}")
                    runs = [r for r in runs if r < closing]
                self.assertTrue(runs, f"{name}/{job}")
                self.assertTrue(0 < opening < runs[0] <= runs[-1] < closing, f"{name}/{job} gate order")
                self.assertIn("      - id: setup\n", body[:opening])
                self.assertEqual(body.count("./gate/open"), 1)
                self.assertEqual(body.count("./gate/close"), 1)
                inside = "/provenance" if name in PROVENANCE else ""
                res = re.search(rf"\n          out: (results/[a-z0-9_-]+){inside}/gate\n", body[opening:]).group(1)
                self.assertIn(f"gate/cpu_guard.sh {res}{inside}/cpu.txt", body)
                self.assertIn(f"record: {res}{inside}/cpu.txt", body)
                upload = body[body.find("actions/upload-artifact@"):]
                self.assertTrue(re.search(rf"\n          path: {res}\n", upload) or f"{res}{inside}/gate/" in upload,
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

    def test_trial_workflows_never_touch_a_registered_kit(self):
        """A trial lane runs on its own kit and writes its own results: every cases/ and results/ path ends in -trial, every artifact is
        named trial-..., the kit comes from a tools/gen_*_trial.py; and no gated (registered) workflow names a -trial path or generator."""
        self.assertTrue(TRIAL)
        for name in sorted(TRIAL):
            text = (WORKFLOWS / name).read_text()
            folders = re.findall(r"\b(?:cases|results)/([A-Za-z0-9_.-]+)", text)
            self.assertGreater(len(folders), 10, name)
            for folder in folders:
                self.assertTrue(folder.endswith("-trial"), f"{name}: {folder}")
            artifacts = re.findall(r"uses: actions/upload-artifact@[0-9a-f]{40}\n        with:\n          name: ([^\n]+)\n", text)
            self.assertGreaterEqual(len(artifacts), 2, name)
            for artifact in artifacts:
                self.assertTrue(artifact.startswith("trial-"), f"{name}: {artifact}")
            generators = re.findall(r"tools/(gen_[A-Za-z0-9_]+)\.py", without_hashed_only(name, text))
            self.assertTrue(generators, name)
            for generator in generators:
                self.assertRegex(generator, r"^gen_[a-z0-9_]+_trial$", name)
                self.assertTrue((REPO / "tools" / f"{generator}.py").is_file(), name)
        for name in sorted(GATED):
            text = (WORKFLOWS / name).read_text()
            self.assertNotRegex(text, r"(?:cases|results)/[A-Za-z0-9_.-]*-trial", name)
            self.assertNotRegex(text, r"tools/gen_\w+_trial", name)
            self.assertNotIn("trial_check", text, name)


class HashedOnlyTest(unittest.TestCase):
    """The exception for the generator that trial-p213.yml and trial-p207d.yml hash: named anywhere else, or run, it stays forbidden."""
    FORBIDDEN = r"tools/gen_p213\.py"
    FORBIDDEN_P207D = r"tools/gen_p207d\.py"

    def test_only_the_hash_line_of_this_trial(self):
        self.assertEqual(HASHED_ONLY, {"trial-p213.yml": "tools/gen_p213.py", "trial-p207d.yml": "tools/gen_p207d.py",
                                       "trial-p207mf.yml": "tools/gen_p207mf.py"})
        self.assertEqual(set(HASHED_INTO), set(HASHED_ONLY))
        text = (WORKFLOWS / "trial-p213.yml").read_text()
        self.assertEqual(text.count("tools/gen_p213.py"), 1)
        self.assertNotRegex(without_hashed_only("trial-p213.yml", text), self.FORBIDDEN)
        self.assertRegex(without_hashed_only("trial-g4body.yml", text), self.FORBIDDEN)

    def test_every_other_use_stays_forbidden(self):
        text = (WORKFLOWS / "trial-p213.yml").read_text()
        run = "python3 -I -B tools/gen_p213_trial.py cases/p213-trial"
        self.assertEqual(text.count(run), 1)
        line = next(x for x in text.split("\n") if " tools/gen_p213.py " in x)
        for old, new in ((run, "python3 -I -B tools/gen_p213.py cases/p213-trial"), (run, run + "\n          python3 -I -B tools/gen_p213.py x"),
                         (line, line + "; python3 -I -B tools/gen_p213.py x"), (line, line.replace("sha256sum ", "python3 ")),
                         (line, line.replace(" | tee -a", " && python3 tools/gen_p213.py | tee -a")), (line, line + "\n" + line)):
            with self.subTest(new[-60:]):
                self.assertRegex(without_hashed_only("trial-p213.yml", text.replace(old, new)), self.FORBIDDEN)

    def test_only_the_hash_line_of_the_p207d_trial(self):
        text = (WORKFLOWS / "trial-p207d.yml").read_text()
        self.assertEqual(text.count("tools/gen_p207d.py"), 1)
        self.assertNotRegex(without_hashed_only("trial-p207d.yml", text), self.FORBIDDEN_P207D)
        for other in ("trial-p213.yml", "trial-g4body.yml"):
            self.assertRegex(without_hashed_only(other, text), self.FORBIDDEN_P207D)

    def test_every_other_use_in_the_p207d_trial_stays_forbidden(self):
        text = (WORKFLOWS / "trial-p207d.yml").read_text()
        run = "python3 -I -B tools/gen_p207d_trial.py cases/p207d-trial"
        self.assertEqual(text.count(run), 1)
        line = next(x for x in text.split("\n") if " tools/gen_p207d.py " in x)
        for old, new in ((run, "python3 -I -B tools/gen_p207d.py cases/p207d-trial"), (run, run + "\n          python3 -I -B tools/gen_p207d.py x"),
                         (line, line + "; python3 -I -B tools/gen_p207d.py x"), (line, line.replace("sha256sum ", "python3 ")),
                         (line, line.replace(" | tee ", " && python3 tools/gen_p207d.py | tee ")), (line, line + "\n" + line),
                         (line, line.replace("generators_sha256", "inputs_sha256")), (line, line.replace("sha256sum ", "sha256sum -c "))):
            with self.subTest(new[-60:]):
                changed = text.replace(old, new)
                self.assertNotEqual(changed, text)
                self.assertRegex(without_hashed_only("trial-p207d.yml", changed), self.FORBIDDEN_P207D)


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
        self.assertEqual(judged, {name for name, job in VERDICT_JOBS if name not in TRIAL})     # a trial's verdict is tools/trial_check.py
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


# ------------------------------------------------------------------------------------------------ trial lanes (gate/README.md, "Trial runs")
TRIAL_CHECK = REPO / "tools" / "trial_check.py"
GEN_TRIAL = REPO / "tools" / "gen_p208_trial.py"
GEN_REAL = REPO / "tools" / "gen_p208.py"
GEN_REAL_CONF = REPO / "tools" / "gen_p208_conf.py"
GEN_REAL_SHA256 = "4d893e407c059ac5a58872404ba828ebac19bb70f5cb578c6159176f60caf5e1"
T = "tr-"          # every case id of the trial kit starts with this, and every set name with TS (the real kits' never do)
TS = "tr_"


def real_kits(folder):
    """the registered kit files (main and conf) generated into `folder`"""
    assert run_py(GEN_REAL, folder).returncode == 0
    assert run_py(GEN_REAL_CONF, folder).returncode == 0
    return folder


def run_py(*args, env=None):
    return subprocess.run([sys.executable, "-I", "-B", *map(str, args)], capture_output=True, text=True, env=env)


class TrialKitTestBase(unittest.TestCase):
    """The trial kit of P2-08 generated once into a scratch folder (class level), and its TRIAL_EXPECT.json."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = scratch_dir()
        cls.kit = pathlib.Path(cls._tmp.name) / "trial"
        run = run_py(GEN_TRIAL, cls.kit)
        assert run.returncode == 0, run.stderr
        cls.expect = json.loads((cls.kit / "TRIAL_EXPECT.json").read_text())
        cls.q = json.loads((cls.kit / "p208_in.json").read_text())
        cls.conf = json.loads((cls.kit / "p208_conf_in.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()


class TrialWorkflowShapeTest(unittest.TestCase):
    """trial-p208.yml is ref-p208.yml's battery on the trial kit: same steps, same gate, same driver calls, other paths."""
    TEXT = (WORKFLOWS / "trial-p208.yml").read_text()
    REAL = (WORKFLOWS / "ref-p208.yml").read_text()
    APPROVED = "steps.cpu.outputs.approved == 'true'"
    PATHS = (("'cases/p208'", "'cases/p208-trial'"), ("'results/p208'", "'results/p208-trial'"))

    @staticmethod
    def battery_steps(text):
        """[(part, group condition, timeout, command)] of the driver steps, in order"""
        out = []
        for m in re.finditer(r"      - name: \"[^\"]*part (\w+) [^\n]*\n        if: \$\{\{ ([^\n]*) \}\}\n        timeout-minutes: (\d+)\n"
                             r"        uses: matlab-actions/run-command@[0-9a-f]{40}\n        with:\n          command: ([^\n]+)\n", text):
            out.append((m[1], re.search(r"matrix\.group == '(\w)'", m[2])[1], int(m[3]), m[4]))
        return out

    def test_the_driver_calls_are_the_registered_runs_on_the_trial_paths(self):
        real, trial = self.battery_steps(self.REAL), self.battery_steps(self.TEXT)
        self.assertEqual(len(real), 21)
        self.assertEqual([r[0] for r in real], [t[0] for t in trial])
        for r, t in zip(real, trial):
            command = r[3]
            for old, new in self.PATHS:
                self.assertIn(old, command)
                command = command.replace(old, new)
            self.assertEqual(command, t[3], r[0])
            self.assertEqual(r[1], t[1], r[0])
            self.assertLessEqual(t[2], 60 if t[0] == "np1k" else 15, f"{t[0]}: the trial's step timeouts are short (np1k: 60)")
            self.assertLessEqual(t[2], r[2], t[0])
            self.assertIn(self.APPROVED, self.TEXT.split(f'part {t[0]} ', 1)[1].split("uses: matlab-actions", 1)[0])
        self.assertEqual(self.TEXT.count("ref_p208("), 21)

    def test_both_workflows_run_part_conf_in_group_a_on_the_driver_call_of_every_other_part(self):
        for text in (self.REAL, self.TEXT):
            conf = [step for step in self.battery_steps(text) if step[0] == "conf"]
            self.assertEqual(len(conf), 1)
            self.assertEqual(conf[0][1], "a")
            self.assertIn("'conf', fullfile(getenv('RUNNER_TEMP'),'p208logged'))", conf[0][3])
            parts = [step[0] for step in self.battery_steps(text) if step[1] == "a"]
            self.assertEqual(parts[-1], "conf")                      # after g1d, the last part of group a
        self.assertIn("python3 -I tools/gen_p208_conf.py cases/p208", self.REAL)
        self.assertNotIn("gen_p208_conf", self.TEXT)               # the trial's own generator writes the trial's conf kit too

    def test_same_environment_as_the_registered_run(self):
        def top(text):
            return text.split("\njobs:\n")[0].split("\nenv:\n")[1]
        self.assertEqual(top(self.TEXT), top(self.REAL))
        for key in ("products: Statistics_and_Machine_Learning_Toolbox", "uses: ./gate/open", "uses: ./gate/close",
                    "tools/fetch_graphvar.sh \"$RUNNER_TEMP/gv\"", "tools/fetch_bct.sh \"$RUNNER_TEMP/bct\"",
                    "tools/p208_make_logged.py \"$RUNNER_TEMP/bct/2019_03_03_BCT\" \"$RUNNER_TEMP/p208logged\""):
            self.assertIn(key, self.TEXT)
            self.assertIn(key, self.REAL)
        self.assertIn("os: [ubuntu-22.04, ubuntu-24.04]", self.TEXT)
        self.assertIn("group: [a, b, c, d]", self.TEXT)
        self.assertRegex(self.TEXT, r"draw: \[1, 2, 3, 4, 5, 6\]")
        self.assertIn("draw: [1, 2, 3, 4, 5, 6]", self.REAL)         # as many draws as the registered run
        self.assertIn("fail-fast: false", self.TEXT)
        # the same driver and helper bytes are hashed into inputs_sha256.txt as in the registered run (the lead compares those lines)
        self.assertIn("sha256sum tools/gen_p208_trial.py tools/p208_make_logged.py drivers/ref_p208.m", self.TEXT)
        self.assertIn("sha256sum tools/gen_p208.py tools/gen_p208_conf.py tools/p208_make_logged.py drivers/ref_p208.m", self.REAL)
        self.assertIn("find drivers/p208 -type f | LC_ALL=C sort | xargs sha256sum", self.TEXT)

    def test_the_groups_of_parts_are_those_of_trial_expect(self):
        groups = {}
        for part, group, _, _ in self.battery_steps(self.TEXT):
            groups.setdefault(group, []).append(part)
        env_group = {"env": "a", "rs": "a", "cmp": "a"}
        for part, group in env_group.items():
            self.assertIn(part, groups[group])
        spec = importlib.util.spec_from_file_location("gen_p208_trial_for_groups", GEN_TRIAL)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual({g: sorted(p) for g, p in groups.items()}, {g: sorted(p) for g, p in module.PARTS_BY_GROUP.items()})

    def steps(self):
        body = WorkflowTest.jobs(None, self.TEXT)["battery"]
        return re.split(r"\n      - ", body.split("\n    steps:\n", 1)[1])

    def test_every_step_after_the_cpu_guard_is_skipped_on_refusal(self):
        steps = self.steps()
        cpu = [i for i, s in enumerate(steps) if s.startswith("id: cpu\n")]
        self.assertEqual(len(cpu), 1)
        self.assertIn("gate/cpu_guard.sh results/p208-trial/cpu.txt", steps[cpu[0]])
        later = steps[cpu[0] + 1:]
        self.assertGreater(len(later), 25)
        for step in later[:-1]:
            cond = re.search(r"\n        if: \$\{\{ (.*) \}\}\n", "\n" + step)
            self.assertTrue(cond and self.APPROVED in cond.group(1), step.splitlines()[0])
        record = later[-1]
        self.assertTrue(record.startswith("name: Draw record"), record)
        self.assertIn("if: ${{ always() && steps.cpu.outputs.approved != '' }}", record)
        self.assertIn("name: trial-draw-${{ matrix.os }}-${{ matrix.draw }}-${{ matrix.group }}-a${{ github.run_attempt }}", record)
        for path in ("cpu.txt", "refused.txt", "gate/gate_open.txt", "gate/gate_close.txt", "trial_check.txt", "outputs_sha256.txt"):
            self.assertIn(f"            results/p208-trial/{path}\n", record)

    def test_trial_check_runs_after_the_battery_for_the_jobs_group(self):
        steps = self.steps()
        check = [s for s in steps if s.startswith("name: Trial check")]
        self.assertEqual(len(check), 1)
        self.assertIn('python3 -I tools/trial_check.py results/p208-trial cases/p208-trial/TRIAL_EXPECT.json --group "${{ matrix.group }}"', check[0])
        self.assertIn("| tee results/p208-trial/trial_check.txt", check[0])
        self.assertIn("set -euo pipefail", check[0])               # the check's exit status is the step's
        self.assertIn("if: ${{ always() && steps.cpu.outputs.approved == 'true' && steps.setup.outcome == 'success' }}", check[0])
        names = [s.splitlines()[0] for s in steps]
        last_matlab = max(i for i, s in enumerate(steps) if "matlab-actions/run-command" in s)
        self.assertGreater(names.index(check[0].splitlines()[0]), last_matlab)

    def test_verdict_job_needs_every_draw_and_always_runs(self):
        body = "\n" + WorkflowTest.jobs(None, self.TEXT)["verdict"]
        self.assertIn("\n    needs: battery\n", body)
        self.assertIn("\n    if: ${{ always() }}\n", body)
        self.assertIn("\n    permissions:\n      contents: read\n      actions: read\n", body)
        self.assertEqual(WorkflowTest.USES.findall(body), ["actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683"])
        self.assertNotIn("download-artifact", body)
        fetch = run_block(self.TEXT, "      - name: Fetch this attempt's jobs")
        self.assertIn('python3 -I tools/trial_check.py fetch-list "$v/artifacts.jsonl" "$RUN" "$ATTEMPT"', fetch)
        self.assertIn('gh api "repos/$REPO/actions/artifacts/$id/zip" > "$v/zips/$name.zip"', fetch)
        self.assertIn('python3 -I tools/gen_p208_trial.py "$v/kit"', fetch)
        self.assertNotIn("unzip", fetch)
        judge = body[body.index("      - name: Verdict"):]
        self.assertIn("python3 -I tools/trial_check.py verdict", judge)
        self.assertIn('"$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" "$GITHUB_SHA" "$BATTERY_RESULT"', judge)
        self.assertIn('"$RUNNER_TEMP/verdict/kit/TRIAL_EXPECT.json"', judge)
        self.assertIn("BATTERY_RESULT: ${{ needs.battery.result }}", judge)

    def test_the_np1k_step_has_time_for_1000_permutations_and_the_job_for_every_step(self):
        """gap A: the trial's np1k step holds the two scale jobs (nperm 1000) and gets 60 minutes; the job's cap holds that step and the others"""
        np1k = [step for step in self.battery_steps(self.TEXT) if step[0] == "np1k"]
        self.assertEqual([(s[1], s[2]) for s in np1k], [("c", 60)])
        body = WorkflowTest.jobs(None, self.TEXT)["battery"]
        job_cap = int(re.search(r"\n    timeout-minutes: (\d+)\n", "\n" + body)[1])
        group_c = sum(step[2] for step in self.battery_steps(self.TEXT) if step[1] == "c")
        self.assertGreaterEqual(job_cap, group_c + 30, "the job cap holds group c's steps and the set-up steps")
        self.assertLessEqual(job_cap, 360)

    def test_seconds_reach_the_job_summary_and_the_verdict_gets_the_step_times(self):
        steps = self.steps()
        seconds = [s for s in steps if s.startswith("name: Seconds and record sizes")]
        self.assertEqual(len(seconds), 1)
        self.assertIn("sed -n '/^seconds (/,$p' results/p208-trial/trial_check.txt", seconds[0])
        self.assertIn('>> "$GITHUB_STEP_SUMMARY"', seconds[0])
        names = [s.splitlines()[0] for s in steps]
        self.assertGreater(names.index(seconds[0].splitlines()[0]), names.index([s for s in names if s.startswith("name: Trial check")][0]))
        fetch = run_block(self.TEXT, "      - name: Fetch this attempt's jobs")
        self.assertIn("steps: [.steps[] | {name, started_at, completed_at}]", fetch)

    def test_the_workflow_is_dispatch_only_and_names_no_registered_result(self):
        self.assertIn("\non: workflow_dispatch\n", self.TEXT)
        self.assertNotRegex(self.TEXT, r"\binputs\.")
        self.assertNotRegex(self.TEXT, r"p208-(os|ubuntu)")          # no registered artifact name

    # The CPU step itself, run against the real cpu_guard.sh with a fake lscpu (as for ref-g1-gated.yml).
    def cpu_run(self, model, guard=None):
        with scratch_dir() as tmp:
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
                       DRAW="ubuntu-24.04 draw 3 group b", RUNNER_TEMP=str(tmp), GITHUB_RUN_ID="7", GITHUB_RUN_ATTEMPT="1", GITHUB_SHA="abc")
            script = run_block(self.TEXT, "      - id: cpu\n")
            run = subprocess.run(["bash", "-e", "-c", script], cwd=tmp, env=env, capture_output=True, text=True)
            res = tmp / "results" / "p208-trial"
            files = sorted(p.name for p in res.iterdir()) if res.is_dir() else []
            return run, (tmp / "out.txt").read_text(), files, \
                {n: (res / n).read_text() for n in files}

    def test_cpu_step_approved_refused_and_broken(self):
        run, out, files, texts = self.cpu_run("AMD EPYC 9V45 96-Core Processor")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(out, "approved=true\n")
        self.assertEqual(files, ["cpu.txt"])
        self.assertIn("CPU approved: AMD EPYC 9V45", texts["cpu.txt"])
        run, out, files, texts = self.cpu_run("AMD EPYC 9V74 80-Core Processor")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(out, "approved=false\n")
        self.assertEqual(files, ["cpu.txt", "refused.txt"])
        self.assertEqual(texts["refused.txt"], "REFUSED\tubuntu-24.04 draw 3 group b\tCPU rejected: AMD EPYC 9V74 80-Core Processor\t"
                                               "run=7 attempt=1 sha=abc\n")
        run, out, files, texts = self.cpu_run("AMD EPYC 7763", guard="#!/bin/sh\necho broken >&2\nexit 3\n")
        self.assertEqual(run.returncode, 3)
        self.assertEqual(out, "")
        self.assertNotIn("refused.txt", files)


class TrialKitTest(TrialKitTestBase):
    """tools/gen_p208_trial.py: the real kit's schema, tiny, deterministic, nothing shared with a registered run's kit."""

    KIT_FILES = ("p208_in.json", "p208_in.bin", "p208_conf_in.json", "p208_conf_in.bin", "TRIAL_EXPECT.json")

    def test_gen_p208_is_the_pinned_file_and_is_never_run_with_changes(self):
        self.assertEqual(sha(GEN_REAL), GEN_REAL_SHA256)

    def test_the_generator_is_deterministic(self):
        with scratch_dir() as tmp:
            again = pathlib.Path(tmp) / "again"
            self.assertEqual(run_py(GEN_TRIAL, again).returncode, 0)
            self.assertEqual(sorted(p.name for p in again.iterdir()), sorted(self.KIT_FILES))
            for name in self.KIT_FILES:
                self.assertEqual((again / name).read_bytes(), (self.kit / name).read_bytes(), name)

    def run_overlap(self, trial, *real):
        run = run_py(TRIAL_CHECK, "overlap", trial, *real)
        return run.returncode, run.stdout

    def test_nothing_is_shared_with_the_registered_kits(self):
        """THE RULE for every trial kit: no input of any kind is one a registered run also uses (matrices, set names, case ids, cmp pairs,
        partitions, randsample (c, seed) pairs, seeds, the job seed J), against the real main kit AND the real conf kit"""
        with scratch_dir() as tmp:
            real = real_kits(pathlib.Path(tmp) / "real")
            code, out = self.run_overlap(self.kit, real)
            self.assertEqual(code, 0, out)
            self.assertTrue(out.startswith("KIT_OVERLAP_NONE\n"), out)
            for kind in ("matrices", "set names", "job ids", "cmp ids", "rs ids", "cmp pairs", "partitions", "rs (c, seed)", "seeds", "job seed J"):
                self.assertRegex(out, rf"(?m)^{re.escape(kind)} +[1-9]\d* +[1-9]\d* +0$")      # something to compare, and nothing shared
            # and the same by hand for the strongest of them
            rq = json.loads((real / "p208_in.json").read_text())
            rc = json.loads((real / "p208_conf_in.json").read_text())
            for kit in (self.q, self.conf):
                self.assertNotEqual(kit["J"], rq["J"])
                self.assertNotEqual(kit["J"], rc["J"])
                self.assertTrue(all(c["id"].startswith(T) for c in kit["cmp"] + kit["rs"] + kit["jobs"]))
                self.assertTrue(all(name.startswith(TS) for name in kit["sets"]))
                for job in kit["jobs"]:
                    self.assertTrue(job["set"].startswith(TS) and job.get("set2", TS).startswith(TS), job["id"])
            real_pairs = {(tuple(c["a"]), tuple(c["b"])) for c in rq["cmp"]}
            self.assertEqual([c["id"] for c in self.q["cmp"] if (tuple(c["a"]), tuple(c["b"])) in real_pairs], [])
            self.assertEqual(len(self.q["cmp"]), 20)

    def test_the_overlap_check_finds_every_kind_of_shared_input(self):
        """each kind of shared input fails the check, one at a time (a check that never fails proves nothing)"""
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            real = real_kits(tmp / "real")
            rq = json.loads((real / "p208_in.json").read_text())
            rc = json.loads((real / "p208_conf_in.json").read_text())
            self.assertEqual(self.run_overlap(real, real)[0], 1)                  # a real kit is all overlap

            def mutate(name, change):
                folder = tmp / name
                shutil.copytree(self.kit, folder)
                q = json.loads((folder / "p208_in.json").read_text())
                change(q, folder)
                (folder / "p208_in.json").write_text(json.dumps(q))
                code, out = self.run_overlap(folder, real)
                self.assertEqual(code, 1, name)
                self.assertTrue(out.startswith("KIT_OVERLAP_FOUND\n"), out)
                return out

            def same_j(q, folder): q["J"] = rq["J"]
            self.assertRegex(mutate("j", same_j), r"(?m)^job seed J +\d+ +\d+ +1$")
            self.assertRegex(mutate("j2", lambda q, f: q.update(J=rc["J"])), r"(?m)^job seed J +\d+ +\d+ +1$")

            def rs_pair(q, folder): q["rs"][0].update(c=rq["rs"][0]["c"], seed=rq["rs"][0]["seed"])
            self.assertRegex(mutate("rs", rs_pair), r"(?m)^rs \(c, seed\) +\d+ +\d+ +1$")
            self.assertRegex(mutate("rs2", lambda q, f: q["rs"][1].update(c=rc["rs"][0]["c"], seed=rc["rs"][0]["seed"])),
                             r"(?m)^rs \(c, seed\) +\d+ +\d+ +1$")
            self.assertRegex(mutate("seed", lambda q, f: q["rs"][2].update(seed=rq["rs"][0]["seed"])), r"(?m)^seeds +\d+ +\d+ +1$")
            self.assertRegex(mutate("rsid", lambda q, f: q["rs"][0].update(id=rq["rs"][0]["id"])), r"(?m)^rs ids +\d+ +\d+ +1$")
            self.assertRegex(mutate("jobid", lambda q, f: q["jobs"][0].update(id=rq["jobs"][0]["id"])), r"(?m)^job ids +\d+ +\d+ +1$")
            self.assertRegex(mutate("jobid2", lambda q, f: q["jobs"][0].update(id=rc["jobs"][0]["id"])), r"(?m)^job ids +\d+ +\d+ +1$")
            self.assertRegex(mutate("cmpid", lambda q, f: q["cmp"][0].update(id=rq["cmp"][0]["id"])), r"(?m)^cmp ids +\d+ +\d+ +1$")
            self.assertRegex(mutate("cmp", lambda q, f: q["cmp"][0].update(a=rq["cmp"][2]["a"], b=rq["cmp"][2]["b"])),
                             r"(?m)^cmp pairs +\d+ +\d+ +1$")
            self.assertRegex(mutate("part", lambda q, f: q["cmp"][1].update(a=rq["cmp"][3]["a"])), r"(?m)^partitions +\d+ +\d+ +1$")

            def set_name(q, folder):
                q["sets"]["b12"] = q["sets"].pop(next(iter(q["sets"])))
            self.assertRegex(mutate("set", set_name), r"(?m)^set names +\d+ +\d+ +1$")

            # a trial matrix equal to a real one: the real 12 x 12 matrix of set b12, subject 1, appended to the trial kit as a set of its own
            real_set = rq["sets"]["b12"]
            at = real_set["subjects"][0]["off"] * 8
            real_words = (real / "p208_in.bin").read_bytes()[at:at + 8 * 144]
            self.assertEqual(len(real_words), 8 * 144)
            self.assertNotIn(12, {s["n"] for s in self.q["sets"].values()})
            folder = tmp / "matrix"
            shutil.copytree(self.kit, folder)
            q = json.loads((folder / "p208_in.json").read_text())
            off = (folder / "p208_in.bin").stat().st_size // 8
            with open(folder / "p208_in.bin", "ab") as f:
                f.write(real_words)
            q["sets"][TS + "probe"] = {"n": 12, "subjects": [{"name": "s001", "off": off, "nwin": 0}]}
            (folder / "p208_in.json").write_text(json.dumps(q))
            code, out = self.run_overlap(folder, real)
            self.assertEqual(code, 1)
            self.assertRegex(out, r"(?m)^matrices +\d+ +\d+ +1$")
            self.assertIn("shared matrices: n=12", out)

    def test_the_overlap_check_needs_kits_and_never_passes_on_an_empty_folder(self):
        with scratch_dir() as tmp:
            run = run_py(TRIAL_CHECK, "overlap", tmp, self.kit)
            self.assertEqual(run.returncode, 1)
            self.assertIn("TRIAL_OVERLAP_FAIL", run.stdout)
        self.assertEqual(run_py(TRIAL_CHECK, "overlap").returncode, 2)

    def test_same_schema_as_the_real_kit(self):
        with scratch_dir() as tmp:
            real = real_kits(pathlib.Path(tmp) / "real")
            rq = json.loads((real / "p208_in.json").read_text())
            rc = json.loads((real / "p208_conf_in.json").read_text())
        self.assertEqual(sorted(self.q), sorted(rq))
        self.assertEqual(sorted(self.conf), sorted(rc))
        real_keys = set().union(*[set(j) for j in rq["jobs"] + rc["jobs"]])
        for job in self.q["jobs"] + self.conf["jobs"]:
            self.assertLessEqual(set(job), real_keys, job["id"])
            self.assertTrue({"id", "part", "arm", "kind", "algo", "gamma", "thr", "thrType", "wAdj", "mask", "doRandom", "nRandom",
                             "randFn", "labels", "omit", "field", "selField", "np", "signed", "hz", "set", "nsub"} <= set(job), job["id"])
        self.assertEqual(sorted(self.q["cmp"][0]), sorted(rq["cmp"][0]))
        self.assertEqual(sorted(self.q["rs"][0]), sorted(rq["rs"][0]))
        self.assertEqual(sorted(self.conf["rs"][0]), sorted(rc["rs"][0]))
        self.assertEqual(self.conf["cmp"], [])
        self.assertEqual(sorted(next(iter(self.q["sets"].values()))), sorted(next(iter(rq["sets"].values()))))
        self.assertEqual({j["kind"] for j in self.q["jobs"]}, {j["kind"] for j in rq["jobs"]})
        self.assertEqual({j["arm"] for j in self.q["jobs"]}, {j["arm"] for j in rq["jobs"]})
        self.assertEqual({j["algo"] for j in self.q["jobs"]}, {0, 1})
        for name, kit in (("p208_in", self.q), ("p208_conf_in", self.conf)):
            words = (self.kit / f"{name}.bin").stat().st_size // 8
            self.assertEqual((self.kit / f"{name}.bin").stat().st_size % 8, 0)
            for s in kit["sets"].values():                      # every matrix lies inside the word file
                for sub in s["subjects"]:
                    self.assertLessEqual(sub["off"] + max(sub["nwin"], 1) * s["n"] ** 2, words)
            self.assertEqual(len({j["id"] for j in kit["jobs"]}), len(kit["jobs"]))

    def test_it_is_tiny(self):
        """n at most 24, except the two n = 70 jobs that reach the blob files"""
        self.assertLessEqual(max(s["n"] for k, s in self.q["sets"].items() if k != TS + "b70"), 24)
        self.assertEqual(self.q["sets"][TS + "b70"]["n"], 70)
        self.assertLessEqual(max(s["n"] for s in self.conf["sets"].values()), 24)
        self.assertLessEqual((self.kit / "p208_in.bin").stat().st_size, 300000)
        self.assertLessEqual((self.kit / "p208_conf_in.bin").stat().st_size, 20000)
        for j in self.q["jobs"] + self.conf["jobs"]:
            self.assertLessEqual(j["nsub"], 12, j["id"])
            if j["np"]:
                scale = re.fullmatch(T + r"np-[LN]-n(100|1000)", j["id"])               # the four scale jobs (gap A)
                self.assertLessEqual(j["np"]["nperm"], int(scale[1]) if scale else 20, j["id"])
        self.assertEqual(len(self.q["jobs"]), 146)
        self.assertEqual(len(self.conf["jobs"]), 2)
        self.assertEqual([j["set"] for j in self.q["jobs"] if j["set"] == TS + "b70"], [TS + "b70"] * 2)

    def test_every_part_of_the_registered_run_and_its_job_shapes(self):
        driver = (REPO / "drivers" / "ref_p208.m").read_text()
        listed = re.search(r"case \{([^}]*)\}\n\s+do_jobs", driver)[1]
        parts = set(re.findall(r"'(\w+)'", listed)) | {"env", "rs", "cmp"}
        self.assertIn("case 'conf', do_rs(ctx); do_jobs(ctx, 'conf');", driver)
        parts.add("conf")
        self.assertEqual(len(parts), 21)
        self.assertEqual(set(self.expect["parts"]), parts)
        self.assertEqual({j["part"] for j in self.q["jobs"]} | {"env", "rs", "cmp", "conf"}, parts)
        self.assertEqual({j["part"] for j in self.conf["jobs"]}, {"conf"})
        # the parts the real workflow names are the parts of the trial's groups
        real_parts = re.findall(r"part (\w+) \(", (WORKFLOWS / "ref-p208.yml").read_text())
        self.assertEqual(sorted(real_parts), sorted(p for g in self.expect["groups"].values() for p in g))
        self.assertEqual(self.expect["groups"]["a"][-1], "conf")
        # the shapes the real kits have in each part: kind, arm, algorithm, thresholds, mask, random networks, sheet, np boxes
        shapes = lambda jobs: {(j["part"], j["kind"], j["arm"], j["algo"], j["thrType"], len(j["thr"]) > 1, bool(j["mask"]), j["doRandom"],
                               bool(j["labels"]), bool(j["omit"]), j["selField"] != j["field"], j["signed"], j["hz"],
                               (j["np"] or {}).get("core"), (j["np"] or {}).get("negz"), (j["np"] or {}).get("doZh"),
                               (j["np"] or {}).get("doMInVIn"), j["wAdj"]) for j in jobs}
        with scratch_dir() as tmp:
            real = real_kits(pathlib.Path(tmp) / "real")
            rq = json.loads((real / "p208_in.json").read_text())
            rc = json.loads((real / "p208_conf_in.json").read_text())
        self.assertEqual(shapes(rq["jobs"] + rc["jobs"]) - shapes(self.q["jobs"] + self.conf["jobs"]), set())
        # the two conf jobs: GraphVar's random-network box with nRandom 4 (Louvain) and 6 (Newman), as the real conf kit's
        self.assertEqual([(j["algo"], j["doRandom"], j["nRandom"], j["arm"]) for j in self.conf["jobs"]],
                         [(j["algo"], j["doRandom"], j["nRandom"], j["arm"]) for j in rc["jobs"]])

    def test_the_edge_cases_that_broke_real_runs_are_in(self):
        jobs = {j["id"]: j for j in self.q["jobs"]}
        # a Newman job whose partition has a singleton community (BCT hands eig a 1-by-1 matrix): isolated nodes, a pendant node, two nodes
        for jid, name in (("iso-N", "iso9"), ("pend-N", "pend9"), ("sh-N-n2-s2", "b2")):
            self.assertEqual((jobs[T + jid]["algo"], jobs[T + jid]["set"]), (0, TS + name))
        iso = self.q["sets"][TS + "iso9"]
        raw = (self.kit / "p208_in.bin").read_bytes()
        n = iso["n"]
        first = raw[iso["subjects"][0]["off"] * 8:(iso["subjects"][0]["off"] + n * n) * 8]
        import struct
        M = struct.unpack(">%dd" % (n * n), first)
        self.assertEqual([any(M[j * n + i] != 0 for j in range(n)) for i in range(n)][-2:], [False, False])
        pend = self.q["sets"][TS + "pend9"]
        P = struct.unpack(">%dd" % (n * n), raw[pend["subjects"][0]["off"] * 8:(pend["subjects"][0]["off"] + n * n) * 8])
        self.assertEqual(sum(1 for j in range(n) if P[j * n + n - 1] != 0), 1)
        # GC2 jobs with a sheet (two groups), the permutation test, GC3 with its second job, the hz probe of every kind
        gc2 = [j for j in jobs.values() if j["kind"] == "gc2" and j["labels"] and j["np"]]
        self.assertGreaterEqual(len(gc2), 20)
        self.assertTrue(all(len(set(map(str, j["labels"]))) >= 1 for j in gc2))
        self.assertTrue(any(len(set(map(str, j["labels"]))) == 2 for j in gc2))
        gc3 = [j for j in jobs.values() if j["kind"] == "gc3" and not j["hz"]]
        self.assertGreaterEqual(len(gc3), 5)
        for j in gc3:
            self.assertIn(j["id"] + "-B", self.expect["parts"][j["part"]])
            self.assertIn(j["id"] + "-np", self.expect["parts"][j["part"]])
        hz = {j["kind"] for j in jobs.values() if j["hz"] == 1}
        self.assertEqual(hz, {"gc1", "gc2", "gc3"})
        for jid in ("hz-gc1-L", "hz-gc2-L", "hz-gc3-L", "hz-gc2-N"):
            self.assertIn(T + jid + "-hz", self.expect["parts"]["hz"])
        self.assertTrue(any(j["np"] and j["np"]["negz"] == 1 for j in jobs.values()))

    def test_the_kit_reaches_the_paths_of_harness_fix_3(self):
        """PR 44 (ImportSettings.mat for a sheet workspace, hz zeros(n, 4) in the permutation test, the Plot_HZ folder on the path in the probe,
        idx outputs on the -B record): each runs only for a job shape the kit must contain, and each such job's records are expected."""
        jobs = self.q["jobs"]
        sheet = [j for j in jobs if j["kind"] == "gc2" and j["labels"]]
        self.assertGreaterEqual(len(sheet), 20)                                   # withSheet: ImportSettings.mat
        tests = [j for j in jobs if j["np"] and j["kind"] in ("gc2", "gc3") and not j["hz"] and j["np"]["core"] == "G"]
        self.assertTrue(any(j["kind"] == "gc2" for j in tests) and any(j["kind"] == "gc3" for j in tests))   # the hz matrix of the test
        probes = [j for j in jobs if j["hz"] == 1]
        self.assertEqual(sorted(j["kind"] for j in probes), ["gc1", "gc2", "gc2", "gc3"])                   # hz_call and its path
        for j in probes + [j for j in jobs if j["kind"] == "gc3"]:
            self.assertIn(j["id"] + ("-hz" if j["hz"] else "-np"), self.expect["parts"][j["part"]])
            if j["kind"] == "gc3":
                self.assertIn(j["id"] + "-B", self.expect["parts"][j["part"]])                          # the -B record

    def test_part_conf_is_what_the_driver_runs_for_it(self):
        """the driver's conf branch reads the conf kit, runs do_rs on its rs cases and do_jobs(ctx, 'conf') on its jobs; the expectation holds
        exactly those records, and the trial kit's conf files are the file pair the driver reads"""
        driver = (REPO / "drivers" / "ref_p208.m").read_text()
        self.assertIn("if strcmp(part, 'conf'), inName = 'p208_conf_in'; end", driver)
        self.assertIn("fullfile(inDir, [inName '.json'])", driver)
        self.assertIn("fullfile(inDir, [inName '.bin'])", driver)
        want = self.expect["parts"]["conf"]
        self.assertEqual(len(want), len(self.conf["rs"]) + 2 * len(self.conf["jobs"]))
        for c in self.conf["rs"]:
            self.assertEqual(want[c["id"]]["kind"], "rs")
        for j in self.conf["jobs"]:
            self.assertEqual((want[j["id"]]["kind"], want[j["id"] + "-begin"]["kind"]), ("job", "begin"))
        self.assertEqual(sorted(want), sorted([c["id"] for c in self.conf["rs"]] + [j["id"] + s for j in self.conf["jobs"] for s in ("", "-begin")]))
        self.assertEqual(len({c["id"] for c in self.conf["rs"]}), len(self.conf["rs"]))
        # no rs or cmp case of the main kit is expected in part conf, and no conf case in part rs
        self.assertEqual(set(self.expect["parts"]["rs"]), {c["id"] for c in self.q["rs"]})

    def test_the_scale_jobs_have_the_shape_of_the_real_np_n100_and_n1000_jobs(self):
        """gap A: nperm 100 (L and N) in part np and nperm 1000 (L and N) in part np1k, equal groups, set sizes like the other np jobs"""
        with scratch_dir() as tmp:
            real = real_kits(pathlib.Path(tmp) / "real")
            rq = json.loads((real / "p208_in.json").read_text())
        real_jobs = {j["id"]: j for j in rq["jobs"]}
        trial_jobs = {j["id"]: j for j in self.q["jobs"]}
        scale = [(an, npm, part) for npm, part in ((100, "np"), (1000, "np1k")) for an in "LN"]
        self.assertEqual(self.expect["scale"], [T + f"np-{an}-n{npm}" for an, npm, _ in sorted(scale, key=lambda x: (x[1], x[0]))])
        for an, npm, part in scale:
            mine, theirs = trial_jobs[T + f"np-{an}-n{npm}"], real_jobs[f"np-{an}-n{npm}"]
            self.assertEqual((mine["part"], theirs["part"]), (part, part))
            self.assertEqual(mine["np"], theirs["np"])                          # nperm, doZh 1, doMInVIn 1, core G, negz 0
            self.assertEqual(mine["np"]["nperm"], npm)
            strip = lambda j: {k: v for k, v in j.items() if k not in ("id", "set", "nsub", "labels")}
            self.assertEqual(strip(mine), strip(theirs))                         # the same shape in every other field
            self.assertEqual(sorted(set(mine["labels"])), ["A", "B"])
            self.assertEqual(mine["labels"].count("A"), mine["labels"].count("B"))     # equal groups
            self.assertEqual((mine["set"], mine["nsub"], len(mine["labels"])), (TS + "grp9", 8, 8))
            self.assertEqual(self.q["sets"][mine["set"]]["n"], 9)                # a set size of the other np jobs
            want = self.expect["parts"][part]
            for suffix in ("", "-begin", "-np1", "-np1-begin"):
                self.assertIn(T + f"np-{an}-n{npm}" + suffix, want)
            self.assertIsNone(want[T + f"np-{an}-n{npm}-np1"]["error"])
            self.assertNotIn("blobs", want[T + f"np-{an}-n{npm}-np1"])
        for part in ("np", "np1k"):                                              # no scale job in the other part
            self.assertEqual(sorted(j["np"]["nperm"] for j in self.q["jobs"] if j["part"] == part and j["np"] and j["np"]["nperm"] >= 100),
                             [100, 100] if part == "np" else [1000, 1000])

    def test_the_trial_cases_that_must_write_blob_files(self):
        """an rs case of more than 4,096 words writes blob files (the driver's limit), in the main kit and in the conf kit; so do the job
        records and the permutation-test record of a set of more than 64 nodes (T2: tr-sh-L-n70-s2, tr-g2-n70-L, tr-g2-n70-L-np1)"""
        for kit, part in ((self.q, "rs"), (self.conf, "conf")):
            big = [c for c in kit["rs"] if c["c"] > 4096]
            self.assertEqual(len(big), 1)
            self.assertEqual([c for c, s in self.expect["parts"][part].items() if s.get("blobs") and s["kind"] == "rs"], [big[0]["id"]])
        flagged = {case: spec["kind"] for want in self.expect["parts"].values() for case, spec in want.items() if spec.get("blobs")}
        self.assertEqual({c: k for c, k in flagged.items() if k != "rs"},
                         {T + "sh-L-n70-s2": "job", T + "g2-n70-L": "job", T + "g2-n70-L-np1": "np"})
        for case, kind in flagged.items():
            self.assertIn(kind, ("rs", "job", "np"), case)
        # exactly the job and np records of a set with n * n > 4,096 (and no error), nothing else
        big_sets = {name for name, s in self.q["sets"].items() if s["n"] ** 2 > 4096}
        self.assertEqual(big_sets, {TS + "b70"})
        jobs = {j["id"]: j for j in self.q["jobs"] + self.conf["jobs"]}
        for part, want in self.expect["parts"].items():
            for case, spec in want.items():
                if spec["kind"] in ("job", "np") and spec["error"] is None:
                    base = case.rsplit("-np", 1)[0] if spec["kind"] == "np" else case
                    if base not in jobs:                                         # the -B job of a GC3 pair: second set of 9 nodes
                        self.assertEqual((base.endswith("-B"), spec.get("blobs")), (True, None), case)
                        continue
                    self.assertEqual(bool(spec.get("blobs")), jobs[base]["set"] in big_sets, case)
        driver = (REPO / "drivers" / "ref_p208.m").read_text()
        self.assertIn("if numel(v) > 4096", driver)
        self.assertIn("name = sprintf('%s__%s.bin', regexprep(caseId, '[^A-Za-z0-9_-]', '_'), regexprep(fld, '[^A-Za-z0-9_-]', '_'));", driver)

    def test_every_blob_the_driver_writes_for_a_record_is_named_from_that_records_case_id(self):
        """trial_check's blob rule (a blob name starts with the sanitised case id and __) is the driver's: every collect_dir call passes
        a tag that starts with the record's own case id"""
        driver = (REPO / "drivers" / "ref_p208.m").read_text()
        calls = re.findall(r"collect_dir\(ctx, [^\n]*, (\[[^\]\n]*\])\);\n", driver)
        self.assertEqual(len(calls), len(re.findall(r"(?m)^\s*\S+ = collect_dir\(", driver)))     # none is left out of the pattern
        self.assertGreaterEqual(len(calls), 11)
        for tag in calls:
            self.assertRegex(tag, r"^\[(rec|recn)\.case '__(gv|gc|gvA|gvB|gcB)'\]$")
        self.assertNotIn("'gv')", driver.split("function f = collect_dir")[0])         # no tag without the case id (defect 6)

    def test_trial_expect_is_what_the_driver_writes(self):
        driver = (REPO / "drivers" / "ref_p208.m").read_text()
        for literal in ("newrec('p208-env', 'env')", "newrec('p208-env-logged', 'env')", "newrec([jb.id '-begin'], 'begin')",
                        "newrec(jb.id, 'job')", "newrec(sprintf('%s-np%d', jb.id, it), 'np')", "newrec([rec.case '-begin'], 'begin')",
                        "jb2.id = [jb.id '-B']", "newrec(jb2.id, 'job')", "newrec([jb.id '-np'], 'np')", "newrec([recn.case '-begin'], 'begin')",
                        "newrec([jb.id '-hz'], 'hz')", "newrec(cs.id, 'rs')", "newrec(cs.id, 'cmp')"):
            self.assertIn(literal, driver)
        cases = [c for part in self.expect["parts"].values() for c in part]
        self.assertEqual(len(cases), len(set(cases)), "a case id is expected in two parts")
        ids = {j["id"] for j in self.q["jobs"]}
        for part, want in self.expect["parts"].items():
            for case, spec in want.items():
                self.assertIn(spec["kind"], ("begin", "job", "np", "hz", "env", "rs", "cmp"), case)
                self.assertEqual(sorted(spec), sorted({"kind", "error", "outputs"} | ({"optional_if_error_of", "blobs", "n", "nested"} & set(spec))), case)
                self.assertEqual("n" in spec, spec["kind"] == "job", case)                   # T4: every job record says how many nodes
                if spec["error"] is not None:                                   # T1: the exact outcome, never a bare permission
                    self.assertEqual(sorted(spec["error"]), ["identifier", "top"], case)
                    self.assertTrue(all(isinstance(v, str) for v in spec["error"].values()), case)
                    self.assertRegex(spec["error"]["top"], r"^[A-Za-z_][A-Za-z0-9_]*:\d+$", case)
                if spec.get("optional_if_error_of"):
                    self.assertIn(spec["optional_if_error_of"], want, case)
                    self.assertIsNotNone(want[spec["optional_if_error_of"]]["error"], case)
        for j in self.q["jobs"] + self.conf["jobs"]:
            want = self.expect["parts"][j["part"]]
            self.assertEqual(want[j["id"]]["kind"], "job")
            self.assertEqual(want[j["id"] + "-begin"]["kind"], "begin")
        # a case with an expected error is an error path the real kit exercises on purpose (spec P2-08 sections 0.3, 11.1) or a GraphVar
        # fact trial run 2 found: 28 records, each with its identifier and top frame
        allowed = {c for part in self.expect["parts"].values() for c, s in part.items() if s["error"] is not None}
        self.assertTrue(allowed <= ids | {c for c in cases if c.endswith(("-np1", "-np"))} | {T + "empty-b"}, sorted(allowed))
        self.assertEqual(len(allowed), 28)
        for c in allowed:
            self.assertFalse(c.startswith((T + "hz-", T + "z-", T + "big", T + "npE-", T + "g2-eq", T + "cf-")), c)
        self.assertEqual(len(self.expect["parts"]["g3"]), 25)
        self.assertEqual(len(self.expect["parts"]["hz"]), 17)
        self.assertTrue(all(c.startswith(T) for c in cases if c not in ("p208-env", "p208-env-logged")))


def blob_name(case, field):
    """drivers/ref_p208.m enc_plain: <case>__<variable>.bin, a character outside A-Za-z0-9_- as _"""
    return re.sub(r"[^A-Za-z0-9_-]", "_", case) + "__" + re.sub(r"[^A-Za-z0-9_-]", "_", field) + ".bin"


def named_blobs(node, found=None):
    found = [] if found is None else found
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "blob" and isinstance(value, str):
                found.append(value)
            else:
                named_blobs(value, found)
    elif isinstance(node, list):
        for value in node:
            named_blobs(value, found)
    return found


def blob_sizes(node, found=None):
    """{blob file: size} of every {"size": ..., "blob": ...} node of a record"""
    found = {} if found is None else found
    if isinstance(node, dict):
        if isinstance(node.get("blob"), str):
            found[node["blob"]] = node["size"]
        else:
            for value in node.values():
                blob_sizes(value, found)
    elif isinstance(node, list):
        for value in node:
            blob_sizes(value, found)
    return found


ONE = {"size": [1, 1], "hex": ["3ff0000000000000"]}


def good_records(expect, group):
    """{part: [record lines]} of a trial that did everything right: every case carries exactly its expected error (and the cases that
    follow a stopped job or threshold are absent), no case carries another; a job of 2 or more nodes shows its wrappers engaged; a case
    that must write blobs names them (an rs case: two arrays of 4,100 words; a job or np record: a 70 x 70 matrix in a stored file)"""
    out = {}
    for part in expect["groups"][group]:
        lines = []
        for case, spec in expect["parts"][part].items():
            dep = spec.get("optional_if_error_of")
            if dep and expect["parts"][part][dep]["error"] is not None:
                continue
            r = {"case": case, "part": spec["kind"], "outputs": {}, "notes": {}}
            if spec["kind"] == "job" or spec["outputs"]:
                r["outputs"] = {"res": dict(ONE)}
            if spec["kind"] == "job" and spec["n"] >= 2:
                r["notes"]["counts"] = [3, 7]
            if spec.get("blobs") and spec["kind"] == "rs":              # arrays of more than 4,096 words, as the driver writes them
                r["outputs"]["rs_perm"] = {"size": [1, 4100], "blob": blob_name(case, "rs_perm")}
                r["outputs"]["rs_scalar_perm"] = {"size": [1, 4100], "blob": blob_name(case, "rs_scalar_perm")}
            elif spec.get("blobs"):
                r["notes"]["files_graphvars"] = [{"name": "Network.mat", "v_Mat": {"class": "double", "size": [70, 70], "words": {
                    "size": [70, 70], "blob": blob_name(case + "__gv", "Network.mat__Mat")}}}]
            for a in spec.get("nested", []):                          # the known saved-file errors (ruling 7), each in its own list
                r["notes"].setdefault(a["field"], []).append({"name": a["name"], "bytes_nonzero": 1, "error": {
                    "identifier": a["identifier"], "message": "Unable to read file", "top": "collect_dir:217"}})
            if spec["error"] is not None:
                r["error"] = dict(spec["error"], message="what MATLAB said")
            lines.append(r)
        out[part] = lines
    return out


def write_records(folder, records, blobs=None, lengths=None):
    """the part files, and a blobs/ folder with the files the records name, each 8 bytes x prod(size) long (or exactly `blobs`, when given;
    lengths: {file: bytes} to write instead)"""
    folder.mkdir(parents=True, exist_ok=True)
    for part, lines in records.items():
        (folder / f"p208_{part}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in lines))
    sizes = {}
    for lines in records.values():
        for r in lines:
            blob_sizes(r, sizes)
    names = blobs if blobs is not None else sorted(sizes)
    if names:
        (folder / "blobs").mkdir()
        for name in names:
            try:
                n = max(0, int(8 * math.prod(sizes.get(name, [1]))))
            except TypeError:                                          # a size that is no list of numbers (a mutation of a test)
                n = 8
            (folder / "blobs" / name).write_bytes(b"\0" * (lengths or {}).get(name, n))


class TrialCheckTest(TrialKitTestBase):
    """tools/trial_check.py RESULTS TRIAL_EXPECT [--group G]"""

    def check(self, records, group="b", expect=None, extra=(), blobs=None, lengths=None, timing=None):
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            write_records(tmp / "res", records, blobs, lengths)
            for part, lines in (timing or {}).items():
                (tmp / "res" / f"timing_{part}.jsonl").write_text("".join(json.dumps(t) + "\n" for t in lines))
            path = self.kit / "TRIAL_EXPECT.json"
            if expect is not None:
                path = tmp / "expect.json"
                path.write_text(json.dumps(expect))
            run = run_py(TRIAL_CHECK, tmp / "res", path, *(["--group", group] if group else []), *extra)
            return run.returncode, run.stdout, run.stderr

    def expected_errors(self, group):
        return {c: s["error"] for p in self.expect["groups"][group] for c, s in self.expect["parts"][p].items() if s["error"] is not None}

    def find(self, rec, case):
        return [r for lines in rec.values() for r in lines if r["case"] == case][0]

    def test_a_complete_trial_passes_in_every_group(self):
        for group in "abcd":
            code, out, err = self.check(good_records(self.expect, group), group)
            self.assertEqual(code, 0, out)
            self.assertTrue(out.startswith(f"TRIAL_CHECK_PASS group={group}\n"), out)
            for part in self.expect["groups"][group]:
                self.assertRegex(out, rf"(?m)^{part} +\d+ +\d+ +\d+ +0$")

    def test_every_expected_error_is_in_the_trial_that_does_everything_right(self):
        seen = set()
        for group in "abcd":
            rec = good_records(self.expect, group)
            for case, error in self.expected_errors(group).items():
                got = self.find(rec, case)["error"]
                self.assertEqual((got["identifier"], got["top"]), (error["identifier"], error["top"]), case)
                seen.add(case)
            self.assertEqual(self.check(rec, group)[0], 0)
        self.assertEqual(len(seen), 28)
        # the four errors trial run 2 found, by identifier and top frame
        for case, ident, top in ((T + "g2-num-L-np1", "MATLAB:load:couldNotReadFile", "run_np2:584"),
                                 (T + "g2-num-N-np1", "MATLAB:load:couldNotReadFile", "run_np2:584"),
                                 (T + "np-L-n1-np1", "MATLAB:subsassigndimmismatch", "GroupCommunity_nonpar_Q:102"),
                                 (T + "np-N-n1-np1", "MATLAB:subsassigndimmismatch", "GroupCommunity_nonpar_Q:103")):
            self.assertIn((case, ident, top), {(c, e["identifier"], e["top"]) for c, e in self.expected_errors("b").items()})

    def test_T1_an_expected_error_must_happen_with_its_identifier_and_its_top_frame(self):
        """the exact outcome of a record: a mutation of each part of it fails"""
        case = T + "g2-num-L-np1"
        want = self.expect["parts"]["g2"][case]["error"]
        rec = good_records(self.expect, "b")
        self.assertEqual(self.check(rec)[0], 0)
        r = self.find(rec, case)
        r["error"]["message"] = "a different message of the same error"
        self.assertEqual(self.check(rec)[0], 0, "the message is not compared")
        for change, text in ((lambda e: e.update(identifier="MATLAB:load:somethingElse"), "'MATLAB:load:somethingElse' at run_np2:584"),
                             (lambda e: e.update(top="run_np2:585"), "at run_np2:585, expected 'MATLAB:load:couldNotReadFile' at run_np2:584"),
                             (lambda e: e.pop("top"), "at ?, expected"),
                             (lambda e: e.pop("identifier"), "error '' at run_np2:584"),
                             (lambda e: e.clear(), "none recorded")):
            rec = good_records(self.expect, "b")
            change(self.find(rec, case)["error"])
            code, out, _ = self.check(rec)
            self.assertEqual(code, 1, text)
            self.assertIn(f"g2: {case}: ", out)
            self.assertIn(text, out)
        rec = good_records(self.expect, "b")                                 # no error at all where one is expected
        del self.find(rec, case)["error"]
        code, out, _ = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn(f"g2: {case}: expected error '{want['identifier']}' at {want['top']}, none recorded", out)
        rec = good_records(self.expect, "b")                                 # an error that is not an object
        self.find(rec, case)["error"] = "boom"
        self.assertIn("error 'boom' at ?, expected", self.check(rec)[1])

    def test_T1_a_case_that_did_not_error_in_trial_2_must_not_error(self):
        """the two ERROR_OK cases of the old kit that ran clean in trial run 2 now allow nothing"""
        rec = good_records(self.expect, "a")
        self.assertIsNone(self.expect["parts"]["g1i"][T + "edl-N"]["error"])
        self.find(rec, T + "edl-N")["error"] = {"identifier": "MATLAB:unassignedOutputs", "top": "p208_call:61", "message": "x"}
        self.assertIn(f"g1i: {T}edl-N: error MATLAB:unassignedOutputs: x", self.check(rec, "a")[1])
        rec = good_records(self.expect, "b")
        self.assertIsNone(self.expect["parts"]["np"][T + "np-L-bad2p5-np1"]["error"])
        self.find(rec, T + "np-L-bad2p5-np1")["error"] = {"identifier": "MATLAB:save:varNotFound", "message": "y"}
        self.assertIn(f"np: {T}np-L-bad2p5-np1: error MATLAB:save:varNotFound: y", self.check(rec)[1])

    def test_T1_an_error_in_the_wrong_case_still_fails_and_the_right_one_must_still_happen(self):
        rec = good_records(self.expect, "b")
        other = self.find(rec, T + "g2-eq-L")
        other["error"] = {"identifier": "MATLAB:load:couldNotReadFile", "top": "run_np2:584", "message": "z"}
        code, out, _ = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn(f"g2: {T}g2-eq-L: error MATLAB:load:couldNotReadFile: z", out)

    def test_a_missing_case_fails(self):
        rec = good_records(self.expect, "b")
        gone = rec["g3"].pop(3)
        code, out, _ = self.check(rec)
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("TRIAL_CHECK_FAIL group=b\n"))
        self.assertIn(f"g3: {gone['case']}: no record", out)

    def test_a_missing_part_file_fails(self):
        rec = good_records(self.expect, "b")
        del rec["hz"]
        code, out, _ = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn("hz: p208_hz.jsonl is missing", out)

    def test_an_unexpected_case_fails(self):
        rec = good_records(self.expect, "b")
        rec["np"].append({"case": "np-L-n999", "part": "job", "outputs": {"res": {}}})
        code, out, _ = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn("np: np-L-n999: not expected in this part", out)
        rec = good_records(self.expect, "b")
        rec["np"].append(rec["g3"][0])                       # a case of another part
        self.assertIn(f"np: {T}g3-L-AB-begin: not expected in this part", self.check(rec)[1])

    def test_an_error_fails_unless_the_case_allows_it(self):
        rec = good_records(self.expect, "b")
        rec["g2"][4]["error"] = {"identifier": "MATLAB:undefinedVarOrClass", "message": "Undefined function"}
        code, out, _ = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn(f"g2: {rec['g2'][4]['case']}: error MATLAB:undefinedVarOrClass: Undefined function", out)
        for part in ("hz", "z", "g3"):                        # a Plot_HZ probe or a GC3 test that stops is a harness defect
            rec = good_records(self.expect, "b")
            first = [r for r in rec[part] if r["part"] != "begin"][0]
            first["error"] = {"identifier": "x", "message": "y"}
            self.assertEqual(self.check(rec)[0], 1, part)
        rec = good_records(self.expect, "b")                  # the same record with its expected error is fine (T1 pins identifier and top)
        self.assertEqual(self.find(rec, T + "g2-absent-L")["error"]["identifier"], "MATLAB:badsubscript")
        self.assertEqual(self.check(rec)[0], 0)

    def test_an_error_that_is_not_an_object_still_counts(self):
        rec = good_records(self.expect, "c")
        rec["big1"][1]["error"] = "boom"
        code, out, _ = self.check(rec, "c")
        self.assertEqual(code, 1)
        self.assertIn(f"big1: {T}big1-L: error boom", out)

    def test_empty_outputs_fail_for_a_job_even_with_an_allowed_error(self):
        rec = good_records(self.expect, "d")
        rec["big2"][1]["outputs"] = {}
        code, out, _ = self.check(rec, "d")
        self.assertEqual(code, 1)
        self.assertIn(f"big2: {T}big2-N: `outputs` is empty", out)
        rec = good_records(self.expect, "a")
        job = [r for r in rec["g1"] if r["case"] == T + "sh-L-n0-s1"][0]
        self.assertIn("error", job)
        job["outputs"] = {}
        self.assertIn(f"g1: {T}sh-L-n0-s1: `outputs` is empty", self.check(rec, "a")[1])
        rec = good_records(self.expect, "a")
        [r for r in rec["g1"] if r["case"] == T + "sh-L-n5-s1"][0].pop("outputs")
        self.assertIn(f"g1: {T}sh-L-n5-s1: `outputs` is empty", self.check(rec, "a")[1])

    def test_empty_outputs_fail_for_an_rs_record_but_not_for_a_begin_or_a_gc2_np_record(self):
        rec = good_records(self.expect, "a")
        rec["rs"][0]["outputs"] = {}
        self.assertIn(f"rs: {T}rs-c1-s1: `outputs` is empty", self.check(rec, "a")[1])
        rec = good_records(self.expect, "b")
        np = [r for r in rec["np"] if r["part"] == "np"]
        self.assertTrue(all(r["outputs"] == {} for r in np if not r["case"].startswith(T + "npE-")))
        self.assertEqual(self.check(rec)[0], 0)
        engine = [r for r in np if r["case"].startswith(T + "npE-")][0]
        engine["outputs"] = {}
        self.assertIn(f"np: {engine['case']}: `outputs` is empty", self.check(rec)[1])

    def test_a_cmp_record_with_an_allowed_error_may_have_no_outputs(self):
        rec = good_records(self.expect, "a")
        empty = [r for r in rec["cmp"] if r["case"] == T + "empty-b"][0]
        self.assertEqual(empty["error"]["identifier"], "MATLAB:UndefinedFunction")
        self.assertEqual(empty["outputs"], {"res": {"size": [1, 1], "hex": ["3ff0000000000000"]}})
        empty["outputs"] = {}
        self.assertEqual(self.check(rec, "a")[0], 0)

    def test_a_wrong_record_part_fails(self):
        rec = good_records(self.expect, "b")
        [r for r in rec["hz"] if r["case"] == T + "hz-gc1-L-hz"][0]["part"] = "job"
        code, out, _ = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn(f"hz: {T}hz-gc1-L-hz: record part is 'job', expected 'hz'", out)

    def test_a_case_written_twice_or_a_line_that_is_not_json_fails(self):
        rec = good_records(self.expect, "c")
        rec["big1"].append(dict(rec["big1"][1]))
        self.assertIn(f"big1: {T}big1-L: two records", self.check(rec, "c")[1])
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            write_records(tmp / "res", good_records(self.expect, "d"))
            with open(tmp / "res" / "p208_big2.jsonl", "a") as f:
                f.write("{not json\n[1]\n")
            run = run_py(TRIAL_CHECK, tmp / "res", self.kit / "TRIAL_EXPECT.json", "--group", "d")
            self.assertEqual(run.returncode, 1)
            self.assertIn("p208_big2.jsonl line 3: not JSON", run.stdout)
            self.assertIn("p208_big2.jsonl line 4: not a record with a string `case`", run.stdout)

    def test_a_missing_scale_record_fails(self):
        for group, part, case in (("b", "np", T + "np-N-n100-np1"), ("c", "np1k", T + "np-L-n1000"), ("c", "np1k", T + "np-N-n1000-np1-begin")):
            rec = good_records(self.expect, group)
            rec[part] = [r for r in rec[part] if r["case"] != case]
            code, out, _ = self.check(rec, group)
            self.assertEqual(code, 1, case)
            self.assertIn(f"{part}: {case}: no record", out)

    def test_a_case_after_a_stopped_threshold_is_optional_only_then(self):
        rec = good_records(self.expect, "b")
        names = [r["case"] for r in rec["g2"]]
        self.assertIn(T + "g2-thr2-L-np1", names)
        self.assertNotIn(T + "g2-thr2-L-np2", names)
        self.assertEqual(self.check(rec)[0], 0)
        rec = good_records(self.expect, "b")
        del self.find(rec, T + "g2-thr2-L-np1")["error"]               # the first threshold did NOT stop: the second one's records are required
        rec["g2"] = [r for r in rec["g2"] if r["case"] not in (T + "g2-thr2-L-np2", T + "g2-thr2-L-np2-begin")]
        code, out, _ = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn(f"g2: {T}g2-thr2-L-np2: no record", out)

    # ---- blob files (the case id in every blob name, defect 6 of the P2-08 harness)
    def big_rs(self, rec):
        return [r for r in rec["rs"] if r["case"] == T + "rs-c4100-s1"][0]

    def test_a_trial_whose_blobs_carry_their_case_ids_passes(self):
        rec = good_records(self.expect, "a")
        self.assertEqual(len(named_blobs(self.big_rs(rec))), 2)
        code, out, _ = self.check(rec, "a")
        self.assertEqual(code, 0, out)
        # a collect_dir blob nested in a record: <case>__<gv|gc|gvA|gvB|gcB>__<file>__<variable>.bin, the case id sanitised
        rec = good_records(self.expect, "a")
        job = [r for r in rec["g1m"] if r["case"] == T + "sh-L-n70-s2"][0]
        self.assertEqual(len(named_blobs(job)), 1)                              # the one the expectation requires
        job["notes"]["files_group_B"] = [{"v_idx": {"words": {"size": [70, 70], "blob": blob_name(job["case"] + "__gcB", "Comm.mat__idx")}}}]
        self.assertEqual(len(named_blobs(job)), 2)
        self.assertEqual(self.check(rec, "a")[0], 0)

    def test_a_blob_that_does_not_start_with_its_cases_id_fails(self):
        for wrong in ("gv__Network.mat__Mat.bin", "rs_perm.bin", T + "rs-c4100-s1_rs_perm.bin", T + "rs-c4101-s1__rs_perm.bin"):
            rec = good_records(self.expect, "a")
            self.big_rs(rec)["outputs"]["rs_perm"]["blob"] = wrong
            code, out, _ = self.check(rec, "a")
            self.assertEqual(code, 1, wrong)
            self.assertIn(f"rs: {T}rs-c4100-s1: blob {wrong} does not start with {T}rs-c4100-s1__", out)

    def test_two_records_naming_one_blob_file_fail(self):
        rec = good_records(self.expect, "a")
        mine = self.big_rs(rec)["outputs"]["rs_perm"]["blob"]
        other = [r for r in rec["rs"] if r["case"] == T + "rs-c1-s1"][0]
        other["outputs"]["rs_perm"] = {"size": [1, 4100], "blob": mine}
        code, out, _ = self.check(rec, "a")
        self.assertEqual(code, 1)
        self.assertIn(f"does not start with {T}rs-c1-s1__", out)             # a shared blob is some record's blob under another case's name
        # the same case id behind two records is the driver defect itself: two records, one name
        rec = good_records(self.expect, "a")
        job = [r for r in rec["g1"] if r["case"] == T + "sh-L-n5-s1"][0]
        job["notes"]["files_graphvars"] = [{"v_a": {"words": {"size": [1, 1], "blob": blob_name(job["case"] + "__gv", "f.mat__a")}}}]
        twin = [r for r in rec["g1"] if r["case"] == T + "sh-L-n5-s2"][0]
        twin["notes"]["files_graphvars"] = [{"v_a": {"words": {"size": [1, 1], "blob": blob_name(job["case"] + "__gv", "f.mat__a")}}}]
        code, out, _ = self.check(rec, "a")
        self.assertEqual(code, 1)
        self.assertIn(f"g1: {T}sh-L-n5-s2: blob {T}sh-L-n5-s1__gv__f_mat__a.bin does not start with {T}sh-L-n5-s2__", out)
        self.assertIn(f"g1: {T}sh-L-n5-s2: blob {T}sh-L-n5-s1__gv__f_mat__a.bin is also named by {T}sh-L-n5-s1", out)

    def test_one_record_naming_a_blob_twice_is_not_a_second_record(self):
        rec = good_records(self.expect, "a")
        big = self.big_rs(rec)
        big["outputs"]["rp_perm"] = dict(big["outputs"]["rs_perm"])          # the same file under two variables of one record
        self.assertEqual(self.check(rec, "a")[0], 0)

    def test_a_blob_file_no_record_names_fails(self):
        rec = good_records(self.expect, "a")
        names = sorted({n for lines in rec.values() for r in lines for n in named_blobs(r)})
        code, out, _ = self.check(rec, "a", blobs=names + [T + "sh-L-n5-s1__gv__Network_mat__Mat.bin"], lengths={T + "sh-L-n5-s1__gv__Network_mat__Mat.bin": 8})
        self.assertEqual(code, 1)
        self.assertIn(f"blobs/{T}sh-L-n5-s1__gv__Network_mat__Mat.bin: no record names this blob file", out)

    def test_a_named_blob_file_that_is_not_in_blobs_fails(self):
        rec = good_records(self.expect, "a")
        names = sorted({n for lines in rec.values() for r in lines for n in named_blobs(r)})
        missing = blob_name(T + "rs-c4100-s1", "rs_scalar_perm")
        self.assertIn(missing, names)
        code, out, _ = self.check(rec, "a", blobs=[n for n in names if n != missing])
        self.assertEqual(code, 1)
        self.assertIn(f"{T}rs-c4100-s1: names blob {missing}, which is not in blobs/", out)
        code, out, _ = self.check(rec, "a", blobs=[])
        self.assertEqual(code, 1)
        self.assertIn("which is not in blobs/", out)

    def test_a_case_that_must_write_blobs_names_at_least_one(self):
        for field in ("rs_perm", "rs_scalar_perm"):
            rec = good_records(self.expect, "a")
            del self.big_rs(rec)["outputs"][field]
            self.assertEqual(self.check(rec, "a")[0], 0, field)               # one blob is enough
        rec = good_records(self.expect, "a")
        self.big_rs(rec)["outputs"] = {"rs_perm": {"size": [1, 4100], "hex": ["3ff0000000000000"]}}
        code, out, _ = self.check(rec, "a")
        self.assertEqual(code, 1)
        self.assertIn(f"rs: {T}rs-c4100-s1: names no blob file, but its arrays have more than 4,096 words", out)

    def test_T2_the_n70_job_records_and_the_np_record_must_name_blobs(self):
        for part, case in (("g1m", T + "sh-L-n70-s2"), ("g1m", T + "g2-n70-L"), ("g1m", T + "g2-n70-L-np1")):
            self.assertTrue(self.expect["parts"][part][case]["blobs"], case)
            rec = good_records(self.expect, "a")
            self.assertEqual(self.check(rec, "a")[0], 0, case)
            self.find(rec, case)["notes"].pop("files_graphvars")                   # a record whose files hold no blob: the defect-6 path unused
            code, out, _ = self.check(rec, "a")
            self.assertEqual(code, 1, case)
            self.assertIn(f"{part}: {case}: names no blob file, but its arrays have more than 4,096 words", out)
        rec = good_records(self.expect, "a")                                       # a smaller job needs none
        self.assertNotIn("blobs", self.expect["parts"]["g1m"][T + "g2-n20-L"])
        self.assertEqual(named_blobs(self.find(rec, T + "g2-n20-L")), [])

    def test_T2_every_blob_file_has_8_bytes_times_prod_of_size(self):
        rec = good_records(self.expect, "a")
        mine = [n for lines in rec.values() for r in lines for n in named_blobs(r) if n.startswith(T + "sh-L-n70-s2__")][0]
        self.assertEqual(self.check(rec, "a")[0], 0)
        for wrong in (8 * 4900 - 1, 8 * 4900 + 1, 4 * 4900, 8, 0):
            code, out, _ = self.check(rec, "a", lengths={mine: wrong})
            self.assertEqual(code, 1, wrong)
            self.assertIn(f"blob {mine}: {wrong} bytes, but 8 x prod([70, 70]) = 39200", out)
        rec = good_records(self.expect, "a")                                       # the rs arrays: 1 x 4100 and 4100 x 1
        rs = [n for n in named_blobs(self.big_rs(rec)) if n.endswith("rs_perm.bin")][0]
        code, out, _ = self.check(rec, "a", lengths={rs: 8 * 4099})
        self.assertEqual(code, 1)
        self.assertIn(f"rs: {T}rs-c4100-s1: blob {rs}: 32792 bytes, but 8 x prod([1, 4100]) = 32800", out)

    def test_T2_the_size_of_a_blob_node_must_be_a_real_size_and_the_variables_own(self):
        rec = good_records(self.expect, "a")
        job = self.find(rec, T + "sh-L-n70-s2")
        node = job["notes"]["files_graphvars"][0]["v_Mat"]
        node["words"]["size"] = [70, 69]                                           # the node's size is not the variable's
        code, out, _ = self.check(rec, "a", lengths={node["words"]["blob"]: 8 * 70 * 69})
        self.assertEqual(code, 1)
        self.assertIn("differs from the variable's size [70, 70]", out)
        for bad in ("70x70", [], [70, -1], [70.5, 2], [True, 2]):
            rec = good_records(self.expect, "a")
            node = self.find(rec, T + "sh-L-n70-s2")["notes"]["files_graphvars"][0]["v_Mat"]
            node["words"]["size"] = node["size"] = bad
            code, out, _ = self.check(rec, "a")
            self.assertEqual(code, 1, bad)
            self.assertIn("`size` is", out, bad)
        rec = good_records(self.expect, "a")
        self.find(rec, T + "sh-L-n70-s2")["notes"]["files_graphvars"][0]["v_Mat"]["class"] = "cell"
        self.assertIn("which has no words", self.check(rec, "a")[1])
        for cls in ("single", "int32", "logical", "uint8"):                      # the file is binary64 whatever the class (double() in the driver)
            rec = good_records(self.expect, "a")
            self.find(rec, T + "sh-L-n70-s2")["notes"]["files_graphvars"][0]["v_Mat"]["class"] = cls
            self.assertEqual(self.check(rec, "a")[0], 0, cls)

    # ---- T3: faults recorded below the top level of a record
    def test_T3_nested_faults_fail_whatever_the_record(self):
        err = {"identifier": "MATLAB:load:numColumnsNotSame", "message": "Unable to read file", "top": "x:1"}
        cases = {
            "a saved file that failed to load": ("g1", T + "sh-L-n5-s1", lambda r: r["notes"].update(
                files_group=[{"name": "A.txt", "bytes_nonzero": 1, "error": err}]),
                "notes.files_group[0] (A.txt): error MATLAB:load:numColumnsNotSame: Unable to read file"),
            "a second group's file": ("g1", T + "sh-L-n5-s1", lambda r: r["notes"].update(
                files_graphvars_B=[{"name": "ok.mat"}, {"name": "B.mat", "error": err}]), "notes.files_graphvars_B[1] (B.mat): error"),
            "rp_error": ("rs", T + "rs-c1-s1", lambda r: r["notes"].update(rp_error=err), "notes.rp_error: MATLAB:load:numColumnsNotSame"),
            "rs_scalar_error": ("rs", T + "rs-c1-s1", lambda r: r["notes"].update(rs_scalar_error=err), "notes.rs_scalar_error:"),
            "the env record's load_error": ("env", "p208-env", lambda r: r["notes"].update(fig={"load_error": err, "method": "openfig"}),
                                            "notes.fig.load_error:"),
            "the env record's openfig_error": ("env", "p208-env", lambda r: r["notes"].update(fig={"openfig_error": err}),
                                               "notes.fig.openfig_error:"),
            "a shadowed function": ("g1", T + "sh-L-n5-s1", lambda r: r["notes"].update(which_get={"double": "built-in", "shadowed": ["sum"]}),
                                    "notes.which_get.shadowed: shadowed ['sum']"),
            "eig conflicts": ("g1", T + "sh-L-n5-s1", lambda r: r["notes"].update(eig={"calls": 9, "conflicts": 2}), "notes.eig.conflicts: 2 conflicts"),
        }
        for why, (part, case, change, text) in cases.items():
            rec = good_records(self.expect, "a")
            change(self.find(rec, case))
            code, out, _ = self.check(rec, "a")
            self.assertEqual(code, 1, why)
            self.assertIn(f"{part}: {case}: {text}", out, why)
        rec = good_records(self.expect, "a")                                       # nothing wrong: empty or zero values pass
        r = self.find(rec, T + "sh-L-n5-s1")
        r["notes"].update(files_group=[{"name": "A.txt", "bytes_nonzero": 1}], which_get={"double": "built-in", "shadowed": []},
                          eig={"calls": 74000, "conflicts": 0}, rp_error={}, files_graphvars_A=[])
        self.assertEqual(self.check(rec, "a")[0], 0)

    def test_T3_a_nested_fault_fails_a_record_that_has_its_expected_error_too(self):
        rec = good_records(self.expect, "b")
        r = self.find(rec, T + "g2-num-L-np1")
        r["notes"]["files_graphvars_A"] = [{"name": "z.mat", "error": {"identifier": "x", "message": "y"}}]
        code, out, _ = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn(f"g2: {T}g2-num-L-np1: notes.files_graphvars_A[0] (z.mat): error x: y", out)

    # ---- T3, the known recording gap (ruling 7): exactly 5 saved-file errors in the 3 hz records are required, nothing else is allowed
    KNOWN = {T + "hz-gc1-L-hz": ["All_subjects_Modules_GroupCommunity_0.txt"],
             T + "hz-gc2-L-hz": ["A_Modules_GroupCommunity_0.txt", "B_Modules_GroupCommunity_0.txt"],
             T + "hz-gc2-N-hz": ["A_Modules_GroupCommunity_0.txt", "B_Modules_GroupCommunity_0.txt"]}

    def test_T3_known_gap_is_exactly_the_five_ruled_entries(self):
        got = {c: [a["name"] for a in s["nested"]] for c, s in self.expect["parts"]["hz"].items() if s.get("nested")}
        self.assertEqual(got, self.KNOWN)
        for c, s in self.expect["parts"]["hz"].items():
            for a in s.get("nested", []):
                self.assertEqual((a["field"], a["identifier"]), ("files_group", "MATLAB:load:numColumnsNotSame"), c)
        self.assertEqual(sum(len(v) for v in self.KNOWN.values()), 5)
        for part, cases in self.expect["parts"].items():                           # no record of another part or case names one
            for c, s in cases.items():
                self.assertEqual("nested" in s, part == "hz" and c in self.KNOWN, (part, c))

    def test_T3_the_five_known_entries_present_pass(self):
        rec = good_records(self.expect, "b")
        self.assertEqual(self.find(rec, T + "hz-gc2-L-hz")["notes"]["files_group"][1]["name"], "B_Modules_GroupCommunity_0.txt")
        self.assertEqual(self.check(rec)[0], 0)

    def test_T3_a_known_entry_missing_fails(self):
        for case, names in self.KNOWN.items():
            for name in names:
                rec = good_records(self.expect, "b")
                r = self.find(rec, case)
                r["notes"]["files_group"] = [a for a in r["notes"]["files_group"] if a["name"] != name]
                code, out, _ = self.check(rec)
                self.assertEqual(code, 1, (case, name))
                self.assertIn(f"hz: {case}: notes.files_group lacks the known error MATLAB:load:numColumnsNotSame in {name}", out)
        rec = good_records(self.expect, "b")                                         # the file is there, but loaded without an error
        del self.find(rec, T + "hz-gc1-L-hz")["notes"]["files_group"][0]["error"]
        code, out, _ = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn("lacks the known error", out)

    def test_T3_another_file_erroring_in_a_known_record_fails(self):
        for case in self.KNOWN:
            for field in ("files_group", "files_graphvars"):
                rec = good_records(self.expect, "b")
                r = self.find(rec, case)
                err = {"identifier": "MATLAB:load:numColumnsNotSame", "message": "Unable to read file", "top": "collect_dir:217"}
                r["notes"].setdefault(field, []).append({"name": "Other_Modules_GroupCommunity_0.txt", "error": err})
                code, out, _ = self.check(rec)
                self.assertEqual(code, 1, (case, field))
                self.assertIn(f"hz: {case}: notes.{field}[", out)
                self.assertIn("(Other_Modules_GroupCommunity_0.txt): error MATLAB:load:numColumnsNotSame", out)

    def test_T3_a_known_file_with_another_identifier_or_field_fails(self):
        for case, names in self.KNOWN.items():
            rec = good_records(self.expect, "b")
            self.find(rec, case)["notes"]["files_group"][0]["error"]["identifier"] = "MATLAB:load:cannotOpenFile"
            code, out, _ = self.check(rec)
            self.assertEqual(code, 1, case)
            self.assertIn(f"hz: {case}: notes.files_group[0] ({names[0]}): error MATLAB:load:cannotOpenFile", out)
            self.assertIn(f"hz: {case}: notes.files_group lacks the known error MATLAB:load:numColumnsNotSame in {names[0]}", out)
            rec = good_records(self.expect, "b")                                     # the same error in another list of notes
            r = self.find(rec, case)
            r["notes"]["files_graphvars"] = r["notes"].pop("files_group")
            code, out, _ = self.check(rec)
            self.assertEqual(code, 1, case)
            self.assertIn(f"hz: {case}: notes.files_graphvars[0]", out)
            self.assertIn(f"hz: {case}: notes.files_group lacks the known error", out)

    def test_T3_the_same_error_in_a_record_without_the_entry_fails(self):
        rec = good_records(self.expect, "b")
        r = self.find(rec, T + "hz-gc3-L-hz")                                         # a gc3 job's hz record has no allowance
        r["notes"]["files_group"] = [{"name": "A_Modules_GroupCommunity_0.txt", "error": {"identifier": "MATLAB:load:numColumnsNotSame"}}]
        code, out, _ = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn(f"hz: {T}hz-gc3-L-hz: notes.files_group[0] (A_Modules_GroupCommunity_0.txt): error", out)
        rec = good_records(self.expect, "b")                                          # a known file twice: the second one is a fault
        r = self.find(rec, T + "hz-gc1-L-hz")
        r["notes"]["files_group"].append(dict(r["notes"]["files_group"][0]))
        self.assertEqual(self.check(rec)[0], 1)

    # ---- T4: the wrappers were engaged
    def test_T4_a_job_with_res_1_and_2_or_more_nodes_needs_counts_2_above_zero(self):
        case = T + "sh-L-n5-s1"
        self.assertEqual(self.expect["parts"]["g1"][case]["n"], 5)
        for counts, ok in (([0, 0], False), ([9, 0], False), ([0, 6], True), ([3, 7], True), (None, False), ([5], False), ("8 8", False),
                           ([1, "x"], False), ([1, True], False), ([1, -1], False), ([1, 0.5], True)):
            rec = good_records(self.expect, "a")
            notes = self.find(rec, case)["notes"]
            if counts is None:
                notes.pop("counts")
            else:
                notes["counts"] = counts
            code, out, _ = self.check(rec, "a")
            self.assertEqual(code, 0 if ok else 1, (counts, out))
            if not ok:
                self.assertIn(f"g1: {case}: res is 1 on 5 nodes, but notes.counts is {counts!r}: counts(2) must be above 0", out)

    def test_T4_it_is_for_jobs_with_res_1_and_2_or_more_nodes_only(self):
        for case, part in ((T + "sh-L-n1-s1", "g1"), (T + "sh-L-n0-s1", "g1")):                 # fewer than 2 nodes: they error anyway
            self.assertLess(self.expect["parts"][part][case]["n"], 2)
            rec = good_records(self.expect, "a")
            self.find(rec, case)["notes"] = {}
            self.assertEqual(self.check(rec, "a")[0], 0, case)
        rec = good_records(self.expect, "a")                                       # res is not 1 (the job stopped, e.g. by a bad sheet)
        job = self.find(rec, T + "sh-L-n5-s1")
        job["notes"] = {}
        job["outputs"]["res"] = {"size": [1, 1], "hex": ["0000000000000000"]}
        self.assertEqual(self.check(rec, "a")[0], 0)
        job["outputs"]["res"] = {"size": [1, 1], "hex": ["3ff0000000000000"]}
        self.assertEqual(self.check(rec, "a")[0], 1)
        for part, case in (("hz", T + "hz-gc1-L-hz"), ("np", T + "np-L-n3-np1")):               # not a job record: no counts needed
            self.assertNotIn("n", self.expect["parts"][part][case])
        rec = good_records(self.expect, "c")
        self.find(rec, T + "big1-L")["notes"] = {}
        self.assertIn(f"big1: {T}big1-L: res is 1 on 24 nodes", self.check(rec, "c")[1])
        rec = good_records(self.expect, "b")                                       # the second job of a pair (-B) too
        self.find(rec, T + "g3-L-AB-B")["notes"] = {}
        self.assertIn(f"g3: {T}g3-L-AB-B: res is 1 on 9 nodes", self.check(rec)[1])

    # ---- seconds and record sizes
    def test_the_seconds_of_each_part_and_the_scale_jobs_are_printed(self):
        rec = good_records(self.expect, "c")
        timing = {"np1k": [{"seconds_x1000": 2694, "case": T + "np-N-n20"}, {"seconds_x1000": 123456, "case": T + "np-L-n1000"},
                           {"seconds_x1000": 654321, "case": T + "np-N-n1000"}], "big1": [{"seconds_x1000": 1100, "case": T + "big1-L"}]}
        code, out, _ = self.check(rec, "c", timing=timing)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(?m)^seconds \(timing_<part>\.jsonl")
        self.assertRegex(out, r"(?m)^np1k +3 +780\.471$")
        self.assertRegex(out, r"(?m)^big1 +1 +1\.100$")
        self.assertRegex(out, r"(?m)^case +seconds +job bytes +np bytes$")
        self.assertRegex(out, rf"(?m)^{T}np-L-n1000 +123\.456 +\d+ +\d+$")
        self.assertRegex(out, rf"(?m)^{T}np-N-n1000 +654\.321 +\d+ +\d+$")
        self.assertNotIn(T + "np-L-n100 ", out)                                    # part np is not in group c
        self.assertEqual(self.expect["scale"], [T + "np-L-n100", T + "np-N-n100", T + "np-L-n1000", T + "np-N-n1000"])
        code, out, _ = self.check(good_records(self.expect, "b"), "b", timing={"np": [{"seconds_x1000": 40100, "case": T + "np-L-n100"}]})
        self.assertRegex(out, rf"(?m)^{T}np-L-n100 +40\.100 +\d+ +\d+$")
        self.assertRegex(out, rf"(?m)^{T}np-N-n100 +- +\d+ +\d+$")                # a scale job with no timing line
        self.assertNotIn("seconds (", self.check(good_records(self.expect, "c"), "c")[1])  # no timing files: no section

    def test_conf_records_are_checked_in_group_a(self):
        rec = good_records(self.expect, "a")
        self.assertEqual(sorted(rec["conf"][0]), ["case", "notes", "outputs", "part"])
        gone = [r for r in rec["conf"] if r["case"].endswith("cf-pf6-N")][0]
        rec["conf"].remove(gone)
        code, out, _ = self.check(rec, "a")
        self.assertEqual(code, 1)
        self.assertIn(f"conf: {gone['case']}: no record", out)
        rec = good_records(self.expect, "a")
        [r for r in rec["conf"] if r["part"] == "rs"][0]["error"] = {"identifier": "x", "message": "y"}
        self.assertEqual(self.check(rec, "a")[0], 1)
        rec = good_records(self.expect, "a")
        del rec["conf"]
        self.assertIn("conf: p208_conf.jsonl is missing", self.check(rec, "a")[1])

    def test_a_group_checks_only_its_own_parts(self):
        rec = good_records(self.expect, "a")
        self.assertEqual(self.check(rec, "a")[0], 0)
        code, out, _ = self.check(rec, None)
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("TRIAL_CHECK_FAIL group=all\n"))
        self.assertIn("g2: p208_g2.jsonl is missing", out)

    def test_the_table_lists_each_part(self):
        code, out, _ = self.check(good_records(self.expect, "b"), "b")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"part +expected +found +errors ok +problems")
        self.assertRegex(out, r"(?m)^g3 +25 +25 +0 +0$")
        self.assertRegex(out, r"(?m)^g2 +76 +\d+ +6 +0$")                           # errors ok: the expected errors that happened exactly
        self.assertRegex(out, r"(?m)^np +\d+ +\d+ +4 +0$")

    def test_bad_usage_and_bad_input(self):
        run = run_py(TRIAL_CHECK)
        self.assertEqual(run.returncode, 2)
        self.assertIn("usage:", run.stderr)
        with scratch_dir() as tmp:
            run = run_py(TRIAL_CHECK, tmp, pathlib.Path(tmp) / "nope.json")
            self.assertEqual(run.returncode, 1)
            self.assertTrue(run.stdout.startswith("TRIAL_CHECK_FAIL: FileNotFoundError"))
            run = run_py(TRIAL_CHECK, tmp, self.kit / "TRIAL_EXPECT.json", "--group", "z")
            self.assertEqual(run.returncode, 1)
            self.assertIn("group 'z'", run.stdout)

    def test_the_kit_generator_and_the_check_agree_on_an_empty_results_folder(self):
        with scratch_dir() as tmp:
            run = run_py(TRIAL_CHECK, tmp, self.kit / "TRIAL_EXPECT.json")
            self.assertEqual(run.returncode, 1)
            self.assertEqual(run.stdout.count("is missing"), 21)


class TrialVerdictTest(TrialKitTestBase):
    """tools/trial_check.py verdict: the trial passes or fails here, not by the colour of single draws."""
    RUN, SHA = "4242", "b" * 40
    GOOD = "9" * 64

    def verdict(self, draws, battery_result="success", attempt="1", extra=(), tamper=None, expect=None, outputs=None, steps=None):
        """draws: [(os, draw, group, job conclusion, kind)], kind in pass refused gatefail checkfail none both approved_nogate;
        steps: {(os, draw, group): [step dicts of the provider's job record]}"""
        outputs, steps = outputs or {}, steps or {}
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            zips = tmp / "zips"
            zips.mkdir()
            jobs = [{"name": "verdict", "conclusion": None}]
            listing = []
            names = [(f"trial-draw-{o}-{d}-{g}-a{attempt}", (o, d, g, c, k)) for o, d, g, c, k in draws] + [(n, None) for n in extra]
            for number, (name, draw) in enumerate(names, 1):
                members = {}
                if draw is not None:
                    os_, d, g, conclusion, kind = draw
                    jobs.append({"name": f"battery ({os_}, {d}, {g})", "conclusion": conclusion, "steps": steps.get((os_, d, g), [])})
                    if kind == "none":
                        continue
                    model = "AMD EPYC 7763 64-Core Processor" if kind != "refused" else "Intel(R) Xeon(R) 6975P-C"
                    cpu = ""
                    if kind in ("refused", "both"):
                        cpu += "Model name: Intel(R) Xeon(R) 6975P-C\n"
                        members["refused.txt"] = (f"REFUSED\t{os_} draw {d} group {g}\tCPU rejected: Intel(R) Xeon(R) 6975P-C\t"
                                                  "run=7 attempt=1 sha=abc\n")
                    if kind in ("pass", "gatefail", "checkfail", "approved_nogate", "both"):
                        cpu += f"Model name: AMD EPYC 7763 64-Core Processor\nCPU approved: AMD EPYC 7763 64-Core Processor\n"
                    members["cpu.txt"] = cpu
                    if kind in ("pass", "gatefail", "checkfail", "both"):
                        members["gate/gate_open.txt"] = "GRAPH_GATE_OPEN_OK\n"
                        members["gate/gate_close.txt"] = "GRAPH_GATE_PASS\n" if kind != "gatefail" else "GRAPH_GATE_FAIL\nwarmup words differ\n"
                        members["trial_check.txt"] = ("TRIAL_CHECK_PASS group=%s\n\npart ...\n" % g if kind != "checkfail"
                                                      else "TRIAL_CHECK_FAIL group=%s\n\n1 problem(s):\n- g1: x: error y\n" % g)
                        digest = outputs.get((os_, d, g), outputs.get(g, self.GOOD))
                        members["outputs_sha256.txt"] = (f"{digest}  p208_g1.jsonl\n{'1' * 64}  p208_g1g.jsonl\n"
                                                         f"{'2' * 64} blobs (concatenated, sorted by name)\n")
                else:
                    members["cpu.txt"] = "Model name: AMD EPYC 7763 64-Core Processor\n"
                artifact = {"id": number, "name": name, "expired": False, "workflow_run": {"id": int(self.RUN), "head_sha": self.SHA}}
                if tamper:
                    tamper(name, members, artifact)
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                    for member, text in members.items():
                        archive.writestr(member, text)
                raw = artifact.pop("raw", None) or buffer.getvalue()
                artifact.setdefault("digest", "sha256:" + hashlib.sha256(raw).hexdigest())
                if name.endswith(f"-a{attempt}"):
                    (zips / f"{name}.zip").write_bytes(raw)
                listing.append(artifact)
            # the full results artifacts are listed too (never fetched)
            listing.append({"id": 900, "name": "trial-p208-ubuntu-22.04-1-a", "expired": False, "digest": "sha256:" + "0" * 64,
                            "workflow_run": {"id": int(self.RUN), "head_sha": self.SHA}})
            (tmp / "jobs.jsonl").write_text("".join(json.dumps(j) + "\n" for j in jobs))
            (tmp / "artifacts.jsonl").write_text("".join(json.dumps(a) + "\n" for a in listing))
            exp = tmp / "expect.json"
            exp.write_text(json.dumps(expect if expect is not None else self.expect))
            summary = tmp / "summary.md"
            run = run_py(TRIAL_CHECK, "verdict", tmp / "jobs.jsonl", tmp / "artifacts.jsonl", zips, self.RUN, attempt, self.SHA,
                         battery_result, exp, env=dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)))
            fetch = run_py(TRIAL_CHECK, "fetch-list", tmp / "artifacts.jsonl", self.RUN, attempt)
            self.last_fetch = fetch.stdout
            return run.returncode, run.stdout, summary.read_text() if summary.exists() else ""

    def run_of(self, **groups):
        """one refused draw and two approved draws (T5: a group needs 2) in every group; groups={'b': 'gatefail'} replaces the second one"""
        draws = []
        for g in "abcd":
            draws.append(("ubuntu-22.04", 1, g, "success", "refused"))
            draws.append(("ubuntu-24.04", 2, g, "success", groups.get(g, "pass")))
            draws.append(("ubuntu-22.04", 3, g, "success", "pass"))
        return draws

    def test_every_group_with_two_approved_passing_draws_passes(self):
        code, out, summary = self.verdict(self.run_of())
        self.assertEqual(code, 0, out)
        self.assertTrue(out.rstrip().endswith("TRIAL_VERDICT_PASS"), out)
        self.assertIn("**PASS**: 8 approved-CPU draw(s), 4 refused, 12 draw(s) in attempt 1.", summary)
        self.assertIn("| a | env rs cmp g1 g1m g1g g1i g1r g1f g1d conf | 2 | 2 | yes |", summary)
        self.assertIn("| d | big2 big3 | 2 | 2 | yes |", summary)
        self.assertNotIn("COVERAGE", summary)

    def test_several_approved_draws_of_a_group_with_the_same_hashes_pass(self):
        draws = self.run_of() + [("ubuntu-22.04", 4, g, "success", "pass") for g in "abcd"]
        code, out, summary = self.verdict(draws)
        self.assertEqual(code, 0, out)
        self.assertIn("| b | g2 np g3 z hz | 3 | 3 | yes |", summary)

    def test_T5_a_group_with_fewer_than_two_approved_draws_is_coverage_not_a_failure(self):
        """COVERAGE: reported plainly and apart from real failures, a different last line and exit code, never PASS"""
        for approved in (0, 1):
            draws = [d for d in self.run_of() if d[2] != "c" or d[4] == "refused"]
            draws += [("ubuntu-24.04", n, "c", "success", "pass") for n in range(2, 2 + approved)]
            code, out, summary = self.verdict(draws)
            self.assertEqual(code, 3, (approved, out))
            self.assertTrue(out.rstrip().endswith("TRIAL_VERDICT_COVERAGE"), out)
            self.assertNotIn("TRIAL_VERDICT_FAIL", out)
            self.assertNotIn("TRIAL_VERDICT_PASS", out)
            self.assertIn("**COVERAGE**:", summary)
            self.assertIn("COVERAGE is not a failure", summary)
            self.assertIn("### COVERAGE (not a failure)", summary)
            self.assertIn(f"- COVERAGE: group c: {approved} approved-CPU draw(s), 2 needed", summary)
            self.assertNotIn("### Why it failed", summary)
            self.assertIn("::error title=P2-08 trial COVERAGE::group c:", out)
            self.assertNotIn("title=P2-08 trial verdict", out)
        code, out, summary = self.verdict([d for d in self.run_of() if d[2] != "a" or d[4] == "refused"])
        self.assertEqual(code, 3)
        self.assertIn("no draw landed on an approved CPU, so the group was not checked", summary)

    def test_T5_coverage_and_a_real_failure_are_both_reported_and_the_failure_wins(self):
        draws = [d for d in self.run_of() if d[2] != "c" or d[4] == "refused"] + [("ubuntu-24.04", 2, "c", "success", "pass")]
        draws = draws + [("ubuntu-22.04", 4, "a", "success", "checkfail")]
        code, out, summary = self.verdict(draws)
        self.assertEqual(code, 1)
        self.assertTrue(out.rstrip().endswith("TRIAL_VERDICT_FAIL"), out)
        self.assertIn("**FAIL**:", summary)
        self.assertIn("### Why it failed", summary)
        self.assertIn("### COVERAGE (not a failure)", summary)
        self.assertNotIn("COVERAGE is not a failure: no approved draw failed", summary)

    def test_T5_two_approved_draws_with_different_outputs_are_a_failure_not_coverage(self):
        code, out, summary = self.verdict(self.run_of(), outputs={("ubuntu-22.04", 3, "d"): "7" * 64})
        self.assertEqual(code, 1)
        self.assertIn("group d: outputs_sha256.txt of", summary)

    def test_the_seconds_of_every_matlab_step_are_listed_from_the_provider_step_times(self):
        def step(name, a, b):
            return {"name": name, "started_at": f"2026-12-21T10:{a}Z", "completed_at": f"2026-12-21T10:{b}Z"}
        steps = {("ubuntu-24.04", 2, "c"): [step('Trial p208, part np1k (permutation test, 1000 permutations)', "00:00", "02:03"),
                                           step('Trial p208, part big1 (n = 268, Louvain)', "02:03", "04:03"),
                                           step("Fetch and verify BCT 2019-03-03 (never committed)", "00:00", "09:00")],
                 ("ubuntu-22.04", 3, "c"): [step('Trial p208, part np1k (permutation test, 1000 permutations)', "00:00", "03:09"),
                                           {"name": 'Trial p208, part big1 (n = 268, Louvain)', "started_at": None, "completed_at": None}],
                 ("ubuntu-22.04", 1, "c"): [step('Trial p208, part np1k (permutation test, 1000 permutations)', "00:00", "59:59")]}   # a refused draw
        code, out, summary = self.verdict(self.run_of(), steps=steps)
        self.assertEqual(code, 0, out)
        self.assertIn("### Seconds per MATLAB step", summary)
        self.assertIn("| np1k | 2 | 123 | 189 | ubuntu-22.04 draw 3 |", summary)             # 2:03 and 3:09; the refused draw's step is not counted
        self.assertIn("| big1 | 1 | 120 | 120 | ubuntu-24.04 draw 2 |", summary)             # the step with no times is skipped
        self.assertNotIn("Fetch and verify", summary)
        self.assertLess(summary.index("| np1k |"), summary.index("| big1 |"))                  # slowest first
        code, out, summary = self.verdict(self.run_of())                                       # no step times: no table, no failure
        self.assertEqual(code, 0)
        self.assertNotIn("Seconds per MATLAB step", summary)

    def test_a_group_without_an_approved_draw_is_coverage(self):
        draws = [d for d in self.run_of() if not (d[2] == "c" and d[4] == "pass")]
        code, out, summary = self.verdict(draws)
        self.assertEqual(code, 3)
        self.assertIn("group c: 0 approved-CPU draw(s), 2 needed (no draw landed on an approved CPU, so the group was not checked)", summary)
        self.assertIn("TRIAL_VERDICT_COVERAGE", out)

    def test_an_approved_draw_that_did_not_pass_fails(self):
        for kind, text in (("gatefail", "gate/gate_close.txt is 'GRAPH_GATE_FAIL'"), ("checkfail", "trial_check.txt is 'TRIAL_CHECK_FAIL group=a'"),
                           ("approved_nogate", "gate/gate_close.txt is 'missing'")):
            code, out, summary = self.verdict(self.run_of(a=kind))
            self.assertEqual(code, 1, kind)
            self.assertIn(text, summary, kind)
        draws = self.run_of() + [("ubuntu-22.04", 4, "a", "failure", "pass")]       # a MATLAB step failed after the gate closed fine
        code, out, summary = self.verdict(draws)
        self.assertEqual(code, 1)
        self.assertIn("the job ended 'failure', not success", summary)

    def test_a_bad_draw_fails_even_when_the_group_has_a_good_one(self):
        draws = self.run_of() + [("ubuntu-22.04", 4, "b", "success", "checkfail")]
        self.assertEqual(self.verdict(draws)[0], 1)

    def test_approved_draws_of_a_group_with_different_outputs_fail(self):
        draws = self.run_of() + [("ubuntu-22.04", 4, "b", "success", "pass")]
        code, out, summary = self.verdict(draws, outputs={("ubuntu-22.04", 4, "b"): "8" * 64})
        self.assertEqual(code, 1)
        self.assertIn("group b: outputs_sha256.txt of ubuntu-22.04 draw 4 group b differs from ubuntu-22.04 draw 3 group b in p208_g1.jsonl", summary)
        self.assertIn("| b | g2 np g3 z hz | 3 | 3 | NO |", summary)

    def test_different_groups_may_have_different_outputs(self):
        code, out, _ = self.verdict(self.run_of(), outputs={"a": "5" * 64, "b": "6" * 64})
        self.assertEqual(code, 0, out)

    def test_every_draw_needs_a_record_and_a_consistent_one(self):
        cases = {
            "a draw with neither a refusal nor an approval": self.run_of() + [("ubuntu-24.04", 3, "a", "failure", "none")],
            "a draw with both": self.run_of() + [("ubuntu-24.04", 3, "a", "success", "both")],
            "a refused draw whose job did not succeed": self.run_of() + [("ubuntu-24.04", 3, "a", "failure", "refused")],
            "no draws at all": [],
        }
        for why, draws in cases.items():
            code, out, summary = self.verdict(draws)
            self.assertEqual(code, 1, why)
            self.assertIn("TRIAL_VERDICT_FAIL", out, why)
            self.assertIn("### Why it failed", summary, why)

    def test_a_failed_or_cancelled_matrix_fails_even_with_good_records(self):
        for result in ("failure", "cancelled", "skipped"):
            self.assertEqual(self.verdict(self.run_of(), battery_result=result)[0], 1, result)

    def test_a_group_the_expectation_does_not_name_fails(self):
        draws = self.run_of() + [("ubuntu-22.04", 3, "e", "success", "pass")]
        code, out, summary = self.verdict(draws)
        self.assertEqual(code, 1)
        self.assertIn("group e is not in TRIAL_EXPECT", summary)

    def test_records_of_another_attempt_are_not_counted(self):
        code, out, _ = self.verdict(self.run_of(), attempt="2", extra=("trial-draw-ubuntu-22.04-5-a-a2",))
        self.assertEqual(code, 1)
        self.assertIn("matches no draw of this attempt", out)
        code, out, _ = self.verdict(self.run_of(), attempt="2", extra=("trial-draw-ubuntu-22.04-2-a-a1",))
        self.assertEqual(code, 0, out)                      # an earlier attempt's record is listed but never read
        self.assertNotIn("a1", self.last_fetch)

    def test_fetch_list_names_only_this_attempts_draw_records(self):
        draws = self.run_of()
        self.verdict(draws)
        self.assertEqual(sorted(line.split()[1] for line in self.last_fetch.splitlines()),
                         sorted(f"trial-draw-{o}-{d}-{g}-a1" for o, d, g, _, _ in draws))

    def test_archive_checks_fail_the_run(self):
        target = "trial-draw-ubuntu-24.04-2-b-a1"

        def only(change):
            return lambda name, members, artifact: change(members, artifact) if name == target else None
        cases = {
            "archive bytes differ from the provider digest": only(lambda m, a: a.update(digest="sha256:" + "0" * 64)),
            "artifact of another run": only(lambda m, a: a["workflow_run"].update(id=1)),
            "artifact of another commit": only(lambda m, a: a["workflow_run"].update(head_sha="c" * 40)),
            "expired artifact": only(lambda m, a: a.update(expired=True)),
            "unknown member": only(lambda m, a: m.update({"results.jsonl": "x"})),
            "not a zip": only(lambda m, a: a.update(raw=b"not a zip archive at all")),
        }
        for why, tamper in cases.items():
            code, out, summary = self.verdict(self.run_of(), tamper=tamper)
            self.assertEqual(code, 1, why)
            self.assertIn("### Why it failed", summary, why)

    def test_a_draw_record_with_another_shape_of_name_fails(self):
        self.assertEqual(self.verdict(self.run_of(), extra=("trial-draw-ubuntu-22.04-1-a1",))[0], 1)

    def test_the_command_line_needs_its_arguments(self):
        self.assertEqual(run_py(TRIAL_CHECK, "verdict").returncode, 2)
        self.assertEqual(run_py(TRIAL_CHECK, "fetch-list").returncode, 2)


# ------------------------------------------------------------------------------------------------ the P2-08 run-4 lane: trial_check (R27, R38)
GEN_R4_TRIAL = REPO / "tools" / "gen_p208_r4_trial.py"
T4 = "tr4-"
R4_DRAW = "trial-draw-p208-r4-"


class TrialKitR4Base(TrialKitTestBase):
    """The run-4 trial kit (tools/gen_p208_r4_trial.py) generated once into a scratch folder, besides the run-3 trial kit of the base."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.kit4 = pathlib.Path(cls._tmp.name) / "trial4"
        run = run_py(GEN_R4_TRIAL, cls.kit4)
        assert run.returncode == 0, run.stderr
        cls.expect4 = json.loads((cls.kit4 / "TRIAL_EXPECT_R4.json").read_text())
        cls.q4 = json.loads((cls.kit4 / "p208_r4_in.json").read_text())


class TrialCheckR4Test(TrialKitR4Base):
    """tools/trial_check.py RESULTS TRIAL_EXPECT_R4.json --group G: the run-4 lane's records (env4 AS_READ, raw bytes, the refusal)"""

    def check(self, records, group, expect=None):
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            write_records(tmp / "res", records)
            path = self.kit4 / "TRIAL_EXPECT_R4.json"
            if expect is not None:
                path = tmp / "expect.json"
                path.write_text(json.dumps(expect))
            run = run_py(TRIAL_CHECK, tmp / "res", path, "--group", group)
            return run.returncode, run.stdout

    def find(self, rec, case):
        return [r for lines in rec.values() for r in lines if r["case"] == case][0]

    def test_a_complete_run4_trial_passes_in_both_groups(self):
        self.assertEqual(self.expect4["battery"], "p208-r4")
        self.assertEqual(self.expect4["groups"], {"a": ["env4", "np4"], "b": ["npe4", "sel4", "hz4"]})
        for group in "ab":
            code, out = self.check(good_records(self.expect4, group), group)
            self.assertEqual(code, 0, out)
            self.assertTrue(out.startswith(f"TRIAL_CHECK_PASS group={group}\n"), out)
            for part in self.expect4["groups"][group]:
                self.assertRegex(out, rf"(?m)^{part} +\d+ +\d+ +\d+ +0$")
            self.assertNotIn("AS_READ", out)

    def test_env4_openfig_and_load_errors_are_as_read_listed_not_faults(self):
        rec = good_records(self.expect4, "a")
        env = self.find(rec, T4 + "env4-fig")
        env["notes"]["fig"] = {"openfig_error": {"identifier": "MATLAB:hg:NoDisplay", "message": "no display", "top": "openfig:50"},
                               "load_error": {"identifier": "MATLAB:load:notBinaryFile", "message": "x", "top": "do_env4:9"},
                               "openfig_note": "no OpeningFcn run"}
        code, out = self.check(rec, "a")
        self.assertEqual(code, 0, out)
        self.assertIn("AS_READ (2:", out)
        self.assertIn(f"- env4: {T4}env4-fig: notes.fig.openfig_error: MATLAB:hg:NoDisplay", out)
        self.assertIn(f"- env4: {T4}env4-fig: notes.fig.load_error: MATLAB:load:notBinaryFile", out)
        expect = json.loads(json.dumps(self.expect4))
        del expect["parts"]["env4"][T4 + "env4-fig"]["as_read"]
        code, out = self.check(rec, "a", expect)
        self.assertEqual(code, 1, out)
        self.assertIn(f"env4: {T4}env4-fig: notes.fig.openfig_error: MATLAB:hg:NoDisplay", out)

    def test_an_openfig_error_outside_an_as_read_record_is_a_fault(self):
        rec = good_records(self.expect4, "a")
        job = self.find(rec, T4 + "np-L-eq-n3")
        job["notes"]["fig"] = {"openfig_error": {"identifier": "X:y", "message": "m"}}
        code, out = self.check(rec, "a")
        self.assertEqual(code, 1, out)
        self.assertIn(f"np4: {T4}np-L-eq-n3: notes.fig.openfig_error: X:y", out)

    def test_a_raw_bytes_entry_is_not_a_fault_but_a_raw_error_is(self):
        rec = good_records(self.expect4, "b")
        hz = self.find(rec, T4 + "hz-gc2-L-hz")
        hz["notes"]["files_group"] = [{"name": "A_Modules_GroupCommunity_0.txt", "bytes_nonzero": 1, "raw_n": 3, "raw_hex": "0a0b0c"},
                                      {"name": "A_modularity_group_Louvain_Q_0_2.mat", "bytes_nonzero": 1, "vars": ["Result"],
                                       "v_Result": {"class": "double", "size": [1, 1], "words": dict(ONE)}}]
        code, out = self.check(rec, "b")
        self.assertEqual(code, 0, out)
        hz["notes"]["files_group"][0] = {"name": "A_Modules_GroupCommunity_0.txt", "bytes_nonzero": 1, "raw_n": 2000000,
                                         "raw_error": "too large"}
        code, out = self.check(rec, "b")
        self.assertEqual(code, 1, out)
        self.assertIn(f"hz4: {T4}hz-gc2-L-hz: notes.files_group[0].raw_error: too large", out)

    def test_the_refusal_twins_need_their_exact_error_and_write_no_permutation_record(self):
        for case in (T4 + "sel-three-L-E", T4 + "sel-three-N-E"):
            spec = self.expect4["parts"]["sel4"][case]
            self.assertEqual(spec["error"], {"identifier": "GV:group:moreThanTwoLabels", "top": "p208_select:106"})
            self.assertNotIn(case + "-np1", self.expect4["parts"]["sel4"])
            self.assertIn(case.replace("-E", "-G") + "-np1", self.expect4["parts"]["sel4"])
        rec = good_records(self.expect4, "b")
        self.find(rec, T4 + "sel-three-L-E")["error"]["top"] = "p208_select:105"
        code, out = self.check(rec, "b")
        self.assertEqual(code, 1, out)
        self.assertIn(f"sel4: {T4}sel-three-L-E: error 'GV:group:moreThanTwoLabels' at p208_select:105, expected", out)
        rec = good_records(self.expect4, "b")
        rec["sel4"].append({"case": T4 + "sel-three-N-E-np1", "part": "np", "outputs": {}, "notes": {}})
        code, out = self.check(rec, "b")
        self.assertEqual(code, 1, out)
        self.assertIn(f"sel4: {T4}sel-three-N-E-np1: not expected in this part", out)

    def test_only_the_refusals_and_the_b9_plot_steps_expect_an_error(self):
        """the table run 4 was dispatched with (trial 1, run 50755350772, set it; trial 2, run 50756443346, passed on it)"""
        errors = {c: s["error"] for p in self.expect4["parts"].values() for c, s in p.items() if s["error"] is not None}
        refusal = {"identifier": "GV:group:moreThanTwoLabels", "top": "p208_select:106"}
        plot = {"identifier": "MATLAB:load:couldNotReadFile", "top": "GraphVar_GroupCommunity_Plot_HZ:62"}
        want = {T4 + "sel-three-L-E": refusal, T4 + "sel-three-N-E": refusal}
        want.update({T4 + "b9-%s-L-hz" % tag: plot for tag in ("m2-2p5", "2p5-66", "m2-66", "2-2p5")})
        self.assertEqual(errors, want)
        for case in want:
            if case.endswith("-hz"):
                self.assertTrue(self.expect4["parts"]["hz4"][case].get("as_read"), case)


class TrialVerdictR4Test(TrialKitR4Base):
    """tools/trial_check.py verdict and fetch-list on the run-4 lane (battery p208-r4, R38), the R27 timing table, and the run-3 lane's
    names parsed exactly as before"""
    RUN, SHA = "4343", "c" * 40

    def verdict(self, draws, expect, prefix=R4_DRAW, steps=None, extra=()):
        """draws: [(os, draw, group, kind)], kind pass or refused; steps: {(os, draw, group): [provider step dicts]}"""
        steps = steps or {}
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            zips = tmp / "zips"
            zips.mkdir()
            jobs, listing = [], []
            names = [(f"{prefix}{o}-{d}-{g}-a1", (o, d, g, k)) for o, d, g, k in draws] + [(n, None) for n in extra]
            for number, (name, draw) in enumerate(names, 1):
                members = {"cpu.txt": "Model name: AMD EPYC 7763 64-Core Processor\n"}
                if draw is not None:
                    o, d, g, kind = draw
                    jobs.append({"name": f"battery ({o}, {d}, {g})", "conclusion": "success", "steps": steps.get((o, d, g), [])})
                    if kind == "refused":
                        members = {"cpu.txt": "Model name: Intel(R) Xeon(R) 6975P-C\n", "refused.txt":
                                   f"REFUSED\t{o} draw {d} group {g}\tCPU rejected: Intel(R) Xeon(R) 6975P-C\trun=7 attempt=1 sha=abc\n"}
                    else:
                        members["cpu.txt"] += "CPU approved: AMD EPYC 7763 64-Core Processor\n"
                        members["gate/gate_open.txt"] = "GRAPH_GATE_OPEN_OK\n"
                        members["gate/gate_close.txt"] = "GRAPH_GATE_PASS\n"
                        members["trial_check.txt"] = f"TRIAL_CHECK_PASS group={g}\n"
                        members["outputs_sha256.txt"] = f"{'9' * 64}  p208_np4.jsonl\n{'2' * 64} blobs (concatenated, sorted by name)\n"
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                    for member, text in members.items():
                        archive.writestr(member, text)
                raw = buffer.getvalue()
                (zips / f"{name}.zip").write_bytes(raw)
                listing.append({"id": number, "name": name, "expired": False, "digest": "sha256:" + hashlib.sha256(raw).hexdigest(),
                                "workflow_run": {"id": int(self.RUN), "head_sha": self.SHA}})
            (tmp / "jobs.jsonl").write_text("".join(json.dumps(j) + "\n" for j in jobs))
            (tmp / "artifacts.jsonl").write_text("".join(json.dumps(a) + "\n" for a in listing))
            exp = tmp / "expect.json"
            exp.write_text(json.dumps(expect))
            summary = tmp / "summary.md"
            run = run_py(TRIAL_CHECK, "verdict", tmp / "jobs.jsonl", tmp / "artifacts.jsonl", zips, self.RUN, "1", self.SHA, "success", exp,
                         env=dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)))
            fetch4 = run_py(TRIAL_CHECK, "fetch-list", tmp / "artifacts.jsonl", self.RUN, "1", "p208-r4").stdout
            fetch3 = run_py(TRIAL_CHECK, "fetch-list", tmp / "artifacts.jsonl", self.RUN, "1").stdout
            return run.returncode, run.stdout, summary.read_text() if summary.exists() else "", fetch4, fetch3

    def two_each(self, groups="ab"):
        draws = []
        for g in groups:
            draws += [("ubuntu-22.04", 1, g, "refused"), ("ubuntu-24.04", 2, g, "pass"), ("ubuntu-22.04", 3, g, "pass")]
        return draws

    def test_the_run4_lane_passes_on_its_own_draw_record_names(self):
        code, out, summary, fetch4, fetch3 = self.verdict(self.two_each(), self.expect4)
        self.assertEqual(code, 0, out)
        self.assertTrue(out.rstrip().endswith("TRIAL_VERDICT_PASS"), out)
        self.assertIn("## P2-08 trial verdict (p208-r4)", summary)
        self.assertIn("| a | env4 np4 | 2 | 2 | yes |", summary)
        self.assertIn("| b | npe4 sel4 hz4 | 2 | 2 | yes |", summary)
        self.assertEqual(len(fetch4.splitlines()), 6)
        self.assertTrue(all(line.split()[1].startswith(R4_DRAW) for line in fetch4.splitlines()))
        self.assertEqual(fetch3, "")                                  # the run-3 lane's fetch-list never reads a run-4 name

    def test_a_run3_shaped_name_in_the_run4_lane_is_a_problem(self):
        code, out, summary, _, _ = self.verdict(self.two_each(), self.expect4, extra=("trial-draw-ubuntu-22.04-9-a-a1",))
        self.assertEqual(code, 1, out)
        self.assertIn("unexpected trial draw artifact name 'trial-draw-ubuntu-22.04-9-a-a1'", summary)

    def test_R38_the_run3_lane_parses_exactly_as_before(self):
        """the p208 lane (TRIAL_EXPECT without a battery field): the same patterns as at 14ae996, a run-4 name is not one of its records,
        and its fetch-list (three arguments) lists only its own names"""
        spec = importlib.util.spec_from_file_location("trial_check_for_r38", TRIAL_CHECK)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.DRAW_RECORD.pattern, r"trial-draw-(ubuntu-[0-9]{2}\.[0-9]{2})-([1-9][0-9]{0,2})-([a-z])-a([1-9][0-9]*)")
        self.assertEqual(module.STEP.pattern, r"Trial p208, part (\w+) ")
        self.assertIs(module.draw_record_re(module.battery_of({})), module.DRAW_RECORD)
        self.assertIs(module.step_re(module.battery_of(self.expect)), module.STEP)
        self.assertNotIn("battery", self.expect)
        self.assertEqual(module.draw_prefix("p208"), "trial-draw-")
        self.assertEqual(module.draw_prefix("p208-r4"), R4_DRAW)
        draws = self.two_each("abcd")
        code, out, summary, fetch4, fetch3 = self.verdict(draws, self.expect, prefix="trial-draw-",
                                                          extra=(R4_DRAW + "ubuntu-22.04-9-a-a1",))
        self.assertEqual(code, 1, out)
        self.assertIn(f"unexpected trial draw artifact name '{R4_DRAW}ubuntu-22.04-9-a-a1'", summary)
        self.assertEqual(len(fetch3.splitlines()), 12)
        self.assertNotIn(R4_DRAW, fetch3)
        self.assertNotIn("(p208-r4)", summary)
        code, out, summary, _, _ = self.verdict(draws, self.expect, prefix="trial-draw-")
        self.assertEqual(code, 0, out)
        self.assertIn("## P2-08 trial verdict\n", summary)

    def test_R27_a_part_is_timed_only_from_its_own_groups_approved_draws(self):
        def step(name, a, b):
            return {"name": name, "started_at": f"2026-12-21T10:{a}Z", "completed_at": f"2026-12-21T10:{b}Z"}
        steps = {}
        for o, d in (("ubuntu-24.04", 2), ("ubuntu-22.04", 3)):
            steps[(o, d, "a")] = [step("Trial p208-r4, part np4 (rule 1 in the permutation stage)", "00:00", "01:40"),
                                  step("Trial p208-r4, part sel4 (the arm-E selection and its twins)", "01:40", "01:41")]   # skipped here
            steps[(o, d, "b")] = [step("Trial p208-r4, part sel4 (the arm-E selection and its twins)", "00:00", "00:30"),
                                  step("Trial p208-r4, part np4 (rule 1 in the permutation stage)", "00:30", "00:31")]      # skipped here
        steps[("ubuntu-22.04", 1, "b")] = [step("Trial p208-r4, part hz4 (Modules bytes, B9)", "00:00", "50:00")]           # refused draw
        code, out, summary, _, _ = self.verdict(self.two_each(), self.expect4, steps=steps)
        self.assertEqual(code, 0, out)
        self.assertIn("| np4 | 2 | 100 | 100 |", summary)
        self.assertIn("| sel4 | 2 | 30 | 30 |", summary)
        for part in ("env4", "npe4", "hz4"):
            self.assertIn(f"| {part} | 0 | - | - | - |", summary)
        self.assertNotIn("| np4 | 4 |", summary)

    def test_R27_a_group_with_zero_approved_draws_lists_its_parts_with_no_min_or_max(self):
        def step(name, a, b):
            return {"name": name, "started_at": f"2026-12-21T10:{a}Z", "completed_at": f"2026-12-21T10:{b}Z"}
        draws = self.two_each("a") + [("ubuntu-22.04", 1, "b", "refused"), ("ubuntu-24.04", 2, "b", "refused")]
        steps = {("ubuntu-24.04", 2, "a"): [step("Trial p208-r4, part np4 (x)", "00:00", "00:07")]}
        code, out, summary, _, _ = self.verdict(draws, self.expect4, steps=steps)
        self.assertEqual(code, 3, out)
        self.assertIn("- COVERAGE: group b: 0 approved-CPU draw(s), 2 needed", summary)
        self.assertIn("| np4 | 1 | 7 | 7 | ubuntu-24.04 draw 2 |", summary)
        for part in ("env4", "npe4", "sel4", "hz4"):
            self.assertIn(f"| {part} | 0 | - | - | - |", summary)

    def test_a_battery_name_that_is_not_a_plain_name_fails(self):
        expect = dict(self.expect4, battery="p208 r4")
        code, out, _, _, _ = self.verdict(self.two_each(), expect)
        self.assertEqual(code, 1, out)
        self.assertIn("TRIAL_VERDICT_FAIL", out)


# ------------------------------------------------------------------------------------------------ the P2-08 run-4 lane: kits, driver, workflows
import collections  # noqa: E402

GEN_R4 =REPO / "tools" / "gen_p208_r4.py"
DRIVER_R3 = REPO / "drivers" / "ref_p208.m"
DRIVER_R4 = REPO / "drivers" / "ref_p208_r4.m"
P208R4 = REPO / "drivers" / "p208r4"
SELECT_R4_SHA256 = "e9ace0682bec7e34137459e9ea07fb0c237e35643d445fdb3816d743a2578379"   # @nim-spec-p208-15's clean-room file (R34 iv)
# Run 3's lane stays byte-identical to harness 14ae996 (R24, R32): drivers/ref_p208.m, drivers/p208/**, ref-p208.yml, trial-p208.yml and
# tools/gen_p208*.py (39 files); one digest over "path NUL sha256 LF" lines sorted by path.
RUN3_FILES_DIGEST = "3e5f6a131c0a0a3482f8c01c5505e7f4e6acb6399ed6870ce0348dbfc8c36510"
RUN3_DRIVER_SHA256 = "9c6c1bc66f301671b3e07f458ed4be7376cc60ae5641ef3fa75270ef208569de"


def run3_files():
    names = [p.relative_to(REPO).as_posix() for p in (REPO / "drivers" / "p208").rglob("*") if p.is_file()]
    names += ["drivers/ref_p208.m", ".github/workflows/ref-p208.yml", ".github/workflows/trial-p208.yml", "tools/gen_p208.py",
              "tools/gen_p208_conf.py", "tools/gen_p208_trial.py"]
    return sorted(names)


def matlab_functions(text):
    """{name: text} of the functions of a MATLAB file, each from its `function` line to the next one"""
    out = {}
    chunks = re.split(r"(?m)^(?=function )", text)
    for chunk in chunks[1:]:
        m = re.match(r"function\s+(?:\[[^\]]*\]\s*=\s*|\w+\s*=\s*)?(\w+)", chunk)
        out[m[1]] = chunk
    return out


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class P208R4FrozenAndDriverTest(unittest.TestCase):
    """drivers/ref_p208_r4.m is ref_p208.m plus the design's section 8 changes; run 3's lane and p208_select.m are untouched"""
    R3 = DRIVER_R3.read_text()
    R4 = DRIVER_R4.read_text()
    CHANGED = {"ref_p208", "set_arm", "reset_state", "collect_dir", "run_chain", "run_gc3"}
    NEW = {"ref_p208_r4", "raw_entry", "do_env4", "walk_fig", "fig_val", "sel_inputs"}

    def test_run3_lane_is_byte_identical_to_14ae996(self):
        h = hashlib.sha256()
        names = run3_files()
        self.assertEqual(len(names), 39)
        for n in names:
            h.update(f"{n}\0{sha(REPO / n)}\n".encode())
        self.assertEqual(h.hexdigest(), RUN3_FILES_DIGEST)
        self.assertEqual(sha(DRIVER_R3), RUN3_DRIVER_SHA256)

    def test_p208_select_is_the_clean_room_file(self):
        self.assertEqual(sha(P208R4 / "common" / "p208_select.m"), SELECT_R4_SHA256)
        self.assertEqual(sorted(p.name for p in (P208R4 / "common").iterdir()), ["p208_select.m"])

    def test_every_function_the_change_list_does_not_name_is_byte_identical(self):
        f3, f4 = matlab_functions(self.R3), matlab_functions(self.R4)
        self.assertEqual(set(f4) - set(f3), self.NEW)
        self.assertEqual(set(f3) - set(f4), {"ref_p208"})
        for name in sorted(set(f3) - self.CHANGED):
            self.assertEqual(f4[name], f3[name], name)

    def test_kit_and_parts(self):
        main = matlab_functions(self.R4)["ref_p208_r4"]
        self.assertIn("inName = 'p208_r4_in';", main)
        self.assertNotIn("'p208_in'", main)
        self.assertIn("case 'env4', do_env4(ctx);", main)
        self.assertIn("case {'np4', 'npe4', 'sel4', 'hz4'}", main)
        self.assertIn("otherwise, error('ref_p208_r4:part', 'unknown part %s', part);", main)
        self.assertIn("'wrapE', fullfile(here, 'p208r4', 'wrapE')", main)
        self.assertNotIn("fullfile(here, 'p208', 'wrapE')", main)

    def test_the_hook_runs_before_any_computation_in_arm_E_GC2_only(self):
        rc = matlab_functions(self.R4)["run_chain"]
        self.assertIn("selOn = strcmp(arm, 'E') && strcmp(kind, 'gc2');", rc)
        sel = rc.index("[labels2, idx] = p208_select(selLabels, selIn);")
        self.assertLess(rc.index("if selOn\n    [selLabels, selIn] = sel_inputs(jb);"), sel)
        self.assertLess(sel, rc.index("make_workspace(ctx, jb"))
        self.assertLess(sel, rc.index("call_group(ctx, jb"))
        self.assertEqual(rc.count("p208_select("), 1)
        self.assertIn("P208.sel = struct('labels', {labels2}, 'idx', {idx});", rc)
        self.assertIn("set_arm(ctx, arm, getf(jb, 'signed', 0), selOn);", rc)
        self.assertIn("reset_state(ctx);", rc[:sel])

    def test_R41_labels_are_the_kits_exact_character_rows_and_inSheet_follows_omit(self):
        si = matlab_functions(self.R4)["sel_inputs"]
        self.assertIn("labels = cell(1, nsub);", si)
        self.assertIn("if iscell(lb), labels{i} = lb{i}; else, labels{i} = sprintf('%g', lb(i)); end", si)
        self.assertIn("inSheet(i) = ~any(omit == i);", si)
        self.assertIn("if any(omit == i), continue; end", matlab_functions(self.R4)["make_workspace"])   # the sheet's own rule
        rc = matlab_functions(self.R4)["run_chain"]
        hook = rc[rc.index("if selOn\n    [selLabels"):rc.index("    P208.sel = struct(")]
        for bad in ("char", "strvcat", "strtrim", "deblank", "strjust", "cellstr", "string", "upper", "lower", "strip"):
            for text in (si, hook):
                self.assertNotRegex(text, rf"(?<![A-Za-z0-9_]){bad}\(", bad)

    def test_R42_only_moreThanTwoLabels_is_caught_and_gives_the_refusal_record(self):
        rc = matlab_functions(self.R4)["run_chain"]
        catch = rc[rc.index("    catch e\n"):rc.index("    P208.sel = struct(")]
        self.assertIn("if ~strcmp(e.identifier, 'GV:group:moreThanTwoLabels'), rethrow(e); end", catch)
        for line in ("rec.error = errs(e);", "rec.outputs.res = 0;", "rec.notes.counts = [P208.kNet P208.kMeas];",
                     "rec.notes.files_graphvars = {};", "rec.notes.files_group = {};", "emit(ctx.out, ctx.outDir, rec);", "return"):
            self.assertIn(line, catch)
        self.assertNotIn("call_group", catch)
        self.assertNotIn("fewerThanTwoLabels", self.R4)
        self.assertNotIn("badInput", self.R4)
        self.assertEqual(self.R4.count("catch e\n"), 1 + self.R3.count("catch e\n"))

    def test_idx_and_the_permutation_core_take_the_engines_positions(self):
        rc = matlab_functions(self.R4)["run_chain"]
        block = rc[rc.index("if selOn\n    % run 4, arm E"):]
        for line in ("rec.outputs.idx1 = double(P208.sel.idx{1}(:));", "rec.outputs.idx2 = double(P208.sel.idx{2}(:));",
                     "i1 = P208.sel.idx{1};", "i2 = P208.sel.idx{2};", "lab = P208.sel.labels;"):
            self.assertIn(line, block)
        self.assertLess(rc.index("i1 = P208.sel.idx{1};"), rc.index("run_np2(ctx, jb, wd, lab, i1, i2, algName);"))

    def test_set_arm_and_reset_state(self):
        f = matlab_functions(self.R4)
        self.assertIn("for d = {D.wrapE, D.gvcl, D.wrapsel}", f["set_arm"])
        self.assertIn("    if withSel, addpath(D.wrapsel); end", f["set_arm"])
        self.assertIn("P208.sel = []; P208.subjC = {}; P208.selUsed = {};", f["reset_state"])
        self.assertIn("set_arm(ctx, getf(jb, 'arm', 'G'), 0, false);", f["run_gc3"])

    def test_collect_dir_records_raw_bytes_of_non_mat_files(self):
        f = matlab_functions(self.R4)
        self.assertIn("if ~endsWith(d(k).name, '.mat')", f["collect_dir"])
        self.assertIn("u = fread(fid, Inf, '*uint8');", f["raw_entry"])
        self.assertIn("e.raw_hex = lower(reshape(dec2hex(u, 2)', 1, []));", f["raw_entry"])
        self.assertIn("if nbytes > 1048576", f["raw_entry"])

    def test_env4_tries_both_routes_and_records_failures(self):
        e = matlab_functions(self.R4)["do_env4"]
        self.assertIn("S = load(f, '-mat');", e)
        self.assertIn("h = openfig(f, 'new', 'invisible');", e)
        self.assertIn("fig.load_error = errs(err);", e)
        self.assertIn("fig.openfig_error = errs(err2);", e)
        self.assertIn("fig.openfig_note = 'no OpeningFcn run';", e)
        self.assertIn("rec = newrec(ctx.q.env4.id, 'env4');", e)

    def test_the_wrappers_are_the_run3_wrappers_plus_one_store_or_one_swap(self):
        for name in ("modularity_louvain_cOut_und", "modularity_cOut_und"):
            old = (REPO / "drivers" / "p208" / "wrap" / f"{name}.m").read_text().splitlines()
            new = (P208R4 / "wrapsel" / f"{name}.m").read_text().splitlines()
            self.assertIn(old[3], new)                                  # the same p208_call line
            self.assertIn("P208.subjC{end + 1} = varargout{1};", new)
        for algo in ("Louvain", "Newman"):
            old = (REPO / "drivers" / "p208" / "wrapE" / f"modularity_group_{algo}.m").read_text().splitlines()
            new = (P208R4 / "wrapE" / f"modularity_group_{algo}.m").read_text().splitlines()
            self.assertEqual(new[0], old[0])
            self.assertEqual(new[-2:], old[-2:])                        # the same p208_group_save call and end
            self.assertIn("Ci = p208_sel_cell(Ci, groups_label);", new)
        self.assertEqual(sorted(p.name for p in (P208R4 / "wrapE").iterdir()),
                         ["modularity_group_Louvain.m", "modularity_group_Newman.m", "p208_sel_cell.m"])


class P208R4KitTest(unittest.TestCase):
    """tools/gen_p208_r4.py (the real kit) and tools/gen_p208_r4_trial.py (the trial kit): deterministic, the design's jobs and records,
    R34 (i)'s nperm values, a trial twin for every real shape, and nothing shared with the real kits of runs 3 and 4"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = scratch_dir()
        root = pathlib.Path(cls._tmp.name)
        cls.real, cls.trial, cls.run3 = root / "real", root / "trial", root / "run3"
        assert run_py(GEN_R4, cls.real).returncode == 0
        assert run_py(GEN_R4_TRIAL, cls.trial).returncode == 0
        real_kits(cls.run3)
        cls.q = json.loads((cls.real / "p208_r4_in.json").read_text())
        cls.t = json.loads((cls.trial / "p208_r4_in.json").read_text())
        cls.gen = load_module("gen_p208_r4_trial_for_test", GEN_R4_TRIAL)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_both_generators_are_deterministic(self):
        with scratch_dir() as tmp:
            again = pathlib.Path(tmp)
            self.assertEqual(run_py(GEN_R4, again / "r").returncode, 0)
            self.assertEqual(run_py(GEN_R4_TRIAL, again / "t").returncode, 0)
            for name in ("p208_r4_in.json", "p208_r4_in.bin"):
                self.assertEqual((again / "r" / name).read_bytes(), (self.real / name).read_bytes(), name)
            for name in ("p208_r4_in.json", "p208_r4_in.bin", "TRIAL_EXPECT_R4.json"):
                self.assertEqual((again / "t" / name).read_bytes(), (self.trial / name).read_bytes(), name)
        self.assertEqual(sorted(p.name for p in self.real.iterdir()), ["p208_r4_in.bin", "p208_r4_in.json"])

    def test_the_real_kit_is_the_designs(self):
        self.assertEqual(self.q["J"], 20262208)
        self.assertEqual(self.q["env4"], {"id": "r4-env4-fig"})
        parts = collections.Counter(j["part"] for j in self.q["jobs"])
        self.assertEqual(parts, {"np4": 12, "npe4": 6, "sel4": 14, "hz4": 8})
        self.assertTrue(all(j["id"].startswith("r4-") for j in self.q["jobs"]))
        self.assertTrue(all(s.startswith("r4_") for s in self.q["sets"]))
        recs = self.gen.records(self.q)
        count = {p: sum(r["kind"] != "begin" for r in v.values()) for p, v in recs.items()}
        self.assertEqual(count, {"env4": 1, "np4": 26, "npe4": 12, "sel4": 26, "hz4": 17})           # 82 records (design section 0)
        self.assertEqual(sum(r.get("as_read", False) for v in recs.values() for r in v.values()), 13)
        nperm = {(j["kind"], j["np"]["nperm"]) for j in self.q["jobs"] if j["np"]}
        self.assertEqual({n for k, n in nperm if k == "gc2"}, {2, 4, 7, 9, 13, 40})
        self.assertEqual({n for k, n in nperm if k == "gc3"}, {4, 6})
        self.assertEqual({j["id"] for j in self.q["jobs"] if self.gen.refused(j)}, {"r4-sel-three-L-E", "r4-sel-three-N-E"})
        sel = {j["id"]: j for j in self.q["jobs"] if j["part"] == "sel4"}
        self.assertEqual(sel["r4-sel-miss-L-E"]["omit"], [3, 8])
        self.assertEqual(sel["r4-sel-missprefix-L-G"]["labels"], ["A"] * 6 + ["AB"] * 6)

    def test_the_trial_kit_keeps_R34_i(self):
        self.assertEqual(self.t["J"], 20268208)
        self.assertTrue(all(j["id"].startswith(T4) for j in self.t["jobs"]))
        self.assertTrue(all(s.startswith("tr4_") for s in self.t["sets"]))
        gc2 = {j["np"]["nperm"] for j in self.t["jobs"] if j["np"] and j["kind"] == "gc2"}
        gc3 = {j["np"]["nperm"] for j in self.t["jobs"] if j["np"] and j["kind"] == "gc3"}
        self.assertEqual(gc2, {3, 5, 8, 11})
        self.assertEqual(gc3, {5})
        real = {j["np"]["nperm"] for j in self.q["jobs"] if j["np"]}
        self.assertFalse((gc2 | gc3) & (real | {2, 4, 6}))
        self.assertTrue(all(9 <= s["n"] <= 13 for s in self.t["sets"].values()))

    @staticmethod
    def shape(jb):
        labels = [jb["labels"][i] for i in range(jb["nsub"]) if i + 1 not in set(jb.get("omit") or [])] if jb["labels"] else []
        distinct = sorted(set(map(repr, labels)))
        if any(not isinstance(x, str) for x in labels):
            cls = "numeric"
        elif len(distinct) > 2:
            cls = "three"
        elif len(distinct) == 2 and any(a != b and b.startswith(a) for a in set(labels) for b in set(labels)):
            cls = "prefix"
        else:
            cls = "two" if labels else "-"
        np_ = jb["np"] or {}
        thr = jb["thrType"] if sum(jb["thr"]) else 0
        return (jb["part"], jb["kind"], jb["arm"], jb["algo"], np_.get("core"), np_.get("doZh"), np_.get("doMInVIn"), cls,
                bool(jb.get("omit")), jb["hz"], thr)

    def test_every_real_job_shape_has_a_trial_twin(self):
        real = {self.shape(j) for j in self.q["jobs"]}
        trial = {self.shape(j) for j in self.t["jobs"]}
        self.assertEqual(real - trial, set())

    def test_no_input_is_shared_with_the_real_kits_of_runs_3_and_4(self):
        run = run_py(TRIAL_CHECK, "overlap", self.trial, self.real, self.run3)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertTrue(run.stdout.startswith("KIT_OVERLAP_NONE\n"), run.stdout)
        run = run_py(TRIAL_CHECK, "overlap", self.real, self.run3)
        self.assertEqual(run.returncode, 0, run.stdout)

    def test_trial_expect_covers_every_record_of_the_trial_kit(self):
        expect = json.loads((self.trial / "TRIAL_EXPECT_R4.json").read_text())
        self.assertEqual(expect["driver"], "drivers/ref_p208_r4.m")
        recs = self.gen.records(self.t)
        self.assertEqual({p: sorted(v) for p, v in expect["parts"].items()}, {p: sorted(v) for p, v in recs.items()})
        self.assertTrue(expect["parts"]["env4"][T4 + "env4-fig"]["as_read"])
        self.assertEqual(sum(1 for v in expect["parts"].values() for r in v.values() if r["kind"] != "begin"), 76)


class P208R4WorkflowShapeTest(unittest.TestCase):
    """ref-p208-r4.yml (R25: 2 groups x 2 OS x 10 draws) and trial-p208-r4.yml (2 x 2 x 6): the same steps and driver calls, other paths"""
    REAL = (WORKFLOWS / "ref-p208-r4.yml").read_text()
    TEXT = (WORKFLOWS / "trial-p208-r4.yml").read_text()
    PATHS = (("'cases/p208-r4'", "'cases/p208-r4-trial'"), ("'results/p208-r4'", "'results/p208-r4-trial'"))
    PARTS = [("env4", "a", 10), ("np4", "a", 90), ("npe4", "b", 45), ("sel4", "b", 45), ("hz4", "b", 45)]

    def test_the_driver_calls_are_the_registered_runs_on_the_trial_paths(self):
        real = TrialWorkflowShapeTest.battery_steps(self.REAL)
        trial = TrialWorkflowShapeTest.battery_steps(self.TEXT)
        self.assertEqual([(r[0], r[1], r[2]) for r in real], self.PARTS)
        self.assertEqual([(t[0], t[1]) for t in trial], [(p, g) for p, g, _ in self.PARTS])
        for r, t in zip(real, trial):
            command = r[3]
            self.assertIn(f"ref_p208_r4(fullfile(getenv('RUNNER_TEMP'),'bct','2019_03_03_BCT'), fullfile(getenv('RUNNER_TEMP'),'gv',"
                          f"'GraphVar_2.03a'), 'cases/p208-r4', 'results/p208-r4', '{r[0]}', fullfile(getenv('RUNNER_TEMP'),'p208logged'))",
                          command)
            for old, new in self.PATHS:
                command = command.replace(old, new)
            self.assertEqual(command, t[3], r[0])
            self.assertLessEqual(t[2], 15, t[0])
        self.assertIn('      - name: "Battery p208-r4, part env4 ', self.REAL)
        self.assertIn('      - name: "Trial p208-r4, part env4 ', self.TEXT)
        self.assertEqual(self.REAL.count("ref_p208_r4("), 5)
        self.assertEqual(self.TEXT.count("ref_p208_r4("), 5)
        self.assertNotIn("ref_p208(", self.REAL + self.TEXT)

    def test_matrix_and_job_caps(self):
        self.assertIn("os: [ubuntu-22.04, ubuntu-24.04]\n        draw: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]\n        group: [a, b]\n", self.REAL)
        self.assertIn("os: [ubuntu-22.04, ubuntu-24.04]\n        draw: [1, 2, 3, 4, 5, 6]\n        group: [a, b]\n", self.TEXT)
        for g in "ab":
            self.assertLess(sum(t for _, gg, t in self.PARTS if gg == g) + 30, 360)

    def test_same_environment_and_input_hashes(self):
        def top(text):
            return text.split("\njobs:\n")[0].split("\nenv:\n")[1]
        self.assertEqual(top(self.TEXT), top(self.REAL))
        self.assertEqual(top(self.REAL), top(TrialWorkflowShapeTest.REAL))
        for text in (self.REAL, self.TEXT):
            self.assertIn("products: Statistics_and_Machine_Learning_Toolbox", text)
            self.assertIn("find drivers/p208 drivers/p208r4 -type f | LC_ALL=C sort | xargs sha256sum", text)
        self.assertIn("sha256sum tools/gen_p208_r4.py tools/gen_p208.py tools/p208_make_logged.py drivers/ref_p208_r4.m", self.REAL)
        self.assertIn("sha256sum tools/gen_p208_r4_trial.py tools/p208_make_logged.py drivers/ref_p208_r4.m", self.TEXT)
        self.assertIn("python3 -I tools/gen_p208_r4.py cases/p208-r4\n", self.REAL)
        self.assertIn("python3 -I tools/gen_p208_r4_trial.py cases/p208-r4-trial\n", self.TEXT)

    def test_artifact_names(self):
        self.assertIn("name: p208-r4-${{ matrix.os }}-${{ matrix.draw }}-${{ matrix.group }}\n          path: results/p208-r4\n", self.REAL)
        self.assertIn("name: trial-draw-p208-r4-${{ matrix.os }}-${{ matrix.draw }}-${{ matrix.group }}-a${{ github.run_attempt }}", self.TEXT)
        self.assertIn("name: trial-p208-r4-${{ matrix.os }}-${{ matrix.draw }}-${{ matrix.group }}\n", self.TEXT)

    def test_the_trial_check_and_verdict_read_the_r4_expectation(self):
        self.assertIn('python3 -I tools/trial_check.py results/p208-r4-trial cases/p208-r4-trial/TRIAL_EXPECT_R4.json --group '
                      '"${{ matrix.group }}" | tee results/p208-r4-trial/trial_check.txt', self.TEXT)
        self.assertIn('python3 -I tools/trial_check.py fetch-list "$v/artifacts.jsonl" "$RUN" "$ATTEMPT" p208-r4 > "$v/fetch.txt"', self.TEXT)
        self.assertIn('python3 -I tools/gen_p208_r4_trial.py "$v/kit"', self.TEXT)
        self.assertIn('"$RUNNER_TEMP/verdict/kit/TRIAL_EXPECT_R4.json"', self.TEXT)
        body = "\n" + WorkflowTest.jobs(None, self.TEXT)["verdict"]
        self.assertIn("\n    needs: battery\n", body)
        self.assertIn("\n    if: ${{ always() }}\n", body)
        self.assertNotIn("trial", self.REAL.lower().replace("trial-p208-r4.yml has passed", ""))

    def test_the_groups_are_those_of_trial_expect(self):
        groups = {}
        for part, group, _, _ in TrialWorkflowShapeTest.battery_steps(self.TEXT):
            groups.setdefault(group, []).append(part)
        self.assertEqual(groups, load_module("gen_p208_r4_trial_for_groups", GEN_R4_TRIAL).GROUPS)

    def test_every_trial_step_after_the_cpu_guard_is_skipped_on_refusal(self):
        body = WorkflowTest.jobs(None, self.TEXT)["battery"]
        steps = re.split(r"\n      - ", body.split("\n    steps:\n", 1)[1])
        cpu = [i for i, s in enumerate(steps) if s.startswith("id: cpu\n")]
        self.assertEqual(len(cpu), 1)
        for step in steps[cpu[0] + 1:-1]:
            cond = re.search(r"\n        if: \$\{\{ (.*) \}\}\n", "\n" + step)
            self.assertTrue(cond and TrialWorkflowShapeTest.APPROVED in cond.group(1), step.splitlines()[0])
        self.assertIn("if: ${{ always() && steps.cpu.outputs.approved != '' }}", steps[-1])


# ------------------------------------------------------------------------------------------------ the P2-08 run-5 lane: trial_check (R80)
GEN_RUN5 = REPO / "tools" / "gen_p208_run5.py"
GEN_RUN5_TRIAL = REPO / "tools" / "gen_p208_run5_trial.py"
DRIVER_RUN5 = REPO / "drivers" / "ref_p208_run5.m"
P208RUN5 = REPO / "drivers" / "p208run5"
T5 = "trl5-"
RUN5_DRAW = "trial-draw-p208-run5-"


class TrialKitRun5Base(TrialKitR4Base):
    """The run-5 trial kit (tools/gen_p208_run5_trial.py) generated once, besides the run-3 and run-4 trial kits of the bases.
    table5: the expectations as committed (the outcome table trial 1 set). expect5: the same kit with an empty outcome table, as before
    trial 1, for the tests of any_error itself: every open outcome is any_error there."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.kit5 = pathlib.Path(cls._tmp.name) / "trial5"
        run = run_py(GEN_RUN5_TRIAL, cls.kit5)
        assert run.returncode == 0, run.stderr
        cls.table5 = json.loads((cls.kit5 / "TRIAL_EXPECT_RUN5.json").read_text())
        cls.q5 = json.loads((cls.kit5 / "p208_run5_in.json").read_text())
        gen = load_module("gen_p208_run5_trial_open_table", GEN_RUN5_TRIAL)
        gen.EXPECT_ERROR_RUN5, gen.EXPECT_STOP_RUN5, gen.EXPECT_NESTED_RUN5 = {}, set(), {}
        cls.expect5 = json.loads(json.dumps(gen.expected(cls.q5)))


class TrialCheckRun5Test(TrialKitRun5Base):
    """tools/trial_check.py RESULTS TRIAL_EXPECT_RUN5.json --group G: any_error, may_fail and the new notes, and the older lanes as before"""
    ENV = T5 + "env5-start"
    LAB = T5 + "lab-12-4-G"
    B1 = T5 + "rz-b1-L-n8-v1-G"
    GV_ERROR = {"identifier": "MATLAB:load:couldNotReadFile", "message": "m", "top": "GraphVar_GroupCommunity_Plot_HZ:62"}

    def check(self, records, group, expect=None, step=None, raw=None):
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            write_records(tmp / "res", records)
            if step is not None:
                (tmp / "res" / "env5_step.txt").write_text(step + "\n")
            for name, text in (raw or {}).items():
                (tmp / "res" / name).write_text(text)
            path = tmp / "expect.json"
            path.write_text(json.dumps(expect or self.expect5))
            run = run_py(TRIAL_CHECK, tmp / "res", path, "--group", group)
            return run.returncode, run.stdout

    def find(self, rec, case):
        return [r for lines in rec.values() for r in lines if r["case"] == case][0]

    def drop(self, rec, *cases):
        for part in rec:
            rec[part] = [r for r in rec[part] if r["case"] not in cases]

    def test_a_complete_run5_trial_passes_in_both_groups(self):
        self.assertEqual(self.expect5["battery"], "p208-run5")
        self.assertEqual(self.expect5["groups"], {"a": ["rz5", "env5"], "b": ["lab5", "md5"]})
        for group, n in (("a", 5), ("b", 18)):
            code, out = self.check(good_records(self.expect5, group), group, step="outcome=success seconds=41")
            self.assertEqual(code, 0, out)
            self.assertTrue(out.startswith(f"TRIAL_CHECK_PASS group={group}\n"), out)
            self.assertIn(f"\nANY_ERROR_SPECS {n}\n", out)
        code, out = self.check(good_records(self.expect5, "a"), "a", step="outcome=success seconds=41")
        self.assertIn("\nENV5_OK (outcome=success seconds=41)\n", out)
        self.assertIn(f"- env5: {self.ENV}: none\n", out)

    def test_the_table_of_trial_1_leaves_only_env5_open(self):
        """run 50951324076: 22 of the 23 open outcomes are exact in the committed table; the real run needs any_error on env5 only"""
        specs = {c: s for p in self.table5["parts"].values() for c, s in p.items()}
        self.assertEqual([c for c, s in specs.items() if s.get("any_error")], [self.ENV])
        hz = {"identifier": "MATLAB:load:couldNotReadFile", "top": "GraphVar_GroupCommunity_Plot_HZ:62"}
        want = {T5 + f"lab-{x}-G-hz": hz for x in ("0-m0-4", "2-2p0000003", "3em6-5", "m2p5-6", "12-4", "400-5", "inf-4")}
        want[T5 + "rz-b1-L-n8-v1-G-np1"] = {"identifier": "MATLAB:unassignedOutputs", "top": "p208_call:25"}
        want[T5 + "rz-b1-L-g1000-n3-v0-G"] = {"identifier": "MATLAB:unassignedOutputs", "top": "p208_call:61"}
        self.assertEqual({c: s["error"] for c, s in specs.items() if s["error"] is not None}, want)
        self.assertFalse([c for c, s in specs.items() if "nested" in s])
        self.assertEqual(set(specs), {c for p in self.expect5["parts"].values() for c in p})          # no case comes or goes with the table
        for group, n in (("a", 1), ("b", 0)):
            code, out = self.check(good_records(self.table5, group), group, self.table5, step="outcome=success seconds=7")
            self.assertEqual(code, 0, out)
            self.assertIn(f"\nANY_ERROR_SPECS {n}\n", out)
        rec = good_records(self.table5, "b")                          # an outcome the table names is binding
        del self.find(rec, self.LAB + "-hz")["error"]
        self.assertEqual(self.check(rec, "b", self.table5)[0], 1)
        rec = good_records(self.table5, "b")
        self.find(rec, T5 + "lab-nan-4-G-hz")["error"] = dict(self.GV_ERROR)
        self.assertEqual(self.check(rec, "b", self.table5)[0], 1)

    def test_any_error_is_only_on_the_as_read_records_the_ruling_names(self):
        marked = {c for p in self.expect5["parts"].values() for c, s in p.items() if s.get("any_error")}
        want = {self.ENV}
        for jb in self.q5["jobs"]:
            if jb["arm"] == "G" and jb["part"] == "lab5":
                want |= {jb["id"], jb["id"] + "-hz"}
            if jb["arm"] == "G" and "-rz-b1-" in jb["id"]:
                want |= {jb["id"], jb["id"] + "-np1"}
        self.assertEqual(marked, want)
        self.assertEqual(len(marked), 23)
        for p in self.expect5["parts"].values():
            for c, s in p.items():
                if s.get("any_error"):
                    self.assertTrue(s["as_read"], c)
                    self.assertIsNone(s["error"], c)
        for older in (self.expect, self.expect4):
            self.assertNotIn("harness_code", older)
            for p in older["parts"].values():
                self.assertFalse([c for c, s in p.items() if "any_error" in s or "may_fail" in s])

    def test_a_graphvar_error_is_allowed_and_listed_and_its_followers_may_be_absent(self):
        rec = good_records(self.expect5, "b")
        self.find(rec, self.LAB + "-hz")["error"] = dict(self.GV_ERROR)
        code, out = self.check(rec, "b")
        self.assertEqual(code, 0, out)
        self.assertIn(f"- lab5: {self.LAB}-hz: MATLAB:load:couldNotReadFile at GraphVar_GroupCommunity_Plot_HZ:62\n", out)
        rec = good_records(self.expect5, "b")
        self.find(rec, self.LAB)["error"] = {"identifier": "", "message": "m", "top": "GroupCommunity:318"}
        self.drop(rec, self.LAB + "-hz-begin", self.LAB + "-hz")
        code, out = self.check(rec, "b")
        self.assertEqual(code, 0, out)
        self.assertIn(f"- lab5: {self.LAB}: (no identifier) at GroupCommunity:318\n", out)
        self.assertIn(f"- lab5: {self.LAB}-hz: no record\n", out)
        del self.find(rec, self.LAB)["error"]                        # absent followers without an error of the job stay a problem
        code, out = self.check(rec, "b")
        self.assertEqual(code, 1, out)
        self.assertIn(f"- lab5: {self.LAB}-hz: no record\n", out)
        rec = good_records(self.expect5, "a")
        self.find(rec, self.B1 + "-np1")["error"] = {"identifier": "MATLAB:x:y", "message": "m", "top": "GroupCommunity_nonpar_Q:90"}
        code, out = self.check(rec, "a")
        self.assertEqual(code, 0, out)

    def test_a_harness_error_is_never_allowed(self):
        tops = {"P208 identifier": {"identifier": "P208:wrapE:call", "message": "m", "top": "GroupCommunity:10"},
                "driver function": {"identifier": "MATLAB:x:y", "message": "m", "top": "hz_call:905"},
                "driver main": {"identifier": "MATLAB:x:y", "message": "m", "top": "ref_p208_run5:70"},
                "anonymous in a driver function": {"identifier": "MATLAB:x:y", "message": "m", "top": "one_text/@(v)f(v):4"},
                "run-5 common": {"identifier": "MATLAB:x:y", "message": "m", "top": "p208_num_text:26"},
                "pinned function": {"identifier": "MATLAB:x:y", "message": "m", "top": "p208_select_num:41"},
                "no top frame": {"identifier": "MATLAB:x:y", "message": "m"}}
        for why, error in tops.items():
            for group, part, case in (("b", "lab5", self.LAB), ("a", "rz5", self.B1), ("a", "env5", self.ENV)):
                rec = good_records(self.expect5, group)
                self.find(rec, case)["error"] = dict(error)
                code, out = self.check(rec, group)
                self.assertEqual(code, 1, f"{why} {case}\n{out}")
                self.assertRegex(out, rf"(?m)^- {part}: {re.escape(case)}: harness error ", why)
        rec = good_records(self.expect5, "a")
        self.find(rec, self.ENV)["notes"]["fig"] = {"start_error": {"identifier": "MATLAB:UndefinedFunction", "message": "m",
                                                                    "top": "do_env5:381"}}
        self.assertEqual(self.check(rec, "a")[0], 1)

    def test_any_error_without_as_read_or_beside_an_exact_error_is_a_problem(self):
        for change in ({"as_read": False}, {"error": dict(self.GV_ERROR)}):
            expect = json.loads(json.dumps(self.expect5))
            expect["parts"]["lab5"][self.LAB].update(change)
            rec = good_records(self.expect5, "b")
            self.find(rec, self.LAB)["error"] = dict(self.GV_ERROR)
            code, out = self.check(rec, "b", expect)
            self.assertEqual(code, 1, out)
            self.assertIn("any_error is only for a record marked as_read without an exact expected error", out)

    def test_an_as_read_record_without_any_error_still_needs_its_exact_outcome(self):
        rec = good_records(self.expect5, "b")
        self.find(rec, T5 + "md-gc1-N-hz")["error"] = dict(self.GV_ERROR)
        code, out = self.check(rec, "b")
        self.assertEqual(code, 1, out)
        rec = good_records(self.expect5, "b")
        self.find(rec, T5 + "lab-12-4-E")["error"] = dict(self.GV_ERROR)
        self.assertEqual(self.check(rec, "b")[0], 1)

    def test_a_missing_or_failed_env5_does_not_decide(self):
        rec = good_records(self.expect5, "a")
        del rec["env5"]                                              # the step was killed: no file at all
        code, out = self.check(rec, "a", step="outcome=failure seconds=1200")
        self.assertEqual(code, 0, out)
        self.assertIn("\nENV5_NO_RECORD (outcome=failure seconds=1200)\n", out)
        code, out = self.check(rec, "a", raw={"p208_env5.jsonl": '{"case": "trl5-env5-st'})        # killed while writing
        self.assertEqual(code, 0, out)
        self.assertIn("\nENV5_NO_RECORD (step outcome not recorded)\n", out)
        rec = good_records(self.expect5, "a")
        self.find(rec, self.ENV)["notes"]["fig"] = {"start_error": {"identifier": "MATLAB:hg:x", "message": "m", "top": "GraphVar:88"}}
        code, out = self.check(rec, "a", step="outcome=success seconds=9")
        self.assertEqual(code, 0, out)
        self.assertIn("\nENV5_ERROR_RECORDED (outcome=success seconds=9)\n", out)
        self.assertIn(f"- env5: {self.ENV}: MATLAB:hg:x at GraphVar:88\n", out)
        rec = good_records(self.expect5, "a")
        self.drop(rec, T5 + "rz-L-n3-v1-eq-E-np1")                   # any other missing record still decides
        self.assertEqual(self.check(rec, "a")[0], 1)
        rec = good_records(self.expect5, "a")
        rec["env5"].append({"case": T5 + "other", "part": "env5", "outputs": {}, "notes": {}})
        self.assertEqual(self.check(rec, "a")[0], 1)

    def test_label_hex_and_e_names_are_not_nested_faults(self):
        rec = good_records(self.expect5, "b")
        job = self.find(rec, T5 + "lab-0-m0-4-E")
        job["notes"]["label_hex"] = ["0000000000000000", "8000000000000000", []]
        job["notes"]["e_names"] = [{"group": 1, "name": "0", "gv_class": "char", "gv_codes": 0},
                                   {"group": 2, "name": "4", "gv_class": "char", "gv_codes": 4}]
        code, out = self.check(rec, "b")
        self.assertEqual(code, 0, out)

    def test_the_outcome_table_replaces_any_error_by_the_exact_outcome(self):
        gen = load_module("gen_p208_run5_trial_for_table", GEN_RUN5_TRIAL)
        hz = self.LAB + "-hz"
        error = {"identifier": "MATLAB:load:couldNotReadFile", "top": "GraphVar_GroupCommunity_Plot_HZ:62"}
        parts = gen.records(self.q5, {self.LAB: None, hz: error}, {T5 + "lab-nan-4-G"})
        lab = parts["lab5"]
        for case, want in ((self.LAB, None), (hz, error)):
            self.assertEqual(lab[case]["error"], want)
            self.assertNotIn("any_error", lab[case])
            self.assertTrue(lab[case]["as_read"])
        self.assertNotIn("optional_if_error_of", lab[hz])
        self.assertIn(T5 + "lab-nan-4-G", lab)
        self.assertNotIn(T5 + "lab-nan-4-G-hz", lab)
        known = {c: None for c in gen.any_error_cases(self.q5) if c != self.ENV}
        left = [c for p in gen.records(self.q5, known).values() for c, s in p.items() if s.get("any_error")]
        self.assertEqual(left, [self.ENV])

    def test_the_older_lanes_print_none_of_the_new_lines(self):
        for expect, groups in ((self.expect, "abcd"), (self.expect4, "ab")):
            for group in groups:
                code, out = self.check(good_records(expect, group), group, expect)
                self.assertEqual(code, 0, out)
                self.assertNotIn("ANY_ERROR_SPECS", out)
                self.assertNotRegex(out, "(?m)^ENV")


class TrialVerdictRun5Test(TrialKitRun5Base):
    """tools/trial_check.py verdict on the run-5 lane: battery p208-run5, the env5 lines, and env5 left out of the identical-outputs check"""
    RUN, SHA = "5353", "d" * 40

    def verdict(self, expect, env5=("5" * 64, "5" * 64), rz5=("9" * 64, "9" * 64), status="ENV5_OK (outcome=success seconds=41)"):
        """two approved draws per group; env5 and rz5: the sha256 of the part's file in each group-a draw (None: no file)"""
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            zips = tmp / "zips"
            zips.mkdir()
            jobs, listing = [], []
            for number, (g, d) in enumerate([(g, d) for g in "ab" for d in (0, 1)], 1):
                o = "ubuntu-24.04"
                jobs.append({"name": f"battery ({o}, {d + 1}, {g})", "conclusion": "success", "steps": []})
                lines = [(env5[d], "p208_env5.jsonl"), (rz5[d], "p208_rz5.jsonl")] if g == "a" else [("7" * 64, "p208_lab5.jsonl")]
                members = {"cpu.txt": "CPU approved: AMD EPYC 7763 64-Core Processor\n", "gate/gate_open.txt": "GRAPH_GATE_OPEN_OK\n",
                           "gate/gate_close.txt": "GRAPH_GATE_PASS\n",
                           "trial_check.txt": f"TRIAL_CHECK_PASS group={g}\n\n" + (status + "\n" if g == "a" else ""),
                           "outputs_sha256.txt": "".join(f"{h}  {n}\n" for h, n in lines if h) + "2" * 64 + " blobs (concatenated)\n"}
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                    for member, text in members.items():
                        archive.writestr(member, text)
                name = f"{RUN5_DRAW}{o}-{d + 1}-{g}-a1"
                (zips / f"{name}.zip").write_bytes(buffer.getvalue())
                listing.append({"id": number, "name": name, "expired": False,
                                "digest": "sha256:" + hashlib.sha256(buffer.getvalue()).hexdigest(),
                                "workflow_run": {"id": int(self.RUN), "head_sha": self.SHA}})
            (tmp / "jobs.jsonl").write_text("".join(json.dumps(j) + "\n" for j in jobs))
            (tmp / "artifacts.jsonl").write_text("".join(json.dumps(a) + "\n" for a in listing))
            (tmp / "expect.json").write_text(json.dumps(expect))
            env = {k: v for k, v in os.environ.items() if k != "GITHUB_STEP_SUMMARY"}
            run = run_py(TRIAL_CHECK, "verdict", tmp / "jobs.jsonl", tmp / "artifacts.jsonl", zips, self.RUN, "1", self.SHA, "success",
                         tmp / "expect.json", env=env)
            return run.returncode, run.stdout

    def test_the_lane_passes_and_shows_the_env5_lines(self):
        code, out = self.verdict(self.expect5)
        self.assertEqual(code, 0, out)
        self.assertTrue(out.rstrip().endswith("TRIAL_VERDICT_PASS"), out)
        self.assertIn("## P2-08 trial verdict (p208-run5)", out)
        self.assertIn("ANY_ERROR_SPECS 23 ", out)
        code, out = self.verdict(self.table5)
        self.assertEqual(code, 0, out)
        self.assertIn("ANY_ERROR_SPECS 1 ", out)
        self.assertEqual(out.count(": ENV5_OK (outcome=success seconds=41)"), 2)

    def test_env5_that_differs_or_is_absent_does_not_decide_but_any_other_part_does(self):
        self.assertEqual(self.verdict(self.expect5, env5=("5" * 64, "6" * 64))[0], 0)
        self.assertEqual(self.verdict(self.expect5, env5=("5" * 64, None))[0], 0)
        code, out = self.verdict(self.expect5, rz5=("9" * 64, "8" * 64))
        self.assertEqual(code, 1, out)
        self.assertIn("p208_rz5.jsonl", out)
        strict = json.loads(json.dumps(self.expect5))
        del strict["parts"]["env5"][T5 + "env5-start"]["may_fail"]
        self.assertEqual(self.verdict(strict, env5=("5" * 64, "6" * 64))[0], 1)


# ------------------------------------------------------------------------------------------------ the P2-08 run-5 lane: kits, driver, workflows
import ast  # noqa: E402
import struct  # noqa: E402

RUN5_PINNED = {   # byte copies of the files pinned before the first trial (the kit generator and the two clean-room label functions)
    "tools/gen_p208_run5.py": "4bbd8eb95a0dbc778b4a5890785a2aecb717f9dd98b27c51e6b9776abc9f060c",
    "drivers/p208run5/common/p208_label_name.m": "3eac1fdfc8c78da481cc3af7633e1e039a1de4f420c11ca5a4fafb52b0da8322",
    "drivers/p208run5/common/p208_select_num.m": "ba2be3464d3c448034c977ae4d5e2aa63ecbc1b432451e381125f70ad4dd1b82",
    "drivers/p208/common/p208_core_perm.m": "ce41c3e2ce0ce246232df9d9e66ee80239329eb4978b98b46c54fb42a29950d9"}
RUN5_KIT = {"p208_run5_in.json": "ed88c13fedec63f62f18ce889a62372de672e6594a461c17a948cfec5a0e8808",
            "p208_run5_in.bin": "6d6b1f0a068686752144b2788b158527506c296d5fae296257eb238207438d14"}
# Run 4's lane stays byte-identical to harness d6d75af1: its driver, drivers/p208r4/**, two workflows and two generators, one digest as run 3's
RUN4_FILES_DIGEST = "c634640ac6b9cad7d114dba860446339797efe93041e0a7e8342b9603fa435e7"


def run4_files():
    names = [p.relative_to(REPO).as_posix() for p in P208R4.rglob("*") if p.is_file()]
    names += ["drivers/ref_p208_r4.m", ".github/workflows/ref-p208-r4.yml", ".github/workflows/trial-p208-r4.yml", "tools/gen_p208_r4.py",
              "tools/gen_p208_r4_trial.py"]
    return sorted(names)


class P208Run5FrozenAndDriverTest(unittest.TestCase):
    """drivers/ref_p208_run5.m is ref_p208_r4.m plus the design's section 7 changes; run 4's lane and the pinned files are untouched"""
    R4 = DRIVER_R4.read_text()
    R5 = DRIVER_RUN5.read_text()
    CHANGED = {"ref_p208_r4", "set_arm", "reset_state", "make_workspace", "run_chain", "sel_inputs", "lab_text", "run_gc3"}
    NEW = {"ref_p208_run5", "do_env5", "env5_controls", "env5_val", "env5_large", "is_1000", "label_bits", "one_text", "load_only"}

    def test_run4_lane_is_byte_identical_to_d6d75af1(self):
        h = hashlib.sha256()
        for n in run4_files():
            h.update(f"{n}\0{sha(REPO / n)}\n".encode())
        self.assertEqual(h.hexdigest(), RUN4_FILES_DIGEST)

    def test_the_pinned_files_are_byte_copies(self):
        for name, want in RUN5_PINNED.items():
            self.assertEqual(sha(REPO / name), want, name)
        self.assertEqual(sorted(p.relative_to(P208RUN5).as_posix() for p in P208RUN5.rglob("*") if p.is_file()),
                         ["common/p208_label_name.m", "common/p208_num_text.m", "common/p208_select_num.m", "wrapE/modularity_group_Louvain.m",
                          "wrapE/modularity_group_Newman.m", "wrapE/p208_sel_cell.m"])

    def test_every_function_the_change_list_does_not_name_is_byte_identical(self):
        f4, f5 = matlab_functions(self.R4), matlab_functions(self.R5)
        self.assertEqual(set(f5) - set(f4), self.NEW)
        self.assertEqual(set(f4) - set(f5), {"ref_p208_r4"})
        for name in sorted(set(f4) - self.CHANGED):
            old, new = f4[name], f5[name]
            if name in ("fig_val", "load_one"):                      # a new function stands before the heading that followed these two
                old, new = (t.split("\n% ----")[0].rstrip("\n") for t in (old, new))
            self.assertEqual(new, old, name)

    def test_kit_parts_and_paths(self):
        main = matlab_functions(self.R5)["ref_p208_run5"]
        self.assertIn("inName = 'p208_run5_in';", main)
        self.assertIn("case 'env5', do_env5(ctx);", main)
        self.assertIn("case {'rz5', 'lab5', 'md5'}", main)
        self.assertIn("otherwise, error('ref_p208_run5:part', 'unknown part %s', part);", main)
        self.assertIn("'wrapE', fullfile(here, 'p208run5', 'wrapE')", main)
        self.assertIn("'common5', fullfile(here, 'p208run5', 'common')", main)
        self.assertIn("addpath(D.common, D.stubs, D.wrap, D.wrapN, D.common4, D.common5);", main)
        self.assertIn("P208.e_names = {}; P208.e_calls = 0;", matlab_functions(self.R5)["reset_state"])

    def test_no_label_is_written_with_the_short_general_format(self):
        self.assertNotIn("%g", self.R5)
        f = matlab_functions(self.R5)
        self.assertIn("if lnum(i), l = p208_num_text(lx(i)); elseif iscell(lb), l = lb{i};", f["make_workspace"])
        self.assertIn("p208_num_text", f["sel_inputs"])
        self.assertIn("p208_num_text", f["one_text"])

    def test_labels_come_from_the_kits_bits_and_are_checked_first(self):
        f = matlab_functions(self.R5)
        self.assertIn("x(i) = hex2num(hx{i});", f["label_bits"])
        self.assertIn("if typecast(x(i), 'uint64') ~= u", f["label_bits"])
        self.assertEqual(f["label_bits"].count("error('P208:kit:labelBits'"), 4)
        rc = f["run_chain"]
        first = rc.index("[lx, lnum] = label_bits(jb);")
        for later in ("p208_select_num(", "p208_select(", "make_workspace(", "call_group("):
            self.assertLess(first, rc.index(later), later)
        self.assertIn("rec.notes.label_hex = reshape(jb.labels_hex, 1, []);", rc)

    def test_the_numeric_selection_is_for_arm_E_GC2_jobs_with_only_numeric_labels(self):
        rc = matlab_functions(self.R5)["run_chain"]
        self.assertIn("numOn = selOn && all(lnum);", rc)
        self.assertIn("[g1, g2, v1, v2] = p208_select_num(lx, selIn);", rc)
        self.assertIn("labels2 = {p208_label_name(v1), p208_label_name(v2)};", rc)
        self.assertIn("            [labels2, idx] = p208_select(selLabels, selIn);", rc)
        self.assertIn("if numOn, P208.sel.values = [v1 v2]; end", rc)
        self.assertIn("if ~strcmp(e.identifier, 'GV:group:moreThanTwoLabels'), rethrow(e); end", rc)

    def test_the_gc3_core_E_branch_calls_the_existing_core_on_exactly_one_file_per_group(self):
        f = matlab_functions(self.R5)
        branch = f["run_gc3"].split("    % run 5, core E", 1)[1]
        self.assertIn("A1 = load_only(gvd{1}, pat, 1);", branch)
        self.assertIn("A2 = load_only(gvd{2}, pat, 2);", branch)
        self.assertIn("S = p208_core_perm(reshape(A1.Result, 1, []), reshape(A2.Result, 1, []), np.nperm,", branch)
        self.assertIn("np.doZh, np.doMInVIn, q_vals{1}.Result, q_vals{2}.Result, hz, c_vals{1}.Result, c_vals{2}.Result);", branch)
        self.assertIn("recn.outputs.(['core_' fnm{k}]) = S.(fnm{k});", branch)
        self.assertIn("if numel(f) ~= 1\n    error('P208:gc3:cOutFiles', 'group %d: %d files match", f["load_only"])

    def test_env5_writes_its_one_record_before_a_teardown_with_delete(self):
        e = matlab_functions(self.R5)["do_env5"]
        self.assertEqual(e.count("emit(ctx.out, ctx.outDir, rec);"), 1)
        self.assertLess(e.index("cd(pw);"), e.index("emit("))        # the results folder is a relative path
        self.assertLess(e.index("emit("), e.index("delete(h(k))"))
        code = "\n".join(line.split("%")[0] for line in e.splitlines())
        self.assertNotRegex(code, r"(?<!f)close\(")
        self.assertIn("fig.start_error = errs(err);", e)
        self.assertIn("fig.start_note = 'OpeningFcn run';", e)
        self.assertIn("'p208_env5_teardown.txt'", e)

    def test_the_naming_hook(self):
        cell = (P208RUN5 / "wrapE" / "p208_sel_cell.m").read_text()
        self.assertIn("P208.e_calls = P208.e_calls + 1;", cell)
        self.assertIn("if g > numel(P208.sel.values)\n        error('P208:wrapE:call'", cell)
        self.assertIn("name = p208_label_name(P208.sel.values(g));", cell)
        self.assertIn("    g = find(strcmp(P208.sel.labels, groups_label));", cell)
        old = (P208R4 / "wrapE" / "p208_sel_cell.m").read_text()
        self.assertEqual(cell.split("passed = numel(Ci);", 1)[1].replace("'label', name", "'label', groups_label"),
                         old.split("passed = numel(Ci);", 1)[1])
        for algo in ("Louvain", "Newman"):
            old = (P208R4 / "wrapE" / f"modularity_group_{algo}.m").read_text().splitlines()
            new = (P208RUN5 / "wrapE" / f"modularity_group_{algo}.m").read_text().splitlines()
            self.assertEqual([new[0]] + new[3:5] + new[6:], [old[0]] + old[3:5] + old[6:])
            self.assertEqual(new[5], "[Ci, groups_label] = p208_sel_cell(Ci, groups_label);")


class P208Run5KitTest(unittest.TestCase):
    """tools/gen_p208_run5.py (the pinned real kit) and tools/gen_p208_run5_trial.py (the trial kit)"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = scratch_dir()
        root = pathlib.Path(cls._tmp.name)
        cls.real, cls.trial, cls.run4, cls.run3 = root / "real", root / "trial", root / "run4", root / "run3"
        assert run_py(GEN_RUN5, cls.real).returncode == 0
        assert run_py(GEN_RUN5_TRIAL, cls.trial).returncode == 0
        assert run_py(GEN_R4, cls.run4).returncode == 0
        real_kits(cls.run3)
        cls.q = json.loads((cls.real / "p208_run5_in.json").read_text())
        cls.t = json.loads((cls.trial / "p208_run5_in.json").read_text())
        cls.gen = load_module("gen_p208_run5_trial_for_test", GEN_RUN5_TRIAL)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_the_real_kit_is_the_pinned_one(self):
        self.assertEqual({p.name: sha(p) for p in self.real.iterdir()}, RUN5_KIT)
        self.assertEqual(len(self.q["jobs"]), 50)
        self.assertEqual(self.q["env5"], {"id": "run5-env5-start"})

    def test_the_trial_generator_is_deterministic(self):
        with scratch_dir() as tmp:
            self.assertEqual(run_py(GEN_RUN5_TRIAL, pathlib.Path(tmp) / "t").returncode, 0)
            for name in ("p208_run5_in.json", "p208_run5_in.bin", "TRIAL_EXPECT_RUN5.json"):
                self.assertEqual((pathlib.Path(tmp) / "t" / name).read_bytes(), (self.trial / name).read_bytes(), name)

    def test_no_bare_nan_or_infinity_token(self):
        def refuse(token):
            raise ValueError(token)
        for folder in (self.real, self.trial):
            json.loads((folder / "p208_run5_in.json").read_text(), parse_constant=refuse)

    def test_numeric_labels_are_text_and_bits_that_agree(self):
        texts = {}
        for q in (self.q, self.t):
            for jb in q["jobs"]:
                self.assertTrue(all(isinstance(x, str) for x in jb["labels"]), jb["id"])
                self.assertEqual("labels_hex" in jb, jb["part"] == "lab5", jb["id"])
                for text, bits in zip(jb["labels"], jb.get("labels_hex", [])):
                    if bits is None:
                        self.assertIn(text, ("a", "b"))
                        continue
                    self.assertRegex(bits, "^[0-9a-f]{16}$")
                    x = struct.unpack(">d", bytes.fromhex(bits))[0]
                    self.assertNotRegex(text, "[eE+]")
                    self.assertEqual(struct.pack(">d", float(text)).hex(), bits, text)
                    self.assertEqual(self.num_text_steps(x), text)
                    texts[text] = bits
        for text in ("-0", "1.0000001", "0.0000001", "NaN", "Inf", "2.0000003", "0.000003", "-2.5"):
            self.assertIn(text, texts)

    @staticmethod
    def num_text_steps(x):
        """the digit steps of drivers/p208run5/common/p208_num_text.m"""
        if x != x:
            return "NaN"
        sign, a = "-" if math.copysign(1, x) < 0 else "", abs(x)
        if a == math.inf:
            return sign + "Inf"
        if a == 0:
            return sign + "0"
        for nd in range(1, 18):
            t = "%.*e" % (nd - 1, a)
            if float(t) == a:
                break
        digits, ex = t.split("e")
        digits, ex = digits.replace(".", "").rstrip("0"), int(ex)
        if ex < 0:
            return sign + "0." + "0" * (-ex - 1) + digits
        if len(digits) <= ex + 1:
            return sign + digits + "0" * (ex + 1 - len(digits))
        return sign + digits[:ex + 1] + "." + digits[ex + 1:]

    def test_the_records_are_the_designs(self):
        for q, count, as_read in ((self.q, {"rz5": 52, "env5": 1, "lab5": 24, "md5": 24}, 34),
                                  (self.t, {"rz5": 36, "env5": 1, "lab5": 24, "md5": 14}, 29)):
            recs = self.gen.records(q)
            self.assertEqual({p: sum(r["kind"] != "begin" for r in v.values()) for p, v in recs.items()}, count)
            self.assertEqual(sum(r.get("as_read", False) for v in recs.values() for r in v.values()), as_read)

    @staticmethod
    def record_kinds(q, recs):
        """{(part, job kind, arm, record suffix)} of a kit's records"""
        jobs = {j["id"]: j for j in q["jobs"]}
        out = set()
        for part, cases in recs.items():
            for case, r in cases.items():
                if r["kind"] == "begin" or part == "env5":
                    continue
                m = re.fullmatch(r"(.+?)(|-B|-np|-np1|-hz)", case)
                jb = jobs[m[1]]
                out.add((part, jb["kind"], jb["arm"], m[2]))
        return out

    def test_every_trial_record_kind_is_a_real_record_kind_and_the_reverse(self):
        self.assertEqual(self.record_kinds(self.t, self.gen.records(self.t)), self.record_kinds(self.q, self.gen.records(self.q)))

    def test_the_trial_kit_shares_nothing_with_the_real_kits_of_runs_3_4_and_5(self):
        run = run_py(TRIAL_CHECK, "overlap", self.trial, self.real, self.run4, self.run3)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertTrue(run.stdout.startswith("KIT_OVERLAP_NONE\n"), run.stdout)
        run = run_py(TRIAL_CHECK, "overlap", self.real, self.run4, self.run3)
        self.assertEqual(run.returncode, 0, run.stdout)
        nperm = [{j["np"]["nperm"] for j in q["jobs"] if j["np"]} for q in (self.q, self.t)]
        self.assertEqual(nperm, [{2, 15}, {3, 5, 8}])

    @staticmethod
    def shape(jb, sizes):
        np_ = jb["np"] or {}
        hexes = jb.get("labels_hex")
        if not jb["labels"]:
            labels = "-"
        elif hexes is None:
            labels = "text"
        elif None in hexes:
            labels = "mixed"
        else:
            labels = next((t for t in ("NaN", "Inf") if t in jb["labels"]), "numeric")
        b1 = "-rz-b1-" in jb["id"]
        out = (jb["part"], jb["kind"], jb["arm"], jb["algo"], jb["gamma"], np_.get("core"), np_.get("doZh"), np_.get("doMInVIn"), labels, jb["hz"], b1)
        if sizes and jb["part"] == "rz5" and jb["kind"] == "gc2" and not b1:
            out += ("eq" if jb["labels"].count("A") == jb["labels"].count("B") else "uneq",)
        return out

    def test_every_real_job_shape_has_a_trial_twin(self):
        self.assertEqual({self.shape(j, False) for j in self.q["jobs"]} - {self.shape(j, False) for j in self.t["jobs"]}, set())
        left = {self.shape(j, True) for j in self.q["jobs"]} - {self.shape(j, True) for j in self.t["jobs"]}
        # with the group sizes as a further factor the design's twin table leaves these four (each in both arms), for the coverage note
        self.assertEqual({(s[3], s[7], s[-1]) for s in left}, {(1, 1, "uneq"), (1, 0, "eq"), (0, 1, "eq"), (0, 0, "uneq")})
        self.assertEqual(len(left), 8)

    def test_the_b1_twin_has_one_edge_less_subject_at_the_fixed_position(self):
        jb = next(j for j in self.t["jobs"] if j["id"] == "trl5-rz-b1-L-n8-v1-E")
        s = self.t["sets"][jb["set"]]
        raw = (self.trial / "p208_run5_in.bin").read_bytes()
        n = s["n"]
        empty = [i for i, sub in enumerate(s["subjects"], 1) if not any(raw[8 * sub["off"]:8 * (sub["off"] + n * n)])]
        self.assertEqual(empty, [self.gen.B1_ZERO])
        self.assertEqual((jb["algo"], jb["labels"], jb["np"]["nperm"], jb["np"]["doMInVIn"]), (1, ["A", "B", "B", "B", "B"], 8, 1))

    def test_the_trial_generator_imports_only_the_standard_library_and_the_battery_s_generators(self):
        tree = ast.parse(GEN_RUN5_TRIAL.read_text())
        names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertEqual({n for n in names if n.split(".")[0] not in sys.stdlib_module_names}, {"gen_p208_run5"})


class P208Run5WorkflowShapeTest(unittest.TestCase):
    """ref-p208-run5.yml (2 groups x 2 OS x 10 draws) and trial-p208-run5.yml (2 x 2 x 6): the same steps and driver calls, other paths"""
    REAL = (WORKFLOWS / "ref-p208-run5.yml").read_text()
    TEXT = (WORKFLOWS / "trial-p208-run5.yml").read_text()
    PATHS = (("'cases/p208-run5'", "'cases/p208-run5-trial'"), ("'results/p208-run5'", "'results/p208-run5-trial'"))
    PARTS = [("rz5", "a", 90), ("env5", "a", 20), ("lab5", "b", 45), ("md5", "b", 45)]

    @staticmethod
    def battery_steps(text):
        """[(part, group, timeout, command, continue-on-error)] of the driver steps, in order"""
        out = []
        for m in re.finditer(r"        ?(?:- )?name: \"[^\"]*part (\w+) [^\n]*\n        if: \$\{\{ ([^\n]*) \}\}\n(        continue-on-error: true\n)?"
                             r"        timeout-minutes: (\d+)\n        uses: matlab-actions/run-command@[0-9a-f]{40}\n        with:\n"
                             r"          command: ([^\n]+)\n", text.replace("      - name:", "        name:")):
            out.append((m[1], re.search(r"matrix\.group == '(\w)'", m[2])[1], int(m[4]), m[5], bool(m[3])))
        return out

    def test_the_driver_calls_are_the_registered_runs_on_the_trial_paths(self):
        real, trial = self.battery_steps(self.REAL), self.battery_steps(self.TEXT)
        self.assertEqual([r[:3] for r in real], self.PARTS)
        self.assertEqual([t[:2] for t in trial], [p[:2] for p in self.PARTS])
        for r, t in zip(real, trial):
            command = r[3]
            self.assertTrue(command.startswith(RELEASE_CHECK + "maxNumCompThreads(1); addpath('drivers'); ref_p208_run5("), r[0])
            self.assertIn(f"'cases/p208-run5', 'results/p208-run5', '{r[0]}', fullfile(getenv('RUNNER_TEMP'),'p208logged'))", command)
            for old, new in self.PATHS:
                command = command.replace(old, new)
            self.assertEqual(command, t[3], r[0])
            self.assertLessEqual(t[2], min(r[2], 20), r[0])
            self.assertEqual((r[4], t[4]), (r[0] == "env5",) * 2)    # only env5 may fail without failing the job
        for text in (self.REAL, self.TEXT):
            self.assertEqual(text.count("ref_p208_run5("), 4)
            self.assertNotRegex(text, r"ref_p208(_r4)?\(")
            self.assertEqual(text.count("continue-on-error"), 1)

    def test_env5_is_group_a_s_last_part_and_its_outcome_is_written_before_the_check(self):
        for text, out in ((self.REAL, "results/p208-run5"), (self.TEXT, "results/p208-run5-trial")):
            order = [text.index(x) for x in ("part rz5 (", "name: Start time of the env5 step", "- id: env5\n", "part env5 (",
                                             "name: Outcome and seconds of the env5 step", "uses: ./gate/close", "name: Hash outputs")]
            self.assertEqual(order, sorted(order))
            self.assertIn(f"| tee {out}/env5_step.txt\n", text)
            self.assertIn('"outcome=${{ steps.env5.outcome }} seconds=', text)
        self.assertLess(self.TEXT.index("env5_step.txt"), self.TEXT.index("name: Trial check"))

    def test_the_outcome_step_writes_the_line_trial_check_reads(self):
        script = run_block(self.TEXT, "      - name: Outcome and seconds of the env5 step").replace("${{ steps.env5.outcome }}", "failure")
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "results" / "p208-run5-trial").mkdir(parents=True)
            (tmp / "env5_start.txt").write_text("1000\n")
            run = subprocess.run(["bash", "-c", script], cwd=tmp, env=dict(os.environ, RUNNER_TEMP=str(tmp)), capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertRegex((tmp / "results" / "p208-run5-trial" / "env5_step.txt").read_text(), r"^outcome=failure seconds=\d+\n$")

    def test_matrix_and_job_caps(self):
        self.assertIn("os: [ubuntu-22.04, ubuntu-24.04]\n        draw: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]\n        group: [a, b]\n", self.REAL)
        self.assertIn("os: [ubuntu-22.04, ubuntu-24.04]\n        draw: [1, 2, 3, 4, 5, 6]\n        group: [a, b]\n", self.TEXT)
        for g in "ab":
            self.assertLess(sum(t for _, gg, t in self.PARTS if gg == g) + 30, 360)

    def test_same_environment_and_input_hashes(self):
        def top(text):
            return text.split("\njobs:\n")[0].split("\nenv:\n")[1]
        self.assertEqual(top(self.TEXT), top(self.REAL))
        self.assertEqual(top(self.REAL), top(P208R4WorkflowShapeTest.REAL))
        for text in (self.REAL, self.TEXT):
            self.assertIn("products: Statistics_and_Machine_Learning_Toolbox", text)
            self.assertIn("find drivers/p208 drivers/p208r4 drivers/p208run5 -type f | LC_ALL=C sort | xargs sha256sum", text)
        self.assertIn("sha256sum tools/gen_p208_run5.py tools/gen_p208.py tools/p208_make_logged.py drivers/ref_p208_run5.m", self.REAL)
        self.assertIn("sha256sum tools/gen_p208_run5_trial.py tools/p208_make_logged.py drivers/ref_p208_run5.m", self.TEXT)
        self.assertIn("python3 -I tools/gen_p208_run5.py cases/p208-run5\n", self.REAL)
        self.assertIn("python3 -I tools/gen_p208_run5_trial.py cases/p208-run5-trial\n", self.TEXT)

    def test_artifacts_check_and_verdict(self):
        tail = "-${{ matrix.os }}-${{ matrix.draw }}-${{ matrix.group }}"
        self.assertIn(f"name: p208-run5{tail}\n          path: results/p208-run5\n", self.REAL)
        self.assertIn(f"name: trial-draw-p208-run5{tail}-a${{{{ github.run_attempt }}}}", self.TEXT)
        self.assertIn(f"name: trial-p208-run5{tail}\n", self.TEXT)
        self.assertIn('python3 -I tools/trial_check.py results/p208-run5-trial cases/p208-run5-trial/TRIAL_EXPECT_RUN5.json --group '
                      '"${{ matrix.group }}" | tee results/p208-run5-trial/trial_check.txt', self.TEXT)
        self.assertIn('fetch-list "$v/artifacts.jsonl" "$RUN" "$ATTEMPT" p208-run5 > "$v/fetch.txt"', self.TEXT)
        self.assertIn('python3 -I tools/gen_p208_run5_trial.py "$v/kit"', self.TEXT)
        self.assertIn('"$RUNNER_TEMP/verdict/kit/TRIAL_EXPECT_RUN5.json"', self.TEXT)
        self.assertNotIn("trial", self.REAL.lower().replace("trial-p208-run5.yml has passed", ""))
        spec = load_module("trial_check_for_run5", TRIAL_CHECK)
        self.assertEqual(spec.MIN_APPROVED, 2)

    def test_the_groups_are_those_of_trial_expect(self):
        groups = {}
        for part, group, *_ in self.battery_steps(self.TEXT):
            groups.setdefault(group, []).append(part)
        self.assertEqual(groups, load_module("gen_p208_run5_trial_for_groups", GEN_RUN5_TRIAL).GROUPS)

    def test_every_trial_step_after_the_cpu_guard_is_skipped_on_refusal(self):
        body = WorkflowTest.jobs(None, self.TEXT)["battery"]
        steps = re.split(r"\n      - ", body.split("\n    steps:\n", 1)[1])
        cpu = [i for i, s in enumerate(steps) if s.startswith("id: cpu\n")]
        self.assertEqual(len(cpu), 1)
        for step in steps[cpu[0] + 1:-1]:
            cond = re.search(r"\n        if: \$\{\{ (.*) \}\}\n", "\n" + step)
            self.assertTrue(cond and TrialWorkflowShapeTest.APPROVED in cond.group(1), step.splitlines()[0])
        self.assertIn("if: ${{ always() && steps.cpu.outputs.approved != '' }}", steps[-1])


# ------------------------------------------------------------------------------------------------ the P2-08 run-6 lane: kits, checks, workflows
GEN_RUN6 = REPO / "tools" / "gen_p208_run6.py"
GEN_RUN6_TRIAL = REPO / "tools" / "gen_p208_run6_trial.py"
DRIVER_RUN6 = REPO / "drivers" / "ref_p208_run6.m"
WRAPREC = REPO / "drivers" / "p208run6" / "wraprec"
T6 = "trl6-"
RUN6_DRAW = "trial-draw-p208-run6-"
RUN6_GEN_SHA256 = "4342c4b7964de23f8766b5475d42d21ddd36f7353a2522652868243be12527d8"          # a byte copy of the generator pinned before the first trial
RUN6_KIT = {"p208_run6_in.json": "ed0679789964658700b73fa3c8a450fe82107aecc3c571ef096062b090a422b3",
            "p208_run6_in.bin": "e47ed774f4fb5322720abe87f8d0d64398f3b858b867531bd6eb80b8389f87cd"}
# TRIAL_EXPECT_RUN6.json as the first trial reads it: the trial kit with an empty outcome table. The table may change after trial 1, this pin not.
RUN6_FIRST_EXPECT_SHA256 = "339e9b69e45bb5064235014654b4d617b4d083fce5759a8c74f937f4fe868d59"
# Run 5's lane stays byte-identical to harness 3337908: its driver, drivers/p208run5/**, two workflows and two generators, one digest as run 3's
RUN5_FILES_DIGEST = "c482fac1f5f37c8e95d924e53ec9c165c1631cba62f7813f0cd962dd571c6806"


def run5_files():
    names = [p.relative_to(REPO).as_posix() for p in P208RUN5.rglob("*") if p.is_file()]
    names += ["drivers/ref_p208_run5.m", ".github/workflows/ref-p208-run5.yml", ".github/workflows/trial-p208-run5.yml", "tools/gen_p208_run5.py",
              "tools/gen_p208_run5_trial.py"]
    return sorted(names)


class P208Run6FrozenAndDriverTest(unittest.TestCase):
    """run 5's lane and the pinned generator are untouched; drivers/ref_p208_run6.m is ref_p208_run5.m with the changes of the design's section 10"""
    CHANGED = {"do_rs", "make_workspace", "call_group", "set_arm", "reset_state", "run_chain", "run_np2", "run_gc3", "hz_call"}

    def test_run5_lane_is_byte_identical_to_3337908(self):
        h = hashlib.sha256()
        for n in run5_files():
            h.update(f"{n}\0{sha(REPO / n)}\n".encode())
        self.assertEqual(h.hexdigest(), RUN5_FILES_DIGEST)

    def test_the_real_generator_is_the_pinned_one(self):
        self.assertEqual(sha(GEN_RUN6), RUN6_GEN_SHA256)

    def test_every_function_the_change_list_does_not_name_is_byte_identical(self):
        f5, f6 = matlab_functions(DRIVER_RUN5.read_text()), matlab_functions(DRIVER_RUN6.read_text())
        for name in sorted((set(f5) & set(f6)) - self.CHANGED):
            old, new = (t.split("\n% ----")[0].rstrip("\n") for t in (f5[name], f6[name]))      # a heading belongs to the function after it
            self.assertEqual(new, old, name)
        self.assertFalse(self.CHANGED - set(f6))
        self.assertFalse([n for n in f6 if n.startswith(("do_env", "env5_"))])

    def test_kit_name_parts_and_recorder_folder(self):
        main = matlab_functions(DRIVER_RUN6.read_text())["ref_p208_run6"]
        self.assertIn("p208_run6_in", main)
        self.assertIn("p208run6work_", main)
        self.assertIn("wraprec", main)
        for group in RUN6_GROUPS.values():
            for part in group:
                self.assertIn(f"'{part}'", main)
        self.assertEqual(sorted(p.name for p in WRAPREC.iterdir()), ["modularity_cOut_und.m", "modularity_louvain_cOut_und.m"])


RUN6_GROUPS = {"a": ["rs6", "rb6", "as6", "th6", "rc6", "pv6", "sh6"], "b": ["md6", "bg6"]}


class TrialKitRun6Base(unittest.TestCase):
    """The run-6 trial kit (tools/gen_p208_run6_trial.py) generated once. table6: the expectations as committed; expect6: the same kit with an
    empty outcome table, as the first trial reads it."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = scratch_dir()
        cls.kit6 = pathlib.Path(cls._tmp.name) / "trial6"
        run = run_py(GEN_RUN6_TRIAL, cls.kit6)
        assert run.returncode == 0, run.stderr
        cls.table6 = json.loads((cls.kit6 / "TRIAL_EXPECT_RUN6.json").read_text())
        cls.q6 = json.loads((cls.kit6 / "p208_run6_in.json").read_text())
        cls.gen6 = load_module("gen_p208_run6_trial_open_table", GEN_RUN6_TRIAL)
        cls.gen6.EXPECT_ERROR_RUN6, cls.gen6.EXPECT_STOP_RUN6, cls.gen6.EXPECT_NESTED_RUN6 = {}, set(), {}
        cls.first = json.dumps(cls.gen6.expected(cls.q6), indent=1, allow_nan=False) + "\n"
        cls.expect6 = json.loads(cls.first)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()


class P208Run6KitTest(TrialKitRun6Base):
    """tools/gen_p208_run6.py (the pinned real kit) and tools/gen_p208_run6_trial.py (the trial kit)"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        root = pathlib.Path(cls._tmp.name)
        cls.real, cls.run5, cls.run4, cls.run3 = root / "real", root / "run5", root / "run4", root / "run3"
        assert run_py(GEN_RUN6, cls.real).returncode == 0
        assert run_py(GEN_RUN5, cls.run5).returncode == 0
        assert run_py(GEN_R4, cls.run4).returncode == 0
        real_kits(cls.run3)
        cls.q = json.loads((cls.real / "p208_run6_in.json").read_text())

    def test_the_real_kit_is_the_pinned_one(self):
        self.assertEqual({p.name: sha(p) for p in self.real.iterdir()}, RUN6_KIT)
        self.assertEqual((len(self.q["jobs"]), len(self.q["rs"])), (61, 42))

    def test_the_first_expectation_is_the_pinned_one(self):
        self.assertEqual(hashlib.sha256(self.first.encode()).hexdigest(), RUN6_FIRST_EXPECT_SHA256)

    def test_the_trial_generator_is_deterministic(self):
        with scratch_dir() as tmp:
            self.assertEqual(run_py(GEN_RUN6_TRIAL, pathlib.Path(tmp) / "t").returncode, 0)
            for name in ("p208_run6_in.json", "p208_run6_in.bin", "TRIAL_EXPECT_RUN6.json"):
                self.assertEqual((pathlib.Path(tmp) / "t" / name).read_bytes(), (self.kit6 / name).read_bytes(), name)

    def test_no_bare_nan_or_infinity_token(self):
        def refuse(token):
            raise ValueError(token)
        for folder in (self.real, self.kit6):
            json.loads((folder / "p208_run6_in.json").read_text(), parse_constant=refuse)

    def test_the_trial_kit_shares_nothing_with_the_real_kits_of_runs_3_to_6(self):
        run = run_py(TRIAL_CHECK, "overlap", self.kit6, self.real, self.run5, self.run4, self.run3)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertTrue(run.stdout.startswith("KIT_OVERLAP_NONE\n"), run.stdout)
        nperm = [{j["np"]["nperm"] for j in q["jobs"] if j["np"]} for q in (self.q, self.q6)]
        self.assertEqual(nperm, [{2}, {3}])

    def test_the_trial_kit_is_tiny_and_named_as_a_trial(self):
        self.assertEqual(self.q6["J"], 20266208)
        self.assertTrue(all(j["id"].startswith(T6) for j in self.q6["jobs"] + self.q6["rs"]))
        for name, s in self.q6["sets"].items():
            self.assertTrue(name.startswith("trl6_"), name)
            self.assertLessEqual((s["n"], len(s["subjects"])), (10, 9), name)
            self.assertTrue(all(len(x["name"]) == 4 for x in s["subjects"]), name)

    def test_the_fields_the_driver_reads_without_a_default(self):
        """every subject has its own n, poff and pn; the sheet's rows are two lists of texts of equal length, and the region names a list of
        texts, one per region: only in the jobs that use them"""
        for q in (self.q, self.q6):
            for name, s in q["sets"].items():
                for x in s["subjects"]:
                    self.assertTrue(all(type(x.get(k)) is int and x[k] >= 0 for k in ("n", "poff", "pn")), name)
                self.assertEqual(max(x["n"] for x in s["subjects"]), s["n"], name)
            for jb in q["jobs"]:
                self.assertEqual("row_ids" in jb, jb["part"] in ("sh6", "bg6"), jb["id"])
                self.assertEqual("row_ids" in jb, "row_labels" in jb, jb["id"])
                rows = [jb.get("row_ids", []), jb.get("row_labels", [])]
                self.assertEqual(len(rows[0]), len(rows[1]), jb["id"])
                self.assertTrue(all(type(x) is str for r in rows for x in r), jb["id"])
                self.assertEqual("regionNames" in jb, jb["id"].endswith("-md-x-gc1-N"), jb["id"])
                if "regionNames" in jb:
                    self.assertTrue(all(type(x) is str for x in jb["regionNames"]))
                    self.assertEqual(len(jb["regionNames"]), q["sets"][jb["set"]]["n"])

    @staticmethod
    def shape(jb):
        """what the driver branches on: every field but the names, the sizes and the values"""
        out = {k: v for k, v in jb.items() if k not in ("id", "set", "set2", "nsub", "nsub2", "row_ids", "row_labels")}
        out["thr"] = [(x > 0) - (x < 0) for x in jb["thr"]] + [len(set(jb["thr"]))]
        out["np"] = jb["np"] and dict(jb["np"], nperm=0)
        out["labels"] = len(set(jb["labels"]))
        for k in ("mask", "mask2", "regionNames"):
            out[k] = bool(jb.get(k))
        out["rows"] = "row_ids" in jb and ("" in jb["row_labels"], len(jb["row_ids"]) - jb["nsub"])
        return out

    def test_every_real_job_has_a_trial_twin_of_its_shape_in_the_same_order(self):
        self.assertEqual([self.gen6.twin_of(j["id"]) for j in self.q["jobs"]], [j["id"] for j in self.q6["jobs"]])
        for real, trial in zip(self.q["jobs"], self.q6["jobs"]):
            self.assertEqual(self.shape(trial), self.shape(real), trial["id"])

    def test_the_records_of_both_kits_pair(self):
        count = {}
        for kind, q in (("real", self.q), ("trial", self.q6)):
            recs = self.gen6.records(q)
            count[kind] = {p: sum(r["kind"] != "begin" for r in v.values()) for p, v in recs.items()}
        same = {"rb6": 8, "as6": 4, "th6": 7, "rc6": 15, "pv6": 15, "sh6": 7, "md6": 33, "bg6": 4}
        self.assertEqual(count, {"real": dict(same, rs6=42), "trial": dict(same, rs6=4)})

    def test_the_second_subject_of_x2_has_no_edge_and_a_diagonal(self):
        s = self.q6["sets"]["trl6_x2"]["subjects"][1]
        raw = (self.kit6 / "p208_run6_in.bin").read_bytes()
        m = struct.unpack(">4d", raw[8 * s["off"]:8 * (s["off"] + 4)])
        self.assertEqual((m[1], m[2]), (0.0, 0.0))
        self.assertTrue(m[0] and m[3])

    def test_the_trial_generator_imports_only_the_standard_library_and_the_battery_s_generator(self):
        tree = ast.parse(GEN_RUN6_TRIAL.read_text())
        names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertEqual({n for n in names if n.split(".")[0] not in sys.stdlib_module_names}, {"gen_p208_run6"})


class TrialCheckRun6Test(TrialKitRun6Base):
    """tools/trial_check.py RESULTS TRIAL_EXPECT_RUN6.json --group G, on the first expectation (before trial 1) unless a test says otherwise"""
    JOB = T6 + "rc-gc2-L-G"
    GV_ERROR = {"identifier": "MATLAB:x:y", "message": "m", "top": "GroupCommunity:300"}

    def check(self, records, group, expect=None, blobs=None):
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            write_records(tmp / "res", records, blobs)
            path = tmp / "expect.json"
            path.write_text(json.dumps(expect or self.expect6))
            run = run_py(TRIAL_CHECK, tmp / "res", path, "--group", group)
            return run.returncode, run.stdout

    @staticmethod
    def find(rec, case):
        return [r for lines in rec.values() for r in lines if r["case"] == case][0]

    @staticmethod
    def drop(rec, *cases):
        for part in rec:
            rec[part] = [r for r in rec[part] if r["case"] not in cases]

    def test_a_complete_trial_passes_in_both_groups(self):
        self.assertEqual((self.expect6["battery"], self.expect6["groups"]), ("p208-run6", RUN6_GROUPS))
        for group, n in (("a", 19), ("b", 16)):
            code, out = self.check(good_records(self.expect6, group), group)
            self.assertEqual(code, 0, out)
            self.assertTrue(out.startswith(f"TRIAL_CHECK_PASS group={group}\n"), out)
            self.assertIn(f"\nANY_ERROR_SPECS {n}\n", out)

    def test_the_committed_table_passes_too(self):
        for group in "ab":
            code, out = self.check(good_records(self.table6, group), group, self.table6)
            self.assertEqual(code, 0, out)

    def test_any_error_is_only_on_these_as_read_records(self):
        specs = {c: s for p in self.expect6["parts"].values() for c, s in p.items()}
        want = {T6 + f"rb-{x}-{arm}" for x in ("x2", "x3") for arm in "EG"}
        want |= {T6 + x for x in ("th-empty-G", "rc-gc1-L-G", "rc-gc2-L-G", "pv-miss-L-G", "pv-size-L-G")}
        want |= {j["id"] for j in self.q6["jobs"] if j["part"] == "sh6"} | {j["id"] + "-hz" for j in self.q6["jobs"] if j["hz"] == 1}
        self.assertEqual({c for c, s in specs.items() if s.get("any_error")}, want)
        self.assertEqual({c for c, s in specs.items() if s.get("as_read")}, want)
        self.assertEqual(len(want), 35)
        self.assertFalse([c for c, s in specs.items() if s["error"] is not None or "nested" in s or "may_fail" in s])

    def test_a_graphvar_error_is_allowed_and_listed_and_its_followers_may_be_absent(self):
        rec = good_records(self.expect6, "a")
        self.find(rec, self.JOB)["error"] = dict(self.GV_ERROR)
        self.drop(rec, self.JOB + "-hz-begin", self.JOB + "-hz")
        code, out = self.check(rec, "a")
        self.assertEqual(code, 0, out)
        self.assertIn(f"- rc6: {self.JOB}: MATLAB:x:y at GroupCommunity:300\n", out)
        self.assertIn(f"- rc6: {self.JOB}-hz: no record\n", out)
        rec = good_records(self.expect6, "a")                        # any other record still has to end without an error
        self.find(rec, T6 + "pv-eq-L-G")["error"] = dict(self.GV_ERROR)
        self.assertEqual(self.check(rec, "a")[0], 1)

    def test_a_job_that_stops_without_an_error_needs_the_table(self):
        rec = good_records(self.expect6, "a")
        self.drop(rec, self.JOB + "-hz-begin", self.JOB + "-hz")
        code, out = self.check(rec, "a")
        self.assertEqual(code, 1, out)
        table = dict(self.expect6, parts=self.gen6.records(self.q6, {self.JOB: None}, {self.JOB}))
        code, out = self.check(rec, "a", table)
        self.assertEqual(code, 0, out)

    def test_the_outcome_table_replaces_any_error_by_the_exact_outcome(self):
        error = {"identifier": "MATLAB:x:y", "top": "GroupCommunity:300"}
        parts = self.gen6.records(self.q6, {self.JOB: None, self.JOB + "-hz": error})
        for case, want in ((self.JOB, None), (self.JOB + "-hz", error)):
            self.assertEqual(parts["rc6"][case]["error"], want)
            self.assertNotIn("any_error", parts["rc6"][case])
            self.assertTrue(parts["rc6"][case]["as_read"])
        self.assertNotIn("optional_if_error_of", parts["rc6"][self.JOB + "-hz"])
        known = {c: None for c in self.gen6.any_error_cases(self.q6)}
        self.assertFalse([c for p in self.gen6.records(self.q6, known).values() for c, s in p.items() if s.get("any_error")])

    def test_a_harness_error_is_never_allowed(self):
        tops = {"P208 identifier": {"identifier": "P208:x:y", "message": "m", "top": "GroupCommunity:10"},
                "driver function": {"identifier": "MATLAB:x:y", "message": "m", "top": "make_workspace:700"},
                "driver main": {"identifier": "MATLAB:x:y", "message": "m", "top": "ref_p208_run6:70"},
                "run-5 common": {"identifier": "MATLAB:x:y", "message": "m", "top": "p208_label_name:12"},
                "recorder": {"identifier": "MATLAB:x:y", "message": "m", "top": "modularity_louvain_cOut_und:9"},
                "no top frame": {"identifier": "MATLAB:x:y", "message": "m"}}
        for why, error in tops.items():
            rec = good_records(self.expect6, "a")
            self.find(rec, self.JOB)["error"] = dict(error)
            code, out = self.check(rec, "a")
            self.assertEqual(code, 1, f"{why}\n{out}")
            self.assertRegex(out, rf"(?m)^- rc6: {re.escape(self.JOB)}: harness error ", why)

    def test_the_large_direct_call_must_name_its_blob_files(self):
        rec = good_records(self.expect6, "a")
        big = T6 + "rs-c4200-s1"
        self.assertEqual([c for c, s in self.expect6["parts"]["rs6"].items() if s.get("blobs")], [big])
        self.find(rec, big)["outputs"] = {"rs_perm": dict(ONE)}
        code, out = self.check(rec, "a")
        self.assertEqual(code, 1, out)
        self.assertIn(f"{big}: names no blob file", out)


class TrialVerdictRun6Test(TrialKitRun6Base):
    """tools/trial_check.py verdict on the run-6 lane: battery p208-run6, two groups"""
    RUN, SHA = "6363", "e" * 40

    def verdict(self, draws=2, differ=None):
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            zips = tmp / "zips"
            zips.mkdir()
            jobs, listing = [], []
            for number, (g, d) in enumerate([(g, d) for g in "ab" for d in range(2 if g == "a" else draws)], 1):
                o = "ubuntu-24.04"
                jobs.append({"name": f"battery ({o}, {d + 1}, {g})", "conclusion": "success", "steps": []})
                hashes = {p: ("8" if (p, d) == (differ, 1) else "9") * 64 for p in RUN6_GROUPS[g]}
                members = {"cpu.txt": "CPU approved: AMD EPYC 7763 64-Core Processor\n", "gate/gate_open.txt": "GRAPH_GATE_OPEN_OK\n",
                           "gate/gate_close.txt": "GRAPH_GATE_PASS\n", "trial_check.txt": f"TRIAL_CHECK_PASS group={g}\n",
                           "outputs_sha256.txt": "".join(f"{h}  p208_{p}.jsonl\n" for p, h in hashes.items()) + "2" * 64 + " blobs (concatenated)\n"}
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                    for member, text in members.items():
                        archive.writestr(member, text)
                name = f"{RUN6_DRAW}{o}-{d + 1}-{g}-a1"
                (zips / f"{name}.zip").write_bytes(buffer.getvalue())
                listing.append({"id": number, "name": name, "expired": False,
                                "digest": "sha256:" + hashlib.sha256(buffer.getvalue()).hexdigest(),
                                "workflow_run": {"id": int(self.RUN), "head_sha": self.SHA}})
            (tmp / "jobs.jsonl").write_text("".join(json.dumps(j) + "\n" for j in jobs))
            (tmp / "artifacts.jsonl").write_text("".join(json.dumps(a) + "\n" for a in listing))
            (tmp / "expect.json").write_text(self.first)
            env = {k: v for k, v in os.environ.items() if k != "GITHUB_STEP_SUMMARY"}
            run = run_py(TRIAL_CHECK, "verdict", tmp / "jobs.jsonl", tmp / "artifacts.jsonl", zips, self.RUN, "1", self.SHA, "success",
                         tmp / "expect.json", env=env)
            return run.returncode, run.stdout

    def test_the_lane_passes_with_two_equal_draws_per_group(self):
        code, out = self.verdict()
        self.assertEqual(code, 0, out)
        self.assertTrue(out.rstrip().endswith("TRIAL_VERDICT_PASS"), out)
        self.assertIn("## P2-08 trial verdict (p208-run6)", out)
        self.assertIn("ANY_ERROR_SPECS 35 ", out)

    def test_one_approved_draw_in_a_group_is_coverage(self):
        code, out = self.verdict(draws=1)
        self.assertEqual(code, 3, out)
        self.assertTrue(out.rstrip().endswith("TRIAL_VERDICT_COVERAGE"), out)

    def test_a_part_that_differs_between_draws_fails(self):
        for part in ("rs6", "sh6", "md6", "bg6"):
            code, out = self.verdict(differ=part)
            self.assertEqual(code, 1, out)
            self.assertIn(f"p208_{part}.jsonl", out)


class P208Run6WorkflowShapeTest(unittest.TestCase):
    """ref-p208-run6.yml (2 groups x 2 OS x 10 draws) and trial-p208-run6.yml (2 x 2 x 6): the same steps and driver calls, other paths"""
    REAL = (WORKFLOWS / "ref-p208-run6.yml").read_text()
    TEXT = (WORKFLOWS / "trial-p208-run6.yml").read_text()
    PATHS = (("'cases/p208-run6'", "'cases/p208-run6-trial'"), ("'results/p208-run6'", "'results/p208-run6-trial'"))
    PARTS = [("rs6", "a", 45), ("rb6", "a", 10), ("as6", "a", 10), ("th6", "a", 10), ("rc6", "a", 10), ("pv6", "a", 10), ("sh6", "a", 10),
             ("md6", "b", 20), ("bg6", "b", 30)]

    def test_the_driver_calls_are_the_registered_runs_on_the_trial_paths(self):
        real, trial = (TrialWorkflowShapeTest.battery_steps(t) for t in (self.REAL, self.TEXT))
        self.assertEqual([r[:3] for r in real], self.PARTS)
        self.assertEqual([t[:3] for t in trial], [(p, g, min(limit, 20)) for p, g, limit in self.PARTS])
        for r, t in zip(real, trial):
            command = r[3]
            self.assertTrue(command.startswith(RELEASE_CHECK + "maxNumCompThreads(1); addpath('drivers'); ref_p208_run6("), r[0])
            self.assertIn(f"'cases/p208-run6', 'results/p208-run6', '{r[0]}', fullfile(getenv('RUNNER_TEMP'),'p208logged'))", command)
            for old, new in self.PATHS:
                command = command.replace(old, new)
            self.assertEqual(command, t[3], r[0])
        for text in (self.REAL, self.TEXT):
            self.assertEqual(text.count("ref_p208_run6("), 9)
            self.assertNotRegex(text, r"ref_p208(_r4|_run5)?\(")
            self.assertNotIn("continue-on-error", text)

    def test_every_part_runs_whatever_the_one_before_it_did(self):
        for text, approved in ((self.REAL, ""), (self.TEXT, "steps.cpu.outputs.approved == 'true' && ")):
            for part, group, _ in self.PARTS:
                step = text.split(f"part {part} (", 1)[1].split("uses:", 1)[0]
                self.assertIn(f"if: ${{{{ !cancelled() && {approved}steps.setup.outcome == 'success' && matrix.group == '{group}' }}}}\n", step)

    def test_matrix_and_job_caps(self):
        self.assertIn("os: [ubuntu-22.04, ubuntu-24.04]\n        draw: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]\n        group: [a, b]\n", self.REAL)
        self.assertIn("os: [ubuntu-22.04, ubuntu-24.04]\n        draw: [1, 2, 3, 4, 5, 6]\n        group: [a, b]\n", self.TEXT)
        self.assertIn("\n    timeout-minutes: ${{ matrix.group == 'a' && 150 || 90 }}\n", self.REAL)
        self.assertIn("\n    timeout-minutes: 120\n", self.TEXT)
        for group, cap in (("a", 150), ("b", 90)):
            self.assertLessEqual(sum(t for _, g, t in self.PARTS if g == group) + 30, cap)
            self.assertLessEqual(sum(min(t, 20) for _, g, t in self.PARTS if g == group) + 30, 120)

    def test_same_environment_and_input_hashes(self):
        def top(text):
            return text.split("\njobs:\n")[0].split("\nenv:\n")[1]
        self.assertEqual(top(self.TEXT), top(self.REAL))
        self.assertEqual(top(self.REAL), top(P208Run5WorkflowShapeTest.REAL))
        for text in (self.REAL, self.TEXT):
            self.assertIn("products: Statistics_and_Machine_Learning_Toolbox", text)
            self.assertIn("find drivers/p208 drivers/p208r4 drivers/p208run5 drivers/p208run6 -type f | LC_ALL=C sort | xargs sha256sum", text)
        self.assertIn("sha256sum tools/gen_p208_run6.py tools/gen_p208.py tools/p208_make_logged.py drivers/ref_p208_run6.m | tee", self.REAL)
        self.assertIn("sha256sum tools/gen_p208_run6_trial.py tools/p208_make_logged.py drivers/ref_p208_run6.m | tee", self.TEXT)
        self.assertIn("python3 -I tools/gen_p208_run6.py cases/p208-run6\n", self.REAL)
        self.assertIn("python3 -I tools/gen_p208_run6_trial.py cases/p208-run6-trial\n", self.TEXT)

    def test_artifacts_check_and_verdict(self):
        tail = "-${{ matrix.os }}-${{ matrix.draw }}-${{ matrix.group }}"
        self.assertIn(f"name: p208-run6{tail}\n          path: results/p208-run6\n", self.REAL)
        self.assertIn(f"name: trial-draw-p208-run6{tail}-a${{{{ github.run_attempt }}}}", self.TEXT)
        self.assertIn(f"name: trial-p208-run6{tail}\n", self.TEXT)
        self.assertIn('python3 -I tools/trial_check.py results/p208-run6-trial cases/p208-run6-trial/TRIAL_EXPECT_RUN6.json --group '
                      '"${{ matrix.group }}" | tee results/p208-run6-trial/trial_check.txt', self.TEXT)
        self.assertIn('fetch-list "$v/artifacts.jsonl" "$RUN" "$ATTEMPT" p208-run6 > "$v/fetch.txt"', self.TEXT)
        self.assertIn('python3 -I tools/gen_p208_run6_trial.py "$v/kit"', self.TEXT)
        self.assertIn('"$RUNNER_TEMP/verdict/kit/TRIAL_EXPECT_RUN6.json"', self.TEXT)
        self.assertNotIn("trial", self.REAL.lower().replace("trial-p208-run6.yml has passed", ""))
        self.assertEqual(load_module("trial_check_for_run6", TRIAL_CHECK).MIN_APPROVED, 2)

    def test_the_groups_are_those_of_trial_expect(self):
        groups = {}
        for part, group, *_ in TrialWorkflowShapeTest.battery_steps(self.TEXT):
            groups.setdefault(group, []).append(part)
        self.assertEqual(groups, load_module("gen_p208_run6_trial_for_groups", GEN_RUN6_TRIAL).GROUPS)

    def test_every_trial_step_after_the_cpu_guard_is_skipped_on_refusal(self):
        body = WorkflowTest.jobs(None, self.TEXT)["battery"]
        steps = re.split(r"\n      - ", body.split("\n    steps:\n", 1)[1])
        cpu = [i for i, s in enumerate(steps) if s.startswith("id: cpu\n")]
        self.assertEqual(len(cpu), 1)
        for step in steps[cpu[0] + 1:-1]:
            cond = re.search(r"\n        if: \$\{\{ (.*) \}\}\n", "\n" + step)
            self.assertTrue(cond and TrialWorkflowShapeTest.APPROVED in cond.group(1), step.splitlines()[0])
        self.assertIn("if: ${{ always() && steps.cpu.outputs.approved != '' }}", steps[-1])


# ------------------------------------------------------------------------------------------------ the P2-08 run-7 lane: kits, checks, workflows
GEN_RUN7 = REPO / "tools" / "gen_p208_run7.py"
GEN_RUN7_TRIAL = REPO / "tools" / "gen_p208_run7_trial.py"
T7 = "trl7-"
RUN7_DRAW = "trial-draw-p208-run7-"
RUN7_GROUPS = {"a": ["md6"]}
RUN7_GEN_SHA256 = "24252d1921c7bfcf27eb411aa1932bafe848d7b7c32072dae984c6022fbbb02b"          # a byte copy of the generator pinned before the first trial
RUN7_KIT = {"p208_run6_in.json": "49b6ac03b087a817f5aa463cbc9617907b6ec7253e39390b9b6d3421a970440c",      # run 6's file names: its driver reads them
            "p208_run6_in.bin": "1e7fe90ce8b83113dd8834ae089f1857482ff8a122ccb25587780548f9339fa9"}
# TRIAL_EXPECT_RUN7.json as the first trial reads it: the trial kit with an empty outcome table. The table may change after trial 1, this pin not.
RUN7_FIRST_EXPECT_SHA256 = "90b079e30ac4c5fd08dcf14cfd1a5d13edd35c85083e953e5cca5782b2571e54"
# Run 6's lane stays byte-identical to harness 99904c4: its driver, drivers/p208run6/**, two workflows and two generators, one digest as run 3's
RUN6_FILES_DIGEST = "ce843a52070e510c7d3d3d4c11d154fcdf0768e6ba25ed82fd3f9a5909ced0b9"


def run6_files():
    names = [p.relative_to(REPO).as_posix() for p in (REPO / "drivers" / "p208run6").rglob("*") if p.is_file()]
    names += ["drivers/ref_p208_run6.m", ".github/workflows/ref-p208-run6.yml", ".github/workflows/trial-p208-run6.yml", "tools/gen_p208_run6.py",
              "tools/gen_p208_run6_trial.py"]
    return sorted(names)


class P208Run7FrozenTest(unittest.TestCase):
    """run 7 runs run 6's driver: run 6's lane is untouched, and the real generator is the pinned one"""

    def test_run6_lane_is_byte_identical_to_99904c4(self):
        h = hashlib.sha256()
        for n in run6_files():
            h.update(f"{n}\0{sha(REPO / n)}\n".encode())
        self.assertEqual(h.hexdigest(), RUN6_FILES_DIGEST)

    def test_the_real_generator_is_the_pinned_one(self):
        self.assertEqual(sha(GEN_RUN7), RUN7_GEN_SHA256)

    def test_run7_brings_no_driver_of_its_own(self):
        self.assertFalse([p.name for p in (REPO / "drivers").iterdir() if "run7" in p.name])


class TrialKitRun7Base(unittest.TestCase):
    """The run-7 trial kit (tools/gen_p208_run7_trial.py) generated once. table7: the expectations as committed; expect7: the same kit with an
    empty outcome table, as the first trial reads it."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = scratch_dir()
        cls.kit7 = pathlib.Path(cls._tmp.name) / "trial7"
        run = run_py(GEN_RUN7_TRIAL, cls.kit7)
        assert run.returncode == 0, run.stderr
        cls.table7 = json.loads((cls.kit7 / "TRIAL_EXPECT_RUN7.json").read_text())
        cls.q7 = json.loads((cls.kit7 / "p208_run6_in.json").read_text())
        cls.gen7 = load_module("gen_p208_run7_trial_open_table", GEN_RUN7_TRIAL)
        cls.gen7.EXPECT_ERROR_RUN7, cls.gen7.EXPECT_STOP_RUN7, cls.gen7.EXPECT_NESTED_RUN7 = {}, set(), {}
        cls.first = json.dumps(cls.gen7.expected(cls.q7), indent=1, allow_nan=False) + "\n"
        cls.expect7 = json.loads(cls.first)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()


class P208Run7KitTest(TrialKitRun7Base):
    """tools/gen_p208_run7.py (the pinned real kit) and tools/gen_p208_run7_trial.py (the trial kit)"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        root = pathlib.Path(cls._tmp.name)
        cls.real, cls.older = root / "real", [root / x for x in ("run6", "run5", "run4", "run3")]
        assert run_py(GEN_RUN7, cls.real).returncode == 0
        for gen, folder in zip((GEN_RUN6, GEN_RUN5, GEN_R4), cls.older):
            assert run_py(gen, folder).returncode == 0
        real_kits(cls.older[3])
        cls.q = json.loads((cls.real / "p208_run6_in.json").read_text())

    def test_the_real_kit_is_the_pinned_one(self):
        self.assertEqual({p.name: sha(p) for p in self.real.iterdir()}, RUN7_KIT)
        self.assertEqual((self.q["kit"], self.q["cmp"], self.q["rs"]), ("p208-run7", [], []))

    def test_the_first_expectation_is_the_pinned_one(self):
        self.assertEqual(hashlib.sha256(self.first.encode()).hexdigest(), RUN7_FIRST_EXPECT_SHA256)

    def test_the_trial_generator_is_deterministic(self):
        with scratch_dir() as tmp:
            self.assertEqual(run_py(GEN_RUN7_TRIAL, pathlib.Path(tmp) / "t").returncode, 0)
            for name in ("p208_run6_in.json", "p208_run6_in.bin", "TRIAL_EXPECT_RUN7.json"):
                self.assertEqual((pathlib.Path(tmp) / "t" / name).read_bytes(), (self.kit7 / name).read_bytes(), name)

    def test_no_bare_nan_or_infinity_token(self):
        def refuse(token):
            raise ValueError(token)
        for folder in (self.real, self.kit7):
            json.loads((folder / "p208_run6_in.json").read_text(), parse_constant=refuse)

    def test_the_trial_kit_shares_nothing_with_the_real_kits_of_runs_3_to_7(self):
        run = run_py(TRIAL_CHECK, "overlap", self.kit7, self.real, *self.older)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertTrue(run.stdout.startswith("KIT_OVERLAP_NONE\n"), run.stdout)
        nperm = [{j["np"]["nperm"] for j in q["jobs"] if j["np"]} for q in (self.q, self.q7)]
        self.assertEqual(nperm, [{2}, {3}])
        thr = [{x for j in q["jobs"] for x in j["thr"] if x} for q in (self.q, self.q7)]
        self.assertFalse(thr[0] & thr[1])
        names = [{x for j in q["jobs"] for x in j.get("regionNames", [])} for q in (self.q, self.q7)]
        self.assertTrue(names[0] and names[1])
        self.assertFalse((names[0] & names[1]) - {"%d"})

    def test_the_trial_kit_is_tiny_and_named_as_a_trial(self):
        self.assertEqual((self.q7["J"], self.q7["kit"]), (20271208, "p208-run7-trial"))
        self.assertTrue(all(j["id"].startswith(T7) for j in self.q7["jobs"]))
        for name, s in self.q7["sets"].items():
            self.assertTrue(name.startswith("trl7_"), name)
            self.assertLessEqual(s["n"], 24, name)
            self.assertLessEqual(len(s["subjects"]), 4, name)
            self.assertTrue(all(len(x["name"]) == 4 for x in s["subjects"]), name)

    def test_the_fields_the_driver_reads_without_a_default(self):
        """every subject has its own n, poff and pn; the region names are a list of texts, one per region, only in the two jobs that use them"""
        for q in (self.q, self.q7):
            for name, s in q["sets"].items():
                for x in s["subjects"]:
                    self.assertTrue(all(type(x.get(k)) is int and x[k] >= 0 for k in ("n", "poff", "pn")), name)
                    self.assertEqual(x["n"], s["n"], name)
            for jb in q["jobs"]:
                self.assertEqual((jb["part"], jb["arm"], jb["hz"], jb["recW"]), ("md6", "G", 1, 0), jb["id"])
                self.assertFalse({"row_ids", "row_labels", "set2"} & set(jb), jb["id"])
                self.assertEqual("regionNames" in jb, "-md-names" in jb["id"], jb["id"])
                if "regionNames" in jb:
                    self.assertTrue(all(type(x) is str and x for x in jb["regionNames"]))
                    self.assertEqual(len(jb["regionNames"]), q["sets"][jb["set"]]["n"])

    def test_every_real_job_has_a_trial_twin_of_its_shape_in_the_same_order(self):
        self.assertEqual([self.gen7.twin_of(j["id"]) for j in self.q["jobs"]], [j["id"] for j in self.q7["jobs"]])
        for real, trial in zip(self.q["jobs"], self.q7["jobs"]):
            self.assertEqual(P208Run6KitTest.shape(trial), P208Run6KitTest.shape(real), trial["id"])

    def test_every_job_of_both_kits_has_its_record_and_its_display_step(self):
        for q in (self.q, self.q7):
            recs = self.gen7.records(q)
            self.assertEqual(list(recs), ["md6"])
            want = [c for j in q["jobs"] for c in (j["id"] + "-begin", j["id"], j["id"] + "-hz-begin", j["id"] + "-hz")]
            self.assertEqual(list(recs["md6"]), want)

    def test_the_generators_import_only_the_standard_library_and_the_battery_s_generator(self):
        for path, own in ((GEN_RUN7, set()), (GEN_RUN7_TRIAL, {"gen_p208_run7"})):
            tree = ast.parse(path.read_text())
            names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
            self.assertEqual({n for n in names if n.split(".")[0] not in sys.stdlib_module_names}, own)


class TrialCheckRun7Test(TrialKitRun7Base):
    """tools/trial_check.py RESULTS TRIAL_EXPECT_RUN7.json --group a, on the first expectation (before trial 1) unless a test says otherwise"""
    JOB = T7 + "md-iso-L"
    GV_ERROR = {"identifier": "MATLAB:x:y", "message": "m", "top": "GraphVar_GroupCommunity_Plot_HZ:60"}
    check = TrialCheckRun6Test.check
    find = staticmethod(TrialCheckRun6Test.find)
    drop = staticmethod(TrialCheckRun6Test.drop)

    def good(self, expect=None):
        return good_records(expect or self.expect7, "a")

    def run_check(self, records, expect=None):
        return self.check(records, "a", expect or self.expect7)

    def test_a_complete_trial_passes(self):
        self.assertEqual((self.expect7["battery"], self.expect7["groups"], self.expect7["driver"]),
                         ("p208-run7", RUN7_GROUPS, "drivers/ref_p208_run6.m"))
        code, out = self.run_check(self.good())
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("TRIAL_CHECK_PASS group=a\n"), out)
        self.assertIn(f"\nANY_ERROR_SPECS {len(self.q7['jobs'])}\n", out)

    def test_the_committed_table_passes_too(self):
        code, out = self.run_check(self.good(self.table7), self.table7)
        self.assertEqual(code, 0, out)

    def test_any_error_is_on_every_display_step_and_nowhere_else(self):
        specs = self.expect7["parts"]["md6"]
        want = {j["id"] + "-hz" for j in self.q7["jobs"]}
        self.assertEqual({c for c, s in specs.items() if s.get("any_error")}, want)
        self.assertEqual({c for c, s in specs.items() if s.get("as_read")}, want)
        self.assertFalse([c for c, s in specs.items() if s["error"] is not None or {"nested", "may_fail", "optional_if_error_of"} & set(s)])

    def test_a_graphvar_error_is_allowed_in_a_display_step_and_never_in_a_job(self):
        rec = self.good()
        self.find(rec, self.JOB + "-hz")["error"] = dict(self.GV_ERROR)
        code, out = self.run_check(rec)
        self.assertEqual(code, 0, out)
        self.assertIn(f"- md6: {self.JOB}-hz: MATLAB:x:y at GraphVar_GroupCommunity_Plot_HZ:60\n", out)
        for jb in self.q7["jobs"]:
            rec = self.good()
            self.find(rec, jb["id"])["error"] = dict(self.GV_ERROR)
            self.assertEqual(self.run_check(rec)[0], 1, jb["id"])

    def test_a_missing_display_step_fails(self):
        rec = self.good()
        self.drop(rec, self.JOB + "-hz")
        code, out = self.run_check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn(f"md6: {self.JOB}-hz: no record", out)

    def test_the_outcome_table_replaces_any_error_by_the_exact_outcome(self):
        error = {"identifier": "MATLAB:x:y", "top": "GraphVar_GroupCommunity_Plot_HZ:60"}
        known = dict({c: None for c in self.gen7.any_error_cases(self.q7)}, **{self.JOB + "-hz": error})
        table = dict(self.expect7, parts=self.gen7.records(self.q7, known))
        code, out = self.run_check(self.good(table), table)
        self.assertEqual(code, 0, out)
        self.assertIn("\nANY_ERROR_SPECS 0\n", out)
        self.assertEqual(self.run_check(self.good(), table)[0], 1)               # the table's error did not come
        rec = self.good(table)
        self.find(rec, T7 + "md-names-L-hz")["error"] = dict(self.GV_ERROR)      # an error where the table has none
        self.assertEqual(self.run_check(rec, table)[0], 1)

    def test_a_harness_error_is_never_allowed(self):
        tops = {"P208 identifier": {"identifier": "P208:x:y", "message": "m", "top": "GroupCommunity:10"},
                "driver function": {"identifier": "MATLAB:x:y", "message": "m", "top": "make_workspace:700"},
                "driver main": {"identifier": "MATLAB:x:y", "message": "m", "top": "ref_p208_run6:70"},
                "run-5 common": {"identifier": "MATLAB:x:y", "message": "m", "top": "p208_label_name:12"},
                "recorder": {"identifier": "MATLAB:x:y", "message": "m", "top": "modularity_louvain_cOut_und:9"},
                "no top frame": {"identifier": "MATLAB:x:y", "message": "m"}}
        for why, error in tops.items():
            rec = self.good()
            self.find(rec, self.JOB + "-hz")["error"] = dict(error)
            code, out = self.run_check(rec)
            self.assertEqual(code, 1, f"{why}\n{out}")
            self.assertRegex(out, rf"(?m)^- md6: {re.escape(self.JOB)}-hz: harness error ", why)


class TrialVerdictRun7Test(TrialKitRun7Base):
    """tools/trial_check.py verdict on the run-7 lane: battery p208-run7, one group"""
    RUN, SHA = "7373", "f" * 40

    def verdict(self, draws=2, differ=False, prefix=RUN7_DRAW):
        with scratch_dir() as tmp:
            tmp = pathlib.Path(tmp)
            zips = tmp / "zips"
            zips.mkdir()
            jobs, listing = [], []
            for d in range(1, draws + 1):
                o = "ubuntu-24.04"
                jobs.append({"name": f"battery ({o}, {d}, a)", "conclusion": "success", "steps": []})
                digit = "8" if differ and d == 2 else "9"
                members = {"cpu.txt": "CPU approved: AMD EPYC 7763 64-Core Processor\n", "gate/gate_open.txt": "GRAPH_GATE_OPEN_OK\n",
                           "gate/gate_close.txt": "GRAPH_GATE_PASS\n", "trial_check.txt": "TRIAL_CHECK_PASS group=a\n",
                           "outputs_sha256.txt": digit * 64 + "  p208_md6.jsonl\n" + "2" * 64 + " blobs (concatenated)\n"}
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                    for member, text in members.items():
                        archive.writestr(member, text)
                name = f"{prefix}{o}-{d}-a-a1"
                (zips / f"{name}.zip").write_bytes(buffer.getvalue())
                listing.append({"id": d, "name": name, "expired": False,
                                "digest": "sha256:" + hashlib.sha256(buffer.getvalue()).hexdigest(),
                                "workflow_run": {"id": int(self.RUN), "head_sha": self.SHA}})
            (tmp / "jobs.jsonl").write_text("".join(json.dumps(j) + "\n" for j in jobs))
            (tmp / "artifacts.jsonl").write_text("".join(json.dumps(a) + "\n" for a in listing))
            (tmp / "expect.json").write_text(self.first)
            env = {k: v for k, v in os.environ.items() if k != "GITHUB_STEP_SUMMARY"}
            run = run_py(TRIAL_CHECK, "verdict", tmp / "jobs.jsonl", tmp / "artifacts.jsonl", zips, self.RUN, "1", self.SHA, "success",
                         tmp / "expect.json", env=env)
            return run.returncode, run.stdout

    def test_the_lane_passes_with_two_equal_draws(self):
        code, out = self.verdict()
        self.assertEqual(code, 0, out)
        self.assertTrue(out.rstrip().endswith("TRIAL_VERDICT_PASS"), out)
        self.assertIn("## P2-08 trial verdict (p208-run7)", out)
        self.assertIn(f"ANY_ERROR_SPECS {len(self.q7['jobs'])} ", out)

    def test_one_approved_draw_is_coverage(self):
        code, out = self.verdict(draws=1)
        self.assertEqual(code, 3, out)
        self.assertTrue(out.rstrip().endswith("TRIAL_VERDICT_COVERAGE"), out)

    def test_draws_that_differ_fail(self):
        code, out = self.verdict(differ=True)
        self.assertEqual(code, 1, out)
        self.assertIn("p208_md6.jsonl", out)

    def test_another_lane_s_draw_records_fail(self):
        code, out = self.verdict(prefix=RUN6_DRAW)
        self.assertEqual(code, 1, out)
        self.assertTrue(out.rstrip().endswith("TRIAL_VERDICT_FAIL"), out)


class P208Run7WorkflowShapeTest(unittest.TestCase):
    """ref-p208-run7.yml (2 OS x 15 draws, one group) and trial-p208-run7.yml (2 x 6): run 6's step md6 on run 7's folders"""
    REAL = (WORKFLOWS / "ref-p208-run7.yml").read_text()
    TEXT = (WORKFLOWS / "trial-p208-run7.yml").read_text()

    def test_the_one_driver_call_is_run_6_s_on_run_7_s_folders(self):
        for text, run6, end in ((self.REAL, P208Run6WorkflowShapeTest.REAL, ""), (self.TEXT, P208Run6WorkflowShapeTest.TEXT, "-trial")):
            steps = TrialWorkflowShapeTest.battery_steps(text)
            self.assertEqual([s[:3] for s in steps], [("md6", "a", 20)])
            command = [s[3] for s in TrialWorkflowShapeTest.battery_steps(run6) if s[0] == "md6"][0]
            for folder in ("cases", "results"):
                self.assertIn(f"'{folder}/p208-run6{end}'", command)
                command = command.replace(f"'{folder}/p208-run6{end}'", f"'{folder}/p208-run7{end}'")
            self.assertEqual(steps[0][3], command)
            self.assertTrue(command.startswith(RELEASE_CHECK + "maxNumCompThreads(1); addpath('drivers'); ref_p208_run6("))
            self.assertEqual(len(re.findall(r"ref_p208\w*\(", text)), 1)
            self.assertNotIn("continue-on-error", text)
            self.assertNotRegex(text, r"p208-run6")

    def test_matrix_and_job_caps(self):
        draws = ", ".join(map(str, range(1, 16)))
        self.assertIn(f"os: [ubuntu-22.04, ubuntu-24.04]\n        draw: [{draws}]\n        group: [a]\n", self.REAL)
        self.assertIn("os: [ubuntu-22.04, ubuntu-24.04]\n        draw: [1, 2, 3, 4, 5, 6]\n        group: [a]\n", self.TEXT)
        self.assertIn("\n    timeout-minutes: 60\n", self.REAL)
        self.assertIn("\n    timeout-minutes: 120\n", self.TEXT)
        for text in (self.REAL, self.TEXT):
            self.assertIn("\n    name: battery (${{ matrix.os }}, ${{ matrix.draw }}, ${{ matrix.group }})\n", text)
            self.assertIn("fail-fast: false", text)

    def test_same_environment_and_input_hashes(self):
        def top(text):
            return text.split("\njobs:\n")[0].split("\nenv:\n")[1]
        self.assertEqual(top(self.TEXT), top(self.REAL))
        self.assertEqual(top(self.REAL), top(P208Run6WorkflowShapeTest.REAL))
        for text, kit in ((self.REAL, "p208-run7"), (self.TEXT, "p208-run7-trial")):
            self.assertIn("products: Statistics_and_Machine_Learning_Toolbox", text)
            self.assertIn(f"(cd cases/{kit} && find . -type f | LC_ALL=C sort | xargs sha256sum) | tee results/{kit}/inputs_sha256.txt\n", text)
            self.assertIn("find drivers/p208 drivers/p208r4 drivers/p208run5 drivers/p208run6 -type f | LC_ALL=C sort | xargs sha256sum "
                          f"| tee -a results/{kit}/inputs_sha256.txt\n", text)
        self.assertIn("sha256sum tools/gen_p208_run7.py tools/gen_p208_run6.py tools/gen_p208.py tools/p208_make_logged.py "
                      "drivers/ref_p208_run6.m | tee -a", self.REAL)
        self.assertIn("sha256sum tools/gen_p208_run7_trial.py tools/p208_make_logged.py drivers/ref_p208_run6.m | tee -a", self.TEXT)
        self.assertIn("python3 -I tools/gen_p208_run7.py cases/p208-run7\n", self.REAL)
        self.assertIn("python3 -I tools/gen_p208_run7_trial.py cases/p208-run7-trial\n", self.TEXT)

    def test_artifacts_check_and_verdict(self):
        tail = "-${{ matrix.os }}-${{ matrix.draw }}-${{ matrix.group }}"
        self.assertIn(f"name: p208-run7{tail}\n          path: results/p208-run7\n", self.REAL)
        self.assertIn(f"name: trial-draw-p208-run7{tail}-a${{{{ github.run_attempt }}}}", self.TEXT)
        self.assertIn(f"name: trial-p208-run7{tail}\n", self.TEXT)
        self.assertIn('python3 -I tools/trial_check.py results/p208-run7-trial cases/p208-run7-trial/TRIAL_EXPECT_RUN7.json --group '
                      '"${{ matrix.group }}" | tee results/p208-run7-trial/trial_check.txt', self.TEXT)
        self.assertIn('fetch-list "$v/artifacts.jsonl" "$RUN" "$ATTEMPT" p208-run7 > "$v/fetch.txt"', self.TEXT)
        self.assertIn('python3 -I tools/gen_p208_run7_trial.py "$v/kit"', self.TEXT)
        self.assertIn('"$RUNNER_TEMP/verdict/kit/TRIAL_EXPECT_RUN7.json"', self.TEXT)
        self.assertNotIn("trial", self.REAL.lower().replace("trial-p208-run7.yml has passed", ""))

    def test_the_groups_are_those_of_trial_expect(self):
        groups = {}
        for part, group, *_ in TrialWorkflowShapeTest.battery_steps(self.TEXT):
            groups.setdefault(group, []).append(part)
        self.assertEqual(groups, RUN7_GROUPS)
        self.assertEqual(groups, load_module("gen_p208_run7_trial_for_groups", GEN_RUN7_TRIAL).GROUPS)

    def test_every_trial_step_after_the_cpu_guard_is_skipped_on_refusal(self):
        body = WorkflowTest.jobs(None, self.TEXT)["battery"]
        steps = re.split(r"\n      - ", body.split("\n    steps:\n", 1)[1])
        cpu = [i for i, s in enumerate(steps) if s.startswith("id: cpu\n")]
        self.assertEqual(len(cpu), 1)
        for step in steps[cpu[0] + 1:-1]:
            cond = re.search(r"\n        if: \$\{\{ (.*) \}\}\n", "\n" + step)
            self.assertTrue(cond and TrialWorkflowShapeTest.APPROVED in cond.group(1), step.splitlines()[0])
        self.assertIn("if: ${{ always() && steps.cpu.outputs.approved != '' }}", steps[-1])


if __name__ == "__main__":
    unittest.main()
