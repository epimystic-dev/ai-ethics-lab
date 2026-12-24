"""Console-safe text.

The compass carries Sanskrit terms in IAST, with diacritics. A console on a legacy code page
cannot encode them, and echoing them raw would crash a report mid-write. When the compass's own
texts go to a terminal, `fold` turns IAST into plain ASCII ("pramana" for the term with long a and
retroflex n), which keeps the word readable. Anything that does not fold is shown as <U+XXXX>.
Text from an input file goes through `visible` instead: folding would hide look-alike letters,
and a line break in a value could add a line to the report. JSON output is escaped by the encoder
instead, and files are written as UTF-8 with diacritics intact.
"""

from __future__ import annotations

import unicodedata


def fold(text: str) -> str:
    """Return printable ASCII: diacritics dropped, anything else made visible as <U+XXXX>."""
    out = []
    for ch in unicodedata.normalize("NFKD", text):
        cp = ord(ch)
        if 32 <= cp < 127 or ch in "\n\t":
            out.append(ch)
        elif unicodedata.combining(ch):
            continue
        else:
            out.append("<U+%04X>" % cp)
    return "".join(out)


def visible(text: str) -> str:
    """Escape every character outside printable ASCII, line breaks included, as <U+XXXX>."""
    return "".join(ch if 32 <= ord(ch) < 127 else "<U+%04X>" % ord(ch) for ch in text)
