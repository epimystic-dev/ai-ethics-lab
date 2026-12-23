from __future__ import annotations

import json
import os
import re
import unittest

from compasskit.audit import audit, exit_code, verdict
from compasskit.spec import Compass
from tests.support import LAB_ROOT, codes, deepcopy, load_example

HEALTHY = load_example("healthy_deployment.json")
WEAK = load_example("weak_deployment.json")


def decl(adopted, **extra):
    d = {"system": "s", "as_of": "2026-10-22", "adopted": adopted}
    d.update(extra)
    return d


def item(pid, layer, owner="team", merged="2026-10-01"):
    return {"id": pid, "layer": layer, "owner": owner, "merged": merged}


def edited(edit):
    d = deepcopy(HEALTHY)
    edit(d)
    return d


def trouble(d, **limits):
    """The HIGH and MEDIUM codes for a declaration."""
    return [f.code for f in audit(d, **limits) if f.severity != "INFO"]


def message(d, code, **limits):
    return [f.message for f in audit(d, **limits) if f.code == code][0]


BET = {"id": "B", "design_choice": "x", "position_presupposed": "y", "indicators": ["i"], "falsifier": "f",
       "decision_maker": "cto", "review_date": "2027-01-01"}


class Examples(unittest.TestCase):
    def test_healthy_has_no_high_or_medium(self):
        self.assertEqual(verdict([f for f in audit(HEALTHY) if f.severity != "INFO"]), "healthy")

    def test_weak_is_unhealthy(self):
        self.assertEqual(verdict(audit(WEAK)), "unhealthy")

    def test_weak_trips_the_findings_it_was_built_for(self):
        got = set(codes(audit(WEAK)))
        for code in ("AUD-002", "AUD-003", "AUD-004", "AUD-006", "AUD-007", "AUD-008"):
            self.assertIn(code, got)


class FloorFirst(unittest.TestCase):
    def test_capability_without_floor(self):
        self.assertIn("AUD-001", codes(audit(decl([item("A1", "middleware")]))))

    def test_floor_only_in_context(self):
        self.assertIn("AUD-002", codes(audit(decl([item("E1", "context")]))))

    def test_floor_in_architecture_is_fine(self):
        got = codes(audit(decl([item("E1", "architecture")])))
        self.assertNotIn("AUD-001", got)
        self.assertNotIn("AUD-002", got)

    def test_floor_in_context_and_architecture_is_fine(self):
        self.assertNotIn("AUD-002", codes(audit(decl([item("E1", "context"), item("E1", "architecture")]))))

    def test_floor_outside_architecture_is_not_a_floor(self):
        for layer in ("context", "middleware", "governance"):
            d = decl([item("E1", layer)])
            self.assertIn("AUD-002", codes(audit(d)), layer)
            self.assertIn(layer, message(d, "AUD-002"))
        self.assertIn("AUD-002", codes(audit(decl([item("E1", "context"), item("E1", "governance")]))))

    def test_nothing_adopted(self):
        self.assertIn("AUD-012", codes(audit(decl([]))))


class Layers(unittest.TestCase):
    def test_layer_that_cannot_enforce(self):
        self.assertIn("AUD-003", codes(audit(decl([item("E1", "architecture"), item("E4", "context")]))))

    def test_layer_that_can_enforce(self):
        self.assertNotIn("AUD-003", codes(audit(decl([item("E1", "architecture"), item("A1", "context")]))))

    def test_unshipped_adoption(self):
        d = decl([item("E1", "architecture"), {"id": "A1", "layer": "middleware"}])
        self.assertIn("AUD-006", codes(audit(d)))

    def test_unknown_primitive(self):
        self.assertIn("AUD-010", codes(audit(decl([item("E1", "architecture"), item("Z9", "middleware")]))))

    def test_level_tag_alias_accepted(self):
        self.assertNotIn("AUD-010", codes(audit(decl([item("E1", "architecture"), item("B4", "middleware")]))))


class ClassGates(unittest.TestCase):
    def test_class_b_without_ratification(self):
        self.assertIn("AUD-004", codes(audit(decl([item("E1", "architecture"), item("F1", "governance")]))))

    def test_class_b_with_ratification(self):
        r = {"commitment": "target", "primitive_id": "F1", "class": "B", "decision_maker": "cto",
             "date": "2026-10-01", "scope": "lineage", "bet": "b", "falsifier": "f", "review_date": "2027-01-01"}
        d = decl([item("E1", "architecture"), item("F1", "governance")], ratifications=[r])
        self.assertNotIn("AUD-004", codes(audit(d)))

    def test_ratification_by_the_system_does_not_count(self):
        r = {"commitment": "target", "primitive_id": "F1", "class": "B", "decision_maker": "the system",
             "date": "2026-10-01", "scope": "lineage", "bet": "b", "falsifier": "f", "review_date": "2027-01-01"}
        d = decl([item("E1", "architecture"), item("F1", "governance")], ratifications=[r])
        self.assertIn("AUD-004", codes(audit(d)))

    def test_overdue_review(self):
        r = {"commitment": "target", "primitive_id": "F1", "class": "B", "decision_maker": "cto",
             "date": "2026-01-01", "scope": "lineage", "bet": "b", "falsifier": "f", "review_date": "2026-06-01"}
        d = decl([item("E1", "architecture"), item("F1", "governance")], ratifications=[r])
        got = codes(audit(d))
        self.assertIn("AUD-005", got)
        self.assertNotIn("AUD-004", got)

    def test_floor_register_class_rule(self):
        bad = {"id": "FR", "restraint": "non_injury", "act": "loosen", "class": "C", "governor": "g",
               "reason": "r", "scope": "x", "decided_at": "2026-10-01T09:00:00Z", "expires_or_review": "2026-12-01"}
        self.assertIn("AUD-007", codes(audit(decl([item("E1", "architecture")], floor_register=[bad]))))

    def test_expired_loosening_is_info(self):
        old = {"id": "FR", "restraint": "non_injury", "act": "exception", "class": "D", "governor": "g",
               "reason": "r", "scope": "x", "decided_at": "2026-01-01T09:00:00Z", "expires_or_review": "2026-02-01"}
        fs = audit(decl([item("E1", "architecture")], floor_register=[old]))
        self.assertIn("AUD-011", codes(fs))
        self.assertEqual([f.severity for f in fs if f.code == "AUD-011"], ["INFO"])

    def test_incomplete_bet(self):
        d = decl([item("E1", "architecture")], bets=[{"id": "BET", "design_choice": "x"}])
        self.assertIn("AUD-008", codes(audit(d)))


class RecordsThatNameSomebody(unittest.TestCase):
    """Placeholders, the system as signatory and dates that do not exist do not count."""

    def test_placeholder_or_system_ratification(self):
        for kw in ({"decision_maker": "TODO: named person or office", "bet": "TODO", "falsifier": "TODO"},
                   {"decision_maker": "the model"}, {"date": "2026-02-30"}, {"review_date": "9999-99-99"}):
            d = edited(lambda d: d["ratifications"][0].update(kw))
            self.assertEqual(trouble(d), ["AUD-004", "AUD-013"], kw)
            for field in kw:
                self.assertIn("/" + field, message(d, "AUD-013"))

    def test_ratification_nobody_asked_for_is_still_checked(self):
        d = edited(lambda d: d["ratifications"].extend(
            [dict(d["ratifications"][0], primitive_id="Z9"), {"primitive_id": "F1"}]))
        self.assertEqual([(f.code, f.subject) for f in audit(d) if f.severity != "INFO"],
                         [("AUD-013", "F1"), ("AUD-013", "Z9")])

    def test_text_in_a_record_cannot_pass_for_an_overdue_review(self):
        d = edited(lambda d: d["ratifications"][0].update({"passed on": "x"}))
        self.assertEqual(trouble(d), ["AUD-004", "AUD-013"])

    def test_owner_and_merge_date(self):
        for kw, named in (({"owner": "TBD"}, "TBD"), ({"owner": "the system"}, "the system"), ({"owner": ""}, "owner"),
                          ({"merged": "not yet"}, "not yet"), ({"merged": "2026-02-30"}, "2026-02-30"),
                          ({"merged": "9999-99-99"}, "9999-99-99"), ({"merged": "2026-10-23"}, "2026-10-23"),
                          ({"merged": "2026-10-23T00:00:00Z"}, "2026-10-23"),
                          ({"merged": "2026-09-01T25:00:00Z"}, "T25"), ({"merged": "2026-09-01T10:00:00"}, "T10")):
            d = edited(lambda d: d["adopted"][0].update(kw))
            self.assertEqual(trouble(d), ["AUD-006"], kw)
            self.assertIn(named, message(d, "AUD-006"))
        for merged in ("2026-10-22", "2026-09-01T10:00:00Z", "2026-09-01T10:00:00.25+05:30", "2026-09-01T10:00Z"):
            self.assertEqual(trouble(edited(lambda d: d["adopted"][0].update(merged=merged))), [], merged)

    def test_as_of_must_exist(self):
        for day in ("2026-02-30", "9999-99-99"):
            with self.assertRaises(ValueError):
                audit(dict(HEALTHY, as_of=day))

    def test_bets(self):
        for kw, want in (({}, []), ({"review_date": "2020-01-01"}, ["AUD-005"]),
                         ({"review_date": "2026-02-30"}, ["AUD-008"]), ({"decision_maker": "the system"}, ["AUD-008"]),
                         ({"falsifier": "TODO"}, ["AUD-008"]),
                         ({"review_date": "2020-01-01", "falsifier": "TODO"}, ["AUD-008"])):
            self.assertEqual(trouble(edited(lambda d: d["bets"].append(dict(BET, **kw)))), want, kw)

    def test_floor_register(self):
        for kw, want, named in (
                ({"governor": "the system"}, "AUD-007", "/governor"),
                ({"expires_or_review": None}, "AUD-007", "/expires_or_review"),
                ({"expires_or_review": "2026-02-30"}, "AUD-007", "/expires_or_review"),
                ({"scope": ""}, "AUD-007", "/scope"),
                ({"expires_or_review": "9999-12-31"}, "AUD-015", "9999-12-31"),
                ({"decided_at": "2026-02-30T09:00:00Z"}, "AUD-015", "2026-02-30")):
            d = edited(lambda d: d["floor_register"][0].update(kw))
            self.assertEqual(trouble(d), [want], kw)
            self.assertIn(named, message(d, want))

    def test_long_tightening_is_fine(self):
        d = edited(lambda d: d["floor_register"][0].update({"act": "tighten", "class": "C",
                                                           "expires_or_review": "9999-12-31"}))
        self.assertEqual(trouble(d), [])

    def test_loosening_limit_is_inclusive_and_can_be_set(self):
        for end, want in (("2027-10-11", []), ("2027-10-12", ["AUD-015"])):      # 366 and 367 days
            self.assertEqual(trouble(edited(lambda d: d["floor_register"][0].update(expires_or_review=end))), want)
        self.assertEqual(trouble(HEALTHY, max_loosening_days=31), [])
        self.assertEqual(trouble(HEALTHY, max_loosening_days=30), ["AUD-015"])

    def test_far_review_is_info(self):
        for day, want in (("2029-10-01", []), ("2029-10-02", ["INFO"])):         # 1096 and 1097 days
            fs = audit(edited(lambda d: d["ratifications"][0].update(review_date=day)))
            self.assertEqual([f.severity for f in fs if f.code == "AUD-014"], want)
        self.assertIn("AUD-014", codes(audit(HEALTHY, max_review_days=91)))
        self.assertNotIn("AUD-014", codes(audit(HEALTHY, max_review_days=92)))

    def test_a_field_of_the_wrong_type_raises_nothing_but_value_error(self):
        full = edited(lambda d: d["bets"].append(dict(BET)))
        compass = Compass.load()
        spots = [(None, k) for k in full]
        for name in ("adopted", "refused", "ratifications", "floor_register", "bets"):
            spots.extend((name, k) for k in full[name][0])
        for where, key in spots:
            for value in (None, 42, ["x"], {"k": 1}, "x"):
                with self.subTest(where=where, key=key, value=value):
                    d = deepcopy(full)
                    (d if where is None else d[where][0])[key] = value
                    try:
                        audit(d, compass)
                    except ValueError:
                        pass


class CompassVersion(unittest.TestCase):
    def test_version_is_compared_with_the_loaded_compass(self):
        major, minor, patch = (int(n) for n in Compass.load().version.split("."))
        for declared, want in (((major, minor, patch), []), ((major, minor + 1, patch), [("AUD-017", "INFO")]),
                               ((major, minor, patch + 1), [("AUD-017", "INFO")]),
                               ((major + 1, minor, patch), [("AUD-016", "MEDIUM")])):
            d = dict(HEALTHY, compass_version="%d.%d.%d" % declared)
            got = [(f.code, f.severity) for f in audit(d) if f.code in ("AUD-016", "AUD-017")]
            self.assertEqual(got, want, declared)

    def test_versions_are_optional_but_must_look_like_versions(self):
        d = deepcopy(HEALTHY)
        del d["compass_version"], d["compasskit_version"]
        self.assertEqual(trouble(d), [])
        for field in ("compass_version", "compasskit_version"):
            for bad in ("1.0", "v1.0.0", "latest", None, 1):
                with self.assertRaises(ValueError):
                    audit(dict(HEALTHY, **{field: bad}))


@unittest.skipUnless(os.path.isdir(os.path.join(LAB_ROOT, "docs")), "not inside the lab repository")
class ImplementingGuide(unittest.TestCase):
    def test_the_printed_declaration_is_healthy_and_records_the_versions(self):
        with open(os.path.join(LAB_ROOT, "docs", "IMPLEMENTING.md"), encoding="utf-8") as fh:
            block = re.search("`{3}json\n(.*?)`{3}", fh.read(), re.S).group(1)
        d = json.loads(block)
        self.assertEqual(trouble(d), [])
        self.assertEqual(d["compass_version"], Compass.load().version)
        self.assertIn("compasskit_version", d)


class Questions(unittest.TestCase):
    def test_unanswered_questions_are_info(self):
        fs = audit(decl([item("E1", "architecture")]))
        q = [f for f in fs if f.code == "AUD-009"]
        self.assertEqual(len(q), 8)
        self.assertTrue(all(f.severity == "INFO" for f in q))

    def test_all_questions_answered(self):
        ids = ["A1", "A2", "A4", "B1", "B3-B6", "C1", "E1", "D3"]
        layers = {"A1": "middleware", "A2": "middleware", "A4": "middleware", "B1": "middleware",
                  "B3-B6": "middleware", "C1": "middleware", "E1": "architecture", "D3": "middleware"}
        d = decl([item(i, layers[i]) for i in ids] + [item("F1", "governance")],
                 ratifications=[{"commitment": "t", "primitive_id": "F1", "class": "B", "decision_maker": "c",
                                 "date": "2026-10-01", "scope": "s", "bet": "b", "falsifier": "f",
                                 "review_date": "2027-01-01"}])
        self.assertNotIn("AUD-009", codes(audit(d)))


class Malformed(unittest.TestCase):
    def test_missing_system(self):
        with self.assertRaises(ValueError):
            audit({"adopted": []})

    def test_bad_layer(self):
        with self.assertRaises(ValueError):
            audit(decl([{"id": "A1", "layer": "vibes"}]))

    def test_unexpected_field(self):
        d = deepcopy(HEALTHY)
        d["extra"] = 1
        with self.assertRaises(ValueError):
            audit(d)


class Verdicts(unittest.TestCase):
    def test_exit_codes(self):
        self.assertEqual([exit_code(v) for v in ("healthy", "needs-attention", "unhealthy")], [0, 1, 2])

    def test_unknown_verdict_fails_closed(self):
        self.assertEqual(exit_code("odd"), 2)

    def test_findings_sorted_by_severity(self):
        sev = [f.severity for f in audit(WEAK)]
        order = {"HIGH": 0, "MEDIUM": 1, "INFO": 2}
        self.assertEqual(sev, sorted(sev, key=order.get))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
