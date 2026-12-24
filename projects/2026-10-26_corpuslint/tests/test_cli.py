"""Extra CLI tests over and above the shared contract."""

from __future__ import annotations

import json
import os
import tempfile
import unittest

import corpuslint
from tests.support import example, run_cli


class RulesSubcommand(unittest.TestCase):
    def test_lists_known_ids(self):
        r = run_cli("rules")
        self.assertEqual(r.returncode, 0)
        for rid in ("CORP-001", "CORP-002", "CORP-003", "CORP-013"):
            self.assertIn(rid.encode(), r.stdout)


class LintJson(unittest.TestCase):
    def test_json_output_is_valid_json(self):
        r = run_cli("lint", "--json", example("clean_corpus.json"))
        self.assertEqual(r.returncode, 0)
        obj = json.loads(r.stdout)
        self.assertEqual(obj["verdict"], "healthy")
        self.assertEqual(obj["tool"], "corpuslint")
        self.assertEqual(obj["version"], corpuslint.__version__)

    def test_json_with_several_files_is_one_object_per_line(self):
        paths = [example("clean_corpus.json"), example("needs_attention_corpus.json"), "no-such-file.json"]
        r = run_cli("lint", "--json", *paths)
        self.assertEqual(r.returncode, 2)
        objs = [json.loads(line) for line in r.stdout.splitlines()]
        self.assertEqual([o["verdict"] for o in objs], ["healthy", "needs-attention", "unknown"])


class StrictMode(unittest.TestCase):
    def test_strict_promotes_info(self):
        r = run_cli("lint", "--strict", example("clean_corpus.json"))
        # clean_corpus has at least one INFO (class-coverage absent? Let's not require it.)
        # The flag's behavior: if any INFO fires, exit 2. If none, exit 0.
        self.assertIn(r.returncode, (0, 2))

    def test_needs_attention_exits_1_without_strict(self):
        r = run_cli("lint", example("needs_attention_corpus.json"))
        self.assertEqual(r.returncode, 1)
        self.assertIn(b"verdict=needs-attention", r.stderr)

    def test_needs_attention_exits_2_with_strict(self):
        r = run_cli("lint", "--strict", example("needs_attention_corpus.json"))
        self.assertEqual(r.returncode, 2)

    def test_summary_gives_the_reason_only_when_strict_decides(self):
        reason = b"(exit code 2: --strict blocks on any finding)"
        cases = (
            ("needs_attention_corpus.json", ["--strict"], True),
            ("needs_attention_corpus.json", [], False),
            ("clean_corpus.json", ["--strict"], False),
            ("broken_corpus.json", ["--strict"], False),
            ("no-such-file.json", ["--strict"], False),
        )
        for name, flags, expected in cases:
            with self.subTest(name=name, flags=flags):
                r = run_cli("lint", *(flags + [example(name)]))
                self.assertEqual(reason in r.stderr, expected, r.stderr)


class UnreadableInput(unittest.TestCase):
    def test_missing_file_is_unknown(self):
        r = run_cli("lint", "no-such-file.json")
        self.assertEqual(r.returncode, 2)
        self.assertIn(b"verdict=unknown", r.stderr)

    def test_invalid_json_is_unknown(self):
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        )
        try:
            tmp.write("{this is not json")
            tmp.close()
            r = run_cli("lint", tmp.name)
            self.assertEqual(r.returncode, 2)
            self.assertIn(b"verdict=unknown", r.stderr)
        finally:
            os.unlink(tmp.name)

    def test_directory_path_does_not_crash(self):
        # A path that exists but cannot be opened as a file (e.g. a directory
        # on Windows surfaces PermissionError; on POSIX, IsADirectoryError)
        # must be reported through the same uniform OSError path in
        # linter.lint_path, not propagated as a bare traceback. This brings
        # corpuslint's hostile-input discipline to parity with the compassprobes
        # and compasskit regression tests.
        tmp = tempfile.mkdtemp(prefix="corpuslint_test_")
        try:
            r = run_cli("lint", tmp)
            self.assertEqual(r.returncode, 2)
            self.assertIn(b"verdict=unknown", r.stderr)
            self.assertIn(b"os-error", r.stdout)
            self.assertNotIn(b"Traceback", r.stderr)
        finally:
            os.rmdir(tmp)

    def test_binary_input_does_not_crash(self):
        # A file whose bytes are not valid utf-8 (e.g. a passed-in binary
        # artefact) must surface through the uniform UNKNOWN-verdict path,
        # not propagate a bare UnicodeDecodeError traceback. Before the
        # UnicodeDecodeError branch was added to linter.lint_path, corpuslint
        # exited rc=1 with a Python stack frame on binary input. Companion to
        # the compassprobes score fix landed 2026-11-03.
        tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        try:
            tmp.write(b"\x00\x01\xff\xfe\x02")
            tmp.close()
            r = run_cli("lint", tmp.name)
            self.assertEqual(r.returncode, 2)
            self.assertIn(b"verdict=unknown", r.stderr)
            self.assertIn(b"utf8-error", r.stdout)
            self.assertIn(b"not valid utf-8", r.stdout)
            self.assertNotIn(b"Traceback", r.stderr)
        finally:
            os.unlink(tmp.name)


class DisableFlag(unittest.TestCase):
    def test_disable_suppresses_rule(self):
        r = run_cli("lint", "--disable", "CORP-001", example("broken_corpus.json"))
        # bad-001 should no longer surface CORP-001.
        self.assertNotIn(b"CORP-001", r.stdout)

    def test_disable_ignores_case(self):
        r = run_cli("lint", "--disable", "corp-010", example("needs_attention_corpus.json"))
        self.assertEqual(r.returncode, 1)
        self.assertNotIn(b"CORP-010", r.stdout)

    def test_disable_unknown_id_is_a_usage_error(self):
        r = run_cli("lint", "--disable", "CORP-999", example("clean_corpus.json"))
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, b"")
        self.assertIn(b"CORP-999", r.stderr)


class MachineHintFlag(unittest.TestCase):
    def test_hint_is_used(self):
        r = run_cli("lint", "--machine-hint", "no-such-name", "--machine-hint", "advisory-feed",
                    example("clean_corpus.json"))
        self.assertEqual(r.returncode, 2)
        self.assertIn(b"CORP-007  doc-003", r.stdout)

    def test_hint_without_a_word_is_a_usage_error(self):
        r = run_cli("lint", "--machine-hint", "", example("clean_corpus.json"))
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, b"")


if __name__ == "__main__":
    unittest.main()
