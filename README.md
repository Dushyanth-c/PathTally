# PathTally

Check a Git change or a release ZIP for names that can collide when teammates
use different filesystems. Run locally with Python 3.10 or newer.
The scanner reads path names without extracting files or changing your project.

## Preview a searchable report

Use the development source for this example. The public 0.2.0 wheel predates HTML support.

```sh
python3 pathtally.py --demo --html > demo.html
python3 pathtally.py ../my-project --base HEAD --html > staged.html
```

Open demo.html locally. Search for `AUX` to isolate the device-name warning.
The demo returns exit code 1 because it finds two problems. The staged report
shows newly introduced findings only. Use a new output filename because shell
redirection replaces existing files. Reports include filenames and work offline.

See the [roadmap](ROADMAP.md) for planned changes.

## Install from the GitHub release

Use Python 3.10 or newer in a virtual environment. On Windows, use `py -3` in place of `python3`.

```sh
python3 -m pip install "https://github.com/Dushyanth-c/PathTally/releases/download/v0.2.0/pathtally-0.2.0-py3-none-any.whl#sha256=a0fbe330802bc7e043935c8279b4dd26b54643a670e75870a5172bed325119e1"
pathtally --help
pathtally --demo
```

The demo reports two sample problems and deliberately exits with code 1.
From a Git repository, run `pathtally .` to check tracked paths. To check a ZIP without Git, run `pathtally --zip release.zip`.

Found a missed conflict or a false alarm? [Report it here](https://github.com/Dushyanth-c/PathTally/issues/new?template=filename.md) with your operating system, expected result and a fictional filename pair. Keep private project paths out of public reports.

## Check a release before shipping

From the extracted PathTally folder, try the tool on any local ZIP or Python wheel.

```sh
python3 pathtally.py --zip ../release.zip
python3 pathtally.py --zip ../release.zip --json
```

In ZIP mode, PathTally also detects duplicate entries and paths used as both
files and directories. The scanned count measures distinct member names.
Use archives from trusted sources. This filename check does not validate
archive integrity or establish that an archive is safe to extract.

## Install the command locally (optional)

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
pathtally --help
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`.
The single script works without installation. The package has no runtime dependencies.

## Reproduce a release check

After installation, run `python examples/check_wheels.py` to scan wheels bundled
with Python, or supply the path to a pip wheel as an argument. The example builds
an in-memory copy of the path list and introduces a case collision and a reserved
device name. It exits with code 1 if either goes undetected.

In a local Python 3.12 run, the pip 26.3 wheel contained 513 distinct member names.
The original produced zero findings. Both introduced problems were detected.
This is a controlled check on one package. It cannot measure real-world adoption
or the overall false-positive rate.

## Try it

From the extracted folder, run the built-in example with Python 3.10 or newer.

```sh
python3 pathtally.py --demo
```

```text
[collision] 'src/Config.py', 'src/config.py' Choose distinct names or unify the directory spelling.
[device] 'docs/AUX.md' Rename the Windows device name, including its stem.
4 paths checked, 2 findings
```

The demo intentionally exits with code 1. Both names in the first finding may represent
different files on Linux. Inspect both before renaming either on a case-sensitive system.
For the second finding, rename AUX.md to something descriptive like auxiliary-notes.md.

## Check a project

Use Git 2.30 or newer. Replace ../my-project with a local Git repository path.
On Windows, use py -3 in place of python3.

```sh
# Scan the entire index, including staged changes
python3 pathtally.py ../my-project

# Review a commit without switching branches
python3 pathtally.py ../my-project --ref HEAD --json

# Show only findings introduced by staged changes
python3 pathtally.py ../my-project --base HEAD

# Compare two locally available revisions
python3 pathtally.py ../my-project --ref HEAD --base origin/main
```

With no directory argument, the current repository is scanned. The index excludes
untracked files and unstaged renames. Revision mode can also scan a bare repository.
The baseline hides unchanged findings and collision groups that only shrank. Adding a third spelling reports
the whole changed group again. Fetch the base revision first in shallow CI clones.

| Exit | Meaning |
| --- | --- |
| 0 | No findings in scope |
| 1 | Review the listed paths |
| 2 | Invalid arguments, Git error or missing revision |

JSON output contains a scanned path count and findings with rule, paths and hint fields.
Errors go to stderr. Path names can contain private data, so review reports before sharing.

## Add to a team workflow

Copy pathtally.py and LICENSE into tools/pathtally/ in a project. Add this step after
checkout and Python setup in a Linux CI job. Keep the license with redistributed copies.

```yaml
- name: Check tracked filenames
  run: python3 tools/pathtally/pathtally.py --ref HEAD
```

For a local check before committing, run the same command without --ref HEAD.
This repository's own workflow also runs the test suite.

## Scope

The tool compares files and directory prefixes using Unicode case folding and NFC
normalization. It flags common Windows device names, forbidden characters, trailing
periods or spaces, and invalid UTF-8. The comparison is a heuristic. Filesystems vary,
so confirm findings on the affected system. Path lengths, symlink destinations,
submodule contents and platform-specific filesystem settings are outside its scope.

## Contributing

Run `python3 -m unittest -v`. For a false positive or missed case, share a minimal
fictional path pair, OS, filesystem settings if known, expected behavior and actual
output. Add a regression test using strings so contributors can run it even on systems
that cannot create the affected filenames.

Released under the MIT license.
