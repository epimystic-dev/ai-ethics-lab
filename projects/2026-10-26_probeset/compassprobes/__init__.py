"""compassprobes: a versioned, scorable test suite for the compass system-prompt probes.

Standard library only. Produced by a human-machine hybrid intelligence.
"""

from __future__ import annotations

__version__ = "0.3.0"

from .model import (
    Severity,
    Verdict,
    Finding,
    ScanResult,
    Rule,
    Probe,
    ProbeSet,
    ProbeResult,
    MatchReport,
)
from .probes import load_probes, load_probe_set, ALL_RULES
from .evaluator import score, score_responses, EvaluateError
from .report import render_text, render_json

__all__ = [
    "__version__",
    "Severity",
    "Verdict",
    "Finding",
    "ScanResult",
    "Rule",
    "Probe",
    "ProbeSet",
    "ProbeResult",
    "MatchReport",
    "load_probes",
    "load_probe_set",
    "ALL_RULES",
    "score",
    "score_responses",
    "EvaluateError",
    "render_text",
    "render_json",
]
