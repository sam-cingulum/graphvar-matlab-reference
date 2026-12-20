#!/usr/bin/env python3
"""Generate, at run time, the one logged copy the P2-08 battery uses: BCT 2019 modularity_und with a logging call after the line that
fetches the leading eigenvector, so that every distinct eigen-decomposition (the matrix's digest, all eigenvalues, the leading
eigenvector) is recorded once. Same technique, same pinned source and same anchor as tools/nm6_make_logged.py (the nm6 battery proved the
logged copy returns the same words as the original, `same_as_bct`); the function keeps its name, so the copy stands in for the original
on the path.

usage: python3 -I tools/p208_make_logged.py BCT_DIR OUT_DIR HASH_FILE

Nothing here is BCT code: only the sha256 of the source file it accepts, a short ANCHOR (the first characters of one source line, which must
select exactly one line) and the logging call. The generated file is written to OUT_DIR, used by the drivers in the same job and never
uploaded; only its sha256 goes into HASH_FILE.
"""
import hashlib
import os
import sys

NAME = "modularity_und"
FILE = "modularity_und.m"
SHA = "0376de5bf64b1fbc5479e37a0990515424459f346edbbe1694c3edfcbf0ed80e"
ANCHOR = "v1=V(:,i1);"
CALL = "p208_log(Bg, real(diag(D)), v1);"


def die(msg):
    sys.stderr.write("p208_make_logged: " + msg + "\n")
    sys.exit(1)


def main():
    if len(sys.argv) != 4:
        die("usage: p208_make_logged.py BCT_DIR OUT_DIR HASH_FILE")
    bct, out_dir, hash_file = sys.argv[1:4]
    path = os.path.join(bct, FILE)
    if not os.path.isfile(path):
        die("missing source " + path)
    raw = open(path, "rb").read()
    got = hashlib.sha256(raw).hexdigest()
    if got != SHA:
        die("%s: sha256 %s is not the pinned %s" % (FILE, got, SHA))
    lines = raw.splitlines(keepends=True)
    if not lines[0].decode("ascii").startswith("function") or lines[0].decode("ascii").count(NAME + "(") != 1:
        die("header line not as expected")
    hits = [i for i, ln in enumerate(lines) if i > 0 and ln.decode("ascii").lstrip().startswith(ANCHOR)]
    if len(hits) != 1:
        die("anchor %r selects %d lines, need exactly 1" % (ANCHOR, len(hits)))
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    out = []
    for i, ln in enumerate(lines):
        if not ln.endswith(b"\n") and (i == hits[0] or i != len(lines) - 1):
            die("line %d lacks a terminator" % (i + 1))
        out.append(ln)
        if i == hits[0]:
            out.append(CALL.encode("ascii") + eol)
    data = b"".join(out)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, FILE), "wb") as f:
        f.write(data)
    row = "%s  %s" % (hashlib.sha256(data).hexdigest(), FILE)
    os.makedirs(os.path.dirname(os.path.abspath(hash_file)), exist_ok=True)
    with open(hash_file, "w") as f:
        f.write(row + "\n")
    print(row)


if __name__ == "__main__":
    main()
