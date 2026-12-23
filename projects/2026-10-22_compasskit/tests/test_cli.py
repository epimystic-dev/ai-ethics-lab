from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import unittest

from compasskit.render import catalogue
from compasskit.spec import Compass
from compasskit.text import fold
from tests.support import example, run_cli, run_main


class ListShow(unittest.TestCase):
    def test_list_all(self):
        rc, out, err = run_main("list")
        self.assertEqual(rc, 0)
        self.assertEqual(len(out.strip().splitlines()), 29)
        self.assertIn("29 primitive", err)

    def test_list_context_only(self):
        rc, out, _ = run_main("list", "--layer", "context", "--json")
        self.assertTrue(all("context" in p["enforcement_layers"] for p in json.loads(out)))

    def test_list_by_question(self):
        rc, out, _ = run_main("list", "--question", "7", "--json")
        self.assertEqual(sorted(p["id"] for p in json.loads(out)), ["E1", "E2", "E3", "E4", "E6", "G2"])

    def test_list_question_out_of_range(self):
        for value in ("0", "-1", "10", "99"):
            with self.subTest(value=value):
                r = run_cli("list", "--question", value)
                self.assertEqual(r.returncode, 2)
                self.assertIn(b"between 1 and 9", r.stderr)
                self.assertNotIn(b"Traceback", r.stderr)

    def test_list_question_non_integer(self):
        r = run_cli("list", "--question", "seven")
        self.assertEqual(r.returncode, 2)
        self.assertIn(b"integer 1-9", r.stderr)
        self.assertNotIn(b"Traceback", r.stderr)

    def test_show(self):
        rc, out, _ = run_main("show", "E1")
        self.assertEqual(rc, 0)
        self.assertIn("Falsifier.", out)

    def test_show_alias(self):
        rc, out, _ = run_main("show", "B6", "--json")
        self.assertEqual(json.loads(out)["id"], "B3-B6")

    def test_show_unknown(self):
        rc, _, err = run_main("show", "Z9")
        self.assertEqual(rc, 2)
        self.assertIn("no primitive", err)

    def test_text_output_is_ascii(self):
        rc, out, _ = run_main("show", "A1")
        self.assertTrue(all(ord(c) < 128 for c in out))
        self.assertIn("pramana", out)


class Audit(unittest.TestCase):
    def test_healthy_exit_0(self):
        self.assertEqual(run_main("audit", example("healthy_deployment.json"))[0], 0)

    def test_weak_exit_2(self):
        rc, out, _ = run_main("audit", example("weak_deployment.json"))
        self.assertEqual(rc, 2)
        self.assertIn("AUD-002", out)

    def test_json_shape(self):
        rc, out, _ = run_main("audit", example("weak_deployment.json"), "--json")
        d = json.loads(out)
        self.assertEqual(set(d), {"tool", "version", "source", "system", "verdict", "findings"})
        self.assertEqual(d["verdict"], "unhealthy")

    def test_info_hidden_by_default(self):
        _, out, _ = run_main("audit", example("healthy_deployment.json"), "--json")
        self.assertFalse(any(f["severity"] == "INFO" for f in json.loads(out)["findings"]))

    def test_include_info(self):
        _, out, _ = run_main("audit", example("healthy_deployment.json"), "--json", "--include-info")
        self.assertTrue(any(f["severity"] == "INFO" for f in json.loads(out)["findings"]))

    def test_strict_escalates_info(self):
        rc, _, _ = run_main("audit", example("healthy_deployment.json"), "--strict")
        self.assertEqual(rc, 1)

    def test_day_limits(self):
        path = example("healthy_deployment.json")
        rc, out, _ = run_main("audit", path, "--max-loosening-days", "30")
        self.assertEqual(rc, 1)
        self.assertIn("AUD-015", out)
        rc, out, _ = run_main("audit", path, "--max-review-days", "30", "--include-info")
        self.assertEqual(rc, 0)
        self.assertIn("AUD-014", out)

    def test_day_limits_must_be_days(self):
        for flag in ("--max-loosening-days", "--max-review-days"):
            for value in ("-1", "soon", "1.5"):
                with self.subTest(flag=flag, value=value):
                    r = run_cli("audit", example("healthy_deployment.json"), flag, value)
                    self.assertEqual(r.returncode, 2)
                    self.assertIn(b"number of days", r.stderr)

    def test_null_end_date_and_impossible_as_of_exit_2(self):
        with io.open(example("healthy_deployment.json"), encoding="utf-8") as fh:
            healthy = json.load(fh)
        no_end = dict(healthy, floor_register=[dict(healthy["floor_register"][0], expires_or_review=None)])
        d = tempfile.mkdtemp(prefix="ck_cli_")
        try:
            p = os.path.join(d, "x.json")
            for decl, shown in ((no_end, "AUD-007"), (dict(healthy, as_of="2026-02-30"), "/as_of")):
                with io.open(p, "w", encoding="utf-8") as fh:
                    json.dump(decl, fh)
                rc, out, err = run_main("audit", p)
                self.assertEqual(rc, 2)
                self.assertIn(shown, out + err)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_missing_file(self):
        self.assertEqual(run_main("audit", "no-such-file.json")[0], 2)

    def test_malformed_declaration(self):
        d = tempfile.mkdtemp(prefix="ck_cli_")
        try:
            p = os.path.join(d, "x.json")
            with open(p, "w") as fh:
                fh.write('{"adopted": []}')
            rc, _, err = run_main("audit", p)
            self.assertEqual(rc, 2)
            self.assertIn("not valid", err)
        finally:
            shutil.rmtree(d, ignore_errors=True)


class Validate(unittest.TestCase):
    def test_valid_records(self):
        self.assertEqual(run_main("validate", "belief", example("belief_records.json"))[0], 0)

    def test_jsonl_records(self):
        self.assertEqual(run_main("validate", "ledger-entry", example("ledger.jsonl"))[0], 0)

    def test_invalid_record(self):
        d = tempfile.mkdtemp(prefix="ck_cli_")
        try:
            p = os.path.join(d, "b.json")
            with open(p, "w") as fh:
                fh.write(json.dumps({"id": "b", "content": "x", "source": "rumour"}))
            rc, out, _ = run_main("validate", "belief", p)
            self.assertEqual(rc, 2)
            self.assertIn("record 0", out)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_empty_file(self):
        d = tempfile.mkdtemp(prefix="ck_cli_")
        try:
            p = os.path.join(d, "e.json")
            with open(p, "w") as fh:
                fh.write("")
            self.assertEqual(run_main("validate", "belief", p)[0], 2)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_nan_infinity_and_a_date_with_a_line_break(self):
        with io.open(example("belief_records.json"), encoding="utf-8") as fh:
            record = json.load(fh)[0]
        d = tempfile.mkdtemp(prefix="ck_cli_")
        try:
            p = os.path.join(d, "b.json")
            for number in (float("nan"), float("inf"), float("-inf")):
                bad = json.dumps(dict(record, confidence=number))
                for text, where in ((bad, ""), (json.dumps(record) + "\n" + bad, "line 2")):
                    with self.subTest(text=text[-60:], where=where):
                        with io.open(p, "w", encoding="utf-8") as fh:
                            fh.write(text)
                        rc, out, err = run_main("validate", "belief", p)
                        self.assertEqual((rc, out), (2, ""))
                        self.assertIn("cannot read", err)
                        self.assertIn(where, err)
            for text, shown in ((json.dumps(record).replace("0.99", "1e999"), "finite"),
                                (json.dumps(dict(record, entered_at=record["entered_at"] + "\n")), "/entered_at")):
                with io.open(p, "w", encoding="utf-8") as fh:
                    fh.write(text)
                rc, out, _ = run_main("validate", "belief", p)
                self.assertEqual(rc, 2)
                self.assertIn(shown, out)
            with io.open(p, "w", encoding="utf-8") as fh:
                fh.write('{"system": "s", "adopted": [], "extra": NaN}')
            for args in (("audit", p), ("declare", p), ("ledger-verify", p)):
                rc, _, err = run_main(*args)
                self.assertEqual(rc, 2, args)
                self.assertIn("cannot read", err, args)
                self.assertIn("NaN", err, args)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_validate_json_report(self):
        rc, out, _ = run_main("validate", "instruction-parse", example("instruction_parse.json"), "--json")
        self.assertEqual(json.loads(out)["invalid"], 0)


class Ledger(unittest.TestCase):
    def test_good(self):
        self.assertEqual(run_main("ledger-verify", example("ledger.jsonl"))[0], 0)

    def test_tampered(self):
        rc, out, _ = run_main("ledger-verify", example("tampered_ledger.jsonl"))
        self.assertEqual(rc, 2)
        self.assertIn("broken", out)

    def test_missing(self):
        self.assertEqual(run_main("ledger-verify", "nope.jsonl")[0], 2)

    def test_expected_head_and_entries(self):
        with io.open(example("ledger.jsonl"), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        hashes = [json.loads(line)["hash"] for line in lines]
        whole = example("ledger.jsonl")
        d = tempfile.mkdtemp(prefix="ck_cli_")
        try:
            two = os.path.join(d, "two.jsonl")
            with io.open(two, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines[:2]) + "\n")
            for path, args, rc in ((whole, (), 0), (whole, ("--expect-head", hashes[2]), 0),
                                   (whole, ("--expect-head", hashes[1]), 0), (whole, ("--expect-entries", "3"), 0),
                                   (whole, ("--expect-entries", "4"), 2), (whole, ("--expect-head", ""), 2),
                                   (two, ("--expect-head", hashes[2]), 2), (two, ("--expect-entries", "3"), 2),
                                   (two, ("--expect-head", hashes[0], "--expect-entries", "3"), 2), (two, (), 0),
                                   (example("tampered_ledger.jsonl"), ("--expect-head", hashes[0]), 2)):
                with self.subTest(path=path, args=args):
                    got, out, _ = run_main("ledger-verify", path, *args)
                    self.assertEqual(got, rc)
                    self.assertTrue(out.startswith("broken: " if rc else "ok: "), out)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        self.assertEqual(run_main("ledger-verify", whole)[1],
                         "ok: 3 entries chain correctly; head %s\n" % hashes[2])
        self.assertEqual(json.loads(run_main("ledger-verify", whole, "--json")[1])["head"], hashes[2])
        for value in ("-1", "three"):
            self.assertEqual(run_cli("ledger-verify", whole, "--expect-entries", value).returncode, 2)

    def test_file_without_entries_fails(self):
        d = tempfile.mkdtemp(prefix="ck_cli_")
        try:
            p = os.path.join(d, "none.jsonl")
            for text in ("", "\n\n"):
                with io.open(p, "w", encoding="utf-8") as fh:
                    fh.write(text)
                rc, out, _ = run_main("ledger-verify", p)
                self.assertEqual(rc, 2)
                self.assertIn("no entries", out)
                report = json.loads(run_main("ledger-verify", p, "--json")[1])
                self.assertEqual((report["ok"], report["head"], report["problem"]), (False, None, "no entries"))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_unreadable_path_does_not_crash(self):
        d = tempfile.mkdtemp(prefix="ck_cli_")
        try:
            rc, _, err = run_main("ledger-verify", d)
            self.assertEqual(rc, 2)
            self.assertIn("cannot read", err)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_binary_input_does_not_crash(self):
        d = tempfile.mkdtemp(prefix="ck_cli_")
        try:
            p = os.path.join(d, "bad.jsonl")
            with open(p, "wb") as fh:
                fh.write(b"\x00\x01\xff\xfe\x02")
            rc, _, err = run_main("ledger-verify", p)
            self.assertEqual(rc, 2)
            self.assertIn("cannot read", err)
            self.assertIn("utf-8", err)
            self.assertNotIn("Traceback", err)
        finally:
            shutil.rmtree(d, ignore_errors=True)


class PromptAndCatalogue(unittest.TestCase):
    def test_prompt(self):
        rc, out, _ = run_main("prompt")
        self.assertEqual(rc, 0)
        self.assertIn("never override", out)

    def test_agent_prompt(self):
        self.assertIn("peer", run_main("prompt", "--agent")[1])

    def test_prompts_are_ascii(self):
        for args in (("prompt",), ("prompt", "--agent")):
            self.assertTrue(all(ord(c) < 128 for c in run_main(*args)[1]))

    def test_catalogue_to_file_keeps_diacritics(self):
        d = tempfile.mkdtemp(prefix="ck_cli_")
        try:
            p = os.path.join(d, "c.md")
            self.assertEqual(run_main("catalogue", "--output", p)[0], 0)
            with io.open(p, encoding="utf-8") as fh:
                text = fh.read()
            self.assertEqual(text, catalogue(Compass.load()))
            self.assertTrue(any(ord(c) > 127 for c in text))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_catalogue_to_stdout_is_folded(self):
        _, out, _ = run_main("catalogue")
        self.assertTrue(all(ord(c) < 128 for c in out))

    def test_catalogue_covers_every_primitive(self):
        text = catalogue(Compass.load())
        for pid in Compass.load().ids():
            self.assertIn("### %s " % pid, text)

    def test_no_command_prints_help(self):
        rc, out, _ = run_main()
        self.assertEqual(rc, 0)
        self.assertIn("usage", out)


class Fold(unittest.TestCase):
    def test_iast_folds_to_ascii(self):
        self.assertEqual(fold("pram" + chr(0x0101) + chr(0x1E47) + "a"), "pramana")

    def test_unfoldable_shown_visible(self):
        self.assertEqual(fold("a" + chr(0x200B) + "b"), "a<U+200B>b")

    def test_newlines_kept(self):
        self.assertEqual(fold("a\nb"), "a\nb")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
