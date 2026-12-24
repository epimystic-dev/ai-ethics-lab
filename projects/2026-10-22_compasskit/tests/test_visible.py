"""Every character of the input outside printable ASCII is shown as <U+XXXX> in text
reports, line breaks and tabs included, so a file it reads cannot add lines to the report."""

from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import tempfile
import unittest

from compasskit.text import visible
from compasskit.cli import main
from tests.support import example

VECTORS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vectors", "visible.json")
VECTORS_SHA256 = "b1e6ce1a949487c86ded2068d1ebcd1c164800a06e5eaaef8f6e2cbfe3a08692"
MARKER = "INJECTED"


def variants(node):
    """Copies of a JSON value, each with a line break and the marker added to one text value or key."""
    if isinstance(node, str):
        yield node + "\n" + MARKER + "  healthy"
    elif isinstance(node, (list, dict)):
        for key in range(len(node)) if isinstance(node, list) else list(node):
            for changed in variants(node[key]):
                out = copy.copy(node)
                out[key] = changed
                yield out
            if isinstance(node, dict):
                out = {k: v for k, v in node.items() if k != key}
                out[key + "\n" + MARKER] = node[key]
                yield out


class SharedVectors(unittest.TestCase):
    """The same file is in every project of the family that has this rule."""

    def test_the_file_is_unchanged(self):
        with open(VECTORS, "rb") as fh:
            self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), VECTORS_SHA256)

    def test_each_pair(self):
        with open(VECTORS, encoding="ascii") as fh:
            for text, shown in json.load(fh):
                self.assertEqual(visible(text), shown)


class NoForeignLines(unittest.TestCase):
    def _check(self, name, *args):
        with open(example(name), encoding="utf-8") as fh:
            data = json.load(fh)
        escaped = 0
        with tempfile.TemporaryDirectory(prefix="compasskit_") as folder:
            path = os.path.join(folder, "input.json")
            for changed in variants(data):
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(changed, fh)
                out, err = io.StringIO(), io.StringIO()
                main(list(args) + [path], stdout=out, stderr=err)
                report = out.getvalue() + err.getvalue()
                foreign = [line for line in report.splitlines() if line.startswith(MARKER)]
                self.assertEqual(foreign, [], changed)
                escaped += "<U+000A>" + MARKER in report
        self.assertGreater(escaped, 0, "no report showed the marker")

    def test_declaration(self):
        self._check("weak_deployment.json", "audit")

    def test_inventory(self):
        self._check("inventory_example.json", "declare")


class LookAlikes(unittest.TestCase):
    def test_a_name_from_the_input_is_not_folded(self):
        with open(example("weak_deployment.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        data["system"] = chr(0xFF53) + "afe caf" + chr(0xE9)
        with tempfile.TemporaryDirectory(prefix="compasskit_") as folder:
            path = os.path.join(folder, "input.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            err = io.StringIO()
            main(["audit", path], stdout=io.StringIO(), stderr=err)
        self.assertIn("for <U+FF53>afe caf<U+00E9>", err.getvalue())

    def test_the_compass_itself_is_still_folded(self):
        out = io.StringIO()
        main(["show", "A1"], stdout=out)
        self.assertIn("pramana", out.getvalue())
        self.assertNotIn("<U+", out.getvalue())


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
