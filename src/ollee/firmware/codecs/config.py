"""0x32 -> 0x52 read, 0x33 write (read-modify-write only!): settings and backlight.

Firmware 00.01.11 (0x32 handler 0x08010204, 0x33 handler 0x08010368 + 0x0801519e):
15 bytes = BE u32 settings mask (config +0x44), BE u32 auto-sleep seconds (+0x50),
FF RR GG BB backlight colour (+0x4c), u8 backlight dim shift 0..8 (+0x26: each colour
channel is shifted right by it, so 0 = full, 8 = off), u8 +0x7c, u8 bedtime (+0xc0).

+0x7c is the clock format, read by the clock face (0x08016894): 1 = 12h, 2 = 24h; 0 (and 3+)
leave the format as it is and let the clock face's button switch it (RAM 0x20002582 enables
that toggle, 0x20004920 is the 12h flag every face reads via 0x080167b4).
+0xc0 is a bedtime hour, stored as hour + 1 (0 = off): on the hourly tick
(0x0801cf64) the watch switches to the clock face and turns the motion sensor
off until a button is pressed (0x0801cfb4).

Settings bits: every check of the mask goes through 0x0800dfa8(mask); all 36 call
sites were mapped to the code that uses them (docs/FINDINGS.md, "Settings mask").
``NAMED_BITS`` only holds bits whose effect the code shows clearly.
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
    0: "motion sensor on: step counting and gestures (0x0801c740 switches the sensor on/off)",
    1: "when clear, leaving the clock face starts a timer back to it (event 0x30, 0x0801ce34)",
    2: "temperature log: hourly temperature record into the history queue (0x08021ed0 -> 0x08022068); "
       "also passed to the motion-sensor setup",
    3: "gestures (app CONFIG_ACCEL_GESTURE): selects the motion sensor program with tilt/tap detection (0x08012b48)",
    4: "mute: short sounds 0-4 (button beeps) are skipped; alarm sounds still play (0x0800c760)",
    5: "goal sound: play sound 2 when the daily step goal is reached (event 0x2d -> 0x0801c004)",
    6: "auto-sleep; cleared by the firmware when an alarm rings (0x08016cfc)",
    7: "light timing, bit 0 of a 3-bit code (bits 7-9): 1 = 1 s, 2 = 2 s, 3 = 3 s, 4 = 5 s, 5 = 10 s (0x0801c9e4)",
    8: "light timing, bit 1 of the bits 7-9 code",
    9: "light timing, bit 2 of the bits 7-9 code",
    10: "Heart Rate face uses its 5/10/20/30 setting (0x0801c5f8)",
    11: "face-change animation: arms the display's scrolling animation on every face switch (0x08024360)",
    12: "event 0x12 returns to the clock face from any other face (0x0801cd4c)",
    13: "BLE always on: switches the advertising mode (0x08025d58)",
    14: "Counter face: when the counter is cleared, beep and log the count to the history queue (0x08011914)",
    15: "Stopwatch: log the stopwatch time to the history queue (0x0801dacc)",
    16: "lift to light: the motion gesture lights the backlight 1.5 s on the clock face (0x0801cd6c)",
    17: "beep (sound 4) when the watch wakes its Bluetooth for a sync (0x08016b94)",
    19: "step correction: each sensor step counts x0.5188, remainder carried (0x0801bc28, double at 0x0801be30)",
    20: "flash the light while an alarm, timer or Multi-Alarm slot rings (0x0801b584)",
    21: "Bluetooth triple tap (app CONFIG_BLE_TAP): tap flag in the sensor config registers 0x6F-0x75 (0x080125ec)",
    18: "no code reads it on 00.01.11 (one of the app flags LIGHT_CORRECT / EL_BT_SAFE_MODE / LIGHT_HOLD)",
    22: "double wrist gesture on the clock face: first flick arms a timer, second calls 0x08014c60(1) "
        "(likely the Favorite Glance)",
    25: "no code reads it on 00.01.11 (one of the app flags LIGHT_CORRECT / EL_BT_SAFE_MODE / LIGHT_HOLD)",
    23: "alarm face: runs the motion-sensor handler while ringing (0x08015b70)",
    24: "night mode: after sunset mute button beeps, and lift-to-light works only then (0x0801cba0)",
    26: "random backlight colour each time the light turns on (hardware RNG, 0x0800ef68)",
    27: "name-tag screensaver after 30 s idle (app CONFIG_SCREENSAVER): flag 0x2000495c, idle counter 0x080163b0",
    28: "no code reads it",
    29: "no code reads it",
    30: "no code reads it",
    31: "no code reads it",
}
# Named settings bits: name -> (bit, help, experimental). Names follow the official app's CONFIG_* flags
# and help texts (decompiled from the Android app's libapp.so, 2026-12-21); the bit positions come from
# the firmware (docs/FINDINGS.md). experimental = the name/bit match is inferred, not shown by either.
SETTINGS = {
    "motion_sensor": (0, "motion sensor: steps and gestures (app: CONFIG_ACCEL_ENABLE)", False),
    "auto_return": (1, "jump back to the clock face after 3 minutes without a button press "
                       "(app: 'Face timeout disable' = off)", False),
    "temperature_log": (2, "hourly temperature measurements into the history (app: CONFIG_ACCEL_TEMP)", False),
    "gestures": (3, "motion gestures: tilt to wake and tap (app: CONFIG_ACCEL_GESTURE)", False),
    "mute": (4, "mute watch beeps; alarm and timer still sound (app: CONFIG_AUDIO_DISABLE)", False),
    "goal_sound": (5, "chime when the daily step goal is reached (app: CONFIG_PEDOMETER_BEEP)", False),
    "heart_rate_tilt": (10, "tilt gesture starts/stops a heart-rate measurement (app: CONFIG_PULSE_TILT)", False),
    "face_animation": (11, "animations between watch faces (app: CONFIG_ANIMATE_ENABLE)", False),
    "hold_for_home": (12, "hold MODE to jump to the clock face (app: CONFIG_HOLD_FOR_HOME)", False),
    "counter_log": (14, "store Counter values as events when clearing (app: CONFIG_EVENT_COUNTER)", False),
    "stopwatch_log": (15, "store Stopwatch times as events (app: CONFIG_EVENT_STOPWATCH)", False),
    "lift_to_light": (16, "tilt to turn the backlight on, clock face only; costs battery (app: CONFIG_LIGHT_TILT)", False),
    "bluetooth_chime": (17, "unique chime when Bluetooth is activated (app: CONFIG_BLE_BEEP)", False),
    "step_accuracy": (19, "step count accuracy filter, each step counts x0.52 (app: CONFIG_PEDOMETER_FILT, H/L)", False),
    "flash_on_alarm": (20, "flash the light while an alarm or timer rings (app: CONFIG_ALARM_LIGHT)", False),
    "bluetooth_tap": (21, "triple tap on the clock face activates Bluetooth (app: CONFIG_BLE_TAP)", True),
    "favorite_glance": (22, "tilt twice on the clock face to jump to the favorite face (app: CONFIG_DOUBLE_GLANCE)", False),
    "flip_snooze": (23, "flip the wrist to snooze a ringing alarm (app: CONFIG_FLIP_SNOOZE)", False),
    "night_mode": (24, "from sunset to sunrise: mute beeps and chimes, tilt light only after sunset "
                       "(app: CONFIG_SUNSET_MUTE, 'Night mode DND')", False),
    "random_backlight": (26, "random backlight colour each time (app: CONFIG_DISCO_LIGHT, 'disco mode')", False),
    "screensaver": (27, "show the name tag on the clock face after 30 s without input; not with auto sleep "
                        "(app: CONFIG_SCREENSAVER)", False),
}
# pre-0.9 names, still accepted
SETTING_ALIASES = {"heart_rate_auto": "heart_rate_tilt", "timeout_to_clock": "hold_for_home",
                   "sync_beep": "bluetooth_chime", "step_correction": "step_accuracy",
                   "double_flick": "favorite_glance", "alarm_motion": "flip_snooze"}
# bits where "on" means the bit is CLEAR (the firmware tests for the bit being off)
INVERTED = {"auto_return"}
NAMED_BITS = {name: bit for name, (bit, _, _) in SETTINGS.items()}
BEDTIME_OFFSET = 14
CLOCK_FORMAT_OFFSET = 13
CLOCK_FORMATS = {0: "watch", 1: "12h", 2: "24h"}  # "watch" = switchable with the clock face's button
LIGHT_SECONDS = {0: None, 1: 1, 2: 2, 3: 3, 4: 5, 5: 10, 6: 3}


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
    out.update({name: bool(mask >> bit & 1) ^ (name in INVERTED) for name, bit in NAMED_BITS.items()})
    code = mask >> 7 & 7
    out["light_code"] = code
    out["light_seconds"] = LIGHT_SECONDS.get(code)
    if len(p) > CLOCK_FORMAT_OFFSET:
        out["clock_format"] = CLOCK_FORMATS.get(p[CLOCK_FORMAT_OFFSET], "watch")
    for i, key in ((DIM_OFFSET, "backlight_dim"), (13, "byte_7c"), (14, "byte_c0")):
        if len(p) > i:
            out[key] = p[i]
    if len(p) > BEDTIME_OFFSET:
        out["bedtime_hour"] = p[BEDTIME_OFFSET] - 1 if 1 <= p[BEDTIME_OFFSET] <= 24 else None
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
    bedtime_hour: int | str | None = None,
    clock_format: str | None = None,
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
    if clock_format is not None:
        codes = {v: k for k, v in CLOCK_FORMATS.items()}
        if clock_format not in codes:
            raise ValueError(f"clock format must be one of {list(codes)}")
        if len(out) <= CLOCK_FORMAT_OFFSET:
            raise ValueError("this firmware's config has no clock format byte")
        out[CLOCK_FORMAT_OFFSET] = codes[clock_format]
    if bedtime_hour is not None:
        if len(out) <= BEDTIME_OFFSET:
            raise ValueError("this firmware's config has no bedtime byte")
        if bedtime_hour == "off":
            out[BEDTIME_OFFSET] = 0
        elif isinstance(bedtime_hour, int) and 0 <= bedtime_hour <= 23:
            out[BEDTIME_OFFSET] = bedtime_hour + 1
        else:
            raise ValueError("bedtime must be an hour 0-23 or 'off'")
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


# The firmware saves a 0x33 write about 0.5 s later (quirk config_stale_readback);
# Session.write_verified polls the read-back until it shows up.


def expected_readback(payload: bytes) -> bytes:
    return payload
