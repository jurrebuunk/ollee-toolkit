"""0x23 write + 0x24 read: clock (UTC epoch + home UTC offset) and location for sun/moon.

Layout (FreeOllee-Faces, on-device verified, all little-endian, 20 bytes):
u32 unix seconds, i32 utc_offset seconds, i32 lat x 1000, i32 lon x 1000, u16 0x0003, u16 0xFFFF.
Firmware 00.01.11 (0x0800d244): the u16 0x0003 is milliseconds added to the RTC; the
u16 0xFFFF goes to config +0xea, the lunitidal interval in minutes for the Tide mode (the
official app's "Settings > Time > Location & Tide"); FFFF = not set. The RTC runs on local time (unix + offset).
0x24 reads the clock back (watch time + stored offset), see decode_clock.
"""

from __future__ import annotations

import datetime as _dt
import struct
import time as _time

from ._bytes import Decoded, too_short

TRAILER_FLAG, TRAILER_WORD = 0x0003, 0xFFFF


MAX_TIDE_INTERVAL_MIN = 24 * 60 - 1


def encode_clock(epoch_s: int, utc_offset_s: int, lat: float, lon: float,
                 tide_interval_min: int | None = None) -> bytes:
    """``tide_interval_min``: the lunitidal interval in minutes for the Tide mode of the Sun, Moon & Tide
    face (config +0xea; 0x080214f0 estimates the next high/low tides from it). None sends FFFF = not set
    (the face shows "sync"); -1 is that same sentinel, so it can't be used."""
    if tide_interval_min is None:
        word = TRAILER_WORD
    else:
        if not -MAX_TIDE_INTERVAL_MIN <= tide_interval_min <= MAX_TIDE_INTERVAL_MIN or tide_interval_min == -1:
            raise ValueError(f"tide interval must be -{MAX_TIDE_INTERVAL_MIN}..{MAX_TIDE_INTERVAL_MIN} minutes "
                             "(not -1, which means 'none')")
        word = tide_interval_min & 0xFFFF
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("latitude must be -90..90 and longitude -180..180")
    if abs(utc_offset_s) > 18 * 3600:
        raise ValueError("UTC offset out of range")
    return struct.pack(
        "<IiiiHH", int(epoch_s), int(utc_offset_s), round(lat * 1000), round(lon * 1000), TRAILER_FLAG, word
    )


# -- 0x24 -> 0x44 read (firmware 00.01.11, handler 0x0800fa38) ------------------------
# 8 bytes, little-endian: u32 watch RTC time and i32 stored UTC offset (config +0x6c).
# The RTC runs on local time (0x23 sets it to unix + offset), so the first value is
# "local seconds since 1970"; UTC = value - offset.

def decode_clock(p: bytes) -> Decoded:
    if w := too_short(p, 8):
        return w
    local_s, off = struct.unpack("<Ii", p[:8])
    utc_s = local_s - off
    tz = _dt.timezone(_dt.timedelta(seconds=off))
    return {
        "watch_time": _dt.datetime.fromtimestamp(utc_s, tz).isoformat(),
        "utc_offset_seconds": off,
        "drift_seconds": utc_s - int(_time.time()),
    }


