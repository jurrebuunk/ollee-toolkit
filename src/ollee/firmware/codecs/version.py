"""0x2A -> 0x4A: hardware/firmware version and battery voltage."""

from __future__ import annotations

import re

from ._bytes import Decoded, be

_VERSION_RE = re.compile(rb"\d{2}\.\d{2}\.\d{4}\.\d{2}\.\d{2}")
BATTERY_OFFSET = 34  # trailing BE uint16 millivolts in the 36-byte payload
# payload = "DEADBEEF" + hw (8 chars) + fw (8 chars) + "DEADBEEF" (openOllee: hw [8:16], fw [16:24])
HW_SLICE, FW_SLICE = slice(8, 16), slice(16, 24)
# coin cell, linear estimate (openOllee): 2400 mV = 0 %, 3000 mV = 100 %
BATTERY_EMPTY_MV, BATTERY_FULL_MV = 2400, 3000


def _ascii_field(p: bytes, sl: slice) -> str | None:
    b = p[sl]
    if len(b) != sl.stop - sl.start or not all(0x20 <= c <= 0x7E for c in b):
        return None
    return b.decode().strip()


def decode_version(p: bytes) -> Decoded:
    m = _VERSION_RE.search(p)
    out: Decoded = {
        "firmware": _ascii_field(p, FW_SLICE),
        "hardware": _ascii_field(p, HW_SLICE),
    }
    if out["firmware"] is None and m:  # the version string elsewhere in the payload: hw (8) + fw (8)
        full = m.group().decode()
        out.update(firmware=full[8:], hardware=full[:8])
    if len(p) >= BATTERY_OFFSET + 2:
        mv = be(p[BATTERY_OFFSET : BATTERY_OFFSET + 2])
        pct = (mv - BATTERY_EMPTY_MV) * 100 / (BATTERY_FULL_MV - BATTERY_EMPTY_MV)
        out.update(battery_mv=mv, battery_percent=max(0, min(100, round(pct))))
    else:
        out["battery_mv"] = None
    return out


