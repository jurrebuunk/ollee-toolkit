"""Firmware behaviour that needs special handling, with the versions it applies to.

The code checks these by id (``firmware.has_quirk("config_stale_readback")``),
so a future firmware that fixes one only needs ``until=`` here. Full write-ups
(what was seen, the workaround, what a better fix would be): docs/quirks.md.
"""

from __future__ import annotations

from .commands import FW_00_01_11
from .spec import Quirk

QUIRKS: list[Quirk] = [
    Quirk(
        "config_stale_readback", "Settings are saved about 0.5 s after the write", since=FW_00_01_11,
        tracker="https://github.com/jurrebuunk/ollee-toolkit/issues/1",
        commands=("set_settings", "settings"), kind="workaround",
        seen="A 0x33 write is acked at once, but the firmware stages the bytes (0x08010368) and saves them from "
             "a 500 ms timer (event 0x2a -> 0x0801519e). A 0x32 read right after the write returns the old "
             "bytes. Measured on the watch 2026-12-20: the new bytes read back after 0.7 s. (Until then the "
             "toolkit read immediately and wrongly concluded it needed a reconnect.)",
        workaround="write_verified re-reads 0x32 every 0.25 s for up to 3 s until it matches, so settings "
                   "writes are verified in the same connection.",
        better="Nothing more needed; kept as a quirk because the delay is firmware behaviour.",
        extra={"readback_wait_s": 3.0, "readback_poll_s": 0.25},
    ),
    Quirk(
        "nametag_late_ack", "Name tag press: its ack waits for the next frame", since=FW_00_01_11,
        tracker="https://github.com/jurrebuunk/ollee-toolkit/issues/2",
        commands=("remote_button",), kind="workaround",
        seen="After 0x38 [03 00 00] (hold ALARM: name tag overlay on the clock face) the watch keeps the "
             "0x58 ack queued until it receives its next frame; other requests are answered normally "
             "meanwhile (measured 2026-12-20: status reads 0.07-0.09 s during the overlay; the ack came "
             "with the next request). Other presses ack at once. The firmware replies inside the 0x38 "
             "handler (0x08010a54); the overlay's blocking scroll loop (0x0802438c, 7 x delay 0x08008c9e) "
             "most likely delays the BLE send until the next radio event. Earlier notes said the watch "
             "answers nothing while the overlay is up; that was a misreading.",
        workaround="A hold is always followed by its release (like a real button): if the hold's ack hasn't "
                   "come after 0.5 s the release is sent and the watch answers both (Session.write_with_kick). "
                   "Never leave a hold without its release: on the clock face an unreleased ALARM keeps LIGHT "
                   "hooked to the sound toggle ('sound Y/N').",
        better="Nothing more needed.",
        extra={"late_ack_actions": ("nametag",), "late_reply_ttl_s": 60.0, "kick_after_s": 0.5},
    ),
    Quirk(
        "play_now_ignores_settings", "Alarm 'play now' only plays the tone", since=FW_00_01_11,
        tracker="https://github.com/jurrebuunk/ollee-toolkit/issues/3",
        commands=("set_alarm",), kind="workaround",
        seen="A 0x25 write with byte 8 (playNow) set plays tone byte 6 and saves nothing (0x0800fa98).",
        workaround="`alarm --test` sends the settings first, then a separate play-now write.",
        better="None needed unless a firmware saves and plays in one write.",
    ),
    Quirk(
        "alarm_reads_rings_today", "Alarm read-back byte 0 is 'rings today', not on/off", since=FW_00_01_11,
        tracker="https://github.com/jurrebuunk/ollee-toolkit/issues/11",
        commands=("alarm", "set_alarm"), kind="decoding",
        seen="The 0x2B reply copies the stored alarm record but overwrites byte 0 with 'today's weekday is in "
             "the day mask' (0x08015608 -> 0x08015ae8). Found 2026-12-21 when a Monday-only alarm read 01 on a "
             "Monday and 00 on Friday/Sunday. The ring check (0x08015b70) also tests the weekday against the day "
             "mask; whether the on/off byte written by 0x25 is used at all is not known.",
        workaround="Read-back checks of 0x25 ignore byte 0; `get alarm` adds rings_today (same value). To be sure "
                   "an alarm can't ring, set its days to none.",
        better="Find where (if anywhere) the stored byte 0 is read, or test on the watch whether an alarm with "
               "on/off = 0 still rings on a day in its mask.",
    ),
    Quirk(
        "timer_slots_write_only", "Interval timer slots can't be read back", since=FW_00_01_11,
        tracker="https://github.com/jurrebuunk/ollee-toolkit/issues/4",
        commands=("set_timers", "timer"), kind="limitation",
        seen="0x2C returns only [h, m, s, state]; the 10 interval slots that 0x26 writes have no read.",
        workaround="The CLI remembers the slots it last wrote per watch (state dir, timer-slots.json) and "
                   "writes them again when --slots is not given; restore and backup leave the timer out.",
        better="None possible: all 29 commands are mapped and only 0x2C reads the timer (4 bytes). The official "
               "app does the same as the toolkit: it keeps TimerData in its own storage and merges it with the "
               "4-byte read (mergeOapTimerData). Slots changed on the watch itself can't be seen by either.",
    ),
    Quirk(
        "slow_advertising", "Watch advertises rarely, and not while the phone is connected", since=FW_00_01_11,
        tracker="https://github.com/jurrebuunk/ollee-toolkit/issues/5",
        kind="limitation",
        seen="In 'Bluetooth always on' mode the watch advertises every 4 s (interval 0x1900 x 0.625 ms, "
             "0x08025660(1)); none while the iPhone app is connected. A connect takes 16-23 s. When Bluetooth is "
             "activated on the watch (hold ALARM on the clock face, 0x080167cc; or the triple tap with "
             "bluetooth_tap on, event 0x24) it advertises every 0.5 s (interval 800, 0x08025660(2)).",
        workaround="Long connect timeout; everything in one connection (`batch`, `sync`, backup). The 'watch not "
                   "found' message tells you to hold ALARM on the clock face, which makes it advertise 8x faster.",
        better="Measure the connect time after holding ALARM; if it is reliably fast, document it as the normal "
               "way to connect.",
    ),
    Quirk(
        "step_record_per_connect", "Every connection closes a step record", since=FW_00_01_11,
        tracker="https://github.com/jurrebuunk/ollee-toolkit/issues/6",
        commands=("history", "history_record"), kind="decoding",
        seen="Each BLE connect ends the current step record, so the queue grows by one per connection.",
        workaround="Documented; another reason to use one connection per run.",
        better="None on the toolkit side.",
    ),
    Quirk(
        "step_times_local", "Step record times are watch-local, not UTC", since=FW_00_01_11,
        tracker="https://github.com/jurrebuunk/ollee-toolkit/issues/7",
        commands=("history_record",), kind="decoding",
        seen="Start/end in 0x28 records count seconds of the watch's local clock.",
        workaround="Shown without a timezone and labelled watch-local; `steps` also adds start_utc/end_utc "
                   "using the watch's current UTC offset (0x24).",
        better="Records from before a DST change would need the offset that applied then; the watch "
               "doesn't store it.",
    ),
    Quirk(
        "faces_byte2_hidden", "Faces table byte 2 means 'hidden'", since=FW_00_01_11,
        tracker="https://github.com/jurrebuunk/ollee-toolkit/issues/8",
        commands=("faces", "set_faces"), kind="decoding",
        seen="On this firmware byte 2 of a face record is HIDDEN (0 = shown); older community notes say "
             "'enabled'.",
        workaround="Decoded as hidden for this firmware.",
        better="Check this first on every new firmware.",
    ),
    Quirk(
        "databank_record_zeroed", "Databank write zeroes the rest of its flash record", since=FW_00_01_11,
        tracker="https://github.com/jurrebuunk/ollee-toolkit/issues/9",
        commands=("set_databank",), kind="decoding",
        seen="The databank lives in a 504-byte flash record; a write keeps the 220 databank bytes and zeroes "
             "the rest (0x0801175c). Nothing else uses that space now.",
        workaround="Always write all 220 bytes (read-modify-write).",
        better="Re-check on new firmware in case the rest of the record gets a use.",
    ),
]
