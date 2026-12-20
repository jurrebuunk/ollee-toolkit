"""0x2E -> 0x4E read, 0x2F write: 6-character name tag (hold ALARM on the clock face)."""

from __future__ import annotations

from ._bytes import Decoded


def decode_nametag(p: bytes) -> Decoded:
    return {"text": p.decode("ascii", "replace")}


MAX_LEN = 6


def encode_nametag(text: str) -> bytes:
    """<= 6 printable ASCII chars, padded with spaces (the watch shows all 6 cells)."""
    if len(text) > MAX_LEN:
        raise ValueError(f"name tag is at most {MAX_LEN} characters, got {len(text)}")
    if not all(0x20 <= ord(c) <= 0x7E for c in text):
        raise ValueError("name tag must be printable ASCII")
    return text.ljust(MAX_LEN).encode("ascii")


def expected_readback(payload: bytes) -> bytes:
    return payload
