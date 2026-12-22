"""Shared CLI plumbing: exit codes, config, output, connecting, safety checks.

Exit codes: 0 ok, 1 error, 2 usage, 3 no reply, 4 Bluetooth, 5 unsupported firmware.

Command modules (ollee_cli/commands/*) only use what is here plus the
``ollee`` library; no protocol code lives in the CLI.
"""

from __future__ import annotations

import argparse
import json
import os
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Any

import ollee
import ollee.ops
from ollee.firmware import resolve

# fixed contract - bash scripts depend on these
EXIT_OK, EXIT_ERR, EXIT_USAGE, EXIT_NOREPLY, EXIT_BT = 0, 1, 2, 3, 4
EXIT_UNSUPPORTED = 5  # the watch's firmware lacks the command, or is unverified and this is a write


class CliError(Exception):
    def __init__(self, msg: str, code: int = EXIT_ERR) -> None:
        super().__init__(msg)
        self.code = code


# -- config --------------------------------------------------------------------
def config_path() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "ollee" / "config.json"


def load_config() -> dict:
    try:
        return json.loads(config_path().read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_config(cfg: dict) -> None:
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2) + "\n")


# -- output --------------------------------------------------------------------
def emit(args, data: Any) -> None:
    if args.json:
        print(json.dumps(data, indent=2, default=str))
    else:
        _pretty(data, hide=set() if getattr(args, "raw", False) else HIDDEN_IN_TEXT)


HIDDEN_IN_TEXT = {"raw", "confidence"}  # in --json always; in text only with --raw


def _pretty(data: Any, indent: int = 0, hide: set[str] = HIDDEN_IN_TEXT) -> None:
    pad = "  " * indent
    if isinstance(data, dict):
        for k, v in data.items():
            if k in hide:
                continue
            if isinstance(v, dict) or (isinstance(v, list) and v and isinstance(v[0], dict)):
                print(f"{pad}{k}:")
                _pretty(v, indent + 1, hide)
            else:
                if isinstance(v, list):
                    v = ", ".join(map(str, v)) or "-"
                print(f"{pad}{k}: {v}")
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                print(pad + "  ".join(f"{k}={v}" for k, v in item.items() if k not in hide))
            else:
                print(f"{pad}{item}")
    else:
        print(f"{pad}{data}")


# -- argument helpers ----------------------------------------------------------
def parse_int(s: str) -> int:
    return int(s, 0)


def parse_hex(s: str) -> bytes:
    s = s.replace(" ", "").replace(":", "")
    try:
        return bytes.fromhex(s)
    except ValueError as e:
        raise CliError(f"not valid hex: {s}", EXIT_USAGE) from e


def common_parser() -> argparse.ArgumentParser:
    """Options every command accepts (passed as ``parents=``)."""
    c = argparse.ArgumentParser(add_help=False)
    c.add_argument("--address", "-a", help="watch Bluetooth address (default: saved one or $OLLEE_ADDRESS)")
    c.add_argument("--json", action="store_true", help="machine-readable output")
    c.add_argument("--fake", action="store_true", help="talk to a built-in fake watch instead of Bluetooth")
    c.add_argument("--timeout", type=float, default=5.0, help="seconds to wait for each reply")
    c.add_argument("--connect-timeout", type=float, default=30.0,
                   help="seconds to wait for the watch to advertise and connect")
    c.add_argument("--force-firmware", action="store_true",
                   help="allow writes on a firmware version this toolkit has not been verified with")
    c.add_argument("-v", "--verbose", action="count", default=0, help="-v info, -vv bytes on the wire")
    return c


# -- connection ----------------------------------------------------------------
def resolve_address(args) -> str:
    addr = args.address or os.environ.get("OLLEE_ADDRESS") or load_config().get("address")
    if not addr:
        raise CliError("no watch address: run `ollee scan --save`, `ollee use ADDR` or pass --address", EXIT_USAGE)
    return addr


def make_link(args):
    if args.fake:
        return ollee.FakeLink()
    return ollee.BleakLink(resolve_address(args), timeout=args.connect_timeout)


def state_dir() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "ollee"


def data_dir() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "ollee"


@asynccontextmanager
async def connect(args):
    """One connection for the whole command; library errors become exit codes.

    Inside `ollee batch` the batch's already-open connection is reused.
    """
    shared = getattr(args, "_watch", None)
    if shared is not None:
        with _errors():
            yield shared
        return
    watch = ollee.Watch(make_link(args), timeout=args.timeout,
                        allow_unknown_firmware=getattr(args, "force_firmware", False))
    with _errors():
        async with watch:
            if not args.fake and not getattr(args, "no_backup", False):
                args._backup = ollee.ops.enable_auto_backup(watch, state_dir() / "backups")
            yield watch


@contextmanager
def _errors():
    try:
        yield
    except ollee.TransportError as e:
        raise CliError(str(e), EXIT_BT) from e
    except ollee.WatchTimeout as e:
        raise CliError(str(e), EXIT_NOREPLY) from e
    except ollee.UnsafeTarget as e:
        raise CliError(str(e), EXIT_USAGE) from e
    except ollee.Unsupported as e:
        raise CliError(str(e), EXIT_UNSUPPORTED) from e
    except ollee.WriteMismatch as e:
        raise CliError(f"write not confirmed: {e}", EXIT_ERR) from e
    except ValueError as e:  # bad user input caught by an encoder, or refusing an odd read-back
        raise CliError(str(e), EXIT_USAGE) from e


def check_target(args, target: int) -> bool:
    """Refuse dangerous targets; destructive ones need --yes-i-know. Returns allow_destructive.
    Uses the newest verified firmware's table (before connecting, the watch's version isn't known);
    the session checks again with the detected firmware."""
    fw = resolve()
    if target in fw.dangerous:
        raise CliError(f"refusing 0x{target:02x}: {fw.dangerous[target]}", EXIT_USAGE)
    if target in fw.destructive:
        if not getattr(args, "yes_i_know", False):
            raise CliError(f"0x{target:02x} {fw.destructive[target]}; re-run with --yes-i-know", EXIT_USAGE)
        return True
    return False


# -- writes --------------------------------------------------------------------
def add_write_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--dry-run", action="store_true", help="show what would be written, change nothing")
    p.add_argument("--no-backup", action="store_true", help="skip the automatic backup before the first write")


def dry(args) -> bool:
    return bool(getattr(args, "dry_run", False))


def emit_write(args, results: dict[str, Any] | list) -> None:
    """Print write results; mentions the automatic backup if one was made."""
    backup = getattr(args, "_backup", None)
    if isinstance(results, dict) and backup and backup.get("path") not in (None, "pending") \
            and not backup.get("shown"):
        results = {**results, "backup": backup["path"]}
        backup["shown"] = True  # once per connection (batch runs several commands)
    if args.json:
        emit(args, results)
        return
    items = results.items() if isinstance(results, dict) else enumerate(results)
    for key, r in items:
        if key == "backup":
            print(f"backup: {r}")
        elif isinstance(r, dict) and "verified" in r and "after" in r:
            a = {k: v for k, v in r["after"].items() if k not in ("raw", "confidence")}
            status = {True: "written and read back OK", False: "MISMATCH",
                      None: "written (acked; check with `ollee get` on the next connection)"}[r["verified"]]
            print(f"{r.get('register', key)}: {status}")
            _pretty(a, 1)
        elif isinstance(r, dict) and r.get("dry_run"):
            a = {k: v for k, v in r.get("would_read_back", {}).items() if k not in ("raw", "confidence")}
            print(f"{r.get('register', r['target'])}: DRY RUN, would send {r['would_send']}")
            _pretty(a, 1)
        else:
            print(f"{key}:")
            _pretty(r, 1)
