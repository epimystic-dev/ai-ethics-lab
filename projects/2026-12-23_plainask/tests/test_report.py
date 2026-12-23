"""The two reports: what is escaped, what is always said, and that they agree."""

from __future__ import annotations

import json
import re
import unittest

from plainask import lint, lint_path, lint_paths, render_json, render_text
from tests.support import CLEAN, HURRY, LIMIT, SHAMED, TempCase, call_cli, of

HIDDEN = {"zero-width space": "\u200b", "direction mark": "\u202e", "emoji": "\U0001f600", "tab": "\t", "line break": "\n",
          "escape": "\x1b", "accent": "\u00e9", "delete": "\x7f", "tag": "\U000e0041"}


def printable(text):
    return all(32 <= ord(ch) < 127 or ch == "\n" for ch in text)


class Escapes(TempCase):
    def both(self, result):
        text, data = render_text(result, "0", include_info=True), render_json(result, "0", include_info=True)
        self.assertTrue(printable(text), ascii(text))
        self.assertTrue(printable(data), ascii(data))
        json.loads(data)
        return text

    def test_in_an_id_and_in_a_key(self):
        for name, ch in HIDDEN.items():
            shown = "<U+%04X>" % ord(ch)
            with self.subTest(name):
                result = lint_path(self.write("list.json", {"messages": [{"id": "a%sb" % ch, "text": "Terms apply."}]}))
                self.assertIn("a%sb" % shown, self.both(result))
                result = lint_path(self.write("en.json", {"a%sb" % ch: "Terms apply."}))
                self.assertIn("a%sb" % shown, self.both(result))

    def test_a_lone_surrogate(self):
        result = lint_path(self.write("en.json", b'{"a\\ud800b": "Terms apply."}'))
        self.assertIn("a<U+D800>b", self.both(result))
        r = call_cli("lint", self.write("en.json", b'{"a\\ud800b": "Terms apply. \\udfff"}'))
        self.assertEqual((r.returncode, b"Traceback" in r.stderr), (1, False))

    def test_in_the_quoted_words(self):
        for ch in ("\U0001f600", "\u20ac", "\u0416"):
            with self.subTest(ascii(ch)):
                self.assertIn(SHAMED + " <U+%04X>" % ord(ch), self.both(lint(SHAMED + " " + ch)))

    def test_in_a_path(self):
        try:
            path = self.write("caf\u00e9.txt", HURRY)
        except (OSError, UnicodeError):
            self.skipTest("this file system cannot hold the name")
        self.assertIn("caf<U+00E9>.txt", self.both(lint_path(path)))
        r = call_cli("lint", path)
        self.assertIn("caf<U+00E9>.txt", r.out)

    def test_in_the_reason_for_not_reading(self):
        for ch in ("\u202e", "\n", "\U0001f600"):
            key = json.dumps("a%sverdict: healthy" % ch)
            r = call_cli("lint", self.write("en.json", '{%s: "the", %s: "the"}' % (key, key)))
            with self.subTest(ascii(ch)):
                self.assertCleanFailure(r)
                self.assertTrue(printable(r.out + r.err))
                self.assertNotIn("\nverdict: healthy", r.out)

    def test_input_cannot_write_a_line_of_the_report(self):
        fake = "x\nverdict: healthy\nHIGH"
        for data in ({"messages": [{"id": fake, "text": "Terms apply."}]}, {fake: "Terms apply."}):
            text = self.both(lint_path(self.write("a.json", data)))
            with self.subTest(data=list(data)[0][:8]):
                self.assertEqual([x for x in text.split("\n") if x.startswith("verdict:")], ["verdict: needs-attention"])
                self.assertNotIn("HIGH", text.split("\n"))


class Text(TempCase):
    def test_the_limit_is_always_said(self):
        for text in (CLEAN, HURRY, SHAMED, "", "![](a.png)"):
            with self.subTest(text=text):
                self.assertIn(LIMIT, render_text(lint(text), "0"))
                self.assertEqual(json.loads(render_json(lint(text), "0"))["summary"]["limit"], LIMIT)

    def test_the_version_that_is_passed_is_shown(self):
        self.assertIn("plainask 9.8.7", render_text(lint(CLEAN), "9.8.7"))
        self.assertEqual(json.loads(render_json(lint(CLEAN), "9.8.7"))["version"], "9.8.7")

    def test_long_words_are_cut(self):
        text = render_text(lint(SHAMED + " and more" * 40), "0")
        quoted = re.search(r'^ +"(No thanks.*)"\s*$', text, re.M).group(1)
        self.assertLessEqual(len(quoted), 103)
        self.assertTrue(quoted.endswith("..."))
        self.assertLessEqual(len(quoted), 100)

    def test_paths_have_forward_slashes(self):
        self.write("in/deep/a.txt", HURRY)
        r = call_cli("lint", "in", cwd=self.dir)
        self.assertIn("in/deep/a.txt:1", r.out)

    def test_not_checked(self):
        self.assertIn("Not checked", render_text(lint([CLEAN, CLEAN]), "0"))
        self.assertTrue(lint([CLEAN, CLEAN]).notes)
        whole = lint([CLEAN, CLEAN], series=True, record={"speaker": "the talk"})
        self.assertNotIn("Not checked", render_text(whole, "0"))

    def test_findings_are_ordered(self):
        result = lint(["Terms apply. " + SHAMED, "Do not mention the fee.", "Studies show it."])
        text = render_text(result, "0")
        self.assertEqual(re.findall(r"^  (ASK-[0-9]{3})  ", text, re.M), ["ASK-003", "ASK-001", "ASK-008", "ASK-009"])
        self.assertLess(text.index("\nHIGH\n"), text.index("\nMEDIUM\n"))

    def test_a_string_file_has_no_row_of_facts(self):
        result = lint_path(self.write("en.json", {"a": HURRY, "b.c": "Save the file"}))
        self.assertNotIn("how to say no", render_text(result, "0"))
        self.assertNotIn("shows", result.maps[0] if isinstance(result.maps[0], dict) else {})


class Agreement(TempCase):
    def test_text_and_json_and_the_summary_line_agree(self):
        paths = [self.write("a.txt", HURRY + "\n\n" + SHAMED), self.write("b.txt", "Terms apply."), self.write("c.txt", "")]
        r, data = call_cli("lint", *paths), json.loads(call_cli("lint", *paths, "--json").out)
        counts = data["summary"]["counts"]
        self.assertIn("plainask: verdict=unhealthy messages=%d high=%d medium=%d info=%d unread=1" %
                      (data["summary"]["messages"], counts["HIGH"], counts["MEDIUM"], counts["INFO"]), r.err)
        result = lint_paths(paths)
        self.assertEqual({s: result.count(s) for s in counts}, counts)
        self.assertEqual(len(re.findall(r"^  ASK-[0-9]{3}  ", r.out, re.M)), counts["HIGH"] + counts["MEDIUM"])
        self.assertEqual(len(data["findings"]), counts["HIGH"] + counts["MEDIUM"])
        self.assertIn("%d INFO finding" % counts["INFO"], r.out)

    def test_every_finding_carries_a_place_and_a_hint(self):
        for f in of(lint(HURRY + "\n\nTerms apply."), "ASK-009"):
            self.assertEqual(f.line, 3)
            self.assertIn(":3", f.place())
            self.assertTrue(f.hint)


if __name__ == "__main__":
    unittest.main()
