"""0x3C -> 0x5C read, 0x3B write: the Databank face's 10 entries.

Firmware 00.01.11 (handlers 0x08010cdc / 0x08010db4, face 0x08017b50): 220 bytes =
10 entries x 22 bytes: [icon, text (20 bytes, NUL padded), pad]. An entry is empty
when its first text byte is 00 or FF. The face shows 6 characters and scrolls
longer text; with an icon it shows the icon glyph + 4 characters. Icon 1..5 is drawn
with the glyph for 'P', 'L', 'N', 'r', 'S' (custom symbols; meaning not known yet).
A write replaces all 10 entries. Forge faces read these with ``databank(0..9)``.
"""

from __future__ import annotations

from ._bytes import Decoded, too_short

ENTRIES, ENTRY_LEN, TEXT_LEN = 10, 22, 20
SIZE = ENTRIES * ENTRY_LEN  # 220
ICON_GLYPHS = {1: "P", 2: "L", 3: "N", 4: "r", 5: "S"}


def decode_databank(p: bytes) -> Decoded:
    if w := too_short(p, SIZE):
        return w
    entries = []
    for i in range(ENTRIES):
        e = p[i * ENTRY_LEN : (i + 1) * ENTRY_LEN]
        empty = e[1] in (0x00, 0xFF)
        text = "" if empty else e[1 : 1 + TEXT_LEN].split(b"\x00")[0].decode("ascii", "replace")
        entries.append({"slot": i, "icon": e[0] if e[0] != 0xFF else 0, "text": text, "empty": empty})
    return {"entries": entries}


def check_text(text: str) -> bytes:
    b = text.encode("ascii", "strict") if text.isascii() else None
    if b is None or any(c < 0x20 or c > 0x7E for c in b):
        raise ValueError(f"databank text must be printable ASCII, got {text!r}")
    if len(b) > TEXT_LEN:
        raise ValueError(f"databank text is at most {TEXT_LEN} characters ({len(b)} given)")
    return b


def apply_databank(raw: bytes, slot: int, text: str | None = None, icon: int | None = None) -> bytes:
    """Read-modify-write one entry (slot 0-9); every other byte is kept."""
    if len(raw) < SIZE:
        raise ValueError(f"databank read-back too short ({len(raw)} bytes), refusing to write")
    if not 0 <= slot < ENTRIES:
        raise ValueError("databank slot must be 0-9")
    out = bytearray(raw[:SIZE])
    e = slot * ENTRY_LEN
    if out[e + 1] == 0xFF:  # erased flash: start the entry clean
        out[e : e + ENTRY_LEN] = bytes(ENTRY_LEN)
    if text is not None:
        out[e + 1 : e + 1 + TEXT_LEN] = check_text(text).ljust(TEXT_LEN, b"\x00")
    if icon is not None:
        if not 0 <= icon <= 5:
            raise ValueError("icon must be 0 (none) or 1-5")
        out[e] = icon
    return bytes(out)


def expected_readback(payload: bytes) -> bytes:
    return payload
