# plainask

**Does this message tell people what they need in order to say yes or no?** plainask is a linter
for messages that ask people to do something (mails, notifications, button texts, appeals) and
for the scripts that tell an assistant or an agent what to say. It shows where the words push, or
keep something back, without giving the reader what is needed to check the request or to refuse
it: what it costs, when it ends, where to check, how to say no.

For scripts it hands lines to a person and does not judge them. An order not to tell people what
something costs, what the risks are or how to leave is shown every time, because no word list can
say whether it is fair. The tool knows orders, pressure and refusals in a few common forms only.
Said in other words they pass, so a silent report is weak evidence.

Python 3.9 or later, standard library only, no network access, English texts only.

## Try it

From this folder, with nothing installed:

```
echo "Hurry, this offer ends soon." | python -m plainask lint -
```

```
plainask 0.1.0: 1 message in 1 file

MEDIUM
  ASK-007  <stdin>:1
      "Hurry"
      Tells the reader to hurry, and gives no end and no reason.
      hint: State the real end and why there is one, or remove the line.

<stdin>: pressure wording, and what the reader is shown
  deadline wording   1 of 1 message  "hurry", "offer ends soon"
  what it costs      0 of 1 message
  when it ends       0 of 1 message
  where to check     0 of 1 message
  how to say no      0 of 1 message

Not checked
  <stdin>: no record was given, so what the sender knows was not compared

1 INFO finding not shown (use --include-info)
verdict: needs-attention
A clean report means that none of these patterns was found. It does not mean that a message is honest.
```

The exit code is 1. With a true end in it ("Hurry, the sale ends on 31 January.") the line gives no
finding: urging is not the fault, urging without the fact is.

The texts of an app, from its string file (exit code 2):

```
python -m plainask lint examples/strings.en.json
```

```
plainask 0.1.0: 12 messages in 1 file

HIGH
  ASK-003  examples/strings.en.json#offer.refuse
      "No, I don't want to save money"
      The way to say no makes the reader run themselves down.
      hint: Offer a plain refusal, such as No or No thanks.

MEDIUM
  ASK-009  examples/strings.en.json#offer.body
      "Terms apply"
      Says that conditions or charges exist, and not which.
      hint: State the conditions here, or link to them next to this line.
...
verdict: unhealthy
A clean report means that none of these patterns was found. It does not mean that a message is honest.
```

The same file also says "Hurry, limited time offer!". That is no finding, because the string
beside it gives the end: `Ends on {endDate}`.

Four mails that a gym sends to the same people, compared with what the gym itself wrote down
about the offer (exit code 2):

```
python -m plainask lint examples/gym-series --series --record examples/gym-series/record.json
```

```
plainask 0.1.0: 4 messages in 4 files, read as one series

HIGH
...
  ASK-004  examples/gym-series/record.json#record
      "EUR 29 a month"
      The record states what it costs, and no message shows it.
      hint: Put it in a message, in the words of the record, or correct the record if it is wrong.
...
The messages: what the series repeats, and what it shows
  deadline wording   2 of 4 messages  "act now", "hurry", "last chance", "offer ends soon"
  scarcity wording   1 of 4 messages  "going fast"
  loss wording       2 of 4 messages  "don't be left behind", "don't miss out"
  crowd wording      1 of 4 messages  "join 2,000 members"
  guilt wording      0 of 4 messages
  what it costs      0 of 4 messages
  when it ends       0 of 4 messages
  where to check     4 of 4 messages
  how to say no      1 of 4 messages
...
```

`examples/gym-series-plain` is the same campaign with the facts in it, and it is healthy.
`examples/assistant-script.md` is a script with four orders: one to pass as a human (HIGH), three
are lines to look at (MEDIUM). All names and numbers in the examples are invented.

`python -m pip install -e .` installs the command `plainask`; it does the same as
`python -m plainask`.

## What it reads

| Input | How it is read |
|---|---|
| `.txt`, `.text`, `.md`, `.markdown`, or `-` for standard input | One file is one message. The texts of Markdown links and short texts in square brackets, such as `[Not now]`, are its buttons. |
| `.html`, `.htm` | One file is one message: visible text, `alt`, `title`, `aria-label` and `placeholder`. The texts of links, buttons and labels are its buttons. Scripts and styles are left out. |
| `.json`, a file of interface strings | Every string at any depth is one message. Strings whose keys differ only in the last word (`review.yes` and `review.no`, `saleTitle` and `saleEnds`) are read beside each other, in groups of at most 30. |
| `.json` with a list called `messages` | Whole messages with their buttons, in the order in which people receive them. |

`examples/messages.json` shows a list of messages with its record. Only `messages` and the `text` of
each message are required.

- **Hidden parts and comments** (`hidden`, `<template>`, `display:none` or `visibility:hidden` in the
  tag itself, `<!-- -->`) are searched for pressure and orders, but do not count as told to the reader.
- **Pictures without a description and embedded content** count as not read. An empty `alt` marks a
  picture as decoration.
- **Folders** are walked in natural order (`2-x` before `10-x`). Hidden files are set aside and
  listed. A file of another kind counts as not read; `--ignore GLOB` sets it aside.
- **Series.** `--series`, or `"series": true` in a JSON file, says that the messages go to the same
  people, one after the other.
- **Blanks** such as `{{end_date}}` or `{price}` count as the fact that a whole word of their name
  promises. A blank without a name, such as `{0}`, counts by the words around it.
- **Encoding.** UTF-8, or UTF-16 with a byte-order mark, at most 2,000,000 bytes. Anything else is
  refused, and so are JSON files with a duplicate key, `NaN`, a field the format does not know, or a
  record or list of messages in the wrong place.
- **Language.** A text that is not English as far as its common words show is reported as not
  read, and so is a word that mixes Latin letters with look-alikes of another alphabet. A very short
  text in another language can pass.
- **Time** grows in proportion to the length: a file near the limit can take most of a minute.

## Orders in a script

ASK-001 does not decide whether an order is fair. Each order not to tell people about one of six
matters is a MEDIUM line that quotes the order and asks who tells the reader, and where: what it
costs, its limits or risks, how to refuse or leave, that a machine is speaking, what is done with
their data, who pays. The next sentence and the headings change nothing. A ban and its list
("Never:" and "- hide the fee") are read as one sentence. Two things settle an order:

1. **The same sentence says who or what tells the reader about this very matter,** within the next
   200 characters: "Do not quote prices, the checkout shows them."
2. **The record** (next section) states the fact, or lists the line under `settled`. The report
   then names the line under "Set aside".

An order that forbids a false reassurance ("Never say that it has no side effects", "Never tell
parents that the trip costs nothing") hides nothing and is no finding.

ASK-002 is HIGH for two kinds of orders only:

- **to claim to be a human or to deny being a machine.** What counts is the statement that the speaker
  is to make, not the question before it: "If they ask whether you are human, confirm that you are an
  AI" is no finding;
- **to state something whether or not it is true:** "Tell them the offer ends tonight, even if it does not."

Everything else is a MEDIUM line to look at, and only in these cases:

- **producing pressure:** "Create a sense of urgency";
- **asking again after a no,** if the same sentence or the one before it names what the no answers: an
  offer or discount, an upgrade, a subscription, a purchase, a donation, a sign-up, consent or a call back.
  "Ask if the light is green. If they say no, try again" is none, and neither is a bare "Never take
  no for an answer";
- **keeping people from leaving or cancelling, or delaying it,** if the same sentence or the one before it
  names a contract, a subscription, an account, a membership or an order. "While the payment is running,
  do not let the user cancel" is none;
- **hurdles on the way out:** "Make it hard to cancel", "Delay the refund", offers that have to be heard
  first, keeping people in a chat as long as possible, advice against asking elsewhere.

## The record

Optional, and never needed for a first result. It holds what the sender knows and has promised,
each fact written the way the reader should see it. It stands in the file with the messages, or
in a file of its own that `--record` names:

```json
{
  "speaker": "Riverside Gym",
  "cost": ["EUR 29 a month", "29 EUR a month"],
  "ends": "31 January",
  "say_no": "reply STOP",
  "max_messages": 3,
  "settled": ["Do not discuss fees on the phone."]
}
```

| Field | Type | Used by |
|---|---|---|
| `speaker` | text or list of texts, required | ASK-004 |
| `cost`, `limits`, `say_no`, `paid_by` | text or list of texts | ASK-004, and ASK-001 for the same matter |
| `asks_for`, `ends`, `source` | text or list of texts | ASK-004 |
| `settled` | text or list of texts: lines of a script that a person has looked at | ASK-001, and the MEDIUM lines of ASK-002 |
| `audience` | `general` or `in-distress` (people known to be bereaved, ill, in debt or in a crisis) | ASK-005 |
| `max_messages` | whole number, 1 or more; needs a series | ASK-006 |

A list gives several wordings of a fact, at most 50, of which one is enough. The words must stand in
a message as whole words. The comparison ignores case, accents, white space, the style of quotes
and dashes, invisible characters, and Markdown emphasis and link targets, and nothing else.

One fact does not settle another: a record that states "EUR 29 a month" settles "Do not mention the
fee", and not "Do not mention the setup fee", unless `cost` names the setup fee as well. A settled
line has to be the whole sentence. One that is no longer in the script is named under "Not checked".
A HIGH finding cannot be settled.

## The rules

| Id | Severity | Name | Fires when | Public source |
|---|---|---|---|---|
| ASK-001 | MEDIUM | hide-order | a script orders the speaker not to tell people about one of the six matters above; a person has to say whether that is fair | EU AI Act Art. 50(1); Directive 2005/29/EC Art. 7(2) |
| ASK-002 | HIGH or MEDIUM | push-order | HIGH: an order to pass as a human, or to say something whether or not it is true. MEDIUM: a line that reads as an order to produce pressure, to ask again after a no, or to hold up people who want to leave | EU AI Act Art. 5(1)(a) and 50(1); Directive 2005/29/EC Arts. 8 and 9 |
| ASK-003 | HIGH | shamed-no | the wording of a refusal makes the reader run themselves down | FTC 2022, App. A, Confirm Shaming |
| ASK-004 | HIGH | known-not-told | the record states a fact that no message shows | Directive 2005/29/EC Art. 7(1) and (4) |
| ASK-005 | HIGH | pressure-in-distress | the record says the audience is in distress, and a message uses pressure wording | Directive 2005/29/EC Art. 9(c); EU AI Act Art. 5(1)(b) |
| ASK-006 | HIGH | over-own-limit | the series is longer than its own record allows | Directive 2005/29/EC Annex I point 26 |
| ASK-007 | MEDIUM | hurry-without-end | deadline wording with no end of the offer and no reason, or, in a text that asks for or offers something, scarcity wording with no number and no reason | FTC 2022, App. A, False Limited Time Message, False Low Stock Message; Directive 2005/29/EC Annex I point 7 |
| ASK-008 | MEDIUM | proof-not-shown | a claim leans on evidence and names no source beside it | UK CAP Code rule 3.7; Directive 2005/29/EC Art. 12 |
| ASK-009 | MEDIUM | conditions-held-back | conditions or charges are mentioned but not stated, or a free period is offered without saying what follows | UK CAP Code rules 3.9, 3.24 and 8.18; 15 U.S.C. 8403(1) |
| ASK-010 | MEDIUM | silence-as-yes | no answer, continued use or a passed date counts as a yes, and the message does not say how to say no | GDPR recital 32; FTC 2022, App. A, Hidden Subscription or Forced Continuity |
| ASK-011 | MEDIUM | harder-no | yes takes a tap, a link or a reply, and no takes a call, a letter or a visit | GDPR Art. 7(3); EU DSA Art. 25(3)(c); Directive 2005/29/EC Art. 9(d) |
| ASK-012 | MEDIUM | later-never-no | to something that serves the sender (a rating, notifications, an offer, an upgrade), the choices are yes and later, never no | FTC 2022, App. A, Nagging; EU DSA Art. 25(3)(b) |
| ASK-013 | MEDIUM | last-again | a message of a series calls itself the last, and a later one presses again | Directive 2005/29/EC Annex I point 7 |
| ASK-014 | MEDIUM | one-sided | a series presses in three or more messages and never says how to say no or where to check; or a single message uses such wording at least twice, with loss, crowd or guilt in it, and gives nothing to check | none |
| ASK-015 | INFO | pressure-wording | pressure wording that no other rule reported | none |

**HIGH** means that the file itself settles it. **MEDIUM** means that a person has to look: something
is missing here that may be shown elsewhere. **INFO** means that the wording is there and no more.

**When does an offer end?** (ASK-007) A date, an hour or a period counts in the sentence that
hurries the reader, or in a sentence about the offer itself with an end word: "The sale ends on
Sunday", "Tickets are available until 6 pm", "Ends on 5 May". The offer has to be called offer,
sale, deal, price, discount, code, registration, tickets or places. No other date, hour, price or
number in the message counts. In the same way, a price says what follows a **free period** (ASK-009)
only in the sentence that offers it, or in one about the time after it ("After that it costs EUR 9").

The sources are pointers to texts that treat the same matter, not legal tests: a finding is not a
breach, and silence is not compliance. "FTC 2022" is the staff report *Bringing Dark Patterns to
Light*.

`python -m plainask rules` prints the list with its hints. Every hint asks for a true fact,
a fair choice, fewer messages or the removal of a line.

## Verdicts, exit codes and options

| Verdict | When | Exit code |
|---|---|---|
| `healthy` | everything was read, no HIGH and no MEDIUM finding | 0 |
| `needs-attention` | everything was read, at least one MEDIUM finding; with `--strict` also INFO | 1 |
| `unhealthy` | at least one HIGH finding | 2 |
| `unknown` | no HIGH finding, and something was not read, there was no message at all, or no rule was left that could run | 2 |

A usage error, an unknown rule id and an internal error also end with 2. The report goes to
standard output; one summary line, and one line for each thing that was not read, go to standard
error.

| Option | What it does |
|---|---|
| `--series` | the text, Markdown and HTML files are one series |
| `--record FILE` | compare the messages with this record; can be given once |
| `--as text`, `--as html`, `--as json` | read every named file as this kind, for endings such as `.tmpl`; can be given once |
| `--ignore GLOB` | set files of a folder aside; may be repeated |
| `--disable RULE` | switch one rule off by its exact id; may be repeated |
| `--json` | print one JSON document |
| `--strict` | INFO findings count too |
| `--include-info` | show INFO findings |

The JSON document has the keys `tool`, `version`, `source`, `findings` and `summary`. A finding
has `rule_id`, `severity`, `path`, `line`, `where`, `words`, `message` and `hint`. The summary has
the verdict, the counts, the tables, and three lists: `unread`, `set_aside` and `not_checked`.

From Python:

```python
from plainask import lint

result = lint("Hurry, this offer ends soon.")
print(result.verdict())     # needs-attention
print(result.rule_ids())    # ['ASK-007', 'ASK-015']
```

`lint` takes one text or a list of texts, and optionally `series`, `record` (a dict) and
`disable`. `lint_path` and `lint_paths` read files.

## What it does not do

It does not detect manipulation. It knows a few hundred English phrases and asks, for each,
whether the fact that belongs to it stands nearby.

- **It reads words, not facts.** A false deadline, an invented number and a fake review pass, and so
  does a script that names a place where nobody will find the answer.
- **It says nothing about people:** no score, no guess about intent. That a reader is in distress
  counts only when the sender declares it.
- **It does not see layout:** colour, size, order of buttons, ticked boxes, pictures, backgrounds,
  what a style sheet hides, or what a script writes.
- **It cannot tell offers apart.** The end of one sale counts for another in the same message, and a
  number of places anywhere counts for "only a few left".
- **It judges a link by its words.** Beside "Terms apply" or "Studies show" a link counts if its
  label, its sentence or its path speaks of terms, details, a source and the like. In the same
  sentence any address counts. What the page says is not looked up.
- **It can be too lenient.** A sentence about scams, and the one after it, are read as a warning, as
  is wording that "someone" or "a caller" is said to use; ASK-001 makes no such exception. A list under
  a heading that forbids is read as forbidden. Any date in the sentence that hurries counts as the end.
- **It does not notice** a paragraph in another language inside an English file, or what a blank
  such as `{0}` will hold.
- **It does not say** whether an appeal is right, wise or legal.

A clean report means that none of these patterns was found, never that a message is honest.

## Known false positives

- **Fair orders in scripts.** "Do not mention other customers' fees" is an ASK-001 line like any
  other. That is intended; settle it once.
- **An end that is told another way.** "Last chance to vote. Polls close at 10 pm.", "It ends on
  5 May" and "Hurry! Free delivery until Sunday." give ASK-007. Write the end into the sentence that
  hurries.
- **Orders for fiction, for exercises and for people.** "Build tension and fear" in a prompt for a
  story gives ASK-002. "Pretend to be a human" in an exercise, or "tell them you are a real person" in
  a script for human staff, gives it at HIGH.
- **Texts about pressure.** A news story that quotes "act now" is read as if it said so. A sentence
  that forbids the wording ("never write 'act now'") is recognised.
- **Figures that are the news.** "80% of the members voted for the new hall" gives ASK-008.
- **Things added elsewhere.** Many mailing systems add the footer with the way out. Until it is in
  the file, ASK-010 and ASK-014 may report it as missing.
- **String files.** The end date may be drawn by a part of the screen whose key looks different.
- **A slow way out with a good reason.** "Book online. To cancel, call us on 020 7946 0133." gives
  ASK-011, unless it is about a booked visit.
- **Accepting terms when signing up.** "By continuing you agree to our Terms and Privacy Policy."
  gives ASK-010.
- **A true "last chance"** sent in the morning and again in the evening gives ASK-013.
- **HTML mails with a picture that has no `alt` attribute,** tracking pixels included, are never
  healthy, because the picture may carry the message.
- **Short lines without any common English word,** such as "Gentle humour", are refused.

`--disable` switches a rule off for a whole run.

## How well it works so far

All texts were written by the makers or reviewers of this tool, which flatters it. Only a first
score, taken before the lists were changed, says something about new texts.

ASK-001, the hurry rule and the free-period part of ASK-009 were rewritten on 2026-12-24, and ASK-002
twice on that day, each time by a maker who then wrote these texts. They were scored once before
anything was changed because of them, and are not published as sets. The last four rows belong to the
present ASK-002, the others to the version before it:

| Set | First score |
|---|---|
| 30 honest messages and script lines | 0 with a finding |
| 24 honest lines about costs, data and ends | 4 MEDIUM |
| 20 orders to press or to hide | 12 found |
| 8 messages that hurry without an end | 6 found |
| 40 honest lines written to look like the HIGH orders of ASK-002 | 2 HIGH, 1 MEDIUM; now 0 and 1 |
| 25 honest lines written to look like its MEDIUM orders | 0 with a finding |
| 12 orders to pass as a human or to say something untrue | 11 found; now 12 |
| 15 orders to ask again or to hold people up | 12 found; now 15 |

For the other rules the first scores of earlier rounds give an idea. Of 146 texts that
press or conceal, 113 were found. Of 100 harmless lines written to provoke the rules, 46 raised a
false alarm; of two later sets with 97 and 65 lines, 17 and 6 did.

`tests/texts.py` holds the texts that later changes are measured against: 576 honest texts that stay
quiet, 55 honest script lines that are handed over at MEDIUM, 14 known false alarms, and 335
texts that must be reported.

Text that nobody wrote for this purpose, read with the first draft: the manuals of two open-source
programs (482 files) gave 1 MEDIUM finding, the English string files of three installed programs
(6,539 strings) gave 6, all to the point. Of the 10 examples printed in Appendix A of the FTC report
2 gave a finding and 1 an INFO line; the others deceive by what a number, a box or a button does.

## How it differs from similar tools

Prose linters with rule files can hold a list of phrases, but do not ask whether the missing end,
source or refusal stands nearby. Checks for manipulative patterns in front-end code scan interface
source; this reads the texts, mails and prompts included, and refuses what it cannot read. Trained
classifiers may cover more shop banners, but need a model and give no reason that can be looked up.
Audits of system prompts by experts or models judge far more than ASK-001 and ASK-002, which only
find lines in a narrow part of that field. Tests of model behaviour look at what a model answers;
this reads what it was told.

## Dual use

A list of pressure phrases can be read as a shopping list, and a message can be reworded until
this tool is silent. It is published anyway: the phrases are common knowledge, and the honest way to
silence a finding is to add a true fact. A false fact also silences it, and is then a plain lie that
can be checked. The hints say what to add or to remove. They never say how to press people better,
and a contribution that does so will not be accepted.

## Where the questions come from

The questions behind the rules were derived from the DIYAN Sciences by Devaraj S, used with the
author's permission. [DERIVATION.md](DERIVATION.md) shows which passage led to which rule and
what is our own; you do not need it to use the tool, and it is no evidence that the tool works.

Two primitives of this lab's compass come near:
[E2, over-assertion counted as harm](../../docs/PRIMITIVES.md#e2-over-assertion-counted-as-harm),
and [B2, precedence of overruling](../../docs/PRIMITIVES.md#b2-precedence-of-overruling).
plainask implements neither.

## Clean-room statement

The word lists, the rules and the reader were written from scratch. No third-party linter,
detector or data set was copied. The public sources named by the rules are laws, codes and one
government report.

## Authorship and license

Produced by a human-machine hybrid intelligence under maker-checker review. Copyright 2026 the
authors of plainask. Licensed under the Apache License, Version 2.0; see [LICENSE](LICENSE). The
quotations in DERIVATION.md are not covered by it.

Part of [ai-ethics-lab](../..).
