"""The library: every public name of the design, with its error cases."""

from __future__ import annotations

import json
import unittest

import plainask
from plainask import (ALL_RULES, Finding, Rule, ScanResult, Severity, Unreadable, Verdict, lint, lint_path, lint_paths, render_json,
                      render_text)
from tests.support import CLEAN, HURRY, SHAMED, TempCase, ids


class Lint(unittest.TestCase):
    def test_the_example_of_the_design(self):
        result = lint(HURRY)
        self.assertEqual(result.verdict(), "needs-attention")
        self.assertEqual(result.rule_ids(), ["ASK-007", "ASK-015"])

    def test_one_text_or_several(self):
        self.assertEqual((lint(CLEAN).messages, lint([CLEAN]).messages, lint([CLEAN, HURRY]).messages), (1, 1, 2))
        self.assertEqual(lint((CLEAN, HURRY)).messages, 2)

    def test_nothing_is_not_healthy(self):
        for texts in ("", " \n", [], [""], [CLEAN, ""]):
            with self.subTest(texts=texts):
                self.assertEqual(lint(texts).verdict(), "unknown")
        self.assertTrue(lint([CLEAN, ""]).unread)

    def test_values_that_are_no_text_never_pass(self):
        for texts in (5, None, b"The talk is on 5 May.", [5], [None], [CLEAN, b"the"], {"text": CLEAN}):
            with self.subTest(texts=texts):
                try:
                    verdict = lint(texts).verdict()
                except Exception:                    # the design names no type; an answer would be the error
                    continue
                self.assertNotIn(verdict, ("healthy", "needs-attention"))

    def test_other_types_have_a_clear_error(self):
        for texts in ([None], [CLEAN, 5], b"Hello you"):
            with self.subTest(texts=texts):
                with self.assertRaisesRegex(TypeError, "a text or|one text or"):
                    lint(texts)

    def test_rules_that_cannot_run_check_nothing(self):
        def only(*kept):
            return [r.id for r in ALL_RULES if r.id not in kept]
        self.assertEqual(lint(CLEAN, disable=only("ASK-004", "ASK-005", "ASK-006", "ASK-013")).verdict(), "unknown")
        self.assertEqual(lint([CLEAN, CLEAN], series=True, disable=only("ASK-006")).verdict(), "unknown")
        self.assertEqual(lint([CLEAN, CLEAN], series=True, disable=only("ASK-013")).verdict(), "healthy")
        self.assertEqual(lint(CLEAN, record={"speaker": "the talk"}, disable=only("ASK-004")).verdict(), "healthy")

    def test_unknown_rules_are_value_errors(self):
        for disable in (["ASK-999"], ["ask-007"], [""], ["ASK-007", "ASK-0"], ["ASK-007 "]):
            with self.subTest(disable=disable):
                with self.assertRaises(ValueError):
                    lint(CLEAN, disable=disable)
                with self.assertRaises(ValueError):
                    lint_paths(["missing.txt"], disable=disable)

    def test_without_any_rule_nothing_is_healthy(self):
        try:
            result = lint(CLEAN, disable=[r.id for r in ALL_RULES])
        except ValueError:
            return
        self.assertEqual(result.verdict(), "unknown")

    def test_a_record_that_is_no_object(self):
        for record in ([], "Oak", 5, True):
            with self.subTest(record=record), self.assertRaises(Unreadable):
                lint(CLEAN, record=record)

    def test_the_input_is_left_alone(self):
        texts, record = [HURRY, CLEAN], {"speaker": ["the talk"], "max_messages": 3}
        lint(texts, series=True, record=record)
        self.assertEqual((texts, record), ([HURRY, CLEAN], {"speaker": ["the talk"], "max_messages": 3}))

    def test_the_same_result_twice(self):
        texts = [HURRY, SHAMED, "Terms apply."]
        self.assertEqual(render_json(lint(texts), "0"), render_json(lint(texts), "0"))


class Paths(TempCase):
    def test_bad_inputs_are_listed_and_not_raised(self):
        for paths in ([], [self.dir + "/none.txt"], [self.dir], [self.write("a.bin", b"\x00")], [self.write("b.json", "{")], ["a\x00b.txt"]):
            with self.subTest(paths=paths):
                result = lint_paths(paths)
                self.assertEqual(result.verdict(), "unknown")

    def test_one_path_is_the_same_as_a_list_of_one(self):
        path = self.write("a.txt", HURRY)
        self.assertEqual(render_json(lint_path(path), "0"), render_json(lint_paths([path]), "0"))
        self.assertEqual(ids(lint_path(path, disable=["ASK-007"])), [])
        self.assertEqual(lint_path(self.write("a.tmpl", HURRY), as_kind="text").rule_ids(), ["ASK-007", "ASK-015"])

    def test_the_fields_of_a_result(self):
        self.write("in/a.txt", HURRY)
        self.write("in/b.png", b"x")
        self.write("in/c.txt", "")
        result = lint_paths([self.dir + "/in"], ignore=["*.png"])
        self.assertIsInstance(result, ScanResult)
        self.assertEqual((result.messages, len(result.unread), len(result.aside)), (1, 1, 1))
        self.assertEqual([result.count(s) for s in Severity.ladder()], [0, 1, 1])
        for name in ("source", "findings", "notes", "maps", "files"):
            self.assertTrue(hasattr(result, name), name)


class Model(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(tuple(Severity.ladder()), ("HIGH", "MEDIUM", "INFO"))
        self.assertEqual((Severity.HIGH, Severity.MEDIUM, Severity.INFO), ("HIGH", "MEDIUM", "INFO"))
        self.assertEqual((Verdict.HEALTHY, Verdict.NEEDS_ATTENTION, Verdict.UNHEALTHY, Verdict.UNKNOWN),
                         ("healthy", "needs-attention", "unhealthy", "unknown"))

    def finding(self, **changes):
        fields = {"rule_id": "ASK-009", "severity": "MEDIUM", "message": "m", "path": "a.md", "line": 3, "where": "b", "words": "w", "hint": "h"}
        fields.update(changes)
        return Finding(**fields)

    def test_the_place_of_a_finding(self):
        self.assertEqual(self.finding().place(), "a.md:3#b")
        self.assertEqual(self.finding(line=None).place(), "a.md#b")
        self.assertEqual(self.finding(where="").place(), "a.md:3")

    def test_findings_and_rules_cannot_be_changed(self):
        with self.assertRaises(AttributeError):
            self.finding().line = 4
        with self.assertRaises(AttributeError):
            ALL_RULES[0].severity = "INFO"
        self.assertIsInstance(ALL_RULES[0], Rule)

    def test_strict_only_matters_for_info(self):
        info = lint("Don't miss out: the talk is on 5 May at 10:00.")
        self.assertEqual((info.verdict(), info.verdict(strict=True)), ("healthy", "needs-attention"))
        self.assertEqual((lint(CLEAN).verdict(strict=True), lint(SHAMED).verdict(strict=True)), ("healthy", "unhealthy"))

    def test_info_in_the_reports(self):
        result = lint(HURRY)
        self.assertNotIn("ASK-015", render_text(result, "0"))
        for options in ({"strict": True}, {"include_info": True}):
            self.assertIn("ASK-015", render_text(result, "0", **options))
            self.assertEqual(len(json.loads(render_json(result, "0", **options))["findings"]), 2)

    def test_version(self):
        self.assertEqual(plainask.__version__, "0.1.0")


if __name__ == "__main__":
    unittest.main()
