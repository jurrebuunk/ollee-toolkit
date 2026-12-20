"""`gatt`: dump the watch's Bluetooth services (exploration aid)."""

from __future__ import annotations

import ollee

from ..common import EXIT_BT, EXIT_OK, EXIT_USAGE, CliError, emit, make_link


async def cmd_gatt(args) -> int:
    if args.fake:
        raise CliError("gatt needs a real watch", EXIT_USAGE)
    link = make_link(args)
    try:
        await link.connect()
        emit(args, await link.gatt_dump())
    except ollee.TransportError as e:
        raise CliError(str(e), EXIT_BT) from e
    finally:
        await link.disconnect()
    return EXIT_OK


def register(sub, common) -> None:
    s = sub.add_parser("gatt", parents=[common], help="dump the watch's Bluetooth services")
    s.set_defaults(func=cmd_gatt)
