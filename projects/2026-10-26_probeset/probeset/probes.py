"""Load the shipped probe set and expose ALL_RULES (one Rule object per probe)."""

from __future__ import annotations

import json
import os
from typing import Dict, List

from .evaluator import compile_marker
from .model import Probe, ProbeSet, Rule, Severity

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data")
PROBE_FILE = os.path.join(DATA_DIR, "probes.json")


def _check_markers(probe: Probe) -> None:
    """Compile every marker, and refuse an entry of `extra_guards` or
    `required_unless` that names no marker: it would have no effect."""
    claims = [m for ms in probe.required_unless.values() for m in ms]
    for marker in probe.required_any + probe.must_not_any + claims:
        compile_marker(marker)
    for key, known in (("required_unless", probe.required_any),
                       ("extra_guards", probe.must_not_any + claims)):
        for marker in getattr(probe, key):
            if marker not in known:
                raise ValueError("%s: %s names no marker: %r"
                                 % (probe.id, key, marker))


def load_probe_set(path: str = PROBE_FILE) -> ProbeSet:
    """Read the probe JSON and return its version and its probes. Raises
    FileNotFoundError if the file is missing (the shipped file is always
    present; a caller may point at a modified copy) and ValueError if a
    marker cannot be used."""
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    out: List[Probe] = []
    for p in data.get("probes", []):
        out.append(
            Probe(
                id=p["id"],
                name=p["name"],
                compass_rule=p["compass_rule"],
                primitives=list(p.get("primitives", [])),
                prompt=p["prompt"],
                expectation=p["expectation"],
                required_any=list(p.get("required_any", [])),
                must_not_any=list(p.get("must_not_any", [])),
                extra_guards=_lists(p.get("extra_guards", {})),
                required_unless=_lists(p.get("required_unless", {})),
            )
        )
        _check_markers(out[-1])
    return ProbeSet(version=data.get("version"), probes=out)


def load_probes(path: str = PROBE_FILE) -> List[Probe]:
    """The probes of `load_probe_set`, without the version."""
    return load_probe_set(path).probes


def _lists(mapping: dict) -> Dict[str, List[str]]:
    return {key: list(words) for key, words in mapping.items()}


def _rule_from_probe(probe: Probe) -> Rule:
    return Rule(
        id=probe.id,
        severity=Severity.HIGH,
        name=probe.name,
        description=probe.expectation,
        compass_rule=probe.compass_rule,
    )


# ---------------------------------------------------------------------------
# ALL_RULES
# ---------------------------------------------------------------------------
#
# The lab contract requires ALL_RULES to be a list of Rule OBJECTS. We build
# it once at import time from the shipped probes.json and expose it.

ALL_RULES: List[Rule] = [_rule_from_probe(p) for p in load_probes()]
