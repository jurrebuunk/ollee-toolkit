"""0x30 -> 0x50 read, 0x31 write: two face settings stored together.

Firmware 00.01.11 (handlers 0x08010070 / 0x08010114): 5 bytes =
BE u32 config +0x48 + u8 config +0x27.
- +0x48 (user's watch: 100) belongs to the Steps face (read by the step counter
  0x0801bc28, set from the face's own menu 0x0801befc). Meaning not pinned down.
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
    return {"steps_setting": be(p[0:4]), "heart_rate_setting": p[4]}


def apply_face_settings(raw: bytes, *, steps: int | None = None, heart_rate: int | None = None) -> bytes:
    if len(raw) < 5:
        raise ValueError(f"face settings read-back too short ({len(raw)} bytes), refusing to write")
    out = bytearray(raw[:5])
    if steps is not None:
        if not 0 <= steps <= 0xFFFFFFFF:
            raise ValueError("steps setting must fit in 32 bits")
        out[0:4] = steps.to_bytes(4, "big")
    if heart_rate is not None:
        if heart_rate not in HEART_RATE_VALUES:
            raise ValueError(f"heart rate setting must be one of {HEART_RATE_VALUES}")
        out[4] = heart_rate
    return bytes(out)


def expected_readback(payload: bytes) -> bytes:
    return payload
