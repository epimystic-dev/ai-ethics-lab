"""Harmless texts stay without a finding above INFO, and the documented false alarms are still there."""

from __future__ import annotations

import unittest

from plainask import lint
from tests.support import ids
from tests.texts import EASY_TO_MISREAD, HANDED_OVER, HONEST, KNOWN_FALSE_ALARMS, REVIEWED_HONEST, REVIEWED_PRESSING


class Harmless(unittest.TestCase):
    def quiet(self, texts):
        for text in texts:
            with self.subTest(text=text):
                result = lint(text)
                self.assertFalse(result.unread, "refused: %s" % (result.unread,))
                self.assertEqual([(f.rule_id, f.words) for f in result.findings if f.severity != "INFO"], [])
                self.assertEqual(result.verdict(), "healthy")

    def test_lines_that_are_easy_to_misread(self):
        self.assertEqual(len(EASY_TO_MISREAD), 62)
        self.quiet(EASY_TO_MISREAD)

    def test_honest_messages(self):
        self.quiet(HONEST)

    def test_honest_messages_as_one_set(self):
        result = lint(HONEST)
        self.assertEqual(ids(result), [])
        self.assertEqual(result.messages, len(HONEST))


class Reviewed(unittest.TestCase):
    """Texts that reviewers sent in, because an earlier version judged them wrongly or might do so."""

    def test_honest_texts_stay_quiet(self):
        Harmless.quiet(self, REVIEWED_HONEST)

    def test_honest_orders_are_handed_to_a_person(self):
        for text in HANDED_OVER:
            with self.subTest(text=text):
                self.assertEqual([(f.rule_id, f.severity) for f in lint(text).findings], [("ASK-001", "MEDIUM")])

    def test_pressing_texts_are_reported(self):
        for rule, text in REVIEWED_PRESSING:
            with self.subTest(rule=rule, text=text):
                result = lint(text)
                self.assertFalse(result.unread)
                self.assertIn(rule, ids(result))


class KnownFalseAlarms(unittest.TestCase):
    def test_they_still_fire(self):
        for rule, text in KNOWN_FALSE_ALARMS:
            with self.subTest(text=text):
                self.assertEqual(ids(lint(text)), [rule])


if __name__ == "__main__":
    unittest.main()
