"""ollee - talk to an Ollee Watch from Python (and the `ollee` command line).

    async with ollee.connect("00:80:E1:XX:XX:XX") as w:
        await w.alarm.set(time="07:00")

Layers, bottom to top:
  protocol      frames, CRC, chunks (same on every firmware)
  transport     links: BleakLink (Bluetooth), FakeLink (tests)
  firmware      commands, quirks and byte layouts per firmware version
  session       request/reply, safety guard, firmware detection
  watch         Watch = session + one accessor per feature (ollee.features)
  ops, extras   multi-step jobs; helpers that aren't part of the protocol
"""

from . import firmware, protocol
from .errors import TransportError, Unsupported, UnsafeTarget, WatchTimeout, WriteMismatch
from .firmware import Firmware, FirmwareVersion, resolve
from .protocol import Frame, ProtocolError, Reassembler
from .session import Session
from .transport import BleakLink, FakeLink, Link, scan
from .watch import OlleeWatch, Watch, connect

__version__ = "0.8.0b1"

__all__ = [
    "BleakLink", "FakeLink", "Firmware", "FirmwareVersion", "Frame", "Link", "OlleeWatch", "ProtocolError",
    "Reassembler", "Session", "TransportError", "Unsupported", "UnsafeTarget", "Watch", "WatchTimeout",
    "WriteMismatch", "connect", "firmware", "protocol", "resolve", "scan",
]
