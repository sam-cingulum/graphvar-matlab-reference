"""Self-test of lead ruling E2 in tools/check_g3_static.py and tools/g3_record_taint.py (no MATLAB; nothing is executed).

Ruling E2 (19 Dec 2026): per-job seconds and VmHWM go only to results/session/timing/<role>.tsv, never into a record of results/g3, and
no other value that changes from run to run (time, memory, process or host name, an absolute runner path) may reach a record. Here:
the committed drivers pass; every mutation (a broken copy of the drivers that writes such a value into a record) makes the check
fail with an E2 message naming the file; and the snippets show what the taint reading accepts and refuses.
Run: python3 -I -B tools/test_g3_static.py -v
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import g3_record_taint as T  # noqa: E402

TIMING = ("timing", "peak_kb")


def leaks(text, name="x.m", timing=()):
    return T.record_leaks(text, name, timing)


class Snippets(unittest.TestCase):
    def test_a_time_in_a_record_is_a_leak(self):
        for body in ("rec.notes.s = toc(t0);", "rec.notes.s = round(1000 * toc(t0));", "rec.notes.d = datestr(now);",
                     "rec.outputs.c = clock;", "rec.notes.c = cputime;", "rec.notes.p = feature('getpid');",
                     "rec.notes.h = hostname;", "rec.notes.kb = g3_record('peak');", "rec.notes.w = pwd;",
                     "rec.notes.h = getenv('RUNNER_NAME');", "G3LV.t = now;", "P210.when = datetime('now');",
                     "rec.notes.m = peak_kb();", "rec.notes.t = posixtime(datetime);", "rec.a = etime(clock, t0);"):
            self.assertTrue(leaks("function r = f(t0)\n" + body + "\nend\n"), body)

    def test_the_two_retired_fields_are_refused_by_name_even_with_a_constant(self):
        for body in ("rec.notes.seconds_x1000 = 0;", "rec.notes.vmhwm_kb = 'unknown';", "rec.notes = struct('seconds_x1000', 3);",
                     "x = struct('vmhwm_kb', 1);"):
            self.assertTrue(leaks("function r = f()\n" + body + "\nend\n"), body)

    def test_a_time_reaches_a_record_through_locals_cells_and_structs(self):
        chains = ("a = toc(t0);\nb = a / 1000;\nrec.notes.x = b;", "e = struct('s', toc(t0));\nrec.notes.contract = {e};",
                  "c = {};\nc{end + 1} = clock;\nrec.notes.c = c;", "secs = 3;\nrec.notes.s = secs;",
                  "q.t = now;\nrec.notes.q = q;", "[a, b] = size(zeros(2));\nk = tic;\nrec.notes.k = k;")
        for body in chains:
            self.assertTrue(leaks("function r = f(t0)\n" + body + "\nend\n"), body)

    def test_a_time_passed_to_g3_record_other_than_timing_or_to_jsonencode_is_a_leak(self):
        self.assertTrue(leaks("function r = f(t0)\ng3_record('emit', out, outDir, toc(t0));\nend\n"))
        self.assertTrue(leaks("function r = f(t0)\nx = toc(t0);\ng3_record('enc', outDir, x, id, 'f');\nend\n"))
        self.assertTrue(leaks("function r = f()\nfprintf(fid, '%s', jsonencode(struct('a', now)));\nend\n"))

    def test_the_timing_line_may_use_a_time_and_a_local_may_hold_one(self):
        ok = ("function r = f(role, part, job, t0)\nsecs = round(1000 * toc(t0)) / 1000;\ng3_record('timing', role, part, job, secs);\n"
              "if ~isempty(role), g3_record('timing', role, part, job, secs); end\nend\n")
        self.assertEqual(leaks(ok), [])
        self.assertEqual(leaks("function [rec, secs] = f(ctx)\nrec = g3_record('new', 'a', 'job');\nsecs = toc(tic);\nend\n"), [])
        self.assertEqual(leaks("function f()\nt = tic;\nrun_it();\ng3_record('timing', 'clean', 'p', '*', toc(t));\nend\n"), [])

    def test_the_timing_writer_of_g3_record_is_the_one_place_a_source_is_read(self):
        text = "function varargout = g3_record(c)\nend\nfunction kb = peak_kb()\nkb = fileread('/proc/self/status');\nend\n" \
               "function timing(role, seconds)\nline = sprintf('%s', seconds, peak_kb());\nrec.t = peak_kb();\nend\n"
        self.assertTrue(leaks(text, "g3_record.m"))
        self.assertEqual(leaks(text, "g3_record.m", TIMING), [])

    def test_comments_and_strings_are_not_code(self):
        ok = ("function r = f()\n% rec.notes.s = toc(t0);\nrec.notes.msg = 'toc and now and clock are words';   % rec.notes.q = now\n"
              "rec.notes.t = A';   % clock\nrec.notes.u = [1 2]';\nrec.notes.v = 'it''s % not a comment';\nend\n")
        self.assertEqual(leaks(ok), [])

    def test_continuation_lines_are_one_statement(self):
        self.assertTrue(leaks("function r = f(t0)\nrec.notes.s = round( ...\n    1000 * toc(t0));\nend\n"))
        self.assertTrue(leaks("function r = f()\nrec.notes = struct('a', 1, ...\n    'b', clock);\nend\n"))

    def test_a_which_path_must_be_cleaned(self):
        self.assertTrue(leaks("function r = f(c, ctx)\nrec.notes.which = which(c.fn);\nend\n"))
        self.assertEqual(leaks("function r = f(c, ctx)\nrec.notes.which = g3_record('path', which(c.fn), ctx);\nend\n"), [])
        self.assertEqual(leaks("function r = f(c, ctx)\nrec.notes.which = clean_path(which(c.fn), ctx);\nend\n"), [])

    def test_a_local_in_another_function_does_not_taint_this_one(self):
        text = "function a()\nu = toc(tic);\nend\nfunction rec = b()\nu = 1;\nrec.notes.n = u;\nend\n"
        self.assertEqual(leaks(text), [])
        self.assertTrue(leaks("function rec = a()\nu = toc(tic);\nrec.notes.n = u;\nend\n"))


class Mutations(unittest.TestCase):
    """A broken copy of the drivers must fail the static check; the unbroken copy must pass."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="g3static")
        cls.base = pathlib.Path(cls.tmp.name)
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def tree(self):
        Mutations.n += 1
        root = self.base / f"t{Mutations.n}"
        (root / "tools").mkdir(parents=True)
        for name in ("check_g3_static.py", "g3_record_taint.py"):
            shutil.copy(HERE / name, root / "tools" / name)
        shutil.copytree(REPO / "drivers", root / "drivers")
        return root

    def run_check(self, root):
        return subprocess.run([sys.executable, "-I", "-B", str(root / "tools" / "check_g3_static.py")], capture_output=True, text=True)

    def edit(self, root, rel, old, new):
        path = root / "drivers" / rel
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count(old), 1, (rel, old))
        path.write_text(text.replace(old, new), encoding="utf-8")

    def append(self, root, rel, text):
        path = root / "drivers" / rel
        path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")

    def assertBroken(self, root, needle):
        run = self.run_check(root)
        self.assertEqual(run.returncode, 1, run.stdout[-600:] + run.stderr[-600:])
        self.assertIn("E2:", run.stdout)
        self.assertIn(needle, run.stdout)

    def test_the_committed_drivers_pass(self):
        run = self.run_check(self.tree())
        self.assertEqual(run.returncode, 0, run.stdout[-1500:] + run.stderr[-600:])
        self.assertIn("0 failure(s)", run.stdout)

    JOB_SECS = "secs = round(1000 * toc(t0)) / 1000;"

    def test_toc_written_into_rec_notes_of_the_job_record_fails(self):
        root = self.tree()
        self.edit(root, "g3/g3_job.m", self.JOB_SECS + "   %", self.JOB_SECS + "\nrec.notes.elapsed = toc(t0);   %")
        self.assertBroken(root, "g3_job.m g3_job: the record field rec.notes.elapsed is assigned from")

    def test_the_two_retired_job_fields_fail(self):
        root = self.tree()
        self.edit(root, "g3/g3_job.m", self.JOB_SECS + "   %", "rec.notes.seconds_x1000 = round(1000 * toc(t0));\n"
                  "rec.notes.vmhwm_kb = g3_record('peak');\nsecs = round(1000 * toc(t0)) / 1000;   %")
        run = self.run_check(root)
        self.assertEqual(run.returncode, 1)
        for need in ("rec.notes.seconds_x1000 is assigned from", "rec.notes.vmhwm_kb is assigned from g3_record('peak')"):
            self.assertIn(need, run.stdout)

    def test_the_local_seconds_in_a_record_through_a_second_variable_fails(self):
        root = self.tree()
        self.edit(root, "g3/g3_job.m", self.JOB_SECS + "   %", self.JOB_SECS + "\nms = secs * 1000;\nrec.notes.ms = ms;   %")
        self.assertBroken(root, "g3_job.m g3_job: the record field rec.notes.ms is assigned from ms")

    def test_a_clock_in_the_function_level_record_fails(self):
        root = self.tree()
        self.edit(root, "g3/g3_fn.m", "    rec.notes.which = g3_record('path', which(c.fn), ctx);\n",
                  "    rec.notes.which = g3_record('path', which(c.fn), ctx);\n    rec.notes.when = datestr(now);\n")
        self.assertBroken(root, "g3_fn.m g3_fn: the record field rec.notes.when is assigned from")

    def test_an_uncleaned_which_path_in_the_function_record_fails(self):
        root = self.tree()
        self.edit(root, "g3/g3_fn.m", "g3_record('path', which(c.fn), ctx)", "which(c.fn)")
        self.assertBroken(root, "holds a which(...) path that does not go through clean_path")

    def test_a_process_number_in_the_env_record_fails(self):
        root = self.tree()
        self.append(root, "g3/part_env.m", "\nfunction rec = e2_probe(rec)\nrec.notes.pid = feature('getpid');\nend\n")
        self.assertBroken(root, "part_env.m e2_probe: the record field rec.notes.pid is assigned from feature('getpid'")

    def test_a_time_in_the_driver_globals_fails(self):
        root = self.tree()
        self.edit(root, "ref_g3.m", "G3LV = struct('calls', 0, 'signed', 0, 'pass', 0, 'pass3', 0, 'first', '');\ncapture_originals",
                  "G3LV = struct('calls', 0, 'signed', 0, 'pass', 0, 'pass3', 0, 'first', '');\nG3LV.started = clock;\ncapture_originals")
        self.assertBroken(root, "ref_g3.m ref_g3: the record field G3LV.started is assigned from clock")

    def test_a_time_in_the_record_writer_fails_but_not_in_its_timing_writer(self):
        root = self.tree()
        self.edit(root, "g3/g3_record.m", "function emit(out, outDir, rec)\n", "function emit(out, outDir, rec)\nrec.stamp = now;\n")
        self.assertBroken(root, "g3_record.m emit: the record field rec.stamp is assigned from now")

    def test_a_time_in_a_p210_wrapper_log_fails(self):
        root = self.tree()
        self.append(root, "p210/common/p210_call.m", "\nfunction e2_probe()\nglobal P210\nP210.t = toc(tic);\nend\n")
        self.assertBroken(root, "p210_call.m e2_probe: the record field P210.t is assigned from")

    def test_dropping_the_timing_line_fails(self):
        root = self.tree()
        self.edit(root, "ref_g3.m", "g3_record('timing', role, part, job.id, secs);", "disp(secs);")
        self.assertBroken(root, "ref_g3.m does not write the job's timing line from the local secs")
        root = self.tree()
        self.edit(root, "g3/g3_job.m", "function [rec, secs] = g3_job(ctx, job)", "function rec = g3_job(ctx, job)")
        self.assertBroken(root, "g3_job does not return its seconds as the second output")

    def test_the_timing_writer_must_keep_its_columns(self):
        root = self.tree()
        self.edit(root, "g3/g3_record.m", "role, part, job, seconds, peak_kb());", "role, part, job, seconds, 0);")
        self.assertBroken(root, "g3_record.m timing writer changed")


if __name__ == "__main__":
    unittest.main()
