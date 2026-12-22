"""History queue: 0x27 pending count, 0x28 next record (cursor), 0x2D commit (deletes!).

Despite the name it holds more than steps. Every record is 16 bytes, BE u32
[type, start, end, value], written by 0x08011408 (firmware 00.01.11):

  type 0  steps        step counter 0x0801bc28: start/end of the period, value = steps
  type 1  temperature  Temperature face, hourly (0x08022068, needs settings bit 2):
                       value = hundredths of a degree C (the face divides by 100)
  type 2  heart_rate   Heart Rate face measurement (0x0801c420 -> 0x08011946): value = bpm
  type 3  counter      Counter face, when cleared with settings bit 14 (0x08011914): value = count
  type 6  stopwatch    Stopwatch, with settings bit 15 (0x0801dacc): value = elapsed ms (the face divides
                       the same field by 1000 and 3600, 0x0801d7f0)

Times count seconds of the watch's LOCAL clock, not UTC.
"""

from __future__ import annotations

import datetime as dt

from ._bytes import Decoded, be, too_short


def decode_activity_count(p: bytes) -> Decoded:
    if w := too_short(p, 4):
        return w
    return {"count": be(p[0:4])}


def _local(t: int) -> str:
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).replace(tzinfo=None).isoformat()


def decode_activity_record(p: bytes) -> Decoded:
    # 16 bytes, BE u32: typeFlags, start, end, steps (openOllee).
    # start/end count seconds of the watch's LOCAL wall clock, not UTC (seen on the
    # user's watch), so they are shown without a timezone. The watch closes a record
    # on every BLE connect.
    if w := too_short(p, 16, exact=True):
        return w
    flags, start, end, value = (be(p[i : i + 4]) for i in range(0, 16, 4))
    kind = KINDS.get(flags, f"type_{flags}")
    out: Decoded = {
        "type": flags,
        "kind": kind,
        "start": _local(start),
        "end": _local(end) if end else None,
        "value": to_value(kind, value),
    }
    return out


# value per kind, in its natural unit: steps, °C, bpm, count, seconds
SCALE = {"temperature": 100, "stopwatch": 1000}


def to_value(kind: str, raw: int) -> int | float:
    return round(raw / SCALE[kind], 3) if kind in SCALE else raw


def raw_value(kind: str, value: int | float) -> int:
    return round(value * SCALE[kind]) if kind in SCALE else int(value)


def local_epoch(local_iso: str) -> int:
    """Watch-local ISO time back to the watch's own seconds counter."""
    return int(dt.datetime.fromisoformat(local_iso).replace(tzinfo=dt.timezone.utc).timestamp())


KINDS = {0: "steps", 1: "temperature", 2: "heart_rate", 3: "counter", 6: "stopwatch"}



