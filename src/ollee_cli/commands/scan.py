"""Finding the watch: `scan`, `use`."""

from __future__ import annotations

import sys

import ollee

from ..common import EXIT_BT, EXIT_NOREPLY, EXIT_OK, CliError, config_path, emit, load_config, save_config


async def cmd_scan(args) -> int:
    if args.fake:
        found = [{"address": "FA:KE:00:00:00:01", "name": "Ollee Watch (fake)", "rssi": -50,
                  "likely_ollee": True, "forge": False}]
    else:
        try:
            found = await ollee.scan(timeout=args.scan_timeout, all_devices=args.all)
        except Exception as e:  # noqa: BLE001
            raise CliError(f"scan failed: {e}", EXIT_BT) from e
    emit(args, found)
    if not found:
        if not args.json:
            print("no watch found (disconnect the phone app / press a watch button, or try --all)", file=sys.stderr)
        return EXIT_NOREPLY
    if args.save:
        best = next((d for d in found if d["likely_ollee"]), None)
        if best is None:
            raise CliError("nothing that looks like an Ollee watch to save; use `ollee use ADDR`", EXIT_NOREPLY)
        cfg = load_config()
        cfg["address"] = best["address"]
        save_config(cfg)
        print(f"saved {best['address']} as default watch", file=sys.stderr)
    return EXIT_OK


async def cmd_use(args) -> int:
    cfg = load_config()
    cfg["address"] = args.addr
    save_config(cfg)
    emit(args, {"address": args.addr, "config": str(config_path())})
    return EXIT_OK


def register(sub, common) -> None:
    s = sub.add_parser("scan", parents=[common], help="find nearby watches")
    s.add_argument("--all", action="store_true", help="list every BLE device")
    s.add_argument("--save", action="store_true", help="save the best match as default watch")
    s.add_argument("--scan-timeout", type=float, default=30.0, help="max seconds (stops early when a watch is seen)")
    s.set_defaults(func=cmd_scan)

    s = sub.add_parser("use", parents=[common], help="save a default watch address")
    s.add_argument("addr")
    s.set_defaults(func=cmd_use)
