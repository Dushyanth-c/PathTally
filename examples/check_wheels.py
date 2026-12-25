"""Compare bundled Python wheels with deliberately conflicting in-memory variants."""
import io
import json
import sys
import sysconfig
import zipfile
from pathlib import Path

from pathtally import inspect_zip


def check(wheel):
    names, baseline = inspect_zip(wheel)
    selected = next(n for n in sorted(names) if n.endswith(".py") and n != n.upper())
    altered = io.BytesIO()
    with zipfile.ZipFile(altered, "w") as out:
        for name in sorted(names):
            out.writestr(name, b"")
        out.writestr(selected.upper(), b"")
        out.writestr("fixtures/NUL.txt", b"")
    _, modified = inspect_zip(altered)
    new = modified - baseline
    detected = (("device", ("fixtures/NUL.txt",)) in new and
                ("collision", tuple(sorted([selected, selected.upper()]))) in new)
    return dict(wheel=wheel.name, names=len(names), original_findings=len(baseline),
                injected_pair_and_device_detected=detected)


if __name__ == "__main__":
    root = Path(sysconfig.get_path("stdlib")) / "ensurepip" / "_bundled"
    wheels = [Path(p) for p in sys.argv[1:]] or sorted(root.glob("*.whl"))
    if not wheels:
        sys.exit("Supply the path of a Python wheel containing .py files.")
    results = [check(w) for w in wheels]
    print(json.dumps(results, indent=2))
    sys.exit(int(not all(row["injected_pair_and_device_detected"] for row in results)))
