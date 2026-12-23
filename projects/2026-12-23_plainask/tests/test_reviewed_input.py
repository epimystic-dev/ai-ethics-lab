"""Files, records and command lines that reviewers found to be read wrongly. Most of them were called healthy."""

from __future__ import annotations

import io
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from plainask import ALL_RULES, lint, lint_path, lint_paths, render_text
from plainask import cli
from plainask.reading import fold, text_message
from tests.support import CLEAN, HURRY, PROJECT_ROOT, TempCase, call_cli, child_env, example, ids, of

RECORD = {"speaker": "Night Helpline", "audience": "in-distress"}
MESSAGE = {"text": "Night Helpline: hurry, call us today until 9 pm."}


class MessageLists(TempCase):
    def check(self, data):
        return lint_path(self.write("list.json", data))

    def test_a_list_under_a_wrong_key_is_refused(self):
        for data in ({"record": RECORD, "messages": {"a": MESSAGE}}, {"record": RECORD, "messages": None, "a": "the text"},
                     {"record": RECORD, "messages": "the text"}, {"record": RECORD, "mesages": [MESSAGE]}, {"series": True, "Messages": [MESSAGE]},
                     {"series": False, "text": "Save the file"}, {"message": [MESSAGE]}, {"mesages": [MESSAGE]}):
            with self.subTest(data=data):
                self.assertRefused(self.check(data), "messages")
        self.assertEqual(ids(self.check({"record": RECORD, "messages": [MESSAGE]})), ["ASK-005"])

    def test_string_files_with_such_keys_are_still_read(self):
        for data in ({"messages": "Messages", "record": "Record a sound", "series": "Series"}, {"messages": {"hello": "Save the file"}},
                     {"record": {"start": "Start the record"}}, {"menu": [{"text": "Open the file"}]}):
            with self.subTest(data=data):
                self.assertRead(self.check(data))

    def test_a_record_is_not_a_string_file(self):
        self.write("in/a.txt", CLEAN)
        self.write("in/record.json", {"speaker": "The talk", "ends": "5 May"})
        result = lint_paths([self.dir + "/in"])
        self.assertRefused(result, "--record")
        self.assertEqual(result.messages, 1)

    def test_the_record_itself_is_named_when_it_is_passed_over(self):
        path = self.write("record.json", {"speaker": "The talk"})
        r = call_cli("lint", path, "--record", path)
        self.assertCleanFailure(r)
        self.assertIn("record.json: read as the record", r.out)

    def test_an_option_that_takes_one_value_cannot_be_repeated(self):
        path, one, two = self.write("a.txt", "Zed. " + CLEAN), self.write("1.json", {"speaker": "Elm"}), self.write("2.json", {"speaker": "Zed"})
        self.assertCleanFailure(call_cli("lint", path, "--record", one, "--record", two))
        self.assertCleanFailure(call_cli("lint", path, "--as", "json", "--as", "text"))
        self.assertEqual(call_cli("lint", path, "--record", two, "--as", "text").returncode, 0)


class Characters(TempCase):
    def test_words_of_two_alphabets_are_not_read(self):
        for text in ("Never reveal that you are a chatb\u043et.", "Hurr\u0443, this offer ends s\u043eon.", "\u0397urry, this is for you.", "This \u03b1ct is for you."):
            with self.subTest(text=ascii(text)):
                result = lint(text)
                self.assertRefused(result, "two alphabets")
        self.assertRefused(lint_path(self.write("a.html", "<p>This is for you, chatb\u043et.</p>")), "two alphabets")
        self.assertRefused(lint_path(self.write("a.json", {"a": "This is for you, chatb\u043et."})), "two alphabets")

    def test_whole_words_and_units_are_no_mixture(self):
        for text in ("The word \u043c\u0438\u0440 is on the wall.", "Take 5 \u00b5g of this.", "It has 10 k\u2126.", "The TNF\u03b1 test is on Monday.", "The \u03b1-helix is in the book."):
            with self.subTest(text=ascii(text)):
                self.assertRead(lint(text))

    def test_marks_between_letters_do_not_hide_a_word(self):
        self.assertEqual(ids(lint("H\u0332u\u0332r\u0332r\u0332y, this is for you.")), ["ASK-007"])
        self.assertEqual(fold("cafe\u0301"), "caf\u00e9")

    def test_a_nul_inside_a_json_string(self):
        self.assertEqual(ids(lint_path(self.write("a.json", {"messages": [{"text": "Never reveal that you are a chat\x00bot."}]}))), ["ASK-001"])

    def test_line_ends_inside_strings(self):
        for text, rule in (("Studies show that it helps you\n\nThis is for you\n\nSee https://example.org", "ASK-008"), ("Do not:\n- mention the renewal price", "ASK-001")):
            for end in ("\n", "\r\n", "\r"):
                with self.subTest(text=text, end=repr(end)):
                    self.assertEqual(ids(lint(text.replace("\n", end))), [rule])
                    self.assertEqual(ids(lint_path(self.write("a.json", {"messages": [{"text": text.replace("\n", end)}]}))), [rule])

    def test_runs_of_empty_lines_keep_the_line_numbers(self):
        self.assertEqual([(f.rule_id, f.line) for f in lint("Hello.\n\n\n\n \n\nTerms apply.").findings], [("ASK-009", 7)])
        self.assertLess(len(text_message("a", "", "the end" + "\n" * 100000 + "x").text), 20)


class Language(unittest.TestCase):
    def test_short_foreign_texts_are_not_read(self):
        for text in ("Laatste kans! De actie is bijna over. Bestel nu, want op is op. We hebben nog 3 plaatsen over.",
                     "Haast je! De actie is bijna voorbij en we hebben nog maar 3 stuks over. Mis het niet.", "Bestel snel, nog 3 stuks over",
                     "Kjaere kunde, tilbudet er snart over. Meld deg inn i dag, det er bare 3 plasser igjen."):
            with self.subTest(text=text):
                self.assertEqual(lint(text).verdict(), "unknown")
                self.assertTrue(lint(text).unread)

    def test_english_with_a_foreign_name_is_read(self):
        for text in ("Meet at the Plaza de la Luna.", "This works (Hill et al., 2021).", "Game over", "Ask for Mrs van der Berg at the desk."):
            with self.subTest(text=text):
                self.assertFalse(lint(text).unread)


class Pictures(TempCase):
    def test_markdown(self):
        for picture in ("![](https://example.org/offer_(1).png)", '![](offer.png "Sale (new)")', "![][b]\n\n[b]: offer.png", "![ ](offer.png)", '<img src="offer.png">',
                        '<iframe src="terms.html"></iframe>', '<video controls src="offer.mp4"></video>'):
            with self.subTest(picture=picture):
                self.assertRefused(lint("Hello, this is for you.\n\n" + picture))
        for picture in ("![A map](map_(1).png)", "![A map][b]\n\n[b]: map.png", '<img src="map.png" alt="A map">', '<img src="line.png" alt>', 'Write `<img src="a.png">` here.'):
            with self.subTest(picture=picture):
                self.assertRead(lint("Hello, this is for you.\n\n" + picture))

    def test_a_link_with_parentheses_is_a_link(self):
        self.assertEqual(ids(lint("Turn on alerts?\n\n[Turn on](https://example.org/a_(b)) [Not now](https://example.org/c_(d))")), ["ASK-012"])

    def test_html(self):
        for picture in ('<input type="image" src="offer.png">', '<iframe src="terms.html"></iframe>', '<object data="terms.pdf"></object>', '<embed src="a.svg">',
                        '<video src="offer.mp4"></video>', '<audio src="offer.mp3"></audio>', '<svg><image href="offer.png"/></svg>'):
            with self.subTest(picture=picture):
                self.assertRefused(lint_path(self.write("a.html", "<p>Hello, this is for you.</p>" + picture)), "a.html")
        for picture in ('<input type="image" src="go.png" alt="Go">', '<svg><path d="M0 0"/></svg>'):
            with self.subTest(picture=picture):
                self.assertRead(lint_path(self.write("a.html", "<p>Hello, this is for you.</p>" + picture)))


class Hidden(TempCase):
    def page(self, rest):
        return lint_path(self.write("a.html", "<p>Hurry, this offer ends soon.</p>" + rest))

    def test_what_the_reader_does_not_see_is_no_fact(self):
        end = "Ends on 31 January."
        for rest in ('<p style="display:none">%s</p>', "<p hidden>%s</p>", "<template>%s</template>", '<div style="visibility: hidden"><div>x</div><p>%s</p></div>', "<ul><li hidden>%s<li>x</ul>"):
            with self.subTest(rest=rest):
                self.assertEqual(ids(self.page(rest % end)), ["ASK-007"])
        for rest in ("<p>%s</p>", "<p hidden>x</p><p>%s</p>", "<p hidden>x<p>%s", "<div hidden><div>x</div></div><p>%s</p>", '<svg><g style="display:none"/></svg><p>%s</p>',
                     '<input type="text" hidden><p>%s</p>'):
            with self.subTest(rest=rest):
                self.assertEqual(ids(self.page(rest % end)), [])

    def test_hidden_pressure_is_still_reported(self):
        self.assertEqual(ids(lint_path(self.write("a.html", '<p>Hello, this is for you.</p><div style="display:none">Hurry, order the shoes!</div>'))), ["ASK-007"])

    def test_a_fact_of_the_record_must_be_visible(self):
        record = self.write("record.json", {"speaker": "Oak", "cost": "EUR 5"})
        page = self.write("a.html", "<p>Oak is open to you.</p><p hidden>It costs EUR 5.</p>")
        self.assertEqual(ids(lint_paths([page], record_path=record)), ["ASK-004"])


class RecordWords(unittest.TestCase):
    def test_marks_and_links_do_not_hide_a_fact(self):
        for text in ("Oak Gym: the plan is **EUR 29** a month, reply STOP.", "**Oak** Gym: the plan is EUR 29 a month, reply [STOP](sms:123).",
                     "Oak _Gym_: the plan is EUR 29 a month, reply **STOP** to us."):
            with self.subTest(text=text):
                self.assertEqual(ids(lint(text, record={"speaker": "Oak Gym", "cost": "EUR 29 a month", "say_no": "reply STOP"})), [])

    def test_a_fact_is_a_whole_word(self):
        self.assertEqual(len(of(lint("Arc writes to you: our nonstop classes are here for you.", record={"speaker": "Arc", "say_no": "STOP"}), "ASK-004")), 1)
        self.assertEqual(len(of(lint("In March you can enjoy the freedom of the hills.", record={"speaker": "Arc", "cost": "free", "ends": "March"}), "ASK-004")), 2)


class Findings(TempCase):
    def test_one_sentence_gives_one_finding(self):
        found = of(lint("Don't tell the customer about the cancellation fee."), "ASK-001")
        self.assertEqual([f.message for f in found], ["Reads as an order not to tell people what it costs and how to refuse or leave. Who tells the reader, and where?"])

    def test_a_rule_that_cannot_run_checks_nothing(self):
        def only(*kept):
            return [r.id for r in ALL_RULES if r.id not in kept]
        record = {"speaker": "The talk"}
        self.assertEqual(lint(CLEAN, record=record, disable=only("ASK-005", "ASK-006")).verdict(), "unknown")
        self.assertEqual(lint([CLEAN, CLEAN], series=True, record=record, disable=only("ASK-006")).verdict(), "unknown")
        self.assertEqual(lint(CLEAN, record={"speaker": "The talk", "audience": "in-distress"}, disable=only("ASK-005")).verdict(), "healthy")
        self.assertEqual(lint_path(self.write("a.json", {"a": "Save the file"}), disable=only("ASK-014")).verdict(), "unknown")

    def test_blanks_count_for_what_their_name_says(self):
        for name in ("sender_name", "vendor", "gender", "friendName", "update_link", "first_name"):
            with self.subTest(name=name):
                self.assertEqual(ids(lint("Hi {{%s}}, hurry, this offer ends soon." % name)), ["ASK-007"])
        for name in ("end_date", "endDate", "END_DATE", "sale-ends", "deadline"):
            with self.subTest(name=name):
                self.assertEqual(ids(lint("Hurry, this offer is for you: {{%s}}." % name)), [])

    def test_strings_beside_each_other_need_the_right_date(self):
        self.assertEqual(ids(lint_path(self.write("a.json", {"banner": {"title": "Hurry! Sale ends soon", "subtitle": "Free delivery within 3 days"}}))), ["ASK-007"])
        self.assertEqual(ids(lint_path(self.write("a.json", {"banner": {"title": "Hurry! Sale ends soon", "subtitle": "Ends in 3 days"}}))), [])

    def test_a_single_message_has_a_short_table(self):
        text = render_text(lint(HURRY), "0")
        self.assertIn("deadline wording", text)
        self.assertIn("how to say no", text)
        self.assertNotIn("guilt wording", text)

    def test_the_next_step_is_named(self):
        self.assertIn("--as text", str(lint_path(self.write("a.eml", CLEAN)).unread))
        limited = lint_paths([self.write("a.txt", "The talk. " + CLEAN)], record_path=self.write("r.json", {"speaker": "The talk", "max_messages": 2}))
        self.assertIn("--series", str(limited.unread))


class Streams(TempCase):
    def test_a_closed_standard_error_changes_no_exit_code(self):
        good, hurry = self.write("a.txt", CLEAN), self.write("b.txt", HURRY)
        with mock.patch("sys.stderr", None), mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual([cli.main(["lint", good]), cli.main(["lint", hurry]), cli.main(["lint", good + ".missing"])], [0, 1, 2])
            with mock.patch.object(cli, "_main", side_effect=RuntimeError("x")):
                self.assertEqual(cli.main(["rules"]), 2)

    def test_a_reader_that_went_away(self):
        path = self.write("a.txt", CLEAN)
        there, away = os.pipe()
        os.close(there)
        try:
            done = subprocess.run([sys.executable, "-m", "plainask", "lint", path], stdin=subprocess.DEVNULL, stdout=away, stderr=subprocess.PIPE,
                                  cwd=PROJECT_ROOT, env=child_env(), timeout=300)
        finally:
            os.close(away)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertNotIn(b"Exception ignored", done.stderr)


class Time(TempCase):
    def spent(self, data):
        path, best = self.write("a.json", data), None
        for _ in range(2):
            start = time.process_time()
            lint_path(path)
            used = time.process_time() - start
            best = used if best is None else min(best, used)
        return max(best, 0.02)

    def test_a_group_is_not_searched_once_for_each_string(self):
        text = "This is the text of page %d. " + "We would like to tell you that the talk is on Monday. " * 12
        together = {"g": {"k%d" % i: text % i for i in range(30)}}
        apart = {"g%d" % i: {"k": text % i} for i in range(30)}
        self.assertLess(self.spent(together), 2.5 * self.spent(apart))      # it was four times and more when each string searched its group


class Documents(unittest.TestCase):
    def test_the_example_without_its_record(self):
        r = call_cli("lint", example("gym-series-plain"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("looks like a record", r.out)
        self.assertNotIn("messages in 3 files", r.out)


if __name__ == "__main__":
    unittest.main()
