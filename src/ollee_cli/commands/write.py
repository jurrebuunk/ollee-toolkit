"""Write commands: nametag, settings, worldtime, weekdays, badge, alarm, timer, faces, button.

Every write is read-modify-write where the register is shared, supports
--dry-run, is preceded by an automatic backup (first write of the run), and is
read back and compared afterwards.
"""

from __future__ import annotations

import json

from ollee.features import is_badge
from ollee.firmware.codecs import alarm, button, config, timer, weekdays

from ..common import EXIT_OK, EXIT_USAGE, CliError, add_write_options, connect, dry, emit_write, load_config, \
    resolve_address, save_config, state_dir


def _onoff(v: str) -> bool:
    v = v.lower()
    if v in ("on", "true", "yes", "1"):
        return True
    if v in ("off", "false", "no", "0"):
        return False
    raise ValueError(f"expected on/off, got {v!r}")


# -- name tag ----------------------------------------------------------------------
async def cmd_nametag(args) -> int:
    from ollee.firmware.codecs import nametag
    nametag.encode_nametag(args.text)  # bad input fails before connecting
    async with connect(args) as w:
        res = await w.nametag.set(args.text, dry_run=dry(args))
    emit_write(args, {"nametag": res})
    return EXIT_OK


# -- settings ------------------------------------------------------------------------
async def cmd_settings(args) -> int:
    changes = {
        "autosleep": None if args.autosleep is None else _onoff(args.autosleep),
        "autosleep_seconds": args.autosleep_seconds,
        "backlight": None if args.backlight is None else config.parse_rgb(args.backlight),
        "dim": args.dim,
        "bits": None,
    }
    named = {n: _onoff(getattr(args, n)) for n in config.NAMED_BITS if getattr(args, n) is not None}
    bedtime = None
    if args.bedtime is not None:
        bedtime = "off" if args.bedtime.lower() == "off" else int(args.bedtime.split(":")[0])
    changes["named"] = named or None
    changes["bedtime_hour"] = bedtime
    changes["clock_format"] = args.clock_format
    bits = dict(config.parse_bit(b) for b in args.bit)
    if args.ble_always_on is not None:
        bits[config.BIT_BLE_ALWAYS_ON_PROBABLY] = _onoff(args.ble_always_on)
    unnamed = sorted(b for b in bits if b not in (config.BIT_AUTOSLEEP, config.BIT_BLE_ALWAYS_ON_PROBABLY,
                                                  *config.NAMED_BITS.values()))
    if unnamed and not args.yes_i_know:
        raise CliError(f"settings bit(s) {unnamed} have no confirmed meaning; add --yes-i-know", EXIT_USAGE)
    changes["bits"] = bits or None
    if all(v is None for v in changes.values()):
        raise CliError("nothing to change: see `ollee settings --help` for the settings", EXIT_USAGE)
    async with connect(args) as w:
        res = await w.settings.set(**changes, dry_run=dry(args))
    emit_write(args, {"config": res})
    return EXIT_OK


# -- world time / weekday labels / badge -----------------------------------------------
async def cmd_worldtime(args) -> int:
    off_new = weekdays.parse_offset(args.offset)
    async with connect(args) as w:
        res = await w.weekdays.set_worldtime(off_new, dry_run=dry(args))
    emit_write(args, {"weekdays": res})
    return EXIT_OK


async def cmd_weekdays(args) -> int:
    labels = [x.upper() for x in args.labels] if args.labels else list(weekdays.DEFAULT_LABELS)
    if len(labels) != 7:
        raise CliError("give 7 labels (Monday first), or none for the defaults", EXIT_USAGE)
    weekdays.encode_weekdays(0, labels)  # bad labels fail before connecting
    async with connect(args) as w:
        res = await w.weekdays.set_labels(labels, dry_run=dry(args))
    if not args.dry_run:
        cfg = load_config()
        cfg["weekday_labels"] = labels
        save_config(cfg)
    emit_write(args, {"weekdays": res})
    return EXIT_OK


async def cmd_badge(args) -> int:
    if args.count < 0:
        raise CliError("badge count must be >= 0", EXIT_USAGE)
    cfg = load_config()
    async with connect(args) as w:
        _, labels = await w.weekdays.current()
        if args.count > 0 and not is_badge(labels) and not args.dry_run:
            cfg["weekday_labels"] = labels  # remember the real labels for clearing later
            save_config(cfg)
        res = await w.weekdays.set_badge(args.count, cfg.get("weekday_labels"), dry_run=dry(args))
        res.pop("previous_labels", None)
    emit_write(args, {"badge": res})
    return EXIT_OK


# -- alarm -----------------------------------------------------------------------------
async def cmd_alarm(args) -> int:
    changes = {
        "enabled": None if args.state is None else _onoff(args.state),
        "time": None if args.time is None else "%02d:%02d" % alarm.parse_time(args.time),
        "days": None if args.days is None else alarm.parse_days(args.days),
        "snooze": None if args.snooze is None else _onoff(args.snooze),
        "snooze_minutes": args.snooze_minutes,
        "hourly_chime": None if args.chime is None else _onoff(args.chime),
        "chime_hours": None if args.chime_hours is None else alarm.parse_hours(args.chime_hours),
        "chime_tone": args.tone,
    }
    if all(v is None for v in changes.values()) and not args.test:
        raise CliError("nothing to change (see `ollee alarm --help`)", EXIT_USAGE)
    # The watch ignores the on/off byte and rings on the alarm's days (quirk alarm_reads_rings_today):
    # `off` clears the days and remembers them, `on` puts them back (or uses --days).
    cfg = load_config()
    state = changes.pop("enabled")
    async with connect(args) as w:
        results = {}
        if state is False:
            if changes["days"] is not None:
                raise CliError("`alarm off` clears the days; don't combine it with --days", EXIT_USAGE)
            rest = {k: v for k, v in changes.items() if v is not None}
            if rest:
                await w.alarm.set(**rest, dry_run=dry(args))
            res = await w.alarm.turn_off(dry_run=dry(args))
            if res["previous_days"] and not args.dry_run:
                cfg["alarm_days"] = res["previous_days"]
                save_config(cfg)
            results["alarm"] = res
        else:
            if state is True and changes["days"] is None:
                changes["days"] = cfg.get("alarm_days") or list(alarm.WEEKDAY_NAMES)
            if state is not None:
                changes["enabled"] = state
            if any(v is not None for v in changes.values()):
                results["alarm"] = await w.alarm.set(**changes, dry_run=dry(args))
        if args.test:  # quirk play_now_ignores_settings: settings first, then a play-only write
            results["test"] = await w.alarm.test(dry_run=dry(args))
    emit_write(args, results)
    return EXIT_OK


# -- timer -----------------------------------------------------------------------------
def _slot_cache_key(args) -> str:
    return "fake" if args.fake else resolve_address(args)


def _load_slot_cache() -> dict:
    try:
        return json.loads((state_dir() / "timer-slots.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {}


async def cmd_timer(args) -> int:
    """Quirk timer_slots_write_only: the watch can't report its interval slots, so the toolkit
    remembers the last slots it wrote (state dir, per watch) and writes them again when
    --slots is not given, instead of wiping them."""
    cache = _load_slot_cache()
    key = _slot_cache_key(args)
    note = None
    if args.slots and args.slots.lower() == "none":
        slots = []
    elif args.slots:
        slots = [timer.parse_duration(x) for x in args.slots.split(",")]
    elif key in cache:
        slots = list(cache[key]["slots_s"])
        note = f"kept the {len(slots)} interval slot(s) this toolkit last wrote ({cache[key]['written']})"
    else:
        slots = []
        note = "interval slots were written empty (the watch can't report them; pass --slots to set some)"
    quick = timer.parse_duration(args.quick) if args.quick is not None else None
    timer.encode_timer(quick or 0, slots, args.start)  # bad input fails before connecting
    async with connect(args) as w:
        res = await w.timer.set(quick_s=quick, slots_s=slots, start=args.start, dry_run=dry(args))
    if not args.dry_run:
        import datetime as dt
        cache[key] = {"slots_s": slots, "written": dt.datetime.now().astimezone().isoformat(timespec="seconds")}
        state_dir().mkdir(parents=True, exist_ok=True)
        (state_dir() / "timer-slots.json").write_text(json.dumps(cache, indent=2) + "\n")
    res_all = {"timer": res}
    if note:
        res_all["note"] = note
    emit_write(args, res_all)
    return EXIT_OK


# -- faces -----------------------------------------------------------------------------
async def cmd_faces(args) -> int:
    if not (args.show or args.hide or args.favorite or args.order):
        raise CliError("nothing to change: give --show, --hide, --favorite and/or --order", EXIT_USAGE)
    split = lambda v: [x for part in v for x in part.split(",") if x]  # noqa: E731
    async with connect(args) as w:
        res = await w.faces.set(show=split(args.show), hide=split(args.hide), favorite=args.favorite,
                                order=split(args.order), dry_run=dry(args))
    emit_write(args, {"faces": res})
    return EXIT_OK


# -- button ----------------------------------------------------------------------------
async def cmd_button(args) -> int:
    async with connect(args) as w:
        res = await w.button.press(args.action, dry_run=dry(args))
    emit_write(args, {"button": res})
    return EXIT_OK


async def cmd_press(args) -> int:
    async with connect(args) as w:
        res = await w.button.event(args.button, args.kind, dry_run=dry(args))
    emit_write(args, {"press": res})
    return EXIT_OK


def register(sub, common) -> None:
    s = sub.add_parser("press", parents=[common], help="press a watch button remotely (any button, down/up/hold)")
    s.add_argument("button", choices=list(button.BUTTONS))
    s.add_argument("kind", nargs="?", default="click", choices=["click", *button.PRESS],
                   help="click = down then up (default); hold = long press")
    add_write_options(s)
    s.set_defaults(func=cmd_press)

    s = sub.add_parser("nametag", parents=[common], help="set the name tag (<= 6 chars)")
    s.add_argument("text")
    add_write_options(s)
    s.set_defaults(func=cmd_nametag)

    s = sub.add_parser("settings", parents=[common], help="auto-sleep and backlight colour")
    s.add_argument("--autosleep", metavar="on|off")
    s.add_argument("--autosleep-seconds", type=int, choices=config.AUTOSLEEP_PERIODS)
    s.add_argument("--backlight", metavar="RRGGBB", help="backlight colour, e.g. 0069ff")
    s.add_argument("--dim", type=int, choices=range(config.MAX_DIM + 1), metavar="0-8",
                   help="backlight dimming: 0 = full brightness, 8 = off")
    s.add_argument("--ble-always-on", metavar="on|off", help="settings bit 13")
    old = {new: o for o, new in config.SETTING_ALIASES.items()}
    for name, (bit, text, experimental) in config.SETTINGS.items():
        flags = ["--" + name.replace("_", "-")] + (["--" + old[name].replace("_", "-")] if name in old else [])
        s.add_argument(*flags, dest=name, metavar="on|off",
                       help=f"{text} (bit {bit}{', experimental' if experimental else ''})")
    s.add_argument("--clock-format", choices=["12h", "24h", "watch"],
                   help="12h / 24h, or 'watch' = switchable with the clock face's button")
    s.add_argument("--bedtime", metavar="HOUR|off", help="hour (0-23) to switch the motion sensor off until a button press")
    s.add_argument("--bit", action="append", default=[], metavar="N=on|off",
                   help="set a raw settings bit (unnamed bits need --yes-i-know)")
    s.add_argument("--yes-i-know", action="store_true")
    add_write_options(s)
    s.set_defaults(func=cmd_settings)

    s = sub.add_parser("worldtime", parents=[common], help="set the World Time face offset (e.g. +9, -5:30)")
    s.add_argument("offset")
    add_write_options(s)
    s.set_defaults(func=cmd_worldtime)

    s = sub.add_parser("weekdays", parents=[common], help="set the 7 weekday labels (none = MO..SU)")
    s.add_argument("labels", nargs="*", metavar="LABEL")
    add_write_options(s)
    s.set_defaults(func=cmd_weekdays)

    s = sub.add_parser("badge", parents=[common], help="show a notification count in the weekday cells (0 clears)")
    s.add_argument("count", type=int)
    add_write_options(s)
    s.set_defaults(func=cmd_badge)

    s = sub.add_parser("alarm", parents=[common], help="change the daily alarm / hourly chime")
    s.add_argument("state", nargs="?", metavar="on|off",
                   help="off clears the alarm's days (the watch rings on its days only) and remembers them; "
                        "on puts them back (or uses --days)")
    s.add_argument("--time", metavar="HH:MM")
    s.add_argument("--days", metavar="DAYS", help="mon,wed,fri | daily | weekdays | weekends | none")
    s.add_argument("--snooze", metavar="on|off")
    s.add_argument("--snooze-minutes", type=int)
    s.add_argument("--chime", metavar="on|off", help="hourly chime")
    s.add_argument("--chime-hours", metavar="RANGES", help="e.g. 6-19 or 8,12,18 or none")
    s.add_argument("--tone", type=int, help="chime tone number")
    s.add_argument("--test", action="store_true", help="play the alarm tone once")
    add_write_options(s)
    s.set_defaults(func=cmd_alarm)

    s = sub.add_parser("timer", parents=[common], help="set the quick timer / interval slots, optionally start")
    s.add_argument("--quick", metavar="DURATION", help="e.g. 5:00 or 1:30:00 (default: keep)")
    s.add_argument("--slots", metavar="LIST",
                   help="up to 10 durations, e.g. 1:00,0:30,1:00, or 'none' (default: the slots last written)")
    s.add_argument("--start", choices=list(timer.START_MODES), default="save")
    add_write_options(s)
    s.set_defaults(func=cmd_timer)

    s = sub.add_parser("faces", parents=[common], help="show/hide/reorder faces, set the favorite")
    s.add_argument("--show", action="append", default=[], metavar="FACES", help="comma list; repeatable")
    s.add_argument("--hide", action="append", default=[], metavar="FACES")
    s.add_argument("--favorite", metavar="FACE|none")
    s.add_argument("--order", action="append", default=[], metavar="FACES", help="these first, in this order")
    add_write_options(s)
    s.set_defaults(func=cmd_faces)

    s = sub.add_parser("button", parents=[common], help="remote action: " + ", ".join(button.ACTIONS))
    s.add_argument("action", choices=list(button.ACTIONS))
    add_write_options(s)
    s.set_defaults(func=cmd_button)
