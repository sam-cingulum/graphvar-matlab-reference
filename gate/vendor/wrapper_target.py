"""Strict reader for wrapper_target.c evidence (add-on to CPM #7 164b516).

Usage: python3 -I wrapper_target.py <out-dir> <matlab-root>

Reads wrapper_before.tsv and wrapper_after.tsv next to the 164b516 probe's
mkl_before.tsv and mkl_after.tsv, and writes wrapper_target.txt:

  WRAPPER_TARGETS_PROVIDER | <provider> <dev>:<inode> size=<size> sha256=<digest> | dgemm_=<symbol> (<kind>, offset <offset>, <n> hops); ...

only if, in both phases, every entry point (dgemm_, ddot_ in libmwblas.so;
dgeqrf_, dpotrf_ in libmwlapack.so) is the global definition in its wrapper,
and its decoded dispatch chain (at most 8 hops, the first one at the entry
point itself, every hop in an executable
mapping of an object under the MATLAB root, every slot read from a loaded
object) ends in an executable mapping of the qualified provider. MATLAB's real wrappers
are double indirections (mov GOT(<entry>vector)(%rip),%rax; jmp *(%rax)): the slot holds
the address of the wrapper's own <entry>vector variable (a "vector" record whose last
column must be "own" and whose library must be that entry point's wrapper), and the
function pointer stored in that variable is the next hop. The provider
is the one the probe qualified in the same phase: same path, device, inode and
size as its library record, and its in-process digest is reported. Wrapper
identities and whole chains (the entry, every hop, slot and vector, the target and the
provider's export) must be equal across phases.

This shows that each wrapper reaches the provider, not that it reaches the provider's
same-named function. <symbol>, <offset> and <kind> record which function it is: export
if it is the provider's same-named export, else internal. Anything else writes
WRAPPER_TARGET_UNPROVEN: <reasons>. Unknown records are rejected. Exit 1 only
when the files cannot be read or parsed; the verdict line is the result.
"""
import pathlib
import re
import sys

ENTRY = {"dgemm_": "libmwblas.so", "ddot_": "libmwblas.so", "dgeqrf_": "libmwlapack.so", "dpotrf_": "libmwlapack.so"}
HOP_KINDS = {"jmp_rel32", "jmp_rel8", "jmp_slot", "bnd_jmp_slot", "mov_rax_jmp", "mov_r11_jmp", "mov_rax_jmp_deref"}
SLOT_KINDS = {"jmp_slot", "bnd_jmp_slot", "mov_rax_jmp", "mov_r11_jmp", "mov_rax_jmp_deref"}
# mov GOT(<entry>vector)(%rip),%rax; jmp *(%rax): the slot holds the address of the wrapper's own
# <entry>vector variable and the jump goes to the function pointer stored in it.
DEREF_KINDS = {"mov_rax_jmp_deref"}
# Why a chain ended somewhere other than the provider, for the verdict line.
ENDS = {"null_slot": "the GOT slot is NULL", "unmapped_vector": "the vector variable is not in a readable data mapping",
        "null_vector": "the vector variable is NULL (not filled)",
        "unfilled_vector": "the vector variable still points into the wrapper itself (unfilled)",
        "unmapped_slot": "the slot is not in a readable mapping", "lazy_unbound": "the PLT entry is not bound yet",
        "undecoded": "the code there is not a decoded forwarder", "unmapped": "the address is not in an executable mapping",
        "hop_limit": "more than eight hops"}
EXECUTABLE = re.compile(r"r-x[ps]")
OFFSET = re.compile(r"[0-9a-f]+")
MAX_HOPS = 8
# Everything recorded about one entry point's chain. Every field must be equal in the two phases.
CHAIN_FIELDS = ("entry", "hops", "slots", "vectors", "target", "export")
PROVEN = "WRAPPER_TARGETS_PROVIDER"


class Unproven(Exception):
    pass


def check(condition, reason):
    if not condition:
        raise Unproven(reason)


def lines(path):
    text = path.read_text()
    if not text.endswith("\n") or "\r" in text:
        raise ValueError(f"{path.name} malformed")
    return [line.split("\t") for line in text[:-1].split("\n")]


def qualified_provider(path):
    """Provider path, identity and in-process digest from a 164b516 probe phase."""
    rows = lines(path)
    providers = {row[3] for row in rows if row[0] == "query" and len(row) == 4}
    check(len(providers) == 1, f"{path.name}: no single qualified provider")
    provider = next(iter(providers))
    ids = {tuple(row[2:]) for row in rows if row[0] == "library" and len(row) == 5 and row[1] == provider}
    digests = {row[3] for row in rows if row[0] == "digest" and len(row) == 5 and row[2] == provider}
    check(len(ids) == 1 and len(digests) == 1, f"{path.name}: provider identity or digest not unique")
    return provider, ids.pop(), digests.pop()


def under(path, root):
    p = pathlib.PurePosixPath(path)
    return p.is_absolute() and str(p) == path and root in p.parents


def phase(path, root, provider, provider_id):
    rows = lines(path)
    check(rows[0] == ["wrapper_target", "v1"] and rows[-1] == ["wrapper_target_end"], f"{path.name}: framing")
    body = rows[1:-1]
    check(body and body[0] == ["provider", "-", provider, *provider_id], f"{path.name}: provider record")
    wrappers, chains, exports, current = {}, {}, {}, None
    for row in body[1:]:
        kind = row[0]
        if kind == "wrapper":
            if len(row) != 6 or row[1] not in ENTRY or row[1] in wrappers:
                raise ValueError(f"{path.name}: wrapper record")
            check(row[2] == str(root / "bin" / "glnxa64" / ENTRY[row[1]]), f"{path.name}: {row[1]} wrapper path {row[2]}")
            check(all(re.fullmatch("[0-9]+", v) for v in row[3:]), f"{path.name}: wrapper identity")
            wrappers[row[1]] = tuple(row[2:])
            current = row[1]
            chains[current] = {"entry": None, "hops": [], "slots": [], "vectors": [], "target": None}
        elif kind == "entry":
            if len(row) != 5 or row[1] != current or chains[current]["entry"] is not None:
                raise ValueError(f"{path.name}: entry record")
            check(row[2] == wrappers[current][0] and OFFSET.fullmatch(row[3]) and EXECUTABLE.fullmatch(row[4]),
                  f"{path.name}: {current} entry not executable code of its wrapper")
            chains[current]["entry"] = row[2:]
        elif kind == "hop":
            if len(row) != 7 or row[1] != current or chains[current]["target"] is not None:
                raise ValueError(f"{path.name}: hop record")
            c = chains[current]
            check(c["entry"] is not None and row[2] == str(len(c["hops"])) and row[3] in HOP_KINDS
                  and OFFSET.fullmatch(row[5]) and re.fullmatch("[0-9a-f]{32}", row[6]), f"{path.name}: {current} hop")
            check(under(row[4], root), f"{path.name}: {current} hop outside MATLAB root: {row[4]}")
            c["hops"].append(row[3:])
        elif kind == "slot":
            if len(row) != 5 or row[1] != current:
                raise ValueError(f"{path.name}: slot record")
            c = chains[current]
            check(c["hops"] and row[2] == str(len(c["hops"]) - 1) and c["hops"][-1][0] in SLOT_KINDS
                  and len(c["slots"]) < len(c["hops"]) and OFFSET.fullmatch(row[4]), f"{path.name}: {current} slot")
            check(under(row[3], root), f"{path.name}: {current} slot outside MATLAB root: {row[3]}")
            c["slots"].append(row[2:])
        elif kind == "vector":
            if len(row) != 6 or row[1] != current:
                raise ValueError(f"{path.name}: vector record")
            c = chains[current]
            check(c["hops"] and row[2] == str(len(c["hops"]) - 1) and c["hops"][-1][0] in DEREF_KINDS
                  and len(c["vectors"]) == sum(h[0] in DEREF_KINDS for h in c["hops"][:-1])
                  and len(c["slots"]) == sum(h[0] in SLOT_KINDS for h in c["hops"])
                  and OFFSET.fullmatch(row[4]) and row[5] in ("own", "foreign"), f"{path.name}: {current} vector")
            check(under(row[3], root), f"{path.name}: {current} vector outside MATLAB root: {row[3]}")
            check(row[5] == "own", f"{path.name}: {current} vector is not the wrapper's own {current}vector")
            check(row[3] == wrappers[current][0], f"{path.name}: {current} vector is not in its wrapper: {row[3]}")
            c["vectors"].append(row[2:])
        elif kind == "target":
            if len(row) < 3 or row[1] != current or chains[current]["target"] is not None:
                raise ValueError(f"{path.name}: target record")
            chains[current]["target"] = row[2:]
        elif kind == "export":
            if len(row) != 4 or row[1] != current or row[1] in exports or row[2] != provider:
                raise ValueError(f"{path.name}: export record")
            exports[row[1]] = row[3]
        elif kind in ("wrapper_unavailable", "wrapper_unloaded", "entry_unavailable", "provider_unavailable"):
            raise Unproven(f"{path.name}: {kind} {row[1] if len(row) > 1 else ''}")
        else:
            raise ValueError(f"{path.name}: unknown record {kind}")
    check(set(wrappers) == set(ENTRY) and set(exports) == set(ENTRY), f"{path.name}: missing entry point")
    result = {}
    for name in ENTRY:
        c = chains[name]
        check(c["entry"] is not None and c["target"] is not None, f"{path.name}: {name} chain incomplete")
        target = c["target"]
        check(target[0] == "provider", f"{path.name}: {name} ends {target[0]} in {target[1] if len(target) > 1 else '-'}"
              + (f" ({ENDS[target[0]]})" if target[0] in ENDS else ""))
        check(len(c["hops"]) <= MAX_HOPS, f"{path.name}: {name} too many hops")
        check(len(c["slots"]) == sum(h[0] in SLOT_KINDS for h in c["hops"]), f"{path.name}: {name} slot count")
        check(len(c["vectors"]) == sum(h[0] in DEREF_KINDS for h in c["hops"]), f"{path.name}: {name} vector count")
        check(len(target) == 5 and target[1] == provider and OFFSET.fullmatch(target[2]) and EXECUTABLE.fullmatch(target[3]),
              f"{path.name}: {name} provider target record")
        check(c["hops"], f"{path.name}: {name} reached the provider without a decoded hop")
        # A hop is [kind, library, offset, bytes] and the entry is [library, offset, permissions].
        check([hop[1:3] for hop in c["hops"][:1]] == [c["entry"][:2]], f"{path.name}: {name} hop 0 is not its entry point")
        result[name] = dict(c, export=exports[name])
    return wrappers, result


def changed_chains(before, after):
    """Every entry point whose chain differs between the phases, with the fields that differ."""
    changed = []
    for name in ENTRY:
        fields = [field for field in CHAIN_FIELDS if before[name][field] != after[name][field]]
        if fields:
            changed.append(f"{name} ({', '.join(fields)})")
    return changed


def described(name, chain):
    """The provider address one entry point reaches: its symbol ("-" if unnamed), whether it is the provider's
    same-named export, its offset from the provider's load base, and the number of hops."""
    _, _, offset, _, symbol = chain["target"]
    kind = "export" if offset == chain["export"] else "internal"
    return f"{name}={symbol} ({kind}, offset {offset}, {len(chain['hops'])} hops)"


def compute(out, root):
    """The verdict line for wrapper_before.tsv and wrapper_after.tsv in out (reads only; no file is written)."""
    root = pathlib.PurePosixPath(str(pathlib.Path(root).resolve()))
    reasons, summary, ident = [], {}, None
    seen_wrappers = []
    for phase_name in ("before", "after"):
        try:
            provider, provider_id, digest = qualified_provider(out / f"mkl_{phase_name}.tsv")
            if ident is not None and ident != (provider, provider_id, digest):
                raise Unproven("qualified provider differs across phases")
            ident = (provider, provider_id, digest)
            wrappers, result = phase(out / f"wrapper_{phase_name}.tsv", root, provider, provider_id)
            seen_wrappers.append(wrappers)
            summary[phase_name] = result
        except Unproven as exc:
            reasons.append(str(exc))
    if not reasons and seen_wrappers[0] != seen_wrappers[1]:
        reasons.append("wrapper identity changed across phases")
    if not reasons:
        changed = changed_chains(summary["before"], summary["after"])
        if changed:
            reasons.append("dispatch chain changed across phases: " + "; ".join(changed))
    if reasons:
        text = "WRAPPER_TARGET_UNPROVEN: " + "; ".join(reasons) + "\n"
    else:
        provider, (dev, inode, size), digest = ident
        chain = "; ".join(described(name, c) for name, c in summary["after"].items())
        text = f"{PROVEN} | {provider} {dev}:{inode} size={size} sha256={digest} | {chain}\n"
    return text


def verdict(out, root):
    text = compute(out, root)
    (out / "wrapper_target.txt").write_text(text)
    return text


if __name__ == "__main__":
    try:
        print(verdict(pathlib.Path(sys.argv[1]), sys.argv[2]), end="")
    except (OSError, ValueError, IndexError, KeyError) as exc:
        print(f"WRAPPER_TARGET_UNREADABLE: {exc}", file=sys.stderr)
        sys.exit(1)
