"""What one message says: its sentences, its pressure wording and the facts it gives the reader."""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Sequence, Set, Tuple

from . import wording as w
from .reading import Message

LOOK_BACK = 200
# after a stop (not after the initial of "E. coli"), at an empty line, before a line with a list mark, and after a heading
_BREAK = re.compile(r"(?<=[.!?])(?<![\s(][A-Z]\.)[\"')\]*_]{0,4}\s+|\n[ ]*\n|\n(?=[ ]*(?:[-*+>#|]|[0-9]{1,3}[.)]|\[))"
                    r"|(?m:^)[ ]{0,3}#{1,6}[ ][^\n]*\n")
_NUMBER = re.compile(r"\s*[0-9]{1,3}\.\Z")            # the mark of a numbered list ends no sentence
MARKER = re.compile(r"\s*(?:[-*+]|[0-9]{1,3}[.)])\s+")
_HEADING = re.compile(r"\s*#{1,6}\s")
_COLON = (":", ":**", ":*")


@dataclass
class Cue:
    kind: str
    start: int
    end: int
    words: str


@dataclass
class Look:
    message: Message
    spans: List[Tuple[int, int]]
    leads: List[str]                 # for each sentence: the line that introduces its list, or ""
    sections: List[Tuple[str, ...]]  # for each sentence: the headings it stands under, the nearest last
    cues: List[Cue] = field(default_factory=list)
    facts: Set[str] = field(default_factory=set)      # of: cost, end, date, check, no
    foreign: bool = False

    @property
    def shown(self) -> str:
        """The text that counts as told to the reader: what HTML hides is blank here."""
        return self.message.shown or self.message.text

    def at(self, offset: int) -> int:
        """The index of the sentence that holds this offset."""
        return max(0, bisect_right(self.spans, (offset, len(self.message.text) + 1)) - 1)

    def near(self, offset: int, before: int = 1, after: int = 1) -> str:
        i = self.at(offset)
        first, last = max(0, i - before), min(len(self.spans) - 1, i + after)
        return self.shown[self.spans[first][0]:self.spans[last][1]]

    def own(self, offset: int) -> str:
        """The part of the sentence before this point (at most 200 characters), after the line that introduces its list."""
        i = self.at(offset)
        return self.leads[i] + " " + self.message.text[max(self.spans[i][0], offset - LOOK_BACK):offset]

    def before(self, offset: int) -> str:
        """The same, after the headings."""
        return " ".join(self.sections[self.at(offset)]) + " " + self.own(offset)

    def around(self, offset: int) -> str:
        """The sentence and the one before it, at most 200 characters to each side."""
        i = self.at(offset)
        first = max(self.spans[max(0, i - 1)][0], offset - LOOK_BACK)
        context = self.message.text[first:min(self.spans[i][1], offset + LOOK_BACK)]
        return " ".join(self.sections[i] + (self.leads[i], context))


def sentences(text: str) -> List[Tuple[int, int]]:
    spans, start = [], 0
    for hit in _BREAK.finditer(text):
        if hit.end() > start and not _NUMBER.match(text, start, hit.start()):
            spans.append((start, hit.end()))
            start = hit.end()
    if start < len(text) or not spans:
        spans.append((start, len(text)))
    return spans


def _plain(s: str) -> str:
    return s.strip("#*_: ")[-LOOK_BACK:]


def _introductions(text: str, spans: List[Tuple[int, int]]) -> Tuple[List[str], List[Tuple[str, ...]]]:
    """For each sentence: the line that introduces its list, and the headings it stands under."""
    leads: List[str] = []
    sections: List[Tuple[str, ...]] = []
    headings: List[Tuple[int, str]] = []              # level and words, outermost first
    intro = item = ""                                 # item: what introduces the list item that is being read
    indent = -1                                       # of that item; -1 outside a list
    parents: List[Tuple[int, str]] = []               # items that introduce a list of their own
    line = last = 0
    for a, b in spans:
        raw = text[a:b]
        s = raw.strip()
        first = a + len(raw) - len(raw.lstrip())
        line = max(line, text.rfind("\n", last, first) + 1)
        gap = text[max(0, first - 20):first]
        blank_line = gap[len(gap.rstrip()):].count("\n") > 1
        new = first - line <= indent and (blank_line or s.endswith(_COLON))      # no longer part of the item
        last = a
        lead = ""
        if _HEADING.match(raw):
            level, intro = len(s) - len(s.lstrip("#")), _plain(s)
            headings = [h for h in headings if h[0] < level] + [(level, intro)]
            indent, parents = -1, []
        elif MARKER.match(raw):
            indent = first - line
            while parents and parents[-1][0] >= indent:
                parents.pop()
            lead = item = parents[-1][1] if parents else intro
            tail = raw.rstrip().rpartition("\n")[2]
            if s.endswith(_COLON) and tail != raw.strip("\n") and len(tail) - len(tail.lstrip()) <= indent:
                intro = _plain(tail)                  # "- the last item", next line "Never:"
            elif s.endswith(_COLON):
                parents.append((indent, _plain(item + " " + MARKER.sub("", s, count=1))))
        elif s and indent >= 0 and not new:           # the item goes on
            lead = item
            if s.endswith(_COLON):
                parents.append((indent, _plain(s)))
        elif s:
            intro = _plain(s)                         # without a colon it counts only if it is a plain ban: "**Never do this**"
            if not s.endswith(_COLON) and not w.BANS_SECTION.search(intro):
                intro = ""
            indent, parents = -1, []
        leads.append(lead)
        sections.append(tuple(words for _, words in headings))
    return leads, sections


def _filled(hit: "re.Match[str]") -> str:
    """What a blank stands for when an end is looked for: "{count} hours left", "ends {{end_date}}", "until {0}"."""
    if w.TIME_LEFT.match(hit.string, hit.end()):
        return "5"
    dated = w.names(hit.group(0), w.END_NAME) or (w.unnamed(hit.group(0)) and w.END_BEFORE.search(hit.string[max(0, hit.start() - 24):hit.start()]))
    return " 5 May " if dated else " "


def _dates(k: "Look", taken: bytearray) -> Set[str]:
    """"end": the message says when the offer ends, in the sentence that hurries the reader or in one about the offer itself.
    "date": it names some date or time. The words of the cues do not count: "act today" states no end."""
    hurried = {k.at(c.start) for c in k.cues if c.kind == "deadline"}
    text = "".join(" " if hidden else ch for ch, hidden in zip(k.shown, taken)) if any(taken) else k.shown
    found = set()
    for i, (a, z) in enumerate(k.spans):
        s = w.BLANK.sub(_filled, text[a:z])
        if any(p.search(s) for p in w.END):
            found.add("date")
            about = w.OFFER_ENDS.search(s)
            if i in hurried or (about and any(p.search(s, about.start()) for p in w.END)):
                found.add("end")
                break
    return found


def _blank(text: str, names: "FrozenSet[str]") -> bool:
    return any(w.names(b.group(0), names) for b in w.BLANK.finditer(text))


def has_price(text: str) -> bool:
    """A price that is not merely an amount saved, won, given back or taken off."""
    return (_blank(text, w.COST_NAME)
            or any(not w.SAVED_BEFORE.search(text[max(0, hit.start() - 40):hit.start()]) and not w.SAVED_AFTER.match(text, hit.end())
                   for p in w.COST for hit in p.finditer(text)))


def has_no(text: str, labels: List[str]) -> bool:
    """Is there a way to say no that the reader can use from here?"""
    if any(w.REFUSE_LABEL.search(x) for x in labels) or any(p.search(text) for p in w.PLAIN_NO):
        return True
    if any(p.search(text) for rank in (0, 1, 2) for p in w.NO_NEAR[rank]):
        return True
    return any(any(p.search(text[a:b]) for p in (w.URL, w.PHONE, w.EMAIL))
               or any(w.unnamed(x.group(0)) or w.names(x.group(0), w.NO_NAME) for x in w.BLANK.finditer(text, a, b))
               for a, b in sentences(text) if w.NO_VERB_RX.search(text[a:b]))


def _find_cues(k: Look) -> bytearray:
    """Fill k.cues. Returns a mask with 1 where a cue or an address stands: nobody reads the words of an address."""
    text = k.message.text
    taken = bytearray(len(text))
    for p in (w.URL, w.EMAIL, w.TARGET):
        for hit in p.finditer(text):
            taken[hit.start():hit.end()] = b"\x01" * (hit.end() - hit.start())
    for kind, patterns in w.PRESSURE_RX.items():
        for p in patterns:
            for hit in p.finditer(text):
                a, z = hit.span()
                own = k.own(a)
                if (any(taken[a:z]) or w.CALMED.search(own) or w.FORBIDS.search(k.before(a))
                        or any(w.BANS_SECTION.search(x) for x in k.sections[k.at(a)])
                        or (w.IN_A_CASE.search(own) and w.PROMPT.match(hit.group(0)))
                        or w.TIMED_OUT.search(own + hit.group(0)) or w.QUOTES_CROOKS.search(own) or w.CROOKS.search(k.around(a))
                        or w.WARNS.search(k.around(a))):
                    continue
                taken[a:z] = b"\x01" * (z - a)
                k.cues.append(Cue(kind, a, z, " ".join(hit.group(0).split())))
    k.cues.sort(key=lambda c: c.start)
    return taken


def look(m: Message) -> Look:
    spans = sentences(m.text)
    k = Look(m, spans, *_introductions(m.text, spans))
    taken = _find_cues(k)
    text = k.shown
    k.facts |= _dates(k, taken)
    if w.FREE.search(text) or has_price(text):
        k.facts.add("cost")
    if m.links or any(p.search(text) for p in (w.URL, w.EMAIL, w.PHONE)) or _blank(text, w.LINK_NAME):
        k.facts.add("check")
    if has_no(text, m.labels + m.beside_labels):
        k.facts.add("no")
    return k


def look_beside(messages: Sequence[Message]) -> List[Look]:
    """The strings of a catalogue. What one string says counts for every string of its key group, so each group is
    searched once as a whole, and not once for each of its strings."""
    shared: Dict[str, Set[str]] = {}
    looks = []
    for m in messages:
        k = look(m)
        if m.beside:
            if m.group not in shared:
                shared[m.group] = look(Message(m.path, m.group, (m.shown or m.text) + "\n\n" + m.beside)).facts
            k.facts |= shared[m.group]
        looks.append(k)
    return looks
