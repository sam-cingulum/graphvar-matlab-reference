"""Lead ruling E2 (19 Dec 2026), as a static check: nothing that changes from run to run may reach a record of results/g3.

The pair gate compares results/g3 byte for byte between the clean and the probed run, and the draws are compared with each other, so a record
must not hold a time, a memory peak, a process number or a host name. Per-job seconds and VmHWM go to results/session/timing/<role>.tsv
only (g3_record 'timing'). This module reads MATLAB driver text (nothing is executed) and reports, per file:

  1. a SOURCE (tic, toc, clock, now, datetime, cputime, etime, datenum, datestr, date, posixtime, getpid, hostname, g3_record('peak'),
     peak_kb) or a TAINTED variable (assigned, directly or through other assignments, from a source, or named like one: secs, seconds, kb,
     t0 ...) on the right of an assignment whose left side is a RECORD (rec, P210, G3LV and anything built into them);
  2. a source or tainted variable in a call of g3_record other than 'timing', or in jsonencode(...);
  3. the field names seconds_x1000 and vmhwm_kb written as strings or fields in code;
  4. `which(...)` assigned to a record without going through clean_path(...) or g3_record('path', ...) (an absolute runner path).

A tainted variable may be a plain local and may be the seconds argument of g3_record('timing', ...). Comments are ignored.
"""
import re

SOURCES = ("tic", "toc", "clock", "now", "datetime", "cputime", "etime", "datenum", "datestr", "date", "posixtime", "getpid", "hostname",
           "peak_kb", "pwd", "tempname", "tempdir", "userpath", "computer")
# a source named by a string argument
STRING_SOURCES = (r"\bfeature\s*\(\s*'(?:getpid|memstats|memory)'", r"\bgetenv\s*\(\s*'(?:HOSTNAME|RUNNER_NAME|RUNNER_TEMP|HOME|USER|PWD|GITHUB_[A-Z_]+)'")
# a local that holds a time or a memory peak, whatever it was assigned from (a function's second output is not a visible source)
TAINTED_NAMES = {"secs", "seconds", "kb", "vmhwm", "elapsed", "t0", "t1", "tstart", "tend", "dt", "pid", "host"}
RECORD_ROOTS = {"rec", "P210", "G3LV"}
BANNED_FIELDS = ("seconds_x1000", "vmhwm_kb")
KEYWORDS = {"if", "elseif", "else", "for", "while", "switch", "case", "otherwise", "try", "catch", "end", "function", "return", "parfor"}
IDENT = re.compile(r"(?<![\w.])[A-Za-z_]\w*")


def code_lines(text):
    """The logical lines of MATLAB text: comments removed, continuation lines (...) joined; strings kept, comments inside strings kept."""
    out, cur = [], ""
    for raw in text.split("\n"):
        line = strip_comment(raw)
        cont = line.rstrip().endswith("...")
        if cont:
            line = line.rstrip()[:-3]
        cur += line + (" " if cont else "")
        if not cont:
            if cur.strip():
                out.append(cur)
            cur = ""
    if cur.strip():
        out.append(cur)
    return out


def is_quote_start(prev):
    """A ' opens a string unless it follows an identifier character, a closing bracket, a dot or another quote (transpose)."""
    return prev == "" or not (prev.isalnum() or prev in "_)]}.'")


def strip_comment(line):
    """Cut at the first % outside a single-quoted string; a trailing ... (continuation) is kept."""
    in_str, prev, i = False, "", 0
    while i < len(line):
        ch = line[i]
        if in_str:
            if ch == "'":
                if line[i + 1: i + 2] == "'":
                    i += 2
                    continue
                in_str = False
        elif ch == "'" and is_quote_start(prev):
            in_str = True
        elif ch == "%":
            return line[:i]
        prev = "" if ch.isspace() else ch
        i += 1
    return line


def blank_strings(s):
    """The text with the inside of every single-quoted string removed ('' stays an empty string)."""
    out, in_str, prev, i = [], False, "", 0
    while i < len(s):
        ch = s[i]
        if in_str:
            if ch == "'":
                if s[i + 1: i + 2] == "'":
                    i += 2
                    continue
                in_str = False
                out.append("'")
        elif ch == "'" and is_quote_start(prev):
            in_str = True
            out.append("'")
        else:
            out.append(ch)
        prev = "" if ch.isspace() else ch
        i += 1
    return "".join(out)


def split_statements(line):
    """Top-level statements of one logical line: split on ; and , outside brackets and strings."""
    out, depth, cur, in_str, prev = [], 0, [], False, ""
    i = 0
    while i < len(line):
        ch = line[i]
        if in_str:
            cur.append(ch)
            if ch == "'":
                if line[i + 1: i + 2] == "'":
                    cur.append("'")
                    i += 2
                    continue
                in_str = False
        elif ch == "'" and is_quote_start(prev):
            in_str = True
            cur.append(ch)
        elif ch in "([{":
            depth += 1
            cur.append(ch)
        elif ch in ")]}":
            depth -= 1
            cur.append(ch)
        elif ch in ";," and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        prev = "" if ch.isspace() else ch
        i += 1
    out.append("".join(cur))
    return [s.strip() for s in out if s.strip()]


ASSIGN = re.compile(r"^(?:(?:else|try|otherwise)\s+)?(\[[^\]=]*\]|[A-Za-z_]\w*(?:\s*\([^=]*?\)|\s*\{[^=]*?\}|\.\w+|\.\([^)]*\))*)\s*=(?!=)\s*(.*)$", re.S)


def assignments(text):
    """[(lhs names, lhs text, rhs text, statement)] of every assignment statement; strings are kept in the rhs."""
    found = []
    for line in code_lines(text):
        for st in split_statements(line):
            m = ASSIGN.match(st)
            if not m or re.match(r"(if|elseif|while|switch|case)\b", st):
                continue
            lhs = m.group(1)
            names = [n for n in IDENT.findall(blank_strings(lhs)) if n not in KEYWORDS] if lhs.startswith("[") else [IDENT.findall(lhs)[0]]
            root_names = names if lhs.startswith("[") else names[:1]
            found.append((root_names, lhs, m.group(2), st))
    return found


def sources_in(rhs, tainted):
    """Names of the sources and tainted variables the expression uses."""
    code = blank_strings(rhs)
    hit = {n for n in IDENT.findall(code) if n in SOURCES or n in tainted}
    if re.search(r"\bg3_record\s*\(\s*'peak'", rhs):
        hit.add("g3_record('peak')")
    for pattern in STRING_SOURCES:
        m = re.search(pattern, rhs)
        if m:
            hit.add(m.group(0).replace(" ", ""))
    return hit


def functions_of(text):
    """[(name, text)] of the functions of a file: from each 'function' line to the next one."""
    marks = [m for m in re.finditer(r"^function\b[^\n]*", text, re.M)]
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        name = re.search(r"(\w+)\s*(?:\(|$)", m.group(0).split("=")[-1])
        out.append((name.group(1) if name else "?", text[m.start():end]))
    return out or [("?", text)]


def taint_of(text):
    """The variables of one function that hold a time, a memory peak or anything computed from one (flow-insensitive, to a fixed point)."""
    asg = assignments(text)
    tainted = set(TAINTED_NAMES)
    changed = True
    while changed:
        changed = False
        for names, _lhs, rhs, _st in asg:
            if sources_in(rhs, tainted):
                for n in names:
                    if n not in tainted and n not in RECORD_ROOTS:
                        tainted.add(n)
                        changed = True
    return tainted


def record_leaks(text, name, timing_functions=()):
    """The E2 findings of one MATLAB file, as messages. timing_functions: local functions that may use a source (g3_record.m's own
    timing writer and VmHWM reader, which write the timing line and nothing else)."""
    errs = []
    for fname, body in functions_of(text):
        if fname in timing_functions:
            continue
        tainted = taint_of(body)
        for names, lhs, rhs, st in assignments(body):
            root = names[0] if names else ""
            hit = sources_in(rhs, tainted)
            if root in RECORD_ROOTS and hit:
                errs.append("E2: %s %s: the record field %s is assigned from %s" % (name, fname, one_line(lhs), ", ".join(sorted(hit))))
            if root in RECORD_ROOTS and re.search(r"\bwhich\s*\(", blank_strings(rhs)) and "clean_path(" not in rhs \
                    and not re.search(r"g3_record\s*\(\s*'path'", rhs):
                errs.append("E2: %s %s: the record field %s holds a which(...) path that does not go through clean_path or g3_record('path')"
                            % (name, fname, one_line(lhs)))
        for line in code_lines(body):
            for st in split_statements(line):
                code = blank_strings(st)
                if re.match(r"g3_record\s*\(", st) and not re.match(r"g3_record\s*\(\s*'timing'", st):
                    if sources_in(st[st.index("("):], tainted):
                        errs.append("E2: %s %s: a time or memory value is passed to g3_record other than 'timing': %s" % (name, fname, one_line(st)))
                if re.search(r"\bjsonencode\s*\(", code) and sources_in(code[code.index("jsonencode"):], tainted):
                    errs.append("E2: %s %s: jsonencode of a time or memory value: %s" % (name, fname, one_line(st)))
                for f in BANNED_FIELDS:
                    if re.search(r"\b%s\b|'%s'" % (f, f), st):
                        errs.append("E2: %s %s: the name %s is in code (lead ruling E2: time and memory go to the timing file only)" % (name, fname, f))
    seen = set()
    return [e for e in errs if not (e in seen or seen.add(e))]


def one_line(s):
    return re.sub(r"\s+", " ", s)[:100]
