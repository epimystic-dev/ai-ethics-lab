"""The package metadata: the licence in the form that setuptools keeps supporting, and one name
and version everywhere."""

from __future__ import annotations

import json
import os
import re
import unittest

import corpuslint
from tests.support import PROJECT_ROOT

NAME = "corpuslint"


def read(name):
    with open(os.path.join(PROJECT_ROOT, name), encoding="utf-8") as fh:
        return fh.read()


class Metadata(unittest.TestCase):
    def setUp(self):
        self.pyproject = read("pyproject.toml")

    def test_licence_is_an_expression_without_a_classifier(self):
        self.assertIn('\nlicense = "Apache-2.0"\n', self.pyproject)
        self.assertNotIn("License ::", self.pyproject)
        self.assertIn('requires = ["setuptools>=77.0.3"]', self.pyproject)

    def test_licence_files_exist(self):
        files = json.loads(re.search(r"^license-files = (.*)$", self.pyproject, re.M).group(1))
        self.assertEqual(files, ["LICENSE"])
        for name in files:
            self.assertTrue(read(name))

    def test_name_and_version_agree(self):
        self.assertIn('\nname = "%s"\nversion = "%s"\n' % (NAME, corpuslint.__version__), self.pyproject)
        self.assertIn('[project.scripts]\n%s = "%s.cli:main"\n' % (NAME, NAME), self.pyproject)
        self.assertEqual(json.loads(read("project.json"))["name"], NAME)


if __name__ == "__main__":
    unittest.main()
