"""DERIVATION.md: few quotations, each in its form, and every rule traced to where it comes from."""

from __future__ import annotations

import os
import re
import unittest

from plainask import ALL_RULES
from tests.support import PROJECT_ROOT, read_project_file
from tests.test_wording import project_files

QUOTE = re.compile(r'"(.+)" \(([MUX][0-9]{1,3}), ([^()]+)\)')


def quotations():
    """The block quotes of the file, each joined into one line."""
    out, open_quote = [], False
    for line in read_project_file("DERIVATION.md").split("\n"):
        if line.startswith(">"):
            piece = line[1:].strip()
            if open_quote and piece and not piece.startswith('"'):
                out[-1] += " " + piece
            elif piece:
                out.append(piece)
            open_quote = bool(piece)
        else:
            open_quote = False
    return out


class Derivation(unittest.TestCase):
    def test_quotations_are_few_and_marked(self):
        found = quotations()
        self.assertTrue(found)
        self.assertLessEqual(len(found), 12)
        for text in found:
            with self.subTest(text=text[:60]):
                hit = QUOTE.fullmatch(text)
                self.assertIsNotNone(hit, "not in the form \"...\" (M57, Section)")
                self.assertLessEqual(len(re.findall(r"[.!?](?: |\Z)", hit.group(1))), 2, "at most two sentences")

    def test_every_rule_has_a_row(self):
        rows = [x for x in read_project_file("DERIVATION.md").split("\n") if x.startswith("|")]
        traced = set(re.findall(r"ASK-[0-9]{3}", "\n".join(rows)))
        self.assertEqual({r.id for r in ALL_RULES} - {"ASK-015"} - traced, set())
        self.assertEqual(traced - {r.id for r in ALL_RULES}, set())

    def test_the_licence_of_the_source_is_named(self):
        self.assertIn("CC BY-NC-ND 4.0", " ".join(read_project_file("DERIVATION.md").split()))

    def test_no_quotation_is_in_another_file(self):
        quoted = [QUOTE.fullmatch(t).group(1) for t in quotations() if QUOTE.fullmatch(t)]
        for path in project_files():
            if os.path.basename(path) == "DERIVATION.md":
                continue
            with open(path, "r", encoding="ascii") as fh:
                text = " ".join(fh.read().split())
            for q in quoted:
                with self.subTest(file=os.path.relpath(path, PROJECT_ROOT), quotation=q[:40]):
                    self.assertNotIn(q, text)

    def test_the_author_is_named_only_where_that_is_agreed(self):
        hit = re.search(r"DIYAN\s+Sciences(?:,[^,.]{1,60},)?\s+by\s+([A-Z][a-z]+)", read_project_file("DERIVATION.md"))
        self.assertIsNotNone(hit, "DERIVATION.md does not say whose books these are")
        for path in project_files():
            name = os.path.relpath(path, PROJECT_ROOT)
            with self.subTest(file=name), open(path, "r", encoding="ascii") as fh:
                count = fh.read().count(hit.group(1))
                if name == "README.md":
                    self.assertLessEqual(count, 1)
                elif name != "DERIVATION.md":
                    self.assertEqual(count, 0)

    def test_quotations_stand_in_the_source(self):
        folder = os.environ.get("PLAINASK_LAYERS", "")
        if not folder:
            self.skipTest("PLAINASK_LAYERS does not name the folder of the source texts")
        for text in quotations():
            hit = QUOTE.fullmatch(text)
            with self.subTest(text=text[:60]):
                with open(os.path.join(folder, hit.group(2) + ".txt"), "r", encoding="utf-8") as fh:
                    layer = " ".join(fh.read().split())
                self.assertEqual(layer.count(hit.group(1)), 1)
                self.assertIn(hit.group(3).split(",")[0], layer)


if __name__ == "__main__":
    unittest.main()
