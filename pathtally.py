"""PathTally: check Git path portability without checking out files."""
import zipfile
import argparse
import html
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


def introduced(current, baseline):
    """A shrinking group contains no new conflicting pairs."""
    membership = {}
    for rule, names in baseline:
        if rule == "collision":
            group = set(names)
            membership.update(dict.fromkeys(names, group))
    return {(rule, names) for rule, names in current - baseline
            if rule != "collision" or not membership.get(names[0], set()).issuperset(names)}


def report_html(count, rows, compared=False):
    """Render a self-contained report. Keep untrusted names out of markup."""
    cards = []
    for row in rows:
        paths = "".join("<code>" + html.escape(ascii(p)) + "</code>" for p in row["paths"])
        rule = html.escape(row["rule"])
        cards.append(f'<article><strong>{rule}</strong>{paths}<p>{html.escape(row["hint"])}</p></article>')
    heading = "New findings" if compared else "All findings"
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>PathTally | Portability report</title>
<style>
body{margin:0;background:#f1f5f6;color:#16303b;font:16px/1.5 system-ui}
main{max-width:780px;margin:auto;padding:5vw}header{background:#10323e;color:white;padding:28px;border-radius:16px}
b{color:#77e7c8;letter-spacing:2px}h1{margin:10px 0;font-size:clamp(24px,5vw,38px)}
input,article{background:white;border:1px solid #cfdde0;border-radius:10px;padding:18px;margin-top:14px}
input{width:100%;box-sizing:border-box;font:inherit}strong{color:#96420e;text-transform:uppercase;font-size:13px}
code{display:block;overflow-wrap:anywhere;white-space:pre-wrap;font-size:16px;margin-top:6px}
p{margin:10px 0 0}footer{margin-top:25px;color:#48626d}
</style><main><header><b>PATHTALLY</b><h1>Portability report</h1>""" + (
        f"{count} paths checked &middot; {heading}: {len(rows)}</header>"
        '<input type="search" placeholder="Search paths, rules or suggestions" aria-label="Filter findings">'
        f'<p role="status" id="status">Showing {len(rows)} of {len(rows)}</p>'
        + ("".join(cards) or "<p>No findings in scope.</p>")
    ) + """<footer>Review names before renaming. This report may contain private paths.</footer></main>
<script>
const search = document.querySelector('input');
const cards = [...document.querySelectorAll('article')];
search.oninput = () => {
  const term = search.value.trim().toLowerCase();
  for (const card of cards) card.hidden = !card.textContent.toLowerCase().includes(term);
  document.querySelector('#status').textContent = 'Showing ' + cards.filter(c => !c.hidden).length + ' of ' + cards.length;
};
</script></html>"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", default=".", help="Git working directory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--zip", metavar="FILE", help="inspect ZIP member names without extraction")
    mode.add_argument("--ref", help="inspect a Git tree instead of the index")
    mode.add_argument("--demo", action="store_true", help="inspect sample paths")
    parser.add_argument("--base", help="hide identical findings in a previous Git tree")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--html", action="store_true", help="write a searchable HTML report to stdout")
    output.add_argument("--json", action="store_true", help="print machine-readable output")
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
            problems = introduced(problems, audit(tracked(args.repo, args.base)))
    except (OSError, zipfile.BadZipFile, UnicodeError, subprocess.CalledProcessError) as exc:
        reason = getattr(exc, "stderr", None) or str(exc)
        print("PathTally error", ascii(reason), file=sys.stderr)
        return 2

    rows = [dict(rule=rule, paths=names, hint=HINTS[rule])
            for rule, names in sorted(problems)]
    if args.html:
        print(report_html(len(paths), rows, bool(args.base)))
    elif args.json:
        print(json.dumps(dict(scanned=len(paths), findings=rows), indent=2))
    else:
        for row in rows:
            print(f"[{row['rule']}]", ", ".join(map(ascii, row["paths"])), row["hint"])
        print(f"{len(paths)} paths checked, {len(rows)} findings")
    return int(bool(rows))


if __name__ == "__main__":
    sys.exit(main())
