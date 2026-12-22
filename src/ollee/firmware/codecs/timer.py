"""0x2C -> 0x4C read, 0x26 write: quick timer and 10 interval slots."""

from __future__ import annotations

from ._bytes import Decoded, too_short


def decode_timer(p: bytes) -> Decoded:
    # [h, m, s, startMode] quick timer, then optionally 10 x LE u32 interval slots.
    # fw 00.01.11 returns only the 4-byte header (openOllee, seen on the user's watch).
    if w := too_short(p, 4):
        return w
    out: Decoded = {
        "quick_timer": f"{p[0]}:{p[1]:02d}:{p[2]:02d}",
        "quick_timer_seconds": p[0] * 3600 + p[1] * 60 + p[2],
        "running": p[3] == 2,
        "state": p[3],
    }
    slots = [int.from_bytes(p[i : i + 4], "little") for i in range(4, len(p) - 3, 4)]
    if slots:
        out["interval_slots_seconds"] = slots
    return out


SLOTS = 10
MAX_SLOT_S = 359_999  # 99:59:59
START_MODES = {"save": 0, "single": 1, "interval": 2}


def parse_duration(s: str) -> int:
    """'90' (s), '5:00' (m:s), '1:30:00' (h:m:s) -> seconds."""
    parts = [int(p) for p in s.strip().split(":")]
    if not 1 <= len(parts) <= 3 or any(p < 0 for p in parts):
        raise ValueError(f"bad duration {s!r}")
    sec = 0
    for p in parts:
        sec = sec * 60 + p
    return sec


def encode_timer(quick_s: int, slots: list[int], mode: str = "save") -> bytes:
    if mode not in START_MODES:
        raise ValueError(f"start mode must be one of {list(START_MODES)}")
    if not 0 <= quick_s <= MAX_SLOT_S:
        raise ValueError("quick timer must be 0..99:59:59")
    if len(slots) > SLOTS or any(not 0 <= s <= MAX_SLOT_S for s in slots):
        raise ValueError(f"at most {SLOTS} slots of 0..99:59:59")
    padded = list(slots) + [0] * (SLOTS - len(slots))
    head = bytes([quick_s // 3600, quick_s % 3600 // 60, quick_s % 60, START_MODES[mode]])
    return head + b"".join(s.to_bytes(4, "little") for s in padded)


def expected_readback(payload: bytes) -> bytes:
    # fw 00.01.11 reads back only [h, m, s, state]; state is "running" (2) or not, not the start mode,
    # so the command ignores byte 3 when comparing (readback_ignore)
    return payload[:4]
