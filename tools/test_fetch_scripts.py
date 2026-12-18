"""Self-test of tools/fetch_graphvar.sh and tools/fetch_bct.sh: a failed transfer is tried up to 3 times (5 s, then 20 s apart) before the
next source; a download with the wrong SHA-256 is never tried again. No network and no real download: curl, sleep, sha256sum and unzip
are stubs first on the PATH, and each stub logs its calls. Run: python3 -I -B tools/test_fetch_scripts.py -v
"""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

TOOLS = pathlib.Path(__file__).resolve().parent
GV_SHA = "81d6a889aa8ec5a4c4604edfd98f2388d71cbba8cc93ce3ca982b3309894fb88"
BCT_SHA = "c6468c8cdc1e477064ec94cd62db5af5cfe5b03ea6311be236834eebb936a6ce"
MIRROR = "https://github.com/sam-cingulum/graphvar-matlab-reference/releases/download/graphvar-2.03a/GraphVar_2.03a.zip"
NITRC = "https://www.nitrc.org/frs/download.php/24261/GraphVar_2.03a.zip"

# Each stub takes its plan from a file: one word per call, in order ("7" = curl exits 7; "ok"; for sha256sum "ok" or "bad").
STUBS = {
    "curl": r'''#!/bin/bash
n=$(( $(cat "$STUB_DIR/curl.n" 2>/dev/null || echo 0) + 1 )); echo $n > "$STUB_DIR/curl.n"
out=""; url=""; prev=""
for a in "$@"; do if [ "$prev" = "-o" ]; then out="$a"; fi; prev="$a"; url="$a"; done
echo "$url|$*" >> "$STUB_DIR/curl.log"
step=$(sed -n "${n}p" "$STUB_DIR/curl.plan")
if [ -z "$step" ]; then step=ok; fi
if [ "$step" = ok ]; then echo "zip bytes" > "$out"; exit 0; fi
exit "$step"
''',
    "sleep": r'''#!/bin/bash
echo "$*" >> "$STUB_DIR/sleep.log"
''',
    "sha256sum": r'''#!/bin/bash
cat > /dev/null
n=$(( $(cat "$STUB_DIR/sha.n" 2>/dev/null || echo 0) + 1 )); echo $n > "$STUB_DIR/sha.n"
step=$(sed -n "${n}p" "$STUB_DIR/sha.plan")
if [ -z "$step" ]; then step=ok; fi
[ "$step" = ok ]
''',
    "unzip": r'''#!/bin/bash
dest=""; prev=""
for a in "$@"; do if [ "$prev" = "-d" ]; then dest="$a"; fi; prev="$a"; done
echo unzip >> "$STUB_DIR/unzip.log"
mkdir -p "$dest/GraphVar_2.03a/src" "$dest/2019_03_03_BCT"
touch "$dest/2019_03_03_BCT/charpath.m"
''',
}


class FetchScripts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="fetch-test-", dir=os.environ.get("RUNNER_TEMP") or None)
        self.addCleanup(self.tmp.cleanup)
        base = pathlib.Path(self.tmp.name)
        self.stubs, self.dest = base / "stubs", base / "dest"
        self.stubs.mkdir()
        (self.stubs / "bin").mkdir()
        for name, text in STUBS.items():
            path = self.stubs / "bin" / name
            path.write_text(text)
            path.chmod(0o755)

    def run_script(self, script, curl, sha=()):
        for name in ("curl.n", "curl.log", "sleep.log", "sha.n", "unzip.log"):
            (self.stubs / name).unlink(missing_ok=True)
        shutil.rmtree(self.dest, ignore_errors=True)
        (self.stubs / "curl.plan").write_text("".join(f"{s}\n" for s in curl))
        (self.stubs / "sha.plan").write_text("".join(f"{s}\n" for s in sha))
        env = {"PATH": f"{self.stubs / 'bin'}:/usr/bin:/bin", "STUB_DIR": str(self.stubs), "HOME": str(self.stubs)}
        return subprocess.run(["bash", str(TOOLS / script), str(self.dest)], capture_output=True, text=True, env=env)

    def log(self, name):
        path = self.stubs / name
        return path.read_text().splitlines() if path.exists() else []

    def urls(self):
        return [line.split("|")[0] for line in self.log("curl.log")]

    # --- BCT ---
    def test_bct_one_try_when_the_transfer_works(self):
        run = self.run_script("fetch_bct.sh", ["ok"])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((len(self.urls()), self.log("sleep.log")), (1, []))
        self.assertIn("BCT 2019-03-03 ready", run.stdout)

    def test_bct_retries_a_failed_transfer_twice_with_5_and_20_seconds(self):
        run = self.run_script("fetch_bct.sh", ["7", "7", "ok"])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((len(self.urls()), self.log("sleep.log")), (3, ["5", "20"]))
        self.assertIn("try 1 of 3 failed (curl exit 7)", run.stderr)
        self.assertEqual(self.log("unzip.log"), ["unzip"])

    def test_bct_stops_after_three_failed_transfers_and_unpacks_nothing(self):
        run = self.run_script("fetch_bct.sh", ["7", "7", "7", "ok"])
        self.assertEqual(run.returncode, 7, run.stderr)
        self.assertEqual((len(self.urls()), self.log("sleep.log")), (3, ["5", "20"]))
        self.assertEqual((self.log("unzip.log"), self.log("sha.n")), ([], []))

    def test_bct_never_retries_a_wrong_hash(self):
        run = self.run_script("fetch_bct.sh", ["ok", "ok", "ok"], sha=["bad", "ok"])
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual((len(self.urls()), self.log("sleep.log"), self.log("unzip.log")), (1, [], []))

    # --- GraphVar ---
    def test_graphvar_retries_the_first_source_before_the_second(self):
        run = self.run_script("fetch_graphvar.sh", ["7", "ok"])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((self.urls(), self.log("sleep.log")), ([MIRROR, MIRROR], ["5"]))
        self.assertIn(f"GraphVar_2.03a.zip from {MIRROR}: sha256 {GV_SHA} (pinned)", run.stdout)

    def test_graphvar_goes_to_the_next_source_after_three_failed_transfers(self):
        run = self.run_script("fetch_graphvar.sh", ["7", "7", "7", "ok"])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((self.urls(), self.log("sleep.log")), ([MIRROR] * 3 + [NITRC], ["5", "20"]))
        self.assertIn(f"from {NITRC}: sha256", run.stdout)

    def test_graphvar_fails_when_every_source_fails_three_times(self):
        run = self.run_script("fetch_graphvar.sh", ["7"] * 6)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertEqual((self.urls(), self.log("sleep.log")), ([MIRROR] * 3 + [NITRC] * 3, ["5", "20", "5", "20"]))
        self.assertEqual(self.log("unzip.log"), [])
        self.assertIn("no source gave GraphVar_2.03a.zip", run.stderr)

    def test_graphvar_never_retries_a_wrong_hash_it_tries_the_next_source(self):
        run = self.run_script("fetch_graphvar.sh", ["ok", "ok"], sha=["bad", "ok"])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((self.urls(), self.log("sleep.log")), ([MIRROR, NITRC], []))
        self.assertIn("not tried again from this source", run.stderr)
        run = self.run_script("fetch_graphvar.sh", ["ok", "ok", "ok"], sha=["bad", "bad", "ok"])
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertEqual((self.urls(), self.log("unzip.log")), ([MIRROR, NITRC], []))   # both refused for the hash: nothing unpacked

    def test_the_pins_and_the_hash_check_are_unchanged(self):
        gv, bct = (TOOLS / "fetch_graphvar.sh").read_text(), (TOOLS / "fetch_bct.sh").read_text()
        self.assertIn(f'want="{GV_SHA}"', gv)
        self.assertIn(f'want="{BCT_SHA}"', bct)
        self.assertIn('sha256sum -c --status -', gv)
        self.assertIn('sha256sum -c -', bct)
        for text in (gv, bct):
            self.assertIn("pause=(5 20)", text)
            self.assertIn("-ge 3", text)
        self.assertIn("--proto '=https' --proto-redir '=https'", gv)


if __name__ == "__main__":
    unittest.main()
