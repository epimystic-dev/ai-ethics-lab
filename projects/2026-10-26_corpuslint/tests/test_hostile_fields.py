"""A manifest field of an unexpected type gives a finding or is ignored; it never
ends the run with a traceback or with the exit code for 'warnings only'."""

from __future__ import annotations

import copy
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from corpuslint import LintError, Rule, Severity, lint, lint_path
from corpuslint.cli import main
from corpuslint.model import TESTIMONY_CLASSES
from tests.support import example

VALUES = (42, 1.5, True, ["x"], {"k": 1}, "x")

# Where to put each value: a path into the manifest.
DOC = ("documents", 1)
STEP = DOC + ("chain_of_custody", 0)
FIELDS = (
    DOC + ("id",),
    DOC + ("testimony_class",),
    DOC + ("testifier",),
    DOC + ("testifier", "name"),
    DOC + ("testifier", "domain"),
    DOC + ("testifier", "trust_weight"),
    DOC + ("origin",),
    DOC + ("chain_of_custody",),
    STEP,
    STEP + ("actor",),
    STEP + ("operation",),
    STEP + ("timestamp",),
    DOC + ("downstream_of",),
    DOC + ("corroborated_by",),
    ("name",),
    ("independent_testifiers",),
    ("machine_hints",),
)


def _manifest(testimony_class="testimony"):
    def doc(doc_id, cls):
        return {
            "id": doc_id,
            "testimony_class": cls,
            "testifier": {"name": "source " + doc_id, "domain": "reference", "trust_weight": 0.5},
            "origin": "https://example.org/" + doc_id,
            "chain_of_custody": [
                {"actor": "a", "operation": "o", "timestamp": "2026-10-26T10:00:00Z"}
            ],
        }

    return {"name": "n", "documents": [doc("parent", "machine_generated"), doc("d", testimony_class)]}


def _put(manifest, path, value):
    m = copy.deepcopy(manifest)
    node = m
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return m


def _ids_with(path, value, testimony_class="perception"):
    return lint(_put(_manifest(testimony_class), path, value)).rule_ids()


class EveryFieldEveryType(unittest.TestCase):
    def test_no_traceback_and_a_true_exit_code(self):
        expected_rc = {Severity.HIGH: 2, Severity.MEDIUM: 1, Severity.INFO: 0}
        # The whole command runs, but the several hundred manifests are handed to
        # the file reader in memory; writing each one to disk takes minutes.
        path = example("clean_corpus.json")
        for cls in TESTIMONY_CLASSES:
            for field in FIELDS:
                for value in VALUES:
                    with self.subTest(cls=cls, field=field, value=value):
                        data = _put(_manifest(cls), field, value)
                        out, err = io.StringIO(), io.StringIO()
                        with mock.patch("corpuslint.linter.json.load", return_value=data):
                            rc = main(["lint", "--json", path], stdout=out, stderr=err)
                        report = json.loads(out.getvalue())
                        self.assertNotEqual(report["verdict"], "unknown", report["source"])
                        worst = max([expected_rc[f["severity"]] for f in report["findings"]] or [0])
                        self.assertEqual(rc, worst)
                        self.assertNotIn("Traceback", err.getvalue())


class WhichFinding(unittest.TestCase):
    def test_class_not_a_string(self):
        for value in (42, 0, False, ["perception"], [], {"k": 1}):
            with self.subTest(value=value):
                ids = _ids_with(DOC + ("testimony_class",), value)
                self.assertIn("CORP-002", ids)
                self.assertNotIn("CORP-001", ids)

    def test_origin_not_a_string(self):
        for value in (42, 0, ["x"], {"url": "https://example.org/a"}):
            with self.subTest(value=value):
                r = lint(_put(_manifest("perception"), DOC + ("origin",), value))
                self.assertEqual(r.rule_ids(), ["CORP-011"])
                self.assertEqual(r.findings[0].message, "origin is not a string")

    def test_chain_not_a_list_gives_one_finding(self):
        for value in (42, 0, "abc", {"actor": "a"}, None, []):
            with self.subTest(value=value):
                self.assertEqual(_ids_with(DOC + ("chain_of_custody",), value), ["CORP-003"])

    def test_timestamp_not_a_string(self):
        self.assertEqual(_ids_with(STEP + ("timestamp",), 1761472800), ["CORP-014"])

    def test_testifier_name_not_a_string_is_no_machine_name(self):
        ids = _ids_with(DOC + ("testifier", "name"), ["ai-generated"])
        self.assertNotIn("CORP-007", ids)


class Lineage(unittest.TestCase):
    def _ids(self, value):
        return _ids_with(DOC + ("downstream_of",), value, "machine_generated")

    def test_several_parents(self):
        self.assertIn("CORP-009", self._ids(["elsewhere", "parent"]))
        self.assertNotIn("CORP-015", self._ids(["elsewhere", "parent"]))
        self.assertNotIn("CORP-009", self._ids(["elsewhere", "nowhere"]))

    def test_malformed(self):
        for value in (42, True, {"k": 1}, "", [], [""], ["parent", 42]):
            with self.subTest(value=value):
                self.assertIn("CORP-015", self._ids(value))

    def test_absent_or_well_formed(self):
        for value in (None, "parent", ["parent"]):
            with self.subTest(value=value):
                self.assertNotIn("CORP-015", self._ids(value))


class OptionalFields(unittest.TestCase):
    def test_wrong_type_is_manifest_shape(self):
        cases = (
            (("independent_testifiers",), (1.5, True, "2", ["x"], -1)),
            (("machine_hints",), ("x", 42, {"k": 1}, ["ok", 42], ["--"])),
            (DOC + ("corroborated_by",), ("parent", 42, {"k": 1}, ["parent", 42], [""])),
        )
        for path, values in cases:
            for value in values:
                with self.subTest(path=path, value=value):
                    self.assertIn("CORP-012", _ids_with(path, value))

    def test_right_type_is_clean(self):
        cases = (
            (("independent_testifiers",), (None, 0)),
            (("machine_hints",), (None, [], ["text writer"])),
            (DOC + ("corroborated_by",), (None, [], ["parent"], ["not-in-the-manifest"])),
        )
        for path, values in cases:
            for value in values:
                with self.subTest(path=path, value=value):
                    self.assertEqual(_ids_with(path, value), [])


class FailingRule(unittest.TestCase):
    def test_exception_in_a_rule_is_unknown_not_a_traceback(self):
        def broken(manifest):
            raise TypeError("boom")
            yield

        rule = Rule(id="CORP-001", severity=Severity.HIGH, name="n", description="d", check=broken)
        with mock.patch("corpuslint.linter.ALL_RULES", [rule]):
            with self.assertRaisesRegex(LintError, "^internal error in CORP-001: TypeError$"):
                lint(_manifest())
            with tempfile.TemporaryDirectory(prefix="corpuslint_test_") as tmp:
                path = os.path.join(tmp, "m.json")
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(_manifest(), fh)
                self.assertEqual(lint_path(path).verdict, "unknown")
                self.assertEqual(main(["lint", path], stdout=io.StringIO(), stderr=io.StringIO()), 2)


if __name__ == "__main__":
    unittest.main()
