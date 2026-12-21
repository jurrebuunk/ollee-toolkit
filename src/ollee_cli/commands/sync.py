"""`sync` (clock + timezone + location [+ badge]) and `restore` from a backup."""

from __future__ import annotations

import json
from pathlib import Path

import time

import ollee.ops
from ollee.features import local_utc_offset
from ollee.extras import open_meteo
from ollee.firmware.codecs import clock

from ..common import EXIT_OK, EXIT_USAGE, CliError, add_write_options, connect, data_dir, emit_write, \
    load_config, save_config


async def cmd_sync(args) -> int:
    cfg = load_config()
    if (args.lat is None) != (args.lon is None):
        raise CliError("give both --lat and --lon", EXIT_USAGE)
    lat, lon = (args.lat, args.lon) if args.lat is not None else (cfg.get("location") or (None, None))
    if lat is None:
        raise CliError("no location: pass --lat/--lon once with --save-location (used for sunrise/sunset)",
                       EXIT_USAGE)
    if args.save_location:
        cfg["location"] = [lat, lon]
        save_config(cfg)
    # the tide interval is sent with every sync, so it is remembered like the location
    if args.tide_interval is not None:
        cfg["tide_interval_min"] = None if args.tide_interval.lower() == "none" else int(args.tide_interval)
        cfg.pop("sunmoon_offset_min", None)
        if not args.dry_run:
            save_config(cfg)
    tide = cfg.get("tide_interval_min", cfg.get("sunmoon_offset_min"))  # pre-0.9 key
    payload = clock.encode_clock(int(time.time()), local_utc_offset(), lat, lon, tide)  # validates first
    if args.dry_run:
        emit_write(args, {"clock": {"dry_run": True, "target": "0x23", "would_send": payload.hex(" ")}})
        return EXIT_OK
    forecast, notes = None, []
    if args.all:
        try:
            forecast = open_meteo.fetch_open_meteo(lat, lon)
        except OSError as e:
            notes.append(f"weather skipped: Open-Meteo request failed ({e})")
    async with connect(args) as w:
        if args.all:
            res = await ollee.ops.sync_all(w, lat=lat, lon=lon, forecast=forecast,
                                           history_path=data_dir() / "steps.csv", badge=args.badge,
                                           normal_labels=cfg.get("weekday_labels"), tide_interval_min=tide)
        else:
            res = await ollee.ops.sync(w, lat=lat, lon=lon, badge=args.badge,
                                       normal_labels=cfg.get("weekday_labels"), tide_interval_min=tide)
    if notes:
        res["notes"] = notes
    emit_write(args, res)
    return EXIT_OK


async def cmd_restore(args) -> int:
    try:
        backup = json.loads(Path(args.file).read_text())
    except (OSError, json.JSONDecodeError) as e:
        raise CliError(f"cannot read backup: {e}", EXIT_USAGE) from e
    only = [x for part in args.only for x in part.split(",") if x] or None
    async with connect(args) as w:
        res = await ollee.ops.restore(w, backup, only=only, dry_run=args.dry_run,
                                      ignore_firmware=args.ignore_firmware)
    emit_write(args, res)
    return EXIT_OK


def register(sub, common) -> None:
    s = sub.add_parser("sync", parents=[common], help="set clock, timezone and location (+ badge) in one go")
    s.add_argument("--lat", type=float)
    s.add_argument("--lon", type=float)
    s.add_argument("--save-location", action="store_true", help="remember --lat/--lon for next time")
    s.add_argument("--badge", type=int, metavar="N", help="also set the notification badge (0 clears)")
    s.add_argument("--tide-interval", "--tide-offset", dest="tide_interval", metavar="MIN|none",
                   help="lunitidal interval for the Tide mode, in minutes (remembered; none = not set)")
    s.add_argument("--all", action="store_true",
                   help="also send the Open-Meteo forecast (only lat/lon is sent) and save the history to CSV "
                        "(nothing is deleted)")
    add_write_options(s)
    s.set_defaults(func=cmd_sync)

    s = sub.add_parser("restore", parents=[common], help="write back settings from a backup file")
    s.add_argument("file")
    s.add_argument("--only", action="append", default=[], metavar="REGS",
                   help="comma list of: " + ", ".join(ollee.ops.restorable()))
    s.add_argument("--ignore-firmware", action="store_true", help="allow a backup from other firmware")
    add_write_options(s)
    s.set_defaults(func=cmd_restore)
