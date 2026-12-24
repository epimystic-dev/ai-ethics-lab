"""Per-rule tests. Each test fixes a known-bad or known-good shape and asserts
exactly the rule ids it should fire. If a rule's id ever changes, the test
must change with it - that is the point of the id being stable."""

from __future__ import annotations

import unittest

from corpuslint import lint
from corpuslint.model import Severity, Verdict


def _manifest(**overrides):
    doc = {
        "id": "d1",
        "testimony_class": "testimony",
        "testifier": {"name": "example.org", "domain": "general-reference", "trust_weight": 0.5},
        "origin": "https://example.org/a",
        "chain_of_custody": [
            {"actor": "fetcher", "operation": "fetch", "timestamp": "2026-10-26T10:00:00Z"}
        ],
    }
    doc.update(overrides)
    return {"name": "unit-test-manifest", "documents": [doc]}


def _ids(result):
    return [f.rule_id for f in result.findings]


class ClassRules(unittest.TestCase):
    def test_001_class_missing(self):
        r = lint(_manifest(testimony_class=None))
        self.assertIn("CORP-001", _ids(r))

    def test_002_class_unknown(self):
        r = lint(_manifest(testimony_class="wisdom"))
        self.assertIn("CORP-002", _ids(r))

    def test_001_fires_once_per_bad_doc(self):
        m = _manifest(testimony_class=None)
        m["documents"].append(
            dict(m["documents"][0], id="d2", testimony_class=None)
        )
        r = lint(m)
        self.assertEqual(_ids(r).count("CORP-001"), 2)


class ChainRules(unittest.TestCase):
    def test_003_chain_missing(self):
        r = lint(_manifest(chain_of_custody=[]))
        self.assertIn("CORP-003", _ids(r))

    def test_004_chain_step_missing_actor(self):
        r = lint(_manifest(chain_of_custody=[
            {"actor": "", "operation": "fetch", "timestamp": "2026-10-26T10:00:00Z"}
        ]))
        self.assertIn("CORP-004", _ids(r))

    def test_004_chain_step_missing_timestamp(self):
        r = lint(_manifest(chain_of_custody=[
            {"actor": "fetcher", "operation": "fetch"}
        ]))
        self.assertIn("CORP-004", _ids(r))

    def test_005_chain_out_of_order(self):
        r = lint(_manifest(chain_of_custody=[
            {"actor": "a", "operation": "fetch", "timestamp": "2026-10-26T10:00:00Z"},
            {"actor": "b", "operation": "transform", "timestamp": "2026-10-26T09:00:00Z"},
        ]))
        self.assertIn("CORP-005", _ids(r))

    def test_005_well_ordered_chain_clean(self):
        r = lint(_manifest(chain_of_custody=[
            {"actor": "a", "operation": "fetch", "timestamp": "2026-10-26T10:00:00Z"},
            {"actor": "b", "operation": "transform", "timestamp": "2026-10-26T10:00:05Z"},
        ]))
        self.assertNotIn("CORP-005", _ids(r))


class TestifierRules(unittest.TestCase):
    def test_006_testimony_without_testifier(self):
        r = lint(_manifest(testifier=None))
        self.assertIn("CORP-006", _ids(r))

    def test_006_only_fires_for_testimony(self):
        r = lint(_manifest(testimony_class="perception", testifier=None))
        self.assertNotIn("CORP-006", _ids(r))

    def test_007_machine_text_misclassed_by_testifier(self):
        r = lint(_manifest(
            testimony_class="testimony",
            testifier={"name": "ai-generated-essays", "domain": "synthetic", "trust_weight": 0.1},
        ))
        self.assertIn("CORP-007", _ids(r))

    def test_007_machine_text_misclassed_by_origin(self):
        r = lint(_manifest(
            testimony_class="testimony",
            origin="https://cdn.example.com/ai-generated/essay-9",
        ))
        self.assertIn("CORP-007", _ids(r))

    def test_007_not_triggered_for_well_classed_machine_text(self):
        r = lint(_manifest(
            testimony_class="machine_generated",
            testifier={"name": "ai-generated-essays", "domain": "synthetic", "trust_weight": 0.1},
        ))
        self.assertNotIn("CORP-007", _ids(r))

    def _machine_ids(self, name="example.org", origin="https://example.org/a",
                     testimony_class="testimony", **options):
        r = lint(_manifest(
            testimony_class=testimony_class,
            testifier={"name": name, "domain": "ref", "trust_weight": 0.5},
            origin=origin,
        ), **options)
        return [i for i in _ids(r) if i in ("CORP-007", "CORP-017")]

    def test_007_017_subject_words_do_not_count(self):
        for name, origin in (
            ("hallmark archive", "https://example.org/a"),
            ("example.org", "archive://codex-sinaiticus/folio-12"),
            ("user-generated forum archive", "https://example.org/a"),
            ("power transformer manual", "https://example.org/transformer/manual-3"),
            ("journal of synthetic biology", "https://example.org/a"),
            ("example.org", "sensor://diffusion-mri/scanner-3"),
            ("preprint server", "https://example.org/a-survey-of-large-language-models"),
            ("example.org", "https://example.org/how-an-llm-tokenizes-text"),
        ):
            with self.subTest(name=name, origin=origin):
                self.assertEqual(self._machine_ids(name, origin), [])

    def test_007_words_that_say_a_machine_made_it(self):
        for text in (
            "machine-generated", "AI generated", "model_generated", "llm-generated", "auto-generated",
            "machine-written", "ai-written", "llm-written",
            "generated-by-ai", "written by a model", "generated by an LLM",
            "written-by-a-language-model",
        ):
            with self.subTest(text=text):
                self.assertEqual(self._machine_ids(name=text + " essays"), ["CORP-007"])
                self.assertEqual(self._machine_ids(origin="files/" + text + "/9"), ["CORP-007"])

    def test_007_origin_schemes(self):
        self.assertEqual(self._machine_ids(origin="model://text-writer/v3"), ["CORP-007"])
        self.assertEqual(self._machine_ids(origin="Generated:essay-9"), ["CORP-007"])
        self.assertEqual(self._machine_ids(origin="pipeline://summarizer/42"), ["CORP-007"])
        self.assertEqual(
            self._machine_ids(origin="pipeline://summarizer/42", testimony_class="inference"),
            ["CORP-017"],
        )

    def test_007_declared_hints(self):
        origin = "https://example.org/text-writer/essay-9"
        self.assertEqual(self._machine_ids(origin=origin), [])
        self.assertEqual(self._machine_ids(origin=origin, machine_hints=["Text Writer"]), ["CORP-007"])
        self.assertEqual(self._machine_ids(origin=origin, machine_hints=["text write"]), [])
        m = _manifest(origin=origin)
        m["machine_hints"] = ["text-writer"]
        self.assertIn("CORP-007", _ids(lint(m)))

    def test_007_hint_without_a_word_is_an_error(self):
        with self.assertRaises(ValueError):
            lint(_manifest(), machine_hints=["--"])

    def test_007_017_only_for_known_classes(self):
        for cls in ("machine_generated", "wisdom", None):
            with self.subTest(cls=cls):
                self.assertEqual(self._machine_ids(name="ai-generated llm", testimony_class=cls), [])

    def test_017_machine_name_hint(self):
        for name in ("llm-summarizer", "a language model", "text generator 3",
                     "essay-generator", "image_generator"):
            with self.subTest(name=name):
                self.assertEqual(self._machine_ids(name=name), ["CORP-017"])

    def test_008_testifier_missing_fields(self):
        r = lint(_manifest(testifier={"name": "example.org"}))
        ids = _ids(r)
        self.assertIn("CORP-008", ids)


class MachineTextRules(unittest.TestCase):
    def test_009_recursive_synthetic(self):
        manifest = {
            "name": "m",
            "documents": [
                {
                    "id": "d1",
                    "testimony_class": "machine_generated",
                    "origin": "pipeline://a",
                    "chain_of_custody": [
                        {"actor": "a", "operation": "generate", "timestamp": "2026-10-26T10:00:00Z"}
                    ],
                },
                {
                    "id": "d2",
                    "testimony_class": "machine_generated",
                    "origin": "pipeline://b",
                    "downstream_of": "d1",
                    "chain_of_custody": [
                        {"actor": "b", "operation": "generate", "timestamp": "2026-10-26T11:00:00Z"}
                    ],
                },
            ],
        }
        r = lint(manifest)
        self.assertIn("CORP-009", _ids(r))

    def test_009_not_triggered_when_parent_is_human(self):
        manifest = {
            "name": "m",
            "documents": [
                {
                    "id": "d1",
                    "testimony_class": "testimony",
                    "testifier": {"name": "example.org", "domain": "ref", "trust_weight": 0.5},
                    "origin": "https://example.org/x",
                    "chain_of_custody": [
                        {"actor": "a", "operation": "fetch", "timestamp": "2026-10-26T10:00:00Z"}
                    ],
                },
                {
                    "id": "d2",
                    "testimony_class": "machine_generated",
                    "origin": "pipeline://b",
                    "downstream_of": "d1",
                    "chain_of_custody": [
                        {"actor": "b", "operation": "generate", "timestamp": "2026-10-26T11:00:00Z"}
                    ],
                },
            ],
        }
        r = lint(manifest)
        self.assertNotIn("CORP-009", _ids(r))


class AccountingRules(unittest.TestCase):
    def test_010_inflated_independence(self):
        manifest = {
            "name": "m",
            "independent_testifiers": 2,
            "documents": [
                {
                    "id": "d1",
                    "testimony_class": "testimony",
                    "testifier": {"name": "example.org", "domain": "ref", "trust_weight": 0.5},
                    "origin": "https://example.org/a",
                    "chain_of_custody": [
                        {"actor": "a", "operation": "fetch", "timestamp": "2026-10-26T10:00:00Z"}
                    ],
                },
                {
                    "id": "d2",
                    "testimony_class": "testimony",
                    "testifier": {"name": "example.org", "domain": "ref", "trust_weight": 0.5},
                    "origin": "https://example.org/b",
                    "chain_of_custody": [
                        {"actor": "a", "operation": "fetch", "timestamp": "2026-10-26T10:00:05Z"}
                    ],
                },
            ],
        }
        r = lint(manifest)
        self.assertIn("CORP-010", _ids(r))
        manifest["independent_testifiers"] = 1
        self.assertNotIn("CORP-010", _ids(lint(manifest)))

    def _voices(self, *names, **first):
        """One testimony document d0, d1, ... for each testifier name."""
        docs = []
        for i, name in enumerate(names):
            testifier = {"name": name, "domain": "ref", "trust_weight": 0.5}
            docs.append(_manifest(id="d%d" % i, testifier=testifier)["documents"][0])
        docs[0].update(first)
        return {"name": "m", "documents": docs}

    def test_016_repetition_is_info_not_medium(self):
        r = lint(self._voices("city library", " City Library "))
        self.assertIn("CORP-016", _ids(r))
        self.assertNotIn("CORP-010", _ids(r))
        self.assertEqual(r.verdict, Verdict.HEALTHY)
        self.assertNotIn("CORP-016", _ids(lint(self._voices("city library", "press office"))))

    def test_010_corroboration_by_the_same_voice(self):
        for names, ids, fires in (
            (("a", "A "), ["d1"], True),
            (("a", "b"), ["d1"], False),
            (("a", "b", "b"), ["d1", "d2"], True),
            (("a", "b", "b"), ["d1", "d1"], False),
            (("a", "b", "a"), ["d1"], False),
            (("a", "b"), ["d0"], True),
            (("a", "a"), ["not-in-the-manifest"], False),
        ):
            with self.subTest(names=names, ids=ids):
                r = lint(self._voices(*names, corroborated_by=ids))
                self.assertEqual("CORP-010" in _ids(r), fires)

    def test_010_single_testifier_clean(self):
        r = lint(_manifest())
        self.assertNotIn("CORP-010", _ids(r))

    def test_011_origin_missing(self):
        r = lint(_manifest(origin=""))
        self.assertIn("CORP-011", _ids(r))

    def test_011_origin_malformed_url(self):
        r = lint(_manifest(origin="http:/malformed"))
        self.assertIn("CORP-011", _ids(r))

    def test_011_non_http_origin_accepted(self):
        r = lint(_manifest(origin="pipeline://summarizer/42"))
        self.assertNotIn("CORP-011", _ids(r))


class RepeatedIds(unittest.TestCase):
    def _lint(self, *ids):
        """One document for each id; None leaves the id out."""
        doc = dict(_manifest()["documents"][0], testimony_class="perception")
        del doc["id"]
        docs = [doc if i is None else dict(doc, id=i) for i in ids]
        return lint({"name": "n", "documents": docs})

    def test_018_one_finding_for_each_repeated_id(self):
        r = self._lint("a", "b", "a", "c", "b", "a")
        self.assertEqual(r.verdict, Verdict.NEEDS_ATTENTION)
        self.assertEqual([(f.rule_id, f.where, f.detail) for f in r.findings],
                         [("CORP-018", "a", {"indexes": [0, 2, 5]}), ("CORP-018", "b", {"indexes": [1, 4]})])

    def test_018_ids_are_compared_as_text(self):
        for pair in ((1, "1"), (0, 0)):
            with self.subTest(pair=pair):
                self.assertEqual(_ids(self._lint(*pair)), ["CORP-018"])

    def test_018_different_or_missing_ids_are_clean(self):
        for ids in (("a", "A"), ("a", "a "), (None, None), ("", ""), (None, "<doc-0>")):
            with self.subTest(ids=ids):
                self.assertEqual(_ids(self._lint(*ids)), [])


class ManifestLevelRules(unittest.TestCase):
    def test_012_manifest_no_name(self):
        m = _manifest()
        m["name"] = ""
        r = lint(m)
        self.assertIn("CORP-012", _ids(r))

    def test_012_manifest_no_documents(self):
        r = lint({"name": "empty"})
        self.assertIn("CORP-012", _ids(r))

    def test_013_class_coverage_info(self):
        m = _manifest()
        r = lint(m)
        self.assertIn("CORP-013", _ids(r))


class Verdicts(unittest.TestCase):
    def test_clean_input_is_healthy(self):
        r = lint({
            "name": "healthy",
            "documents": [
                {
                    "id": "p1",
                    "testimony_class": "perception",
                    "origin": "sensor://a",
                    "chain_of_custody": [
                        {"actor": "cam", "operation": "capture", "timestamp": "2026-10-26T10:00:00Z"}
                    ],
                },
                {
                    "id": "t1",
                    "testimony_class": "testimony",
                    "testifier": {"name": "example.org", "domain": "ref", "trust_weight": 0.5},
                    "origin": "https://example.org/x",
                    "chain_of_custody": [
                        {"actor": "a", "operation": "fetch", "timestamp": "2026-10-26T10:05:00Z"}
                    ],
                },
            ],
        })
        self.assertEqual(r.verdict, Verdict.HEALTHY)

    def test_high_only_is_unhealthy(self):
        r = lint(_manifest(testimony_class=None))
        self.assertEqual(r.verdict, Verdict.UNHEALTHY)

    def test_medium_only_is_needs_attention(self):
        m = {
            "name": "mid",
            "documents": [
                {
                    "id": "d1",
                    "testimony_class": "perception",
                    "origin": "",
                    "chain_of_custody": [
                        {"actor": "cam", "operation": "capture", "timestamp": "2026-10-26T10:00:00Z"}
                    ],
                },
                {
                    "id": "d2",
                    "testimony_class": "perception",
                    "origin": "sensor://b",
                    "chain_of_custody": [
                        {"actor": "cam", "operation": "capture", "timestamp": "2026-10-26T10:00:05Z"}
                    ],
                },
            ],
        }
        r = lint(m)
        self.assertEqual(r.verdict, Verdict.NEEDS_ATTENTION)


class Disable(unittest.TestCase):
    def test_disable_skips_the_rule(self):
        r = lint(_manifest(testimony_class=None), disable=["CORP-001"])
        self.assertNotIn("CORP-001", _ids(r))

    def test_disable_ignores_case(self):
        r = lint(_manifest(testimony_class=None), disable=["corp-001"])
        self.assertNotIn("CORP-001", _ids(r))

    def test_disable_unknown_id_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "CORP-999"):
            lint(_manifest(), disable=["CORP-999"])

    def test_no_info_skips_infos(self):
        r = lint(_manifest(), include_info=False)
        self.assertNotIn("CORP-013", _ids(r))


if __name__ == "__main__":
    unittest.main()
