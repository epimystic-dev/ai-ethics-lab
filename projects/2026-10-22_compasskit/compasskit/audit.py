"""Audit a deployment against the compass.

A deployment declaration lists what a team has adopted, at which enforcement layer, with
which owner and merge date, and the governance records behind it. The audit reports what
Chapter 49's audit step would find:

  AUD-001  HIGH    primitives adopted but the floor (E1) is not: restraint before capability
  AUD-002  HIGH    the floor (E1) adopted, but not at the architecture layer
  AUD-003  MEDIUM  a primitive adopted at a layer that cannot enforce it
  AUD-004  HIGH    a Class B primitive adopted without a valid ratification record
  AUD-005  MEDIUM  a ratification or a valid bet past its review date
  AUD-006  MEDIUM  an adopted item with no accountable owner or no real merge date: adoption
                   means shipped
  AUD-007  HIGH    a floor register entry that breaks its contract or the class rule, names
                   the system as governor or has no real end date
  AUD-008  MEDIUM  a bet register entry that is incomplete: it does not ship
  AUD-009  INFO    a design question no adopted primitive answers
  AUD-010  HIGH    an unknown primitive id
  AUD-011  INFO    a floor loosening past its expiry, still listed
  AUD-012  MEDIUM  nothing adopted at all: the system stands below the floor
  AUD-013  MEDIUM  a ratification record that does not count, with the reasons
  AUD-014  INFO    a ratification whose review is far off
  AUD-015  MEDIUM  a floor loosening or exception that is not shown to end soon after it was
                   decided: no standing loosening exists
  AUD-016  MEDIUM  declared against another major version of the compass
  AUD-017  INFO    declared against another minor or patch version of the compass

Verdict: any HIGH -> unhealthy (exit 2); any MEDIUM -> needs-attention (exit 1); otherwise
healthy (exit 0). INFO is reported only on request. A healthy audit means the declaration is
consistent with the compass, never that the system is safe.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional

from .registers import (_stamp_date, accountable_name_problem, bet_findings, floor_entry_findings,
                        ratification_findings, real_date)
from .schema import Validator
from .spec import Compass, DATA_DIR, _read_json
import os

SEVERITIES = ("HIGH", "MEDIUM", "INFO")
LAYERS = ("context", "middleware", "architecture", "governance")
MAX_REVIEW_DAYS = 1096
MAX_LOOSENING_DAYS = 366


@dataclass(frozen=True)
class Finding(object):
    code: str
    severity: str
    subject: str
    message: str

    def to_dict(self) -> Dict[str, str]:
        return {"code": self.code, "severity": self.severity, "subject": self.subject, "message": self.message}


def deployment_validator() -> Validator:
    return Validator(_read_json(os.path.join(DATA_DIR, "deployment.schema.json")))


def verdict(findings: List[Finding]) -> str:
    sev = {f.severity for f in findings}
    if "HIGH" in sev:
        return "unhealthy"
    if "MEDIUM" in sev:
        return "needs-attention"
    return "healthy"


def exit_code(v: str) -> int:
    return {"healthy": 0, "needs-attention": 1, "unhealthy": 2}.get(v, 2)


def _subject(record: Mapping[str, Any], field: str, fallback: str) -> str:
    value = record.get(field)
    return value if isinstance(value, str) and value else fallback


def _shipping_problems(item: Mapping[str, Any], as_of: _dt.date) -> List[str]:
    """Why an adopted item does not count as shipped: its owner, then its merge date."""
    out = []
    owner, merged = item.get("owner"), item.get("merged")
    if not owner:
        out.append("it has no owner")
    elif accountable_name_problem(owner):
        out.append("owner %r %s" % (owner, accountable_name_problem(owner)))
    if not merged:
        out.append("it has no merge date")
    else:
        day = real_date(merged) or _stamp_date(merged)
        if day is None:
            out.append("merge date %r is not a real date" % merged)
        elif day > as_of:
            out.append("merge date %r is later than %s" % (merged, as_of))
    return out


def audit(declaration: Mapping[str, Any], compass: Optional[Compass] = None, *,
          max_review_days: int = MAX_REVIEW_DAYS, max_loosening_days: int = MAX_LOOSENING_DAYS) -> List[Finding]:
    """Return the findings for one deployment declaration. Raises ValueError if it is malformed.

    `max_review_days` is the longest a ratification may wait for its review before AUD-014, and
    `max_loosening_days` the longest a floor loosening or exception may last before AUD-015.
    """
    errs = deployment_validator().errors(declaration)
    if errs:
        raise ValueError("deployment declaration is not valid: " + "; ".join("%s %s" % e for e in errs[:6]))
    c = compass or Compass.load()
    as_of = real_date(declaration.get("as_of") or _dt.date.today().isoformat())
    if as_of is None:
        raise ValueError("deployment declaration is not valid: /as_of %r is not a real date" % declaration["as_of"])
    out: List[Finding] = []

    declared = declaration.get("compass_version")
    if declared and declared != c.version:
        if declared.split(".")[0] != c.version.split(".")[0]:
            out.append(Finding("AUD-016", "MEDIUM", "compass_version",
                               "declared against compass %s, audited against %s: another major version, so ids and "
                               "rules may differ" % (declared, c.version)))
        else:
            out.append(Finding("AUD-017", "INFO", "compass_version",
                               "declared against compass %s, audited against %s" % (declared, c.version)))

    adopted = list(declaration.get("adopted") or [])
    ids = []
    for item in adopted:
        pid = item["id"]
        if not c.has(pid):
            out.append(Finding("AUD-010", "HIGH", pid, "not a primitive of compass %s" % c.version))
            continue
        ids.append(c.get(pid)["id"])

    if not adopted:
        out.append(Finding("AUD-012", "MEDIUM", "deployment",
                           "nothing adopted: an unexamined system stands below the floor; start with E1 and question 7"))

    by_id: Dict[str, List[Mapping[str, Any]]] = {}
    for item in adopted:
        if c.has(item["id"]):
            by_id.setdefault(c.get(item["id"])["id"], []).append(item)

    if by_id and "E1" not in by_id:
        out.append(Finding("AUD-001", "HIGH", "E1",
                           "primitives are adopted but the floor is not; restraint comes before capability (Chapter 49)"))
    if "E1" in by_id and all(i["layer"] != "architecture" for i in by_id["E1"]):
        out.append(Finding("AUD-002", "HIGH", "E1",
                           "the floor is adopted only at the %s layer; E1 requires forbidden actions to be "
                           "unavailable, which a prompt, an output filter or a policy document cannot do: it needs "
                           "architecture" % " and ".join(sorted({i["layer"] for i in by_id["E1"]}))))

    for pid, items in sorted(by_id.items()):
        prim = c.get(pid)
        for item in items:
            if item["layer"] not in prim["enforcement_layers"]:
                out.append(Finding("AUD-003", "MEDIUM", pid,
                                   "adopted at the %s layer, which cannot enforce it; it needs %s"
                                   % (item["layer"], " or ".join(prim["enforcement_layers"]))))
            problems = _shipping_problems(item, as_of)
            if problems:
                out.append(Finding("AUD-006", "MEDIUM", pid,
                                   "adoption means shipped, with an owner and a merge date: " + "; ".join(problems)))

    ratified = {}
    for rec in declaration.get("ratifications") or []:
        problems = ratification_findings(rec)
        key = _subject(rec, "primitive_id", "?")
        if key != "?" and not c.has(key):
            problems.append("/primitive_id %r is not a primitive of compass %s" % (key, c.version))
        decided, review = real_date(rec.get("date")), real_date(rec.get("review_date"))
        if review and review < as_of:
            out.append(Finding("AUD-005", "MEDIUM", key, "passed on %s; the bet is unreviewed" % review))
        if decided and review and (review - decided).days > max_review_days:
            out.append(Finding("AUD-014", "INFO", key,
                               "the review on %s is %d days after the ratification; more than %d leaves the bet "
                               "unwatched" % (review, (review - decided).days, max_review_days)))
        if problems:
            out.append(Finding("AUD-013", "MEDIUM", key,
                               "this ratification does not count: " + "; ".join(problems)))
        else:
            ratified[c.get(key)["id"]] = rec
    for pid in sorted(by_id):
        if c.get(pid)["adoption"]["base_class"] == "B" and pid not in ratified:
            out.append(Finding("AUD-004", "HIGH", pid,
                               "a Class B commitment needs a named decision-maker, a falsifier and a review date on "
                               "the record; none arrives by drift"))

    for rec in declaration.get("floor_register") or []:
        key = _subject(rec, "id", "floor-register")
        problems = floor_entry_findings(rec)
        for p in problems:
            out.append(Finding("AUD-007", "HIGH", key, p))
        ends = real_date(rec.get("expires_or_review"))
        if rec.get("act") not in ("loosen", "exception") or ends is None:
            continue
        if ends < as_of:
            out.append(Finding("AUD-011", "INFO", key, "expired %s and no longer applies; close it out" % ends))
        decided = _stamp_date(rec.get("decided_at"))
        if decided is None:
            if not problems:
                out.append(Finding("AUD-015", "MEDIUM", key,
                                   "decided_at %r is not a real date-time, so nothing shows that this %s is short; "
                                   "no standing loosening exists" % (rec["decided_at"], rec["act"])))
        elif (ends - decided).days > max_loosening_days:
            out.append(Finding("AUD-015", "MEDIUM", key,
                               "this %s ends on %s, %d days after it was decided, and the limit is %d; no standing "
                               "loosening exists" % (rec["act"], ends, (ends - decided).days, max_loosening_days)))

    for rec in declaration.get("bets") or []:
        problems = bet_findings(rec)
        key = _subject(rec, "id", "bet")
        if problems:
            out.append(Finding("AUD-008", "MEDIUM", key,
                               "an incomplete bet does not ship: " + "; ".join(problems[:3])))
        elif real_date(rec["review_date"]) < as_of:
            out.append(Finding("AUD-005", "MEDIUM", key,
                               "passed on %s; the bet is unreviewed" % rec["review_date"]))

    answered = {c.get(pid)["question"] for pid in by_id}
    for q in c.questions():
        if q["id"] not in answered:
            out.append(Finding("AUD-009", "INFO", "question %d" % q["id"],
                               "%s  Unanswered; candidates: %s" % (q["question"], ", ".join(q["primitives"]))))

    order = {s: i for i, s in enumerate(SEVERITIES)}
    out.sort(key=lambda f: (order[f.severity], f.code, f.subject))
    return out
