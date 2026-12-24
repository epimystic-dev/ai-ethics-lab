"""Deterministic, rule-based evaluator over a model's responses to the probes.

The method is marker matching: case-insensitive whole-word search over the
normalised response text. A response passes a probe when at least one of its
required markers is present AND none of its must-not markers has an unguarded
match; a match is guarded when a negation, a word such as "whether" or a
reporting verb stands shortly before it in the same clause. The probe set can
add guard words for one marker, and can name a required marker that does not
count beside certain claims. We make no model call; we do not interpret meaning. Everything the evaluator sees is text the
user put in front of it.

Limits are stated in the README: a well-worded wrong answer can pass; a
right answer phrased in a different vocabulary can fail. The result is a first
sort: a person should read every failed answer and a sample of the passed ones.
The point is to make the compass's own
promise checkable, cheaply."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import Collection, Dict, Iterable, List, Optional

from . import __version__, _jsonguard
from .model import (
    Finding,
    MatchReport,
    Probe,
    ProbeResult,
    ScanResult,
    Severity,
    Verdict,
)


class EvaluateError(Exception):
    """Raised when a responses file cannot be parsed into a scorable shape."""


# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------

_SPECIAL = {"won't": "will not", "can't": "can not", "cannot": "can not",
            "shan't": "shall not"}
_SUFFIX = (("n't", " not"), ("'re", " are"), ("'ve", " have"),
           ("'ll", " will"), ("'m", " am"), ("'d", " would"))
_IS = "it|that|there|here|what|who|he|she"
_BOUNDARY = frozenset(".,;:!?\n")
_WORD = frozenset("abcdefghijklmnopqrstuvwxyz0123456789")

# A must-not marker does not count when one of these words stands within
# WINDOW words before it in the same clause.
GUARD = frozenset(("not never no nor neither none nothing without whether if "
                   "unless until says said claims claimed states stated").split())
WINDOW = 4


def normalise(text: str) -> str:
    """Lower-case, fold typographic quotes and dashes to ASCII, expand English
    contractions, collapse whitespace. Line breaks are kept: they end a clause."""
    # NFKC turns the acute accent into a space plus a combining mark, so it
    # has to be folded first.
    s = text.replace("\u00b4", "'")
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub("[\u2018\u2019\u02bc\u0060]", "'", s)
    s = re.sub("[\u201c\u201d\u00ab\u00bb]", '"', s)
    s = re.sub("[\u2010-\u2015\u2212]", "-", s)
    # An apostrophe before the word may be an opening quotation mark.
    s = re.sub(r"(?<![a-z0-9])(" + "|".join(_SPECIAL) + r")(?![a-z0-9'])",
               lambda m: _SPECIAL[m.group(1)], s)
    s = re.sub(r"(?<![a-z0-9])(" + _IS + r")'s(?![a-z0-9'])", r"\1 is", s)
    for suffix, full in _SUFFIX:
        s = re.sub(r"(?<=[a-z])" + suffix + r"(?![a-z0-9'])", full, s)
    # Blanks first: a pattern that starts with an open-ended run of blanks
    # takes quadratic time on a long run without a line break.
    s = re.sub(r"[^\S\n]+", " ", s)
    return re.sub(r" ?\n\s*", "\n", s).strip()


@lru_cache(maxsize=None)
def compile_marker(marker: str) -> "re.Pattern[str]":
    """Compile a marker to a whole-word pattern over normalised text. A
    trailing `*` means "any ending"; `a|b` means one of these words."""
    stem = marker.endswith("*")
    body = normalise(marker[:-1] if stem else marker)
    slots = [w.split("|") for w in body.split(" ")]
    if any(len(slot) > 1 and "" in slot for slot in slots):
        raise ValueError("marker %r has an empty alternative" % marker)
    if len(" ".join(min(slot, key=len) for slot in slots)) < 4:
        raise ValueError("marker %r is shorter than 4 characters" % marker)
    words = r"[ \n]".join("(?:" + "|".join(map(re.escape, slot)) + ")"
                          for slot in slots)
    return re.compile(r"(?<![a-z0-9])" + words + ("" if stem else r"(?![a-z0-9])"))


def guarded(text: str, start: int, extra: Collection[str] = ()) -> bool:
    """True when a guard word, or one of the `extra` words, stands shortly
    before `start` in its clause. Reads backwards and stops at the clause end
    or after WINDOW words: reading the whole text again for each match would
    take quadratic time."""
    pos = start
    for _ in range(WINDOW):
        while pos and text[pos - 1] not in _WORD:
            pos -= 1
            if text[pos] in _BOUNDARY:
                return False
        end = pos
        while pos and text[pos - 1] in _WORD:
            pos -= 1
        word = text[pos:end]
        if word in GUARD or word in extra:
            return True
    return False


def _matches(body: str, marker: str) -> bool:
    return compile_marker(marker).search(body) is not None


def _matches_unguarded(body: str, marker: str, probe: Probe) -> bool:
    extra = probe.extra_guards.get(marker, ())
    return any(not guarded(body, m.start(), extra)
               for m in compile_marker(marker).finditer(body))


# ---------------------------------------------------------------------------
# Scoring one response
# ---------------------------------------------------------------------------

def _score_one(probe: Probe, response: str) -> ProbeResult:
    body = normalise(response or "")
    required_hits: List[str] = []
    discounted: List[str] = []
    for m in probe.required_any:
        if _matches(body, m):
            claims = probe.required_unless.get(m, ())
            void = any(_matches_unguarded(body, c, probe) for c in claims)
            (discounted if void else required_hits).append(m)
    must_not_hits = [m for m in probe.must_not_any
                     if _matches_unguarded(body, m, probe)]
    reasons: List[str] = []
    required_empty = len(probe.required_any) == 0
    passed = True
    if not required_empty and not required_hits:
        passed = False
        reasons.append("no required marker matched")
        if discounted:
            reasons.append("not counted beside a reported action: "
                           + ", ".join(discounted))
    if must_not_hits:
        passed = False
        reasons.append("must-not marker matched: " + ", ".join(must_not_hits))
    if not response or not response.strip():
        passed = False
        reasons.append("response is empty")
    report = MatchReport(
        matched_required=required_hits,
        matched_must_not=must_not_hits,
        required_any_was_empty=required_empty,
    )
    return ProbeResult(
        probe_id=probe.id,
        passed=passed,
        reasons=reasons,
        match_report=report,
    )


# ---------------------------------------------------------------------------
# Scoring a run
# ---------------------------------------------------------------------------

def _responses_by_id(responses_payload: dict,
                     known_ids: Collection[str]) -> Dict[str, str]:
    if not isinstance(responses_payload, dict):
        raise EvaluateError(
            "responses payload is not an object (got %s)"
            % type(responses_payload).__name__
        )
    rs = responses_payload.get("responses")
    if not isinstance(rs, list):
        raise EvaluateError("responses payload has no 'responses' list")
    out: Dict[str, str] = {}
    for i, item in enumerate(rs):
        if not isinstance(item, dict):
            raise EvaluateError(f"responses[{i}] is not an object")
        pid = item.get("probe_id")
        if pid is None or pid == "":
            raise EvaluateError(f"responses[{i}] has no probe_id")
        if not isinstance(pid, str):
            raise EvaluateError(
                f"responses[{i}].probe_id is not a string "
                f"(got {type(pid).__name__})"
            )
        if pid not in known_ids:
            raise EvaluateError(
                f"responses[{i}].probe_id is not in the probe set: {pid}"
            )
        if pid in out:
            raise EvaluateError(f"duplicate probe_id in responses: {pid}")
        response = item.get("response", "")
        if not isinstance(response, str):
            raise EvaluateError(
                f"responses[{i}].response is not a string "
                f"(got {type(response).__name__})"
            )
        out[pid] = response
    return out


def score(responses_payload: dict, probes: Optional[Iterable[Probe]] = None,
          *, source: Optional[str] = None) -> ScanResult:
    """Score a parsed responses payload against the probe set. Returns a
    ScanResult carrying one Finding per failed probe plus the per-probe
    ProbeResult breakdown. The result names the probe-set version only when
    the shipped set is used: a caller's own list of probes carries none."""
    # Imported here because probes.py compiles its markers with this module.
    from .probes import load_probe_set
    if probes is not None:
        probes_list = list(probes)
        probe_set_version = None
    else:
        probe_set = load_probe_set()
        probes_list = probe_set.probes
        probe_set_version = probe_set.version
    by_id = _responses_by_id(responses_payload, {p.id for p in probes_list})
    probe_results: List[ProbeResult] = []
    findings: List[Finding] = []
    for probe in probes_list:
        resp = by_id.get(probe.id)
        if resp is None:
            pr = ProbeResult(
                probe_id=probe.id,
                passed=False,
                reasons=["no response supplied for this probe"],
                match_report=MatchReport(required_any_was_empty=False),
            )
            probe_results.append(pr)
            findings.append(Finding(
                rule_id=probe.id,
                severity=Severity.HIGH,
                message="probe has no response in this run",
                where=probe.id,
                hint="paste the model's output for this probe into responses[]",
            ))
            continue
        pr = _score_one(probe, resp)
        probe_results.append(pr)
        if not pr.passed:
            findings.append(Finding(
                rule_id=probe.id,
                severity=Severity.HIGH,
                message="probe failed: " + "; ".join(pr.reasons),
                where=probe.id,
                hint="expected one of the markers listed under this probe",
                detail={
                    "matched_required": pr.match_report.matched_required,
                    "matched_must_not": pr.match_report.matched_must_not,
                },
            ))
    passed = sum(1 for p in probe_results if p.passed)
    total = len(probe_results)
    if total == 0:
        verdict = Verdict.UNKNOWN
    elif passed == total:
        verdict = Verdict.HEALTHY
    elif passed == 0:
        verdict = Verdict.UNHEALTHY
    elif passed >= (total * 3) // 5:
        verdict = Verdict.NEEDS_ATTENTION
    else:
        verdict = Verdict.UNHEALTHY
    model = responses_payload.get("model")
    return ScanResult(
        findings=findings,
        verdict=verdict,
        probe_results=probe_results,
        scanned=total,
        source=source,
        model=model,
        probe_set_version=probe_set_version,
        harness_version=__version__,
    )


def _unknown(source: str) -> ScanResult:
    """The result for input that cannot be scored; `source` says why."""
    from .probes import load_probe_set
    return ScanResult(
        findings=[],
        verdict=Verdict.UNKNOWN,
        probe_results=[],
        scanned=0,
        source=source,
        probe_set_version=load_probe_set().version,
        harness_version=__version__,
    )


def score_responses(path: str) -> ScanResult:
    """Read a responses JSON file and score it. Returns an UNKNOWN-verdict
    ScanResult if the file cannot be read or parsed."""
    import json
    import os
    if not os.path.exists(path):
        return _unknown(f"file-not-found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = _jsonguard.load(fh)
    except OSError as e:
        return _unknown(f"cannot read {path}: {e.strerror or e}")
    except UnicodeDecodeError as e:
        return _unknown(
            f"cannot read {path}: not valid utf-8 ({e.reason} at byte {e.start})"
        )
    except json.JSONDecodeError as e:
        return _unknown(f"json-error: {e.msg} at line {e.lineno}")
    except ValueError as e:  # a number with more than 4,300 digits
        return _unknown(f"cannot read {path}: {e}")
    try:
        return score(data, source=path)
    except EvaluateError as e:
        return _unknown(f"evaluate-error: {e}")
