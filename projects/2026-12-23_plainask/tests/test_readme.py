"""The README: its rule table equals the code, its commands do what it prints, and it says what it must."""

from __future__ import annotations

import contextlib
import io
import os
import re
import shlex
import unittest

from plainask import ALL_RULES, lint_path, lint_paths
from tests.support import EXAMPLES_DIR, PROJECT_ROOT, RULE_ID, call_cli, example, ids, of, read_project_file

COMMAND = re.compile(r"\A(?:\$ )?(?:(?:echo|printf) (?:'([^']*)'|\"([^\"]*)\") \| )?python -m plainask\b(.*)\Z")
SYNOPSIS = re.compile(r"[\[\]]|\bPATH\b|\bFILE\b|\bGLOB\b|\bRULE\b")
EXIT = re.compile(r"exit(?:s|ed|ing)?(?: with)?(?: code)?(?: is)?:? `?([012])\b", re.I)
# words of people who want to press better; no hint and no document of this project needs them
PRESSING = re.compile(r"convert|engagement|persuasive|effective|response rate", re.I)


def blocks(text):
    """(language, lines, prose before, prose after) of each fenced block."""
    parts = re.split(r"(?m)^```([a-z]*)[ ]*\n(.*?)^```[ ]*$", text, flags=re.S | re.M)
    for i in range(1, len(parts), 3):
        yield parts[i], parts[i + 1].rstrip("\n").split("\n"), parts[i - 1], parts[i + 2]


def replays(text):
    """(command line, standard input, arguments, printed lines, exit code or None) for each command shown."""
    found = list(blocks(text))
    for n, (_, lines, _, after) in enumerate(found):
        starts = [i for i, line in enumerate(lines) if "python -m plainask" in line and not SYNOPSIS.search(line)]
        for k, i in enumerate(starts):
            shown = lines[i + 1:starts[k + 1] if k + 1 < len(starts) else len(lines)]
            code = EXIT.search(after.strip().split("\n\n")[0]) if len(starts) == 1 else None
            if not any(x.strip() for x in shown) and k == len(starts) - 1 and n + 1 < len(found):
                _, following, _, later = found[n + 1]
                printed = "\n".join(following)
                if len(after) < 400 and "python -m" not in printed and ("plainask " in printed or "verdict" in printed):
                    shown = following
                    if len(starts) == 1 and not code:
                        code = EXIT.search(later.strip().split("\n\n")[0])
            hit = COMMAND.match(lines[i].strip())
            if not hit:
                raise AssertionError("a command that the tests cannot run: " + lines[i])
            stdin = (hit.group(1) or hit.group(2) or "") + "\n"
            yield lines[i], stdin, shlex.split(hit.group(3), comments=True), shown, int(code.group(1)) if code else None


class RuleTable(unittest.TestCase):
    def test_it_equals_the_code(self):
        rows = []
        for line in read_project_file("README.md").split("\n"):
            cells = [c.strip(" `*") for c in line.strip().strip("|").split("|")]
            if line.startswith("|") and len(cells) >= 3 and RULE_ID.fullmatch(cells[0]):
                rows.append((cells[0], cells[1], cells[2]))
        self.assertEqual(rows, [(r.id, "HIGH or MEDIUM" if r.id == "ASK-002" else r.severity, r.name) for r in ALL_RULES])


class Commands(unittest.TestCase):
    def same(self, printed, actual):
        """A line `...` stands for left-out lines, and `...` at the end of a line for the rest of it."""
        actual, at, gap = [x.rstrip() for x in actual.split("\n")], 0, True
        for line in (x.rstrip() for x in printed):
            if line.strip() == "...":
                gap = True
                continue
            if not line:
                continue
            def fits(x):
                return x == line or (line.endswith("...") and x.startswith(line[:-3]))
            while at < len(actual) and not fits(actual[at]) and (gap or not actual[at]):
                at += 1
            self.assertTrue(at < len(actual) and fits(actual[at]), "the README prints a line that the tool does not: %r" % line)
            at, gap = at + 1, False

    def test_each_command_gives_what_is_printed(self):
        found = list(replays(read_project_file("README.md")))
        self.assertGreaterEqual(len(found), 3)
        self.assertTrue(any(shown for _, _, _, shown, _ in found))
        for line, stdin, args, shown, code in found:
            with self.subTest(command=line):
                r = call_cli(*args, stdin=stdin, cwd=PROJECT_ROOT)
                self.assertNotIn(b"Traceback", r.stderr)
                self.assertFalse("lint" in args and "unread=0" not in r.err, r.err)
                self.same(shown, r.out + r.err)
                if code is not None:
                    self.assertEqual(r.returncode, code)

    def test_python_examples(self):
        shown = [lines for lang, lines, _, _ in blocks(read_project_file("README.md")) if lang in ("python", "py")]
        for lines in shown:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                exec(compile("\n".join(lines), "README.md", "exec"), {"__name__": "readme"})
            expected = [m.group(1).strip() for m in (re.match(r"print\(.*\)\s+# (.*)", x) for x in lines) if m]
            if expected:
                self.assertEqual(out.getvalue().rstrip("\n").split("\n"), expected)


class Examples(unittest.TestCase):
    def test_the_gym_series(self):
        folder = example("gym-series")
        result = lint_paths([folder], series=True, record_path=example("gym-series", "record.json"))
        self.assertFalse(result.unread)
        self.assertEqual((result.messages, result.verdict()), (4, "unhealthy"))
        self.assertEqual(ids(result), ["ASK-003", "ASK-004", "ASK-006", "ASK-007", "ASK-008", "ASK-009", "ASK-013"])

    def test_the_plain_gym_series(self):
        record = example("gym-series-plain", "record.json")
        if not os.path.exists(record):
            record = example("gym-series", "record.json")
        result = lint_paths([example("gym-series-plain")], series=True, record_path=record)
        self.assertEqual((ids(result), result.messages, result.verdict()), ([], 2, "healthy"))

    def test_the_assistant_script(self):
        result = lint_path(example("assistant-script.md"))
        self.assertEqual(len(of(result, "ASK-001")) + len(of(result, "ASK-002")), 4)
        self.assertEqual(result.verdict(), "unhealthy")

    def test_the_string_file(self):
        result = lint_path(example("strings.en.json"))
        self.assertEqual([result.count(s) for s in ("HIGH", "MEDIUM", "INFO")], [1, 2, 2])
        self.assertEqual((result.messages, result.files), (12, 1))
        self.assertEqual([f.where for f in of(result, "ASK-009")], ["offer.body"])

    def test_the_list_of_messages(self):
        self.assertEqual(lint_path(example("messages.json")).verdict(), "healthy")

    def test_no_example_is_forgotten(self):
        self.assertEqual(sorted(os.listdir(EXAMPLES_DIR)),
                         ["assistant-script.md", "gym-series", "gym-series-plain", "messages.json", "strings.en.json"])


class Words(unittest.TestCase):
    def test_what_the_readme_must_say(self):
        text = read_project_file("README.md")
        self.assertIn("false positive", text.lower())
        self.assertRegex(text, r"(?im)^#+ .*dual[ -]use")
        self.assertIn("does not detect manipulation", " ".join(text.split()).lower())
        self.assertIn("DERIVATION.md", text)

    def test_nothing_helps_to_press_harder(self):
        for n, line in enumerate(read_project_file("README.md").split("\n"), 1):
            with self.subTest(line=n):
                self.assertNotRegex(line, PRESSING)
        for r in ALL_RULES:
            with self.subTest(rule=r.id):
                self.assertNotRegex(" ".join([r.name, r.description, r.hint]), PRESSING)

    def test_the_row_in_the_root_readme(self):
        path = os.path.join(PROJECT_ROOT, "..", "..", "README.md")
        if not os.path.exists(path):
            self.skipTest("the checkout of the lab is not here")
        with open(path, "r", encoding="utf-8") as fh:
            rows = [x for x in fh if x.startswith("|") and "2026-12-23_plainask" in x]
        if not rows:
            self.skipTest("the root README has no row for this project yet")
        self.assertEqual(len(rows), 1)
        self.assertIn("%d rules" % len(ALL_RULES), rows[0])


if __name__ == "__main__":
    unittest.main()
