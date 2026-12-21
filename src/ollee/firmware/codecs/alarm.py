"""0x2B -> 0x4B read, 0x25 write: daily alarm, hourly chime and the 5 Multi-Alarm slots.

The 20 bytes after the alarm block (once thought to be a fixed "0x0C trailer")
are the Multi-Alarm face's 5 slots, 4 bytes each: [hour, minute, state, sound]
(firmware 00.01.11: handler 0x0800fa98 -> config +0xac, validated by 0x08017120:
hour <= 23, minute <= 59, state <= 2, sound <= 14). 0C 00 00 00 = 12:00, off.
A slot with state != 0 also lights the alarm indicator (0x080170e4).
"""

from __future__ import annotations

from ._bytes import Decoded, too_short

WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def decode_alarm(p: bytes) -> Decoded:
    # read-back = the write record minus the transient playNow byte:
    # [enable, hourlyChime, snoozeEnable, hour, minute, dayMask, chime, snoozeMin,
    #  hourMaskLo, hourMaskMid, hourMaskHi, FF] (+ on fw 00.01.11: 5 x LE u32 0x0C trailer)
    # dayMask: bit 1 = Monday ... bit 7 = Sunday, bit 0 unused (openOllee, hw-verified)
    if w := too_short(p, 11):
        return w
    hour_mask = p[8] | (p[9] << 8) | (p[10] << 16)
    # quirk alarm_reads_rings_today: byte 0 of the READ is "today is in the day mask", computed by the
    # watch (0x08015608 -> 0x08015ae8), not the on/off byte that 0x25 wrote. "enabled" keeps the old key.
    return {
        "enabled": bool(p[0]),
        "rings_today": bool(p[0]),
        "hourly_chime": bool(p[1]),
        "snooze": bool(p[2]),
        "time": f"{p[3]:02d}:{p[4]:02d}",
        "days": [WEEKDAY_NAMES[i - 1] for i in range(1, 8) if p[5] >> i & 1],
        "day_mask": f"0x{p[5]:02x}",
        "chime_tone": p[6],
        "snooze_minutes": p[7],
        "chime_hours": [h for h in range(24) if hour_mask >> h & 1],
        **({"multi_alarm": decode_slots(p[12:32])} if len(p) >= 32 else {}),
    }


# Multi-Alarm slot state, as the face shows it after HH:MM: "of", "on", "oS".
# The minute check (0x080177b4) rings a slot whose state is not 0 and whose hour and
# minute match - there is no day mask, so "on" rings every day. State 2 ("oS", one
# shot) is set back to 0 and saved (0x0800e838) right after it rings: it rings once.
SLOT_STATES = ["off", "on", "once"]
SLOT_STATE_ALIASES = {"os": "once", "oneshot": "once", "one-shot": "once"}
SLOT_SOUNDS = 15  # 0 = default alarm sound, 1..14 = sound patterns 5..18 (0x08017904)
EMPTY_SLOT = bytes([12, 0, 0, 0])


def decode_slots(b: bytes) -> list[Decoded]:
    out = []
    for i in range(5):
        h, m, st, snd = b[4 * i : 4 * i + 4]
        out.append({
            "slot": i + 1,
            "time": f"{h:02d}:{m:02d}",
            "state": SLOT_STATES[st] if st < len(SLOT_STATES) else f"0x{st:02x}",
            "sound": snd,
        })
    return out


def encode_slots(slots: list[Decoded] | None) -> bytes:
    if not slots:
        return EMPTY_SLOT * 5
    if len(slots) != 5:
        raise ValueError("Multi-Alarm has exactly 5 slots")
    out = b""
    for s in slots:
        hh, mm = parse_time(s["time"])
        st = SLOT_STATE_ALIASES.get(s["state"], s["state"])
        if st not in SLOT_STATES:
            raise ValueError(f"slot state must be one of {SLOT_STATES}, got {st!r}")
        snd = int(s["sound"])
        if not 0 <= snd < SLOT_SOUNDS:
            raise ValueError(f"slot sound must be 0-{SLOT_SOUNDS - 1}")
        out += bytes([hh, mm, SLOT_STATES.index(st), snd])
    return out


TRAILER = EMPTY_SLOT * 5  # 5 empty Multi-Alarm slots (what openOllee always sends)
DAY_ALIASES = {
    "daily": WEEKDAY_NAMES,
    "weekdays": WEEKDAY_NAMES[:5],
    "weekends": WEEKDAY_NAMES[5:],
    "none": [],
}


def parse_days(s: str) -> list[str]:
    s = s.strip().lower()
    if s in DAY_ALIASES:
        return list(DAY_ALIASES[s])
    out = []
    for part in s.split(","):
        p = part.strip()[:3].capitalize()
        if p not in WEEKDAY_NAMES:
            raise ValueError(f"unknown day {part!r} (use mon..sun, daily, weekdays, weekends, none)")
        out.append(p)
    return [d for d in WEEKDAY_NAMES if d in out]


def parse_hours(s: str) -> list[int]:
    """'6-19', '0-23', '8,12,18', 'none'."""
    if s.strip().lower() == "none":
        return []
    hours: set[int] = set()
    for part in s.split(","):
        a, _, b = part.strip().partition("-")
        lo, hi = int(a), int(b) if b else int(a)
        if not (0 <= lo <= hi <= 23):
            raise ValueError(f"bad hour range {part!r}")
        hours.update(range(lo, hi + 1))
    return sorted(hours)


def parse_time(s: str) -> tuple[int, int]:
    h, _, m = s.partition(":")
    hh, mm = int(h), int(m or 0)
    if not (0 <= hh < 24 and 0 <= mm < 60):
        raise ValueError(f"bad time {s!r}")
    return hh, mm


def encode_alarm(a: Decoded, play_now: bool = False) -> bytes:
    """33-byte write from a decoded alarm dict (as returned by decode_alarm)."""
    hh, mm = parse_time(a["time"])
    day_mask = sum(1 << (WEEKDAY_NAMES.index(d) + 1) for d in a["days"])
    hour_mask = sum(1 << h for h in a["chime_hours"])
    snooze = int(a["snooze_minutes"])
    if not 1 <= snooze <= 60:
        raise ValueError("snooze minutes must be 1-60")
    if not 0 <= int(a["chime_tone"]) <= 0xFF:
        raise ValueError("chime tone must be 0-255")
    block = bytes([
        int(bool(a["enabled"])), int(bool(a["hourly_chime"])), int(bool(a["snooze"])),
        hh, mm, day_mask, int(a["chime_tone"]), snooze, int(play_now),
        hour_mask & 0xFF, hour_mask >> 8 & 0xFF, hour_mask >> 16 & 0xFF, 0xFF,
    ])
    return block + encode_slots(a.get("multi_alarm"))


def apply_alarm(raw: bytes, **changes) -> bytes:
    """Read-modify-write: decode the 0x2B read, apply changes, encode a 0x25 write."""
    cur = decode_alarm(raw)
    if "warnings" in cur:
        raise ValueError(f"unexpected alarm read-back {raw.hex(' ')}, refusing to write")
    unknown = set(changes) - set(cur)
    if unknown:
        raise ValueError(f"unknown alarm field(s): {', '.join(sorted(unknown))}")
    cur.update({k: v for k, v in changes.items() if v is not None})
    return encode_alarm(cur)


def apply_slot(raw: bytes, slot: int, *, time: str | None = None, state: str | None = None,
               sound: int | None = None) -> bytes:
    """Change one Multi-Alarm slot (1-5), keep the alarm and the other slots."""
    cur = decode_alarm(raw)
    if "warnings" in cur or "multi_alarm" not in cur:
        raise ValueError(f"alarm read-back has no Multi-Alarm slots ({raw.hex(' ')}), refusing to write")
    if not 1 <= slot <= 5:
        raise ValueError("slot must be 1-5")
    s = cur["multi_alarm"][slot - 1]
    if time is not None:
        s["time"] = "%02d:%02d" % parse_time(time)
    if state is not None:
        s["state"] = SLOT_STATE_ALIASES.get(state, state)
    if sound is not None:
        s["sound"] = sound
    return encode_alarm(cur)


def expected_readback(payload: bytes) -> bytes:
    return payload[:8] + payload[9:]  # read-back has no playNow byte
