"""Puts digests in the place of long arrays in the records of one group of blocks, and frees the disk.

usage: python3 -I -B tools/fold_p207mf.py INDIR OUTDIR GROUP [all]
  INDIR   the folder of tools/gen_p207mf.py      OUTDIR  the output folder of drivers/ref_p207mf.m      GROUP  from 1; four blocks of blocks.txt
An output in a record is {"size", "hex"} or {"size", "blob"} as the driver writes it. Here
  - each array must have as many words as its size says. If not, the record gets the field failed, the output {"size", "bytes"}, and its file stays;
  - an array of more than 2,000 words becomes {"size", "sha256"}, the digest of its bytes as big-endian binary64, column-major. Shorter ones stay as hex;
  - an output named in keep.txt gets sha256 beside its hex or blob;
  - NaN words other than fff8000000000000 are counted; the number is filed as nan_other if it isn't 0.
Then the blobs that nothing names any more and the input files of the group are deleted. With "all" every array gets sha256 as above, but all words and
input files stay. OUTDIR/bNN/fold.json holds the counts, the cases without a record and the lines that aren't JSON; such lines stay as they are.
Exit 1 if a block has a case without a record, a record with the field failed, or a line that isn't JSON. The other blocks are finished all the same.
"""
import array, hashlib, json, os, re, sys

MOST, GROUP = 2000, 4
NAN = 0xFFF8000000000000


def other_nans(b):
    """NaN words whose bits aren't those of NAN"""
    a = array.array("d", b)
    if sys.byteorder == "little":
        a.byteswap()
    s = sum(a)
    if s == s:                      # a NaN anywhere makes the sum NaN
        return 0
    q = array.array("Q", b)
    if sys.byteorder == "little":
        q.byteswap()
    return sum((w & 0x7FFFFFFFFFFFFFFF) > 0x7FF0000000000000 and w != NAN for w in q)


def fold_output(o, folder, kept, everything):
    """(the new output, None or what is wrong with it)"""
    if "sha256" in o:
        return o, None
    want = 8
    for s in o["size"]:
        want *= s
    if "blob" in o:
        try:
            with open(os.path.join(folder, "blobs", os.path.basename(o["blob"])), "rb") as f:
                b = f.read()
        except FileNotFoundError:
            b = b""
    else:
        h = [o["hex"]] if isinstance(o["hex"], str) else o["hex"]
        b = bytes.fromhex("".join(h)) if all(re.fullmatch("[0-9a-f]{16}", w) for w in h) else b""
    if len(b) != want:
        return {"size": o["size"], "bytes": len(b)}, "%d bytes in the place of %d" % (len(b), want)
    new = dict(o)
    if want > 8 * MOST or kept:
        new["sha256"] = hashlib.sha256(b).hexdigest()
        if not kept and not everything:
            new.pop("blob", None)
            new.pop("hex", None)
    k = other_nans(b)
    if k:
        new["nan_other"] = k
    return new, None


def fold_block(inp, folder, keep, everything):
    """returns the counts; deletes nothing but what no record names"""
    (name,) = [f for f in os.listdir(inp) if f.endswith(".json")]
    with open(os.path.join(inp, name), "rb") as f:
        cases = [m.decode() for m in re.findall(rb'"name":"([^"]+)"', f.read())]
    path = os.path.join(folder, name + "l")
    R = {"cases": len(cases), "records": 0, "failed": [], "bad_lines": 0, "missing": [], "loose": []}
    seen, named, bad = set(), set(), set()
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="surrogateescape") as f, open(path + ".new", "w", encoding="utf-8", errors="surrogateescape", newline="\n") as g:
            for line in f:
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                    case, outs = r["case"], dict(r["outputs"] or {})
                except (ValueError, KeyError, TypeError):
                    R["bad_lines"] += 1
                    g.write(line.rstrip("\n") + "\n")
                    continue
                why = [r["failed"]] if "failed" in r else []
                for k, o in outs.items():
                    outs[k], w = fold_output(o, folder, (case, k) in keep, everything)
                    if w:
                        why.append("%s: %s" % (k, w))
                        if "blob" in o:
                            bad.add(os.path.basename(o["blob"]))
                    if "blob" in outs[k]:
                        named.add(os.path.basename(outs[k]["blob"]))
                r["outputs"] = outs
                if why:
                    r["failed"] = "; ".join(why)
                    R["failed"].append(case)
                R["records"] += 1
                seen.add(case)
                g.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
        os.replace(path + ".new", path)
    R["missing"] = [c for c in cases if c not in seen]
    blobs = os.path.join(folder, "blobs")
    for f in sorted(os.listdir(blobs)) if os.path.isdir(blobs) else ():
        if f.split("__")[0] not in seen:
            R["loose"].append(f)                      # words of a case that has no record
        if f not in named and f not in bad and not everything:
            os.remove(os.path.join(blobs, f))
    if not everything:
        os.remove(os.path.join(inp, name))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "fold.json"), "w", newline="\n") as f:
        f.write(json.dumps(R) + "\n")
    return R


def fold(indir, outdir, group, everything=False):
    with open(os.path.join(indir, "blocks.txt")) as f:
        B = f.read().split()[GROUP * (group - 1):GROUP * group] if group > 0 else []
    if not B:
        raise ValueError("there is no group %d" % group)
    with open(os.path.join(indir, "keep.txt")) as f:
        keep = {tuple(line.rstrip("\n").split("\t")[1:]) for line in f}
    good = True
    for b in B:
        R = fold_block(os.path.join(indir, b), os.path.join(outdir, b), keep, everything)
        print("block %s: %d cases, %d records, %d failed, %d missing, %d bad lines" % (b, R["cases"], R["records"], len(R["failed"]), len(R["missing"]),
                                                                                    R["bad_lines"]), flush=True)
        good = good and not (R["failed"] or R["missing"] or R["bad_lines"])
    return good


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5) or sys.argv[4:] not in ([], ["all"]):
        sys.exit(__doc__)
    sys.exit(0 if fold(sys.argv[1], sys.argv[2], int(sys.argv[3]), len(sys.argv) == 5) else 1)
