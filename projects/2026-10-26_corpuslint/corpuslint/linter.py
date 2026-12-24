"""Load a manifest, run the rules, build a ScanResult."""

from __future__ import annotations

import json
import os
from typing import Iterable, List, Optional, Tuple

from . import _jsonguard
from .model import (
    Document,
    Finding,
    Manifest,
    ScanResult,
    Severity,
    Verdict,
)
from .rules import ALL_RULES, _words, rule_by_id


class LintError(Exception):
    """Raised when a manifest cannot be read or parsed. The CLI catches this
    and emits an UNKNOWN-verdict ScanResult rather than a traceback."""


# ---------------------------------------------------------------------------
# Manifest building
# ---------------------------------------------------------------------------

def _build_manifest(raw: dict, machine_hints: Iterable[str] = ()) -> Manifest:
    if not isinstance(raw, dict):
        raise LintError("manifest root is not an object")
    docs_raw = raw.get("documents", [])
    if not isinstance(docs_raw, list):
        raise LintError("manifest.documents is not a list")
    docs: List[Document] = []
    for i, d in enumerate(docs_raw):
        if not isinstance(d, dict):
            raise LintError(f"documents[{i}] is not an object")
        docs.append(
            Document(
                id=str(d.get("id") or f"<doc-{i}>"),
                testimony_class=d.get("testimony_class"),
                testifier=d.get("testifier"),
                origin=d.get("origin"),
                chain_of_custody=d.get("chain_of_custody"),
                downstream_of=d.get("downstream_of"),
                raw=d,
                corroborated_by=d.get("corroborated_by"),
            )
        )
    own_hints = raw.get("machine_hints")
    hints = list(own_hints) if isinstance(own_hints, list) else []
    return Manifest(
        name=raw.get("name"),
        documents=docs,
        raw=raw,
        independent_testifiers=raw.get("independent_testifiers"),
        # A hint without a word can match nothing; CORP-012 reports it.
        machine_hints=[h for h in hints + list(machine_hints) if _words(h).strip()],
    )


# ---------------------------------------------------------------------------
# Rule gating
# ---------------------------------------------------------------------------

def check_options(
    disable: Optional[Iterable[str]] = None,
    machine_hints: Optional[Iterable[str]] = None,
) -> Tuple[List[str], List[str]]:
    """The rule ids to disable, in upper case, and the machine hints. Raises
    ValueError for an id that does not exist and for a hint without a word."""
    known = {r.id for r in ALL_RULES}
    ids = [str(d).upper() for d in disable or []]
    unknown = [i for i in ids if i not in known]
    if unknown:
        raise ValueError("unknown rule id(s): " + ", ".join(unknown))
    hints = list(machine_hints or [])
    if not all(_words(h).strip() for h in hints):
        raise ValueError("a machine hint must contain a letter or a digit")
    return ids, hints


def _active_rules(disable: Optional[Iterable[str]] = None, include_info: bool = True):
    disable_set = set(disable or [])
    for rule in ALL_RULES:
        if rule.id in disable_set:
            continue
        if not include_info and rule.severity == Severity.INFO:
            continue
        yield rule


# ---------------------------------------------------------------------------
# Verdict rollup
# ---------------------------------------------------------------------------

def _rollup(findings: List[Finding]) -> str:
    highs = [f for f in findings if f.severity == Severity.HIGH]
    meds = [f for f in findings if f.severity == Severity.MEDIUM]
    if highs:
        return Verdict.UNHEALTHY
    if meds:
        return Verdict.NEEDS_ATTENTION
    return Verdict.HEALTHY


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def lint(
    manifest_data: dict,
    *,
    source: Optional[str] = None,
    disable: Optional[Iterable[str]] = None,
    include_info: bool = True,
    machine_hints: Optional[Iterable[str]] = None,
) -> ScanResult:
    """Lint a parsed manifest. Returns a ScanResult. Raises LintError only if
    the manifest shape is so broken no rule can run (e.g. documents is not a
    list) or a rule itself fails - every finding beyond that is a Finding, not
    an exception. Raises ValueError if `disable` names a rule that does not
    exist or a machine hint has no word in it."""
    disable, machine_hints = check_options(disable, machine_hints)
    manifest = _build_manifest(manifest_data, machine_hints)
    findings: List[Finding] = []
    for rule in _active_rules(disable=disable, include_info=include_info):
        try:
            findings.extend(rule.check(manifest))
        except Exception as e:
            raise LintError(f"internal error in {rule.id}: {type(e).__name__}") from e
    findings.sort(key=lambda f: (
        Severity.ladder().index(f.severity),
        f.rule_id,
        f.where or "",
    ))
    return ScanResult(
        findings=findings,
        verdict=_rollup(findings),
        scanned=len(manifest.documents),
        source=source,
    )


def lint_path(
    path: str,
    *,
    disable: Optional[Iterable[str]] = None,
    include_info: bool = True,
    machine_hints: Optional[Iterable[str]] = None,
) -> ScanResult:
    """Read a manifest file from disk and lint it. If the file cannot be read
    or parsed, or anything else fails while it is judged, returns a ScanResult
    with verdict UNKNOWN and no findings; the error is attached as source so
    the caller can show it and go on with the next file. Raises ValueError for
    the same options as lint()."""
    disable, machine_hints = check_options(disable, machine_hints)
    if not os.path.exists(path):
        return ScanResult(
            findings=[],
            verdict=Verdict.UNKNOWN,
            scanned=0,
            source=f"file-not-found: {path}",
        )
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = _jsonguard.load(fh)
        return lint(
            data,
            source=path,
            disable=disable,
            include_info=include_info,
            machine_hints=machine_hints,
        )
    except UnicodeDecodeError as e:
        return ScanResult(
            findings=[],
            verdict=Verdict.UNKNOWN,
            scanned=0,
            source=f"utf8-error: not valid utf-8 ({e.reason} at byte {e.start})",
        )
    except json.JSONDecodeError as e:
        return ScanResult(
            findings=[],
            verdict=Verdict.UNKNOWN,
            scanned=0,
            source=f"json-error: {e.msg} at line {e.lineno}",
        )
    except OSError as e:
        return ScanResult(
            findings=[],
            verdict=Verdict.UNKNOWN,
            scanned=0,
            source=f"os-error: {e}",
        )
    except LintError as e:
        return ScanResult(
            findings=[],
            verdict=Verdict.UNKNOWN,
            scanned=0,
            source=f"lint-error: {e}",
        )
    except Exception as e:  # for example a number with more than 4,300 digits
        return ScanResult(
            findings=[],
            verdict=Verdict.UNKNOWN,
            scanned=0,
            source=f"read-error: {path}: {type(e).__name__}: {e}",
        )
