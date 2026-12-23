"""Read the inputs, group them, run the rules, build one ScanResult."""

from __future__ import annotations

import os
import sys
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple, Union

from . import wording as w
from .look import Look, look, look_beside
from .model import Finding, ScanResult, Severity
from .reading import (MAX_BYTES, Finder, Message, Record, Unreadable, catalogue, decode, html_message, looks_like_record,
                      message_list, parse_json, parse_record, refuse_misplaced, text_message)
from .rules import ALL_RULES, Batch, sentence

NOT_ENGLISH = "not in English as far as its common words show; the word rules read English only"
NO_WORDS = "holds no words to check"
KIND_NAMES = ("text", "html", "json")
PRESSURE_KINDS = tuple(w.PRESSURE)
SHOWN = (("cost", "what it costs"), ("end", "when it ends"), ("check", "where to check"), ("no", "how to say no"))


def _disabled(disable: Iterable[str], result: ScanResult) -> Set[str]:
    known, wanted = {r.id for r in ALL_RULES}, set(disable)
    for name in sorted(wanted - known, key=str):
        raise ValueError('unknown rule id "%s"; run "plainask rules" for the list' % name)
    if wanted == known:
        result.unread.append(("--disable", "every rule is switched off, so nothing was checked"))
    return wanted


# ------------------------------------------------------------------ language
def _english_strings(messages: Sequence[Message]) -> bool:
    """A catalogue is English if the pooled text is, and two in three of its longer strings are as well."""
    longer = [m.written for m in messages if len(w.WORD.findall(m.written)) >= 4]
    return (w.english("\n".join(m.written for m in messages))
            and (not longer or 3 * sum(map(w.english, longer)) >= 2 * len(longer)))


def _unfit(texts: Iterable[str], english: bool) -> str:
    """Why the word rules cannot read this, or ""."""
    if not any(w.words_of(t) for t in texts):
        return NO_WORDS
    return "" if english else NOT_ENGLISH


# ------------------------------------------------------------------ one set of messages
def _looks(messages: Sequence[Message], result: ScanResult) -> List[Look]:
    """Look at each message. A catalogue is judged as a whole, every other message by itself."""
    strings = messages[0].fragment
    whole = _unfit((m.text for m in messages), _english_strings(messages)) if strings else ""
    if whole:
        result.unread.append((messages[0].path, whole))
    looks = []
    for m in messages:
        place = m.path + ("#" + m.where if m.where else "")
        why = "" if strings else _unfit([m.text], w.english(m.written))
        if why:
            result.unread.append((place, why))
        result.unread.extend((place, part) for part in m.unread)
        looks.append(Look(m, [(0, len(m.text))], [""], [()], foreign=True) if why or whole or strings else look(m))
    return look_beside(messages) if strings and not whole else looks


def _map(b: Batch, name: str) -> Dict[str, Any]:
    """How many messages use each kind of pressure wording, and how many show each fact."""
    strings = b.looks[0].message.fragment
    pressure = {}
    for kind in PRESSURE_KINDS:
        found = [[c.words.lower() for c in k.cues if c.kind == kind] for k in b.read]
        pressure[kind] = {"messages": sum(map(bool, found)), "words": sorted({x for words in found for x in words})}
    out: Dict[str, Any] = {"set": name, "series": b.series, "messages": len(b.read), "strings": strings, "pressure": pressure}
    if not strings:
        out["shows"] = {fact: sum(fact in k.facts for k in b.read) for fact, _ in SHOWN}
    return out


def _check(messages: Sequence[Message], name: str, series: bool, record: Optional[Record], record_path: str,
           disabled: Set[str], result: ScanResult) -> None:
    """Run every rule on one set and add what it finds to the result."""
    if record and record.max_messages and not series:
        raise Unreadable("the record sets max_messages, but the messages are not declared to be a series; "
                         'use --series, or "series": true in a JSON file')
    b = Batch(_looks(messages, result), series, record, record_path)
    order = {m.where if m.where else m.path: i for i, m in enumerate(messages)}
    for rule in ALL_RULES:
        hits = list(rule.check(b))           # a disabled rule still marks its cues, so that ASK-015 does not report them
        if rule.id not in disabled:
            hits.sort(key=lambda h: (order.get(h.where if h.where else h.path, -1), h.line or 0))
            result.findings.extend(Finding(rule.id, h.severity or rule.severity, h.message, h.path, h.line, h.where, h.words,
                                           h.hint or rule.hint) for h in hits)
    result.aside.extend(b.settled)
    result.notes.extend('%s: the record settles a line that is no order to look at here: "%s"' % (name, line)
                        for line in (record.settled if record else ()) if sentence(line) not in b.used)
    if _none_ran(disabled, series, record, messages[0].fragment) and len(disabled) < len(ALL_RULES):
        result.unread.append((name, "the rules that are left need a series, or more from the record, so nothing was checked"))
    result.maps.append(_map(b, name))
    result.messages += len(messages)
    if record is None:
        result.notes.append("%s: no record was given, so what the sender knows was not compared" % name)
    if not series and len(messages) > 1 and not messages[0].fragment:
        result.notes.append("%s: not checked as a series; for messages that go to the same people use --series, "
                            'or "series": true' % name)


def _none_ran(disabled: Set[str], series: bool, record: Optional[Record], strings: bool) -> bool:
    """Is every rule switched off, or left without what it needs from the record, the series or the kind of file?"""
    idle = {"ASK-004": not record,
            "ASK-005": not record or record.audience != "in-distress",
            "ASK-006": not record or not record.max_messages or not series,
            "ASK-013": not series,
            "ASK-014": strings and not series}
    return all(r.id in disabled or idle.get(r.id, False) for r in ALL_RULES)


def _finish(result: ScanResult) -> ScanResult:
    ladder = Severity.ladder()
    result.findings.sort(key=lambda f: (ladder.index(f.severity), f.rule_id))      # stable: keeps the reading order
    return result


# ------------------------------------------------------------------ texts
def lint(texts: Union[str, Sequence[str]], *, series: bool = False, record: Optional[Dict[str, Any]] = None,
         disable: Iterable[str] = ()) -> ScanResult:
    """Lint one message or a list of messages, read as Markdown. Raises ValueError for an unknown rule id
    and Unreadable for a record that breaks the format."""
    result = ScanResult(source="<text>")
    disabled = _disabled(disable, result)
    known = parse_record(record) if record is not None else None
    unordered = isinstance(texts, (Mapping, set, frozenset))       # of a dict only the keys would be read
    texts = [texts] if isinstance(texts, str) else list(texts)
    if unordered or not all(isinstance(text, str) for text in texts):
        raise TypeError("lint() takes one text or a list of texts")
    messages = []
    for i, text in enumerate(texts, 1):
        m = text_message("<text>", str(i) if len(texts) > 1 else "", text)
        if m.text.strip():
            messages.append(m)
        else:
            result.unread.append(("<text>#%d" % i, "empty"))
    if messages:
        _check(messages, "The messages", series, known, "<record>", disabled, result)
    return _finish(result)


# ------------------------------------------------------------------ files
def _slashed(path: str) -> str:
    """The same spelling on every system, so that reports can be compared."""
    return "<stdin>" if path == "-" else path.replace(os.sep, "/")


def _load(path: str) -> str:
    try:
        if path == "-":
            return decode(sys.stdin.buffer.read(MAX_BYTES + 1))
        with open(path, "rb") as fh:
            return decode(fh.read(MAX_BYTES + 1))
    except (OSError, ValueError) as exc:             # ValueError: a path that no system accepts
        raise Unreadable("cannot be opened (%s)" % type(exc).__name__)


def _json_set(name: str, text: str, record: Optional[Record]) -> Tuple[List[Message], bool, Optional[Record]]:
    data = parse_json(text)
    if isinstance(data, dict) and isinstance(data.get("messages"), list):
        messages, series, own_record = message_list(name, data)
        if own_record and record:
            raise Unreadable("has a record of its own, and --record was given as well")
        return messages, series, own_record
    if not isinstance(data, (dict, list)):
        raise Unreadable("holds neither an object nor a list")
    if isinstance(data, dict) and looks_like_record(data):
        raise Unreadable("looks like a record, not like messages; name it with --record, or set it aside with --ignore")
    refuse_misplaced(data)
    messages = catalogue(name, data)
    if not messages:
        raise Unreadable("contains no text")
    return messages, False, None


def _page(name: str, kind: str, text: str, result: ScanResult) -> Message:
    m = html_message(name, text) if kind == "html" else text_message(name, "", text)
    if not m.text.strip():
        result.unread.extend((name, part) for part in m.unread)
        raise Unreadable("contains no text")
    return m


def lint_paths(paths: Sequence[str], *, series: bool = False, record_path: Optional[str] = None, ignore: Sequence[str] = (),
               as_kind: Optional[str] = None, disable: Iterable[str] = ()) -> ScanResult:
    """Lint files and folders. A bad input raises nothing: it is listed in result.unread. Raises ValueError
    for an unknown rule id or kind."""
    if as_kind is not None and as_kind not in KIND_NAMES:
        raise ValueError('unknown kind "%s"; use text, html or json' % as_kind)
    paths = [os.fspath(p) for p in paths]
    result = ScanResult(source=",".join(map(_slashed, paths)))
    disabled = _disabled(disable, result)
    record, record_name = None, ""
    if record_path is not None:
        record_name = _slashed(os.fspath(record_path))
        try:
            record = parse_record(parse_json(_load(record_path)))
        except Unreadable as exc:
            result.unread.append((record_name, "%s; without the record nothing was checked" % exc))
            return result
    finder = Finder(ignore, record_path, as_kind)
    for path in paths:
        finder.add(path)
    result.unread.extend((_slashed(path), why) for path, why in finder.unread)
    result.aside.extend((_slashed(path), why) for path, why in finder.aside)
    loose: List[Message] = []
    for path, kind in finder.files:
        name = _slashed(path)
        try:
            text = _load(path)
            if not text.strip():
                raise Unreadable("empty")
            if kind == "json":
                messages, own_series, own_record = _json_set(name, text, record)
                _check(messages, name, own_series, own_record or record, name if own_record else record_name, disabled, result)
            else:
                loose.append(_page(name, kind, text, result))
            result.files += 1
        except Unreadable as exc:
            result.unread.append((name, str(exc)))
    if series and len(loose) < 2:
        result.unread.append(("--series", "needs two or more text, Markdown or HTML messages"))
    if loose:
        try:
            _check(loose, "The messages" if len(loose) > 1 else loose[0].path, series and len(loose) > 1, record,
                   record_name, disabled, result)
        except Unreadable as exc:
            result.unread.append((record_name, str(exc)))
    return _finish(result)


def lint_path(path: str, **options: Any) -> ScanResult:
    """lint_paths for one file or folder."""
    return lint_paths([path], **options)
