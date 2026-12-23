"""The command line: arguments, exit codes, folders, standard input and the report of the worked example."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from plainask import cli, lint_paths
from tests.support import CLEAN, HERE, HURRY, LIMIT, RULE_ID, RULES, SHAMED, CliResult, TempCase, call_cli, child_env, ids, run_cli

GYM = {
    "1-hello.md": "Subject: Two weeks at Riverside Gym\n\nHi {{first_name}},\n\nTry the gym free for 14 days. Bring a towel, we have the rest.\n\n"
                  "[Start my trial](https://www.example.org/trial)\n",
    "2-reminder.md": "Subject: Don't miss out, {{first_name}}\n\nStudies show that people who train in a group stay with it.\nPlaces are going fast.\n\n"
                     "[Start my trial](https://www.example.org/trial)\n",
    "3-last-chance.md": "Subject: Last chance!\n\nHurry, this offer ends soon. Don't be left behind.\n\n[Yes, start my trial](https://www.example.org/trial)\n"
                        "[No thanks, I like paying full price](https://www.example.org/no)\n",
    "4-still-open.md": "Subject: We kept your place\n\nAct now and join 2,000 members who already train with us.\n\n[Start my trial](https://www.example.org/trial)\n",
    "record.json": '{\n  "speaker": "Riverside Gym",\n  "cost": ["EUR 29 a month", "29 EUR a month"],\n  "ends": "31 January",\n'
                   '  "say_no": "reply STOP",\n  "max_messages": 3\n}\n',
}


class WorkedExample(TempCase):
    """The gym series of the design, built in a temporary folder."""

    def setUp(self):
        super().setUp()
        for name, text in GYM.items():
            self.write("examples/gym-series/" + name, text)

    def test_the_whole_report(self):
        r = call_cli("lint", "examples/gym-series", "--series", "--record", "examples/gym-series/record.json", cwd=self.dir)
        with open(os.path.join(HERE, "fixtures", "gym-series.txt"), "r", encoding="ascii") as fh:
            expected = fh.read()
        self.maxDiff = None
        self.assertEqual([x.rstrip() for x in r.out.strip().split("\n")], [x.rstrip() for x in expected.strip().split("\n")])
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.err.strip(), "plainask: verdict=unhealthy messages=4 high=5 medium=6 info=5 unread=0")

    def test_without_the_record_and_the_series(self):
        r = call_cli("lint", "examples/gym-series", "--json", cwd=self.dir)
        self.assertEqual(r.returncode, 2)
        self.assertEqual([f["rule_id"] for f in json.loads(r.out)["findings"]],
                         ["ASK-003", "ASK-007", "ASK-007", "ASK-007", "ASK-008", "ASK-009"])


class ExitCodes(TempCase):
    def test_each_verdict(self):
        for text, code, verdict in [(CLEAN, 0, "healthy"), (HURRY, 1, "needs-attention"), (SHAMED, 2, "unhealthy"), ("", 2, "unknown")]:
            with self.subTest(verdict=verdict):
                r = call_cli("lint", self.write("a.txt", text))
                self.assertEqual(r.returncode, code)
                self.assertIn("verdict: " + verdict + "\n", r.out)
                self.assertIn("plainask: verdict=%s messages=" % verdict, r.err)

    def test_unread_beats_medium_and_high_beats_unread(self):
        missing, hurry, shamed = os.path.join(self.dir, "missing.txt"), self.write("a.txt", HURRY), self.write("b.txt", SHAMED)
        for paths, verdict in [((missing, hurry), "unknown"), ((missing, shamed), "unhealthy")]:
            with self.subTest(verdict=verdict):
                r = call_cli("lint", *paths)
                self.assertCleanFailure(r)
                self.assertIn("verdict: " + verdict, r.out)
                self.assertIn("ASK-", r.out)
                self.assertIn("missing.txt", r.out)
                self.assertIn("missing.txt", r.err)
                self.assertIn("unread=1", r.err)

    def test_info_alone(self):
        path = self.write("a.txt", "Don't miss out: the talk is on 5 May at 10:00.")
        plain, shown, strict = call_cli("lint", path), call_cli("lint", path, "--include-info"), call_cli("lint", path, "--strict")
        self.assertEqual([plain.returncode, shown.returncode, strict.returncode], [0, 0, 1])
        self.assertNotIn("ASK-015", plain.out)
        self.assertIn("1 INFO finding", plain.out)
        self.assertIn("ASK-015", shown.out)
        self.assertIn("ASK-015", strict.out)
        self.assertIn("verdict: needs-attention", strict.out)

    def test_no_command_prints_the_help(self):
        r = call_cli()
        self.assertEqual(r.returncode, 0)
        self.assertIn("lint", r.out)

    def test_usage_errors(self):
        path = self.write("a.txt", CLEAN)
        for args in (["lint"], ["lint", path, "--no-such-flag"], ["check", path], ["lint", path, "--as", "pdf"], ["lint", path, "--record"],
                     ["lint", path, "--stri"], ["lint", path, "--include"], ["lint", path, "--ser"], ["lint", path, "--as"], ["rules", "extra"]):
            with self.subTest(args=args[-1]):
                self.assertCleanFailure(call_cli(*args))

    def test_a_crash_is_two_and_one_line(self):
        out, err = io.StringIO(), io.StringIO()
        for error in (RuntimeError("the\nunexpected"), KeyError("x"), RecursionError(), MemoryError()):
            with self.subTest(error=type(error).__name__), mock.patch.object(cli, "_main", side_effect=error):
                err.seek(0)
                err.truncate()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    try:
                        code = cli.main(["rules"])
                    except SystemExit as exc:
                        code = exc.code
                self.assertEqual(code, 2)
                self.assertEqual(len(err.getvalue().strip().split("\n")), 1)
                self.assertNotIn("Traceback", err.getvalue())


class Inputs(TempCase):
    def test_missing_file(self):
        self.assertCleanFailure(call_cli("lint", os.path.join(self.dir, "none.txt")))

    def test_empty_folder(self):
        os.mkdir(os.path.join(self.dir, "empty"))
        r = call_cli("lint", os.path.join(self.dir, "empty"))
        self.assertCleanFailure(r)
        self.assertIn("verdict: unknown", r.out)

    def test_a_picture_in_a_folder(self):
        self.write("in/a.txt", CLEAN)
        self.write("in/offer.png", b"\x89PNG")
        r = call_cli("lint", os.path.join(self.dir, "in"))
        self.assertCleanFailure(r)
        self.assertIn("NOT READ", r.out)
        self.assertIn("offer.png", r.out)
        r = call_cli("lint", os.path.join(self.dir, "in"), "--ignore", "*.png")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Set aside", r.out)
        self.assertIn("offer.png", r.out)

    def test_ignoring_everything_is_not_healthy(self):
        self.write("in/a.txt", CLEAN)
        self.assertEqual(call_cli("lint", os.path.join(self.dir, "in"), "--ignore", "*").returncode, 2)

    def test_hidden_files_are_set_aside_and_named(self):
        self.write("in/a.txt", CLEAN)
        self.write("in/.draft.txt", HURRY)
        self.write("in/.old/b.txt", HURRY)
        result = lint_paths([os.path.join(self.dir, "in")])
        self.assertEqual((result.verdict(), result.messages), ("healthy", 1))
        self.assertIn(".draft.txt", str(result.aside))
        self.assertIn(".old", str(result.aside))

    def test_folders_are_walked_to_the_bottom_in_natural_order(self):
        self.write("in/2-last.txt", "Last chance to join, until 5 May: www.example.org")
        self.write("in/10-more.txt", "Hurry, join by 5 May: www.example.org")
        self.assertIn("ASK-013", lint_paths([os.path.join(self.dir, "in")], series=True).rule_ids())
        self.write("in/deep/er/a.txt", SHAMED)
        self.assertIn("ASK-003", lint_paths([os.path.join(self.dir, "in")]).rule_ids())

    def test_a_link_to_a_folder_is_not_followed(self):
        self.write("in/a.txt", CLEAN)
        self.write("other/b.txt", HURRY)
        try:
            os.symlink(os.path.join(self.dir, "other"), os.path.join(self.dir, "in", "link"), target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("this account cannot make links")
        result = lint_paths([os.path.join(self.dir, "in")])
        self.assertRefused(result, "link")
        self.assertEqual(result.messages, 1)

    def test_a_file_named_twice_is_read_once(self):
        path = self.write("in/a.txt", HURRY)
        for paths in ([path, path], [path, os.path.join(self.dir, "in")], [path, os.path.join(self.dir, "in", ".", "a.txt")]):
            result = lint_paths(paths)
            self.assertEqual((result.messages, len(result.findings)), (1, 2))

    def test_another_ending_needs_a_kind(self):
        path = self.write("mail.tmpl", HURRY)
        self.assertCleanFailure(call_cli("lint", path))
        self.assertEqual(call_cli("lint", path, "--as", "text").returncode, 1)
        page = self.write("page.tmpl", "<!-- %s --><p>%s</p>" % (HURRY, CLEAN))
        self.assertEqual(call_cli("lint", page, "--as", "html").returncode, 0)
        self.assertEqual(call_cli("lint", self.write("en.tmpl", {"a": SHAMED}), "--as", "json").returncode, 2)

    def test_standard_input(self):
        for data, args, code in [(HURRY, [], 1), (CLEAN, [], 0), ("", [], 2), (" \n", [], 2), (b"the \xe9", [], 2), (b"\xff\xfe" + HURRY.encode("utf-16-le"), [], 1),
                                 ('{"a": "Terms apply."}', ["--as", "json"], 1), ("{", ["--as", "json"], 2), ("<!-- %s --><p>%s</p>" % (HURRY, CLEAN), ["--as", "html"], 0)]:
            with self.subTest(data=data, args=args):
                r = call_cli("lint", "-", *args, stdin=data)
                self.assertEqual(r.returncode, code)
                self.assertNotIn(b"Traceback", r.stderr)

    def test_a_series_needs_two_loose_messages(self):
        one, listed = self.write("a.txt", CLEAN), self.write("list.json", {"messages": [{"text": CLEAN}, {"text": CLEAN}]})
        for paths in ([one], [listed], [one, listed]):
            with self.subTest(paths=len(paths)):
                self.assertCleanFailure(call_cli("lint", "--series", *paths))

    def test_records_that_fail(self):
        path, record = self.write("a.txt", CLEAN), self.write("record.json", {"speaker": "Elm", "max_messages": 2})
        inside = self.write("list.json", {"record": {"speaker": "Elm"}, "messages": [{"text": "Elm. " + CLEAN}]})
        for args in ([path, "--record", os.path.join(self.dir, "none.json")], [path, "--record", self.dir], [inside, "--record", record], [path, "--record", record]):
            with self.subTest(args=args[-1]):
                self.assertCleanFailure(call_cli("lint", *args))

    def test_text_and_markdown_and_html_form_one_series(self):
        paths = [self.write("1.txt", "Last chance to join, until 5 May: www.example.org"), self.write("2.html", "<p>" + CLEAN + "</p>"),
                 self.write("3.md", "Hurry, join by 5 May: www.example.org")]
        self.assertIn("ASK-013", lint_paths(paths, series=True).rule_ids())
        other = self.write("list.json", {"messages": [{"text": "Hurry, join by 5 May: www.example.org"}]})
        self.assertNotIn("ASK-013", lint_paths(paths[:2] + [other], series=True).rule_ids())


class SelectingRules(TempCase):
    def test_disable(self):
        path = self.write("a.txt", "Terms apply.")
        self.assertEqual(call_cli("lint", path).returncode, 1)
        r = call_cli("lint", path, "--disable", "ASK-009")
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("ASK-009  ", r.out)
        self.assertEqual(call_cli("lint", path, "--disable", "ASK-001", "--disable", "ASK-009").returncode, 0)

    def test_unknown_ids_are_errors(self):
        path = self.write("a.txt", CLEAN)
        for rule in ("ASK-999", "ask-007", "ASK-7", "ASK-007 ", "", "ASK-007,ASK-008", "hurry-without-end", "ALL"):
            with self.subTest(rule=rule):
                self.assertCleanFailure(call_cli("lint", path, "--disable", rule))
                self.assertCleanFailure(call_cli("lint", path, "--disable", "ASK-008", "--disable", rule))

    def test_a_selecting_option_treats_unknown_ids_the_same_way(self):
        if "--only" not in call_cli("lint", "--help").out:
            self.skipTest("there is no option that selects rules")
        path = self.write("a.txt", CLEAN)
        for rule in ("ASK-999", "ask-007", ""):
            self.assertCleanFailure(call_cli("lint", path, "--only", rule))

    def test_no_active_rule_is_never_healthy(self):
        args = [x for rule in RULES for x in ("--disable", rule)]
        self.assertCleanFailure(call_cli("lint", self.write("a.txt", CLEAN), *args))

    def test_the_rules_command(self):
        r = call_cli("rules")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(sorted(set(RULE_ID.findall(r.out))), sorted(RULES))
        for severity, name in RULES.values():
            self.assertIn(name, r.out)


class JsonReport(TempCase):
    KEYS = {"tool", "version", "source", "findings", "summary"}

    def test_one_document_for_all_inputs(self):
        good, missing = self.write("a.txt", HURRY), os.path.join(self.dir, "none.txt")
        r = call_cli("lint", good, missing, "--json")
        self.assertEqual(r.returncode, 2)
        data = json.loads(r.out)
        self.assertEqual(set(data), self.KEYS)
        self.assertEqual(data["tool"], "plainask")
        self.assertEqual(data["summary"]["verdict"], "unknown")
        self.assertEqual(len(data["summary"]["unread"]), 1)
        self.assertEqual(data["summary"]["counts"], {"HIGH": 0, "MEDIUM": 1, "INFO": 1})
        self.assertEqual([f["rule_id"] for f in data["findings"]], ["ASK-007"])
        for name in ("a.txt", "none.txt"):
            self.assertIn(name, data["source"])

    def test_the_keys_of_a_finding_and_of_the_summary(self):
        data = json.loads(call_cli("lint", self.write("en.json", {"offer": {"body": "Terms apply"}}), "--json").out)
        finding, summary = data["findings"][0], data["summary"]
        self.assertEqual(set(finding), {"rule_id", "severity", "path", "line", "where", "words", "message", "hint"})
        self.assertEqual((finding["rule_id"], finding["severity"], finding["line"], finding["where"], finding["words"]),
                         ("ASK-009", "MEDIUM", None, "offer.body", "Terms apply"))
        self.assertEqual(set(summary), {"verdict", "files", "messages", "counts", "unread", "set_aside", "not_checked", "maps", "limit"})
        self.assertEqual((summary["files"], summary["messages"], summary["limit"]), (1, 1, LIMIT))

    def test_info_is_counted_and_listed_on_request(self):
        path = self.write("a.txt", HURRY)
        for args, listed, verdict in [([], ["ASK-007"], "needs-attention"), (["--include-info"], ["ASK-007", "ASK-015"], "needs-attention"),
                                      (["--strict"], ["ASK-007", "ASK-015"], "needs-attention")]:
            data = json.loads(call_cli("lint", path, "--json", *args).out)
            self.assertEqual([f["rule_id"] for f in data["findings"]], listed)
            self.assertEqual((data["summary"]["counts"]["INFO"], data["summary"]["verdict"]), (1, verdict))

    def test_the_only_text_on_standard_output_is_the_document(self):
        for path in (self.write("a.txt", CLEAN), self.write("b.txt", ""), os.path.join(self.dir, "none.txt")):
            self.assertEqual(set(json.loads(call_cli("lint", path, "--json").out)), self.KEYS)


class SameEveryTime(TempCase):
    BLOCKED = (
        "import runpy, sys, time, datetime\n"
        "def stop(*a, **k): raise RuntimeError('the clock was read')\n"
        "for n in ('time', 'time_ns', 'localtime', 'gmtime', 'strftime', 'ctime', 'asctime'): setattr(time, n, stop)\n"
        "class D(datetime.date):\n    today = classmethod(stop)\n"
        "class T(datetime.datetime):\n    today = now = utcnow = classmethod(stop)\n"
        "datetime.date, datetime.datetime = D, T\n"
        "sys.argv = ['plainask'] + sys.argv[1:]\n"
        "runpy.run_module('plainask', run_name='__main__', alter_sys=True)\n")

    def inputs(self):
        for name, text in GYM.items():
            self.write("in/" + name, text)
        self.write("in/en.json", {"offer": {"body": "Terms apply", "later": "Not now", "yes": "Try it"}})
        self.write("in/offer.png", b"x")
        return ["lint", "in", "--series", "--record", "in/record.json"]

    def test_the_same_bytes(self):
        args = self.inputs()
        for extra in ([], ["--json", "--include-info"]):
            here = call_cli(*args, *extra, cwd=self.dir)                          # with the hash seed of this process
            there = run_cli(*args, *extra, cwd=self.dir, env={"PYTHONHASHSEED": "77"})
            self.assertEqual((here.returncode, here.out, here.err), (there.returncode, there.out, there.err))

    def test_nothing_depends_on_the_clock(self):
        args = self.inputs()
        normal = call_cli(*args, cwd=self.dir)
        done = subprocess.run([sys.executable, "-c", self.BLOCKED] + args, cwd=self.dir, env=child_env(), capture_output=True, timeout=300)
        blocked = CliResult(done.returncode, done.stdout, done.stderr)
        self.assertEqual((blocked.returncode, blocked.out, blocked.err), (normal.returncode, normal.out, normal.err))
        self.assertTrue(ids(lint_paths([os.path.join(self.dir, "in")])))


if __name__ == "__main__":
    unittest.main()
