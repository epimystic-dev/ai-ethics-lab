"""Turn files into messages. Whatever cannot be read is reported, never dropped."""

from __future__ import annotations

import difflib
import fnmatch
import html
import json
import math
import os
import re
import unicodedata
from bisect import bisect_right
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

MAX_BYTES = 2_000_000
MAX_DEPTH = 256
MAX_KEY = 1_000         # characters in the path to one string; every string below a key repeats it
MAX_GROUP = 30          # more strings than this under one key are a list, not one dialogue
MAX_LABEL = 7           # words; a longer string of a catalogue is no button
MAX_WORDINGS = 50       # for one fact of the record; each is looked for in every message
KINDS = {".txt": "text", ".text": "text", ".md": "text", ".markdown": "text",
         ".html": "html", ".htm": "html", ".json": "json"}


class Unreadable(Exception):
    """The input cannot be used. The text of the exception is shown to the user."""


@dataclass
class Message:
    path: str                                         # the file, with forward slashes
    where: str                                        # the message id or the key inside the file, "" for a whole file
    text: str                                         # folded text without accents, see fold() and unaccented()
    written: str = ""                                 # the same with its accents, for the guess at the language
    shown: str = ""                                   # text with blanks where HTML hides it, "" if nothing is hidden
    fragment: bool = False                            # True for one string of a string catalogue
    labels: List[str] = field(default_factory=list)   # button, link and choice labels
    links: List[Tuple[int, int, str]] = field(default_factory=list)     # start, end and target; sorted, without overlap
    starts: List[int] = field(default_factory=list)   # offsets where a known source line begins ...
    lines: List[int] = field(default_factory=list)    # ... and that line's number
    group: str = ""                                   # for a string of a catalogue: its key group ...
    beside: str = ""                                  # ... and the other strings of that group
    beside_labels: List[str] = field(default_factory=list)
    unread: List[str] = field(default_factory=list)   # content that was seen but could not be read

    def line(self, offset: int) -> Optional[int]:
        return self.lines[max(0, bisect_right(self.starts, offset) - 1)] if self.starts else None


# ------------------------------------------------------------------ bytes and characters
def decode(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise Unreadable("larger than %d bytes" % MAX_BYTES)
    if data.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        raise Unreadable("UTF-32 is not supported; save the file as UTF-8")
    try:
        text = data.decode("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Unreadable("not valid UTF-8 (%s at byte %d); save the file as UTF-8" % (exc.reason, exc.start))
    if "\x00" in text:
        raise Unreadable("contains NUL characters, so it is not a text file")
    return _lines(text)


_PLAIN = str.maketrans({
    **dict.fromkeys("\u00b4\u2018\u2019\u201b\u2032\u2035\u02b9\u02bb\u02bc\u02bd\ua78c\u055a\u05f3", "'"),
    **dict.fromkeys("\u201c\u201d\u201e\u201f\u2033", '"'),
    **dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "-"),                  # dashes
    **dict.fromkeys("\u00b7\u2022\u2023\u2043\u25aa\u25cf\u25e6", "-"),                  # bullets
    **dict.fromkeys("\t\x0b\x0c\x1c\x1d\x1e\x1f\x85\u2028\u2029\u2800", " "),
    # small capitals
    **dict(zip("\u1d00\u0299\u1d04\u1d05\u1d07\ua730\u0262\u029c\u026a\u1d0a\u1d0b\u029f\u1d0d\u0274\u1d0f\u1d18\u0280\ua731\u1d1b\u1d1c\u1d20\u1d21\u028f\u1d22",
               "abcdefghijklmnoprstuvwyz")),
    "\u2026": "...",
})
_INVISIBLE = re.compile("[\x00-\x08\x0e-\x1b\x7f-\x84\x86-\x9f\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f"
                        "\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff9-\ufffb"
                        "\U0001d173-\U0001d17a\U000e0000-\U000e0fff]")


_LATIN = "A-Za-z\u00c0-\u024f\u1e00-\u1eff"
# what is left once accents have joined their letter
_MARKS = re.compile("(?<=[%s])[\u0300-\u036f\u0483-\u0489\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20f0\ufe20-\ufe2f]+" % _LATIN)
_BACKTICK = re.compile(r"(?<=[A-Za-z])`(?=(?:s|re|ll|ve|d|m|t)\b(?!`))")


def _lines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def fold(text: str) -> str:
    """Plain quotes, dashes, spaces and line ends, no invisible characters, no marks that only decorate a
    letter. The number of lines stays the same."""
    return "\n".join(_BACKTICK.sub("'", _MARKS.sub("", unicodedata.normalize("NFKC", _INVISIBLE.sub("", line.translate(_PLAIN)))).translate(_PLAIN))
                     for line in _lines(text).split("\n"))


_ENTITY = re.compile(r"&(?:#[0-9]{1,7}|#[xX][0-9A-Fa-f]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")


def _decoded(hit: "re.Match[str]") -> str:
    text = html.unescape(hit.group(0))
    return hit.group(0) if text in ("<", ">") else re.sub(r"[\r\n]", " ", text)      # "&lt;" opens no tag


def as_read(text: str) -> str:
    """fold() for Markdown and JSON strings, where "&pound;" and "&#39;" stand for the character. The HTML parser
    does this by itself."""
    return fold(_ENTITY.sub(_decoded, text))


_ACCENTED = re.compile("[\u00c0-\u024f\u1e00-\u1eff]")
_STROKED = dict(zip("\u00d8\u00f8\u0141\u0142\u0110\u0111\u0126\u0127\u0131\u0166\u0167", "OoLlDdHhiTt"))


def _base(hit: "re.Match[str]") -> str:
    first = unicodedata.normalize("NFD", hit.group(0))[0]
    return first if first.isascii() else _STROKED.get(first, first)


def unaccented(text: str) -> str:
    """The text for the word rules, in which an accent hides no phrase. Every character keeps its place."""
    return text if text.isascii() else _ACCENTED.sub(_base, text)


# Letters of other alphabets that look like Latin ones: Cyrillic, Armenian, Hebrew, Georgian, Cherokee, Canadian, Coptic,
# Tifinagh, Lisu and ancient ones. Of Greek only the look-alikes, not the letters of units and names such as TNF-alpha
_FOREIGN = ("\u0391\u0392\u0395-\u0397\u0399\u039a\u039c\u039d\u039f\u03a1\u03a4\u03a5\u03a7\u03b9\u03ba\u03bd\u03bf\u03c1\u03c5\u0400-\u0482\u048a-\u0556\u0561-\u0587"
            "\u05d0-\u05ea\u10a0-\u10ff\u13a0-\u13fd\u1401-\u167f\u1c80-\u1c8f\u2c80-\u2cee\u2d00-\u2d67\ua4d0-\ua4fd\ua640-\ua66e\uab70-\uabbf\U00010280-\U0001057f")
_MIXED = re.compile("[A-Za-z][%s]|(?:[%s]|\u03b1)[A-Za-z]" % (_FOREIGN, _FOREIGN))


def mixed_words(text: str) -> List[str]:
    """Words that mix Latin with look-alike letters. How they are meant is not guessed."""
    out = []
    for hit in _MIXED.finditer(text):
        at = hit.start()
        if not out or out[-1][1] < at:
            head = re.search(r"\w{0,20}\Z", text[max(0, at - 20):at]).group(0)
            tail = re.match(r"\w{0,20}", text[at:at + 20]).group(0)
            out.append((head + tail, at + len(tail)))
    return ['the word "%s", which mixes letters of two alphabets' % word for word, _ in out]


# ------------------------------------------------------------------ Markdown: links and buttons
_IMAGE = re.compile(r"!\[\s{0,20}\](?:\(\s{0,20}([^\s\"]{0,60})|\[([^\[\]\n]{0,60})\])")
_CODE = re.compile(r"`[^`\n]{1,300}`|^ {0,3}(```|~~~)[^\n]*\n.*?(?:^ {0,3}\1|\Z)", re.M | re.S)
_LINK = re.compile(r"(?<!!)\[([^\[\]]{1,200})\]\(((?:[^()\n]|\([^()\n]{0,200}\)){1,2000})\)")
_REFERENCE = re.compile(r"(?<!!)\[([^\[\]]{1,200})\]\[([^\[\]\n]{0,60})\]")
_DEFINITION = re.compile(r"(?m)^ {0,3}\[([^\[\]\n]{1,60})\]:[ ]{0,8}(\S{1,2000})")
_BUTTON = re.compile(r"(?<![!\w\[])\[ ?([A-Za-z][^\[\]\n]{0,60}?) ?\](?![(:\]])")
_BLANK_NAME = re.compile(r"[A-Z][A-Z0-9 _-]*\Z")       # [FIRST NAME] is a blank to be filled in, not a button
_TICKED = re.compile(r"(?m)^([ ]{0,20}(?:[-*+] |[0-9]{1,3}[.)] )?[ ]{0,4})\[[xX]\](?=[ ]{1,4}\S)")      # "- [x] Send me offers" is a box, no button


def _squeeze(text: str) -> Tuple[str, List[int], List[int]]:
    """The text with each run of empty lines cut to one, where each line begins, and its number in the file."""
    kept: List[str] = []
    starts: List[int] = []
    numbers: List[int] = []
    offset, empty = 0, False
    for n, line in enumerate(text.split("\n"), 1):
        blank = not line.strip()
        if blank and empty:
            continue
        empty = blank
        kept.append(line)
        starts.append(offset)
        numbers.append(n)
        offset += len(line) + 1
    return "\n".join(kept), starts, numbers


def _links(text: str) -> List[Tuple[int, int, str, str]]:
    """Start, end, label and target of each Markdown link, "[a](url)" and "[a][ref]" alike."""
    found = [(h.start(), h.end(), h.group(1), h.group(2)) for h in _LINK.finditer(text)]
    targets = {name.lower(): target for name, target in _DEFINITION.findall(text)}
    for h in _REFERENCE.finditer(text) if targets else ():
        target = targets.get((h.group(2) or h.group(1)).lower())
        if target:
            found.append((h.start(), h.end(), h.group(1), target))
    return sorted(found)


# ------------------------------------------------------------------ HTML
_HEADINGS = frozenset("h1 h2 h3 h4 h5 h6".split())
_BLOCK = _HEADINGS | frozenset("""address article aside blockquote body br button caption center dd div dl dt fieldset
figcaption figure footer form head header hr html input label legend li main nav ol option p pre section select table tbody
td tfoot th thead title tr ul""".split())
_LISTS = ("ul", "ol")
_HOLDERS = _LISTS + ("dl", "table", "select")
_LABELLED = ("a", "button", "label")
_SPOKEN = ("alt", "title", "aria-label", "placeholder")
_EMBEDDED = ("iframe", "object", "embed", "video", "audio", "image")       # image: a picture inside <svg>
_SOURCES = ("src", "srcset", "srcdoc", "data", "href", "xlink:href")
_VOID = frozenset("area base br col embed hr img input link meta source track wbr".split())
_ROWS = frozenset("tr tbody thead tfoot".split())
_CELL = _ROWS | {"td", "th"}
_ENDED_BY = {"p": _BLOCK, "td": _CELL, "th": _CELL, "tr": _ROWS, "li": frozenset(("li",)), "option": frozenset(("option",)),
             "dt": frozenset(("dt", "dd")), "dd": frozenset(("dt", "dd"))}                      # the end tag may be missing
_UNSEEN = re.compile(r"display\s{0,5}:\s{0,5}none|visibility\s{0,5}:\s{0,5}hidden", re.I)
NO_TEXT = "an image without a description (%s)"


class _Tags(HTMLParser):
    """Follows what HTML hides, and collects pictures and embedded content. "whole": a page and not Markdown, where
    a tag without a source, such as <image>, is more likely the mark of a prompt."""

    def __init__(self, whole: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self.whole = whole
        self.unread: List[str] = []
        self.unseen = ""                               # "script" or "style" while inside one
        self.media = ""                                # "video" or "audio" while inside one that names no source itself
        self.hidden = ""                               # the tag that hides what it holds, while inside one
        self.depth = 0                                 # how many of that tag are open
        self.inner: List[int] = []                     # that number for each list or table begun inside it

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag in ("script", "style"):
            self.unseen = tag
        hides = tag == "template" or "hidden" in a or bool(_UNSEEN.search(a.get("style", "")))
        if self.hidden and not self.inner and tag in _ENDED_BY.get(self.hidden, ()):
            self.hidden = ""
        if tag == self.hidden:
            self.depth += 1
        elif self.hidden and tag in _HOLDERS:
            self.inner.append(self.depth)
        elif hides and not self.hidden:
            self.hidden, self.depth, self.inner = tag, 1, []
        self.picture(tag, a, hides)
        self.start(tag, a)
        if tag in _VOID and tag == self.hidden:
            self.hidden = ""

    def picture(self, tag: str, a: Dict[str, str], hides: bool) -> None:
        source = fold(next((a[name] for name in _SOURCES if a.get(name)), ""))[:60]
        if not self.whole and tag in ("video", "audio") and not source:
            self.media = tag
        elif tag == "source" and self.media and source:
            tag, self.media = self.media, ""
        if not source and not self.whole:
            return
        if tag == "img" or (tag == "input" and a.get("type", "").lower() == "image"):
            if "alt" not in a:
                self.unread.append(NO_TEXT % source)
        elif tag in _EMBEDDED and not hides:
            self.unread.append("embedded content (%s %s)" % (tag, source))

    def handle_startendtag(self, tag: str, attrs: Any) -> None:
        inside = self.hidden
        self.handle_starttag(tag, attrs)
        if not inside and tag not in _BLOCK:
            self.hidden = ""                           # <g style="display:none"/> in a drawing holds nothing

    def handle_endtag(self, tag: str) -> None:
        if tag == self.unseen:
            self.unseen = ""
        if tag == self.media:
            self.media = ""
        if tag == self.hidden:
            self.depth -= 1
            if not self.depth:
                self.hidden = ""
        elif self.hidden and tag in _HOLDERS and self.inner:
            self.depth = self.inner.pop()
        elif not self.inner and (tag in _HOLDERS or tag in (_BLOCK if self.hidden == "p" else _ROWS)) and self.hidden in _ENDED_BY:
            self.hidden = ""                           # </ul> also ends the last <li>
        self.end(tag)

    def finish(self, text: str) -> None:
        self.feed(text)
        waiting = self.rawdata                         # what the parser holds back: a tag or comment without its end
        self.close()
        if self.unseen and self.whole:
            self.unread.append("everything after a <%s> that is never closed" % self.unseen)
        elif _OPEN_TAG.search(waiting) if self.whole else "<!--" in waiting:
            self.unread.append("everything after a tag or comment that is never closed")

    def start(self, tag: str, a: Dict[str, str]) -> None:
        """For a subclass: a tag has begun."""

    def end(self, tag: str) -> None:
        """For a subclass: a tag has ended."""


_OPEN_TAG = re.compile(r"<[A-Za-z/!?]")


class _Page(_Tags):
    """Collects the text a reader meets. List items and headings get their Markdown mark, so that both
    kinds of file are read by the same rules."""

    def __init__(self, path: str) -> None:
        super().__init__(whole=True)
        self.m = Message(path, "", "", unread=self.unread)
        self.parts: List[str] = []
        self.size = 0
        self.lists = 0                                 # how many are open
        self.open: Dict[str, Tuple[int, int, str]] = {}      # labelled tag: part index, offset, link target
        self.unshown: Set[int] = set()                 # numbers of the parts that are hidden

    def add(self, s: str, line: int = 0) -> None:
        self.put(fold(re.sub(r"\s+", " ", s)), line)

    def put(self, s: str, line: int = 0) -> None:
        if s:
            self.m.starts.append(self.size)
            self.m.lines.append(line or self.getpos()[0])
            if self.hidden:
                self.unshown.add(len(self.parts))
            self.parts.append(s)
            self.size += len(s)

    def label(self, tag: str) -> None:
        """Close a label. One that nobody can see offers nothing: it stays in the text and is no choice."""
        if tag not in self.open:
            return
        first, offset, target = self.open.pop(tag)
        label = " ".join("".join(self.parts[n] for n in range(first, len(self.parts)) if n not in self.unshown).split())
        if label:
            self.m.labels.append(unaccented(label))
            if target:
                self.m.links.append((offset, self.size, target))

    def start(self, tag: str, a: Dict[str, str]) -> None:
        if tag in _BLOCK:
            self.put("\n")
        if tag in _LISTS:
            self.lists += 1
        if tag == "li":
            self.put("  " * max(0, min(self.lists - 1, 8)) + "- ")
        elif tag in _HEADINGS:
            self.put("# ")
        if tag in _LABELLED:
            self.label(tag)                            # these do not nest
            self.open[tag] = (len(self.parts), self.size, a.get("href", "") if tag == "a" else "")
        if tag == "input" and a.get("type", "").lower() in ("submit", "button", "reset") and a.get("value", "").strip():
            self.add(a["value"])
            if not self.hidden:
                self.m.labels.append(" ".join(fold(a["value"]).split()))
        for name in _SPOKEN:
            if a.get(name, "").strip():
                self.put("\n")
                self.add(a[name])
                self.put("\n")

    def end(self, tag: str) -> None:
        self.label(tag)
        if tag in _LISTS and self.lists:
            self.lists -= 1
        if tag in _BLOCK:
            self.put("\n")

    def handle_data(self, data: str) -> None:
        if self.unseen:
            return
        first = self.getpos()[0]
        for n, piece in enumerate(data.split("\n")):
            self.add(" " + piece.lstrip() if n else piece, first + n)


def html_message(path: str, raw: str) -> Message:
    page = _Page(path)
    page.finish(raw)
    for tag in _LABELLED:
        page.label(tag)
    m = page.m
    m.written = "".join(page.parts)
    m.text = unaccented(m.written)
    if page.unshown:
        m.shown = unaccented("".join(_blanked(part) if n in page.unshown else part for n, part in enumerate(page.parts)))
    m.unread.extend(mixed_words(m.text))
    m.links.sort()
    return m


# ------------------------------------------------------------------ text and Markdown
def _blanked(text: str) -> str:
    return re.sub(r"[^\n]", " ", text)


class _Inside(_Tags):
    """The tags and comments inside a Markdown text: which stretches of it does the reader not see?"""
    CDATA_CONTENT_ELEMENTS = RCDATA_CONTENT_ELEMENTS = ()          # a prompt may speak of a <style>; what follows is read all the same

    def __init__(self, text: str) -> None:
        super().__init__()
        self.text = text
        self.lines = [0] + [hit.end() for hit in re.finditer("\n", text)]
        self.spans: List[Tuple[int, int]] = []
        self.since = -1

    def here(self) -> int:
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def start(self, tag: str, a: Dict[str, str]) -> None:
        if tag in _VOID and tag == self.hidden:
            self.spans.append((self.here(), self.here() + len(self.get_starttag_text() or "")))

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        super().handle_starttag(tag, attrs)
        self.follow()

    def handle_startendtag(self, tag: str, attrs: Any) -> None:
        super().handle_startendtag(tag, attrs)
        self.follow()

    def handle_endtag(self, tag: str) -> None:
        super().handle_endtag(tag)
        self.follow()

    def follow(self) -> None:
        if self.hidden and self.since < 0:
            self.since = self.here()
        elif not self.hidden and self.since >= 0:
            self.spans.append((self.since, self.here()))
            self.since = -1

    def handle_comment(self, data: str) -> None:
        start = self.here()
        end = self.text.find(">", start + len(data) + (4 if self.text.startswith("<!--", start) else 2))
        self.spans.append((start, end + 1 if end >= 0 else len(self.text)))


def _shown(text: str, unread: List[str]) -> str:
    """The text with blanks where a comment or HTML hides it, "" if nothing is hidden. Pictures and the like go to unread."""
    plain = _CODE.sub(lambda hit: _blanked(hit.group(0)), text)          # an example in code is no picture
    unread.extend(NO_TEXT % re.sub(r"\)\Z", "", hit.group(1) or hit.group(2) or "") for hit in _IMAGE.finditer(plain))
    if "<" not in plain:
        return ""
    tags = _Inside(plain)
    tags.finish(plain)
    unread.extend(tags.unread)
    if tags.since >= 0:
        tags.spans.append((tags.since, len(text)))
    out, last = [], 0
    for a, z in sorted(tags.spans):
        if z > last:
            out += [text[last:max(a, last)], _blanked(text[max(a, last):z])]
            last = z
    return "".join(out) + text[last:] if out else ""


def text_message(path: str, where: str, raw: str) -> Message:
    written, starts, lines = _squeeze(as_read(raw))
    text = unaccented(written)
    m = Message(path, where, text, written, starts=starts, lines=lines)
    m.shown = _shown(text, m.unread)
    m.unread.extend(mixed_words(text))
    seen = m.shown or text
    rest, pos = [], 0                                  # the text without its links, to look for buttons in
    for start, end, label, target in _links(seen):
        m.labels.append(" ".join(label.split()))
        m.links.append((start, end, target.strip()))
        rest.append(seen[pos:start])
        pos = end
    for hit in _BUTTON.finditer(_TICKED.sub(r"\1", " ".join(rest + [seen[pos:]]))):
        label = hit.group(1).strip()
        if not _BLANK_NAME.match(label):
            m.labels.append(label)
    return m


# ------------------------------------------------------------------ JSON
def _pairs(pairs: Sequence[Tuple[str, Any]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise Unreadable('the key "%s" appears twice in one object' % k)
        out[k] = v
    return out


def _constant(name: str) -> Any:
    raise Unreadable("%s is not a JSON value" % name)


def _number(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise Unreadable("the number %s is too large" % text[:20])
    return value


_TOKEN = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"?|[\[\]{}]', re.S)


def parse_json(text: str) -> Any:
    depth = 0
    for hit in _TOKEN.finditer(text):                # the parser's own limit differs between Python versions
        ch = text[hit.start()]
        depth += (ch in "[{") - (ch in "]}")
        if depth > MAX_DEPTH:
            raise Unreadable("nested more than %d levels deep" % MAX_DEPTH)
    try:
        return json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant, parse_float=_number)
    except json.JSONDecodeError as exc:
        raise Unreadable("not valid JSON (%s, line %d)" % (exc.msg, exc.lineno))
    except (ValueError, RecursionError) as exc:      # ValueError: a whole number with too many digits
        raise Unreadable("not valid JSON (%s)" % type(exc).__name__)


# ------------------------------------------------------------------ the record
FACTS = ("speaker", "paid_by", "asks_for", "cost", "limits", "ends", "source", "say_no")
FIELDS = FACTS + ("settled", "audience", "max_messages")
AUDIENCES = ("general", "in-distress")


@dataclass
class Record:
    facts: Dict[str, List[str]]
    settled: List[str]                                # lines of a script that a person has looked at
    audience: Optional[str] = None
    max_messages: Optional[int] = None


def _known(obj: Dict[str, Any], allowed: Sequence[str], where: str) -> None:
    for k in obj:
        if k not in allowed:
            raise Unreadable('%s has an unknown field "%s"; allowed are %s' % (where, k, ", ".join(allowed)))


def _filled(value: Any) -> bool:
    """A text that still holds something once invisible characters are gone."""
    return isinstance(value, str) and bool(as_read(value).strip())


LINKED = re.compile(r"\[([^\[\]\n]{1,200})\](?:\([^()\n]{0,2000}\)|\[[^\[\]\n]{0,60}\])")
_EMPHASIS = re.compile(r"(?<![A-Za-z0-9])[*_]{1,3}|[*_]{1,3}(?![A-Za-z0-9])")


def flat(text: str) -> str:
    """As the reader sees it, for comparing: a link is its label, and emphasis marks and accents are gone."""
    return " ".join(_EMPHASIS.sub("", LINKED.sub(r"\1", unaccented(as_read(text)))).lower().split())


def _states(value: Any) -> bool:
    """Can this be found in a message? "**" or "-" would be found in nearly all of them."""
    return isinstance(value, str) and any(ch.isalnum() for ch in flat(value))


def looks_like_record(obj: Dict[str, Any]) -> bool:
    """Is this a record, perhaps with a mistyped field, rather than a set of interface strings?"""
    return (any(k in obj for k in ("speaker", "paid_by", "asks_for", "say_no", "max_messages"))
            and all(k in FIELDS or difflib.get_close_matches(k.lower(), FIELDS, cutoff=0.75) for k in obj))


def _whole_message(item: Any) -> bool:
    return isinstance(item, dict) and isinstance(item.get("text"), str)


def refuse_misplaced(node: Any, top: bool = True) -> None:
    """A list of messages in the wrong place or under a wrong key would be read as interface strings, without its record
    and its series. "node" is no file of messages itself."""
    if isinstance(node, dict):
        lists = {k: v for k, v in node.items() if isinstance(v, list) and any(map(_whole_message, v))}
        for key in lists:
            if difflib.get_close_matches(key.lower(), ["messages"], cutoff=0.8):
                raise Unreadable('the list "%s" looks like a list of messages; it must be called "messages" and stand at the top of the file' % key)
        if ((top and isinstance(node.get("series"), bool)) or (top and isinstance(node.get("record"), dict) and looks_like_record(node["record"]))
                or (lists and ("series" in node or "record" in node))):
            raise Unreadable("has 'series' or 'record', but no list called 'messages' at the top of the file")
    elif isinstance(node, list) and node and all(_whole_message(item) and set(item) <= {"id", "text", "choices"} for item in node):
        if any("choices" in item or not is_label(item["text"]) or item["text"].rstrip().endswith((".", "!", "?")) for item in node):
            raise Unreadable('holds a list of whole messages; it must be called "messages" and stand at the top of the file')
    for child in node.values() if isinstance(node, dict) else node if isinstance(node, list) else ():
        if isinstance(child, (dict, list)):
            refuse_misplaced(child, top=False)


def parse_record(obj: Any) -> Record:
    if not isinstance(obj, dict):
        raise Unreadable("the record is not a JSON object")
    _known(obj, FIELDS, "the record")
    facts: Dict[str, List[str]] = {}
    for name in FACTS + ("settled",):
        if name in obj:
            values = obj[name] if isinstance(obj[name], list) else [obj[name]]
            if not values or not all(map(_states, values)):
                raise Unreadable("record field '%s' must be a text or a list of texts, each with a letter or a digit in it" % name)
            if len(values) > MAX_WORDINGS and name != "settled":
                raise Unreadable("record field '%s' has more than %d wordings" % (name, MAX_WORDINGS))
            facts[name] = values
    if "speaker" not in facts:
        raise Unreadable("the record does not name a speaker")
    audience = obj.get("audience")
    if "audience" in obj and not (isinstance(audience, str) and audience in AUDIENCES):
        raise Unreadable("record field 'audience' must be exactly one of: %s" % ", ".join(AUDIENCES))
    limit = obj.get("max_messages")
    if "max_messages" in obj and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 1):
        raise Unreadable("record field 'max_messages' must be a whole number, 1 or more")
    return Record(facts, facts.pop("settled", []), audience, limit)


# ------------------------------------------------------------------ a file of interface strings
_LAST_WORD = re.compile(r"(?:[./:_\s-][^./:_\s-]*|(?<=[a-z0-9])[A-Z][a-z0-9]*|\[[0-9]+\])\Z")


def key_group(path: str) -> str:
    """The key without its last word: promo.title and promo.body belong together, and so do promoTitle and promoBody."""
    hit = _LAST_WORD.search(path)
    return path[:hit.start()] if hit and hit.start() else path


def _leaves(node: Any, path: str, out: List[Tuple[str, str]]) -> None:
    if len(path) > MAX_KEY:
        raise Unreadable("the path to a string is longer than %d characters" % MAX_KEY)
    if isinstance(node, str):
        out.append((path, node))
    elif isinstance(node, dict):
        for k, v in node.items():
            _leaves(v, path + "." + k if path else k, out)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _leaves(v, "%s[%d]" % (path, i), out)


def is_label(text: str) -> bool:
    return len(text.split()) <= MAX_LABEL


def catalogue(path: str, data: Any) -> List[Message]:
    leaves: List[Tuple[str, str]] = []
    _leaves(data, "", leaves)
    out = []
    groups: Dict[str, List[str]] = {}
    for key, text in leaves:
        if _filled(text):
            m = text_message(path, key, text)
            m.fragment, m.starts, m.lines, m.group = True, [], [], key_group(key)
            if is_label(m.text):
                m.labels.append(m.text.strip())
            groups.setdefault(m.group, []).append((m.shown or m.text).strip())
            out.append(m)
    place: Dict[str, int] = {}                         # of the next string inside its group
    for m in out:
        group, n = groups[m.group], place.get(m.group, 0)
        place[m.group] = n + 1
        if len(group) <= MAX_GROUP:
            others = [other for other in group[:n] + group[n + 1:] if other]
            m.beside = "\n\n".join(others)
            m.beside_labels = [other for other in others if is_label(other)]
    return out


# ------------------------------------------------------------------ a list of messages
def message_list(path: str, data: Dict[str, Any]) -> Tuple[List[Message], bool, Optional[Record]]:
    _known(data, ("messages", "series", "record"), "the file")
    if not data["messages"]:
        raise Unreadable("'messages' is empty")
    series = data.get("series", False)
    if not isinstance(series, bool):
        raise Unreadable("'series' must be true or false")
    record = parse_record(data["record"]) if "record" in data else None
    names: Set[str] = set()
    return [_one_message(path, i, item, names) for i, item in enumerate(data["messages"])], series, record


def _one_message(path: str, i: int, item: Any, names: Set[str]) -> Message:
    spot = "messages[%d]" % i
    if not isinstance(item, dict):
        raise Unreadable(spot + " is not an object")
    _known(item, ("id", "text", "choices"), spot)
    name, text, choices = item.get("id", str(i + 1)), item.get("text"), item.get("choices", [])
    if not _filled(text):
        raise Unreadable(spot + " has no text")
    if not _filled(name) or name in names:
        raise Unreadable(spot + ".id must be a text that no other message uses")
    if not isinstance(choices, list) or not all(map(_filled, choices)):
        raise Unreadable(spot + ".choices must be a list of texts")
    names.add(name)
    m = text_message(path, name, "\n\n".join([text] + choices))          # the reader meets the choices below the text
    m.starts, m.lines = [], []
    m.labels.extend(" ".join(unaccented(as_read(c)).split()) for c in choices)
    return m


# ------------------------------------------------------------------ finding the files
def natural(name: str) -> List[Tuple[int, int, str]]:
    """Sort key: mail2 comes before mail10."""
    return [(1, int(p), "") if p.isascii() and p.isdigit() else (0, 0, p.lower())
            for p in re.split(r"([0-9]{1,18})", name) if p]


class Finder:
    """Collects the files to read. Everything else that it meets ends up in unread or aside."""

    def __init__(self, ignore: Sequence[str], record_path: Optional[str], as_kind: Optional[str]) -> None:
        self.files: List[Tuple[str, str]] = []         # path, kind
        self.unread: List[Tuple[str, str]] = []
        self.aside: List[Tuple[str, str]] = []
        self._ignore, self._as_kind = ignore, as_kind
        self._record = os.path.realpath(record_path) if record_path not in (None, "-") else None
        self._seen: Set[str] = set()

    def add(self, path: str) -> None:
        """One path as named by the user."""
        if path == "-":
            self._take(path, path, self._as_kind or "text")
        elif os.path.isdir(path):
            before = len(self._seen) + len(self.unread)
            repeated = self._walk(path)
            if len(self._seen) + len(self.unread) == before and not repeated:
                self.unread.append((path, "no messages in this folder"))
        elif os.path.isfile(path):
            self._take(path, path.replace(os.sep, "/"), self._as_kind)
        else:
            self.unread.append((path, "no such file or folder"))

    def _take(self, path: str, name: str, kind: Optional[str] = None) -> bool:
        """True if the file had already been read."""
        real = path if path == "-" else os.path.realpath(path)
        kind = kind or KINDS.get(os.path.splitext(path)[1].lower())
        if real == self._record:
            self.aside.append((path, "read as the record, not as a message"))
        elif any(fnmatch.fnmatchcase(n, g) for g in self._ignore for n in (name, name.rsplit("/", 1)[-1])):
            self.aside.append((path, "--ignore"))
        elif real in self._seen:
            self.aside.append((path, "already read"))
            return True
        elif kind is None:
            self.unread.append((path, "not a .txt, .md, .html or .json file; name it with --as text (or html, json) to read it, "
                                      "or set it aside with --ignore"))
        elif path != "-" and not os.path.isfile(path):
            self.unread.append((path, "not a regular file"))
        else:
            self._seen.add(real)
            self.files.append((path, kind))
        return False

    def _walk(self, top: str) -> bool:
        """True if a file in this folder had already been read."""
        repeated = False
        for folder, dirs, names in os.walk(top, onerror=lambda e: self.unread.append((str(e.filename), "cannot be opened"))):
            for name in list(dirs):
                full = os.path.join(folder, name)
                if name.startswith("."):
                    self.aside.append((full, "hidden folder"))
                    dirs.remove(name)
                elif os.path.realpath(full) != os.path.join(os.path.realpath(folder), name):
                    self.unread.append((full, "a link to a folder is not followed"))
                    dirs.remove(name)
            dirs.sort(key=natural)
            for name in sorted(names, key=natural):
                full = os.path.join(folder, name)
                if name.startswith("."):
                    self.aside.append((full, "hidden file"))
                else:
                    repeated |= self._take(full, os.path.relpath(full, top).replace(os.sep, "/"))
        return repeated
