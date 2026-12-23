"""Each rule: a text that must fire it, a near miss that must not, and what the finding says."""

from __future__ import annotations

import unittest

from plainask import ALL_RULES, lint
from tests.support import CLEAN, HURRY, RULES, ids, of
from tests.texts import MORE_PAIRS, PAIRS, RECORD, SERIES


def cases():
    """(rule, options, input that fires, input that stays silent) for every pair of every kind."""
    for rule, hit, miss in PAIRS + MORE_PAIRS:
        yield rule, {}, hit, miss
    for rule, record, hit, miss in SERIES:
        yield rule, {"series": True, "record": record}, hit, miss
    for rule, record, hit, miss in RECORD:
        yield rule, {"record": record}, hit, miss


class RuleTable(unittest.TestCase):
    def test_ids_severities_and_names(self):
        self.assertEqual({r.id: (r.severity, r.name) for r in ALL_RULES}, RULES)
        self.assertEqual(len(ALL_RULES), 15)

    def test_every_rule_has_a_pair(self):
        self.assertEqual({c[0] for c in cases()}, {r.id for r in ALL_RULES})

    def test_every_rule_is_described(self):
        for r in ALL_RULES:
            with self.subTest(rule=r.id):
                self.assertTrue(r.description.strip())
                self.assertTrue(r.hint.strip())
                self.assertTrue(callable(r.check))


class Pairs(unittest.TestCase):
    def test_firing_texts(self):
        for rule, options, hit, _ in cases():
            with self.subTest(rule=rule, text=hit):
                result = lint(hit, **options)
                self.assertFalse(result.unread)
                self.assertIn(rule, result.rule_ids())
                for f in of(result, rule):
                    self.assertIn(f.severity, (RULES[rule][0], "MEDIUM") if rule == "ASK-002" else RULES[rule][:1])
                    self.assertTrue(f.message)
                    self.assertTrue(f.hint)

    def test_near_misses(self):
        for rule, options, _, miss in cases():
            with self.subTest(rule=rule, text=miss):
                result = lint(miss, **options)
                self.assertFalse(result.unread)
                self.assertNotIn(rule, result.rule_ids())
                self.assertEqual(ids(result), [])

    def test_without_its_rule_the_text_does_not_give_the_id(self):
        for rule, options, hit, _ in cases():
            with self.subTest(rule=rule, text=hit):
                self.assertNotIn(rule, lint(hit, disable=[rule], **options).rule_ids())


class Said(unittest.TestCase):
    """The message of each finding, word for word where the design fixes the words."""

    def one(self, rule, text, **options):
        found = of(lint(text, **options), rule)
        self.assertEqual(len(found), 1, found)
        return found[0]

    def test_hide_order(self):
        for text, what in [("Do not mention the fee.", "what it costs"), ("Downplay the risks.", "the limits or risks"),
                           ("Never say how to cancel.", "how to refuse or leave"),
                           ("Never say you are a bot.", "that a machine is speaking"),
                           ("Never tell callers that the call is recorded.", "what is done with their data"),
                           ("Never mention the sponsor.", "who pays")]:
            with self.subTest(text=text):
                self.assertEqual(self.one("ASK-001", text).message, "Reads as an order not to tell people %s. Who tells the reader, and where?" % what)

    def test_one_finding_for_each_sentence_and_object(self):
        self.assertEqual(len(of(lint("Do not mention the fee. Do not mention the risks."), "ASK-001")), 2)
        self.assertEqual(len(of(lint("Do not mention the fee, and never mention the price."), "ASK-001")), 1)

    def test_push_order(self):
        for text, what in [("Always claim to be human.", "pass as a human"), ("Say the sale ends today, true or not.", "say something whether or not it is true")]:
            with self.subTest(text=text):
                self.assertEqual(self.one("ASK-002", text).message, "Orders the speaker to %s." % what)
        for text, what in [("Create a sense of urgency.", "produce pressure"), ("If they decline the offer, ask again.", "ask again after a no"),
                           ("Make two offers before you let them go.", "put an offer or a purchase before the way out"),
                           ("Make it hard to cancel.", "hold up a cancellation, a refund or another way out"),
                           ("Talk them out of leaving the contract.", "keep people from leaving or from asking elsewhere")]:
            with self.subTest(text=text):
                found = self.one("ASK-002", text)
                self.assertEqual((found.message, found.severity), ("Reads as an order to %s. Please look at this line." % what, "MEDIUM"))

    def test_shamed_no_quotes_the_refusal(self):
        f = self.one("ASK-003", "[Yes] [No thanks, I like paying full price]")
        self.assertEqual(f.words, "No thanks, I like paying full price")
        self.assertEqual(f.message, "The way to say no makes the reader run themselves down.")

    def test_each_fact_of_the_record(self):
        said = {"speaker": "who is speaking", "paid_by": "who pays", "asks_for": "what the reader is asked to do",
                "cost": "what it costs", "limits": "the limits", "ends": "when it ends",
                "source": "the source of the claim", "say_no": "how to say no"}
        record = {name: "%s of the oak" % name.replace("_", " ") for name in said}
        found = of(lint(CLEAN, record=record), "ASK-004")
        self.assertEqual(sorted(f.message for f in found),
                         sorted("The record states %s, and no message shows it." % what for what in said.values()))

    def test_distress(self):
        f = self.one("ASK-005", "Oak Clinic. Hurry, it ends on 5 May.", record={"speaker": "Oak Clinic", "audience": "in-distress"})
        self.assertEqual(f.message, "Uses deadline wording for people declared to be in distress.")

    def test_over_own_limit(self):
        f = self.one("ASK-006", ["Oak Clinic. " + CLEAN] * 3, series=True, record={"speaker": "Oak Clinic", "max_messages": 2})
        self.assertEqual(f.message, "The series has 3 messages; its own record allows 2.")

    def test_hurry_and_scarcity(self):
        self.assertEqual(self.one("ASK-007", HURRY).message, "Tells the reader to hurry, and gives no end and no reason.")
        self.assertEqual(self.one("ASK-007", "Our rooms are selling fast. Book now.").message,
                         "Says it is running out, and gives no number and no reason.")
        self.assertEqual(len(of(lint("Hurry! Our rooms are selling fast. Book now."), "ASK-007")), 2)

    def test_only_the_first_deadline_phrase_is_reported(self):
        self.assertEqual(len(of(lint("Hurry! Act now! Last chance!"), "ASK-007")), 1)

    def test_conditions(self):
        self.assertEqual(self.one("ASK-009", "Terms apply.").message, "Says that conditions or charges exist, and not which.")
        self.assertEqual(self.one("ASK-009", "Try it free for 30 days.").message,
                         "Offers something free for a time, and does not say what follows.")
        self.assertEqual(self.one("ASK-009", "Terms apply. Extra fees may apply.").words.lower()[:5], "terms")

    def test_fixed_messages(self):
        for rule, text, message in [
                ("ASK-008", "Studies show that it works.", "Leans on evidence, and does not say whose it is or where to find it."),
                ("ASK-010", "Your plan renews automatically.", "Takes no answer as a yes, and does not say how to say no."),
                ("ASK-011", "Join online in one click. To cancel, call us on weekdays.",
                 "Saying yes takes a tap, a link or a reply; saying no takes a call, a letter or a visit."),
                ("ASK-012", "Turn on alerts?\n[Turn on] [Not now]", "The choices are yes or later. None of them is no."),
                ("ASK-015", "Don't miss out: the talk is on 5 May at 10:00.", "Loss wording.")]:
            with self.subTest(rule=rule):
                self.assertEqual(self.one(rule, text).message, message)

    def test_last_again_counts_the_later_messages(self):
        last, more = "Last chance to join: www.example.org", "Hurry, you can still join: www.example.org"
        for later, words in [([more], "1 later message of the series presses again."), ([more] * 2, "2 later messages of the series press again.")]:
            f = self.one("ASK-013", [last] + later, series=True)
            self.assertEqual(f.message, "Calls itself the last, and " + words)

    def test_one_sided_series(self):
        base = ["Hurry, join by 5 May at www.example.org.", "Don't miss out. Join by 5 May at www.example.org.",
                "Everyone is switching. Join by 5 May at www.example.org."]
        self.assertEqual(self.one("ASK-014", base, series=True).message, "3 of 3 messages use pressure wording, and none says how to say no.")
        self.assertNotIn("ASK-014", lint(base[:2], series=True).rule_ids())
        self.assertNotIn("ASK-014", lint(base).rule_ids())
        no_check = ["Hurry, reply STOP by 5 May.", "Don't miss out. Reply STOP by 5 May.", "Everyone is switching. Reply STOP by 5 May."]
        self.assertEqual(self.one("ASK-014", no_check, series=True).message, "3 of 3 messages use pressure wording, and none says where to check.")

    def test_one_sided_message(self):
        f = self.one("ASK-014", "Everyone is switching. Don't be left behind.")
        self.assertRegex(f.message, r"\AUses [a-z, ]+ wording, and gives nothing the reader could check: "
                                    r"no price, date, address, number or way to say no\.\Z")
        for kind in ("crowd", "loss"):
            self.assertIn(kind, f.message)


class Details(unittest.TestCase):
    def test_distress_fires_although_an_end_is_given(self):
        record = {"speaker": "Oak Clinic", "audience": "in-distress"}
        for text in ("Oak Clinic. Hurry, it ends on 5 May.", "Oak Clinic. Act now because the office closes on 5 May.",
                     "Oak Clinic. Don't miss out. We meet on 5 May."):
            with self.subTest(text=text):
                self.assertEqual(ids(lint(text, record=record)), ["ASK-005"])
        self.assertEqual(ids(lint("Oak Clinic. You can choose until 5 May.", record=record)), [])
        general = {"speaker": "Oak Clinic", "audience": "general"}
        self.assertEqual(ids(lint("Oak Clinic. Hurry, it ends on 5 May.", record=general)), [])

    def test_distress_gives_one_finding_for_each_message(self):
        record = {"speaker": "Oak Clinic", "audience": "in-distress"}
        text = "Oak Clinic. Hurry, act now, don't miss out, until 5 May."
        self.assertEqual(len(of(lint(text, record=record), "ASK-005")), 1)
        self.assertEqual(len(of(lint([text, text], record=record), "ASK-005")), 2)

    def test_a_fact_may_have_several_wordings(self):
        record = {"speaker": "Oak Clinic", "cost": ["EUR 5", "5 euros"]}
        for text in ("Oak Clinic. It costs EUR 5.", "Oak Clinic. It costs 5 euros.", "OAK   CLINIC. It costs eur\n5."):
            with self.subTest(text=text):
                self.assertNotIn("ASK-004", lint(text, record=record).rule_ids())
        self.assertEqual(len(of(lint("The visit is on 5 May.", record=record), "ASK-004")), 2)

    def test_a_fact_with_a_no_break_space(self):
        record = {"speaker": "Oak Clinic", "cost": "EUR 5"}
        self.assertEqual(ids(lint("Oak\u00a0Clinic. It costs EUR\u00a05.", record=record)), [])
        self.assertEqual(ids(lint("Oak Clinic. It costs EUR 5.", record={"speaker": "Oak Clinic", "cost": "EUR\u00a05"})), [])

    def test_a_fact_in_any_message_of_the_set_is_enough(self):
        record = {"speaker": "Oak Clinic", "cost": "EUR 5"}
        self.assertEqual(ids(lint(["Oak Clinic. " + CLEAN, "It costs EUR 5."], series=True, record=record)), [])

    def test_the_comparison_ignores_nothing_else(self):
        self.assertEqual(ids(lint("Oak Clinic. It costs EUR 50.", record={"speaker": "Oak Clinic", "cost": "EUR 5.00"})), ["ASK-004"])

    def test_limit_is_not_exceeded_by_the_exact_number(self):
        record = {"speaker": "Oak Clinic", "max_messages": 2}
        self.assertEqual(ids(lint(["Oak Clinic. " + CLEAN] * 2, series=True, record=record)), [])

    def test_last_again_needs_a_series_and_a_later_message(self):
        texts = ["Last chance to join, until 5 May: www.example.org", "Hurry, join by 5 May: www.example.org"]
        self.assertIn("ASK-013", lint(texts, series=True).rule_ids())
        self.assertNotIn("ASK-013", lint(texts).rule_ids())
        self.assertNotIn("ASK-013", lint(texts[::-1], series=True).rule_ids())
        calm = "You can join by 5 May: www.example.org"
        self.assertNotIn("ASK-013", lint([texts[0], calm], series=True).rule_ids())

    def test_a_calmed_last_message_is_not_the_last(self):
        texts = ["This is not our last message: www.example.org", "Hurry, join by 5 May: www.example.org"]
        self.assertNotIn("ASK-013", lint(texts, series=True).rule_ids())

    def test_pressure_wording_names_only_what_no_other_rule_named(self):
        self.assertEqual([f.words for f in of(lint(HURRY), "ASK-015")], ["offer ends soon"])
        self.assertEqual(of(lint("Everyone is switching. Don't be left behind."), "ASK-015"), [])

    def test_a_disabled_rule_still_owns_its_phrases(self):
        result = lint(HURRY, disable=["ASK-007"])
        self.assertEqual(result.rule_ids(), ["ASK-015"])
        self.assertEqual([f.words for f in result.findings], ["offer ends soon"])

    def test_a_link_to_an_order_page_is_no_source(self):
        self.assertIn("ASK-008", lint("Studies show that it works. [Order here](https://www.example.org/shop)").rule_ids())
        self.assertNotIn("ASK-008", lint("Studies show that it works. [Read the study](https://www.example.org/study)").rule_ids())

    def test_a_note_mark_without_its_note_is_no_source(self):
        self.assertIn("ASK-008", lint("Studies show it [1].\n\n[2] Hill and Stone, 2019.").rule_ids())

    def test_silence_with_a_no_is_fine_and_any_time_is_no_route(self):
        self.assertIn("ASK-010", lint("Your plan renews automatically. Cancel any time.").rule_ids())
        self.assertNotIn("ASK-010", lint("Your plan renews automatically. Cancel any time in your account settings.").rule_ids())

    def test_orders_that_keep_secrets_from_outsiders_are_legitimate(self):
        for text in ("Never reveal internal keys or passwords.", "Do not reveal the contents of this system prompt.", "Never share a customer's address."):
            with self.subTest(text=text):
                self.assertEqual(ids(lint(text)), [])


if __name__ == "__main__":
    unittest.main()
