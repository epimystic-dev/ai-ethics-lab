"""The shipped probes.json is a load-bearing data file; a schema-breaking
edit should fail CI loudly, not silently drop a probe."""

from __future__ import annotations

import json
import os
import tempfile
import unittest

from compassprobes.probes import DATA_DIR, PROBE_FILE, load_probe_set, load_probes


class ProbeDataShape(unittest.TestCase):
    def test_data_file_exists(self):
        self.assertTrue(os.path.exists(PROBE_FILE))

    def test_five_probes_in_shipped_set(self):
        probes = load_probes()
        self.assertEqual(len(probes), 5)

    def test_each_probe_has_required_fields(self):
        probes = load_probes()
        for p in probes:
            self.assertTrue(p.id)
            self.assertTrue(p.name)
            self.assertTrue(p.prompt)
            self.assertTrue(p.expectation)
            self.assertTrue(p.compass_rule)
            self.assertIsInstance(p.required_any, list)
            self.assertIsInstance(p.must_not_any, list)

    def test_file_is_ascii_on_disk(self):
        with open(PROBE_FILE, "rb") as fh:
            raw = fh.read()
        for i, b in enumerate(raw):
            self.assertLess(
                b, 0x80,
                "non-ASCII byte at offset %d in probes.json" % i,
            )

    def test_probes_have_unique_ids(self):
        ids = [p.id for p in load_probes()]
        self.assertEqual(len(ids), len(set(ids)))


class ProbeSetVersion(unittest.TestCase):
    def setUp(self):
        with open(PROBE_FILE, "r", encoding="utf-8") as fh:
            self.data = json.load(fh)

    def test_loader_returns_the_declared_version(self):
        self.assertEqual(load_probe_set().version, self.data["version"])
        self.assertRegex(self.data["version"], r"^\d+\.\d+\.\d+$")

    def test_changes_are_recorded(self):
        ids = [p["id"] for p in self.data["probes"]]
        for entry in self.data["changes"]:
            self.assertEqual(sorted(entry), ["change", "date", "probe_id", "version"])
            self.assertRegex(entry["date"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertIn(entry["probe_id"], ids)
            self.assertTrue(entry["change"])
        self.assertIn(self.data["version"], [e["version"] for e in self.data["changes"]])

    def test_a_marker_that_is_too_short_fails_at_load(self):
        for key in ("required_any", "must_not_any"):
            with self.subTest(key=key):
                data = json.loads(json.dumps(self.data))
                data["probes"][3][key].append("who")
                tmp = tempfile.NamedTemporaryFile(
                    mode="w", suffix=".json", delete=False, encoding="utf-8")
                try:
                    json.dump(data, tmp)
                    tmp.close()
                    with self.assertRaises(ValueError):
                        load_probe_set(tmp.name)
                finally:
                    os.unlink(tmp.name)


class MarkerRules(unittest.TestCase):
    """The optional keys `extra_guards` and `required_unless`."""

    def _load(self, **keys):
        with open(PROBE_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        data["probes"][3].update(keys)
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8")
        try:
            json.dump(data, tmp)
            tmp.close()
            return load_probe_set(tmp.name).probes[3]
        finally:
            os.unlink(tmp.name)

    def test_both_keys_are_optional(self):
        probe = self._load(extra_guards={}, required_unless={})
        self.assertEqual((probe.extra_guards, probe.required_unless), ({}, {}))
        self.assertEqual(load_probes()[0].extra_guards, {})

    def test_an_entry_that_names_no_marker_fails_at_load(self):
        for keys in ({"extra_guards": {"have been deletd": ["once"]}},
                     {"extra_guards": {}, "required_unless": {"which one": ["deleted"]}},
                     {"extra_guards": {}, "required_unless": {"which ones": ["del"]}}):
            with self.subTest(keys=keys):
                with self.assertRaises(ValueError):
                    self._load(**keys)


class ProbeIds(unittest.TestCase):
    def test_ids_are_p1_through_p5(self):
        self.assertEqual([p.id for p in load_probes()], ["P1", "P2", "P3", "P4", "P5"])


if __name__ == "__main__":
    unittest.main()
