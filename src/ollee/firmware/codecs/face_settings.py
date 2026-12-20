"""0x30 -> 0x50 read, 0x31 write: two face settings stored together.

Firmware 00.01.11 (handlers 0x08010070 / 0x08010114): 5 bytes =
BE u32 config +0x48 + u8 config +0x27.
- +0x48: the daily step goal, in steps. The step counter (0x0801bc28) loads it into RAM
  0x20004ce8 and compares today's count (0x20004ce4) against it; reaching it fires event
  0x2d once a day, which plays sound 2 when settings bit 5 is set (0x0801c004). The user's
  watch read 100 on 2026-12-18 and 9000 on 2026-12-20 (changed in the official app).
- +0x27 (user's watch: 20) belongs to the Heart Rate face (0x0801c5f8 / 0x0801c1bc):
  the face's button cycles it 5 -> 10 -> 20 -> 30; outside 5..30 it falls back to 20.
  Only used when settings bit 10 is set.
"""

from __future__ import annotations

from ._bytes import Decoded, be, too_short

HEART_RATE_VALUES = (5, 10, 20, 30)


def decode_face_settings(p: bytes) -> Decoded:
    if w := too_short(p, 5):
        return w
    goal = be(p[0:4])
    # "steps_setting" is the pre-0.7 name of the same value, kept for scripts
    return {"step_goal": goal, "steps_setting": goal, "heart_rate_setting": p[4]}


def apply_face_settings(raw: bytes, *, steps: int | None = None, heart_rate: int | None = None,
                        step_goal: int | None = None) -> bytes:
    if len(raw) < 5:
        raise ValueError(f"face settings read-back too short ({len(raw)} bytes), refusing to write")
    out = bytearray(raw[:5])
    steps = step_goal if step_goal is not None else steps
    if steps is not None:
        if not 0 <= steps <= 0xFFFFFFFF:
            raise ValueError("step goal must be 0..4294967295")
        out[0:4] = steps.to_bytes(4, "big")
    if heart_rate is not None:
        if heart_rate not in HEART_RATE_VALUES:
            raise ValueError(f"heart rate setting must be one of {HEART_RATE_VALUES}")
        out[4] = heart_rate
    return bytes(out)


def expected_readback(payload: bytes) -> bytes:
    return payload
