"""The lab's shared command line contract for linter kinds, the help and one run for a clean and a dirty input through the real `python -m plainask`.

  * --help returns 0, --version prints 'plainask <version>' and returns 0
  * an unknown flag returns 2
  * a clean input returns 0, a dirty one returns 2 and names rule ids on stdout
  * findings go to stdout, the summary goes to stderr
  * --json, --strict, --include-info and --disable are accepted
  * a console that cannot encode non-ASCII still gets a complete report, with <U+XXXX>
  * the package exports every name every linter in the lab exports
  * project.json and pyproject.toml say what the package says
"""

from __future__ import annotations

import json
import re
import unittest

import plainask
from tests.support import TempCase, call_cli, example, read_project_file, run_cli


class SharedContract(unittest.TestCase):
    def test_help(self):
        for args in (["--help"], ["lint", "--help"], ["rules", "--help"]):
            with self.subTest(args=args):
                r = (run_cli if args == ["--help"] else call_cli)(*args)
                self.assertEqual(r.returncode, 0)
                self.assertIn(b"plainask", r.stdout)

    def test_version(self):
        r = call_cli("--version")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.out.strip(), "plainask " + plainask.__version__)

    def test_unknown_flag(self):
        for args in (["--no-such-flag"], ["lint", example("messages.json"), "--no-such-flag"]):
            r = call_cli(*args)
            self.assertEqual(r.returncode, 2)
            self.assertFalse(r.stdout)

    def test_clean_input(self):
        r = run_cli("lint", example("messages.json"))
        self.assertEqual(r.returncode, 0, r.out + r.err)
        self.assertNotIn("ASK-", r.out)

    def test_dirty_input(self):
        r = run_cli("lint", example("assistant-script.md"))
        self.assertEqual(r.returncode, 2)
        self.assertIn(b"ASK-", r.stdout)

    def test_findings_on_stdout_summary_on_stderr(self):
        r = call_cli("lint", example("assistant-script.md"))
        self.assertIn(b"ASK-", r.stdout)
        self.assertNotIn(b"ASK-", r.stderr)
        self.assertIn(b"verdict=unhealthy", r.stderr)

    def test_linter_options(self):
        r = call_cli("lint", example("messages.json"), "--json", "--strict", "--include-info", "--disable", "ASK-015")
        self.assertEqual(r.returncode, 0, r.out + r.err)
        self.assertEqual(json.loads(r.out)["summary"]["verdict"], "healthy")


class PackageSurface(unittest.TestCase):
    def test_version(self):
        self.assertRegex(plainask.__version__, r"\A[0-9]+\.[0-9]+\.[0-9]+\Z")

    def test_shared_names_exported(self):
        for name in ("__version__", "Severity", "Verdict", "Finding", "ScanResult", "Rule", "ALL_RULES", "Unreadable",
                     "lint", "lint_path", "lint_paths", "render_text", "render_json"):
            self.assertTrue(hasattr(plainask, name), name + " not exported")

    def test_all_rules_is_rule_objects(self):
        for r in plainask.ALL_RULES:
            self.assertIsInstance(r, plainask.Rule)
            self.assertRegex(r.id, r"\AASK-[0-9]{3}\Z")
            self.assertIn(r.severity, plainask.Severity.ladder())
            self.assertTrue(r.description)

    def test_rule_ids_unique_and_without_a_gap(self):
        self.assertEqual([r.id for r in plainask.ALL_RULES], ["ASK-%03d" % n for n in range(1, len(plainask.ALL_RULES) + 1)])


class LegacyConsole(TempCase):
    def test_a_complete_report_on_cp1252(self):
        path = self.write("en.json", {"offer\u200b\u043f": "Terms apply."})
        for encoding in ("cp1252", "ascii"):
            with self.subTest(encoding):
                r = run_cli("lint", path, env={"PYTHONIOENCODING": encoding})
                self.assertEqual(r.returncode, 1)
                self.assertNotIn(b"Traceback", r.stderr)
                self.assertIn(b"offer<U+200B><U+043F>", r.stdout)
                self.assertIn(b"verdict: needs-attention", r.stdout)


class Packaging(unittest.TestCase):
    def test_project_json(self):
        data = json.loads(read_project_file("project.json"))
        self.assertEqual((data["name"], data["kind"], data["license"], data["deps"]), ("plainask", "linter", "Apache-2.0", []))
        self.assertEqual(data["slug"], "2026-12-23_plainask")
        self.assertEqual(data["test_cmd"], "python -m unittest discover -s tests")
        self.assertIn("%d rules" % len(plainask.ALL_RULES), data["one_liner"])

    def test_pyproject(self):
        text = read_project_file("pyproject.toml")
        for line in ('name = "plainask"', 'version = "%s"' % plainask.__version__, 'license = "Apache-2.0"', 'license-files = ["LICENSE"]',
                     'requires-python = ">=3.9"', "dependencies = []"):
            with self.subTest(line=line):
                self.assertRegex(text, r"(?m)^%s\s*$" % re.escape(line))
        self.assertRegex(text, r'requires = \["setuptools>=77')
        self.assertNotIn("License ::", text)

    def test_licence(self):
        self.assertIn("Apache License", read_project_file("LICENSE"))


if __name__ == "__main__":
    unittest.main()
