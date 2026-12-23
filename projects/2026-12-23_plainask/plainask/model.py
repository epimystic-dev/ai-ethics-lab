"""The names every linter in this lab exports."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, NamedTuple, Optional, Tuple


class Severity:
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    INFO = "INFO"

    @classmethod
    def ladder(cls) -> Tuple[str, ...]:
        return (cls.HIGH, cls.MEDIUM, cls.INFO)


class Verdict:
    HEALTHY = "healthy"
    NEEDS_ATTENTION = "needs-attention"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


def place(path: str, line: Optional[int], where: str) -> str:
    return path + (":%d" % line if line else "") + ("#" + where if where else "")


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    message: str
    path: str                        # the file, or the record's file
    line: Optional[int] = None       # known for text, Markdown and HTML files
    where: str = ""                  # message id or key inside a JSON file, "record", "the series", or ""
    words: str = ""                  # the words that made the rule fire
    hint: str = ""

    def place(self) -> str:
        return place(self.path, self.line, self.where)


class Hit(NamedTuple):
    """What a rule reports; the linter adds the rule's id and severity."""
    path: str
    line: Optional[int]
    where: str
    words: str
    message: str
    hint: str = ""                   # "" stands for the rule's own hint
    severity: str = ""               # the same for its severity


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    name: str
    description: str
    hint: str
    source: str                      # public text the rule points to, or ""
    check: Callable[[Any], Iterable[Hit]]


@dataclass
class ScanResult:
    source: str
    findings: List[Finding] = field(default_factory=list)
    unread: List[Tuple[str, str]] = field(default_factory=list)      # place, reason
    aside: List[Tuple[str, str]] = field(default_factory=list)       # place, reason
    notes: List[str] = field(default_factory=list)                   # what was not compared
    maps: List[Dict[str, Any]] = field(default_factory=list)         # one table for each set of messages
    files: int = 0
    messages: int = 0

    def count(self, severity: str) -> int:
        return sum(f.severity == severity for f in self.findings)

    def verdict(self, strict: bool = False) -> str:
        if self.count(Severity.HIGH):
            return Verdict.UNHEALTHY
        if self.unread or not self.messages:
            return Verdict.UNKNOWN
        if self.count(Severity.MEDIUM) or (strict and self.count(Severity.INFO)):
            return Verdict.NEEDS_ATTENTION
        return Verdict.HEALTHY

    def rule_ids(self) -> List[str]:
        return [f.rule_id for f in self.findings]
