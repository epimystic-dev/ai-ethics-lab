"""README invariants: the rule table and ALL_RULES agree, the shell example in the
README actually works, the examples use neutral names, and the manifest schema
names the fields and classes the linter knows."""

from __future__ import annotations

import json
import os
import re
import tempfile
import unittest

import corpuslint
from corpuslint.model import TESTIMONY_CLASSES
from tests.support import EXAMPLES_DIR, PROJECT_ROOT, example, load_example, run_cli

README = os.path.join(PROJECT_ROOT, "README.md")


class ReadmeDocumentsEveryRule(unittest.TestCase):
    def test_each_rule_id_in_readme(self):
        with open(README, "r", encoding="utf-8") as fh:
            text = fh.read()
        for rule in corpuslint.ALL_RULES:
            self.assertIn(rule.id, text, rule.id + " undocumented in README")

    def test_table_lists_the_same_ids_levels_and_names(self):
        with open(README, "r", encoding="utf-8") as fh:
            rows = re.findall(r"^\| (CORP-\d{3}) +\| (\w+) +\| ([\w-]+) +\|", fh.read(), re.M)
        self.assertEqual(rows, [(r.id, r.severity, r.name) for r in corpuslint.ALL_RULES])

    def test_warning_about_a_flagged_human_source_is_true(self):
        m = load_example("clean_corpus.json")
        m["documents"][1]["origin"] = "https://example.org/what-ai-generated-text-is"
        self.assertEqual(corpuslint.lint(m).rule_ids(), ["CORP-007"])


class NeutralNames(unittest.TestCase):
    def test_no_product_or_site_names(self):
        paths = [README] + [example(n) for n in sorted(os.listdir(EXAMPLES_DIR))]
        for path in paths:
            with open(path, "r", encoding="utf-8") as fh:
                found = re.findall(r"scrapy|curl|\bjq\b|openlibrary|nvd|nist|gpt", fh.read(), re.I)
            self.assertEqual(found, [], path)


class ManifestSchema(unittest.TestCase):
    # The keywords the compass's own validator (compasskit) supports.
    SUPPORTED = {
        "$schema", "$id", "title", "description", "type", "properties", "required",
        "additionalProperties", "enum", "const", "items", "minItems", "minLength",
        "minimum", "maximum", "pattern", "$ref", "$defs", "oneOf",
    }

    def setUp(self):
        path = os.path.join(PROJECT_ROOT, "corpuslint", "data", "corpus-manifest.schema.json")
        with open(path, "r", encoding="ascii") as fh:
            self.schema = json.load(fh)

    def _check(self, node):
        self.assertLessEqual(set(node), self.SUPPORTED)
        for group in ("properties", "$defs"):
            for sub in node.get(group, {}).values():
                self._check(sub)
        for sub in node.get("oneOf", []) + ([node["items"]] if "items" in node else []):
            self._check(sub)

    def test_supported_keywords_only(self):
        self._check(self.schema)

    def test_fields_and_classes(self):
        doc = self.schema["$defs"]["document"]["properties"]
        self.assertEqual(tuple(doc["testimony_class"]["enum"]), TESTIMONY_CLASSES)
        self.assertLessEqual({"independent_testifiers", "machine_hints"}, set(self.schema["properties"]))
        for d in load_example("clean_corpus.json")["documents"]:
            self.assertLessEqual(set(d), set(doc))


class ReadmeExamplesRun(unittest.TestCase):
    def test_summary_line_of_the_example_manifest_under_strict(self):
        with open(README, "r", encoding="utf-8") as fh:
            text = fh.read()
        manifest = re.search(r"```json\n(.*?)```", text, re.S).group(1)
        with tempfile.TemporaryDirectory(prefix="corpuslint_") as folder:
            path = os.path.join(folder, "manifest.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(manifest)
            r = run_cli("lint", "--strict", path)
        self.assertEqual(r.returncode, 2)
        self.assertIn("\n" + r.stderr.decode("ascii").strip() + "\n", text)

    def test_lint_clean_corpus(self):
        r = run_cli("lint", example("clean_corpus.json"))
        self.assertEqual(r.returncode, 0)

    def test_lint_broken_corpus(self):
        r = run_cli("lint", example("broken_corpus.json"))
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
