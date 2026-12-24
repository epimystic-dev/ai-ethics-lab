"""A run that did not finish never looks like a pass: a crash or unreadable input exits with 2,
and the limit on JSON nesting does not depend on the interpreter."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from compasskit import _jsonguard, cli
from tests.support import PKG_DIR, example, run_cli, run_main

# Runs `python -m compasskit` with a command that fails.
CRASH = """
import runpy, sys
from compasskit import cli
def boom(*args, **kwargs):
    raise RuntimeError("x\\ny" + chr(233))
cli._main = boom
sys.argv = ["compasskit", "--version"]
runpy.run_module("compasskit", run_name="__main__")
"""


def nested(levels, kind="array"):
    """JSON text with this many levels of arrays or objects."""
    if kind == "array":
        return "[" * levels + "]" * levels
    return '{"a":' * levels + "1" + "}" * levels


class Unwritable(io.StringIO):
    def write(self, text):
        raise OSError("closed")


class Crash(unittest.TestCase):
    def test_exit_code_and_one_line_on_stderr(self):
        env = dict(os.environ, PYTHONPATH=PKG_DIR, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-c", CRASH], cwd=PKG_DIR, env=env, capture_output=True)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, b"")
        self.assertEqual(r.stderr.decode("ascii").splitlines(),
                         ["compasskit: internal error: RuntimeError: x\\ny\\xe9"])

    def test_exit_code_when_stderr_cannot_be_written(self):
        with mock.patch.object(cli, "_main", side_effect=RuntimeError("x")):
            self.assertEqual(cli.main([], stderr=Unwritable()), 2)

    def test_help_and_ctrl_c_are_not_crashes(self):
        for exc in (SystemExit(0), KeyboardInterrupt()):
            with mock.patch.object(cli, "_main", side_effect=exc):
                with self.assertRaises(type(exc)):
                    cli.main([])

    def test_exit_code_of_a_process_that_cannot_write_to_stderr(self):
        # Python flushes its own stderr again at exit. A failure there would
        # replace the exit code with 120.
        project = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        code = ("import sys\nfrom compasskit import cli\n"
                "def broken(*args, **kwargs):\n    raise RuntimeError('x')\n"
                "cli._main = broken\nsys.exit(cli.main([]))\n")
        with open(__file__, "rb") as read_only:
            r = subprocess.run([sys.executable, "-c", code], cwd=project, timeout=60,
                               stdout=subprocess.DEVNULL, stderr=read_only)
        self.assertEqual(r.returncode, 2)

    def test_crash_whose_message_cannot_be_read(self):
        class Unprintable(Exception):
            def __str__(self):
                raise RuntimeError("no text")

        err = io.StringIO()
        with mock.patch.object(cli, "_main", side_effect=Unprintable):
            self.assertEqual(cli.main([], stderr=err), 2)
        self.assertEqual(err.getvalue(), "compasskit: internal error: Unprintable: (no message)\n")


class NestingGuard(unittest.TestCase):
    def test_256_levels_are_read_and_257_are_refused(self):
        for kind in ("array", "object"):
            with self.subTest(kind=kind):
                self.assertEqual(json.dumps(_jsonguard.loads(nested(256, kind)), separators=(",", ":")),
                                 nested(256, kind))
                with self.assertRaises(json.JSONDecodeError):
                    _jsonguard.loads(nested(257, kind))

    def test_brackets_in_strings_and_side_by_side_do_not_count(self):
        for value in ("[" * 1000, '"' + "{" * 1000, "\\" + "[" * 1000, [[]] * 1000):
            self.assertEqual(_jsonguard.loads(json.dumps([value])), [value])


COMMANDS = (("audit",), ("declare",), ("validate", "belief"), ("ledger-verify",))


class HostileFiles(unittest.TestCase):
    def _run(self, data, *args):
        with tempfile.TemporaryDirectory(prefix="compasskit_") as folder:
            path = os.path.join(folder, "input.json")
            with open(path, "wb") as fh:
                fh.write(data)
            r = run_cli(*(args + (path,)))
        self.assertNotIn(b"Traceback", r.stderr)
        self.assertNotIn(b"internal error", r.stderr)
        return r.returncode, r.stdout + r.stderr

    def test_20000_levels(self):
        for args in COMMANDS:
            with self.subTest(args=args):
                code, out = self._run(nested(20000).encode(), *args)
                self.assertEqual(code, 2)
                self.assertIn(b"nesting deeper than 256 levels", out)

    def test_a_byte_that_is_not_utf8(self):
        for args in COMMANDS:
            with self.subTest(args=args):
                code, out = self._run(b'{"system": "caf\xe9"}', *args)
                self.assertEqual(code, 2)
                self.assertIn(b"cannot read", out)

    def test_the_limit_is_the_same_for_every_command(self):
        folder = tempfile.TemporaryDirectory(prefix="compasskit_")
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "input.json")
        for args in COMMANDS:
            for kind in ("array", "object"):
                for levels in (256, 257):
                    with self.subTest(args=args, kind=kind, levels=levels):
                        with open(path, "w", encoding="ascii") as fh:
                            fh.write(nested(levels, kind))
                        code, out, err = run_main(*(args + (path,)))
                        self.assertEqual(code, 2)      # read, but not a record of any kind
                        self.assertEqual("nesting deeper" in out + err, levels == 257)

    def test_a_deep_line_in_a_file_of_records(self):
        with open(example("ledger.jsonl"), encoding="utf-8") as fh:
            first = fh.readline()
        code, out = self._run((first + nested(257)).encode(), "validate", "ledger-entry")
        self.assertEqual(code, 2)
        self.assertIn(b"line 2 is not JSON (nesting deeper than 256 levels", out)

    def test_an_output_file_that_cannot_be_written(self):
        with tempfile.TemporaryDirectory(prefix="compasskit_") as folder:
            r = run_cli("catalogue", "--output", os.path.join(folder, "missing", "c.md"))
        self.assertEqual(r.returncode, 2)
        self.assertEqual(len(r.stderr.splitlines()), 1)
        self.assertIn(b"FileNotFoundError", r.stderr)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
