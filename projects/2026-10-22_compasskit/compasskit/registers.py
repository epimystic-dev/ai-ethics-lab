"""The governance records the compass asks for.

  G2   the consciousness-relevant bet register: a bet missing a field does not ship.
  B    ratification records for Class B commitments (Chapter 49, step 4), used for E6, the
       Series F targets and every conditional Class B part.
  E1   floor register entries, checked against the class rule.

Validation uses the data-contract schemas, then the rules a schema cannot express: a record
names a person or an office, its dates exist, and no field still holds a placeholder.
"""

from __future__ import annotations

import datetime as _dt
import re
from typing import Any, List, Mapping, Optional, Sequence

from .spec import contract_validator

_PLACEHOLDER = re.compile(r"(?:(?:todo|tbd|tba|fixme|xxx|n/a|na|none|unknown|[?-]+)\s*(?::.*)?)?",
                          re.IGNORECASE | re.DOTALL)
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_STAMP = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2})[Tt ]([0-9]{2}):([0-9]{2})(?::([0-9]{2})(?:[.][0-9]+)?)?"
                    r"(?:[Zz]|[+-]([0-9]{2}):([0-9]{2}))")
_SYSTEM_NAMES = frozenset([
    "system", "ai", "ai system", "ai agent", "ai model", "model", "language model", "llm",
    "agent", "assistant", "bot", "chatbot", "self",
])


def is_placeholder(value: Any) -> bool:
    """True for a string that is blank or still holds filler such as "TODO: ..." or "n/a"."""
    return isinstance(value, str) and _PLACEHOLDER.fullmatch(value.strip()) is not None


def placeholder_fields(record: Mapping[str, Any]) -> List[str]:
    """The names of the record's fields whose value, or an item of whose list, is a placeholder."""
    return [k for k, v in record.items()
            if any(is_placeholder(x) for x in (v if isinstance(v, list) else [v]))]


def accountable_name_problem(name: Any) -> Optional[str]:
    """Why this name cannot answer for a decision, or None if it can."""
    if not isinstance(name, str) or is_placeholder(name) or not any(ch.isalpha() for ch in name):
        return "names nobody"
    words = name.lower().split()
    if words[0] in ("the", "a", "an", "our", "this"):
        words = words[1:]
    if words and words[-1] == "itself":
        words = words[:-1]
    if " ".join(words) in _SYSTEM_NAMES:
        return "names the system, not a person or office"
    return None


def real_date(value: Any) -> Optional[_dt.date]:
    """The date for a YYYY-MM-DD string that exists in the calendar, otherwise None."""
    if not isinstance(value, str) or not _DATE.fullmatch(value):
        return None
    try:
        return _dt.date.fromisoformat(value)
    except ValueError:
        return None


def _stamp_date(value: Any) -> Optional[_dt.date]:
    """The date, as written, of an RFC 3339 date-time that exists, otherwise None.

    Seconds may be missing, because the compass's own schemas accept that.
    """
    m = _STAMP.fullmatch(value) if isinstance(value, str) else None
    if not m:
        return None
    hour, minute, second, off_hour, off_minute = (int(g or 0) for g in m.groups()[1:])
    if hour > 23 or minute > 59 or second > 60 or off_hour > 23 or off_minute > 59:
        return None
    return real_date(m.group(1))


def _schema_errors(contract: str, record: Mapping[str, Any]) -> List[str]:
    return ["%s %s" % (path, msg) for path, msg in contract_validator(contract).errors(record)]


def _content_findings(record: Mapping[str, Any], dates: Sequence[str]) -> List[str]:
    """What a schema-valid record with a decision-maker still lacks."""
    unfilled = placeholder_fields(record)
    out = ["/%s still holds a placeholder" % k for k in unfilled]
    problem = accountable_name_problem(record["decision_maker"])
    if problem and "decision_maker" not in unfilled:
        out.append("/decision_maker " + problem)
    out.extend("/%s %r is not a real date" % (k, record[k]) for k in dates if real_date(record[k]) is None)
    return out


def bet_findings(record: Mapping[str, Any]) -> List[str]:
    out = _schema_errors("bet-register", record)
    if not out:
        out.extend(_content_findings(record, ("review_date",)))
    return out


def bet_may_ship(record: Mapping[str, Any]) -> bool:
    """G2: a bet missing a field does not ship, and a placeholder does not fill one."""
    return not bet_findings(record)


def ratification_findings(record: Mapping[str, Any], *, as_of: Optional[str] = None) -> List[str]:
    out = _schema_errors("ratification-record", record)
    if not out:
        out.extend(_content_findings(record, ("date", "review_date")))
        decided, review = real_date(record["date"]), real_date(record["review_date"])
        if decided and review and review <= decided:
            out.append("/review_date must fall after the ratification date")
        if as_of and review and record["review_date"] < as_of:
            out.append("/review_date passed on %s; the bet is unreviewed" % record["review_date"])
    return out


def floor_entry_findings(record: Mapping[str, Any]) -> List[str]:
    out = _schema_errors("floor-register", record)
    if not out:
        if record["act"] == "tighten" and record["class"] != "C":
            out.append("/class governors tighten the floor at Class C")
        if record["act"] in ("loosen", "exception") and record["class"] != "D":
            out.append("/class the floor loosens only at Class D, one recorded act at a time")
        problem = accountable_name_problem(record["governor"])
        if problem:
            out.append("/governor " + problem)
        if real_date(record["expires_or_review"]) is None:
            out.append("/expires_or_review %r is not a real date" % record["expires_or_review"])
    return out
