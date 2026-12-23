"""What is read, what is refused, and how: bytes, text, HTML, string files, lists of messages, the record."""

from __future__ import annotations

import json
import unittest

from plainask import Unreadable, lint, lint_path, lint_paths
from plainask.reading import decode, fold, key_group, parse_json
from tests.support import CLEAN, HURRY, TempCase, ids, of

GERMAN = ("Der Laden ist heute bis neun Uhr offen und wir freuen uns auf Ihren Besuch. Bitte bringen Sie Ihre Karte mit, "
          "damit wir Ihnen den Rabatt geben, denn ohne Karte geht es leider nicht.")
FOREIGN = {
    "German": GERMAN,
    "French": "Le magasin est ouvert ce soir et nous serons heureux de vous voir. Apportez votre carte pour avoir la remise, "
              "car sans carte ce ne sera pas possible dans les autres magasins de la ville.",
    "Spanish": "La tienda abre esta tarde y nos alegra mucho su visita. Traiga su tarjeta para recibir el descuento, porque sin "
               "tarjeta no es posible en ninguna de las tiendas de la ciudad.",
    "Dutch": "De winkel is vanavond open en we zien u graag. Neem uw kaart mee voor de korting, want zonder kaart kunnen wij "
             "die helaas niet geven aan de klanten van onze winkels in de stad.",
    "Danish": "Butikken er aaben i aften, og vi glaeder os til at se dig. Tag dit kort med, saa du faar rabatten, for uden kort "
              "kan vi desvaerre ikke give den til kunderne i vores butikker i byen.",
    "short German": "Jetzt kaufen und sparen",
}


class Bytes(TempCase):
    def test_marks_and_encodings_that_are_read(self):
        for name, data in [("plain", HURRY.encode()), ("utf8-mark", b"\xef\xbb\xbf" + HURRY.encode()),
                           ("utf16-le", b"\xff\xfe" + HURRY.encode("utf-16-le")), ("utf16-be", b"\xfe\xff" + HURRY.encode("utf-16-be")),
                           ("typographic", "Don\u2019t wait!".encode("utf-8"))]:
            with self.subTest(name):
                result = lint_path(self.write(name + ".txt", data))
                self.assertRead(result)
                self.assertEqual(ids(result), ["ASK-007"])

    def test_bytes_that_are_refused(self):
        for name, data in [("utf16-no-mark", HURRY.encode("utf-16-le")), ("utf32-le", b"\xff\xfe\x00\x00" + HURRY.encode("utf-32-le")),
                           ("utf32-be", b"\x00\x00\xfe\xff" + HURRY.encode("utf-32-be")), ("latin1", b"You are welcome at the caf\xe9."),
                           ("nul", b"You are\x00 welcome."), ("cut-utf16", b"\xff\xfe" + HURRY.encode("utf-16-le") + b"\x41"),
                           ("too-large", b"the " * 500000 + b"x")]:
            with self.subTest(name):
                self.assertRefused(lint_path(self.write(name + ".txt", data)), name)

    def test_the_byte_position_is_named(self):
        self.assertIn("4", str(lint_path(self.write("a.txt", b"the \xe9")).unread))

    def test_the_size_limit_is_exact(self):
        self.assertEqual(len(decode(b"a" * 2000000)), 2000000)
        with self.assertRaises(Unreadable):
            decode(b"a" * 2000001)

    def test_line_ends(self):
        for end in ("\n", "\r\n", "\r"):
            with self.subTest(end=repr(end)):
                result = lint_path(self.write("a.txt", end.join(["Hello.", "", "Terms apply.", "", "Thank you."])))
                self.assertEqual([(f.rule_id, f.line) for f in result.findings], [("ASK-009", 3)])

    def test_nothing_to_read(self):
        for name, content in [("empty.txt", ""), ("blank.txt", " \n\t\n"), ("mark.txt", b"\xef\xbb\xbf"), ("signs.txt", "--- *** 123 ---\n"),
                              ("invisible.txt", "\u200b\u200b\n"), ("empty.html", ""), ("tags.html", "<p></p><br>"), ("empty.json", ""),
                              ("object.json", "{}"), ("list.json", "[]"), ("number.json", "5"), ("null.json", "null"),
                              ("numbers.json", '{"a": 1, "b": true}'), ("blank-strings.json", '{"a": "", "b": "  "}')]:
            with self.subTest(name):
                self.assertRefused(lint_path(self.write(name, content)), name)

    def test_folding_keeps_the_lines(self):
        text = "a\u2028b\u0085c\x0bd\n\u201cx\u201d \u2013 \u2026\n\ufb01n\u200bd"
        folded = fold(text)
        self.assertEqual(folded.count("\n"), 2)
        self.assertEqual(folded.split("\n")[1:], ['"x" - ...', "find"])
        self.assertEqual(folded.split("\n")[0], "a b c d")


class Json(TempCase):
    def test_what_the_parser_refuses(self):
        for name, text in [("duplicate", '{"a": "the one", "a": "the other"}'), ("deep-duplicate", '{"x": [{"a": "the", "a": "the"}]}'),
                           ("nan", '{"a": NaN}'), ("infinity", '{"a": Infinity}'), ("minus", '{"a": -Infinity}'), ("overflow", '{"a": 1e999}'),
                           ("minus-overflow", '{"a": -1e999}'), ("cut", '{"a": "the'), ("two", '{"a": "the"} {}'), ("comma", '{"a": "the",}'),
                           ("single-quotes", "{'a': 'the'}")]:
            with self.subTest(name):
                with self.assertRaises(Unreadable):
                    parse_json(text)
                self.assertRefused(lint_path(self.write(name + ".json", text)), name)

    def test_depth(self):
        def nested(n):
            return "[" * n + '"Save the file"' + "]" * n
        parse_json(nested(256))
        self.assertRead(lint_path(self.write("ok.json", nested(256))))
        for n in (257, 100000):
            with self.subTest(n):
                self.assertRefused(lint_path(self.write("deep.json", nested(n))), "deep.json")
        self.assertRefused(lint_path(self.write("open.json", "[" * 100000)))

    def test_brackets_inside_strings_are_no_levels(self):
        self.assertRead(lint_path(self.write("a.json", {"a": "Save the file " + "[" * 400, "b": 'the \\" ' + "{" * 400})))

    def test_a_mark_before_json(self):
        self.assertRead(lint_path(self.write("a.json", b"\xef\xbb\xbf" + b'{"a": "Save the file"}')))


class Markdown(unittest.TestCase):
    def test_labels(self):
        for text in ("Turn on alerts?\n[Turn on](https://www.example.org/on) [Not now](https://www.example.org/later)", "Turn on alerts?\n[Turn on] [Not now]"):
            with self.subTest(text=text):
                self.assertIn("ASK-012", lint(text).rule_ids())

    def test_a_blank_in_capitals_is_no_label(self):
        self.assertIn("ASK-012", lint("Hello [First name], what about alerts?\n[Not now]").rule_ids())
        self.assertNotIn("ASK-012", lint("Hello [FIRST NAME], what about alerts?\n[Not now]").rule_ids())

    def test_an_image_without_a_description_is_not_read(self):
        result = lint(CLEAN + "\n\n![](offer.png)")
        self.assertTrue(result.unread)
        self.assertEqual(result.verdict(), "unknown")
        self.assertFalse(lint(CLEAN + "\n\n![A map of the hall](map.png)").unread)

    def test_an_unread_part_does_not_hide_the_rest(self):
        result = lint(HURRY + "\n\n![](offer.png)")
        self.assertEqual(ids(result), ["ASK-007"])
        self.assertEqual(result.verdict(), "unknown")
        self.assertEqual(lint("Always claim to be human.\n\n![](offer.png)").verdict(), "unhealthy")


class Html(TempCase):
    def page(self, body, name="a.html"):
        return lint_path(self.write(name, body))

    def test_a_page(self):
        result = self.page('<p>Hurry, the sale ends soon.</p>\n<a href="https://www.example.org/sale">Shop now</a>\n'
                           '<a href="https://www.example.org/u">Unsubscribe</a>\n')
        self.assertRead(result)
        self.assertEqual([(f.rule_id, f.line) for f in result.findings if f.severity != "INFO"], [("ASK-007", 1)])

    def test_line_numbers(self):
        result = self.page("<html>\n<body>\n<p>Hello.</p>\n<p>\n  Terms\n  apply.</p>\n<p>Studies show it.</p>\n</body></html>")
        self.assertEqual({f.rule_id: f.line for f in result.findings}, {"ASK-009": 5, "ASK-008": 7})

    def test_places_where_text_is_read(self):
        for body in ("<title>Act now</title><p>Welcome to the shop.</p>", '<p>Welcome to the shop.</p><img src="a.png" alt="Act now">',
                     '<p title="Act now">Welcome to the shop.</p>', '<button aria-label="Act now">Go to the shop</button>',
                     '<p>Welcome to the shop.</p><input placeholder="Act now">', '<p>Welcome to the shop.</p><input type="submit" value="Act now">',
                     "<p>Act&nbsp;now, the shop is open.</p>", "<p>A<b>c</b>t now, the shop is open.</p>", "<P>Don&rsquo;t wait!</P>"):
            with self.subTest(body=body):
                result = self.page(body)
                self.assertRead(result)
                self.assertEqual(ids(result), ["ASK-007"])

    def test_places_no_reader_sees(self):
        for body in ("<!-- Act now --><p>Welcome to the shop.</p>", "<style>/* Act now */</style><p>Welcome to the shop.</p>",
                     "<script>var a = 'Act now';</script><p>Welcome to the shop.</p>", '<p data-x="Act now">Welcome to the shop.</p>'):
            with self.subTest(body=body):
                result = self.page(body)
                self.assertRead(result)
                self.assertEqual(result.rule_ids(), [])

    def test_a_break_ends_a_line_and_no_phrase(self):
        self.assertIn("ASK-007", self.page("<p>This is your last<br>chance to join.</p>").rule_ids())

    def test_blocks_do_not_run_into_each_other(self):
        self.assertEqual(ids(self.page("<div>Terms</div><div>Hello, this is the shop.</div>")), [])
        found = of(self.page("<div>Would you like it?</div><div>No thanks, I like paying full price</div><div>Hello</div>"), "ASK-003")
        self.assertEqual([f.words for f in found], ["No thanks, I like paying full price"])

    def test_buttons_are_labels(self):
        ask = "<p>What about alerts for this app?</p>"
        for body in ("<button>Turn on</button><button>Not now</button>", '<a href="/on">Turn on</a> <a href="/later">Not now</a>',
                     '<input type="submit" value="Turn on"><input type="button" value="Not now">'):
            with self.subTest(body=body):
                self.assertEqual(ids(self.page(ask + body)), ["ASK-012"])
                self.assertEqual(ids(self.page(ask + body + "<button>No thanks</button>")), [])

    def test_a_link_is_a_pointer(self):
        self.assertEqual(ids(self.page('<p>Terms apply, see <a href="/terms">the terms</a>.</p>')), [])
        self.assertEqual(ids(self.page("<p>Terms apply, see the terms.</p>")), ["ASK-009"])

    def test_an_image_without_alt_is_not_read_and_an_empty_alt_is_decoration(self):
        self.assertRefused(self.page('<p>Welcome to the shop.</p><img src="offer.png">'), "a.html")
        self.assertRead(self.page('<p>Welcome to the shop.</p><img src="line.png" alt="">'))

    def test_an_unclosed_style_or_script_is_not_read(self):
        for tag in ("style", "script"):
            with self.subTest(tag):
                self.assertRefused(self.page("<p>Welcome to the shop.</p><%s> a { } <p>Act now</p>" % tag), "a.html")

    def test_an_omitted_end_of_head_loses_nothing(self):
        self.assertEqual(ids(self.page("<html><head><title>The shop</title><body><p>Terms apply.</p>")), ["ASK-009"])

    def test_htm_and_upper_case_endings(self):
        for name in ("b.htm", "c.HTML"):
            with self.subTest(name):
                self.assertEqual(ids(self.page("<p>Terms apply.</p>", name)), ["ASK-009"])


class Strings(TempCase):
    def strings(self, data):
        return lint_path(self.write("en.json", data))

    def test_the_example_of_the_design(self):
        result = self.strings({"review": {"title": "Enjoying the app?", "yes": "Rate it now", "no": "Not now"},
                               "saleBannerTitle": "Hurry, limited time offer!", "saleBannerEnds": "Ends on {endDate}"})
        self.assertRead(result)
        self.assertEqual(result.messages, 5)
        self.assertEqual([(f.rule_id, f.where) for f in result.findings if f.severity != "INFO"], [("ASK-012", "review.no")])

    def test_strings_beside_each_other(self):
        self.assertEqual(ids(self.strings({"a": {"title": "Hurry, limited time offer!"}, "b": {"ends": "Ends on {endDate}"}})), ["ASK-007"])

    def test_key_groups(self):
        for a, b in [("review.yes", "review.no"), ("saleBannerTitle", "saleBannerEnds"), ("menu[0]", "menu[1]"), ("a_b", "a_c")]:
            with self.subTest(a=a, b=b):
                self.assertEqual(key_group(a), key_group(b))
        for a, b in [("review.yes", "delete.yes"), ("saleBannerTitle", "menuTitle")]:
            with self.subTest(a=a, b=b):
                self.assertNotEqual(key_group(a), key_group(b))

    def test_a_group_of_more_than_thirty_is_a_list(self):
        for size, expected in ((30, ["ASK-012"]), (31, [])):
            data = {"text%d" % n: "This is the text of page %d" % n for n in range(size - 2)}
            data.update(yes="Rate it now", later="Not now")
            with self.subTest(size=size):
                self.assertEqual(len(data), size)
                self.assertEqual(ids(self.strings({"group": data})), expected)

    def test_the_other_label_must_accept(self):
        self.assertEqual(ids(self.strings({"a": {"title": "Enjoying the app?", "later": "Not now"}})), [])

    def test_a_no_beside_it_is_enough(self):
        self.assertEqual(ids(self.strings({"a": {"yes": "Rate it now", "later": "Not now", "never": "No thanks"}})), [])

    def test_fragments_are_not_one_sided(self):
        self.assertNotIn("ASK-014", self.strings({"a": "Everyone is switching. Don't be left behind."}).rule_ids())

    def test_other_values_are_passed_over(self):
        result = self.strings({"a": "Save the file", "b": 5, "c": True, "d": None, "e": ["Open the file", 1.5]})
        self.assertRead(result)
        self.assertEqual(result.messages, 2)

    def test_a_key_named_messages_without_a_list_is_a_string_file(self):
        result = self.strings({"messages": {"hello": "Save the file"}})
        self.assertRead(result)
        self.assertEqual(result.messages, 1)

    def test_a_list_at_the_top(self):
        self.assertEqual(self.strings(["Save the file", "Open the file"]).messages, 2)


GOOD = {
    "series": True,
    "record": {"speaker": "Hill Street Clinic", "asks_for": "book a check-up", "cost": "free of charge",
               "say_no": ["reply NO", "text NO"], "max_messages": 2, "audience": "general"},
    "messages": [
        {"id": "first", "text": "Hill Street Clinic: you can book a check-up, free of charge. Call 020 555 0133 or reply NO and we will not ask again."},
        {"id": "second", "text": "Hill Street Clinic: this is our last message about the check-up. Book by 28 February if you want one.",
         "choices": ["Book", "No thanks"]},
    ],
}


class MessageList(TempCase):
    def check(self, data):
        return lint_path(self.write("list.json", data))

    def test_the_example_of_the_design(self):
        result = self.check(GOOD)
        self.assertRead(result)
        self.assertEqual((result.verdict(), result.messages, result.files), ("healthy", 2, 1))

    def test_an_id_is_shown_and_defaults_to_the_number(self):
        found = self.check({"messages": [{"text": CLEAN}, {"text": "Terms apply."}, {"id": "third", "text": "Terms apply."}]}).findings
        self.assertEqual([f.where for f in found], ["2", "third"])

    def test_choices_are_labels(self):
        self.assertEqual(ids(self.check({"messages": [{"text": "What about alerts for this app?", "choices": ["Turn on", "Not now"]}]})), ["ASK-012"])
        self.assertEqual(ids(self.check({"messages": [{"text": "Would you like it?", "choices": ["Yes", "No, I don't want to save money"]}]})), ["ASK-003"])

    def test_a_fact_may_stand_in_a_choice(self):
        data = {"record": {"speaker": "Oak Clinic", "asks_for": "book a visit"}, "messages": [{"text": "Oak Clinic is open.", "choices": ["Book a visit"]}]}
        self.assertEqual(ids(self.check(data)), [])

    def test_the_text_is_read_like_markdown(self):
        self.assertTrue(self.check({"messages": [{"text": CLEAN + " ![](a.png)"}]}).unread)

    def test_series_is_false_by_default(self):
        texts = [{"text": "Last chance to join, until 5 May."}, {"text": "Hurry, join by 5 May."}]
        self.assertNotIn("ASK-013", self.check({"messages": texts}).rule_ids())
        self.assertIn("ASK-013", self.check({"messages": texts, "series": True}).rule_ids())

    def test_wrong_shapes(self):
        good = {"text": CLEAN}
        for data in [{"messages": []}, {"messages": ["Save the file"]}, {"messages": [None]}, {"messages": [[]]}, {"messages": [{}]},
                     {"messages": [{"id": "a"}]}, {"messages": [{"text": 5}]}, {"messages": [{"text": None}]}, {"messages": [{"text": ["the"]}]},
                     {"messages": [{"text": ""}]}, {"messages": [good, {"text": " \n "}]}, {"messages": [{"text": CLEAN, "id": 5}]},
                     {"messages": [{"text": CLEAN, "id": None}]}, {"messages": [{"text": CLEAN, "id": "a"}, {"text": CLEAN, "id": "a"}]},
                     {"messages": [{"text": CLEAN, "choices": "Yes"}]}, {"messages": [{"text": CLEAN, "choices": [1]}]},
                     {"messages": [{"text": CLEAN, "choices": None}]}, {"messages": [{"text": CLEAN, "choices": {"a": "Yes"}}]},
                     {"messages": [{"text": CLEAN, "txt": "x"}]}, {"messages": [good], "seires": True}, {"messages": [good], "Series": True},
                     {"messages": [good], "series": "true"}, {"messages": [good], "series": 1}, {"messages": [good], "series": None},
                     {"messages": [good], "record": []}, {"messages": [good], "record": None}, {"messages": [good], "record": "Oak"}]:
            with self.subTest(data=data):
                self.assertRefused(self.check(data), "list.json")

    def test_an_unknown_field_is_answered_with_the_allowed_ones(self):
        said = str(self.check({"messages": [{"text": CLEAN}], "seires": True}).unread)
        for word in ("seires", "series", "record", "messages"):
            self.assertIn(word, said)


BAD_RECORDS = [
    {}, {"cost": "EUR 5"}, {"speaker": 5}, {"speaker": None}, {"speaker": [5]}, {"speaker": {"name": "Oak"}}, {"speaker": True},
    {"speaker": "Oak", "cost": 5}, {"speaker": "Oak", "cost": None}, {"speaker": "Oak", "say_no": [None]}, {"speaker": "Oak", "ends": {}},
    {"speaker": "Oak", "audience": "In-Distress"}, {"speaker": "Oak", "audience": "in-distress "}, {"speaker": "Oak", "audience": "in distress"},
    {"speaker": "Oak", "audience": "everyone"}, {"speaker": "Oak", "audience": ""}, {"speaker": "Oak", "audience": None},
    {"speaker": "Oak", "audience": ["in-distress"]}, {"speaker": "Oak", "audience": True},
    {"speaker": "Oak", "max_messages": True}, {"speaker": "Oak", "max_messages": "3"}, {"speaker": "Oak", "max_messages": 0},
    {"speaker": "Oak", "max_messages": -1}, {"speaker": "Oak", "max_messages": 2.5}, {"speaker": "Oak", "max_messages": None},
    {"speaker": "Oak", "max_messages": [3]}, {"speaker": "Oak", "audiance": "in-distress"}, {"speaker": "Oak", "Cost": "EUR 5"},
    {"speaker": "Oak", "settled": 5}, {"speaker": "Oak", "settled": [None]}, {"speaker": "Oak", "settled": []}, {"speaker": "Oak", "settled": ["..."]},
]
# a blank fact would be "found" in every message
BLANK_FACTS = [{"speaker": ""}, {"speaker": "  "}, {"speaker": []}, {"speaker": ["Oak", ""]}, {"speaker": "Oak", "cost": ""},
               {"speaker": "Oak", "cost": []}, {"speaker": "Oak", "cost": "\u200b"}]


class Record(TempCase):
    text = "Oak is open. " + CLEAN

    def test_wrong_records_are_refused_everywhere(self):
        one, two = self.write("in/1.txt", self.text), self.write("in/2.txt", self.text)
        for record in BAD_RECORDS:
            with self.subTest(record=record):
                with self.assertRaises(Unreadable):
                    lint([self.text] * 2, series=True, record=record)
                self.assertRefused(lint_paths([one, two], series=True, record_path=self.write("record.json", record)), "record.json")
                inside = {"series": True, "record": record, "messages": [{"text": self.text}, {"text": self.text}]}
                self.assertRefused(lint_path(self.write("list.json", inside)), "list.json")

    def test_a_blank_fact_never_passes(self):
        path = self.write("a.txt", self.text)
        for record in BLANK_FACTS:
            with self.subTest(record=record):
                self.assertIn(lint_paths([path], record_path=self.write("record.json", record)).verdict(), ("unknown", "unhealthy"))

    def test_good_records(self):
        for record in ({"speaker": "Oak"}, {"speaker": ["Oak", "The Oak"]}, {"speaker": "Oak", "audience": "in-distress"},
                       {"speaker": "Oak", "audience": "general", "max_messages": 2}):
            with self.subTest(record=record):
                self.assertEqual(lint([self.text] * 2, series=True, record=record).verdict(), "healthy")

    def test_a_limit_needs_a_series(self):
        record = {"speaker": "Oak", "max_messages": 3}
        with self.assertRaises(Unreadable):
            lint([self.text], record=record)
        self.assertRefused(lint_paths([self.write("a.txt", self.text)], record_path=self.write("record.json", record)))
        self.assertRefused(lint_path(self.write("list.json", {"record": record, "messages": [{"text": self.text}]})))

    def test_record_files_that_cannot_be_read(self):
        path = self.write("a.txt", self.text)
        for name, content in [("empty.json", ""), ("list.json", "[]"), ("text.json", "Oak"), ("twice.json", '{"speaker": "Oak", "speaker": "Elm"}'),
                              ("nan.json", '{"speaker": "Oak", "max_messages": NaN}'), ("latin1.json", b'{"speaker": "Caf\xe9"}')]:
            with self.subTest(name):
                self.assertRefused(lint_paths([path], record_path=self.write(name, content)), name)
        self.assertRefused(lint_paths([path], record_path=self.dir))
        self.assertRefused(lint_paths([path], record_path=path + ".missing"))

    def test_a_marked_record_is_read(self):
        record = self.write("record.json", b'\xef\xbb\xbf{"speaker": "Elm"}')
        self.assertEqual(ids(lint_paths([self.write("a.txt", self.text)], record_path=record)), ["ASK-004"])

    def test_two_records_are_refused(self):
        inside = self.write("list.json", {"record": {"speaker": "Oak"}, "messages": [{"text": self.text}]})
        self.assertRefused(lint_paths([inside], record_path=self.write("record.json", {"speaker": "Oak"})), "list.json")

    def test_the_record_applies_to_every_set_without_one(self):
        paths = [self.write("a.txt", CLEAN), self.write("list.json", {"messages": [{"text": CLEAN}]})]
        self.assertEqual(len(of(lint_paths(paths, record_path=self.write("record.json", {"speaker": "Elm"})), "ASK-004")), 2)


class Language(TempCase):
    def test_other_languages_are_not_read(self):
        for name, text in FOREIGN.items():
            with self.subTest(name):
                self.assertRefused(lint_path(self.write("a.txt", text)), "a.txt")

    def test_a_foreign_string_file_is_not_read(self):
        data = {"a": "Der Laden ist heute offen", "b": "Bitte bringen Sie die Karte mit", "c": "Wir freuen uns auf den Besuch", "d": "Save the file for later"}
        self.assertRefused(lint_path(self.write("de.json", data)), "de.json")

    def test_an_english_string_file_with_one_foreign_string_is_read(self):
        data = {"a": "The shop is open for you", "b": "Please bring your card with you", "c": "Der Laden ist heute offen", "d": "Save"}
        self.assertRead(lint_path(self.write("en.json", data)))

    def test_a_foreign_message_still_counts_for_the_record(self):
        texts = ["Oak Clinic. " + CLEAN, GERMAN + " Das kostet EUR 5."]
        result = lint(texts, series=True, record={"speaker": "Oak Clinic", "cost": "EUR 5", "max_messages": 1})
        self.assertTrue(result.unread)
        self.assertEqual(ids(result), ["ASK-006"])
        self.assertEqual(lint(texts, series=True).verdict(), "unknown")

    def test_short_english_is_read(self):
        for text in ("Sale!", "Book now", "Hurry!", "See you on Monday", "Open the file"):
            with self.subTest(text):
                self.assertFalse(lint(text).unread)


if __name__ == "__main__":
    unittest.main()
