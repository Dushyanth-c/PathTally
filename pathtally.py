"""PathTally: check Git path portability without checking out files."""
import zipfile
import argparse
import json
import re
import subprocess
import sys
import unicodedata
from collections import defaultdict

DEVICE = re.compile(r'(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])', re.I)
INVALID = re.compile(r'[<>:"\\|?*\x00-\x1f]')
HINTS = {
    "duplicate": "Keep only one archive entry for this path.",
    "kind": "Rename the file or directory so their paths differ.",
    "collision": "Choose distinct names or unify the directory spelling.",
    "device": "Rename the Windows device name, including its stem.",
    "invalid": "Remove Windows-forbidden characters.",
    "trailing": "Remove the final space or period.",
    "encoding": "Rename the component using valid UTF-8.",
}
DEMO = ["src/Config.py", "src/config.py", "docs/AUX.md", "examples/data.csv"]


def audit(paths):
    groups = defaultdict(set)
    problems = set()
    seen = set()
    for path in paths:
        prefix = []
        for name in path.split("/"):
            prefix.append(name)
            part = "/".join(prefix)
            if part in seen:
                continue
            seen.add(part)
            key = unicodedata.normalize("NFC", part.casefold())
            groups[key].add(part)
            if DEVICE.fullmatch(name.split(".")[0].rstrip(" ")):
                problems.add(("device", (part,)))
            if INVALID.search(name):
                problems.add(("invalid", (part,)))
            if name.endswith((" ", ".")):
                problems.add(("trailing", (part,)))
            if any(0xDC80 <= ord(c) <= 0xDCFF for c in name):
                problems.add(("encoding", (part,)))
    for variants in groups.values():
        if len(variants) > 1:
            problems.add(("collision", tuple(sorted(variants))))
    return problems


def tracked(repo, ref=None):
    def git(*args):
        return subprocess.run(["git", "-C", repo, *args], check=True,
                              capture_output=True).stdout

    if ref is None:
        data = git("ls-files", "--cached", "--full-name", "-z", "--", ":/")
    else:
        tree = git("rev-parse", "--verify", "--end-of-options", ref + "^{tree}")
        data = git("ls-tree", "--full-tree", "-rz", "--name-only", tree.strip().decode())
    return sorted({p.decode("utf8", "surrogateescape") for p in data.split(b"\0") if p})


def inspect_zip(filename):
    """Inspect member names only. Never unpack or read member payloads."""
    files, directories, entries = set(), set(), set()
    findings = set()
    with zipfile.ZipFile(filename) as archive:
        for info in archive.infolist():
            raw = info.orig_filename
            path = raw.removesuffix("/")
            if not path:
                continue
            if raw in entries:
                findings.add(("duplicate", (raw,)))
            entries.add(raw)
            if raw.endswith("/"):
                directories.add(path)
            else:
                files.add(path)
            parent = path.rpartition("/")[0]
            while parent and parent not in directories:
                directories.add(parent)
                parent = parent.rpartition("/")[0]
    findings.update(("kind", (name,)) for name in files & directories)
    paths = files | directories
    return entries, findings | audit(paths)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", default=".", help="Git working directory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--zip", metavar="FILE", help="inspect ZIP member names without extraction")
    mode.add_argument("--ref", help="inspect a Git tree instead of the index")
    mode.add_argument("--demo", action="store_true", help="inspect sample paths")
    parser.add_argument("--base", help="hide identical findings in a previous Git tree")
    parser.add_argument("--json", action="store_true", help="print machine-readable output")
    args = parser.parse_args(argv)
    if args.zip and (args.base or args.repo != "."):
        parser.error("--zip takes a file without a Git repository or --base")
    if args.demo and args.base:
        parser.error("--demo cannot be compared with a Git revision")
    try:
        if args.zip:
            paths, problems = inspect_zip(args.zip)
        else:
            paths = DEMO if args.demo else tracked(args.repo, args.ref)
            problems = audit(paths)
        if args.base:
            problems -= audit(tracked(args.repo, args.base))
    except (OSError, zipfile.BadZipFile, UnicodeError, subprocess.CalledProcessError) as exc:
        reason = getattr(exc, "stderr", None) or str(exc)
        print("PathTally error", ascii(reason), file=sys.stderr)
        return 2

    rows = [dict(rule=rule, paths=names, hint=HINTS[rule])
            for rule, names in sorted(problems)]
    if args.json:
        print(json.dumps(dict(scanned=len(paths), findings=rows), indent=2))
    else:
        for row in rows:
            print(f"[{row['rule']}]", ", ".join(map(ascii, row["paths"])), row["hint"])
        print(f"{len(paths)} paths checked, {len(rows)} findings")
    return int(bool(rows))


if __name__ == "__main__":
    sys.exit(main())
