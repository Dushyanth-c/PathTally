import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from pathtally import audit, main, tracked


class Rules(unittest.TestCase):
    def test_clean(self):
        self.assertFalse(audit(["dir/a", "dir/b", "auxiliary.txt", "com10", ".env"]))

    def test_device(self):
        for name in ["NUL", "a/aux.py", "COM1.log", "lPt².a.b", "con .log"]:
            self.assertIn(("device", (name,)), audit([name]))

    def test_nested(self):
        self.assertEqual(audit(["Src/a", "src/b"]), {("collision", ("Src", "src"))})

    def test_file_directory(self):
        self.assertIn(("collision", ("Doc", "doc")), audit(["Doc", "doc/b"]))

    def test_unicode(self):
        self.assertTrue(audit(["caf\u00e9", "cafe\u0301"]))

    def test_invalid(self):
        for char in '<>:"\\|?*\n':
            self.assertIn(("invalid", (char,)), audit([char]))

    def test_encoding(self):
        self.assertIn(("encoding", ("\udcff",)), audit(["\udcff"]))

    def test_trailing(self):
        self.assertEqual(len(audit(["dir./a", "dir./b", "x "])), 2)

    def test_demo(self):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(main(["--demo", "--json"]), 1)
        self.assertEqual(len(json.loads(buf.getvalue())["findings"]), 2)


class GitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        self.git("config", "core.ignorecase", "false")
        (self.root / "sub").mkdir()
        (self.root / "sub/a").touch()
        (self.root / "other").touch()
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.org",
                 "commit", "-qm", "fixture")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True)

    def test_subdir(self):
        self.assertEqual(tracked(self.root / "sub"), ["other", "sub/a"])

    def test_index(self):
        (self.root / "untracked").touch()
        self.git("update-index", "--add", "--cacheinfo",
                 "100644,e69de29bb2d1d6434b8b29ae775ad8c2e48c5391,OTHER")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(self.root), "--base", "HEAD"]), 1)
            self.assertEqual(main([str(self.root), "--ref", "HEAD"]), 0)
            tree = subprocess.check_output(["git", "write-tree"], cwd=self.root).decode().strip()
            self.assertEqual(main([str(self.root), "--base", tree]), 0)
        self.assertNotIn("untracked", tracked(self.root))

    def test_bad_ref(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main([str(self.root), "--ref", "missing"]), 2)


class ArchiveTests(unittest.TestCase):
    def scan(self, *names):
        import zipfile
        import warnings
        from pathtally import inspect_zip
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as out, warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            for name in names:
                out.writestr(name, b"")
        return inspect_zip(stream)[1]

    def test_directory(self):
        self.assertFalse(self.scan("docs/", "docs/help.txt"))

    def test_duplicate(self):
        self.assertEqual(self.scan("a", "a"), {("duplicate", ("a",))})

    def test_directory_conflict(self):
        self.assertEqual(self.scan("a/b", "a"), {("kind", ("a",))})

    def test_nested_collision(self):
        self.assertIn(("collision", ("A", "a")), self.scan("A/b", "a/c"))

    def test_empty_device_dir(self):
        self.assertIn(("device", ("aux",)), self.scan("aux/"))

    def test_corrupt_zip(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--zip", __file__]), 2)

    def test_clean_cli(self):
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.zip"
            with zipfile.ZipFile(path, "w") as out:
                out.writestr("data.txt", "hello")
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(main(["--zip", str(path), "--json"]), 0)
            self.assertEqual(json.loads(buf.getvalue()), {"scanned": 1, "findings": []})
            self.assertFalse((Path(tmp) / "data.txt").exists())


class ReportTests(unittest.TestCase):
    def test_partial_fix(self):
        from pathtally import introduced
        self.assertFalse(introduced(audit(["A", "a"]), audit(["A", "a"])))
        self.assertFalse(introduced(audit(["File", "file"]), audit(["FILE", "File", "file"])))

    def test_new_variant(self):
        from pathtally import introduced
        group = audit(["File", "file", "FILE"])
        self.assertEqual(introduced(group, audit(["file", "File"])), group)

    def test_escaped_names(self):
        from pathtally import report_html
        doc = report_html(1, [dict(rule="invalid", paths=["<script>alert(1)", "x\udcff"], hint="fix")])
        self.assertIn("&lt;script&gt;", doc)
        self.assertEqual(doc.count("<script>"), 1)
        doc.encode("utf-8")

    def test_html_cli(self):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(main(["--demo", "--html"]), 1)
        self.assertIn("All findings: 2", buf.getvalue())

    def test_clean(self):
        from pathtally import report_html
        self.assertIn("No findings in scope", report_html(0, [], True))
