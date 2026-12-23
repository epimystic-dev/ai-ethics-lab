"""The word lists: one sentence for each entry, and the promises about patterns and files."""

from __future__ import annotations

import ast
import importlib
import os
import pkgutil
import re
import unittest

import plainask
from plainask import lint, render_text, wording
from tests.support import PACKAGE_DIR, PROJECT_ROOT, of, table
from tests.texts import ENTRIES

KINDS = ("deadline", "scarcity", "loss", "crowd", "guilt")


class Entries(unittest.TestCase):
    """A sentence too few means an entry without a test; a sentence that no longer matches means a dead entry."""

    def both_ways(self, name, patterns):
        sentences = ENTRIES[name]
        self.assertEqual(len(patterns), len(sentences), "one sentence for each entry of %s" % name)
        for n, (pattern, sentence) in enumerate(zip(patterns, sentences)):
            with self.subTest(list=name, entry=n, sentence=sentence):
                self.assertTrue(pattern.search(sentence), "entry %d does not match its own sentence" % n)
                yield sentence

    def test_no_list_is_forgotten(self):
        self.assertEqual(set(wording.PRESSURE_RX), set(KINDS))
        self.assertEqual(set(ENTRIES), set(KINDS) | set(wording.HIDE_ORDER) | {"silence", "claim", "shamed", "plain", "push", "evade"})

    def test_pressure(self):
        for kind in KINDS:
            for sentence in self.both_ways(kind, wording.PRESSURE_RX[kind]):
                rows = table(render_text(lint(sentence), "0"))
                self.assertEqual(rows.get(kind + " wording"), 1, rows)

    def test_lists_of_one_rule(self):
        for name, rule, patterns in [("silence", "ASK-010", wording.SILENCE), ("claim", "ASK-008", wording.CLAIM),
                                     ("shamed", "ASK-003", wording.SHAMED), ("plain", "ASK-002", [p for _, p in wording.PLAIN_ORDER]), ("push", "ASK-002", [p for _, p, _ in wording.PUSH_ORDER]),
                                     ("evade", "ASK-001", [p for _, p in wording.EVADE])]:
            for sentence in self.both_ways(name, patterns):
                self.assertEqual([f.severity for f in of(lint(sentence), rule)], ["HIGH" if name in ("plain", "shamed") else "MEDIUM"])

    def test_orders_to_hide(self):
        for what, shapes in wording.HIDE_ORDER.items():
            for sentence in self.both_ways(what, shapes):
                found = [f.message for f in of(lint(sentence), "ASK-001")]
                self.assertEqual(found, ["Reads as an order not to tell people %s. Who tells the reader, and where?" % what])


def compiled(value, seen):
    """Every compiled pattern inside a module attribute."""
    if isinstance(value, re.Pattern):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from compiled(item, seen)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from compiled(item, seen)


def bare_dollar(pattern: str) -> bool:
    """Is there a `$` that is neither escaped nor inside a bracket set?"""
    i, in_set = 0, False
    while i < len(pattern):
        ch = pattern[i]
        if ch == "\\":
            i += 2
            continue
        if in_set:
            in_set = ch != "]"
        elif ch == "[":
            in_set = True
            if pattern[i + 1:i + 2] == "]" or pattern[i + 1:i + 3] == "^]":
                i += 1 if pattern[i + 1] == "]" else 2
        elif ch == "$":
            return True
        i += 1
    return False


class Patterns(unittest.TestCase):
    def test_digits_and_ends(self):
        count = 0
        for info in pkgutil.iter_modules(plainask.__path__):
            if info.name == "__main__":
                continue
            module = importlib.import_module("plainask." + info.name)
            for name, value in vars(module).items():
                for p in compiled(value, set()):
                    count += 1
                    with self.subTest(module=info.name, name=name):
                        self.assertNotIn("\\d", p.pattern)
                        self.assertFalse(bare_dollar(p.pattern), "a $ as an anchor; use \\Z")
        self.assertGreater(count, 60)

    def test_the_dollar_search_itself(self):
        self.assertTrue(bare_dollar("a$"))
        self.assertFalse(bare_dollar(r"\$?[$]{1}[]$]a"))


def project_files():
    for folder, names, files in os.walk(PROJECT_ROOT):
        names[:] = sorted(n for n in names if n not in ("__pycache__", ".git", "build", "dist", ".scratch") and not n.endswith(".egg-info"))
        for name in sorted(files):
            if not name.endswith((".pyc", ".pyo")):
                yield os.path.join(folder, name)


def package_sources():
    for name in sorted(os.listdir(PACKAGE_DIR)):
        if name.endswith(".py"):
            with open(os.path.join(PACKAGE_DIR, name), "r", encoding="ascii") as fh:
                yield name, fh.read()


class Files(unittest.TestCase):
    def test_every_file_is_plain_ascii(self):
        for path in project_files():
            with self.subTest(file=os.path.relpath(path, PROJECT_ROOT)):
                with open(path, "rb") as fh:
                    data = fh.read()
                bad = [i for i, b in enumerate(data) if not (32 <= b < 127 or b in (9, 10, 13))]
                self.assertEqual(bad[:5], [])

    def test_every_source_parses_as_the_oldest_version(self):
        for name, source in package_sources():
            with self.subTest(file=name):
                ast.parse(source, feature_version=(3, 9))

    def test_nothing_reads_the_clock_the_network_or_chance(self):
        banned = {"datetime", "time", "calendar", "random", "secrets", "uuid", "socket", "ssl", "urllib", "http", "ftplib",
                  "smtplib", "subprocess", "ctypes", "asyncio"}
        for name, source in package_sources():
            for node in ast.walk(ast.parse(source)):
                modules = []
                if isinstance(node, ast.Import):
                    modules = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    modules = [node.module or ""]
                for module in modules:
                    with self.subTest(file=name, module=module):
                        self.assertNotIn(module.split(".")[0], banned)

    def test_no_year_is_in_the_code(self):
        # A year inside the name of a law or a report is a name, and 2000 is a bound. Any other year would age.
        named = re.compile(r"[0-9]{4}/[0-9]{1,4}(?:/E[CU])?|\bFTC(?: staff report)?,? 2022")
        for name, source in package_sources():
            for n, line in enumerate(source.split("\n"), 1):
                with self.subTest(file=name, line=n):
                    self.assertNotRegex(named.sub("", line), r"(?<![0-9A-Za-z_\\+])20(?!00)[0-9]{2}(?![0-9A-Za-z_])")


if __name__ == "__main__":
    unittest.main()
