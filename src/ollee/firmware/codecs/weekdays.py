"""0x35 -> 0x55 read, 0x34 write: world-time offset + weekday labels (also the badge).

Pitfall: offset and labels share 0x34. Always read 0x35 first and keep the offset
(FreeOllee-Faces issue #34 reset World Time to +9:00).
"""

from __future__ import annotations

from ._bytes import Decoded, be_signed, too_short


def fmt_offset(seconds: int) -> str:
    sign = "+" if seconds >= 0 else "-"
    s = abs(seconds)
    return f"{sign}{s // 3600}:{(s % 3600) // 60:02d}"


def decode_weekdays(p: bytes) -> Decoded:
    if w := too_short(p, 4):
        return w
    off = be_signed(p[0:4])
    names = p[4:].decode("ascii", "replace")
    return {
        "world_time_offset_seconds": off,
        "world_time_offset": fmt_offset(off),
        "weekday_labels": [names[i : i + 2] for i in range(0, len(names), 2)],
    }


DEFAULT_LABELS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
MAX_OFFSET_S = 18 * 3600


def parse_offset(s: str) -> int:
    """'+1', '-5:30', '0', '+05:45', 'UTC+9' -> seconds."""
    t = s.strip()
    if t.lower().startswith("utc"):
        t = t[3:] or "0"
    sign = -1 if t.startswith("-") else 1
    t = t.lstrip("+-")
    h, _, m = t.partition(":")
    try:
        sec = sign * (int(h) * 3600 + (int(m) if m else 0) * 60)
    except ValueError:
        raise ValueError(f"offset must look like +1, -5:30 or 0, got {s!r}") from None
    if abs(sec) > MAX_OFFSET_S or (m and not 0 <= int(m) < 60):
        raise ValueError(f"offset out of range: {s!r}")
    return sec


def badge_cell(count: int) -> str:
    # the 2nd cell digit only renders 0/1 cleanly (openOllee): 1-9 -> "N ", 10/11, cap 11
    if count <= 0:
        return "  "
    if count <= 9:
        return f"{count} "
    return str(min(count, 11))


def encode_weekdays(offset_s: int, labels: list[str]) -> bytes:
    if len(labels) != 7:
        raise ValueError("need exactly 7 weekday labels")
    if abs(offset_s) > MAX_OFFSET_S:
        raise ValueError("world time offset out of range (+-18 h)")
    cells = []
    for lab in labels:
        if not all(0x20 <= ord(c) <= 0x7E for c in lab) or len(lab) > 2:
            raise ValueError(f"weekday label must be <= 2 printable ASCII chars: {lab!r}")
        cells.append(lab.ljust(2))
    return offset_s.to_bytes(4, "big", signed=True) + "".join(cells).encode("ascii")


def current(raw: bytes) -> tuple[int, list[str]]:
    """(offset, labels) from a 0x35 read, for read-modify-write."""
    d = decode_weekdays(raw)
    if "warnings" in d or len(d["weekday_labels"]) != 7:
        raise ValueError(f"unexpected weekday read-back {raw.hex(' ')}, refusing to write")
    return d["world_time_offset_seconds"], d["weekday_labels"]


def expected_readback(payload: bytes) -> bytes:
    return payload
