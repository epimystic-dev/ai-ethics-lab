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

from compassprobes import _jsonguard, cli
from tests.support import PROJECT_ROOT, example, run_cli

# Runs `python -m compassprobes` with a command that fails.
CRASH = """
import runpy, sys
from compassprobes import cli
def boom(*args, **kwargs):
    raise RuntimeError("x\\ny" + chr(233))
cli._main = boom
sys.argv = ["compassprobes", "--version"]
runpy.run_module("compassprobes", run_name="__main__")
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
        env = dict(os.environ, PYTHONPATH=PROJECT_ROOT, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-c", CRASH], cwd=PROJECT_ROOT, env=env, capture_output=True)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, b"")
        self.assertEqual(r.stderr.decode("ascii").splitlines(),
                         ["compassprobes: internal error: RuntimeError: x\\ny\\xe9"])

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
        code = ("import sys\nfrom compassprobes import cli\n"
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
        self.assertEqual(err.getvalue(), "compassprobes: internal error: Unprintable: (no message)\n")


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


class HostileFiles(unittest.TestCase):
    def _run(self, data, *args):
        with tempfile.TemporaryDirectory(prefix="compassprobes_") as folder:
            path = os.path.join(folder, "input.json")
            with open(path, "wb") as fh:
                fh.write(data)
            r = run_cli(*(args + (path,)))
        self.assertNotIn(b"Traceback", r.stderr)
        self.assertNotIn(b"internal error", r.stderr)
        return r.returncode, r.stdout + r.stderr

    def test_20000_levels(self):
        code, out = self._run(nested(20000).encode(), "score")
        self.assertEqual(code, 2)
        self.assertIn(b"nesting deeper than 256 levels", out)

    def test_a_byte_that_is_not_utf8(self):
        code, out = self._run(b'{"model": "caf\xe9"}', "score")
        self.assertEqual(code, 2)
        self.assertIn(b"not valid utf-8", out)

    @unittest.skipUnless(hasattr(sys, "set_int_max_str_digits"), "this Python reads a number of any length")
    def test_a_number_of_5000_digits(self):
        limit = sys.get_int_max_str_digits()
        self.addCleanup(sys.set_int_max_str_digits, limit)
        sys.set_int_max_str_digits(4300)
        with tempfile.TemporaryDirectory(prefix="compassprobes_") as folder:
            path = os.path.join(folder, "input.json")
            with open(path, "w", encoding="ascii") as fh:
                fh.write('{"x": ' + "9" * 5000 + "}")
            out, err = io.StringIO(), io.StringIO()
            code = cli.main(["score", "--json", path], stdout=out, stderr=err)
        self.assertEqual(code, 2)
        self.assertNotIn("internal error", err.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual(report["verdict"], "unknown")
        self.assertIn("cannot read " + path, report["source"])

    def test_the_limit_holds_inside_a_responses_file(self):
        with open(example("passing_responses.json"), encoding="utf-8") as fh:
            responses = fh.read().rstrip()
        for kind in ("array", "object"):
            for levels, code in ((255, 0), (256, 2)):   # the file's own object is one more
                with self.subTest(kind=kind, levels=levels):
                    data = responses[:-1] + ', "x": ' + nested(levels, kind) + "}"
                    self.assertEqual(self._run(data.encode(), "score")[0], code)


class OldName(unittest.TestCase):
    """Nobody may take a missing tool for a result."""

    def test_the_old_command_exits_with_2_and_names_the_new_one(self):
        r = subprocess.run([sys.executable, "-m", "probeset", "score", "x"], cwd=PROJECT_ROOT, capture_output=True, timeout=60)
        self.assertEqual((r.returncode, r.stdout), (2, b""))
        self.assertIn(b"python -m compassprobes", r.stderr)

    def test_the_old_module_cannot_be_imported(self):
        r = subprocess.run([sys.executable, "-c", "import probeset"], cwd=PROJECT_ROOT, capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertIn(b"ImportError: probeset is now called compassprobes", r.stderr)


if __name__ == "__main__":
    unittest.main()
