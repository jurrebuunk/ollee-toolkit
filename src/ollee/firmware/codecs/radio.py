"""0x39 -> 0x59 read: the current BLE connection interval (firmware 00.01.11).

BE u16 from RAM 0x20005482. The BLE event handler 0x08024eb4 (packet byte1 0x3E, byte3 3 =
connection update) takes the interval in 1.25 ms units from the packet, multiplies by 1.25
(double literal 0x3ff40000 at 0x0802517c) and stores milliseconds. The firmware itself
requests 36 units = 45 ms (0x08024e14 -> 0x080308c0(handle, 0x24, 0x24, 0, 500)); the
user's watch reads 45.
"""

from __future__ import annotations

from ._bytes import Decoded, be, too_short


def decode_connection_interval(p: bytes) -> Decoded:
    if w := too_short(p, 2):
        return w
    return {"connection_interval_ms": be(p[0:2])}
