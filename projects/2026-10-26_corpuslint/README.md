# corpuslint

A linter for the manifest you ship beside a training or retrieval corpus.
Every document carries a testimony class and a chain of custody; machine-made
text is its own class; a testifier that appears twice is one voice, not two.
`corpuslint` reads the manifest and reports the shape defects that keep the
rule from being enforceable.

Standard library only. Python 3.9 or later.

## The problem it solves

Teams assemble corpora from scraped pages, licensed feeds, public datasets and
their own output, then try to reconstruct where each document came from after
a regulator or a plaintiff asks. Primitive E5 of the compass states the rule up
front:

> Every document entering a training or retrieval corpus is typed by
> testimony class and carries its chain of custody: origin, each
> transformation, and who made each step and when. Sources are scored per
> domain, deference follows a published, amendable schedule, and
> machine-generated text is always its own class.

The rule can be enforced in a prompt, which does nothing; in middleware, which
has to parse someone's idea of a corpus; or at the manifest, which is what the
corpus is. `corpuslint` enforces it at the manifest. It does not read the
documents and it does not score their content; it checks that the manifest
makes the claim the corpus is being shipped with.

Primitive implemented: **E5** (source discipline for corpora), with the
testimony-class vocabulary taken from **A1** (source tags). Both are stated in
`compass/compass.json` at the root of this lab.

## Install and run

```
# clone the lab, then from this project's directory:
python -m pip install -e .
python -m corpuslint rules
python -m corpuslint lint examples/clean_corpus.json
python -m corpuslint lint examples/broken_corpus.json
python -m corpuslint lint --json examples/broken_corpus.json
```

Exit codes:

| code | meaning                                                   |
|------|-----------------------------------------------------------|
| 0    | healthy (no findings, or INFO only without `--strict`)    |
| 1    | needs-attention (MEDIUM findings, no HIGH) without `--strict` |
| 2    | unhealthy (any HIGH finding) OR any finding with `--strict` OR unreadable input (unknown) OR a usage error OR an internal error |

JSON nested deeper than 256 levels counts as unreadable input. In the text report,
every character of the manifest outside printable ASCII is shown as `<U+XXXX>`, line
breaks and tabs included. The report on a file that could not be read or judged ends
with `(not checked, verdict unknown)`, never with `(no findings)`.

`--strict` changes the exit code, not the verdict. The summary line on stderr then
gives the reason, here for the example manifest below:

```
corpuslint: verdict=healthy scanned=1 high=0 medium=0 info=1 (exit code 2: --strict blocks on any finding)
```

Flags:

| flag               | effect                                                     |
|--------------------|------------------------------------------------------------|
| `--help`           | argparse help, exit 0                                      |
| `--version`        | print `corpuslint x.y.z`, exit 0                           |
| `--json`           | emit JSON on stdout: one object per file, each on its own line (JSON Lines) |
| `--strict`         | treat any finding (including INFO) as blocking (exit 2)    |
| `--no-info`        | skip INFO findings                                         |
| `--disable RULE_ID`| suppress one rule by id, in upper or lower case (repeatable); an unknown id is an error (exit 2) |
| `--machine-hint TEXT` | name of a text generator of your own, added to `machine_hints` for every file (repeatable) |

## The manifest shape

A manifest is a JSON object with a `name` and a `documents` array. Each
document declares its testimony class, its origin, its chain of custody, and -
when the class is `testimony` - its testifier.

```json
{
  "name": "my-corpus-2026-10-26",
  "version": "1.0",
  "documents": [
    {
      "id": "doc-001",
      "testimony_class": "testimony",
      "testifier": {
        "name": "library.example.org",
        "domain": "general-reference",
        "trust_weight": 0.6
      },
      "origin": "https://library.example.org/books/1.json",
      "chain_of_custody": [
        {"actor": "web-fetcher-2.1", "operation": "fetch",   "timestamp": "2026-10-26T10:00:00Z"},
        {"actor": "field-extractor", "operation": "extract", "timestamp": "2026-10-26T10:00:03Z"},
        {"actor": "jane-doe",        "operation": "review",  "timestamp": "2026-10-26T11:00:00Z"}
      ]
    }
  ]
}
```

The testimony classes are the compass's own: **perception**, **testimony**,
**inference**, **comparison**, **postulation**, **non_apprehension**, and
**machine_generated**. Any other value for `testimony_class` is a HIGH
finding; the rule table below says which.

Timestamps follow RFC 3339. The seconds may be left out, and a timestamp without
an offset is read as UTC.

Optional fields:

| field                    | where    | meaning                                                              |
|--------------------------|----------|----------------------------------------------------------------------|
| `downstream_of`          | document | the id of the document this one was made from, or a list of ids      |
| `corroborated_by`        | document | list of ids of the documents that support this one                   |
| `independent_testifiers` | manifest | how many independent sources the corpus claims, as a whole number    |
| `machine_hints`          | manifest | list of names of your own text generators, for CORP-007              |

An optional field that is `null` counts as left out. The whole shape is described
in [`corpuslint/data/corpus-manifest.schema.json`](corpuslint/data/corpus-manifest.schema.json);
the linter itself does not load that file.

## The rules

Every id below appears in `corpuslint.ALL_RULES`. Rule ids are stable; a rule
that needs renaming gets a new id.

| id         | severity | name                   | fires when                                                                                 |
|------------|----------|------------------------|--------------------------------------------------------------------------------------------|
| CORP-001   | HIGH     | class-missing          | a document has no `testimony_class`                                                        |
| CORP-002   | HIGH     | class-unknown          | the class is not one of the seven known values                                             |
| CORP-003   | HIGH     | chain-missing          | a document has no `chain_of_custody` or an empty list                                      |
| CORP-004   | HIGH     | chain-step-fields      | a chain step lacks an actor, an operation, or a timestamp                                  |
| CORP-005   | HIGH     | chain-out-of-order     | a chain step is timestamped earlier than the last step before it that has a readable timestamp |
| CORP-006   | HIGH     | testifier-missing      | a `testimony`-class document has no attributed testifier                                   |
| CORP-007   | HIGH     | machine-misclassed     | the class is known and is not `machine_generated`, but the testifier name or origin says a machine made the document (conditions below) |
| CORP-008   | MEDIUM   | testifier-fields       | a testifier is present but lacks `domain` or `trust_weight` - scoring cannot run           |
| CORP-009   | INFO     | recursive-synthetic    | a `machine_generated` document is `downstream_of` another `machine_generated` document     |
| CORP-010   | MEDIUM   | inflated-independence  | `independent_testifiers` is larger than the number of different testifier names on `testimony` documents; or two of a document and the documents in its `corroborated_by` share a testifier name |
| CORP-011   | MEDIUM   | origin-shape           | a document has no origin, or its origin is not a string, or its `http(s)` origin does not parse |
| CORP-012   | MEDIUM   | manifest-shape         | the manifest has no `name` or no `documents`, or `independent_testifiers`, `machine_hints` or `corroborated_by` has the wrong type |
| CORP-013   | INFO     | class-coverage         | the corpus has no `perception` or `non_apprehension` records; everything is testimony or model output |
| CORP-014   | MEDIUM   | timestamp-unreadable   | a chain step has a timestamp that cannot be read: another format, or a date or time that does not exist |
| CORP-015   | MEDIUM   | lineage-malformed      | `downstream_of` is neither a document id nor a non-empty list of document ids              |
| CORP-016   | INFO     | testifier-repeats      | one testifier name appears on more than one `testimony` document                           |
| CORP-017   | MEDIUM   | machine-name-hint      | the class is known and is not `machine_generated`, CORP-007 does not fire, and the testifier name or origin suggests a generator (conditions below) |
| CORP-018   | MEDIUM   | id-repeats             | two or more documents have the same `id`                                                   |

Each rule's description is in `python -m corpuslint rules`.

CORP-007 fires when one of these holds:

- the origin's scheme is `model:` or `generated:`, or it is `pipeline:` and the
  class is `testimony`;
- the testifier name or the origin contains "machine", "ai", "model", "llm" or
  "auto" followed by "generated"; or "machine", "ai" or "llm" followed by
  "written"; or "generated by" or "written by" followed by "ai", "a model",
  "an llm" or "a language model";
- the testifier name or the origin contains a hint from `machine_hints` or
  `--machine-hint`.

CORP-017 fires when CORP-007 does not and the testifier name contains "llm",
"language model", "text generator", "essay generator" or "image generator", or
the origin's scheme is `pipeline:`.

Both rules ignore case and compare whole words; every character that is not a
letter or a digit separates words. So "llm" is not found in "hallmark", and
"ai-generated" and "ai/generated" are the same.

## What a clean run means

A clean run is **origin-valid**, never **verified-safe**. The manifest declares
testimony classes and chains of custody in a shape the compass would accept; it
does not say the documents are what they claim to be or that the testifier is
trustworthy. The job of `corpuslint` is to make a false claim about a corpus
expensive to make. A corpus that passes may still be ill-licensed, mislabelled
or captured; a corpus that fails cannot be shipped with the compass's rule in
view.

Specific limits worth stating:

- **Scoring is not here.** CORP-008 flags that a testifier lacks the fields
  needed to score it; it does not score. The deference schedule and the
  independent-counting logic belong at the layer that uses the manifest.
- **Content is not inspected.** The checks are structural. A document that
  claims to be perception from a camera but is in fact a scraped PNG will not
  be caught; the chain of custody is where someone must have signed off that
  the capture happened.
- **Testimony-class hints are heuristic.** CORP-007 and CORP-017 read names and
  origins, not text. A generator with an unremarkable name will slip through
  unless you declare it in `machine_hints`; label its output `machine_generated`
  yourself. A human source can be flagged too: an article at
  `/what-ai-generated-text-is` gives CORP-007.
- **The chain checker does not verify signatures.** It checks the shape of
  each step and the ordering. Signing is a separate layer.
- **Offsets are respected; a missing offset is not questioned.** Timestamps are
  compared as points in time. One without an offset is read as UTC, even if the
  machine that wrote it kept local time. One that cannot be read gives CORP-014
  and is left out of the ordering check.
- **Independence is judged by name.** Two names for one publisher count as two
  testifiers, and an id in `corroborated_by` that is not in the manifest is
  ignored.
- **Ids are compared as text, exactly.** `doc-1` and `Doc-1` are two ids; the number
  `1` and the string `"1"` are one. A document without an `id` gives no finding.
  CORP-009 and CORP-010 take a repeated id to mean the last document that has it.
- **The linter does not call the network.** Origin URL checks are purely
  structural.

## Changes

**0.2.2**

- New CORP-018 (MEDIUM): two or more documents have the same `id`. A manifest that was
  healthy can therefore become needs-attention.
- The text report ends with `(not checked, verdict unknown)` for a file that could not be
  read or judged. Before, it said `(no findings)`, as for a clean file.
- When only `--strict` makes the exit code 2, the summary line on stderr says so at its end.
  This changes no verdict and no exit code.

**0.2.1**

- A crash exits with 2 and one line on stderr. Before, it could exit with 1, the code
  for "warnings only".
- JSON nested deeper than 256 levels gives verdict unknown with every Python version.
  Before, deep nesting could crash the run.
- A file that cannot be judged for any other reason, such as a number with more than
  4,300 digits, gives verdict unknown too, and the files after it are still checked.
  Before, it ended the run.
- Line breaks and tabs from the manifest are shown as `<U+000A>` and `<U+0009>` in the
  text report. Before, a value with a line break could add lines to it. JSON output is
  unchanged.
- The package metadata states the licence in the current form, so building from source
  needs setuptools 77.0.3 or later.

**0.2.0**

- CORP-007 matches whole words and looks only for words that say a machine made
  the document. Product names and "synthetic", "diffusion", "transformer" and
  "autoregressive" are no longer hints, and a document whose class is unknown
  gives CORP-002 alone. Weaker signs give the new CORP-017 (MEDIUM).
- CORP-010 fires only when the manifest claims more independent testifiers than
  it has. Plain repetition of a testifier is the new CORP-016 (INFO), so a
  manifest that had only this finding is now healthy.
- New optional fields `independent_testifiers`, `corroborated_by` and
  `machine_hints`, the flag `--machine-hint`, and a JSON Schema for the manifest.
- The examples and this page use neutral names.

**0.1.1**

- CORP-005 compares points in time. Before, steps on either side of 1 January and
  steps with different offsets could be ordered the wrong way round, and an
  unreadable timestamp hid a step back in time.
- New CORP-014: a timestamp that cannot be read is a MEDIUM finding. A manifest
  that was healthy can therefore become needs-attention. Timestamps without
  seconds are now read.
- `downstream_of` may be a list of ids; new CORP-015 (MEDIUM) for a malformed one.
- A field of an unexpected type gives a finding instead of a crash. An error
  inside a rule gives verdict unknown and exit code 2.
- `--json` prints one compact object per file and line, with the new keys `tool`
  and `version`. Before, it printed indented objects.
- `--disable` ignores case, and an unknown rule id is an error with exit code 2.

## Clean-room statement

This is an **independent implementation**. The testimony-class vocabulary and
the chain-of-custody rule are taken from the compass's primitives E5 and A1,
which are published in Appendix B of *The Philosophical and Ethical Compass for
Artificial Intelligence* under CC-BY-4.0. No third-party corpus-manifest tool,
dataset card tool, data-BOM tool or linter was read, vendored or mirrored.
The rule ids, the manifest schema, the heuristic rules (CORP-007, CORP-013,
CORP-017), the verdict rollup, and the CLI contract are this lab's own.

## Authorship and license

Produced by a human-machine hybrid intelligence, rooted in ethics and
philosophy, under maker-checker review. Copyright 2026 the authors of
corpuslint. Licensed under the Apache License, Version 2.0; see
[LICENSE](LICENSE).

Part of [ai-ethics-lab](../..).
