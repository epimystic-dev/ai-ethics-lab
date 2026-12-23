"""Text and JSON reports. Everything outside printable ASCII is shown as <U+XXXX>."""

from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Tuple

from .linter import PRESSURE_KINDS, SHOWN
from .model import Finding, ScanResult, Severity

LIMIT = ("A clean report means that none of these patterns was found. "
         "It does not mean that a message is honest.")


def show(value: Any, width: int = 0) -> str:
    """One printable ASCII line. A width cuts the text, before escaping, and says so with three dots."""
    text = str(value)
    if width and len(text) > width:
        return show(text[:width - 3]) + "..."
    return "".join(ch if " " <= ch <= "~" else "<U+%04X>" % ord(ch) for ch in text)


def _s(n: int) -> str:
    return "" if n == 1 else "s"


def _visible(result: ScanResult, strict: bool, include_info: bool) -> List[Finding]:
    return [f for f in result.findings if f.severity != Severity.INFO or strict or include_info]


def _finding_lines(f: Finding) -> Iterable[str]:
    yield "  %s  %s" % (f.rule_id, show(f.place()))
    if f.words:
        yield '      "%s"' % show(f.words, 100)
    yield "      " + show(f.message)
    yield "      hint: " + show(f.hint)


def _map_lines(m: Dict[str, Any]) -> List[str]:
    """What a set repeats and what it shows; for a string file only the pressure wording it holds."""
    n, strings = m["messages"], m["strings"]
    pressed = any(p["messages"] for p in m["pressure"].values())
    if not n or ((n == 1 or strings) and not pressed):
        return []
    title = ("pressure wording" if strings else "what the series repeats, and what it shows" if m["series"]
             else "pressure wording, and what the reader is shown")
    unit = ("string" if strings else "message") + _s(n)
    out = ["%s: %s" % (show(m["set"]), title)]
    for kind in PRESSURE_KINDS:
        count, words = m["pressure"][kind]["messages"], m["pressure"][kind]["words"]
        if count or (n > 1 and not strings):               # one message: only the kinds that it uses
            quoted = show(", ".join('"%s"' % x for x in words), 60)
            out.append("  %-18s %d of %d %s  %s" % (kind + " wording", count, n, unit, quoted))
    for fact, label in SHOWN if "shows" in m else ():
        out.append("  %-18s %d of %d %s" % (label, m["shows"][fact], n, unit))
    return out + [""]


def _section(title: str, lines: List[str]) -> List[str]:
    return [title] + ["  " + line for line in lines] + [""] if lines else []


def _pairs(items: List[Tuple[str, str]]) -> List[str]:
    return ["%s: %s" % (show(where), show(why)) for where, why in items]


def render_text(result: ScanResult, version: str, *, strict: bool = False, include_info: bool = False) -> str:
    series = ", read as one series" if len(result.maps) == 1 and result.maps[0]["series"] else ""
    out = ["plainask %s: %d message%s in %d file%s%s" % (
        version, result.messages, _s(result.messages), result.files, _s(result.files), series), ""]
    visible = _visible(result, strict, include_info)
    for severity in Severity.ladder():
        found = [f for f in visible if f.severity == severity]
        if found:
            out.append(severity)
            for f in found:
                out.extend(_finding_lines(f))
            out.append("")
    for m in result.maps:
        out.extend(_map_lines(m))
    out.extend(_section("NOT READ", _pairs(result.unread)))
    out.extend(_section("Set aside", _pairs(result.aside)))
    out.extend(_section("Not checked", [show(note) for note in result.notes]))
    hidden = len(result.findings) - len(visible)
    if hidden:
        out.append("%d INFO finding%s not shown (use --include-info)" % (hidden, _s(hidden)))
    out.append("verdict: " + result.verdict(strict))
    out.append(LIMIT)
    return "\n".join(line.rstrip() for line in out) + "\n"


def render_json(result: ScanResult, version: str, *, strict: bool = False, include_info: bool = False) -> str:
    fields = ("rule_id", "severity", "path", "line", "where", "words", "message", "hint")
    document = {
        "tool": "plainask",
        "version": version,
        "source": result.source,
        "findings": [{name: getattr(f, name) for name in fields} for f in _visible(result, strict, include_info)],
        "summary": {
            "verdict": result.verdict(strict),
            "files": result.files,
            "messages": result.messages,
            "counts": {s: result.count(s) for s in Severity.ladder()},
            "unread": [{"where": where, "why": why} for where, why in result.unread],
            "set_aside": [{"where": where, "why": why} for where, why in result.aside],
            "not_checked": result.notes,
            "maps": result.maps,
            "limit": LIMIT,
        },
    }
    return json.dumps(document, indent=2, ensure_ascii=True) + "\n"


def render_summary(result: ScanResult, strict: bool = False) -> str:
    return "plainask: verdict=%s messages=%d high=%d medium=%d info=%d unread=%d\n" % (
        result.verdict(strict), result.messages, result.count(Severity.HIGH), result.count(Severity.MEDIUM),
        result.count(Severity.INFO), len(result.unread))
