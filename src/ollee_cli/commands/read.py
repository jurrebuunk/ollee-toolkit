"""Read-only commands: `status`, `get`, `steps`, `backup`. Each uses one connection."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ollee.firmware import resolve

from ..common import EXIT_NOREPLY, EXIT_OK, EXIT_USAGE, CliError, connect, data_dir, emit


async def cmd_status(args) -> int:
    async with connect(args) as w:
        data = await w.status()
    if not args.raw:
        data.pop("raw", None)
    emit(args, data)
    return EXIT_OK


async def cmd_get(args) -> int:
    if args.list:
        emit(args, [{"name": r.name, "target": f"0x{r.target:02x}", "confidence": r.confidence, "help": r.help}
                    for r in resolve().reads.values()])
        return EXIT_OK
    fw = resolve()
    names = [fw.command(n).name if fw.has(n) else n for n in args.registers] or list(fw.reads)
    unknown = [n for n in names if n not in fw.reads]
    if unknown:
        raise CliError(f"unknown register(s): {', '.join(unknown)} (see `ollee get --list`)", EXIT_USAGE)
    async with connect(args) as w:
        data = await w.read_all(names)
    if not args.raw:
        for d in data.values():
            d.pop("raw", None)
    emit(args, data if len(names) > 1 else data[names[0]])
    failed = [n for n, d in data.items() if "error" in d]
    return EXIT_NOREPLY if failed and len(failed) == len(names) else EXIT_OK


async def cmd_history(args) -> int:
    """Step history. Plain: read-only. --save: append to CSV. --clear: save, verify, then delete from watch."""
    if args.clear or args.save is not None:
        if args.limit:
            raise CliError("--limit can't be combined with --save/--clear (all records are read)", EXIT_USAGE)
        path = Path(args.save or data_dir() / "steps.csv").expanduser()
        async with connect(args) as w:
            res = await w.history.save(path, clear=args.clear)
        emit(args, res)
        return EXIT_OK
    async with connect(args) as w:
        data = await w.history.read(limit=args.limit)
    if args.json:
        emit(args, data)
    else:
        print(f"{data['count']} history record(s) on the watch (not deleted; times are watch-local)")
        for r in data["records"]:
            k = r.get("kind")
            if k == "steps":
                print(f"  {r['start']}  ->  {r['end']}  {r['value']:>6} steps")
            elif k == "temperature":
                print(f"  {r['start']}  ->  {r['end']}  {r['value']:>6} °C")
            elif k == "heart_rate":
                print(f"  {r['start']}  {r['value']:>6} bpm (heart rate)")
            elif k == "counter":
                print(f"  {r['start']}  {r['value']:>6} (counter)")
            elif k == "stopwatch":
                print(f"  {r['start']}  {r['value']:>9} s (stopwatch)")
            elif k:
                print(f"  {r['start']}  {k}: {r['value']}")
            else:
                print(f"  undecodable record: {r.get('raw')}  {r.get('warnings')}")
    return EXIT_OK


async def cmd_backup(args) -> int:
    async with connect(args) as w:
        snap = await w.backup()
    text = json.dumps(snap, indent=2) + "\n"
    if args.output == "-":
        sys.stdout.write(text)
    else:
        path = Path(args.output or f"ollee-backup-{snap['created'][:19].replace(':', '')}.json")
        path.write_text(text)
        print(f"backup written to {path}", file=sys.stderr)
    return EXIT_OK


def register(sub, common) -> None:
    s = sub.add_parser("status", parents=[common], help="firmware version and battery")
    s.add_argument("--raw", action="store_true", help="include raw payload hex")
    s.set_defaults(func=cmd_status)

    s = sub.add_parser("get", parents=[common], help="read registers (all by default)")
    s.add_argument("registers", nargs="*", metavar="REGISTER")
    s.add_argument("--list", action="store_true", help="list readable registers")
    s.add_argument("--raw", action="store_true", help="include raw payload hex")
    s.set_defaults(func=cmd_get)

    s = sub.add_parser("history", parents=[common], help="history (steps, temperature, heart rate, counter, stopwatch): show, save to CSV, or save + clear")
    s.add_argument("--limit", type=int, help="show at most N records")
    s.add_argument("--save", nargs="?", const="", metavar="CSV",
                   help="append all records to CSV (default ~/.local/share/ollee/steps.csv)")
    s.add_argument("--clear", action="store_true",
                   help="after saving (and checking the file), delete the records from the watch")
    s.set_defaults(func=cmd_history)

    s = sub.add_parser("backup", parents=[common], help="save every readable register to JSON")
    s.add_argument("-o", "--output", help="file path, or - for stdout")
    s.set_defaults(func=cmd_backup)
