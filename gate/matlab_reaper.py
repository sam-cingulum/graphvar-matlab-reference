"""No MATLAB process outlives its step. Python 3 stdlib; python3 -I -B (never writes a bytecode file into the watched gate folder).

usage:
  matlab_reaper.py check LOG ROLE STEP [WAIT_S]
      Before a MATLAB step: assert that no MATLAB process is running. Polls for up to WAIT_S seconds (default 20) so that a
      process that is still exiting is not counted. Any process still there is recorded in LOG (phase "before") and the
      command exits 1; the workflow then does not run the step. Kills nothing.
  matlab_reaper.py reap LOG ROLE STEP [GRACE_S [WAIT_S]]
      After a MATLAB step (even one that failed or timed out): first wait up to WAIT_S seconds (default 20, the same poll as
      check) for MATLAB processes that are still exiting normally to leave by themselves; one that left in that time is not
      recorded and does not fail the step. Every one still there after the wait is an orphan: it gets TERM, then (after up to
      GRACE_S seconds, default 10) KILL if it is still there, and is recorded in LOG (phase "after"). Exit 0 when none was
      there, 1 when at least one was found and is gone, 2 when one survived KILL. It refuses to signal anything outside
      GitHub Actions (GITHUB_ACTIONS must be "true"), so it can never kill a process on a workstation.
      Exit 3 is never a result: usage, a refusal (bad role or step, GITHUB_ACTIONS not true, a malformed LOG) and any unexpected
      exception (printed to stderr) end with 3, so exit 1 means only "found" and nothing a workflow accepts hides a failure.
      ROLE "gate" (STEP "open") is the census of what gate/open's probes left behind: the workflow runs it after gate/open and
      treats exit 1 as recorded-and-fine, exit 2 as failure. check never takes ROLE "gate".

LOG (results/session/timing/matlab_orphans.tsv) is created with its first line "matlab-orphans-v1" and gets one line per
process found: "<phase><TAB><role><TAB><step><TAB><pid><TAB><comm><TAB><kill_needed><TAB><result>"
  phase        before (found by check) or after (found by reap)
  role         clean or probed (gate for the census after gate/open, step open);  step  the session step name (e.g. f10_268)
  comm         the process's command name (/proc/<pid>/comm)
  kill_needed  1 when TERM did not end it and KILL was sent, else 0 (always 0 for "before")
  result       present (before), terminated (gone after TERM), killed (gone after KILL), survived (still there after KILL)
A MATLAB process is one whose command name is MATLAB or matlab (the engine, and the wrapper script that starts it) and that is
neither a zombie nor this command or one of its ancestors. The command line is never read, so nothing a job typed lands in LOG.

words.py steps --orphans LOG reads the "after" lines of the clean role: a clean step that left a process is not a success.
"""
import os
import pathlib
import re
import signal
import sys
import time
import traceback

HEADER = "matlab-orphans-v1"
COMMS = ("MATLAB", "matlab")
PHASES = ("before", "after")
ROLES = ("clean", "probed")
REAP_ROLES = ROLES + ("gate",)         # gate: the census after gate/open (reap only)
RESULTS = ("present", "terminated", "killed", "survived")
STEP_NAME = re.compile(r"[a-z][a-z0-9_]{0,31}")
ROW = re.compile(r"(before|after)\t(clean|probed|gate)\t([a-z][a-z0-9_]{0,31})\t([1-9][0-9]*)\t([A-Za-z0-9_.+-]{1,15})\t([01])\t"
                 r"(present|terminated|killed|survived)")
DEFAULT_WAIT_S = 20.0
DEFAULT_GRACE_S = 10.0
KILL_WAIT_S = 5.0
POLL_S = 0.2
MAX_ROUNDS = 3                      # children a killed MATLAB left are found and ended in the next round


def ancestors(proc, pid):
    """pid and the pids above it, from /proc/<pid>/stat (a field after the ')' that ends the command name)."""
    out = set()
    while pid > 0 and pid not in out:
        out.add(pid)
        try:
            text = (pathlib.Path(proc) / str(pid) / "stat").read_text()
            pid = int(text[text.rindex(")") + 2:].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return out


def scan(proc="/proc", me=None):
    """[(pid, comm)] of the live MATLAB processes under PROC (a /proc, or a copy of its shape), sorted by pid."""
    skip = ancestors(proc, os.getpid() if me is None else me)
    found = []
    for entry in sorted(pathlib.Path(proc).iterdir(), key=lambda p: p.name):
        if not entry.name.isdigit() or int(entry.name) in skip:
            continue
        try:
            comm = (entry / "comm").read_text().rstrip("\n")
            stat = (entry / "stat").read_text()
        except OSError:
            continue                                  # gone while scanning
        state = stat[stat.rindex(")") + 2:].split()[0] if ")" in stat else "?"
        if comm in COMMS and state != "Z":
            found.append((int(entry.name), comm))
    return sorted(found)


def append(log, phase, role, step, rows):
    """Add LOG's lines for ROWS [(pid, comm, kill_needed, result)], creating LOG with its header first."""
    log = pathlib.Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    if not log.exists():
        log.write_text(HEADER + "\n")
    with open(log, "a") as f:
        for pid, comm, kill, result in rows:
            line = f"{phase}\t{role}\t{step}\t{pid}\t{comm}\t{kill}\t{result}"
            assert ROW.fullmatch(line), line
            f.write(line + "\n")


def check_args(role, step, roles=ROLES):
    if role not in roles or not STEP_NAME.fullmatch(step):
        names = " or ".join(roles)
        raise SystemExit(f"matlab_reaper.py: ROLE is {names} and STEP a lower-case session step name, got {role!r} {step!r}")


def gone(proc, pids):
    live = {pid for pid, _ in scan(proc)}
    return [p for p in pids if p not in live]


def wait_gone(proc, pids, seconds, sleep=time.sleep, clock=time.monotonic):
    """The pids of PIDS still running after at most SECONDS."""
    end = clock() + seconds
    left = list(pids)
    while left:
        left = [p for p in left if p not in gone(proc, left)]
        if not left or clock() >= end:
            break
        sleep(POLL_S)
    return left


def check(log, role, step, wait_s=DEFAULT_WAIT_S, proc="/proc", sleep=time.sleep, clock=time.monotonic):
    check_args(role, step)
    end = clock() + wait_s
    found = scan(proc)
    while found and clock() < end:
        sleep(POLL_S)
        found = scan(proc)
    if not found:
        print(f"matlab_reaper: no MATLAB process is running before {role} step {step}")
        return 0
    append(log, "before", role, step, [(pid, comm, 0, "present") for pid, comm in found])
    for pid, comm in found:
        print(f"::error title=MATLAB already running::{role} step {step}: pid {pid} ({comm}) is running before the step starts")
    return 1


def reap(log, role, step, grace_s=DEFAULT_GRACE_S, proc="/proc", kill=os.kill, sleep=time.sleep, clock=time.monotonic,
         wait_s=DEFAULT_WAIT_S):
    check_args(role, step, REAP_ROLES)
    if proc == "/proc" and os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit("matlab_reaper.py: reap signals processes only inside GitHub Actions (GITHUB_ACTIONS is not true)")
    end = clock() + wait_s                       # a MATLAB that is still exiting normally is not an orphan: give it time to go
    while scan(proc) and clock() < end:
        sleep(POLL_S)
    rows = []
    survived = False
    for _ in range(MAX_ROUNDS):
        found = scan(proc)
        if not found:
            break
        comm = dict(found)
        for pid in comm:
            try:
                kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        left = wait_gone(proc, list(comm), grace_s, sleep, clock)
        for pid in left:
            try:
                kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        after_kill = wait_gone(proc, left, KILL_WAIT_S, sleep, clock)
        for pid in comm:
            if pid in after_kill:
                rows.append((pid, comm[pid], 1, "survived"))
                survived = True
            elif pid in left:
                rows.append((pid, comm[pid], 1, "killed"))
            else:
                rows.append((pid, comm[pid], 0, "terminated"))
        if survived:
            break
    if not rows:
        print(f"matlab_reaper: no MATLAB process left after {role} step {step}")
        return 0
    append(log, "after", role, step, rows)
    ended = {"terminated": "was terminated", "killed": "was killed (KILL was needed)", "survived": "is STILL RUNNING after KILL"}
    for pid, name, _kill_needed, result in rows:
        print(f"::error title=MATLAB outlived its step::{role} step {step}: pid {pid} ({name}) was still running after the step "
              f"and {ended[result]}")
    return 2 if survived else 1


def read_log(path):
    """[(phase, role, step, pid, comm, kill_needed, result)] of a LOG, refusing anything but the exact format; [] when
    there is no LOG (no MATLAB step ran)."""
    path = pathlib.Path(path)
    if not path.exists():
        return []
    text = path.read_text()
    lines = text.split("\n")
    if lines[-1] != "" or lines[0] != HEADER:
        raise SystemExit(f"matlab_reaper.py: {path} is not a {HEADER} file")
    rows = []
    for line in lines[1:-1]:
        if not ROW.fullmatch(line):
            raise SystemExit(f"matlab_reaper.py: {path}: malformed line {line[:80]!r}")
        f = line.split("\t")
        rows.append((f[0], f[1], f[2], int(f[3]), f[4], int(f[5]), f[6]))
    return rows


def run(argv):
    cmd, args = (argv[1], argv[2:]) if len(argv) > 1 else (None, [])
    try:
        extra = float(args[3]) if len(args) in (4, 5) else None
    except ValueError:
        extra = -1.0
    try:
        wait = float(args[4]) if len(args) == 5 else None
    except ValueError:
        wait = -1.0
    if cmd == "check" and len(args) in (3, 4) and (extra is None or extra >= 0):
        return check(args[0], args[1], args[2], DEFAULT_WAIT_S if extra is None else extra)
    if cmd == "reap" and len(args) in (3, 4, 5) and (extra is None or extra >= 0) and (wait is None or wait >= 0):
        return reap(args[0], args[1], args[2], DEFAULT_GRACE_S if extra is None else extra,
                    wait_s=DEFAULT_WAIT_S if wait is None else wait)
    raise SystemExit(__doc__)


def main(argv):
    """The exit code: 0 nothing found, 1 found (check: still running; reap: found and gone), 2 a process survived KILL (reap), and
    3 for anything that is not a result: usage, a refusal (bad role or step, GITHUB_ACTIONS not true, a bad LOG) and any unexpected
    exception. So a workflow that accepts reap's exit 1 never swallows a failure of the tool itself (a SystemExit message or an
    uncaught exception would otherwise be exit 1)."""
    try:
        return run(argv)
    except SystemExit as e:
        if e.code is not None and not isinstance(e.code, int):
            print(e.code, file=sys.stderr)
        return 3
    except Exception:                                                     # noqa: BLE001 - every other failure is exit 3, never 1
        traceback.print_exc()
        return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv))
