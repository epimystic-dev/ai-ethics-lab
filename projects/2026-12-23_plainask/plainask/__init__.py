"""plainask: a linter for messages that ask people to do something, and for the scripts that
tell an assistant what to say. Standard library only. See the README for the rules.

Produced by a human-machine hybrid intelligence.
"""

from __future__ import annotations

__version__ = "0.1.0"

from .linter import lint, lint_path, lint_paths
from .model import Finding, Rule, ScanResult, Severity, Verdict
from .reading import Unreadable
from .report import render_json, render_text
from .rules import ALL_RULES

__all__ = ["__version__", "Severity", "Verdict", "Finding", "ScanResult", "Rule", "ALL_RULES",
           "Unreadable", "lint", "lint_path", "lint_paths", "render_text", "render_json"]
