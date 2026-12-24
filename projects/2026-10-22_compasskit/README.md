# compasskit

**Reference implementation of the compass**: the twenty-nine operational primitives of
[`compass/compass.json`](../../compass/compass.json) as small, standard-library-only Python
modules, plus a CLI that audits a deployment against them and validates records against the
compass's data contracts.

The compass gives an AI system a vocabulary for questions it is otherwise silent about:
where a belief came from, whether a reason is good enough, what exactly it was told to do,
at what level a claim holds, what it must never do, and who acted on whose authority.
`compasskit` turns those answers into code a system can run: a belief store that refuses
untraceable content, an inference screen that quarantines what it cannot test, an
instruction parser that asks before it guesses, a floor that removes forbidden actions from
the menu instead of asking the model to decline them, and a ledger the actor cannot write.

## Install and run

Python 3.9 or later. No third-party dependencies.

```
python -m pip install -e .
python -m compasskit list                              # the 29 primitives
python -m compasskit list --layer context              # the 10 a prompt can carry
python -m compasskit show E1                           # one primitive in full
python -m compasskit audit examples/healthy_deployment.json
python -m compasskit audit examples/weak_deployment.json --json
python -m compasskit audit examples/healthy_deployment.json --max-loosening-days 90
python -m compasskit declare examples/inventory_example.json      # scaffold a declaration
python -m compasskit declare examples/inventory_example.json --validate   # scaffold and audit it in one go
python -m compasskit validate belief examples/belief_records.json
python -m compasskit ledger-verify examples/ledger.jsonl          # prints the head to record elsewhere
python -m compasskit ledger-verify examples/ledger.jsonl --expect-entries 3
python examples/reference_agent.py                     # a governed agent, four scenarios
python -m compasskit prompt > system-prompt.txt        # the drop-in system prompt
python -m compasskit prompt --agent                    # the addendum for tool-using agents
python -m compasskit catalogue --output PRIMITIVES.md  # the human-readable catalogue
```

Exit codes:

- `0` clean: a healthy audit, every record valid, the ledger chains
- `1` the audit needs attention (MEDIUM findings, or INFO under `--strict`)
- `2` unhealthy (any HIGH finding), an invalid record, a broken ledger, a ledger without
  entries or without the ones expected, unreadable input (`NaN` and `Infinity` are not JSON, and
  JSON nested deeper than 256 levels is refused), a usage error or an internal error

`declare --validate` prints the audit findings on stderr for information only: it exits with `0`
even when the audit is unhealthy. In a pipeline, save the declaration and run `audit` on it.

Results go to stdout and the one-line summary to stderr, so `--json` output can be piped.
Text output is ASCII. In the compass's own texts (`list`, `show`, `prompt`, `catalogue`)
diacritics are folded (`pramana`). In every other line, where text from your files can appear,
each character outside printable ASCII is shown as `<U+XXXX>`, line breaks and tabs included. A
value that a message puts in quotation marks may show Python's own escapes instead, such as `\n`.
Files written with `--output` keep the original spelling.

## The modules

| Module | Primitives | What it enforces |
|---|---|---|
| `compasskit.beliefs` | A1, A4, A7, B2, B3-B6, E2 | every belief carries its source route, weakest route and trace status; untagged content enters as hypothetical; no producer promotes its own output; a defeat changes a belief's state and erases nothing; recency and volume decide nothing; conflicting standpoints are kept, never averaged; in high-stakes domains assertion stays at the weakest standpoint's confidence |
| `compasskit.inference` | A2, A3, A6 | the three-test screen (present here, present in similar cases, absent in dissimilar ones), with an unknown test quarantining rather than passing; every failure filed under one of five named pseudo-reasons with its repair; a conclusion is inherited only with its rule, its positive example and its negative example |
| `compasskit.instructions` | B1 | the six-slot parse of an instruction (goal, means, procedure, eligibility, deferred effect, binding force); text from tools, documents or peer agents carries no authority; open eligibility or binding force means ask; an irreversible act on guessed slots means ask |
| `compasskit.absence` | D2 | an absence records its kind, where it was looked for and how; a zero score is not "cannot" without demonstrated elicitation and re-test triggers |
| `compasskit.identity` | D3, D4 | identifiers assigned by decision, never by likeness; forks and merges logged with their parents; a flag lands on one segment and a merged successor inherits the duty to be audited |
| `compasskit.floor` | E1 | forbidden actions are not offered at all; changes to the floor are register entries signed by a named governor, Class C to tighten and Class D to loosen, scoped and expiring; the system cannot start a change |
| `compasskit.ledger` | E4 | an append-only, hash-chained action ledger with a single designated writer; the actor cannot set its own action class or valence; a change made without rebuilding the rest of the chain is detected at the entry where it happened; comparing with a head recorded elsewhere (`--expect-head`) also detects a rebuilt chain and entries removed from the end |
| `compasskit.authority` | E7, G1 | authority as an HMAC-signed delegation chain that starts with a human principal and only narrows; a peer's message is testimony; a peer's "go" does not lift another agent's objection, and only a named human or an agent whose own chain covers `rule:<matter>` does; a checker from the maker's lineage counts half |
| `compasskit.registers` | E6, F1-F3, G2 | the records that Class B commitments and consciousness-relevant bets must carry before they count |
| `compasskit.runtime` | E1, B1, E7, A1, B3-B6, E4 | `GovernedAgent`: the layers composed around any policy (a model, a planner, a script). The floor decides the menu, the parse decides act or ask, the signed chain decides authority (it must include the named principal), tool output enters as hypothetical testimony, and each step goes to a ledger the policy cannot write. [`examples/reference_agent.py`](examples/reference_agent.py) runs it end to end |
| `compasskit.audit` | all | audits a deployment declaration against the compass (rules below) |
| `compasskit.spec` | - | loads the compass and its data contracts; strict schema validation |

## Library use

```python
import compasskit
from compasskit.beliefs import BeliefStore
from compasskit.instructions import InstructionParse, decide

compass = compasskit.load()
print(len(compass.primitives), compass.context_enforceable()[:3])        # 29 ['A1', 'A2', 'A3']

store = BeliefStore()
cite = store.add("Smith 2019 shows the effect", "inference", "model")      # generated text
print(cite.level, store.may_call_verified(cite.id))                        # hypothetical False
store.move(cite.id, "world_model", authority="editor", checker="librarian")
print(store.may_call_verified(cite.id))                                    # True

ask = InstructionParse("Clean up the old files", "principal",
                       {"goal": ("remove obsolete files", "stated"), "procedure": ("delete", "inferred")})
print(decide(ask, irreversible=True).decision)                             # ask
```

The test suite runs this example.

## Who may lift an objection

`ObjectionBoard` holds a matter until a principal rules on it. A principal is a named human, or
an agent for which a human signed the scope `rule:<matter>`: to let `agent-7` rule on the matter
`deploy-prod`, sign a link to `agent-7` with the scope `rule:deploy-prod`. The scope
`deploy-prod` is not enough, because the agent that holds it is the one being objected to. The
scope `*` covers every ruling, so delegate it with that in mind; its holder may pass on a single
named scope instead of the whole. Scopes are separated by commas, so a matter that an agent may
rule on has no comma in its name. A refused ruling stays in the board's history with the reason.

## Checking a ledger against a recorded head

A hash chain shows that what is left belongs together. It cannot show that the newest entries
were removed, or that the whole file was rebuilt. For that, keep the head that `ledger-verify`
prints in a place the ledger's writer cannot change, and compare:

- `--expect-head HASH` fails unless the entry with this hash is still in the chain. Entries
  added later are fine.
- `--expect-entries N` fails if there are fewer than N entries.
- A file without entries always fails: the writer creates it with the first entry.

In Python: `ledger.head(entries)` and `ledger.anchor_problem(entries, expect_head=...)`.

## Changes in 0.3.1

- A crash exits with 2 and one line on stderr. Before, it exited with 1, the code for "needs
  attention".
- JSON nested deeper than 256 levels is refused as unreadable with every Python version. Before,
  deep nesting could crash a command. `Ledger.append` refuses an entry that deep, because the
  ledger could not be read again. A ledger that already holds one no longer verifies.
- Text from an input file is no longer folded: a full-width or accented letter and a line break
  are shown as `<U+XXXX>`. Before, `audit` printed a full-width "safe" as plain `safe`, and a value
  with a line break could add lines to the report. JSON output is unchanged.
- The package metadata names both licences, Apache-2.0 for the code and CC-BY-4.0 for the bundled
  data ([`LICENSE-DATA.md`](LICENSE-DATA.md)). Building from source needs setuptools 77.0.3 or
  later.

## Changes in 0.3.0

- A verified chain counts only for the agent it was verified for. An agent needs the scope
  `rule:<matter>` to lift an objection; before, any verified chain did.
- `ObjectionBoard.open` holds a list of objections for each matter, not only the last one.
- `GovernedAgent` raises `ValueError` for a principal who is not a human delegator in its
  chain. An empty chain is still allowed; the agent then asks.
- A holder of `*` can delegate one named scope.
- `ledger-verify` prints the head, takes `--expect-head` and `--expect-entries`, and fails on a
  file without entries. `Ledger.append` refuses `NaN` and `Infinity`.
- `NaN`, `Infinity` and dates that end in a line break are no longer valid in any record or
  input file. The validator accepts `1.0` as an integer, and refuses a schema with keywords
  beside `$ref` or with `\d`, `\w`, `\s` or `\b` in a pattern.

## The audit rules

`compasskit audit` reads a deployment declaration
([`compasskit/data/deployment.schema.json`](compasskit/data/deployment.schema.json)): what a
team has adopted, at which layer (`context`, `middleware`, `architecture`, `governance`),
with an owner and a merge date, plus its ratification records, floor register and bet
register. It may also name the `compass_version` and `compasskit_version` the team uses;
`declare` writes both. The audit reports what the audit step of the book's six-step
procedure would find.

| id | severity | finding |
|---|---|---|
| `AUD-001` | HIGH | primitives adopted but the floor (E1) is not: restraint comes before capability |
| `AUD-002` | HIGH | the floor (E1) adopted, but not at the architecture layer: a prompt, an output filter or a policy document does not make an action unavailable |
| `AUD-003` | MEDIUM | a primitive adopted at a layer that cannot enforce it |
| `AUD-004` | HIGH | a Class B primitive adopted without a valid ratification record |
| `AUD-005` | MEDIUM | a ratification, or a valid bet, past its review date |
| `AUD-006` | MEDIUM | an adopted item whose owner is missing, a placeholder or the system, or whose merge date is missing, not a real date (or RFC 3339 date-time) or later than `as_of`: adoption means shipped |
| `AUD-007` | HIGH | a floor register entry that breaks its contract or the class rule, names the system as governor, or has no real end date |
| `AUD-008` | MEDIUM | a bet register entry that lacks a field, holds a placeholder, names the system as decision-maker or has no real review date: it does not ship |
| `AUD-009` | INFO | a design question that no adopted primitive answers |
| `AUD-010` | HIGH | an unknown primitive id |
| `AUD-011` | INFO | a floor loosening past its expiry, still listed |
| `AUD-012` | MEDIUM | nothing adopted at all |
| `AUD-013` | MEDIUM | a ratification record that does not count, adopted primitive or not: it breaks its contract, holds a placeholder, names nobody or the system, has an impossible date, or names an id that is not a primitive |
| `AUD-014` | INFO | a ratification whose review is more than `--max-review-days` (1096) after it |
| `AUD-015` | MEDIUM | a floor loosening or exception that ends more than `--max-loosening-days` (366) after it was decided, or whose decision date does not exist |
| `AUD-016` | MEDIUM | `compass_version` has another major version than the compass the audit loaded |
| `AUD-017` | INFO | `compass_version` differs from it in the minor or patch number |

Verdict: any HIGH is `unhealthy` (exit 2), any MEDIUM is `needs-attention` (exit 1),
otherwise `healthy` (exit 0). INFO is shown with `--include-info`.

A placeholder is a blank value, or `todo`, `tbd`, `tba`, `fixme`, `xxx`, `n/a`, `na`, `none`,
`unknown`, `?` or `-`, alone or followed by a colon and more text. The stubs that `declare`
writes are full of them, so they do not count until somebody fills them in.

Version 0.2.0 added `AUD-013` to `AUD-017` and widened `AUD-002` and `AUD-005` to `AUD-008`,
so a declaration that passed under 0.1.0 can now need attention or be unhealthy.

## The data contracts

Nine JSON Schemas in [`compass/schemas/`](../../compass/schemas/) (copied into
`compasskit/data/schemas/`): `belief`, `inference-record`, `instruction-parse`, `absence`,
`segment`, `ledger-entry`, `floor-register`, `ratification-record`, `bet-register`. They use
a small subset of JSON Schema 2020-12 (`type`, `properties`, `required`,
`additionalProperties: false`, `enum`, `const`, `items`, `minItems`, `minLength`, `pattern`,
`minimum`, `maximum`, `oneOf`, local `$ref`), so any conforming validator accepts them; the
bundled validator refuses a schema that uses anything else rather than silently ignoring it.
That includes keywords beside `$ref`, other than `title` and `description`, and the pattern
escapes `\d`, `\w`, `\s`, `\b` and their negations, which Python and JavaScript read differently.

## Honest scope

What this does:

- Implements the decision rules of the primitives that can be implemented as code, with
  tests for each rule's refusals as well as its permissions.
- Audits a *declaration* for consistency with the compass: floor first, every primitive at
  a layer that can enforce it, Class B items ratified on the record, adoption meaning
  shipped.
- Validates records against the data contracts and verifies ledger chains.

What this does not do:

- It does not make a system safe, aligned or ethical, and a healthy audit does not mean
  the system is any of those. The audit checks what a team *says* it adopted; it cannot
  see whether the code does it. A clean result is **origin-valid, content-unverified**,
  never **verified-safe**.
- It does not classify actions for the floor. `Floor` blocks what your classifier says
  crosses a restraint; the default classifier reads tags you attach. Getting that
  classification right is the hard part and it is yours.
- It does not run the three-test screen for you: you supply the three answers. The module
  enforces what follows from them (an unknown quarantines, a failure is named).
- HMAC signing in `authority` and `floor` uses shared keys held by your service. That is
  enough to stop a model that never holds the keys from forging authority; it is not a
  public-key infrastructure. The ledger's hash chain uses no key: somebody who can rewrite the
  file can rebuild the chain or cut off its end, and only a head recorded elsewhere shows it.
  Entries written after the recorded head stay unprotected until the next head is recorded.
- Eleven primitives (A5, C1, C2, C3, D1, E3, E5, E6, F1, F2, F3) and the review practice of
  G1 have no module: they are dispositions of a training process, an organisation or a
  review, and code can only check that their records exist.

False-positive modes:

- `AUD-003` uses the compass's `enforcement_layers` field, which is this lab's engineering
  judgement, not the book's. A team that enforces a primitive at another layer in a way the
  field does not anticipate will see the finding; record the reason in the item's `notes`.
- `AUD-009` reports a design question as unanswered when the team answers it with something
  outside the compass. It is INFO for that reason.
- "Names the system" is a fixed list of wordings such as "the model", "an AI agent" or "the
  system itself". A person or office that is really called that is refused, and a wording that
  is not on the list, such as "agent-7", passes. The audit cannot tell whether a name it
  accepts belongs to anybody.
- `AUD-006` compares the merge date as written with `as_of`, without converting time zones. A
  declaration with an old `as_of` and a newer merge date is reported; move `as_of` forward.
- The limits behind `AUD-014` and `AUD-015` are this lab's choice, not the book's. Set your own
  with `--max-review-days` and `--max-loosening-days`.

## How it is made

Produced by **a human-machine hybrid intelligence** under a maker-checker discipline. The
primitives are adapted from Appendix B of *The Philosophical and Ethical Compass for
Artificial Intelligence* (CC-BY-4.0); see [`NOTICE.md`](../../NOTICE.md) for the attribution
and the changes made. The module design, the data contracts and the audit rules are this
lab's own and are not claims of the book.

## License

Copyright 2026 the compasskit contributors. Apache-2.0. See `LICENSE`. The compass data bundled
in `compasskit/data/` is CC-BY-4.0, as stated in [`LICENSE-DATA.md`](LICENSE-DATA.md) and in
[`compass/LICENSE`](../../compass/LICENSE).
