"""The command line. Results go to stdout; errors and one summary line go to stderr.

Exit codes: 0 healthy, 1 needs-attention, 2 unhealthy, unknown, a usage error or a crash.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, NoReturn, Optional, Sequence

from . import __version__
from .linter import lint_paths
from .model import Verdict
from .report import render_json, render_summary, render_text, show
from .rules import ALL_RULES

EXIT = {Verdict.HEALTHY: 0, Verdict.NEEDS_ATTENTION: 1, Verdict.UNHEALTHY: 2, Verdict.UNKNOWN: 2}


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        """Like the original, but what the user typed is echoed as printable ASCII."""
        self.print_usage(sys.stderr)
        self.exit(2, "%s: error: %s\n" % (self.prog, show(message)))


class _Once(argparse.Action):
    """An option that would silently replace its own earlier value."""

    def __call__(self, parser: argparse.ArgumentParser, namespace: argparse.Namespace, values: Any, option: Optional[str] = None) -> None:
        if getattr(namespace, self.dest) is not None:
            parser.error("%s can be given only once" % option)
        setattr(namespace, self.dest, values)


def _say(line: str) -> None:
    """One line to standard error. If nobody reads that, the exit code still has to be right."""
    try:
        sys.stderr.write(line)
        sys.stderr.flush()
    except (AttributeError, OSError, ValueError):
        _drop(sys.stderr)


def _parser() -> argparse.ArgumentParser:
    p = _Parser(prog="plainask", allow_abbrev=False,
                description="Check messages that ask people to do something: can the reader see what it "
                            "costs, when it ends, where to check it and how to say no? English only.")
    p.add_argument("--version", action="version", version="plainask " + __version__)
    sub = p.add_subparsers(dest="command")
    s = sub.add_parser("lint", help="check files, folders or standard input (-)", allow_abbrev=False)
    s.add_argument("paths", nargs="+", metavar="PATH", help=".txt, .md, .html or .json file, a folder, or -")
    s.add_argument("--series", action="store_true",
                   help="the text and HTML files are one series, sent to the same people in the order given")
    s.add_argument("--record", metavar="FILE", action=_Once,
                   help="JSON file with what the sender knows: speaker, cost, ends, say_no ...")
    s.add_argument("--as", dest="as_kind", choices=("text", "html", "json"), action=_Once,
                   help="read every named file as this kind")
    s.add_argument("--ignore", action="append", default=[], metavar="GLOB",
                   help="set matching files aside; may be repeated")
    s.add_argument("--disable", action="append", default=[], metavar="RULE",
                   help="switch one rule off by its id; may be repeated")
    s.add_argument("--json", action="store_true", help="print one JSON document")
    s.add_argument("--strict", action="store_true", help="show INFO findings and count them as needs-attention")
    s.add_argument("--include-info", action="store_true", help="show INFO findings")
    sub.add_parser("rules", help="list the rules", allow_abbrev=False)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the command. A crash exits with 2, because 1 means "warnings only"."""
    try:
        try:
            code = _main(argv)
        except SystemExit as exc:                  # argparse: a usage error, --help or --version
            code = 2 if exc.code else 0
        sys.stdout.flush()                         # a write that fails must fail inside the net
    except Exception as exc:                       # noqa: BLE001 - the last net
        _say("plainask: internal error: %s: %s\n" % (type(exc).__name__, show(exc)))
        if isinstance(exc, OSError):
            _drop(sys.stdout)
        code = 2
    _say("")                                       # argparse writes there without a flush
    return code


def _drop(stream: Any) -> None:
    """Nobody reads this stream any more. Without this the interpreter tries again at its end and exits with 120."""
    try:
        os.dup2(os.open(os.devnull, os.O_WRONLY), stream.fileno())
    except (AttributeError, OSError, ValueError):
        pass


def _main(argv: Optional[Sequence[str]]) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    return _rules() if args.command == "rules" else _lint(args)


def _rules() -> int:
    for r in ALL_RULES:
        print("%s  %-6s  %s" % (r.id, r.severity, r.name))
        print("    fires when: " + r.description)
        print("    hint: " + r.hint)
        if r.source:
            print("    see: " + r.source)
    return 0


def _lint(args: argparse.Namespace) -> int:
    try:
        result = lint_paths(args.paths, series=args.series, record_path=args.record, ignore=args.ignore,
                            as_kind=args.as_kind, disable=args.disable)
    except ValueError as exc:
        _say("plainask: %s\n" % show(exc))
        return 2
    render = render_json if args.json else render_text
    sys.stdout.write(render(result, __version__, strict=args.strict, include_info=args.include_info))
    for where, why in result.unread:
        _say("plainask: not read: %s: %s\n" % (show(where), show(why)))
    _say(render_summary(result, args.strict))
    return EXIT[result.verdict(args.strict)]
