# Contributing to PathTally

Start with a pair of fictional filenames that illustrates the problem. State whether
you observed the behavior in a Git checkout or an archive, and which operating system
and filesystem you used. Search existing issues before opening a report.

For a code change, run `python3 -m unittest -v` before and after your edit. Add a
regression test using an in-memory archive or string paths. Include the command and
expected output in your pull request. Keep scans read-only and avoid extra runtime
dependencies. If a rule is heuristic, document known false positives.

## Reviewing a release

1. Reproduce reported problems and record which environments were tested.
2. Review the regression tests and any changes to JSON fields or exit codes.
3. Check CI results across supported operating systems. Investigate failures.
4. Build with `python3 -m pip wheel . -w dist` and install the wheel in a clean environment.
5. Run the example in the README and scan the release archive before publishing.
6. Record the version, verified changes and known limitations in the release notes.
