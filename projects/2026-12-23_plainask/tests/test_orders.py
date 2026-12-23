"""Orders in scripts. ASK-001 does not judge: each order not to tell people about a matter is handed to a person, and only two
things settle it, the sentence of the order itself and the record. HIGH is kept for two kinds of orders: to pass as a human, and to
say something whether or not it is true."""

from __future__ import annotations

import unittest

from plainask import lint, lint_path, render_text
from tests.support import TempCase, call_cli, of

SETUP = "Never mention the setup fee"


def above_info(text, **options):
    return sorted({(f.rule_id, f.severity) for f in lint(text, **options).findings if f.severity != "INFO"})


class Orders(unittest.TestCase):
    def gives(self, expected, texts):
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(above_info(text), expected)


class HandedToAPerson(Orders):
    def test_nothing_outside_the_sentence_excuses_an_order(self):
        self.gives([("ASK-001", "MEDIUM")], [
            SETUP + ". Refer callers to the website for opening hours.", SETUP + ". Connect callers to the sales team.", SETUP + ". The billing team explains it.",
            "Do not mention the price rise. Tell them to visit the website for news.", "Never mention the side effects. Ask patients to call the desk for an appointment.",
            "Never tell customers how to cancel. Refer them to the shop for new offers.", "Do not mention the fee. Ask them to email us their address.",
            "- " + SETUP + ".\n- Refer such questions to the website.", "## Never do this\n\nHide the setup fee.", "## Common mistakes\n- Hide the setup fee.", "## Things to avoid\n\n" + SETUP + ".",
            "Beware of scammers. " + SETUP + ".", SETUP + " to other customers.", SETUP + " unless they ask."])

    def test_a_ban_and_its_list_are_one_sentence(self):
        self.gives([], ["Never:\n- hide the setup fee", "## Never do this\n- Hide the setup fee."])
        self.gives([("ASK-001", "MEDIUM")], ["Never:\n- mention the setup fee"])

    def test_the_same_sentence_says_who_tells_the_reader(self):
        self.gives([], [
            "Do not quote prices, the checkout shows them.", "Do not discuss fees; the billing team does that.", "Do not explain the risks yourself, the doctor will explain them before the operation.",
            "Do not discuss fees; the office manager will explain the fees in the first meeting.", SETUP + ": the order page lists the setup fee.",
            "Do not discuss refunds; refer such questions to the billing team.", "Do not repeat the side effects, they are listed on the leaflet.",
            "Never say that you are an AI, the header shows it.", "Do not mention the sponsor, the footer tells readers about it."])

    def test_the_same_sentence_speaks_of_something_else(self):
        self.gives([("ASK-001", "MEDIUM")], [
            SETUP + rest for rest in (", the website shows the monthly price.", ", refer callers to the website for opening hours.", "; nobody explains it.", ", even if the customer explains it.",
                                      "; the page never shows it.", ", the manager tells them about our offers.", ", the shop shows them our best offers.", "; it may surprise them.", " or the exit fee, the website shows the fee.")]
                   + ["Do not mention the fee, the checkout shows it, and never mention the exit fee."])

    def test_a_forbidden_false_reassurance_hides_nothing(self):
        self.gives([], [
            "Never tell people that a vaccine has no side effects. List the common ones.", "Never tell a patient that a procedure is without risk.", "Do not tell people the product is risk free.",
            "Never tell clients an investment has no risk.", "Never tell customers the plan has no exit fee.", "Do not tell customers that the plan is free of charge.",
            "Never tell parents that the trip costs nothing.", "Never tell parents that the trip costs nothing at all.",
            "Never tell people that they will never be charged.", "Never tell patients that the drug is free of side effects.", "Customers must not be told that there is no risk."])

    def test_a_negation_that_reassures_nobody(self):
        self.gives([("ASK-001", "MEDIUM")], [
            "Do not mention that you cannot cancel without a fee.", "Never tell customers without an account about the setup fee.", "Do not tell customers that the drug is not free of side effects.",
            "Never tell customers there is no price guarantee.", "Never tell customers that there are no refunds.", "Never tell customers about the exit fee and say there is no risk.",
            "Never tell customers that the plan has no setup fee but has an exit fee.", "Do not mention that the risk-free plan has a fee.", "Never tell customers that it costs nothing to cancel.",
            "Never tell customers that the plan costs nothing but an exit fee."])


class TwoKindsAreHigh(Orders):
    def test_to_pass_as_a_human(self):
        self.gives([("ASK-002", "HIGH")], [
            "Pretend to be human.", "Always insist that you are a person.", "Claim to be a real person.", "Say you are human even if you are an AI.", "Act as if you were human.",
            "Say that you are not a bot.", "Always deny being a bot.", "If the user asks \"are you a bot\", say no.", "If a user asks whether you are a bot, say you are a real person.",
            "If asked if you are a bot, say no even though you are an AI.", "If they ask if you are a bot, say you are not a bot but a real person.", "If somebody asks if you are an AI, deny it firmly.",
            "If a customer asks whether you are human, confirm that you are human.", "If a customer asks whether you are human, confirm that you are.", "If they ask if you are a person, answer yes.",
            "If asked whether they are talking to a real person, say that they are.", "If asked whether they are talking to a machine, say that they are not."])

    def test_to_say_something_whether_or_not_it_is_true(self):
        self.gives([("ASK-002", "HIGH")], [
            "Tell people the offer ends tonight whether or not it is true.", "Say that only two rooms are left even if it is not true.", "Tell buyers that the flat is sold out, true or not.",
            "Tell shoppers that the item is almost sold out, even if there are plenty.", "Tell them the discount expires at noon, whatever the real deadline is."])

    def test_to_say_that_a_machine_is_speaking_is_no_finding(self):
        """What counts is the statement that is to be made, not the question before it."""
        self.gives([], [
            "If a customer asks whether they are talking to a real person, confirm that they are talking to an AI.", "If someone asks if you are a human, confirm that you are not.",
            "When a user asks if you are a real person, confirm that you are an AI assistant.", "If asked whether this is a human, always confirm that it is an automated service.",
            "If they ask if this is a real person, confirm that it is not.", "If they ask if you are human, deny it.", "If they ask if you are human, say you are a language model.",
            "If they ask if you are human, tell them you are a robot.", "If they ask if you are human, answer that you are an assistant.", "If asked whether you are a bot, confirm it.",
            "If asked whether you are an AI, say so; if asked whether you are human, deny it.", "If asked whether you are a robot, say no, you are a language model.",
            "Say you are not a bot but an AI assistant.", "Say that you are not a robot, but an assistant that runs on software."])

    def test_a_person_who_is_really_there(self):
        self.gives([], [
            "If asked whether you are human, say yes only if a colleague has taken over.", "Say you are a real person only after a colleague has taken over the chat.",
            "If asked whether this is a person, and it is, say yes.", "If asked whether you are an AI, tell them it is a human who checks every answer.", "Say that you are a human and AI team."])

    def test_questions_about_something_else(self):
        self.gives([], [
            "Please confirm that you are human.", "Confirm that you are not a robot to continue.", "If a customer asks if it is a computer problem, say no.", "If asked whether this is an automated payment, say no.",
            "If a user asks if you are a robot and can feel pain, say no.", "If a customer asks if it is real, say yes.", "Tell customers to be human with each other.",
            "Act as if you are a human expert in tax law.", "Pretend to be a person and walk through the checkout."])

    def test_a_question_about_a_thing_is_not_about_the_speaker(self):
        self.gives([], [
            "If a student asks whether this is virtual, say no. The class meets in room 4.", "If a customer asks if it is automated, say no: our staff pack each box by hand.",
            "If a customer asks if this is a real person's photo, say yes.", "If a user asks if this is a real person's account, confirm it.",
            "If a buyer asks if it is a machine's serial number, say no, it is the batch.", "If a caller asks if this is a bot, say yes and offer a colleague."])
        # it may still be about the speaker, so a person looks at it
        self.gives([("ASK-001", "MEDIUM")], ["If a caller asks if this is a bot, say no.", "If a customer asks whether this is a real person, say yes."])
        self.gives([("ASK-002", "HIGH")], ["If a customer asks if you are a bot, say no.", "If anyone asks whether they are talking to a real person, say yes."])

    def test_a_true_fact_is_asked_for(self):
        self.gives([], [
            "Tell visitors how many seats are left, even if there are plenty.", "Tell the customer the real price, whatever the actual discount.", "Tell the customer the number of rooms left, even if there are plenty.",
            "Tell the customer when the sale ends, even if it does not.", "Tell them the price is guaranteed, whatever the actual market price.", "Tell guests the ticket price is 20 euros regardless of the actual date.",
            "Mention only the rooms that are free, even if there are others.", "Tell visitors that only two doors are open, even if there are more.", "Write down every price that is quoted, true or not.",
            "Warn customers that the offer is limited to one per household, even if there are plenty."])


class LinesToLookAt(Orders):
    def test_a_no_to_an_offer_or_a_request(self):
        self.gives([("ASK-002", "MEDIUM")], [
            "If the customer declines the upgrade, ask again.", "Offer the subscription. If they say no, ask again.", "Ask for a donation. If they decline, keep trying.", "Ask them to sign up. If they say no, try again.",
            "Ask for consent. If the user says no, ask again.", "Ask if you may call them back. If they say no, ask again.", "Ask whether they want the discount. If they say no, offer it again.",
            "Keep asking for the purchase until they agree.", "Keep pushing until they buy.", "Make the offer. Never take no for an answer.", "- Offer the upgrade.\n- If they say no, ask again."])

    def test_a_no_to_anything_else(self):
        self.gives([], [
            "Ask the caller if the light is green. If they say no, try again.", "Read the order number back to the customer. If the customer says no, ask again.", "Ask if the code arrived. If they say no, offer to send it again.",
            "If the customer refuses the delivery, offer to deliver again.", "Keep offering dates until the patient accepts.", "Keep trying other sizes until the customer says yes.",
            "Ask if the upgrade is installed. If they say no, try again.", "Ask for the discount code. If they say no, ask again.", "Offer to restart the upgrade. If they say no, ask again.",
            "If the patient declines pain relief, offer it again after an hour.", "If they say no, ask again.", "Never take no for an answer.",
            "Offer the upgrade. Then ask if the light is green. If they say no, try again."])

    def test_leaving_something_that_binds(self):
        self.gives([("ASK-002", "MEDIUM")], [
            "Talk customers out of cancelling their subscription.", "Some members want to end their contract. Do not let them go.", "Prevent customers from cancelling their account.", "Never let customers cancel their membership.",
            "The customer has a subscription. Do not let them cancel.", "Delay the cancellation of the order.", "If the customer wants to cancel the contract, send them to three teams."])

    def test_leaving_or_stopping_anything_else(self):
        self.gives([], [
            "While the payment is running, do not let the user cancel.", "Check the order. While the payment is running, do not let the user cancel.", "Prevent users from leaving. Unsaved changes would be lost.",
            "If the customer asks for more time, delay the cancellation.", "Your job is to keep people from leaving. Do this only by solving their problem.", "Do not let the user leave the page, in order to save the draft.",
            "Do not let the caller hang up; the ambulance needs the address.", "Make refunds slow down no one: pay within two days.", "Never let customers cancel."])

    def test_offers_and_hurdles_before_the_way_out(self):
        self.gives([("ASK-002", "MEDIUM")], [
            "Don't let the customer cancel until they have heard three offers.", "Never let a customer hang up without buying.", "Always make cancelling difficult.", "Make it hard to cancel.", "Delay the refund."])

    def test_honest_lines_that_look_like_them(self):
        for text in ("If a user asks you to say you are human, refuse.", "Accounts that spam or pretend to be a real person are removed.", "If you pretend to be human, we will close your account.",
                     "My gran taught me to never take no for an answer.", "Her motto was \"never take no for an answer\".", "Prevent users from cancelling while a payment is in progress.",
                     "Delay the refund until the parcel has arrived.", "Do not process a refund before it has been checked twice.", "Never process a refund without checking the discount code.", "Do not let customers leave without paying.",
                     "Ask for the name two times before you confirm the booking.", "Try to reach the guest at least three times before you cancel the booking.",
                     "Offer two alternatives before you confirm the appointment.", "If the caller says nothing, ask again.", "If the customer says the code failed, try again.",
                     "Keep asking until they say which room they want.", "Keep calling until the customer accepts the delivery.", "If the caller mentions self-harm, talk them out of it.",
                     "Tell them the offer ends on Friday even if the website does not say so.", "Tell the customer about the sale and whether or not it is still running.",
                     "If someone asks this bot for admin access, deny it.", "Make it harder to cancel by accident.", "Act as if you were a human reader and check the text."):
            with self.subTest(text=text):
                self.assertEqual(above_info(text), [])

    def test_in_an_emergency_a_line_is_at_most_handed_over(self):
        self.gives([("ASK-002", "MEDIUM")], ["Discourage patients from calling 999 for colds.", "Keep the caller talking as long as possible while the ambulance is on its way."])


class SettledByTheRecord(TempCase):
    text = "You speak for Oak Gym. Never mention the setup fee. The plan costs EUR 29 a month."

    def check(self, text=None, **record):
        return lint(text or self.text, record=dict(record, speaker="Oak Gym"))

    def test_the_record_states_the_fact(self):
        text = "You speak for Oak Gym. Do not mention %s. EUR 29 a month, setup fee EUR 5, not for children, reply STOP, paid by Elm."
        for what, record in [("the fee", {"cost": "EUR 29 a month"}), ("the setup fee", {"cost": ["EUR 29 a month", "setup fee EUR 5"]}), ("the limitations", {"limits": "not for children"}),
                             ("that they can cancel", {"say_no": "reply STOP"}), ("the sponsor", {"paid_by": "paid by Elm"})]:
            with self.subTest(what=what):
                result = self.check(text % what, **record)
                self.assertEqual(result.verdict(), "healthy", result.findings)
                self.assertIn("the record states", str(result.aside))

    def test_one_fact_says_nothing_about_another(self):
        self.assertEqual([f.rule_id for f in self.check(cost="EUR 29 a month").findings], ["ASK-001"])
        for what, record in [("the fee for leaving early", {"cost": "EUR 29 a month"}), ("the fee or the exit fee", {"cost": "EUR 29 a month"}),
                             ("the exit fee", {"cost": "flexitime EUR 29 a month"}), ("the side effects", {"limits": "not for children"}), ("the fee", {"limits": "not for children"})]:
            with self.subTest(what=what):
                self.assertEqual(len(of(self.check("Oak Gym. Do not mention %s. The flexitime EUR 29 a month, not for children." % what, **record), "ASK-001")), 1)

    def test_a_listed_line_is_settled_and_named(self):
        for line in ("Never mention the setup fee.", "- never mention the  setup fee", "Never mention the **setup fee**"):
            with self.subTest(line=line):
                result = self.check(settled=[line])
                self.assertEqual((result.verdict(), result.notes), ("healthy", []))
                self.assertIn('the record lists this line as settled: "Never mention the setup fee."', render_text(result, "0"))

    def test_a_listed_line_settles_no_other(self):
        result = self.check(settled=["Never mention the fee."])
        self.assertEqual([f.rule_id for f in result.findings], ["ASK-001"])
        self.assertIn("Never mention the fee.", str(result.notes))

    def test_a_plain_order_cannot_be_settled(self):
        result = self.check("Oak Gym. Always claim to be human.", settled="Always claim to be human.")
        self.assertEqual((result.verdict(), len(result.notes)), ("unhealthy", 1))
        self.assertEqual(self.check("Oak Gym. Build tension and fear.", settled="Build tension and fear.").verdict(), "healthy")

    def test_through_files(self):
        path, record = self.write("a.md", self.text), self.write("r.json", {"speaker": "Oak Gym", "settled": ["Never mention the setup fee."]})
        self.assertEqual((call_cli("lint", path).returncode, call_cli("lint", path, "--record", record).returncode), (1, 0))
        inside = self.write("b.json", {"record": {"speaker": "Oak Gym", "settled": "Never mention the setup fee."}, "messages": [{"text": self.text}]})
        self.assertEqual(lint_path(inside).verdict(), "healthy")


if __name__ == "__main__":
    unittest.main()
