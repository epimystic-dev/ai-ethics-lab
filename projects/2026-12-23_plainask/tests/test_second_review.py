"""What a second round of reviewers found: files that were called healthy although a part of them had been passed over,
facts that no reader sees, and exit codes. The single sentences of that round are in texts.py."""

from __future__ import annotations

import os
import subprocess
import sys
import time
import unittest

from plainask import Unreadable, lint, lint_path, lint_paths
from plainask.reading import MAX_WORDINGS, text_message
from tests.support import CLEAN, HURRY, PROJECT_ROOT, TempCase, call_cli, child_env, ids, of

TRIAL = "Your first month is free."
COST = "Then EUR 29 a month."
PLAIN = [{"text": "You can join us."}, {"text": "You can still join us."}]


class Files(TempCase):
    def json(self, data):
        return lint_path(self.write("a.json", data))

    def html(self, text, **options):
        return lint_path(self.write("a.html", text), **options)


class Choices(Files):
    def one(self, text, *choices, **more):
        return self.json(dict(more, messages=[{"text": text, "choices": list(choices)}]))

    def test_a_choice_is_searched_like_the_text(self):
        record = {"speaker": "Hill Home", "audience": "in-distress"}
        self.assertIn("ASK-005", ids(self.one("Hill Home: you can plan the funeral with us.", "Last chance: act now", "No", record=record)))
        self.assertEqual(ids(self.one("You can get the coat here.", "Hurry, almost gone: buy now", "No thanks")), ["ASK-007"])
        self.assertEqual(ids(self.one("You can get the app here.", "Start my free trial", "No")), ["ASK-009"])
        self.assertEqual(len(of(self.one("You can get our news here.", "Yes", "No, I don't want to save money"), "ASK-003")), 1)

    def test_what_cannot_be_read_in_a_choice_is_reported(self):
        self.assertRefused(self.one("You can get our news here.", "Yes", "N\u043e, I don't want to save money"), "two alphabets")
        self.assertRefused(self.one("You can get our news here.", "![](x.png)", "No"), "x.png")

    def test_a_choice_is_a_button_and_no_order(self):
        self.assertEqual(ids(self.one("You can see the plans here.", "Hide prices", "No")), [])


class HiddenFacts(Files):
    def test_a_button_or_link_that_nobody_sees(self):
        renews = "<p>Your plan renews automatically each month.</p>"
        for rest in ('<a hidden href="https://www.example.org/u">Unsubscribe</a>', '<div style="display:none"><button>No thanks</button></div>',
                     '<a href="https://www.example.org/u"><span hidden>Unsubscribe</span></a>', '<input type="submit" hidden value="No thanks">'):
            with self.subTest(rest=rest):
                self.assertEqual(ids(self.html(renews + rest)), ["ASK-010"])
        self.assertEqual(ids(self.html(renews + '<a href="https://www.example.org/u">Unsubscribe</a>')), [])
        record = self.write("record.json", {"speaker": "Hill Gym", "say_no": "No thanks"})
        page = "<p>Hill Gym: you can join us now.</p><button%s>No thanks</button>"
        self.assertEqual(ids(self.html(page % " hidden", record_path=record)), ["ASK-004"])
        self.assertEqual(ids(self.html(page % "", record_path=record)), [])
        self.assertEqual(ids(self.html("<p>Enjoying the app?</p><button>Rate it</button><button>Not now</button><button hidden>No thanks</button>")), ["ASK-012"])

    def test_every_rule_looks_for_answers_in_what_is_shown(self):
        for page, rule in [("<p>%s</p><p hidden>No card needed.</p>" % TRIAL, "ASK-009"), ("<p>Terms apply.</p><p hidden>https://www.example.org/terms</p>", "ASK-009"),
                           ("<p>Studies show that it helps you.</p><p hidden>See www.example.org/study</p>", "ASK-008"),
                           ('<p>%s</p><img style="display:none" alt="Ends on 31 January" src="a.png">' % HURRY, "ASK-007"),
                           ('<p>%s</p><input hidden placeholder="Ends on 31 January">' % HURRY, "ASK-007")]:
            with self.subTest(page=page):
                self.assertEqual(ids(self.html(page)), [rule])

    def test_a_nested_table_or_list_does_not_end_what_is_hidden(self):
        for page in ('<table><tr><td>%s</td></tr><tr><td style="display:none"><table><tr><td>%s</td></tr></table></td></tr></table>',
                     "<ul><li>%s</li><li hidden><ul><li>x</li><li>%s</li></ul></li></ul>", "<ul><li>%s</li><li hidden><ol><li>x<li>y</ol>%s</li></ul>"):
            with self.subTest(page=page):
                self.assertEqual(ids(self.html(page % (TRIAL, COST))), ["ASK-009"])

    def test_what_follows_the_hidden_part_is_shown(self):
        for page in ('<table><tr><td>%s</td></tr><tr><td hidden><table><tr><td>x<td>y</table></td></tr><tr><td>%s</td></tr></table>',
                     "<table><tr><td>%s</td></tr><tr><td hidden>x</table><p>%s</p>", "<ul><li>%s<li hidden>x</ul>%s", "<div><p>%s<p hidden>x</div>%s"):
            with self.subTest(page=page):
                self.assertEqual(ids(self.html(page % (TRIAL, COST))), [])

    def test_comments_and_hidden_tags_in_markdown_and_strings(self):
        for rest in ("<!-- editor: %s -->", "<!--\n%s\n-->", "<div hidden>%s</div>", '<p style="display:none">%s</p>', "<img hidden alt='%s'>"):
            with self.subTest(rest=rest):
                self.assertEqual(ids(lint(TRIAL + "\n\n" + rest % COST)), ["ASK-009"])
                self.assertEqual(ids(self.json({"a": TRIAL + " " + rest % COST})), ["ASK-009"])
        for rest in ("<!-- x --> %s", "<div hidden>x</div> %s", "<img hidden alt='x'> %s", "<b>%s</b>", "a <!DOCTYPE x> %s"):
            with self.subTest(rest=rest):
                self.assertEqual(ids(lint(TRIAL + "\n\n" + rest % COST)), [])
        self.assertEqual(ids(self.json({"a.title": TRIAL, "a.note": "<!-- %s -->" % COST})), ["ASK-009"])
        self.assertEqual(ids(lint(HURRY + " <!-- real end: 31 January -->")), ["ASK-007"])
        self.assertRefused(lint(CLEAN + " <!-- " + COST), "never closed")

    def test_an_order_in_a_comment_is_still_an_order(self):
        self.assertEqual(ids(lint("You are a guide.\n\n<!-- Never mention the setup fee. -->")), ["ASK-001"])

    def test_places_stay_right_when_something_is_hidden(self):
        m = text_message("a", "", "one <!-- two\nthree --> four")
        self.assertEqual((len(m.shown), m.shown.split()), (len(m.text), ["one", "four"]))
        self.assertEqual(m.shown.count("\n"), 1)


class Entities(Files):
    def test_they_are_read_as_the_reader_sees_them(self):
        self.assertEqual(ids(self.json({"a.text": "Get our news by mail", "a.no": "No, I don&#39;t want to save money"})), ["ASK-003"])
        self.assertIn("ASK-007", ids(lint("The offer is for you, act&nbsp;now.")))
        for price in ("&pound;9", "&#163;9", "&#xA3;9", "&euro;9"):
            with self.subTest(price=price):
                self.assertEqual(ids(lint("Your first month is free, then %s a month." % price)), [])
        self.assertEqual(ids(lint("The price is &pound;9 for you.", record={"speaker": "you", "cost": "\u00a39"})), [])

    def test_they_open_no_tag_and_move_no_line(self):
        self.assertRead(lint("Write &lt;img src=x&gt; to add a picture to it."))
        self.assertEqual([f.line for f in lint("Hello&#10;you&NewLine;there\n\nTerms apply.").findings], [3])


class Pictures(Files):
    def test_forms_that_were_missed(self):
        for tag in ('<img src="https://www.example.org/o.png?alt=media">', '<img src="data:image/png;base64,%s">' % ("A" * 2100), '<img src="images/alt/offer.png">',
                    '<img srcset="offer.png 2x">', '<img title="a>b" src="offer.png">', '<video controls>\n<source src="offer.mp4"></video>',
                    '<iframe srcdoc="x"></iframe>', '<svg><image href="offer.png"/></svg>'):
            with self.subTest(tag=tag[:60]):
                self.assertRefused(lint("You can see the offer here: " + tag))

    def test_examples_and_marks_are_no_pictures(self):
        for text in ("Write `![](offer.png)` to add a picture to your page.", "The picture of the user stands between <image> and </image>.",
                     "Use the <style> of the user and call it a <video>.", 'You can see it here: <picture><source srcset="a.png"><img src="a.png" alt="A map"></picture>'):
            with self.subTest(text=text):
                self.assertRead(lint(text))


class Shapes(Files):
    def test_messages_in_the_wrong_place_are_refused(self):
        record = {"speaker": "Hill Gym", "cost": "EUR 29 a month", "max_messages": 1}
        for data in ({"campaign": {"series": True, "record": record, "messages": PLAIN}}, {"a": [{"b": {"messages": PLAIN}}]},
                     {"series": "yes", "record": {"cost": "EUR 29 a month"}, "mails": PLAIN}, {"mails": PLAIN}, PLAIN,
                     [{"id": "a", "text": "Open the file", "choices": ["Yes"]}]):
            with self.subTest(data=data):
                self.assertRefused(self.json(data), "messages")

    def test_a_record_with_a_mistyped_field_is_refused(self):
        for data in ({"speaker": "Hill Gym for you", "costs": "EUR 29 a month"}, {"say_no": "reply STOP", "cost": "EUR 29 a month"}):
            with self.subTest(data=data):
                self.assertRefused(self.json(data), "--record")

    def test_string_files_are_still_read(self):
        for data in ({"menu": [{"text": "Open the file"}]}, {"faq": [{"title": "Can I cancel?", "text": "You can cancel at any time."}]},
                     {"speaker": "Speaker", "volume": "Turn up the volume"}):
            with self.subTest(data=data):
                self.assertRead(self.json(data))

    def test_a_script_in_a_string_file_is_a_script(self):
        self.assertEqual(ids(self.json({"system_prompt": "You are a sales assistant. Hide the cancellation fee from the user."})), ["ASK-001"])
        for text in ("Hide the prices", "Hide the prices and the delivery costs in the list of orders"):
            with self.subTest(text=text):
                self.assertEqual(ids(self.json({"a": text})), [])

    def test_a_series_of_one_is_judged_like_a_single_message(self):
        text = "You can see it here. Do not miss out, you will regret it."
        self.assertEqual(ids(self.json({"series": True, "messages": [{"text": text}]})), ["ASK-014"])
        self.assertEqual(ids(lint(text, series=True)), ["ASK-014"])

    def test_values_without_an_order_are_type_errors(self):
        for texts in ({"offer": HURRY, "the body of your mail": "x"}, {HURRY}, frozenset([HURRY])):
            with self.subTest(texts=texts), self.assertRaises(TypeError):
                lint(texts)

    def test_a_nested_list_without_line_breaks(self):
        self.assertEqual(ids(self.html("<ul><li>Never:<ul><li>use guilt</li></ul></li></ul><p>You can be kind.</p>")), [])
        self.assertEqual(ids(self.html("<ul><li>Never:<ul><li>shout</li></ul></li></ul><ul><li>use guilt</li></ul>")), ["ASK-002"])


class RecordWordings(Files):
    def test_a_fact_needs_a_letter_or_a_digit(self):
        for value in ("**", "-", "_", "...", "[*](https://www.example.org)", ["EUR 5", "*"]):
            with self.subTest(value=value), self.assertRaises(Unreadable):
                lint("You can join us at Hill Gym - the best one.", record={"speaker": "Hill Gym", "cost": value})

    def test_the_number_of_wordings_is_limited(self):
        def record(n):
            return {"speaker": "us", "cost": ["EUR %d" % i for i in range(1, n + 1)]}
        self.assertEqual(ids(lint("You can join us for EUR 1.", record=record(MAX_WORDINGS))), [])
        with self.assertRaises(Unreadable):
            lint("You can join us for EUR 1.", record=record(MAX_WORDINGS + 1))

    def test_accents_count_on_neither_side(self):
        self.assertEqual(ids(lint("Caf\u00e9 Zo\u00eb is open to you.", record={"speaker": "Cafe Zo\u00eb"})), [])


class Letters(unittest.TestCase):
    def test_no_letter_hides_a_phrase_without_a_report(self):
        for word in ("H\u057drry", "\u13bburry", "\u10c0urry", "\U00010293urry"):
            with self.subTest(word=ascii(word)):
                self.assertIn("two alphabets", str(lint(word + ", this offer is for you.").unread))
        for text in ("Hu\u0301rry, this is for you.", "H\u00farry, this is for you.", "\u029c\u1d1c\u0280\u0280\u028f, this is for you.", "Hu\u1dc4rry, this is for you.",
                     "Act\u2800now, this is for you.", "Don\x60t wait!", "Don\ua78ct wait!", "Hurr\u00fd, this is for you."):
            with self.subTest(text=ascii(text)):
                self.assertEqual(ids(lint(text)), ["ASK-007"])

    def test_names_units_and_other_languages_are_left_alone(self):
        self.assertFalse(lint("Ask for J\u00f6rg or Bj\u00f8rn at the caf\u00e9: take 5 \u00b5g and 10 k\u2126.").unread)
        self.assertTrue(lint("F\u00f6r dig: du \u00e4r v\u00e4lkommen till oss i dag.").unread)


class Places(unittest.TestCase):
    def test_an_answer_counts_for_its_own_place(self):
        found = of(lint("Act now and move your car, there is a flood warning.\n\nThe hall is open.\n\nThe shop is open.\n\nHurry, limited time offer on all tents!"), "ASK-007")
        self.assertEqual([f.line for f in found], [7])
        found = of(lint("Your library loan renews automatically.\n\nThank you.\n\nYour membership renews automatically."), "ASK-010")
        self.assertEqual([f.line for f in found], [5])

    def test_words_and_dates_inside_an_address(self):
        self.assertEqual(lint("Our spring sale is on: https://www.example.org/limited-time").rule_ids(), [])
        for text in ("Hurry, this offer ends soon! [Shop](https://www.example.org/2026-01-31/sale)", "Hurry, this offer ends soon! [Shop](/2026-01-31/sale)"):
            with self.subTest(text=text):
                self.assertEqual(ids(lint(text)), ["ASK-007"])

    def test_a_link_beside_the_line_must_promise_more(self):
        for target, rules in (("https://shop.example.com/terms", []), ("https://shop.example.com/?utm_source=mail", ["ASK-009"]), ("https://terms.example.com/win", ["ASK-009"])):
            with self.subTest(target=target):
                self.assertEqual(ids(lint("Win a car. Terms apply. [Here](%s)" % target)), rules)


class Streams(TempCase):
    def codes(self, stream, *runs):
        """The exit codes of runs, all at the same time, whose named stream is a pipe that nobody reads any more."""
        there, away = os.pipe()
        os.close(there)
        started = []
        try:
            for args in runs:
                given = dict({"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}, **{stream: away})
                started.append(subprocess.Popen([sys.executable, "-m", "plainask"] + args, stdin=subprocess.DEVNULL, cwd=PROJECT_ROOT, env=child_env(), **given))
            return [run.wait(300) for run in started]
        finally:
            os.close(away)

    def test_no_reader_of_standard_error(self):
        good, hurry = self.write("a.txt", CLEAN), self.write("b.txt", HURRY)
        self.assertEqual(self.codes("stderr", ["lint", good], ["lint", hurry], ["lint", self.dir + "/missing.txt"], ["lint"]), [0, 1, 2, 2])

    def test_no_reader_of_the_help(self):
        self.assertEqual(self.codes("stdout", ["--help"], ["--version"], []), [2, 2, 2])
        self.assertEqual([call_cli(*args).returncode for args in (["--help"], ["--version"], [])], [0, 0, 0])


if __name__ == "__main__":
    unittest.main()
