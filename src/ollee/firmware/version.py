"""Firmware version numbers.

The watch reports e.g. ``01.05.0000.01.11``: hardware ``01.05.00`` + firmware
``00.01.11`` (0x2A reply, bytes 8-16 and 16-24). Only the firmware part decides
which commands and quirks apply; the hardware part is recorded for reference.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import total_ordering

_FULL = re.compile(r"^(\d{2})\.(\d{2})\.(\d{2})(\d{2})\.(\d{2})\.(\d{2})$")  # 01.05.0000.01.11
_SHORT = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{1,2})$")  # 00.01.11


@total_ordering
@dataclass(frozen=True)
class FirmwareVersion:
    major: int
    minor: int
    patch: int

    @classmethod
    def parse(cls, s: str | FirmwareVersion) -> FirmwareVersion:
        if isinstance(s, FirmwareVersion):
            return s
        t = s.strip()
        if m := _FULL.match(t):  # hw.hw.hw + fw.fw.fw
            return cls(int(m.group(4)), int(m.group(5)), int(m.group(6)))
        if m := _SHORT.match(t):
            return cls(*(int(g) for g in m.groups()))
        raise ValueError(f"not a firmware version: {s!r}")

    def __lt__(self, other: FirmwareVersion) -> bool:
        return (self.major, self.minor, self.patch) < (other.major, other.minor, other.patch)

    def __str__(self) -> str:
        return f"{self.major:02d}.{self.minor:02d}.{self.patch:02d}"


def hardware_of(full: str) -> str | None:
    """'01.05.0000.01.11' -> '01.05.00'."""
    m = _FULL.match(full.strip())
    return f"{m.group(1)}.{m.group(2)}.{m.group(3)}" if m else None


def in_range(v: FirmwareVersion, since: str, until: str | None) -> bool:
    """``since`` inclusive, ``until`` exclusive (the first version that no longer has it)."""
    return FirmwareVersion.parse(since) <= v and (until is None or v < FirmwareVersion.parse(until))
