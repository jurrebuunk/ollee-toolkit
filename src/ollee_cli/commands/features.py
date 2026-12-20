"""Commands found by firmware reverse engineering (0.4.0): multialarm, databank,
weather, facesettings, backlight.

Same rules as write.py: read-modify-write, --dry-run, auto-backup, read-back where
the watch has a read command (weather and the live backlight have none).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ollee.extras import open_meteo
from ollee.firmware.codecs import alarm, config, databank, face_settings, weather

from ..common import EXIT_OK, EXIT_USAGE, CliError, add_write_options, connect, dry, emit, emit_write, load_config


# -- Multi-Alarm (5 slots inside the 0x25 alarm write) -----------------------------------
async def cmd_multialarm(args) -> int:
    if args.slot is None:
        async with connect(args) as w:
            data = await w.read("alarm")
        emit(args, {"multi_alarm": data.get("multi_alarm", []), **({"warnings": data["warnings"]}
                                                                      if "warnings" in data else {})})
        return EXIT_OK
    if args.state is None and args.time is None and args.sound is None:
        raise CliError("nothing to change: give on|off|once, --time and/or --sound", EXIT_USAGE)
    async with connect(args) as w:
        res = await w.multialarm.set_slot(args.slot, time=args.time, state=args.state, sound=args.sound,
                                          dry_run=dry(args))
    emit_write(args, {"multi_alarm": res})
    return EXIT_OK


# -- Databank (0x3B / 0x3C) ----------------------------------------------------------------
async def cmd_databank(args) -> int:
    if args.slot is None:
        async with connect(args) as w:
            data = await w.read("databank")
        data.pop("raw", None)
        emit(args, data)
        return EXIT_OK
    if args.text is None and args.icon is None and not args.clear:
        raise CliError("nothing to change: give TEXT, --icon or --clear", EXIT_USAGE)
    text = "" if args.clear else args.text
    icon = 0 if args.clear else args.icon
    if text is not None:
        databank.check_text(text)
    async with connect(args) as w:
        res = await w.databank.set(args.slot, text, icon=icon, dry_run=dry(args))
    emit_write(args, {"databank": res})
    return EXIT_OK


# -- Weather (0x3A, write only) ---------------------------------------------------------------
def _parse_day(s: str) -> dict:
    """'2026-12-18,high=5,low=-1,cond=rain,uv=1,rain=80,humidity=90,feels=2'."""
    first, *rest = s.split(",")
    d: dict = {"date": first}
    for kv in rest:
        k, _, v = kv.partition("=")
        k = {"cond": "condition"}.get(k.strip(), k.strip())
        d[k] = v.strip() if k == "condition" else float(v)
    if "high" not in d or "low" not in d:
        raise ValueError(f"day {s!r} needs high= and low=")
    return d


async def cmd_weather(args) -> int:
    sources = [bool(args.file), bool(args.day), args.fetch, args.clear]
    if sum(sources) != 1:
        raise CliError("give exactly one of --file, --day (repeatable), --fetch or --clear", EXIT_USAGE)
    days = None
    if not args.clear:
        if args.file:
            days = json.loads(Path(args.file).read_text() if args.file != "-" else __import__("sys").stdin.read())
            days = days.get("days", days) if isinstance(days, dict) else days
        elif args.day:
            days = [_parse_day(x) for x in args.day]
        else:
            cfg = load_config()
            lat, lon = (args.lat, args.lon) if args.lat is not None else (cfg.get("location") or (None, None))
            if lat is None or lon is None:
                raise CliError("no location: pass --lat/--lon or save one with `ollee sync --save-location`",
                               EXIT_USAGE)
            try:
                days = open_meteo.fetch_open_meteo(lat, lon)
            except OSError as e:
                raise CliError(f"Open-Meteo request failed: {e}", 1) from None
        weather.encode_weather(days)  # bad input fails before connecting
    async with connect(args) as w:
        res = await (w.weather.clear(dry_run=dry(args)) if days is None else w.weather.set(days, dry_run=dry(args)))
    emit_write(args, {"weather": res})
    return EXIT_OK


# -- Steps / Heart Rate face settings (0x30 / 0x31) -----------------------------------------------
async def cmd_facesettings(args) -> int:
    if args.heart_rate is None and args.steps is None and args.step_goal is None:
        async with connect(args) as w:
            data = await w.read("face_settings")
        data.pop("raw", None)
        emit(args, data)
        return EXIT_OK
    async with connect(args) as w:
        res = await w.face_settings.set(heart_rate=args.heart_rate, step_goal=args.step_goal, steps=args.steps,
                                        dry_run=dry(args))
    emit_write(args, {"face_settings": res})
    return EXIT_OK


# -- Live backlight (0x22) ---------------------------------------------------------------------
async def cmd_backlight(args) -> int:
    rgb = config.parse_rgb(args.colour)
    async with connect(args) as w:
        res = await w.backlight.show(rgb, dim=args.dim, save=args.save, dry_run=dry(args))
    emit_write(args, {"backlight": res})
    return EXIT_OK


# -- Screen (0x29) -------------------------------------------------------------------------
async def cmd_screen(args) -> int:
    if args.what == "number" and args.number is None:
        raise CliError("give the number to show, e.g. `ollee screen number 42`", EXIT_USAGE)
    async with connect(args) as w:
        if args.what == "hello":
            res = await w.screen.hello(dry_run=dry(args))
        elif args.what == "clock":
            res = await w.screen.clock(dry_run=dry(args))
        else:
            res = await w.screen.number(args.number, dry_run=dry(args))
    emit_write(args, {"screen": res})
    return EXIT_OK


def register(sub, common) -> None:
    s = sub.add_parser("screen", parents=[common], help="show 'hello', a number, or the clock face (0x29)")
    s.add_argument("what", choices=["hello", "number", "clock"])
    s.add_argument("number", nargs="?", type=int, help="0-99, for `number`")
    add_write_options(s)
    s.set_defaults(func=cmd_screen)

    s = sub.add_parser("multialarm", parents=[common], help="show or change the 5 Multi-Alarm slots")
    s.add_argument("slot", nargs="?", type=int, choices=range(1, 6), metavar="SLOT", help="1-5 (omit to show)")
    s.add_argument("state", nargs="?", choices=alarm.SLOT_STATES + list(alarm.SLOT_STATE_ALIASES),
                   help="off | on (every day) | once (rings once, then off; watch shows 'oS')")
    s.add_argument("--time", metavar="HH:MM")
    s.add_argument("--sound", type=int, choices=range(alarm.SLOT_SOUNDS), metavar="0-14",
                   help="0 = default alarm sound, 1-14 other patterns")
    add_write_options(s)
    s.set_defaults(func=cmd_multialarm)

    s = sub.add_parser("databank", parents=[common], help="show or set the Databank face entries (10 x 20 chars)")
    s.add_argument("slot", nargs="?", type=int, choices=range(10), metavar="SLOT", help="0-9 (omit to show)")
    s.add_argument("text", nargs="?", help="up to 20 printable ASCII characters")
    s.add_argument("--icon", type=int, choices=range(6), metavar="0-5", help="0 = none, 1-5 = symbol")
    s.add_argument("--clear", action="store_true", help="empty this entry")
    add_write_options(s)
    s.set_defaults(func=cmd_databank)

    s = sub.add_parser("weather", parents=[common], help="send a 5-day forecast to the Weather face")
    s.add_argument("--file", metavar="JSON", help="list of days (or {'days': [...]}); - for stdin")
    s.add_argument("--day", action="append", metavar="SPEC",
                   help="DATE,high=,low=[,cond=,uv=,rain=,humidity=,feels=]; repeat up to 5 times")
    s.add_argument("--fetch", action="store_true", help="fetch from Open-Meteo (sends only lat/lon)")
    s.add_argument("--lat", type=float)
    s.add_argument("--lon", type=float)
    s.add_argument("--clear", action="store_true", help="remove the forecast (face shows 'no dat')")
    add_write_options(s)
    s.set_defaults(func=cmd_weather)

    s = sub.add_parser("facesettings", parents=[common], help="daily step goal / Heart Rate face setting (0x30/0x31)")
    s.add_argument("--step-goal", type=int, metavar="STEPS", help="daily step goal")
    s.add_argument("--heart-rate", type=int, choices=face_settings.HEART_RATE_VALUES)
    s.add_argument("--steps", type=int, help=argparse.SUPPRESS)  # pre-0.7 name of --step-goal
    s.add_argument("--yes-i-know", action="store_true", help=argparse.SUPPRESS)
    add_write_options(s)
    s.set_defaults(func=cmd_facesettings)

    s = sub.add_parser("backlight", parents=[common], help="light the backlight in a colour now (0x22)")
    s.add_argument("colour", metavar="RRGGBB")
    s.add_argument("--dim", type=int, default=0, choices=range(config.MAX_DIM + 1), metavar="0-8",
                   help="0 = full brightness, 8 = off")
    s.add_argument("--save", action="store_true", help="also save it as the backlight colour")
    add_write_options(s)
    s.set_defaults(func=cmd_backlight)
