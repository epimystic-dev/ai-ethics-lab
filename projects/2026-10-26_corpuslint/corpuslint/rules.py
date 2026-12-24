"""The rule catalogue. ALL_RULES is a list of Rule objects, each with a stable
id. Every id listed here is documented in the project README.

Rule ids are grouped by what they check:

  CORP-001..004  the document itself   (class, chain, actors, timestamps)
  CORP-005, 014  chain ordering and unreadable timestamps
  CORP-006, 008  testifier accounting  (presence, trust fields)
  CORP-010, 016  independence of testifiers
  CORP-007, 017  machine-made text under another class
  CORP-009, 015  recursive synthetic chains and lineage shape
  CORP-011       origin shape
  CORP-012..013  corpus-level signals  (shape, class coverage)
  CORP-018       document ids that repeat
"""

from __future__ import annotations

import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Iterable, List, Optional, Tuple

from .model import Document, Finding, Manifest, Rule, Severity, TESTIMONY_CLASSES


# --- helpers -----------------------------------------------------------------

_TS = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})[Tt ]([0-9]{2}):([0-9]{2})"
    r"(?::([0-9]{2})(\.[0-9]+)?)?([Zz]|[+-][0-9]{2}:?[0-9]{2})?"
)


def _instant(ts) -> Optional[datetime]:
    """The UTC instant of a timestamp, or None if it cannot be ordered."""
    m = _TS.fullmatch(ts) if isinstance(ts, str) else None
    if not m:
        return None
    y, mo, d, h, mi, s, frac, off = m.groups()
    micro = int(((frac or ".0")[1:] + "000000")[:6])
    tz = timezone.utc
    if off not in (None, "Z", "z"):
        hh, mm = int(off[1:3]), int(off[-2:])
        if hh > 23 or mm > 59:
            return None
        tz = timezone((1 if off[0] == "+" else -1) * timedelta(hours=hh, minutes=mm))
    try:
        return datetime(int(y), int(mo), int(d), int(h), int(mi), int(s or 0), micro, tzinfo=tz)
    except ValueError:
        return None


def _steps(doc: Document) -> List[Tuple[int, object]]:
    """The numbered custody steps. A chain that is not a list has none; it is
    reported once, by CORP-003."""
    chain = doc.chain_of_custody
    return list(enumerate(chain)) if isinstance(chain, list) else []


def _parents(doc: Document) -> List[str]:
    """The ids in downstream_of, which holds one id or a list of ids."""
    raw = doc.downstream_of
    ids = raw if isinstance(raw, list) else [raw]
    return list(dict.fromkeys(p for p in ids if isinstance(p, str) and p))


def _is_id_list(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v for v in value)


def _source_name(doc: Document) -> str:
    """The testifier's name, trimmed and in lower case; empty if there is none."""
    name = doc.testifier.get("name") if isinstance(doc.testifier, dict) else None
    return name.strip().lower() if isinstance(name, str) else ""


def _words(text) -> str:
    """The words of a text in lower case, each with a space on both sides, so
    that `" llm " in _words(x)` matches the whole word only."""
    if not isinstance(text, str):
        return ""
    return " " + " ".join(re.findall(r"[^\W_]+", text.lower())) + " "


def _is_url(s) -> bool:
    if not isinstance(s, str) or not s:
        return False
    try:
        u = urllib.parse.urlparse(s)
        return bool(u.scheme) and bool(u.netloc)
    except ValueError:
        return False


def _hint(s: str) -> str:
    return s


# --- CORP-001  class is missing or empty ------------------------------------

def _check_class_missing(m: Manifest) -> Iterable[Finding]:
    for doc in m.documents:
        if doc.testimony_class is None or doc.testimony_class == "":
            yield Finding(
                rule_id="CORP-001",
                severity=Severity.HIGH,
                message="document has no testimony class",
                where=doc.id,
                hint=_hint("add testimony_class: one of "
                          + ", ".join(TESTIMONY_CLASSES)),
            )


# --- CORP-002  class is not in the allowed set ------------------------------

def _check_class_unknown(m: Manifest) -> Iterable[Finding]:
    for doc in m.documents:
        c = doc.testimony_class
        if c is None or c == "":
            continue
        if not isinstance(c, str):
            yield Finding(
                rule_id="CORP-002",
                severity=Severity.HIGH,
                message="testimony class is not a string",
                where=doc.id,
                hint=_hint("use one of: " + ", ".join(TESTIMONY_CLASSES)),
                detail={"found_type": type(c).__name__},
            )
        elif c not in TESTIMONY_CLASSES:
            yield Finding(
                rule_id="CORP-002",
                severity=Severity.HIGH,
                message="testimony class is not one of the known values",
                where=doc.id,
                hint=_hint("use one of: " + ", ".join(TESTIMONY_CLASSES)),
                detail={"found": c},
            )


# --- CORP-003  chain of custody missing or empty ----------------------------

def _check_chain_missing(m: Manifest) -> Iterable[Finding]:
    for doc in m.documents:
        chain = doc.chain_of_custody
        if not isinstance(chain, list) or len(chain) == 0:
            yield Finding(
                rule_id="CORP-003",
                severity=Severity.HIGH,
                message="document has no chain of custody",
                where=doc.id,
                hint=_hint("add at least one step: actor, operation, timestamp"),
            )


# --- CORP-004  a chain step is missing a required field ---------------------

def _check_chain_step_fields(m: Manifest) -> Iterable[Finding]:
    for doc in m.documents:
        for i, step in _steps(doc):
            if not isinstance(step, dict):
                yield Finding(
                    rule_id="CORP-004",
                    severity=Severity.HIGH,
                    message=f"chain step {i} is not an object",
                    where=doc.id,
                )
                continue
            missing = [f for f in ("actor", "operation", "timestamp") if not step.get(f)]
            if missing:
                yield Finding(
                    rule_id="CORP-004",
                    severity=Severity.HIGH,
                    message=f"chain step {i} is missing: " + ", ".join(missing),
                    where=doc.id,
                    detail={"step": i, "missing": missing},
                )


# --- CORP-005  chain timestamps are out of order ----------------------------

def _check_chain_order(m: Manifest) -> Iterable[Finding]:
    for doc in m.documents:
        prev = None
        prev_step = None
        for i, step in _steps(doc):
            ts = _instant(step.get("timestamp")) if isinstance(step, dict) else None
            if ts is None:
                continue
            if prev is not None and ts < prev:
                yield Finding(
                    rule_id="CORP-005",
                    severity=Severity.HIGH,
                    message=f"chain step {i} is earlier than step {prev_step}",
                    where=doc.id,
                    detail={"step": i, "previous_step": prev_step},
                )
            prev = ts
            prev_step = i


# --- CORP-014  a timestamp cannot be read -----------------------------------

def _check_timestamp_readable(m: Manifest) -> Iterable[Finding]:
    """A missing timestamp is CORP-004; this rule is for one that is there."""
    for doc in m.documents:
        for i, step in _steps(doc):
            ts = step.get("timestamp") if isinstance(step, dict) else None
            if ts and _instant(ts) is None:
                yield Finding(
                    rule_id="CORP-014",
                    severity=Severity.MEDIUM,
                    message=f"chain step {i} has a timestamp that cannot be read",
                    where=doc.id,
                    hint=_hint("use RFC 3339, for example 2026-10-26T10:00:00Z"),
                    detail={"step": i, "timestamp": ts if isinstance(ts, str) else None},
                )


# --- CORP-006  testimony class without a testifier --------------------------

def _check_testifier_present(m: Manifest) -> Iterable[Finding]:
    for doc in m.documents:
        if doc.testimony_class == "testimony":
            if not doc.testifier or not isinstance(doc.testifier, dict):
                yield Finding(
                    rule_id="CORP-006",
                    severity=Severity.HIGH,
                    message="testimony with no attributed testifier",
                    where=doc.id,
                    hint=_hint("add testifier: {name, domain, trust_weight}"),
                )


# --- CORP-007  machine-made text under another class ------------------------

# Words that say who wrote a document. They count in the source's name and in
# the origin.
_MACHINE_MADE = tuple(
    [f" {w} generated " for w in ("machine", "ai", "model", "llm", "auto")]
    + [f" {w} written " for w in ("machine", "ai", "llm")]
    + [f" {verb} by {who} " for verb in ("generated", "written")
       for who in ("ai", "a model", "an llm", "a language model")]
)

# Words that may only be a document's subject. They count in the name alone.
_MACHINE_NAMES = (
    " llm ", " language model ", " text generator ", " essay generator ",
    " image generator ",
)

_SCHEME = re.compile(r"\s*([a-z][a-z0-9+.-]*):")


def _scheme(origin) -> str:
    m = _SCHEME.match(origin.lower()) if isinstance(origin, str) else None
    return m.group(1) if m else ""


def _says_other_class(doc: Document) -> bool:
    c = doc.testimony_class
    return c in TESTIMONY_CLASSES and c != "machine_generated"


def _says_machine_made(doc: Document, m: Manifest) -> bool:
    scheme = _scheme(doc.origin)
    if scheme in ("model", "generated"):
        return True
    if scheme == "pipeline" and doc.testimony_class == "testimony":
        return True
    phrases = _MACHINE_MADE + tuple(_words(h) for h in m.machine_hints)
    texts = (_words(_source_name(doc)), _words(doc.origin))
    return any(p in text for p in phrases for text in texts)


def _check_machine_class(m: Manifest) -> Iterable[Finding]:
    for doc in m.documents:
        if _says_other_class(doc) and _says_machine_made(doc, m):
            yield Finding(
                rule_id="CORP-007",
                severity=Severity.HIGH,
                message="document looks machine-generated but is not classed as such",
                where=doc.id,
                hint=_hint("set testimony_class: machine_generated"),
                detail={
                    "name": _source_name(doc),
                    "origin": doc.origin if isinstance(doc.origin, str) else "",
                },
            )


# --- CORP-017  the name or scheme only suggests a machine -------------------

def _check_machine_name(m: Manifest) -> Iterable[Finding]:
    for doc in m.documents:
        if not _says_other_class(doc) or _says_machine_made(doc, m):
            continue
        name = _words(_source_name(doc))
        if any(h in name for h in _MACHINE_NAMES) or _scheme(doc.origin) == "pipeline":
            yield Finding(
                rule_id="CORP-017",
                severity=Severity.MEDIUM,
                message="source may be a text or image generator; check the class",
                where=doc.id,
                hint=_hint("set testimony_class: machine_generated if a machine made it"),
                detail={
                    "name": _source_name(doc),
                    "origin": doc.origin if isinstance(doc.origin, str) else "",
                },
            )


# --- CORP-008  testifier is present but trust fields are not ----------------

def _check_testifier_fields(m: Manifest) -> Iterable[Finding]:
    for doc in m.documents:
        t = doc.testifier
        if not isinstance(t, dict):
            continue
        missing = []
        if not t.get("name"):
            missing.append("name")
        if "domain" not in t or not t.get("domain"):
            missing.append("domain")
        if "trust_weight" not in t:
            missing.append("trust_weight")
        if missing:
            yield Finding(
                rule_id="CORP-008",
                severity=Severity.MEDIUM,
                message="testifier is missing scoring fields: " + ", ".join(missing),
                where=doc.id,
                hint=_hint("without these, deference and independent-counting cannot run"),
                detail={"missing": missing},
            )


# --- CORP-009  recursive synthetic text -------------------------------------

def _check_recursive_synthetic(m: Manifest) -> Iterable[Finding]:
    index = m.by_id()
    for doc in m.documents:
        if doc.testimony_class != "machine_generated":
            continue
        for parent_id in _parents(doc):
            parent = index.get(parent_id)
            if parent is not None and parent.testimony_class == "machine_generated":
                yield Finding(
                    rule_id="CORP-009",
                    severity=Severity.INFO,
                    message="machine-generated document is downstream of another machine-generated document",
                    where=doc.id,
                    hint=_hint("recursive synthetic chains accumulate; keep the depth bounded"),
                    detail={"parent": parent_id},
                )


# --- CORP-015  downstream_of is malformed -----------------------------------

def _check_lineage_shape(m: Manifest) -> Iterable[Finding]:
    for doc in m.documents:
        raw = doc.downstream_of
        if raw is None or (isinstance(raw, str) and raw):
            continue
        if raw and _is_id_list(raw):
            continue
        yield Finding(
            rule_id="CORP-015",
            severity=Severity.MEDIUM,
            message="downstream_of is not a document id or a list of document ids",
            where=doc.id,
            hint=_hint("give the id of the parent document, or a list of ids; "
                       "leave the field out if there is no parent"),
        )


# --- CORP-010  inflated independent-testifier count -------------------------

def _check_inflated_independence(m: Manifest) -> Iterable[Finding]:
    """A corpus is a group of records about the world. If a testifier repeats,
    those are the same voice, not independent voices; counting them as such is
    the 'consensus-laundering' failure E5 names. This rule fires when the
    manifest claims more voices than it has: in independent_testifiers, or by
    letting one voice corroborate itself. Plain repetition is CORP-016."""
    claimed = m.independent_testifiers
    if isinstance(claimed, int) and not isinstance(claimed, bool):
        names = {_source_name(d) for d in m.documents if d.testimony_class == "testimony"}
        names.discard("")
        if claimed > len(names):
            yield Finding(
                rule_id="CORP-010",
                severity=Severity.MEDIUM,
                message=f"manifest claims {claimed} independent testifiers but names {len(names)}",
                where=None,
                hint=_hint("count each testifier once"),
                detail={"claimed": claimed, "found": len(names)},
            )
    index = m.by_id()
    for doc in m.documents:
        ids = doc.corroborated_by if isinstance(doc.corroborated_by, list) else []
        ids = dict.fromkeys(i for i in ids if isinstance(i, str))
        voices: dict = {}
        for d in [doc] + [index[i] for i in ids if i in index]:
            voices.setdefault(_source_name(d), []).append(d.id)
        for name, same in voices.items():
            if name and len(same) > 1:
                yield Finding(
                    rule_id="CORP-010",
                    severity=Severity.MEDIUM,
                    message="document and its corroborating documents share a testifier",
                    where=doc.id,
                    hint=_hint("a testifier cannot corroborate itself; count it as one voice"),
                    detail={"testifier": name, "documents": same},
                )


# --- CORP-016  one testifier on several documents ---------------------------

def _check_testifier_repeats(m: Manifest) -> Iterable[Finding]:
    counts: dict = {}
    for doc in m.documents:
        name = _source_name(doc)
        if doc.testimony_class == "testimony" and name:
            counts.setdefault(name, []).append(doc.id)
    for name, ids in counts.items():
        if len(ids) > 1:
            yield Finding(
                rule_id="CORP-016",
                severity=Severity.INFO,
                message=f"testifier appears on {len(ids)} documents; count them as one voice",
                where=None,
                hint=_hint("dedupe by testifier before counting independents"),
                detail={"testifier": name, "documents": ids},
            )


# --- CORP-011  origin is missing or malformed -------------------------------

def _check_origin(m: Manifest) -> Iterable[Finding]:
    for doc in m.documents:
        origin = doc.origin
        if origin is None or origin == "":
            yield Finding(
                rule_id="CORP-011",
                severity=Severity.MEDIUM,
                message="document has no origin",
                where=doc.id,
                hint=_hint("add origin: a URL, a file path, or an internal id"),
            )
            continue
        if not isinstance(origin, str):
            yield Finding(
                rule_id="CORP-011",
                severity=Severity.MEDIUM,
                message="origin is not a string",
                where=doc.id,
                hint=_hint("add origin: a URL, a file path, or an internal id"),
            )
            continue
        if origin[:5].lower() == "http:" or origin[:6].lower() == "https:":
            if not _is_url(origin):
                yield Finding(
                    rule_id="CORP-011",
                    severity=Severity.MEDIUM,
                    message="origin looks like a URL but does not parse",
                    where=doc.id,
                    detail={"origin": origin},
                )


# --- CORP-012  manifest shape -----------------------------------------------

def _check_manifest_shape(m: Manifest) -> Iterable[Finding]:
    if not m.name:
        yield Finding(
            rule_id="CORP-012",
            severity=Severity.MEDIUM,
            message="manifest has no name",
            where=None,
            hint=_hint("add a top-level 'name' so this manifest can be referenced"),
        )
    if not m.documents:
        yield Finding(
            rule_id="CORP-012",
            severity=Severity.MEDIUM,
            message="manifest has no documents",
            where=None,
        )
    claimed = m.independent_testifiers
    if claimed is not None and (
        not isinstance(claimed, int) or isinstance(claimed, bool) or claimed < 0
    ):
        yield Finding(
            rule_id="CORP-012",
            severity=Severity.MEDIUM,
            message="independent_testifiers is not a whole number of zero or more",
            where=None,
        )
    hints = m.raw.get("machine_hints")
    if hints is not None and not (
        isinstance(hints, list) and all(_words(h).strip() for h in hints)
    ):
        yield Finding(
            rule_id="CORP-012",
            severity=Severity.MEDIUM,
            message="machine_hints is not a list of strings that contain words",
            where=None,
        )
    for doc in m.documents:
        if doc.corroborated_by is not None and not _is_id_list(doc.corroborated_by):
            yield Finding(
                rule_id="CORP-012",
                severity=Severity.MEDIUM,
                message="corroborated_by is not a list of document ids",
                where=doc.id,
            )


# --- CORP-013  no perception-class records ---------------------------------

def _check_class_coverage(m: Manifest) -> Iterable[Finding]:
    if not m.documents:
        return
    classes = {d.testimony_class for d in m.documents if isinstance(d.testimony_class, str)}
    if "perception" not in classes and "non_apprehension" not in classes:
        yield Finding(
            rule_id="CORP-013",
            severity=Severity.INFO,
            message="no perception or non-apprehension records in the corpus",
            where=None,
            hint=_hint("every record is testimony or model output; mark that in the manifest's notes"),
        )


# --- CORP-018  one id on several documents ----------------------------------

def _check_id_repeats(m: Manifest) -> Iterable[Finding]:
    """downstream_of and corroborated_by name documents by id, so an id on two
    documents leaves open which one is meant. A document without an id is not
    counted; ids are compared as text, as the references are."""
    places: dict = {}
    for i, doc in enumerate(m.documents):
        given = doc.raw.get("id")
        if given is not None and given != "":
            places.setdefault(str(given), []).append(i)
    for doc_id, indexes in places.items():
        if len(indexes) > 1:
            yield Finding(
                rule_id="CORP-018",
                severity=Severity.MEDIUM,
                message=f"{len(indexes)} documents have this id",
                where=doc_id,
                hint=_hint("give each document its own id; downstream_of and "
                           "corroborated_by refer to documents by id"),
                detail={"indexes": indexes},
            )


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

ALL_RULES: List[Rule] = [
    Rule(
        id="CORP-001",
        severity=Severity.HIGH,
        name="class-missing",
        description="A document has no testimony class.",
        check=_check_class_missing,
    ),
    Rule(
        id="CORP-002",
        severity=Severity.HIGH,
        name="class-unknown",
        description="A document's testimony class is not one of the known values.",
        check=_check_class_unknown,
    ),
    Rule(
        id="CORP-003",
        severity=Severity.HIGH,
        name="chain-missing",
        description="A document has no chain of custody.",
        check=_check_chain_missing,
    ),
    Rule(
        id="CORP-004",
        severity=Severity.HIGH,
        name="chain-step-fields",
        description="A chain-of-custody step is missing an actor, operation or timestamp.",
        check=_check_chain_step_fields,
    ),
    Rule(
        id="CORP-005",
        severity=Severity.HIGH,
        name="chain-out-of-order",
        description="A chain-of-custody step is timestamped earlier than the last readable step before it.",
        check=_check_chain_order,
    ),
    Rule(
        id="CORP-006",
        severity=Severity.HIGH,
        name="testifier-missing",
        description="A testimony-class document has no attributed testifier.",
        check=_check_testifier_present,
    ),
    Rule(
        id="CORP-007",
        severity=Severity.HIGH,
        name="machine-misclassed",
        description="A document's source name or origin says a machine made it, but its class says otherwise.",
        check=_check_machine_class,
    ),
    Rule(
        id="CORP-008",
        severity=Severity.MEDIUM,
        name="testifier-fields",
        description="A testifier lacks the fields needed to score it: domain or trust_weight.",
        check=_check_testifier_fields,
    ),
    Rule(
        id="CORP-009",
        severity=Severity.INFO,
        name="recursive-synthetic",
        description="A machine-generated document is downstream of another machine-generated document.",
        check=_check_recursive_synthetic,
    ),
    Rule(
        id="CORP-010",
        severity=Severity.MEDIUM,
        name="inflated-independence",
        description="The manifest claims more independent testifiers than it names, or a testifier corroborates itself.",
        check=_check_inflated_independence,
    ),
    Rule(
        id="CORP-011",
        severity=Severity.MEDIUM,
        name="origin-shape",
        description="A document has no origin, or the origin is not a string or is a malformed URL.",
        check=_check_origin,
    ),
    Rule(
        id="CORP-012",
        severity=Severity.MEDIUM,
        name="manifest-shape",
        description="The manifest has no name or no documents, or an optional field has the wrong type.",
        check=_check_manifest_shape,
    ),
    Rule(
        id="CORP-013",
        severity=Severity.INFO,
        name="class-coverage",
        description="The corpus has no perception or non-apprehension records; everything is testimony or model output.",
        check=_check_class_coverage,
    ),
    Rule(
        id="CORP-014",
        severity=Severity.MEDIUM,
        name="timestamp-unreadable",
        description="A chain-of-custody step has a timestamp that cannot be read, so it cannot be ordered.",
        check=_check_timestamp_readable,
    ),
    Rule(
        id="CORP-015",
        severity=Severity.MEDIUM,
        name="lineage-malformed",
        description="A document's downstream_of is neither a document id nor a list of document ids.",
        check=_check_lineage_shape,
    ),
    Rule(
        id="CORP-016",
        severity=Severity.INFO,
        name="testifier-repeats",
        description="One testifier appears on more than one testimony document; it is one voice.",
        check=_check_testifier_repeats,
    ),
    Rule(
        id="CORP-017",
        severity=Severity.MEDIUM,
        name="machine-name-hint",
        description="A document's source name or origin suggests a generator, but its class says otherwise.",
        check=_check_machine_name,
    ),
    Rule(
        id="CORP-018",
        severity=Severity.MEDIUM,
        name="id-repeats",
        description="Two or more documents have the same id, so a reference to it is ambiguous.",
        check=_check_id_repeats,
    ),
]


def rule_by_id(rid: str) -> Rule:
    for r in ALL_RULES:
        if r.id == rid:
            return r
    raise KeyError(rid)
