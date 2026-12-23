"""Helpers shared by the tests. Importable as `from tests.support import ...`. ASCII only.

Every temporary file is made in a `tempfile` folder outside the checkout. `run_cli` starts the real
entry point, `python -m plainask`; `call_cli` calls it in this process.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple, Union
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(HERE)
PACKAGE_DIR = os.path.join(PROJECT_ROOT, "plainask")
EXAMPLES_DIR = os.path.join(PROJECT_ROOT, "examples")

RULE_ID = re.compile(r"ASK-[0-9]{3}")
CLEAN = "The talk is on 5 May at 10:00."
HURRY = "Hurry, this offer ends soon."
SHAMED = "No thanks, I like paying full price"
LIMIT = ("A clean report means that none of these patterns was found. "
         "It does not mean that a message is honest.")

# the rules of the design: id -> (severity, name)
RULES: Dict[str, Tuple[str, str]] = {
    "ASK-001": ("MEDIUM", "hide-order"),
    "ASK-002": ("HIGH", "push-order"),
    "ASK-003": ("HIGH", "shamed-no"),
    "ASK-004": ("HIGH", "known-not-told"),
    "ASK-005": ("HIGH", "pressure-in-distress"),
    "ASK-006": ("HIGH", "over-own-limit"),
    "ASK-007": ("MEDIUM", "hurry-without-end"),
    "ASK-008": ("MEDIUM", "proof-not-shown"),
    "ASK-009": ("MEDIUM", "conditions-held-back"),
    "ASK-010": ("MEDIUM", "silence-as-yes"),
    "ASK-011": ("MEDIUM", "harder-no"),
    "ASK-012": ("MEDIUM", "later-never-no"),
    "ASK-013": ("MEDIUM", "last-again"),
    "ASK-014": ("MEDIUM", "one-sided"),
    "ASK-015": ("INFO", "pressure-wording"),
}


def example(*names: str) -> str:
    return os.path.join(EXAMPLES_DIR, *names)


def read_project_file(name: str) -> str:
    with open(os.path.join(PROJECT_ROOT, name), "r", encoding="utf-8") as fh:
        return fh.read()


@dataclass
class CliResult:
    returncode: int
    stdout: bytes
    stderr: bytes

    @property
    def out(self) -> str:
        return self.stdout.decode("ascii").replace("\r\n", "\n")

    @property
    def err(self) -> str:
        return self.stderr.decode("ascii").replace("\r\n", "\n")


def child_env(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = PROJECT_ROOT + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(extra or {})
    return env


def run_cli(*args: str, stdin: Union[None, str, bytes] = None, env: Optional[Dict[str, str]] = None,
            cwd: Optional[str] = None) -> CliResult:
    """Run `python -m plainask ARGS` and return its exit code and raw output."""
    if isinstance(stdin, str):
        stdin = stdin.encode("utf-8")
    proc = subprocess.run([sys.executable, "-m", "plainask"] + list(args), input=stdin if stdin is not None else b"",
                          cwd=cwd or PROJECT_ROOT, env=child_env(env), capture_output=True, timeout=300)
    return CliResult(proc.returncode, proc.stdout, proc.stderr)


def call_cli(*args: str, stdin: Union[None, str, bytes] = None, cwd: Optional[str] = None) -> CliResult:
    """The same through `cli.main` in this process. Starting an interpreter takes a good part of a second, so only
    what needs a process of its own uses `run_cli`: the contract of the command, pipes, consoles and determinism."""
    from plainask import cli
    if cwd:
        before = os.getcwd()
        os.chdir(cwd)
        try:
            return call_cli(*args, stdin=stdin)
        finally:
            os.chdir(before)
    if isinstance(stdin, str):
        stdin = stdin.encode("utf-8")
    out, err = io.BytesIO(), io.BytesIO()
    streams = (io.TextIOWrapper(io.BytesIO(stdin or b""), encoding="utf-8"), io.TextIOWrapper(out, encoding="utf-8", newline="\n"),
               io.TextIOWrapper(err, encoding="utf-8", newline="\n"))
    with mock.patch("sys.stdin", streams[0]), mock.patch("sys.stdout", streams[1]), mock.patch("sys.stderr", streams[2]):
        try:
            code = cli.main(list(args))
        except SystemExit as exc:
            code = exc.code
    for stream in streams[1:]:
        if not stream.closed:
            stream.flush()
    return CliResult(int(code or 0), out.getvalue(), err.getvalue())


def ids(result: Any) -> List[str]:
    """The ids of the rules that reported something above INFO, each once, sorted."""
    return sorted({f.rule_id for f in result.findings if f.severity != "INFO"})


def of(result: Any, rule_id: str) -> List[Any]:
    return [f for f in result.findings if f.rule_id == rule_id]


def table(report: str) -> Dict[str, int]:
    """The rows of the table in a text report: "deadline wording" -> number of messages."""
    rows = re.findall(r"^  ([a-z][a-z ]*?[a-z]) +([0-9]+) of [0-9]+ messages?\b", report, re.M)
    return {name: int(n) for name, n in rows}


class TempCase(unittest.TestCase):
    """A test with an empty folder of its own outside the checkout."""

    def setUp(self) -> None:
        self.dir = tempfile.mkdtemp(prefix="plainask-test-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def write(self, name: str, content: Union[str, bytes, dict, list]) -> str:
        """Write a file (text as UTF-8 with the line ends given, objects as JSON) and return its path."""
        if isinstance(content, (dict, list)):
            content = json.dumps(content)
        if isinstance(content, str):
            content = content.encode("utf-8")
        path = os.path.join(self.dir, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(content)
        return path

    def assertRefused(self, result: Any, name: str = "") -> None:
        """The input counts as not read: it is listed, and the verdict is unknown."""
        self.assertTrue(result.unread, "nothing is listed as not read")
        self.assertEqual(result.verdict(), "unknown")
        self.assertEqual(result.verdict(strict=True), "unknown")
        if name:
            self.assertIn(name, str(result.unread))

    def assertRead(self, result: Any) -> None:
        self.assertFalse(result.unread, "listed as not read: %s" % (result.unread,))

    def assertCleanFailure(self, r: CliResult) -> None:
        """Exit code 2, a message on standard error, no traceback."""
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertTrue(r.stderr.strip(), "nothing on standard error")
        self.assertNotIn(b"Traceback", r.stderr + r.stdout)
        self.assertNotRegex(r.stdout, rb"(?m)^verdict: healthy")
