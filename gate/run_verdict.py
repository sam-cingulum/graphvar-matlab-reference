"""The verdict of a gated multi-draw run, from this attempt's jobs and draw records. Python 3 stdlib; python3 -I.

usage:
  run_verdict.py fetch-list ARTIFACTS.jsonl RUN ATTEMPT
      print "ID NAME" for each draw record of this attempt in the provider's artifact listing (one JSON object a
      line, as `gh api .../artifacts --jq '.artifacts[] | tojson'` writes it), for the workflow to fetch by id
  run_verdict.py judge JOBS.jsonl ARTIFACTS.jsonl ZIPS RUN ATTEMPT SHA REFERENCE_RESULT TITLE
               [--require MEMBER=FIRST_LINE]... [--member MEMBER]... [--outcomes MEMBER]
      judge the run; exit 0 only on PASS. Writes the summary to $GITHUB_STEP_SUMMARY. A record may hold only
      cpu.txt, refused.txt, gate/gate_open.txt, the --require members, the --member members and the --outcomes
      member. A member name is lower-case words joined by "/", ending .txt or .tsv; a --require member must end .txt
      and the --outcomes member .tsv.

--outcomes names a case-outcome table every approved-CPU draw must carry (firstblind/g2-timing/outcomes.py writes
it: a header, then one line per case: atlas, step, file, case, expect, outcome, words, identifier, message). The
draw FAILS if the table is missing or malformed, or if any case's outcome is MISSING, UNEXPECTED, DUPLICATE or
UNREADABLE, or is not RETURNED where the kit expects RETURNED, or is not REFUSED with exactly the identifier where
the kit expects a ruled refusal (expect REFUSED:<identifier>). The one other expectation, RETURNED|REFUSED:MATLAB:badsubscript
(G3 R29), passes a RETURNED case and a case REFUSED with exactly MATLAB:badsubscript, and nothing else. The summary counts the outcomes per atlas, step and
file over all approved draws and lists the distinct refusals, so no refused case can pass as a timing.

Each draw uploads a record `draw-<os>-<draw>-a<attempt>`: cpu.txt plus refused.txt (a refused CPU), or cpu.txt plus
the gate's and the battery's verdict files. The records are read only from archives fetched through the
repository's own run API, and nothing in an archive is trusted until its bytes have the SHA-256 digest the provider
lists for that artifact, the artifact belongs to this run and commit, and the archive holds only known member
names (regular files, stored or deflated, unencrypted, CRC checked).

The run FAILS if: an archive or listing check fails; a draw of this attempt has no record or a record matches no
draw; a refused draw did not end success; a draw carries both a refusal and an approval; an approved-CPU draw did
not end success or any --require member's first line is not the given text (default: gate/gate_close.txt =
GRAPH_GATE_PASS); the draws' matrix did not end success; or no draw landed on an approved CPU. Coverage (OS x CPU) is
reported, not required.
"""
import collections
import hashlib
import io
import json
import os
import pathlib
import re
import sys
import zipfile
import zlib

sys.dont_write_bytecode = True
HEX = re.compile(r"[0-9a-f]{64}")
DRAW_RECORD = re.compile(r"draw-(ubuntu-[0-9]{2}\.[0-9]{2})-([1-9][0-9]{0,2})-a([1-9][0-9]*)")
JOB = re.compile(r"reference \((ubuntu-[0-9]{2}\.[0-9]{2}), ([1-9][0-9]{0,2})\)")
MAX_ARCHIVE = 4 << 20
MAX_MEMBER = 4 << 20
BASE_MEMBERS = ("cpu.txt", "refused.txt")
DEFAULT_REQUIRE = (("gate/gate_close.txt", "GRAPH_GATE_PASS"),)
MEMBER_NAME = re.compile(r"[a-z0-9_]+(/[a-z0-9_]+)*\.(txt|tsv)")
OUTCOME_HEADER = "atlas\tstep\tfile\tcase\texpect\toutcome\twords\tidentifier\tmessage"
OUTCOMES = ("RETURNED", "REFUSED", "EMPTY", "UNREADABLE", "MISSING", "UNEXPECTED", "DUPLICATE")
OUTCOME_FIELD = re.compile(r"[A-Za-z0-9_.:-]+")
RULED_REFUSAL = re.compile(r"REFUSED:[A-Za-z0-9_.:-]+")   # a ruled refusal: must refuse with exactly this identifier
# The one other expectation (G3 R29, P2-11 section 8 ruling 3): the job returns, or refuses with exactly MATLAB:badsubscript,
# which is value-dependent there and outside the claim. Nothing else passes.
EITHER_R29 = "RETURNED|REFUSED:MATLAB:badsubscript"
EITHER_R29_IDENTIFIER = "MATLAB:badsubscript"


class VerdictError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise VerdictError(message)


def jsonl(path):
    return [json.loads(line) for line in pathlib.Path(path).read_text().splitlines() if line.strip()]


def this_attempt(artifacts, run, attempt, sha):
    """{name: (id, digest)} of this attempt's draw records; anything else of this run that looks like one refuses."""
    found = {}
    for artifact in artifacts:
        require(isinstance(artifact, dict) and isinstance(artifact.get("name"), str), "provider artifact identity")
        match = DRAW_RECORD.fullmatch(artifact["name"])
        if not artifact["name"].startswith("draw-"):
            continue
        require(match is not None, f"unexpected draw artifact name {artifact['name'][:80]!r}")
        if match[3] != attempt:
            continue                                   # another attempt's record, never read
        digest, run_info = artifact.get("digest"), artifact.get("workflow_run")
        require(type(artifact.get("id")) is int and artifact["id"] > 0, f"{artifact['name']}: provider artifact id")
        require(artifact.get("expired") is False and isinstance(digest, str) and digest.startswith("sha256:")
                and HEX.fullmatch(digest[7:]) is not None, f"{artifact['name']}: provider digest")
        require(isinstance(run_info, dict) and run_info.get("id") == int(run) and run_info.get("head_sha") == sha,
                f"{artifact['name']}: not an artifact of this run and commit")
        require(artifact["name"] not in found, f"{artifact['name']}: listed twice")
        found[artifact["name"]] = (artifact["id"], digest[7:])
    return found


def read_archive(path, digest, allowed):
    """{member: bytes} of a fetched archive whose bytes have the provider's digest and that holds only ALLOWED."""
    require(path.is_file() and not path.is_symlink(), f"{path.name}: archive missing")
    raw = path.read_bytes()
    require(len(raw) <= MAX_ARCHIVE, f"{path.name}: archive larger than {MAX_ARCHIVE} bytes")
    require(hashlib.sha256(raw).hexdigest() == digest, f"{path.name}: archive bytes differ from the provider digest")
    parents = {name.rsplit("/", 1)[0] + "/" for name in allowed if "/" in name}
    members = {}
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    require(info.filename in parents, f"{path.name}: unexpected folder {info.filename[:80]!r}")
                    continue
                require(info.filename in allowed and info.filename not in members,
                        f"{path.name}: unexpected member {info.filename[:80]!r}")
                require(info.flag_bits & 0x1 == 0 and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                        and info.file_size <= MAX_MEMBER, f"{path.name}: member {info.filename} kind or size")
                data = archive.read(info)              # checks the member CRC
                require(len(data) == info.file_size, f"{path.name}: member {info.filename} size")
                members[info.filename] = data
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError) as exc:
        raise VerdictError(f"{path.name}: not a readable zip: {exc}") from None
    return members


def first_line(data):
    if data is None:
        return None
    lines = data.decode("utf-8", errors="replace").splitlines()
    return lines[0].strip() if lines else ""


def read_outcomes(data):
    """(rows, bad): each row (atlas, step, file, case, expect, outcome, identifier, message) of a case-outcome table,
    and why each failing row fails. VerdictError if the table itself is malformed."""
    require(data is not None, "is missing")
    lines = data.decode("utf-8", errors="replace").splitlines()
    require(lines and lines[0] == OUTCOME_HEADER, "has no outcome header")
    require(len(lines) > 1, "has no cases")
    rows, bad = [], []
    for number, line in enumerate(lines[1:], 2):
        fields = line.split("\t")
        require(len(fields) == 9, f"line {number}: {len(fields)} fields, not 9")
        atlas, step, file, case, expect, outcome, words, identifier, message = fields
        require(all(OUTCOME_FIELD.fullmatch(f) for f in (atlas, step, file)) and case.strip() == case != "",
                f"line {number}: malformed names")
        require((expect in ("RETURNED", "ANY", "-", EITHER_R29) or RULED_REFUSAL.fullmatch(expect)) and outcome in OUTCOMES
                and re.fullmatch("[0-9]+", words), f"line {number}: malformed expect, outcome or words")
        rows.append((atlas, step, file, case, expect, outcome, identifier, message))
        ruled = expect.startswith("REFUSED:")
        if outcome in ("MISSING", "UNEXPECTED", "DUPLICATE", "UNREADABLE") or (expect == "RETURNED" and outcome != "RETURNED") \
                or (ruled and (outcome != "REFUSED" or identifier != expect[len("REFUSED:"):])) \
                or (expect == EITHER_R29 and not (outcome == "RETURNED" or (outcome == "REFUSED" and identifier == EITHER_R29_IDENTIFIER))):
            why = f"{outcome}" + (f" {identifier}" if identifier else "") + (f": {message[:120]}" if message else "")
            bad.append(f"n{atlas} {step}/{file} {case} {why}")
    return rows, bad


def outcome_summary(tables):
    """Markdown: outcome counts per (atlas, step, file) over all approved draws, then the distinct refusals: by
    identifier and message, except ruled refusals (expect REFUSED:<identifier>), which are counted by identifier with
    one example message."""
    counts = collections.defaultdict(collections.Counter)
    refusals = collections.Counter()
    examples = {}
    for rows in tables:
        for atlas, step, file, case, expect, outcome, identifier, message in rows:
            counts[(atlas, step, file)][outcome] += 1
            if outcome == "REFUSED":
                if expect.startswith("REFUSED:") or expect == EITHER_R29:
                    key = (atlas, step, file, identifier, "ruled refusal")
                    examples.setdefault(key, message[:120])
                else:
                    key = (atlas, step, file, identifier, message[:160])
                refusals[key] += 1
    out = ["", f"### Case outcomes ({len(tables)} approved draw(s) with an outcome table)", "",
           "| Atlas | Step | File | " + " | ".join(OUTCOMES) + " |", "|---|---|---|" + "---|" * len(OUTCOMES)]
    for key in sorted(counts):
        out.append("| " + " | ".join(key) + " | " + " | ".join(str(counts[key][o]) for o in OUTCOMES) + " |")
    if refusals:
        out += ["", "Refusals (case records whose `error` is set), by identifier and message:", "",
                "| Atlas | Step | File | Identifier | Message | Cases |", "|---|---|---|---|---|---|"]
        for (atlas, step, file, identifier, message), n in sorted(refusals.items())[:40]:
            cell = lambda t: (t or "-").replace("|", "\\|")
            example = examples.get((atlas, step, file, identifier, message))
            message = f"{message}, e.g. {example}" if example is not None else message
            out.append(f"| {atlas} | {step} | {file} | {cell(identifier)} | {cell(message)} | {n} |")
        if len(refusals) > 40:
            out.append(f"| ... | | | {len(refusals) - 40} more | | |")
    return out


def judge(jobs_file, artifacts_file, zips, run, attempt, sha, reference_result, title, requires, members=(),
          outcomes=None):
    problems = []
    draws = {}
    for job in jsonl(jobs_file):
        match = JOB.fullmatch(job.get("name") or "")
        if not match:
            continue
        key = (match[1], int(match[2]))
        if key in draws:
            problems.append(f"two jobs for {key[0]} draw {key[1]}")
        draws[key] = job.get("conclusion")
    if not draws:
        problems.append("no reference draws in this attempt")
    if reference_result != "success":
        problems.append(f"the reference draws ended '{reference_result}', not success")

    allowed = set(BASE_MEMBERS) | {member for member, _ in requires} | {"gate/gate_open.txt"} | set(members) \
        | ({outcomes} if outcomes else set())
    records = {}
    try:
        listed = this_attempt(jsonl(artifacts_file), run, attempt, sha)
    except VerdictError as exc:
        problems.append(str(exc))
        listed = {}
    known = {f"draw-{o}-{d}-a{attempt}" for o, d in draws}
    for name in sorted(set(listed) - known):
        problems.append(f"draw record {name} matches no draw of this attempt")
    for name in sorted(set(listed) & known):
        try:
            records[name] = read_archive(pathlib.Path(zips) / f"{name}.zip", listed[name][1], allowed)
        except (VerdictError, OSError) as exc:
            problems.append(str(exc))
            records[name] = None
    extra_zips = sorted(p.name for p in pathlib.Path(zips).iterdir()) if pathlib.Path(zips).is_dir() else []
    for name in extra_zips:
        if name.removesuffix(".zip") not in listed:
            problems.append(f"fetched archive {name} is not a listed draw record of this attempt")

    rows, approved, tables = [], 0, []
    for o, d in sorted(draws):
        label, conclusion = f"{o} draw {d}", draws[(o, d)]
        name = f"draw-{o}-{d}-a{attempt}"
        record = records.get(name)
        if record is None:
            problems.append(f"{label}: no readable draw record (job ended '{conclusion}')")
            rows.append((o, d, "unknown", "NO RECORD", conclusion))
            continue
        refusal = first_line(record.get("refused.txt"))
        cpu = None
        for line in record.get("cpu.txt", b"").decode("utf-8", errors="replace").splitlines():
            if line.startswith("CPU approved: "):
                cpu = line[len("CPU approved: "):].strip()
        refused = refusal is not None and refusal.startswith("REFUSED\t")
        verdicts = {member: first_line(record.get(member)) for member, _ in requires}
        if refused and not cpu and not any(v is not None for v in verdicts.values()):
            fields = refusal.split("\t")
            why = fields[2] if len(fields) > 2 else "?"
            cpu, state = (why[len("CPU rejected: "):] if why.startswith("CPU rejected: ") else why), "refused"
            if conclusion != "success":
                problems.append(f"{label}: refused draw ended '{conclusion}', not success")
        elif refused:
            state = "INCONSISTENT"
            problems.append(f"{label}: carries both a CPU refusal and an approval or verdict record")
        elif not cpu:
            state = "NO RECORD"
            problems.append(f"{label}: neither a refusal record nor an approved CPU (job ended '{conclusion}')")
        else:
            approved += 1
            failed = [f"{member} is {verdicts[member] or 'missing'!r}, not {text!r}"
                      for member, text in requires if verdicts[member] != text]
            if outcomes:
                try:
                    table, bad = read_outcomes(record.get(outcomes))
                    tables.append(table)
                    if bad:
                        failed.append(f"{len(bad)} case(s) did not do what the kit expects in {outcomes}, e.g. "
                                      + "; ".join(bad[:3]))
                except VerdictError as exc:
                    failed.append(f"{outcomes} {exc}")
            state = "pass" if not failed and conclusion == "success" else "FAILED"
            for why in failed:
                problems.append(f"{label}: approved CPU but {why}")
            if conclusion != "success":
                problems.append(f"{label}: approved CPU but the job ended '{conclusion}', not success")
        rows.append((o, d, cpu or "unknown", state, conclusion))
    if draws and approved == 0:
        problems.append("no draw landed on an approved CPU, so nothing was checked")

    oses = sorted({r[0] for r in rows})
    cpus = sorted({r[2] for r in rows})
    cells = collections.defaultdict(collections.Counter)
    for o, d, cpu, state, _ in rows:
        cells[(o, cpu)][state] += 1
    out = [f"## {title} run verdict", "",
           f"**{'PASS' if not problems else 'FAIL'}**: {approved} approved-CPU draw(s) checked, "
           f"{sum(r[3] == 'refused' for r in rows)} refused, {len(rows)} draw(s) in attempt {attempt}.", "",
           "Required of every approved draw: " + ", ".join(f"`{m}` = `{t}`" for m, t in requires) + ".", "",
           "### Coverage (OS x CPU; reported, not required)", "",
           "| OS | " + " | ".join(cpus) + " |", "|---|" + "---|" * len(cpus)]
    for o in oses:
        out.append(f"| {o} | " + " | ".join(
            ", ".join(f"{n} {s}" for s, n in sorted(cells[(o, c)].items())) or "-" for c in cpus) + " |")
    out += ["", "### Draws", "", "| OS | Draw | CPU | Result | Job |", "|---|---|---|---|---|"]
    out += [f"| {o} | {d} | {cpu} | {state} | {conclusion} |" for o, d, cpu, state, conclusion in rows]
    if outcomes:
        out += outcome_summary(tables)
    if problems:
        out += ["", "### Why it failed", ""] + [f"- {p}" for p in problems]
    return problems, "\n".join(out) + "\n"


def parse_judge(args):
    """The judge command's arguments (after "judge"): (the 8 positionals, requires, members, outcomes member or
    None), or VerdictError.
    gate/tests/test_gate.py runs every workflow's real judge arguments through this, so a workflow cannot name a
    member the verdict would refuse."""
    require(len(args) >= 8 and (len(args) - 8) % 2 == 0, "judge takes 8 arguments, then flag/value pairs")
    positional = args[:8]
    _, _, _, run, attempt, sha, _, _ = positional
    require(re.fullmatch("[1-9][0-9]*", run) and re.fullmatch("[1-9][0-9]*", attempt)
            and re.fullmatch("[0-9a-f]{40}", sha), "run, attempt or sha malformed")
    requires, members, outcomes = [], [], None
    for flag, value in zip(args[8::2], args[9::2]):
        member, eq, text = value.partition("=")
        require(MEMBER_NAME.fullmatch(member) is not None and
                ((flag == "--require" and eq and text and member.endswith(".txt")) or (flag == "--member" and not eq)
                 or (flag == "--outcomes" and not eq and member.endswith(".tsv") and outcomes is None)),
                f"bad argument {flag} {value}")
        if flag == "--require":
            requires.append((member, text))
        elif flag == "--outcomes":
            outcomes = member
        else:
            members.append(member)
    return positional, requires or list(DEFAULT_REQUIRE), members, outcomes


def main(argv):
    if argv[:1] == ["fetch-list"] and len(argv) == 4:
        _, artifacts_file, run, attempt = argv
        for artifact in jsonl(artifacts_file):
            name = artifact.get("name") if isinstance(artifact, dict) else None
            match = DRAW_RECORD.fullmatch(name) if isinstance(name, str) else None
            if match and match[3] == attempt and type(artifact.get("id")) is int and artifact["id"] > 0 \
                    and isinstance(artifact.get("workflow_run"), dict) and artifact["workflow_run"].get("id") == int(run):
                print(artifact["id"], name)
        return 0
    if argv[:1] == ["judge"]:
        (jobs_file, artifacts_file, zips, run, attempt, sha, reference_result, title), requires, members, outcomes = \
            parse_judge(argv[1:])
        problems, text = judge(jobs_file, artifacts_file, zips, run, attempt, sha, reference_result, title, requires,
                               members, outcomes)
        print(text)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a") as fh:
                fh.write(text)
        for p in problems:
            print(f"::error title={title} verdict::{p}")
        print("RUN_VERDICT_PASS" if not problems else "RUN_VERDICT_FAIL")
        return 1 if problems else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (VerdictError, OSError, ValueError, KeyError) as exc:
        print(f"RUN_VERDICT_FAIL: {type(exc).__name__}: {exc}")
        sys.exit(1)
