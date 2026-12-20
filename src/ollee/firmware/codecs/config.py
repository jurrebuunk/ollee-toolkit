"""0x32 -> 0x52 read, 0x33 write (read-modify-write only!): settings and backlight.

Firmware 00.01.11 (0x32 handler 0x08010204, 0x33 handler 0x08010368 + 0x0801519e):
15 bytes = BE u32 settings mask (config +0x44), BE u32 auto-sleep seconds (+0x50),
FF RR GG BB backlight colour (+0x4c), u8 backlight dim shift 0..8 (+0x26: each colour
channel is shifted right by it, so 0 = full, 8 = off), u8 +0x7c, u8 +0xc0.
+0x7c is only read by 0x08016894 and +0xc0 only by 0x0801c9e4 (Heart Rate face code);
their meaning is not known yet.
"""

from __future__ import annotations

from ._bytes import Decoded, be, too_short

BIT_AUTOSLEEP = 6
# flipped on (and nothing else) when the user enabled "BLE always on" in the
# official app between two reads on 2026-12-18 - likely, not proven
BIT_BLE_ALWAYS_ON_PROBABLY = 13
AUTOSLEEP_PERIODS = (5, 10, 30, 60, 120)
BACKLIGHT_OFFSET = 8  # FF RR GG BB (benjaminali.com write-up, openOllee)
DIM_OFFSET = 12
MAX_DIM = 8
# What the firmware does with each settings bit, as far as the code shows. Names are
# only given where the consumer is clear; the rest needs the official-app diff method.
BIT_NOTES = {
    0: "used by the step counter and Heart Rate face code",
    1: "step counter accumulates only when set (0x0801bc28)",
    6: "auto-sleep",
    10: "Heart Rate face uses its 5/10/20/30 setting (0x0801c5f8)",
    13: "BLE always on (probably: flipped when the user enabled it in the app)",
    14: "checked when a Multi-Alarm slot rings (0x08017020)",
    20: "read when Multi-Alarm slots load (0x080170b8)",
}


def decode_config(p: bytes) -> Decoded:
    if w := too_short(p, 8):
        return w
    mask = be(p[0:4])
    out: Decoded = {
        "settings_mask": f"0x{mask:08x}",
        "autosleep": bool(mask >> BIT_AUTOSLEEP & 1),
        "autosleep_seconds": be(p[4:8]),
    }
    b = BACKLIGHT_OFFSET
    if len(p) >= b + 4 and p[b] == 0xFF:
        out["backlight_rgb"] = f"#{p[b + 1]:02x}{p[b + 2]:02x}{p[b + 3]:02x}"
    out["ble_always_on_probably"] = bool(mask >> BIT_BLE_ALWAYS_ON_PROBABLY & 1)
    out["bits_set"] = [i for i in range(32) if mask >> i & 1]
    for i, key in ((DIM_OFFSET, "backlight_dim"), (13, "byte_7c"), (14, "byte_c0")):
        if len(p) > i:
            out[key] = p[i]
    if len(p) > 15:
        out["extra"] = p[15:].hex(" ")
    return out


def parse_rgb(s: str) -> tuple[int, int, int]:
    h = s.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"colour must be RRGGBB hex, got {s!r}")
    try:
        v = int(h, 16)
    except ValueError:
        raise ValueError(f"colour must be RRGGBB hex, got {s!r}") from None
    return (v >> 16 & 0xFF, v >> 8 & 0xFF, v & 0xFF)


def apply_config(
    raw: bytes,
    *,
    autosleep: bool | None = None,
    autosleep_seconds: int | None = None,
    backlight: tuple[int, int, int] | None = None,
    dim: int | None = None,
    bits: dict[int, bool] | None = None,
) -> bytes:
    """Read-modify-write: change only the named fields, keep every other byte."""
    if len(raw) < 8:
        raise ValueError(f"config read-back too short ({len(raw)} bytes), refusing to write")
    out = bytearray(raw)
    if autosleep is not None:
        mask = be(out[0:4])
        mask = mask | (1 << BIT_AUTOSLEEP) if autosleep else mask & ~(1 << BIT_AUTOSLEEP)
        out[0:4] = mask.to_bytes(4, "big")
    if autosleep_seconds is not None:
        if autosleep_seconds not in AUTOSLEEP_PERIODS:
            raise ValueError(f"auto-sleep seconds must be one of {AUTOSLEEP_PERIODS}")
        out[4:8] = autosleep_seconds.to_bytes(4, "big")
    if backlight is not None:
        b = BACKLIGHT_OFFSET
        if len(out) < b + 4:
            raise ValueError("this firmware's config has no RGB backlight bytes")
        out[b : b + 4] = bytes([0xFF, *backlight])
    if dim is not None:
        if not 0 <= dim <= MAX_DIM:
            raise ValueError(f"backlight dim must be 0 (full) .. {MAX_DIM} (off)")
        if len(out) <= DIM_OFFSET:
            raise ValueError("this firmware's config has no backlight dim byte")
        out[DIM_OFFSET] = dim
    for bit, on in (bits or {}).items():
        if not 0 <= bit < 32:
            raise ValueError("settings bit must be 0-31")
        mask = be(out[0:4])
        mask = mask | (1 << bit) if on else mask & ~(1 << bit)
        out[0:4] = mask.to_bytes(4, "big")
    return bytes(out)


def parse_bit(s: str) -> tuple[int, bool]:
    """'13=on' -> (13, True)."""
    n, _, v = s.partition("=")
    v = v.strip().lower()
    if v not in ("on", "off", "1", "0"):
        raise ValueError(f"expected BIT=on|off, got {s!r}")
    return int(n, 0), v in ("on", "1")


# -- 0x22 write: live backlight colour (handler 0x0800f7cc) -------------------------------
# payload [mode, R, G, B, dim]: the colour is applied at once; mode 0 also saves it,
# mode 1 saves it and lights the backlight, any other mode only lights it (preview).
LIVE_SAVE, LIVE_SAVE_AND_SHOW, LIVE_PREVIEW = 0, 1, 2


def encode_backlight_live(rgb: tuple[int, int, int], dim: int = 0, mode: int = LIVE_PREVIEW) -> bytes:
    if not 0 <= dim <= MAX_DIM:
        raise ValueError(f"backlight dim must be 0 (full) .. {MAX_DIM} (off)")
    return bytes([mode, *rgb, dim])


# Seen on the user's watch (fw 00.01.11): a 0x33 write is acked and applied, but
# 0x32 keeps returning the old bytes until the next connection. So the read-back
# can only be checked after reconnecting.
READBACK_AFTER_RECONNECT = True


def expected_readback(payload: bytes) -> bytes:
    return payload
