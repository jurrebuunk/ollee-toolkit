"""Step history: 0x27 pending count, 0x28 next record (cursor), 0x2D commit (deletes!)."""

from __future__ import annotations

import datetime as dt

from ._bytes import Decoded, be, too_short


def decode_activity_count(p: bytes) -> Decoded:
    if w := too_short(p, 4):
        return w
    return {"pending_records": be(p[0:4])}


def _local(t: int) -> str:
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).replace(tzinfo=None).isoformat()


def decode_activity_record(p: bytes) -> Decoded:
    # 16 bytes, BE u32: typeFlags, start, end, steps (openOllee).
    # start/end count seconds of the watch's LOCAL wall clock, not UTC (seen on the
    # user's watch), so they are shown without a timezone. The watch closes a record
    # on every BLE connect.
    if w := too_short(p, 16, exact=True):
        return w
    flags, start, end, steps = (be(p[i : i + 4]) for i in range(0, 16, 4))
    return {
        "type_flags": flags,
        "start": _local(start),
        "end": _local(end),
        "start_epoch": start,
        "end_epoch": end,
        "steps": steps,
    }



