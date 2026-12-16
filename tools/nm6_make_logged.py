#!/usr/bin/env python3
"""Generate the logged copies used by the nm6 battery, at run time, from the fetched BCT and GraphVar trees.

usage: python3 -I tools/nm6_make_logged.py BCT_DIR GV_DIR OUT_DIR HASH_FILE [NAME[,NAME...]]

Without NAME every spec is built (the nm6 battery). With NAMEs (source function names, e.g. community_louvain) only those
are built; ref-nm5.yml asks for community_louvain alone, so its trace comes from the same pinned source, the same anchors
and the same nm6_log sink as nm6's.

BCT_DIR is the folder 2019_03_03_BCT, GV_DIR the folder GraphVar_2.03a (both fetched and sha256-pinned by
tools/fetch_bct.sh and tools/fetch_graphvar.sh; neither is ever committed). Nothing here is BCT or GraphVar code: the
script holds only (a) the sha256 of each source file it accepts, (b) a short ANCHOR, the first characters of one source line,
and (c) the logging call to insert after (or before) that line. Every anchor must select exactly one line of the file,
or the script stops with an error. The function name in the header line is the only other change. Line endings of the source
are kept. The generated files are written to OUT_DIR, are used by the drivers in the same job and are never uploaded;
only their sha256 goes into HASH_FILE.
"""
import hashlib
import os
import re
import sys

# name, folder (bct | gv), file, source sha256, new function name, [(anchor, 'after' | 'before', [logging calls])]
SPECS = [
    ("community_louvain", "bct", "community_louvain.m",
     "a230b69bb01db03ac48b6a273d93b76574ff0326978e003f77c265c311961260", "nm6_cl_logged", [
         ("B = (B+B.')/2;", "after", ["nm6_log('B0', B);"]),
         ("Q = sum(B(bsxfun(@eq,M0,M0.')));", "after", ["nm6_log('Qlev', Q);"]),
         ("flag = false;", "after", ["nm6_log('passn', n);"]),
         ("ma = Mb(u);", "after", ["nm6_log('u', u);"]),
         ("[max_dQ,mb] = max(dQ);", "after", ["nm6_log('mdq', max_dQ);", "nm6_log('mb', mb);"]),
         ("Mb(u) = mb;", "after", ["nm6_log('mv', [u mb]);"]),
         ("Q=trace(B);", "after", ["nm6_log('Qlev', Q);"]),
     ]),
    ("modularity_und", "bct", "modularity_und.m",
     "0376de5bf64b1fbc5479e37a0990515424459f346edbbe1694c3edfcbf0ed80e", "nm6_und_logged", [
         ("B=A-gamma*(K.'*K)/m;", "after", ["nm6_log('B0', B);"]),
         ("while U(1)", "after", ["nm6_log('Uh', U(1));"]),
         ("[V,D]=eig(Bg);", "after", ["nm6_log('Ng', Ng);", "nm6_log('d', real(diag(D)));"]),
         ("[~,i1]=max(real(diag(D)));", "after", ["nm6_log('i1', i1);"]),
         ("v1=V(:,i1);", "after", ["nm6_log('v1', v1);"]),
         ("q=S.'*Bg*S;", "after", ["nm6_log('S0', S);", "nm6_log('q0', q);"]),
         ("[qmax,imax]=max(Qit.*indg);", "after", ["nm6_log('imax', imax);"]),
         ("if abs(sum(S))==Ng", "before", ["nm6_log('qf', q);", "nm6_log('Sf', S);"]),
     ]),
    ("modularity_dir", "bct", "modularity_dir.m",
     "e3d1dfe3a7fafcbdf19cf937674d276cddba050826d7bc0c0fe45c6e703792bd", "nm6_dir_logged", [
         ("B=b+b.';", "after", ["nm6_log('B0', B);"]),
         ("while U(1)", "after", ["nm6_log('Uh', U(1));"]),
         ("[V,D]=eig(Bg);", "after", ["nm6_log('Ng', Ng);", "nm6_log('d', real(diag(D)));"]),
         ("[~,i1]=max(real(diag(D)));", "after", ["nm6_log('i1', i1);"]),
         ("v1=V(:,i1);", "after", ["nm6_log('v1', v1);"]),
         ("q=S.'*Bg*S;", "after", ["nm6_log('S0', S);", "nm6_log('q0', q);"]),
         ("[qmax,imax]=max(Qit.*indg);", "after", ["nm6_log('imax', imax);"]),
         ("if abs(sum(S))==Ng", "before", ["nm6_log('qf', q);", "nm6_log('Sf', S);"]),
     ]),
    ("modularity_louvain_und_sign", "gv", "modularity_louvain_und_sign.m",
     "ebc15731ab2bf663b7805a9b8daf615598031a16240a3f412f8c6f34b6a80d61", "nm6_lsign_logged", [
         ("while f, f=0;", "after", ["nm6_log('passn', n);"]),
         ("ma = M(u);", "after", ["nm6_log('u', u);"]),
         ("[max_dQ mb] = max(dQ);", "after", ["nm6_log('mdq', max_dQ);", "nm6_log('mb', mb);"]),
         ("M(u) = mb;", "after", ["nm6_log('mv', [u mb]);"]),
         ("[dum dum M]=unique(M);", "after", ["nm6_log('Ms', M(:));", "nm6_log('lev', n);"]),
         ("Q{h} = d0*Q0 - d1*Q1;", "after", ["nm6_log('Qh', Q{h});", "nm6_log('Q0h', Q0);", "nm6_log('Q1h', Q1);"]),
     ]),
    ("modularity_finetune_und_sign", "gv", "modularity_finetune_und_sign.m",
     "64abb32de8819ee33a30e3cefdf2c2d2378a8cb87ae2260632c15007b79b13be", "nm6_ftune_logged", [
         ("while f, f=0;", "after", ["nm6_log('passn', n);"]),
         ("ma = M(u);", "after", ["nm6_log('u', u);"]),
         ("[max_dQ mb] = max(dQ);", "after", ["nm6_log('mdq', max_dQ);", "nm6_log('mb', mb);"]),
         ("M(u) = mb;", "after", ["nm6_log('mv', [u mb]);"]),
         ("[dum dum M]=unique(M(:).');", "after", ["nm6_log('Ms', M(:));"]),
     ]),
]


def die(msg):
    sys.stderr.write("nm6_make_logged: " + msg + "\n")
    sys.exit(1)


def build(spec, bct_dir, gv_dir, out_dir):
    name, where, fname, want, newname, edits = spec
    base = bct_dir if where == "bct" else os.path.join(gv_dir, "src", "ext", "BCT")
    path = os.path.join(base, fname)
    if not os.path.isfile(path):
        die("missing source " + path)
    raw = open(path, "rb").read()
    got = hashlib.sha256(raw).hexdigest()
    if got != want:
        die("%s: sha256 %s is not the pinned %s" % (fname, got, want))
    lines = raw.splitlines(keepends=True)
    # header: rename the function and nothing else
    head = lines[0].decode("ascii")
    if not head.startswith("function"):
        die(fname + ": first line is not a function header")
    if head.count(name + "(") != 1:
        die(fname + ": function name not found once in the header")
    lines[0] = head.replace(name + "(", newname + "(", 1).encode("ascii")
    plan = {}
    for anchor, mode, calls in edits:
        hits = [i for i, ln in enumerate(lines) if i > 0 and ln.decode("ascii").lstrip().startswith(anchor)]
        if len(hits) != 1:
            die("%s: anchor %r selects %d lines, need exactly 1" % (fname, anchor, len(hits)))
        plan.setdefault(hits[0], []).append((mode, calls))
    out = []
    for i, ln in enumerate(lines):
        eol = b"\r\n" if b"\r\n" in raw else b"\n"
        if not ln.endswith(b"\n") and (i in plan or i != len(lines) - 1):
            die(fname + ": line %d lacks a terminator" % (i + 1))
        for mode, calls in plan.get(i, []):
            if mode == "before":
                out.extend(c.encode("ascii") + eol for c in calls)
        out.append(ln)
        for mode, calls in plan.get(i, []):
            if mode == "after":
                out.extend(c.encode("ascii") + eol for c in calls)
    data = b"".join(out)
    os.makedirs(out_dir, exist_ok=True)
    dest = os.path.join(out_dir, newname + ".m")
    with open(dest, "wb") as f:
        f.write(data)
    return "%s  %s.m" % (hashlib.sha256(data).hexdigest(), newname)


def main():
    if len(sys.argv) not in (5, 6):
        die("usage: nm6_make_logged.py BCT_DIR GV_DIR OUT_DIR HASH_FILE [NAME[,NAME...]]")
    bct_dir, gv_dir, out_dir, hash_file = sys.argv[1:5]
    specs = SPECS
    if len(sys.argv) == 6:
        want = sys.argv[5].split(",")
        known = [s[0] for s in SPECS]
        for w in want:
            if w not in known:
                die("unknown function %r (known: %s)" % (w, ", ".join(known)))
        specs = [s for s in SPECS if s[0] in want]
    rows = [build(s, bct_dir, gv_dir, out_dir) for s in specs]
    os.makedirs(os.path.dirname(os.path.abspath(hash_file)), exist_ok=True)
    with open(hash_file, "w") as f:
        f.write("\n".join(rows) + "\n")
    print("\n".join(rows))


if __name__ == "__main__":
    main()
