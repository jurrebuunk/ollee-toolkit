"""0x3A write only: forecast for the Weather face (face 0x14).

Firmware 00.01.11 (handler 0x08010b20, face 0x08023324): 41 bytes =
5 days x 8 bytes + 1 trailing byte (stored at config +0xe9; nothing reads it, send 0).

Day record: [day, month, high, low, (uv << 4) | condition, rain %, humidity %, feels]
- day/month: the face shows the record whose date matches today + N (0x08023214);
  an all-zero day/month list makes the face show "no dat".
- high / low / feels: signed bytes, degrees C (the face converts to F itself).
- condition (low nibble): 0 clear/sunny (by day/night), 1 partly cloudy, 2 cloudy,
  3 rain, 4 snow, 5 storm, 6 fog; 7+ shows "no dat".
- uv (high nibble): UV index 0..15, shown as Lo/Mod/Hi/VHi/Ext (<3, <6, <8, <11, else).
- views on the face: H high, L low, F feels, C condition, P rain %, d humidity %, U UV.
  "d" = humidity is a guess (it is a second percentage); the rest follows from the code.
There is no read command: the watch only acks (0x5A).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

CONDITIONS = ["clear", "partly_cloudy", "cloudy", "rain", "snow", "storm", "fog"]
DAYS, DAY_LEN = 5, 8
SIZE = DAYS * DAY_LEN + 1


def _i8(v: Any, name: str) -> int:
    v = round(float(v))
    if not -128 <= v <= 127:
        raise ValueError(f"{name} {v} out of range -128..127")
    return v & 0xFF


def _pct(v: Any, name: str) -> int:
    v = round(float(v or 0))
    if not 0 <= v <= 100:
        raise ValueError(f"{name} must be 0-100 %")
    return v


def encode_day(d: dict[str, Any]) -> bytes:
    date = d["date"]
    date = dt.date.fromisoformat(date) if isinstance(date, str) else date
    cond = d.get("condition", "clear")
    code = CONDITIONS.index(cond) if isinstance(cond, str) else int(cond)
    if not 0 <= code <= 15:
        raise ValueError(f"condition must be one of {CONDITIONS}")
    uv = round(float(d.get("uv", 0) or 0))
    uv = max(0, min(15, uv))
    return bytes([
        date.day, date.month,
        _i8(d["high"], "high"), _i8(d["low"], "low"),
        (uv << 4) | code,
        _pct(d.get("rain", 0), "rain"), _pct(d.get("humidity", 0), "humidity"),
        _i8(d.get("feels", d["high"]), "feels"),
    ])


def encode_weather(days: list[dict[str, Any]]) -> bytes:
    """Up to 5 days (missing days are sent empty). Returns the 41-byte 0x3A payload."""
    if len(days) > DAYS:
        raise ValueError(f"the watch holds {DAYS} days")
    body = b"".join(encode_day(d) for d in days)
    return body.ljust(DAYS * DAY_LEN, b"\x00") + b"\x00"


def clear_payload() -> bytes:
    return bytes(SIZE)


def decode_weather(p: bytes) -> dict[str, Any]:
    """Decode a 0x3A payload (for --dry-run and `frame --decode`)."""
    days = []
    for i in range(DAYS):
        r = p[i * DAY_LEN : (i + 1) * DAY_LEN]
        if len(r) < DAY_LEN or (r[0] == 0 and r[1] == 0):
            continue
        s8 = lambda b: b - 256 if b > 127 else b  # noqa: E731
        c = r[4] & 0xF
        days.append({
            "day_month": f"{r[0]:02d}-{r[1]:02d}", "high": s8(r[2]), "low": s8(r[3]),
            "condition": CONDITIONS[c] if c < len(CONDITIONS) else f"no data ({c})",
            "uv": r[4] >> 4, "rain": r[5], "humidity": r[6], "feels": s8(r[7]),
        })
    return {"days": days}
