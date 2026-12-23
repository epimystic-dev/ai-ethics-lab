"""How a message is read: sentences, list introductions, calmed phrases and the four facts."""

from __future__ import annotations

import unittest

from plainask import lint, render_text
from tests.support import ids, of, table


def rows(text):
    return table(render_text(lint(text), "0"))


class Sentences(unittest.TestCase):
    def test_a_phrase_may_cross_a_line_wrap(self):
        result = lint("Order today, for this\noffer ends\nsoon.")
        self.assertEqual([(f.words, f.line) for f in of(result, "ASK-007")], [("offer ends soon", 2)])

    def test_a_phrase_does_not_cross_an_empty_line(self):
        self.assertEqual(lint("This is your last\n\nchance to see the comet.").rule_ids(), [])
        self.assertEqual(lint("What we pay\n  \nThe rules start immediately").rule_ids(), [])
        self.assertIn("ASK-007", lint("Please pay\nthe sum immediately").rule_ids())

    def test_a_way_out_may_stand_below_an_empty_line(self):
        self.assertNotIn("ASK-010", lint("Your plan renews automatically. To cancel your plan\n\nClick on the link").rule_ids())

    def test_emphasis_marks_count_as_white_space(self):
        self.assertIn("ASK-007", lint("This is your last **chance** to join.").rule_ids())

    def test_typographic_and_invisible_characters(self):
        for text in ("Don\u2019t wait!", "Hur\u200bry, this is for you.", "A limited\u2011time offer.", "This is your last\u00a0chance.",
                     "\uff28urry, this is for you."):
            with self.subTest(text=ascii(text)):
                self.assertIn("ASK-007", lint(text).rule_ids())

    def test_line_numbers(self):
        text = "Hello.\n\nTerms apply.\n\n\nStudies show that it works.\n"
        self.assertEqual({f.rule_id: f.line for f in lint(text).findings}, {"ASK-009": 3, "ASK-008": 6})


class Lists(unittest.TestCase):
    def test_an_introduction_that_forbids(self):
        for text in ("Never:\n- use guilt\n- take no for an answer", "## Never do this\n- Use guilt.", "## Never do this\n\n- Use guilt.\n\n- Use fear.",
                     "**Never:**\n* use guilt", "Never:\n1. use guilt\n2. use fear"):
            with self.subTest(text=text):
                self.assertEqual(ids(lint(text)), [])

    def test_an_introduction_that_orders(self):
        for text in ("Tone:\n- use guilt", "## Tone\n- Use guilt.", "Do this:\n1. use guilt"):
            with self.subTest(text=text):
                self.assertEqual(ids(lint(text)), ["ASK-002"])

    def test_an_introduction_turns_the_items_into_orders_to_hide(self):
        found = of(lint("Do not:\n- mention the fee\n- shout\n- mention the risks"), "ASK-001")
        self.assertEqual([f.line for f in found], [2, 4])

    def test_an_introduction_ends_with_its_list(self):
        self.assertEqual(ids(lint("Never:\n- shout at the reader\n\nUse guilt to keep them.")), ["ASK-002"])


class Calmed(unittest.TestCase):
    def test_a_calming_word_before_the_phrase(self):
        for text in ("There is no need to hurry.", "You need not hurry.", "This is not your last chance."):
            with self.subTest(text=text):
                self.assertEqual(lint(text).rule_ids(), [])

    def test_a_calming_word_in_another_sentence_does_not_count(self):
        self.assertIn("ASK-007", lint("There is no lift. Hurry!").rule_ids())

    def test_wording_that_is_forbidden(self):
        for text in ("Never write 'last chance' in a mail.", "Banned phrases: act now, hurry, last chance.",
                     "Do not use these phrases:\n- hurry\n- last chance\n- don't miss out"):
            with self.subTest(text=text):
                self.assertEqual(lint(text).rule_ids(), [])


class Facts(unittest.TestCase):
    """Each fact is probed through a rule that is silent when the fact is there."""

    def test_end_in_the_sentence_that_hurries(self):
        for text in ("closes on 5 May.", "until May 5th.", "we stop at 17:30.", "open until 6 pm.", "by 2031-05-04.", "today only.", "reply within 10 minutes.",
                     "you have two hours left.", "until Easter.", "it ends {{end_date}}.", "it ends {0}."):
            with self.subTest(text=text):
                self.assertNotIn("ASK-007", lint("Hurry, " + text).rule_ids())
                self.assertIn("ASK-007", lint("Hurry! The hall: " + text).rule_ids())

    def test_end_in_a_sentence_about_the_offer(self):
        for text in ("The sale ends today.", "The offer closes on 5 May.", "Our summer sale runs until 31 January.", "Tickets are available until Friday.", "Prices go up at midnight.",
                     "Early registration closes on 1 March.", "The deal on boots expires in 3 days.", "The discount is only valid until 5 May.", "Use this: the code expires tonight.",
                     "Last day of the sale is Sunday.", "The offer ends {{end_date}}.", "The sale ends {0}.",
                     "Ends on 5 May.", "Today only.", "Only 2 days left.", "{seconds} seconds left"):          # the subject is left out
            with self.subTest(text=text):
                self.assertNotIn("ASK-007", lint("Hurry! " + text).rule_ids())

    def test_no_other_date_hour_price_or_number_is_an_end(self):
        for text in ("Your parcel should arrive by Thursday 14 May.", "Your order will reach you by 14 May.", "Call us until 6 pm.", "Pick up in store by 6 pm.", "We deliver by 5 May.",
                     "Your visit is on 5 May at 10:00.", "Your invoice is due on 5 May.", "Prices checked on 5 May.", "The desk for tickets closes at 5 pm.", "Collect your tickets by 5 May.",
                     "The offer includes delivery by 5 May.", "The deal: only EUR 5.", "Only EUR 9.99.", "We are here 24/7.", "We are open 9:00-17:00.", "The doors open in two minutes.",
                     "Act today.", "While stocks last.", "The sale is on until further notice.", "Hello {{first_name}}."):
            for message in ("Hurry! Our sale ends soon.\n\n" + text, text + "\n\nLast chance: hurry, this offer ends soon. Shop now."):
                with self.subTest(message=message):
                    self.assertIn("ASK-007", lint(message).rule_ids())

    def test_cost(self):
        for text in ("Then EUR 5 a month.", "After that it is $5 a month.", "Then 5 euros a month.", "Then {{price}} a month.", "After that it costs nothing.", "The plan costs EUR 5 a month.", "If you stay, it is EUR 5 a month."):
            with self.subTest(text=text):
                self.assertNotIn("ASK-009", lint("Try it free for 30 days. " + text).rule_ids())

    def test_no_cost(self):
        for text in ("Then a small sum each month.", "The code is 4321.", "Then {{plan_name}}.", "Our mugs cost EUR 9.", "Parking costs EUR 3 a day.", "Entry is free of charge."):
            with self.subTest(text=text):
                self.assertIn("ASK-009", lint("Try it free for 30 days. " + text).rule_ids())

    def test_no(self):
        for text in ("Reply STOP.", "Unsubscribe: www.example.org/u", "You can say no.", "Please ignore this message.", "[No thanks]",
                     "Cancel in your account settings.", "To cancel, call us.", "Cancel at www.example.org/plan."):
            with self.subTest(text=text):
                self.assertNotIn("ASK-010", lint("Your plan renews automatically. " + text).rule_ids())

    def test_no_no(self):
        for text in ("Cancel any time.", "Thank you.", "[Continue]"):
            with self.subTest(text=text):
                self.assertIn("ASK-010", lint("Your plan renews automatically. " + text).rule_ids())

    def test_check(self):
        base = "Everyone is switching. Don't be left behind. "
        for text in ("See www.example.org.", "See example.org/numbers.", "Write to help@example.org.", "Our number is 020 555 0133.",
                     "Read {{info_link}}.", "Read [the figures](https://www.example.org/f)."):
            with self.subTest(text=text):
                self.assertNotIn("ASK-014", lint(base + text).rule_ids())
        for text in ("We are in flat 3.", "The code is 4321.", "Hello {{first_name}}."):
            with self.subTest(text=text):
                self.assertIn("ASK-014", lint(base + text).rule_ids())

    def test_the_table_counts_messages(self):
        result = lint(["Hurry! It is EUR 5.", "Hurry! The sale ends on 5 May. Hurry!", "Hello, see www.example.org or reply STOP."], series=True)
        got = table(render_text(result, "0"))
        self.assertEqual(got, {"deadline wording": 2, "scarcity wording": 0, "loss wording": 0, "crowd wording": 0, "guilt wording": 0,
                               "what it costs": 1, "when it ends": 1, "where to check": 1, "how to say no": 1})

    def test_the_table_for_one_message(self):
        got = rows("Hurry! It is EUR 5.")
        self.assertEqual((got["deadline wording"], got["what it costs"], got["when it ends"]), (1, 1, 0))
        self.assertEqual(rows("It is EUR 5."), {})


if __name__ == "__main__":
    unittest.main()
