"""The kit of the G4-1 firstblind: a finished archive from a release of this repository, checked before MATLAB starts. Python 3 stdlib;
python3 -I -B.

usage:
  kit.py take ARCHIVE FILE LANE WORK
      ARCHIVE is g4-1-<kit>.tar.gz, FILE the committed kit file (firstblind/g4/SMOKE or HOLDOUT), WORK a folder that doesn't exist yet.
      In this order, and the first failure stops with a plain message and exit 1:
        1. the archive has the committed sha256;
        2. it unpacks into WORK/kit: only regular files and folders, no absolute path, no "..", no link, no device, no name twice;
        3. MANIFEST.txt has the committed sha256 and is a list of "<sha256><two spaces><path>";
        4. the names expect.json and cases.json are in the manifest and not in the archive;
        5. every other line of the manifest has its file, with that sha256, and there is no further file;
        6. these files are g4fn.json and g4fn.bin of every step folder of both lanes.
      Then the folders of LANE move to WORK/lane, and the rest of the kit is deleted: MATLAB gets the lane's folders only.
"""
import hashlib
import importlib.util
import pathlib
import re
import shutil
import sys
import tarfile
import zlib

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("g4_words", pathlib.Path(__file__).resolve().parent / "words.py")
words = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(words)

PRIVATE = ("expect.json", "cases.json")
PUBLIC = ("g4fn.json", "g4fn.bin")
MANIFEST = "MANIFEST.txt"
MAX_BYTES = 4_000_000_000                      # unpacked; the kit has about 1.5 GB
ROW = re.compile(r"([0-9a-f]{64})  ([A-Za-z0-9_-]+(?:[./][A-Za-z0-9_-]+)*)")


def fail(text):
    raise SystemExit(f"kit.py: {text}")


def member_problem(m):
    """Why a member of the archive is refused, or None."""
    parts = m.name.split("/")
    if m.name.startswith("/"):
        return "an absolute path"
    if ".." in parts:
        return "a path with .."
    if m.issym() or m.islnk():
        return "a link"
    if not (m.isreg() or m.isdir()):
        return "neither a file nor a folder"
    if "" in parts or "." in parts or not re.fullmatch(r"[A-Za-z0-9_./-]+", m.name):
        return "a name that is not plain"
    return None


def unpack(archive, dest):
    """{path: sha256} of the files of ARCHIVE, written below DEST by this function itself (never by tarfile's own extraction)."""
    dest = pathlib.Path(dest)
    dest.mkdir(parents=True)
    found, folders, size = {}, set(), 0
    try:
        with tarfile.open(archive, "r:gz") as tar:
            for m in tar:
                why = member_problem(m)
                if why:
                    fail(f"the archive holds {why}: {m.name[:120]!r}")
                if m.isdir():
                    folders.add(m.name)
                    continue
                if m.name in found:
                    fail(f"the archive holds {m.name} twice")
                size += m.size
                if size > MAX_BYTES:
                    fail(f"the archive unpacks to more than {MAX_BYTES} bytes")
                target = dest / m.name
                target.parent.mkdir(parents=True, exist_ok=True)
                h = hashlib.sha256()
                with tar.extractfile(m) as source, open(target, "xb") as out:
                    for chunk in iter(lambda: source.read(1 << 22), b""):
                        h.update(chunk)
                        out.write(chunk)
                found[m.name] = h.hexdigest()
    except (tarfile.TarError, zlib.error, EOFError, OSError) as exc:
        fail(f"the archive can't be unpacked: {type(exc).__name__}: {exc}")
    needed = {p.as_posix() for name in found for p in pathlib.PurePosixPath(name).parents} - {"."}
    if folders - needed:
        fail(f"the archive holds an empty folder: {sorted(folders - needed)[0]}")
    return found


def read_manifest(path):
    text = pathlib.Path(path).read_text(encoding="ascii", errors="replace")
    lines = text.split("\n")
    if lines[-1] != "" or len(lines) < 2:
        fail(f"{MANIFEST} is empty or doesn't end in a newline")
    rows = {}
    for n, line in enumerate(lines[:-1], 1):
        m = ROW.fullmatch(line)
        if not m or m[2] in rows or m[2] == MANIFEST:
            fail(f"{MANIFEST} line {n} is malformed or repeats a path")
        rows[m[2]] = m[1]
    return rows


def check(found, manifest_path, committed):
    """Refuse the unpacked files FOUND ({path: sha256}) unless they are exactly the public part of the committed manifest."""
    if MANIFEST not in found:
        fail(f"the archive has no {MANIFEST}")
    if found[MANIFEST] != committed:
        fail(f"{MANIFEST} has the sha256 {found[MANIFEST]}, not the committed {committed}")
    rows = read_manifest(manifest_path)
    base = lambda path: path.rsplit("/", 1)[-1]
    for name in PRIVATE:
        if name not in {base(p) for p in rows}:
            fail(f"{MANIFEST} has no line for {name}")
    leaked = sorted(p for p in found if base(p) in PRIVATE)
    if leaked:
        fail(f"the archive holds a private file: {leaked[0]}")
    public = {p: d for p, d in rows.items() if base(p) not in PRIVATE}
    missing = sorted(set(public) - set(found))
    if missing:
        fail(f"a file of the manifest is missing: {missing[0]} ({len(missing)} such)")
    extra = sorted(set(found) - set(public) - {MANIFEST})
    if extra:
        fail(f"the archive holds a file that the manifest doesn't list: {extra[0]} ({len(extra)} such)")
    wrong = sorted(p for p, d in public.items() if found[p] != d)
    if wrong:
        fail(f"a file has another sha256 than the manifest says: {wrong[0]} ({len(wrong)} such)")
    want = {f"{folder}/{name}" for folders in words.LANES.values() for folder in folders for name in PUBLIC}
    if set(public) != want:
        fail(f"the kit is not {' and '.join(PUBLIC)} of every step folder: {sorted(set(public) ^ want)[0]}")


def take(archive, kit_file, lane, work):
    folders = words.need_lane(lane)
    archive, work = pathlib.Path(archive), pathlib.Path(work)
    kind = pathlib.Path(kit_file).read_text().split("\n", 1)[0].partition("\t")[2]
    committed = words.read_kit_file(kind, kit_file)
    if work.exists():
        fail(f"{work} exists")
    if not archive.is_file():
        fail(f"there is no archive {archive.name}")
    digest = words.sha256_file(archive)
    if digest != committed["archive"]:
        fail(f"the archive has the sha256 {digest}, not the committed {committed['archive']}")
    kit = work / "kit"
    found = unpack(archive, kit)
    check(found, kit / MANIFEST, committed["manifest"])
    for folder in folders:
        target = work / "lane" / folder
        target.parent.mkdir(parents=True, exist_ok=True)
        (kit / folder).rename(target)
    shutil.rmtree(kit)
    return len(found) - 1


def main(argv):
    if len(argv) != 6 or argv[1] != "take":
        raise SystemExit(__doc__)
    count = take(*argv[2:])
    print(f"kit.py: the archive, its manifest and all {count} files are the committed ones; lane {argv[4]} is ready")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
