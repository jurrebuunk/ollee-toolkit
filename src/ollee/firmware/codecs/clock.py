"""0x23 write + 0x24 read: clock (UTC epoch + home UTC offset) and location for sun/moon.

Layout (FreeOllee-Faces, on-device verified, all little-endian, 20 bytes):
u32 unix seconds, i32 utc_offset seconds, i32 lat x 1000, i32 lon x 1000, u16 0x0003, u16 0xFFFF.
Firmware 00.01.11 (0x0800d244): the u16 0x0003 is milliseconds added to the RTC; the
u16 0xFFFF goes to config +0xea, a minutes offset the Sun & Moon face applies when it
is not FFFF (0x080214f0). The RTC runs on local time (unix + offset).
0x24 reads the clock back (watch time + stored offset), see decode_clock.
"""

from __future__ import annotations

import datetime as _dt
import struct
import time as _time

from ._bytes import Decoded, too_short

TRAILER_FLAG, TRAILER_WORD = 0x0003, 0xFFFF


MAX_SUNMOON_OFFSET_MIN = 24 * 60 - 1


def encode_clock(epoch_s: int, utc_offset_s: int, lat: float, lon: float,
                 sunmoon_offset_min: int | None = None) -> bytes:
    """``sunmoon_offset_min``: shift the Sun & Moon face's times by this many minutes (config +0xea,
    applied by 0x080214f0); None sends FFFF = no shift. -1 is that same sentinel, so it can't be used."""
    if sunmoon_offset_min is None:
        word = TRAILER_WORD
    else:
        if not -MAX_SUNMOON_OFFSET_MIN <= sunmoon_offset_min <= MAX_SUNMOON_OFFSET_MIN or sunmoon_offset_min == -1:
            raise ValueError(f"sun/moon offset must be -{MAX_SUNMOON_OFFSET_MIN}..{MAX_SUNMOON_OFFSET_MIN} minutes "
                             "(not -1, which means 'none')")
        word = sunmoon_offset_min & 0xFFFF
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


