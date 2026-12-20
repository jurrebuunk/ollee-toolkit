"""`raw read|send|listen`: low-level access for reverse engineering (with safety guards)."""

from __future__ import annotations

import asyncio
import json
import sys

from ollee import protocol
from ollee.firmware import resolve

from ..common import EXIT_OK, EXIT_USAGE, CliError, check_target, connect, emit, parse_hex, parse_int


async def cmd_raw_read(args) -> int:
    allow = check_target(args, args.target)
    async with connect(args) as w:
        frame = await w.request(args.target, allow_destructive=allow)
    cmd = w.firmware.by_target(frame.target)
    out = {"target": f"0x{frame.target:02x}", "payload": frame.payload.hex(" "), "crc_ok": frame.crc_ok}
    if cmd and cmd.kind == "read":
        out["decoded"] = cmd.decoded(frame.payload)
    emit(args, out)
    return EXIT_OK


async def cmd_raw_send(args) -> int:
    payload = parse_hex(args.payload) if args.payload else b""
    frame = protocol.build(args.target, payload)
    if args.target in resolve().dangerous:
        check_target(args, args.target)  # refused even for --dry-run, so it can't be piped on
    if args.dry_run:
        emit(args, {"frame": frame.hex(" "), "chunks": [c.hex(" ") for c in protocol.chunks(frame)]})
        return EXIT_OK
    if payload and not args.yes_i_know:
        raise CliError("this is a WRITE to the watch; re-run with --yes-i-know (or --dry-run to preview)", EXIT_USAGE)
    allow = check_target(args, args.target)
    async with connect(args) as w:
        ack = await w.request(args.target, payload, allow_destructive=allow)
    emit(args, {"sent": frame.hex(" "), "reply_target": f"0x{ack.target:02x}", "reply": ack.payload.hex(" ")})
    return EXIT_OK


async def cmd_raw_listen(args) -> int:
    async with connect(args) as w:
        def show(frame, raw):
            if args.json:
                print(json.dumps({"target": f"0x{frame.target:02x}", "payload": frame.payload.hex(" "),
                                  "crc_ok": frame.crc_ok, "raw": raw.hex(" ")}), flush=True)
            else:
                print(frame, flush=True)
        w.add_listener(show)
        print(f"listening for {args.seconds}s (Ctrl+C to stop)", file=sys.stderr)
        try:
            await asyncio.sleep(args.seconds)
        except asyncio.CancelledError:
            pass
    return EXIT_OK


def register(sub, common) -> None:
    raw = sub.add_parser("raw", parents=[common], help="low-level access for reverse engineering")
    rsub = raw.add_subparsers(dest="raw_cmd", required=True, metavar="ACTION")
    s = rsub.add_parser("read", parents=[common], help="send a bare read and print the reply")
    s.add_argument("target", type=parse_int)
    s.add_argument("--yes-i-know", action="store_true", help="allow targets that delete data")
    s.set_defaults(func=cmd_raw_read)
    s = rsub.add_parser("send", parents=[common], help="send a frame (writes need --yes-i-know)")
    s.add_argument("target", type=parse_int)
    s.add_argument("payload", nargs="?")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--yes-i-know", action="store_true")
    s.set_defaults(func=cmd_raw_send)
    s = rsub.add_parser("listen", parents=[common], help="print every frame the watch sends")
    s.add_argument("--seconds", type=float, default=60)
    s.set_defaults(func=cmd_raw_listen)
