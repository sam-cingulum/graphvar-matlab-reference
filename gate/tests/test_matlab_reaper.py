"""Tests of gate/matlab_reaper.py: a fabricated /proc for the logic, and (in GitHub Actions only, where the tool may signal) real
processes named MATLAB. Python 3 stdlib; python3 -I -B gate/tests/test_matlab_reaper.py -v"""
import contextlib
import io
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest

GATE = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(GATE))
import matlab_reaper as mr  # noqa: E402

IN_ACTIONS = os.environ.get("GITHUB_ACTIONS") == "true"


class Clock:
    """A clock and a sleep that moves it, so no test waits."""
    def __init__(self):
        self.now = 0.0

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s


class FakeProc:
    """A /proc of fabricated processes: pid -> (comm, state, ppid, on TERM, on KILL); each signal does what the process does."""
    def __init__(self, root):
        self.root = pathlib.Path(root)
        self.signals = []
        self.behaviour = {}

    def add(self, pid, comm, state="S", ppid=1, term="exit", kill="exit"):
        d = self.root / str(pid)
        d.mkdir()
        (d / "comm").write_text(comm + "\n")
        (d / "stat").write_text(f"{pid} ({comm}) {state} {ppid} {pid} {pid} 0 -1 4194304 0 0 0 0\n")
        self.behaviour[pid] = (term, kill)

    def remove(self, pid):
        shutil.rmtree(self.root / str(pid), ignore_errors=True)

    def kill(self, pid, sig):
        self.signals.append((pid, sig))
        if not (self.root / str(pid)).exists():
            raise ProcessLookupError(pid)
        action = self.behaviour[pid][0 if sig == signal.SIGTERM else 1]
        if action == "exit":
            self.remove(pid)
        elif action == "zombie":
            (self.root / str(pid) / "stat").write_text(f"{pid} (x) Z 1 {pid} {pid} 0 -1 0\n")
        elif isinstance(action, tuple) and action[0] == "child":         # dies, leaving a MATLAB child behind
            self.remove(pid)
            self.add(action[1], "MATLAB", ppid=1)


class ReaperTests(unittest.TestCase):
    def setUp(self):
        base = pathlib.Path(os.environ.get("TMPDIR") or GATE)
        self.dir = pathlib.Path(tempfile.mkdtemp(dir=base))
        (self.dir / "proc").mkdir()
        self.proc = FakeProc(self.dir / "proc")
        self.log = self.dir / "timing" / "matlab_orphans.tsv"
        self.clock = Clock()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def say(self, fn, *args, **kw):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = fn(*args, **kw)
        return rc, out.getvalue()

    def check(self, step="f1", wait=20.0, role="clean"):
        return self.say(mr.check, self.log, role, step, wait, str(self.proc.root), self.clock.sleep, self.clock.time)

    def reap(self, step="f1", grace=10.0, role="clean", wait=20.0):
        return self.say(mr.reap, self.log, role, step, grace, str(self.proc.root), self.proc.kill, self.clock.sleep, self.clock.time,
                        wait_s=wait)

    def lines(self):
        return self.log.read_text().splitlines()

    # ---------------------------------------------------------------------------------------------- what is a MATLAB process
    def test_only_a_live_process_named_matlab_counts(self):
        p = self.proc
        p.add(100, "MATLAB")
        p.add(101, "matlab")
        p.add(102, "python3")
        p.add(103, "MATLAB", state="Z")                                  # a zombie is dead
        p.add(104, "matlab_helper")                                      # other names are not MATLAB
        p.add(105, "MATLAB", state="D")                                  # uninterruptible but alive
        (p.root / "self").mkdir()
        (p.root / "self" / "comm").write_text("MATLAB\n")                # not a pid
        self.assertEqual(mr.scan(str(p.root), me=1), [(100, "MATLAB"), (101, "matlab"), (105, "MATLAB")])

    def test_the_reaper_and_its_ancestors_are_never_matlab(self):
        p = self.proc
        p.add(200, "MATLAB", ppid=1)
        p.add(201, "MATLAB", ppid=200)                                   # this command (its comm is wrong on purpose)
        self.assertEqual(mr.scan(str(p.root), me=201), [])
        self.assertEqual(mr.scan(str(p.root), me=999), [(200, "MATLAB"), (201, "MATLAB")])

    def test_a_process_that_vanishes_while_scanned_is_ignored(self):
        p = self.proc
        p.add(300, "MATLAB")
        (p.root / "301").mkdir()                                         # no comm, no stat: gone
        self.assertEqual(mr.scan(str(p.root), me=1), [(300, "MATLAB")])

    # ---------------------------------------------------------------------------------------------- check (before a step)
    def test_check_passes_and_writes_nothing_when_no_matlab_runs(self):
        self.proc.add(1, "systemd")
        rc, out = self.check()
        self.assertEqual(rc, 0)
        self.assertIn("no MATLAB process is running before clean step f1", out)
        self.assertFalse(self.log.exists())

    def test_check_fails_and_records_a_running_matlab_and_kills_nothing(self):
        self.proc.add(400, "MATLAB")
        rc, out = self.check(step="f10_268", role="probed")
        self.assertEqual(rc, 1)
        self.assertIn("::error title=MATLAB already running::probed step f10_268: pid 400 (MATLAB)", out)
        self.assertEqual(self.lines(), ["matlab-orphans-v1", "before\tprobed\tf10_268\t400\tMATLAB\t0\tpresent"])
        self.assertEqual(self.proc.signals, [])
        self.assertGreaterEqual(self.clock.now, 20.0)                    # it waited the whole time

    def test_check_gives_a_process_that_is_still_exiting_time_to_go(self):
        self.proc.add(500, "MATLAB")
        sleeps = []

        def sleep(s):
            sleeps.append(s)
            if len(sleeps) == 3:
                self.proc.remove(500)
            self.clock.sleep(s)
        rc, _ = self.say(mr.check, self.log, "clean", "env", 20.0, str(self.proc.root), sleep, self.clock.time)
        self.assertEqual((rc, len(sleeps), self.log.exists()), (0, 3, False))

    # ---------------------------------------------------------------------------------------------- reap (after a step)
    def test_reap_with_nothing_left_is_silent_and_exits_0(self):
        rc, out = self.reap()
        self.assertEqual((rc, self.log.exists()), (0, False))
        self.assertIn("no MATLAB process left after clean step f1", out)
        self.assertEqual(self.proc.signals, [])

    def test_reap_gives_a_matlab_that_is_still_exiting_time_to_leave_and_then_records_nothing(self):
        self.proc.add(510, "MATLAB")
        self.proc.add(511, "matlab")
        sleeps = []

        def sleep(s):
            sleeps.append(s)
            if len(sleeps) == 3:
                self.proc.remove(510)
            if len(sleeps) == 7:
                self.proc.remove(511)
            self.clock.sleep(s)
        rc, out = self.say(mr.reap, self.log, "clean", "env", 10.0, str(self.proc.root), self.proc.kill, sleep, self.clock.time)
        self.assertEqual((rc, len(sleeps), self.log.exists(), self.proc.signals), (0, 7, False, []))     # no signal, no row, no failure
        self.assertIn("no MATLAB process left after clean step env", out)
        self.assertNotIn("::error", out)

    def test_reap_signals_nothing_before_the_wait_is_over_and_records_what_is_still_there(self):
        self.proc.add(520, "MATLAB")                                      # never leaves by itself
        self.proc.add(521, "MATLAB")                                      # leaves 5 s in

        def sleep(s):
            if self.clock.now >= 5.0:
                self.proc.remove(521)
            self.clock.sleep(s)
        first = [None]
        real_kill = self.proc.kill

        def kill(pid, sig):
            first[0] = self.clock.now if first[0] is None else first[0]
            real_kill(pid, sig)
        rc, _ = self.say(mr.reap, self.log, "probed", "f2", 10.0, str(self.proc.root), kill, sleep, self.clock.time)
        self.assertEqual(rc, 1)
        self.assertGreaterEqual(first[0], 20.0)
        self.assertEqual(self.proc.signals, [(520, signal.SIGTERM)])
        self.assertEqual(self.lines()[1:], ["after\tprobed\tf2\t520\tMATLAB\t0\tterminated"])

    def test_reap_with_a_zero_wait_signals_at_once(self):
        self.proc.add(530, "MATLAB")
        rc, _ = self.reap(wait=0.0)
        self.assertEqual((rc, self.proc.signals, self.clock.now), (1, [(530, signal.SIGTERM)], 0.0))

    def test_the_gate_census_reaps_what_the_probes_left_and_check_refuses_that_role(self):
        self.proc.add(540, "MATLAB", term="ignore", kill="exit")
        rc, _ = self.reap(step="open", role="gate")
        self.assertEqual((rc, self.lines()[1:]), (1, ["after\tgate\topen\t540\tMATLAB\t1\tkilled"]))
        self.proc.add(541, "MATLAB", term="ignore", kill="ignore")
        rc, _ = self.reap(step="open", role="gate")
        self.assertEqual((rc, self.lines()[-1]), (2, "after\tgate\topen\t541\tMATLAB\t1\tsurvived"))     # only a survivor is exit 2
        with self.assertRaises(SystemExit):
            self.check(step="open", role="gate")
        self.assertEqual([r[1:3] for r in mr.read_log(self.log)], [("gate", "open"), ("gate", "open")])

    def test_reap_terminates_a_process_that_obeys_term(self):
        self.proc.add(600, "MATLAB")
        rc, out = self.reap(step="env")
        self.assertEqual(rc, 1)
        self.assertEqual(self.proc.signals, [(600, signal.SIGTERM)])
        self.assertEqual(self.lines(), ["matlab-orphans-v1", "after\tclean\tenv\t600\tMATLAB\t0\tterminated"])
        self.assertIn("pid 600 (MATLAB) was still running after the step and was terminated", out)
        self.assertNotIn("KILL was needed", out)

    def test_reap_sends_kill_after_the_grace_to_a_process_that_ignores_term(self):
        self.proc.add(700, "MATLAB", term="ignore", kill="exit")
        self.proc.add(701, "matlab", term="exit")
        rc, out = self.reap(step="f4", grace=10.0)
        self.assertEqual(rc, 1)
        self.assertEqual(self.proc.signals, [(700, signal.SIGTERM), (701, signal.SIGTERM), (700, signal.SIGKILL)])
        self.assertGreaterEqual(self.clock.now, 10.0)                    # the whole grace passed before KILL
        self.assertEqual(self.lines()[1:], ["after\tclean\tf4\t700\tMATLAB\t1\tkilled", "after\tclean\tf4\t701\tmatlab\t0\tterminated"])
        self.assertIn("pid 700 (MATLAB) was still running after the step and was killed (KILL was needed)", out)

    def test_reap_exits_2_when_a_process_survives_kill(self):
        self.proc.add(800, "MATLAB", term="ignore", kill="ignore")
        rc, out = self.reap()
        self.assertEqual(rc, 2)
        self.assertEqual(self.lines()[1:], ["after\tclean\tf1\t800\tMATLAB\t1\tsurvived"])
        self.assertIn("is STILL RUNNING after KILL", out)

    def test_reap_ends_the_children_a_killed_matlab_left_behind(self):
        self.proc.add(900, "MATLAB", term=("child", 901))
        rc, _ = self.reap(step="f5")
        self.assertEqual(rc, 1)
        self.assertEqual(self.lines()[1:], ["after\tclean\tf5\t900\tMATLAB\t0\tterminated", "after\tclean\tf5\t901\tMATLAB\t0\tterminated"])
        self.assertEqual(mr.scan(str(self.proc.root), me=1), [])

    def test_a_zombie_after_the_signal_is_gone(self):
        self.proc.add(950, "MATLAB", term="zombie")
        rc, _ = self.reap()
        self.assertEqual((rc, self.lines()[1:]), (1, ["after\tclean\tf1\t950\tMATLAB\t0\tterminated"]))

    def test_the_log_gets_one_header_and_every_later_line(self):
        self.proc.add(1000, "MATLAB")
        self.reap(step="f1")
        self.proc.add(1001, "MATLAB")
        self.reap(step="f2", role="probed")
        self.assertEqual(self.lines(), ["matlab-orphans-v1", "after\tclean\tf1\t1000\tMATLAB\t0\tterminated",
                                        "after\tprobed\tf2\t1001\tMATLAB\t0\tterminated"])
        rows = mr.read_log(self.log)
        self.assertEqual([(r[0], r[1], r[2], r[3], r[4], r[5], r[6]) for r in rows],
                         [("after", "clean", "f1", 1000, "MATLAB", 0, "terminated"), ("after", "probed", "f2", 1001, "MATLAB", 0, "terminated")])

    def test_reap_never_signals_outside_github_actions(self):
        self.proc.add(1100, "MATLAB")
        with mock_env(GITHUB_ACTIONS=None):
            with self.assertRaises(SystemExit) as c:
                mr.reap(self.log, "clean", "f1", 1.0, "/proc", self.proc.kill, self.clock.sleep, self.clock.time)
        self.assertIn("only inside GitHub Actions", str(c.exception))
        with mock_env(GITHUB_ACTIONS="false"):
            with self.assertRaises(SystemExit):
                mr.reap(self.log, "clean", "f1", 1.0, "/proc", self.proc.kill, self.clock.sleep, self.clock.time)
        self.assertEqual(self.proc.signals, [])

    # ---------------------------------------------------------------------------------------------- the format and the command line
    def test_bad_roles_steps_and_logs_are_refused(self):
        for role, step in (("other", "f1"), ("clean", "F1"), ("clean", "f10-268"), ("clean", ""), ("clean", "1f")):
            with self.assertRaises(SystemExit, msg=(role, step)):
                self.check(step=step, role=role)
        self.assertEqual(mr.read_log(self.dir / "none.tsv"), [])
        bad = self.dir / "bad.tsv"
        for text in ("", "matlab-orphans-v2\n", "matlab-orphans-v1", "matlab-orphans-v1\nafter\tclean\tf1\t0\tMATLAB\t0\tkilled\n",
                     "matlab-orphans-v1\nlater\tclean\tf1\t5\tMATLAB\t0\tkilled\n", "matlab-orphans-v1\nafter\tclean\tf1\t5\tMATLAB x\t0\tkilled\n",
                     "matlab-orphans-v1\nafter\tclean\tf1\t5\tMATLAB\t2\tkilled\n"):
            bad.write_text(text)
            with self.assertRaises(SystemExit, msg=text):
                mr.read_log(bad)

    def test_the_command_line(self):
        for argv in (["x"], ["x", "check"], ["x", "kill", "a", "clean", "f1"], ["x", "reap", "a", "clean", "f1", "-1"],
                     ["x", "reap", "a", "clean", "f1", "soon"], ["x", "check", "a", "clean", "f1", "1", "2"],
                     ["x", "reap", "a", "clean", "f1", "1", "-2"], ["x", "reap", "a", "clean", "f1", "1", "soon"],
                     ["x", "reap", "a", "clean", "f1", "1", "2", "3"], ["x", "check", "a", "gate", "open"]):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(mr.main(argv), 3, msg=argv)                  # usage and refusals are exit 3, never 1
            self.assertNotEqual(err.getvalue(), "", argv)

    def test_exit_1_means_only_found_so_refusals_and_exceptions_are_exit_3(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            for argv in (["x", "reap", str(self.log), "other", "open"], ["x", "reap", str(self.log), "gate", "Open"],
                         ["x", "check", str(self.log), "gate", "open"]):
                self.assertEqual(mr.main(argv), 3, msg=argv)
            with mock_env(GITHUB_ACTIONS="false"):                              # a refusal to signal
                self.assertEqual(mr.main(["x", "reap", str(self.log), "gate", "open"]), 3)
        self.assertIn("only inside GitHub Actions", err.getvalue())
        self.assertFalse(self.log.exists())
        err = io.StringIO()
        real = mr.scan
        try:
            mr.scan = lambda *a, **k: 1 // 0                                    # an unexpected exception
            with contextlib.redirect_stderr(err), mock_env(GITHUB_ACTIONS="true"):
                self.assertEqual(mr.main(["x", "reap", str(self.log), "gate", "open", "1", "0"]), 3)
        finally:
            mr.scan = real
        self.assertIn("ZeroDivisionError", err.getvalue())
        bad = self.dir / "bad.tsv"                                              # a malformed log is a refusal as well
        bad.write_text("nonsense\n")
        with self.assertRaises(SystemExit):
            mr.read_log(bad)

    @staticmethod
    def nested_same_quote(src):
        """The f-strings of SRC that reuse their own quote inside a replacement field (Python 3.12 syntax; 3.10 and 3.11 cannot
        import it). Python 3.12+ tokenizes f-strings in parts, older ones as one STRING token that already failed to compile."""
        import tokenize
        if sys.version_info < (3, 12):
            try:
                compile(src, "x", "exec")
            except SyntaxError as e:
                return [f"SyntaxError on this Python: {e.msg}"]
            return []
        bad, stack = [], []
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            name = tokenize.tok_name[tok.type]
            if name == "FSTRING_START":
                if stack and tok.string[-1] == stack[-1]:
                    bad.append(tok.line.strip())
                stack.append(tok.string[-1])
            elif name == "FSTRING_END":
                stack.pop()
            elif name == "STRING" and stack and tok.string[-1] == stack[-1] and tok.string[:1] in "\"'bBrRuU":
                bad.append(tok.line.strip())
        return bad

    def test_the_module_is_python_3_10_clean_for_the_ubuntu_22_04_runners(self):
        """ubuntu-22.04 runs Python 3.10: an f-string that reuses its own quote inside a replacement field is a SyntaxError there,
        at import, and every check and reap would then exit 1. The checker finds the pattern, and the module has none."""
        import ast
        self.assertEqual(len(self.nested_same_quote('x = f"a {" or ".join(r)} b"\n')), 1)
        self.assertEqual(self.nested_same_quote("x = f\"a {', '.join(r)} b\"\n"), [])
        src = (GATE / "matlab_reaper.py").read_text()
        self.assertEqual(self.nested_same_quote(src), [])
        ast.parse(src, feature_version=(3, 10))

    def test_the_tool_reads_comm_only_and_the_log_holds_no_command_line(self):
        text = (GATE / "matlab_reaper.py").read_text()
        self.assertNotIn("cmdline", text)
        self.assertNotIn("subprocess", text)
        self.assertNotIn("pkill", text)
        self.assertNotIn("killall", text)


@contextlib.contextmanager
def mock_env(**changes):
    old = {k: os.environ.get(k) for k in changes}
    try:
        for k, v in changes.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


@unittest.skipUnless(IN_ACTIONS, "real processes named MATLAB: only where the tool may signal (GitHub Actions, or a PID namespace)")
class LiveTests(unittest.TestCase):
    """Real processes: copies of /bin/sleep and /bin/sh named MATLAB, started by this test and ended by the tool."""
    def setUp(self):
        base = pathlib.Path(os.environ.get("TMPDIR") or GATE)
        self.dir = pathlib.Path(tempfile.mkdtemp(dir=base))
        self.log = self.dir / "timing" / "matlab_orphans.tsv"
        self.started = []

    def tearDown(self):
        for p in self.started:
            if p.poll() is None:
                p.kill()
            p.wait()
        shutil.rmtree(self.dir, ignore_errors=True)

    def start(self, kind, *args):
        exe = self.dir / ("MATLAB" if kind == "sleep" else "matlab")
        shutil.copy(shutil.which("sleep" if kind == "sleep" else "sh"), exe)
        p = subprocess.Popen([str(exe), *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.started.append(p)
        # exec has happened once /proc/<pid>/comm carries the new name
        for _ in range(100):
            if (pathlib.Path("/proc") / str(p.pid) / "comm").read_text().strip() == exe.name:
                break
            subprocess.run(["sleep", "0.05"])
        return p

    def run_tool(self, *args):
        return subprocess.run([sys.executable, "-I", "-B", str(GATE / "matlab_reaper.py"), *args], capture_output=True, text=True, timeout=60)

    def test_a_running_matlab_is_found_before_and_reaped_after(self):
        p = self.start("sleep", "600")
        before = self.run_tool("check", str(self.log), "clean", "f1", "1")
        self.assertEqual(before.returncode, 1, before.stdout + before.stderr)
        self.assertIn(f"pid {p.pid} (MATLAB)", before.stdout)
        after = self.run_tool("reap", str(self.log), "clean", "f1", "5", "1")
        self.assertEqual(after.returncode, 1, after.stdout + after.stderr)
        self.assertEqual(p.wait(timeout=10), -signal.SIGTERM)
        self.assertEqual(self.log.read_text().splitlines(),
                         ["matlab-orphans-v1", f"before\tclean\tf1\t{p.pid}\tMATLAB\t0\tpresent", f"after\tclean\tf1\t{p.pid}\tMATLAB\t0\tterminated"])
        again = self.run_tool("reap", str(self.log), "clean", "f2", "1", "1")
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)

    def test_a_matlab_that_ignores_term_is_killed_after_the_grace(self):
        p = self.start("sh", "-c", "trap '' TERM; while :; do sleep 1; done")
        done = self.run_tool("reap", str(self.log), "probed", "f4", "2", "1")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(p.wait(timeout=10), -signal.SIGKILL)
        self.assertEqual(self.log.read_text().splitlines()[1:], [f"after\tprobed\tf4\t{p.pid}\tmatlab\t1\tkilled"])
        self.assertIn("KILL was needed", done.stdout)


if __name__ == "__main__":
    unittest.main()
