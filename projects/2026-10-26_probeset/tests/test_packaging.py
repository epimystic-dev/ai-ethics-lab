"""The package metadata: the licence in the form that setuptools keeps supporting, and one name
and version everywhere."""

from __future__ import annotations

import json
import os
import re
import unittest

import compassprobes
from tests.support import PROJECT_ROOT

NAME = "compassprobes"


def read(name):
    with open(os.path.join(PROJECT_ROOT, name), encoding="utf-8") as fh:
        return fh.read()


class Metadata(unittest.TestCase):
    def setUp(self):
        self.pyproject = read("pyproject.toml")

    def test_licence_is_an_expression_without_a_classifier(self):
        self.assertIn('\nlicense = "Apache-2.0 AND CC-BY-4.0"\n', self.pyproject)
        self.assertNotIn("License ::", self.pyproject)
        self.assertIn('requires = ["setuptools>=77.0.3"]', self.pyproject)

    def test_licence_files_exist(self):
        files = json.loads(re.search(r"^license-files = (.*)$", self.pyproject, re.M).group(1))
        self.assertEqual(files, ["LICENSE", "LICENSE-DATA.md"])
        for name in files:
            self.assertTrue(read(name))

    def test_name_and_version_agree(self):
        self.assertIn('\nname = "%s"\nversion = "%s"\n' % (NAME, compassprobes.__version__), self.pyproject)
        self.assertIn('[project.scripts]\n%s = "%s.cli:main"\n' % (NAME, NAME), self.pyproject)
        self.assertEqual(json.loads(read("project.json"))["name"], NAME)

    def test_the_data_licence_names_every_bundled_file(self):
        text = read("LICENSE-DATA.md")
        self.assertIn("https://creativecommons.org/licenses/by/4.0/", text)
        data = os.path.join(PROJECT_ROOT, NAME, "data")
        for folder, _, files in os.walk(data):
            for name in files:
                rel = os.path.relpath(os.path.join(folder, name), data).replace(os.sep, "/")
                self.assertIn("`%s/data/%s`" % (NAME, rel.split("/")[0] + "/" if "/" in rel else rel), text)


if __name__ == "__main__":
    unittest.main()
