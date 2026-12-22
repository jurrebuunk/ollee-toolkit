"""`ollee` command line: parser + dispatch. Commands live in ollee_cli/commands/.

Exit codes: 0 ok, 1 error, 2 usage, 3 watch not found / no reply, 4 bluetooth error,
5 unsupported firmware.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import sys
import tempfile
from pathlib import Path

import ollee
from ollee import protocol

from .commands import MODULES
from .common import EXIT_USAGE, CliError, common_parser


def build_parser() -> argparse.ArgumentParser:
    common = common_parser()
    p = argparse.ArgumentParser(prog="ollee", description="Unofficial Ollee Watch toolkit", parents=[common])
    p.add_argument("--version", action="version", version=f"ollee {ollee.__version__}")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMMAND")
    for mod in MODULES:
        mod.register(sub, common)
    return p


_NEG_OFFSET = re.compile(r"^-\d{1,2}:\d{2}$")


def fix_negative_offsets(argv: list[str]) -> list[str]:
    """`world-time -5:30` would be read as an option; pass it on as `UTC-5:30`."""
    return [f"UTC{a}" if _NEG_OFFSET.match(a) else a for a in argv]


def main(argv: list[str] | None = None) -> int:
    argv = fix_negative_offsets(sys.argv[1:] if argv is None else list(argv))
    args = build_parser().parse_args(argv)
    if args.fake:  # the fake watch never touches the real backups, history CSVs or timer cache
        fake_home = Path(tempfile.gettempdir()) / f"ollee-fake-{os.getuid()}"
        os.environ["XDG_STATE_HOME"] = str(fake_home / "state")
        os.environ["XDG_DATA_HOME"] = str(fake_home / "data")
    level = [logging.WARNING, logging.INFO, logging.DEBUG][min(args.verbose, 2)]
    logging.basicConfig(level=level, format="%(levelname)s %(message)s", stream=sys.stderr)
    if args.verbose < 2:
        logging.getLogger("bleak").setLevel(logging.WARNING)
    try:
        return asyncio.run(args.func(args))
    except CliError as e:
        if args.json:
            print(json.dumps({"error": str(e), "exit_code": e.code}))
        print(f"ollee: {e}", file=sys.stderr)
        return e.code
    except ValueError as e:  # bad input caught before connecting
        if args.json:
            print(json.dumps({"error": str(e), "exit_code": EXIT_USAGE}))
        print(f"ollee: {e}", file=sys.stderr)
        return EXIT_USAGE
    except protocol.ProtocolError as e:
        if args.json:
            print(json.dumps({"error": str(e), "exit_code": EXIT_USAGE}))
        print(f"ollee: {e}", file=sys.stderr)
        return EXIT_USAGE
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
