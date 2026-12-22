"""Firmware 00.01.11 (hardware 01.05.00): payloads seen on a real watch.

WATCH: read replies from the maintainer's watch on 2026-12-18 (``hwtest`` backup),
with the personal name tag and databank text replaced. Used as round-trip
test vectors: every write codec must reproduce them.

FAKE: what ``FakeLink`` answers by default (mostly community captures, kept
stable because the CLI tests are written against them).
"""

from __future__ import annotations

# Hardware revisions that ship this firmware in the official app. tools/compare_firmware.py
# found all 29 command handlers identical across the three images (2026-12-20); only
# 01.05.00 has been tested on a real watch.
HARDWARE = ["01.04.00", "01.05.00", "02.02.00"]
HARDWARE_TESTED = ["01.05.00"]


def _version_payload(fw: str = "01.05.0000.01.11", mv: int = 2843) -> bytes:
    # same layout as the real reply: "DEADBEEF" + hw.fw string + "DEADBEEF" + 00 00 + BE battery mV
    return b"DEADBEEF" + fw.encode() + b"DEADBEEF" + b"\x00\x00" + mv.to_bytes(2, "big")


def _faces_payload() -> bytes:
    # record [ID, 01, HIDDEN, 01, STARRED, SLOT]; same face order as the community capture,
    # encoded with the fw 00.01.11 meaning (HIDDEN=1 hides the face), steps starred.
    order = [0x05, 0x07, 0x09, 0x11, 0x06, 0x0D, 0x08, 0x0E, 0x0A, 0x0B, 0x0C, 0x0F, 0x10, 0x12]
    hidden = {0x05, 0x07, 0x09, 0x11, 0x06}
    recs = b"".join(
        bytes([fid, 1, 1 if fid in hidden else 0, 1, 1 if fid == 0x0A else 0, slot])
        for slot, fid in enumerate(order, 1)
    )
    return bytes.fromhex("040000000000") + recs


def activity_record(start: int, steps: int, flags: int = 0) -> bytes:
    return b"".join(v.to_bytes(4, "big") for v in (flags, start, start + 3600, steps))


h = bytes.fromhex

# Factory settings: the 0x1F8-byte template at 0x08039a08 that 0x0800dc78 copies over the
# settings (command 0x20 01). Values as the reads decode them.
FACTORY_DEFAULTS = {
    "world_time_offset_seconds": 21600,   # +6:00 - why a watch that was never set reads +6:00
    "utc_offset_seconds": 3600,     # home offset +1:00 until the first sync
    "mask": "0x0206542d",           # bits 0, 2, 3, 5, 10, 12, 14, 17, 18, 25
    "step_goal": 5000,
    "backlight_color": "00ff00",
    "backlight_dim": 3,
    "autosleep_seconds": 5,
    "heart_rate_setting": 20,
    "clock_format": "watch",
    "bedtime_hour": 1,              # stored as 2 (hour + 1)
}

WATCH: dict[str, bytes] = {
    "version": h("4445414442454546" "30312e30352e30303030" "2e30312e3131" "4445414442454546" "00000afc"),
    "clock": h("1446256b100e0000"),
    "alarm": h("0000010c00020005ffffffff" + "0c000000" * 5),
    "timer": h("00050000"),
    "nametag": b"OLLEE ",
    "history": h("00000011"),
    "face_settings": h("0000232814"),  # step goal 9000
    "settings": h("024e742d00000005ff0069ff000002"),
    "weekdays": h("000054604d4f545557455448465253415355"),
    "faces": h(
        "040000000000"
        "050100010005" "060100010006" "070100010007" "080100010011" "090100010008" "0a0100010101"
        "0b0100010003" "0c010001000a" "0d010001000b" "0e010001000c" "0f010001000d" "10010001000e"
        "110100010010" "12010001000f" "130100010009" "140100010002" "150100010004"
    ),
    "databank": (bytes([0]) + b"Hello world".ljust(20, b"\x00") + b"\x00") + bytes(22 * 9),
    "connection_interval": h("002d"),
}

ACTIVITY = [activity_record(1_765_000_000, 1234), activity_record(1_765_003_600, 567)]

# target -> reply payload
FAKE: dict[int, bytes] = {
    0x2A: _version_payload(),
    0x2B: h("00010017007E0A05C0FF0FFF") + bytes([12, 0, 0, 0]) * 5,
    0x24: (1_765_000_000 + 3600).to_bytes(4, "little") + (3600).to_bytes(4, "little"),
    0x2C: h("00012800"),
    0x2E: b"  54 F",
    0x30: h("0000138800"),
    0x32: h("0004718200000078FFFF00000101"),
    0x35: h("00007E90") + b"MOTUWETHFRSASU",
    0x37: _faces_payload(),
    0x39: h("002D"),
    0x3C: (bytes([0]) + b"Hello".ljust(20, b"\x00") + b"\x00") + bytes(22 * 9),
    0x27: len(ACTIVITY).to_bytes(4, "big"),
}
