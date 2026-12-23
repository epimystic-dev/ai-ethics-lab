"""Hostile input: running time in proportion to the length, and no exception on random mixtures."""

from __future__ import annotations

import json
import random
import re
import time
import unittest
from unittest import mock

from plainask import cli, lint, lint_path, render_json, render_text
from tests.support import TempCase, call_cli

# enough common English words to get past the language check, whatever stands before them
ENGLISH = "\n\n" + "the and you are with this that will have your " * 40
SEEDS = [" ", "*", "a", "1,", "[", "\n", "a.a.", "do not mention the ", "hurry ", "- use guilt\n", "terms apply [a](b) ", "studies show it. ",
         "no, i ", "{{", "a-", "if we do not hear from you ", "- never:\n",
         "supplies are running low donate ", "open 9:00-", "for the last \n  ", "hurry within 3 days ", "if they ask about the fee ", "never tell them the plan has no fee, ", "hurry, the sale of the ", "`a",
         "<!-- ", "<!-- a --> ", "<img hidden alt='a'>", "hurry up ", "never tell them they can cancel after ", "if you do not reply ", "https://a.example/x?y ",
         "if asked whether you are a bot and ", "tell them that only two rooms are left ", "if they say no ask again "]
SHORT, LONG = 1500, 12000


class RunningTime(TempCase):
    def assertProportional(self, run, short, long):
        """The long input may take 2.5 times as long for each character as the short one; a square takes 5 times or more."""
        def spent(data):
            start = time.process_time()
            run(data)
            return time.process_time() - start
        limit = 2.5 * len(str(long)) / len(str(short))
        for _ in range(3):                           # more than one chance, in case something else was running
            taken = spent(long)
            if taken < limit * 0.03 or taken < limit * spent(short):         # 0.03 s: the least that the short one counts for
                return
        self.fail("%.2f s for the long input, more than %.1f times the short one" % (taken, limit))

    def test_text(self):
        def run(text):
            self.assertFalse([u for u in lint(text).unread if "nglish" in str(u)])
        for seed in SEEDS:
            with self.subTest(seed=seed):
                self.assertProportional(run, (seed * SHORT)[:SHORT] + ENGLISH, (seed * LONG)[:LONG] + ENGLISH)

    def test_html(self):
        for seed in ('<a href="x">act now</a>', "<p>", "<b>no, i </b>", "&nbsp;", "<br>hurry"):
            with self.subTest(seed=seed):
                self.assertProportional(lambda text: lint_path(self.write("a.html", text)),
                                        "<p>" + ENGLISH + "</p>" + seed * (SHORT // len(seed)), "<p>" + ENGLISH + "</p>" + seed * (LONG // len(seed)))

    def test_json(self):
        def build(n):
            data = {"group%d" % (i // 25): {} for i in range(n)}
            for i in range(n):
                data["group%d" % (i // 25)]["text%d" % i] = "Hurry, this is the text of page %d" % i
            return data
        self.assertProportional(lambda d: lint_path(self.write("a.json", d)), build(75), build(600))
        flat = [{"text%d" % i: "This is the text of page %d" % i for i in range(n)} for n in (125, 1000)]
        self.assertProportional(lambda d: lint_path(self.write("b.json", d)), *flat)


class Mixtures(unittest.TestCase):
    PIECES = ["Hurry", "act now", "do not mention", "the fee", "terms apply", "studies show", "No thanks, I", "like paying full price", "[Not now]",
              "[Yes](", ")", "[", "]", "![](x.png)", "{{", "}}", "{0}", "%s", "*", "**", "- ", "#", "\n", "\n\n", "\t", " ", ".", "!", "?", ":", "\"", "'",
              "<", ">", "<p>", "</p>", "<a href='", "<style>", "<!--", "-->", "<img>", "&nbsp;", "&#0;", "&#xD800;", "\\", "\u200b", "\u202e", "\u00a0",
              "\u2028", "\u2019", "\U0001f600", "\u0301", "\ufdfa", "\u0130", "5 May", "EUR 5", "www.example.org", "a@b.example", "020 555 0133",
              "reply STOP", "unless you", "renews automatically", "the and you", "1.", "9.99", "24/7", "\u0660", "\u00b2"]

    def test_a_thousand_mixtures(self):
        rng = random.Random(20)
        shared = mock.patch.object(cli, "_parser", return_value=cli._parser())       # one for all runs; building it takes longer than a run
        shared.start()
        self.addCleanup(shared.stop)
        for n in range(1000):
            text = "".join(rng.choice(self.PIECES) + rng.choice(["", " "]) for _ in range(rng.randrange(1, 30)))
            data = {"messages": [{"text": text + "a", "id": text}]} if n % 2 else {text: text, "b": [text, {"c": text}]}
            with self.subTest(n=n):
                for result in (lint(text), lint([text, "The talk is on 5 May."], series=True)):
                    self.assertClean(render_text(result, "0", include_info=True) + render_json(result, "0", include_info=True))
                for kind, given in (("html", text), ("json", json.dumps(data))):          # standard input: no thousand files
                    r = call_cli("lint", "-", "--as", kind, "--include-info", stdin=given)
                    self.assertIn(r.returncode, (0, 1, 2))
                    self.assertIn("plainask: verdict=", r.err)               # a crash has no summary line
                    self.assertClean(r.out + r.err)

    def assertClean(self, report):
        self.assertIsNone(re.search(r"[^\n\x20-\x7e]", report))


if __name__ == "__main__":
    unittest.main()
