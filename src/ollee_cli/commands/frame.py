"""`frame`: offline build/decode of frames, no watch needed."""

from __future__ import annotations

from ollee import protocol
from ollee.firmware import resolve

from ..common import EXIT_ERR, EXIT_OK, EXIT_USAGE, CliError, emit, parse_hex, parse_int


async def cmd_frame(args) -> int:
    if args.decode:
        frames = protocol.Reassembler().feed(parse_hex(args.decode))
        if not frames:
            raise CliError("no complete frame in input", EXIT_ERR)
        out = []
        for raw in frames:
            f = protocol.parse(raw)
            item = {"target": f"0x{f.target:02x}", "payload": f.payload.hex(" "), "crc_ok": f.crc_ok}
            cmd = resolve().by_target(f.target)
            if cmd and cmd.kind == "read" and f.target == cmd.reply_target:
                item["register"] = cmd.name
                item["decoded"] = cmd.decoded(f.payload)
            elif cmd and cmd.target == f.target and cmd.decode is not None and f.payload:
                item["command"] = cmd.name
                item["decoded"] = cmd.decoded(f.payload)
            out.append(item)
        emit(args, out if len(out) > 1 else out[0])
        return EXIT_OK
    if args.target is None:
        raise CliError("give TARGET [PAYLOAD] or --decode HEX", EXIT_USAGE)
    frame = protocol.build(args.target, parse_hex(args.payload) if args.payload else b"")
    emit(args, {"frame": frame.hex(" "), "chunks": [c.hex(" ") for c in protocol.chunks(frame)]})
    return EXIT_OK


def register(sub, common) -> None:
    s = sub.add_parser("frame", parents=[common], help="offline: build or decode frames")
    s.add_argument("target", nargs="?", type=parse_int)
    s.add_argument("payload", nargs="?")
    s.add_argument("--decode", metavar="HEX")
    s.set_defaults(func=cmd_frame)
