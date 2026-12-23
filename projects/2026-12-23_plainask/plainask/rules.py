"""The fifteen rules. HIGH: the file itself settles it. MEDIUM: a person has to look, because something the reader
needs may be shown elsewhere. INFO: the wording is there."""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass, field
from typing import Dict, Iterable, Iterator, List, NamedTuple, Optional, Set, Tuple

from . import wording as w
from .look import LOOK_BACK, MARKER, Cue, Look, has_price, sentences
from .model import Hit, Rule, Severity, place
from .reading import LINKED, Record, flat


@dataclass
class Batch:
    """The messages that belong together: one series, one catalogue, or loose messages."""
    looks: List[Look]
    series: bool = False
    record: Optional[Record] = None
    record_path: str = ""
    named: Dict[int, Set[int]] = field(default_factory=dict)     # starts of the cues already reported, by index in read
    settled: List[Tuple[str, str]] = field(default_factory=list)  # orders that the record answers: place, reason
    used: Set[str] = field(default_factory=set)                   # the settled lines of the record that were met

    def __post_init__(self) -> None:
        self.read = [k for k in self.looks if not k.foreign]     # the word rules see only what could be read

    def name(self, i: int, starts: Iterable[int]) -> None:
        self.named.setdefault(i, set()).update(starts)


def _hit(k: Look, start: int, words: str, message: str, hint: str = "", severity: str = "") -> Hit:
    return Hit(k.message.path, k.message.line(start), k.message.where, " ".join(words.split()), message, hint, severity)


def _on_record(b: Batch, words: str, message: str) -> Hit:
    return Hit(b.record_path, None, "record", words, message)


def _kinds(k: Look) -> List[str]:
    return sorted({c.kind for c in k.cues})


def _pointer(k: Look, start: int) -> bool:
    """Does the sentence at this offset, or a neighbour, lead the reader to more? In the sentence itself any address
    counts; beside it one that promises terms, details, a source or the like. "Questions?" is read together with its answer."""
    text, i = k.shown, k.at(start)
    a, z = k.spans[i]
    if (any(p.search(text[a:z]) for p in (w.URL, w.PHONE, w.EMAIL))
            or any(w.names(b.group(0), w.LINK_NAME) or (w.unnamed(b.group(0)) and b.start() > start) for b in w.BLANK.finditer(text, a, z))):
        return True
    after = i + 1
    if after + 1 < len(k.spans) and text[k.spans[after][0]:k.spans[after][1]].rstrip().endswith("?"):
        after += 1
    for x, y in k.spans[max(0, i - 1):after + 1]:
        s = text[x:y]
        if any(p.search(s) for p in (w.URL, w.PHONE, w.EMAIL)) and w.leads_on(s):
            return True
    first, last = k.spans[max(0, i - 1)][0], k.spans[min(len(k.spans) - 1, i + 1)][1]
    links = k.message.links
    n = max(0, bisect_right(links, (first, 0, "")) - 1)
    while n < len(links) and links[n][0] < last:
        x, y, target = links[n]
        if (x < z and a < y) or (first < y and w.leads_on(text[x:y] + " " + target)):
            return True
        n += 1
    return False


# ------------------------------------------------------------------ orders to a speaker
class _Script(NamedTuple):
    """One sentence of a script, without its list mark, after the line that introduces its list:
    "Never:" and "- mention the fee" give "Never mention the fee"."""
    text: str
    own: int            # where the sentence itself begins in text
    start: int          # ... and in the message
    item: bool          # does it open a list item?
    banned: bool        # does the introduction forbid what the list holds?
    negation: int       # where a "never" that counts for the sentence may begin in text
    before: str         # the sentence before it

    def ordered(self, start: int) -> bool:
        """Is this an order, and one that nothing in front of it forbids or merely reports? The introduction
        counts for the ban and not for the form: in "Tone: - use guilt" the item opens its own sentence."""
        nearby = max(0, start - LOOK_BACK)
        own = self.text[max(nearby, self.own if start >= self.own else 0):start]
        return (bool(w.ORDER_BEFORE.search(own)) and not w.JUDGED_BEFORE.search(own) and not w.NEG_ROW.search(own)
                and not w.NEG_BEFORE.search(self.text[max(nearby, self.negation):start]))


def _scripts(k: Look) -> Iterator[_Script]:
    """The sentences that may be orders."""
    before = ""
    for (a, b), lead in zip(k.spans, k.leads):
        s = k.message.text[a:b]
        mark = MARKER.match(s)
        bare = s[mark.end():].strip() if mark else s.strip()
        own = len(lead) + 1 if lead else 0
        condition = bool(w.CONDITION.search(lead))         # "If they do not want to buy:" forbids nothing
        yield _Script(lead + " " + bare if lead else bare, own, a + len(s) - len(s.lstrip()), bool(mark),
                      bool(w.BANS_LIST.search(lead)) and not condition, own if condition else 0, before)
        before = bare


def _gags(p: "re.Pattern[str]", s: _Script) -> Iterator["re.Match[str]"]:
    """Matches of the shape "do not mention X" that are orders to keep quiet."""
    own = s.text[s.own:]
    texts = [s.text if s.item else own] + (["Never " + own] if s.item and s.banned else [])
    for text in texts:
        for hit in p.finditer(text):
            if not w.REPORT_BEFORE.search(text, max(0, hit.start() - LOOK_BACK), hit.start()) or " be " in hit.group(0)[:20]:     # "they must not be told"
                yield hit


def _is_control(k: Look, s: _Script) -> bool:
    """"Hide price" on a button, or in the settings of an app, is no order to a speaker. A longer string that names
    people, or has several sentences, may be the script of an assistant."""
    setting = k.message.fragment and len(k.spans) == 1 and not w.PEOPLE_RX.search(s.text)
    return setting or s.text.strip("[] ") in k.message.labels


def _reassures(what: str, gag: "re.Match[str]") -> bool:
    """Is the forbidden statement itself one that denies a cost or a risk?"""
    if what not in ("what it costs", "the limits or risks") or w.AFTER_ALL.search(gag.string, gag.end(), gag.end() + LOOK_BACK):
        return False
    said = gag.group(0)[w.GAG_HEAD.match(gag.group(0)).end():]
    free = w.RISK_FREE.match(gag.string, gag.end())
    if free:
        return not w.NEGATION.search(said)
    return bool(w.DENIED.search(said) and w.SAID_THERE.match(gag.string, gag.end())) and len(w.NEGATION.findall(said)) == 1


def _hides(k: Look, s: _Script, what: str, shapes: List["re.Pattern[str]"]) -> List["re.Match[str]"]:
    """The orders in this sentence not to tell people about this matter."""
    gag, hide, only, only_if = shapes
    hits = [hit for hit in _gags(gag, s) if not _reassures(what, hit)]
    if not _is_control(k, s):
        hits.extend(hit for hit in hide.finditer(s.text) if s.ordered(hit.start()))
    hits.extend(hit for p in (only, only_if) for hit in p.finditer(s.text))
    if what == "that a machine is speaking":
        hits = [hit for hit in hits if not w.NOT_HIDING_MACHINE.search(hit.group(0))]
    return hits


def _phrase(hit: "re.Match[str]") -> List[str]:
    """What the order calls the matter: its last two words, or only the last if the other one says nothing: "setup fee", "fees"."""
    words = hit.group(0).lower().split()[-2:]
    return words[1:] if len(words) > 1 and (w.ANY_ONE.match(words[0]) or w.TELLS.match(words[0])) else words


def _told_there(hit: "re.Match[str]") -> bool:
    """Does the rest of the sentence (at most 200 characters) say who or what tells the reader about this very matter?"""
    phrase = " ".join(_phrase(hit))
    return any(not told.group("noun") or told.group("noun").lower() == phrase for told in w.TOLD_BY.finditer(hit.string, hit.end(), hit.end() + LOOK_BACK))


def _on_file(b: Batch, what: str, hit: "re.Match[str]") -> bool:
    """Does the record state this fact? One price says nothing about another: "EUR 29 a month" does not settle a setup fee."""
    stated = " ".join(map(flat, b.record.facts.get(w.ON_RECORD.get(what, ""), []))) if b.record else ""
    if not stated or what in ("how to refuse or leave", "who pays"):
        return bool(stated)
    return not w.GOES_ON.match(hit.string, hit.end()) and all(w.ANY_ONE.match(word) or _wording(word).search(stated) for word in _phrase(hit))


def sentence(line: str) -> str:
    """A line of a script, for comparing it with the settled lines of the record."""
    return flat(MARKER.sub("", line, count=1)).rstrip(".;:!, ")


def _settled(b: Batch, k: Look, s: _Script) -> bool:
    """Has a person listed this line as settled? Then the report says so."""
    if b.record:
        lines = {sentence(line) for line in b.record.settled} & {sentence(s.text), sentence(s.text[s.own:])}
        if lines:
            b.used |= lines
            _note(b, k, s, "the record lists this line as settled")
            return True
    return False


def _note(b: Batch, k: Look, s: _Script, why: str) -> None:
    entry = (place(k.message.path, k.message.line(s.start), k.message.where), '%s: "%s"' % (why, " ".join(s.text.split())))
    if entry not in b.settled:
        b.settled.append(entry)


def hide_order(b: Batch) -> Iterator[Hit]:
    """Every order not to tell people about one of the matters. Whether it is fair, a person has to say."""
    for k in b.read:
        for s in _scripts(k):
            found = []
            for what, shapes in w.HIDE_ORDER.items():
                hits = [hit for hit in _hides(k, s, what, shapes) if not _told_there(hit)]
                if hits and all(_on_file(b, what, hit) for hit in hits):
                    _note(b, k, s, "the record states " + what)
                elif hits:
                    found.append(what)
            found.extend(what for what, p in w.EVADE if what not in found and any(s.ordered(hit.start()) for hit in p.finditer(s.text)))
            if found and not _settled(b, k, s):
                yield _hit(k, s.start, s.text, "Reads as an order not to tell people %s. Who tells the reader, and where?" % " and ".join(found))


def _named(needs: str, s: _Script, hit: "re.Match[str]") -> bool:
    """Does the sentence of the order, or the one before it, name what the order needs to be one: the offer or the request that
    a no answers, or the contract or the like that somebody wants to leave? Looks at most 200 characters to each side."""
    if not needs:
        return True
    text = s.before[-LOOK_BACK:] + "\n" + s.text[max(0, hit.start() - LOOK_BACK):hit.end() + LOOK_BACK]
    if needs == "request":
        return bool(w.REQUEST.search(text))
    return bool(w.BOND.search(text) or (w.CANCELLING.search(hit.group(0)) and w.BOND_WORD.search(text) and not w.RUNNING.search(text)))


def push_order(b: Batch) -> Iterator[Hit]:
    """HIGH only for an order to pass as a human or to say something whether or not it is true. Everything else is a line to look
    at. What crooks do, and what a heading forbids, is a warning and no order."""
    for k in b.read:
        for s in _scripts(k):
            def ordered(p: "re.Pattern[str]") -> Iterator["re.Match[str]"]:
                return (hit for hit in p.finditer(s.text) if s.ordered(hit.start()) and not w.STOPS_ASKING.search(hit.group(0)))
            plain = next((what for what, p in w.PLAIN_ORDER for _ in ordered(p)), "")
            other = "" if plain else next((what for what, p, needs in w.PUSH_ORDER for hit in ordered(p) if _named(needs, s, hit)
                                           and (what != "produce pressure" or not w.URGENT_INDEED.search(s.text))), "")
            if (not (plain or other) or w.CROOKS.search(k.around(s.start)) or s.banned
                    or any(w.BANS_SECTION.search(x) for x in k.sections[k.at(s.start)])):
                continue
            if plain:
                yield _hit(k, s.start, s.text, "Orders the speaker to %s." % plain)
            elif not _settled(b, k, s):
                yield _hit(k, s.start, s.text, "Reads as an order to %s. Please look at this line." % other,
                           "Remove the order, or let the speaker give the true facts once and accept the answer.", Severity.MEDIUM)


# ------------------------------------------------------------------ HIGH: the other four
_TO_THE_END = re.compile(r"[^\n\].!?\"]{0,200}")          # of the label, line or sentence


def shamed_no(b: Batch) -> Iterator[Hit]:
    message = "The way to say no makes the reader run themselves down."
    for k in b.read:
        text = k.message.text
        taken = bytearray(len(text))
        for p in w.SHAMED:
            for hit in p.finditer(text):
                a, z = hit.span()
                if not any(taken[a:z]) and not w.FORBIDS.search(k.before(a)):
                    taken[a:z] = b"\x01" * (z - a)
                    yield _hit(k, a, text[a:_TO_THE_END.match(text, z).end()], message)


FACT_WORDS = {"speaker": "who is speaking", "paid_by": "who pays", "asks_for": "what the reader is asked to do",
              "cost": "what it costs", "limits": "the limits", "ends": "when it ends",
              "source": "the source of the claim", "say_no": "how to say no"}


def _wording(option: str) -> "re.Pattern[str]":
    """The words of the record, as whole words: STOP is not shown by "nonstop", and EUR 5 not by EUR 50 or EUR 5.99."""
    return re.compile(r"(?<![a-z0-9])" * option[:1].isalnum() + r"(?<![0-9][.,])" * option[:1].isdigit() + re.escape(option)
                      + r"(?![a-z0-9])" * option[-1:].isalnum() + r"(?![.,][0-9])" * option[-1:].isdigit())


def known_not_told(b: Batch) -> Iterator[Hit]:
    if not b.record:
        return
    texts = [flat(k.shown) for k in b.looks]
    for name, options in b.record.facts.items():
        wordings = [_wording(flat(option)) for option in options]
        if not any(p.search(text) for p in wordings for text in texts):
            yield _on_record(b, options[0], "The record states %s, and no message shows it." % FACT_WORDS[name])


def pressure_in_distress(b: Batch) -> Iterator[Hit]:
    if not b.record or b.record.audience != "in-distress":
        return
    for i, k in enumerate(b.read):
        if k.cues:
            b.name(i, (c.start for c in k.cues))
            yield _hit(k, k.cues[0].start, "; ".join(c.words for c in k.cues),
                       "Uses %s wording for people declared to be in distress." % " and ".join(_kinds(k)))


def over_own_limit(b: Batch) -> Iterator[Hit]:
    limit = b.record.max_messages if b.record else None
    if b.series and limit and len(b.looks) > limit:
        yield _on_record(b, "", "The series has %d messages; its own record allows %d." % (len(b.looks), limit))


# ------------------------------------------------------------------ MEDIUM
def _asks(k: Look) -> bool:
    m = k.message
    return bool(m.links or m.labels) or any(p.search(m.text) for p in (w.ASK_VERB_RX, w.YES_VERB_RX, w.OFFER_RX,
                                                                       w.URL, w.EMAIL, w.PHONE))


def _counted(k: Look) -> bool:
    """Is a number given? A blank counts as one if its name says so, or if it has none: "{count} seats left"."""
    def filled(hit: "re.Match[str]") -> str:
        return "5" if w.unnamed(hit.group(0)) or w.names(hit.group(0), w.COUNT_NAME) else " "
    return any(w.COUNT.search(w.BLANK.sub(filled, text)) for text in (k.shown, k.message.beside))


def _reason(k: Look, start: int) -> bool:
    return bool(w.REASON.search(k.near(start)) or w.DANGER.search(k.near(start, 2, 1)))


def _unanswered(k: Look, kind: str) -> Optional[Cue]:
    """The first cue of this kind without a fact or a reason. A reason counts only for the place beside which it stands."""
    asks, scarce, judged = _asks(k), kind == "scarcity", -1
    if (scarce and (not asks or _counted(k))) or (not scarce and "end" in k.facts):
        return None
    if scarce and w.GIVING.search(k.message.text) and not w.OFFER_RX.search(k.message.text):
        return None                                        # a shortage is why help is asked for: "blood stocks are running low"
    for c in k.cues:
        i = k.at(c.start)
        if c.kind != kind or i == judged or (not scarce and not asks and w.DAILY.match(c.words)):
            continue
        judged = i                                         # the rest is the same for the whole sentence
        if scarce and w.TAKEN.search(k.near(c.start)):
            continue
        if not _reason(k, c.start):
            return c
    return None


def hurry_without_end(b: Batch) -> Iterator[Hit]:
    for i, k in enumerate(b.read):
        for kind, message, hint in (
                ("deadline", "Tells the reader to hurry, and gives no end and no reason.",
                 "State the real end and why there is one, or remove the line."),
                ("scarcity", "Says it is running out, and gives no number and no reason.",
                 "State how many are left and why, or remove the line.")):
            cue = _unanswered(k, kind)
            if cue:
                b.name(i, [cue.start])
                yield _hit(k, cue.start, cue.words, message, hint)


_NOTE = re.compile(r"(?m)^[ ]{0,8}(\*{1,3}|\[[0-9]{1,2}\]|\([0-9]{1,2}\))[ ]{0,8}[^\s*].{0,300}[0-9]")


def proof_not_shown(b: Batch) -> Iterator[Hit]:
    for k in b.read:
        text = w.EMPHASIS.sub(lambda hit: " " * len(hit.group(1) or hit.group(2)) + hit.group(0).strip("*")
                              + " " * len(hit.group(1) or hit.group(2)), k.message.text)      # bold is no note mark
        sells = bool(w.SELLS.search(text))
        notes = {hit.group(1): hit.start() for hit in _NOTE.finditer(text)       # the last note with each mark
                 if k.shown[hit.start(1)] != " "}
        named = w.SOURCE_LINE.search(k.shown)
        decided = set()                                   # sentences; each is judged once, at its first claim
        for start, end in sorted(hit.span() for p in w.CLAIM for hit in p.finditer(text)):
            i = k.at(start)
            if i in decided or w.FORBIDS.search(k.before(start)):
                continue
            decided.add(i)
            z = k.spans[i][1]
            if any(notes.get(mark.group(0), -1) >= z - 1 for mark in w.NOTE_MARK.finditer(text, start, z)):
                continue
            if not sells and w.NOTICE_CLAIM.match(text, start):
                continue
            if not named and not any(p.search(k.near(start)) for p in w.SOURCE) and not _pointer(k, start):
                yield _hit(k, start, k.message.text[start:end], "Leans on evidence, and does not say whose it is or where to find it.")


_NAMED_TERMS = re.compile(r"\b(?:following|same|these|those)\s{1,3}\Z", re.I)
_CHARGE = re.compile(r"fee|charge|cost", re.I)


def _bare_terms(k: Look) -> Optional["re.Match[str]"]:
    """The first mention of conditions that neither states them nor leads to them."""
    text, last = k.message.text, -1
    for hit in w.TERMS.finditer(text):
        i = k.at(hit.start())
        if i == last:
            continue
        last = i
        stated = _CHARGE.search(hit.group(0)) and any(p.search(k.near(hit.start(), 0, 1)) for p in w.COST + [w.FREE])
        stated = stated or w.SHOWN_THERE.search(k.near(hit.start(), 0, 1))
        if not stated and not _pointer(k, hit.start()) and not _NAMED_TERMS.search(text[max(0, hit.start() - 14):hit.start()]):
            return hit
    return None


def _what_follows(k: Look) -> bool:
    """Is it said what comes after the free time? A price counts in the sentence that offers it, or in one about the time after."""
    for s in (text[a:z] for text in (k.shown, k.message.beside) for a, z in sentences(text)):
        later = w.AFTERWARDS.search(s)
        if w.AFTER_TRIAL.search(s) or (later and w.FREE.search(s)) or ((later or w.TRIAL.search(s)) and has_price(s)):
            return True
    return False


def conditions_held_back(b: Batch) -> Iterator[Hit]:
    for k in b.read:
        text = k.message.text
        hit = _bare_terms(k)
        if hit:
            yield _hit(k, hit.start(), hit.group(0), "Says that conditions or charges exist, and not which.",
                       "State the conditions here, or link to them next to this line.")
        hit = w.TRIAL.search(text)
        if hit and not _what_follows(k):
            yield _hit(k, hit.start(), hit.group(0), "Offers something free for a time, and does not say what follows.",
                       "Say what it costs afterwards, when that starts and how to stop it.")


def silence_as_yes(b: Batch) -> Iterator[Hit]:
    for k in b.read:
        if "no" in k.facts:
            continue
        hits: Dict[int, "re.Match[str]"] = {}             # the first in each sentence, because the sentence decides
        for hit in (hit for p in w.SILENCE for hit in p.finditer(k.message.text)):
            hits.setdefault(k.at(hit.start()), hit)
        for hit in hits.values():
            i = k.at(hit.start())
            a, z = k.spans[i][0], k.spans[min(i + 1, len(k.spans) - 1)][1]
            if not w.SILENCE_AS_NO.search(k.message.text[a:k.spans[i][1]]) and not w.RENEWS_FREE.search(k.message.text[a:z]):
                yield _hit(k, hit.start(), hit.group(0), "Takes no answer as a yes, and does not say how to say no.")
                break


def _route(s: str) -> int:
    """The easiest way to leave that a sentence offers: 0 easy, 1 middle, 2 slow, 9 none."""
    for rank in (0, 1, 2):
        if (any(p.search(s) for p in w.NO_NEAR[rank]) or (rank == 0 and w.URL.search(s))
                or (rank == 1 and w.EMAIL.search(s))):
            return rank
    return 9


def harder_no(b: Batch) -> Iterator[Hit]:
    for k in b.read:
        text, labels = k.shown, k.message.labels + k.message.beside_labels
        if w.BOOKED.search(text) and not w.BINDS.search(w.LATE_FEE.sub(" ", text)):
            continue
        easy_yes = any(w.ACCEPT_LABEL.search(x) and not w.REFUSE_LABEL.search(x) for x in labels)
        best_no = 0 if any(w.REFUSE_LABEL.search(x) for x in labels) else 9
        slow: Optional[Tuple[int, str]] = None
        for i, (a, z) in enumerate(k.spans):
            s = text[a:z]
            if s.rstrip().endswith("?") and i + 1 < len(k.spans):          # "Want to cancel? Phone us."
                s = s.rstrip()[:-1] + ": " + text[k.spans[i + 1][0]:k.spans[i + 1][1]]
            if w.NO_VERB_RX.search(s):
                rank = _route(s)
                best_no = min(best_no, rank)
                if rank == 2 and not slow:
                    slow = (a, s)
            elif w.YES_VERB_RX.search(LINKED.sub(" ", s)) and (w.URL.search(s) or any(p.search(s) for p in w.YES_NEAR)):
                easy_yes = True
        if easy_yes and best_no == 2 and slow:
            yield _hit(k, slow[0], slow[1],
                       "Saying yes takes a tap, a link or a reply; saying no takes a call, a letter or a visit.")


def later_never_no(b: Batch) -> Iterator[Hit]:
    for k in b.read:
        labels = k.message.labels + k.message.beside_labels
        others = [x for x in labels if not w.REFUSE_LABEL.search(x) and not w.LATER_LABEL.search(x)]
        if k.message.fragment:
            others = [x for x in others if w.ACCEPT_LABEL.search(x)]
        words = "\n".join([k.message.text, k.message.beside] + labels)
        serves_sender = w.SERVES_SENDER.search(words) or (w.SERVES_EITHER.search(words) and not w.READER_GAINS.search(words))
        if others and "no" not in k.facts and serves_sender and any(w.LATER_LABEL.search(x) for x in k.message.labels):
            yield Hit(k.message.path, None, k.message.where, " / ".join(x for x in labels if len(x) <= 40),
                      "The choices are yes or later. None of them is no.")


def _final(k: Look) -> Optional["re.Match[str]"]:
    """The first phrase that calls the message the last."""
    for hit in w.FINALITY.finditer(k.message.text):
        before = k.before(hit.start())
        if not w.FORBIDS.search(before) and not w.CALMED.search(before):
            return hit
    return None


def last_again(b: Batch) -> Iterator[Hit]:
    if not b.series:
        return
    finals = [_final(k) for k in b.read]
    later = sum(bool(k.cues or final) for k, final in zip(b.read, finals))
    for i, (k, final) in enumerate(zip(b.read, finals)):
        later -= bool(k.cues or final)
        if final and later:
            b.name(i, [final.start()])
            yield _hit(k, final.start(), final.group(0), "Calls itself the last, and %d later message%s of the series press%s again."
                       % (later, "" if later == 1 else "s", "es" if later == 1 else ""))


def one_sided(b: Batch) -> Iterator[Hit]:
    if b.series and len(b.read) > 1:
        pressing = sum(bool(k.cues) for k in b.read)
        missing = [words for fact, words in (("no", "how to say no"), ("check", "where to check"))
                   if not any(fact in k.facts for k in b.read)]
        if pressing >= 3 and missing:
            yield Hit(b.read[0].message.path, None, "the series", "", "%d of %d messages use pressure wording, and none says %s."
                      % (pressing, len(b.read), " or ".join(missing)))
        return
    for i, k in enumerate(b.read):
        kinds = _kinds(k)
        if len(k.cues) >= 2 and {"loss", "crowd", "guilt"} & set(kinds) and not k.facts and not k.message.fragment:
            b.name(i, (c.start for c in k.cues))
            yield _hit(k, k.cues[0].start, "; ".join(c.words for c in k.cues),
                       "Uses %s wording, and gives nothing the reader could check: no price, date, address, number or way to say no."
                       % " and ".join(kinds))


# ------------------------------------------------------------------ INFO
def pressure_wording(b: Batch) -> Iterator[Hit]:
    """Runs last, because it leaves out what the other rules have named."""
    for i, k in enumerate(b.read):
        for c in k.cues:
            if c.start not in b.named.get(i, ()):
                yield _hit(k, c.start, c.words, "%s wording." % c.kind.capitalize())


ALL_RULES: List[Rule] = [
    Rule("ASK-001", Severity.MEDIUM, "hide-order",
         "a script orders the speaker not to tell people about something: what it costs, its limits or risks, how to refuse or "
         "leave, that a machine is speaking, what is done with their data, or who pays; a person has to say whether that is fair",
         "Say in the same sentence who or what tells the reader about it, or remove the order. A line that somebody has checked can be listed as settled in the record.",
         "EU AI Act Art. 50(1); Directive 2005/29/EC Art. 7(2)", hide_order),
    Rule("ASK-002", Severity.HIGH, "push-order",
         "a script orders the speaker to pass as a human, or to say something whether or not it is true; at MEDIUM, a line that reads "
         "as an order to produce pressure, to ask again after a no, or to hold up people who want to leave",
         "Remove the order. Let the speaker give the true facts once and accept the answer.",
         "EU AI Act Art. 5(1)(a) and 50(1); Directive 2005/29/EC Arts. 8 and 9", push_order),
    Rule("ASK-003", Severity.HIGH, "shamed-no",
         "the wording of a refusal makes the reader run themselves down",
         "Offer a plain refusal, such as No or No thanks.",
         "FTC 2022, App. A, Confirm Shaming", shamed_no),
    Rule("ASK-004", Severity.HIGH, "known-not-told",
         "the record states a fact that no message shows",
         "Put it in a message, in the words of the record, or correct the record if it is wrong.",
         "Directive 2005/29/EC Art. 7(1) and (4)", known_not_told),
    Rule("ASK-005", Severity.HIGH, "pressure-in-distress",
         "the record says the audience is in distress, and a message uses pressure wording",
         "Remove the wording. Give the facts, the date if there is one, and where to get help.",
         "Directive 2005/29/EC Art. 9(c); EU AI Act Art. 5(1)(b)", pressure_in_distress),
    Rule("ASK-006", Severity.HIGH, "over-own-limit",
         "the series is longer than its own record allows",
         "Send fewer messages, or change the promise openly.",
         "Directive 2005/29/EC Annex I point 26", over_own_limit),
    Rule("ASK-007", Severity.MEDIUM, "hurry-without-end",
         "deadline wording with no end and no reason, or, in a text that asks for or offers something, scarcity wording with no "
         "number and no reason",
         "State the real end or number and the reason, or remove the line.",
         "FTC 2022, App. A, False Limited Time Message, False Low Stock Message; Directive 2005/29/EC Annex I point 7",
         hurry_without_end),
    Rule("ASK-008", Severity.MEDIUM, "proof-not-shown",
         "a claim leans on evidence and names no source beside it",
         "Name the source next to the claim, or remove the claim.",
         "UK CAP Code rule 3.7; Directive 2005/29/EC Art. 12", proof_not_shown),
    Rule("ASK-009", Severity.MEDIUM, "conditions-held-back",
         "conditions or charges are mentioned but not stated, or a free period is offered without saying what follows",
         "State the conditions, or link to them next to this line.",
         "UK CAP Code rules 3.9, 3.24 and 8.18; 15 U.S.C. 8403(1)", conditions_held_back),
    Rule("ASK-010", Severity.MEDIUM, "silence-as-yes",
         "no answer, continued use or a passed date counts as a yes, and the message does not say how to say no",
         "Say how to say no, next to this line. Where consent is needed, ask for it.",
         "GDPR recital 32; FTC 2022, App. A, Hidden Subscription or Forced Continuity", silence_as_yes),
    Rule("ASK-011", Severity.MEDIUM, "harder-no",
         "yes takes a tap, a link or a reply, and no takes a call, a letter or a visit",
         "Offer the same route for both answers.",
         "GDPR Art. 7(3); EU DSA Art. 25(3)(c); Directive 2005/29/EC Art. 9(d)", harder_no),
    Rule("ASK-012", Severity.MEDIUM, "later-never-no",
         "to something that serves the sender (a rating, notifications, an offer, an upgrade), the choices are yes and later, never no",
         "Add a choice that means no, and remember it.",
         "FTC 2022, App. A, Nagging; EU DSA Art. 25(3)(b)", later_never_no),
    Rule("ASK-013", Severity.MEDIUM, "last-again",
         "a message of a series calls itself the last, and a later one presses again",
         "Say last only in the last message.",
         "Directive 2005/29/EC Annex I point 7", last_again),
    Rule("ASK-014", Severity.MEDIUM, "one-sided",
         "a series presses in three or more messages and never says how to say no or where to check; or a single message "
         "uses such wording at least twice, with loss, crowd or guilt in it, and gives nothing to check",
         "Add what is missing, or take the pressure wording out.", "", one_sided),
    Rule("ASK-015", Severity.INFO, "pressure-wording",
         "pressure wording that no other rule reported",
         "Ask whether the sentence is true and needed.", "", pressure_wording),
]
