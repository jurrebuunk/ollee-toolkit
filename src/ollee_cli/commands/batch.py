"""`batch`: run several commands over ONE connection.

    ollee batch <<'END'
    nametag JB
    settings --backlight ff8800
    sync
    get alarm
    END

One command per line (same syntax as on the command line, without `ollee`).
Blank lines and lines starting with # are ignored. Stops at the first failure
unless --keep-going. Exit code = first failing command's code.
"""

from __future__ import annotations

import shlex
import sys

import ollee

from ..common import EXIT_OK, EXIT_USAGE, CliError, connect


async def cmd_batch(args) -> int:
    from ..main import build_parser  # late import: main imports this module

    if args.file in (None, "-"):
        text = sys.stdin.read()
    else:
        try:
            with open(args.file) as f:
                text = f.read()
        except OSError as e:
            raise CliError(f"cannot read {args.file}: {e}", EXIT_USAGE) from e
    lines = [(n, ln.strip()) for n, ln in enumerate(text.splitlines(), 1)
             if ln.strip() and not ln.lstrip().startswith("#")]
    parser = build_parser()
    parsed = []
    for n, ln in lines:
        from ..main import fix_negative_offsets

        argv = fix_negative_offsets(shlex.split(ln))
        if argv and argv[0] in ("batch", "scan", "use", "gatt"):
            raise CliError(f"line {n}: `{argv[0]}` can't run inside batch", EXIT_USAGE)
        try:
            sub = parser.parse_args(argv)
        except SystemExit as e:
            raise CliError(f"line {n}: cannot parse {ln!r}", EXIT_USAGE) from e
        parsed.append((n, ln, sub))

    rc = EXIT_OK
    async with connect(args) as w:
        for n, ln, sub in parsed:
            sub._watch = w
            sub.json = sub.json or args.json
            sub._backup = getattr(args, "_backup", None)
            if not args.json:
                print(f"$ ollee {ln}", flush=True)
            try:
                code = await sub.func(sub)
            except CliError as e:
                print(f"ollee: line {n}: {e}", file=sys.stderr)
                code = e.code
            if code and rc == EXIT_OK:
                rc = code
            if code and not args.keep_going:
                break
    return rc


def register(sub, common) -> None:
    s = sub.add_parser("batch", parents=[common], help="run several commands (one per line) over one connection")
    s.add_argument("file", nargs="?", help="file with commands, or - / nothing for stdin")
    s.add_argument("--keep-going", action="store_true", help="continue after a failing line")
    s.add_argument("--no-backup", action="store_true", help="skip the automatic backup before the first write")
    s.set_defaults(func=cmd_batch)
