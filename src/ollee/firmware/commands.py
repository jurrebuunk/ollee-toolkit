"""Every firmware command, with the firmware versions it is valid for.

Firmware 00.01.11 handles exactly the targets 0x20..0x3C (dispatcher 0x0800f3a0,
29 handlers; addresses in ``evidence`` and docs/firmware.md). The watch answers
at target + 0x20.

Adding a firmware version: run tools/compare_firmware.py on the old and new
image. For each changed command, set ``until="<new version>"`` on its entry
here and add a new entry with ``since="<new version>"`` (and new codec
functions next to the old ones). Unchanged commands need nothing.
"""

from __future__ import annotations

from .codecs import (activity, alarm, clock, config, databank, face_settings, faces, nametag, radio, screen,
                     timer, version, weather, weekdays)
from .spec import Command

FW_00_01_11 = "00.01.11"

COMMANDS: list[Command] = [
    # -- system -----------------------------------------------------------------------------
    Command(0x20, "system_command", "system", since=FW_00_01_11, app="oap_reset_req", safety="dangerous", confidence="derived",
            help="01 = factory-reset settings + reboot, 02 = hang forever, 03 = erase a flash store",
            evidence="handler 0x0800f628; 01 -> 0x0800dc78 copies the defaults over all settings"),
    Command(0x21, "enter_bootloader", "system", since=FW_00_01_11, app="oap_start_bootloader_req", safety="dangerous", confidence="verified",
            help="reboot into the firmware-update loader", evidence="handler 0x0800f6cc; openOllee"),
    # -- reads ------------------------------------------------------------------------------
    Command(0x2A, "version", "read", since=FW_00_01_11, app="oap_get_version_req", decode=version.decode_version, backup=True,
            confidence="watch", help="firmware version and battery voltage", evidence="handler 0x0800f718"),
    Command(0x24, "clock", "read", since=FW_00_01_11, decode=clock.decode_clock, backup=True, confidence="watch",
            help="watch time, UTC offset, drift vs this PC", evidence="handler 0x0800fa38"),
    Command(0x2B, "alarm", "read", since=FW_00_01_11, app="oap_get_alarm_req", decode=alarm.decode_alarm, backup=True, confidence="watch",
            help="alarm, hourly chime and the 5 Multi-Alarm slots", evidence="handler 0x0800fbbc"),
    Command(0x2C, "timer", "read", since=FW_00_01_11, app="oap_get_timer_req", decode=timer.decode_timer, backup=True, confidence="watch",
            help="quick timer (+ interval slots if the firmware sends them)"),
    Command(0x2E, "nametag", "read", since=FW_00_01_11, app="oap_get_nametag_req", decode=nametag.decode_nametag, backup=True,
            confidence="watch", help="name tag (hold ALARM on the clock face)"),
    Command(0x27, "history", "read", since=FW_00_01_11, app="oap_get_activity_num_req", decode=activity.decode_activity_count, backup=True,
            confidence="watch", help="number of history records waiting on the watch"),
    Command(0x30, "face_settings", "read", since=FW_00_01_11, app="oap_get_pedometer_req", decode=face_settings.decode_face_settings,
            backup=True, confidence="watch",
            help="daily step goal (+0x48) and Heart Rate face setting 5/10/20/30 (+0x27)",
            evidence="handler 0x08010070"),
    Command(0x32, "settings", "read", since=FW_00_01_11, app="oap_get_config_register_req", decode=config.decode_config, backup=True,
            confidence="watch", help="settings bitmask, auto-sleep, backlight", evidence="handler 0x08010204"),
    Command(0x35, "weekdays", "read", since=FW_00_01_11, app="oap_get_worldtime_req", decode=weekdays.decode_weekdays, backup=True,
            confidence="verified", help="world time offset and weekday labels"),
    Command(0x37, "faces", "read", since=FW_00_01_11, app="oap_get_face_req", decode=faces.decode_faces, backup=True, confidence="watch",
            help="faces: shown or hidden, favorite and order"),
    Command(0x3C, "databank", "read", since=FW_00_01_11, app="oap_get_databank_req", decode=databank.decode_databank, backup=True,
            confidence="watch", help="Databank face: 10 x 20 chars", evidence="handler 0x08010db4"),
    Command(0x39, "connection_interval", "read", since=FW_00_01_11, app="oap_get_conn_interval_req", decode=radio.decode_connection_interval,
            backup=True, confidence="derived", help="current BLE connection interval in ms (BE u16)",
            evidence="0x08025db8 <- 0x08024eb4 (units x 1.25); requested by 0x08024e14"),
    # each read advances a cursor, so `get` / backup must not touch it (backup=False)
    Command(0x28, "history_record", "read", since=FW_00_01_11, app="oap_get_activity_record_req", decode=activity.decode_activity_record,
            confidence="watch", help="next pending step record"),
    # -- writes (read-back through ``readback``) ---------------------------------------------------
    Command(0x25, "set_alarm", "write", since=FW_00_01_11, app="oap_set_alarm_req", readback="alarm", expected=alarm.expected_readback,
            readback_ignore=(0,), restore=True, confidence="watch", help="alarm + hourly chime + 5 Multi-Alarm slots (33 bytes)",
            evidence="handler 0x0800fa98"),
    Command(0x26, "set_timers", "write", since=FW_00_01_11, app="oap_set_timer_req", readback="timer", expected=timer.expected_readback,
            readback_ignore=(3,), confidence="watch", help="quick timer + 10 interval slots (+ start)"),
    Command(0x2F, "set_nametag", "write", since=FW_00_01_11, app="oap_set_nametag_req", readback="nametag",
            expected=nametag.expected_readback, restore=True, confidence="watch", help="name tag, <= 6 chars"),
    Command(0x31, "set_face_settings", "write", since=FW_00_01_11, app="oap_set_pedometer_req", readback="face_settings",
            expected=face_settings.expected_readback, restore=True, confidence="watch",
            help="write of face_settings (5 bytes)", evidence="handler 0x08010114"),
    Command(0x33, "set_settings", "write", since=FW_00_01_11, app="oap_set_config_register_req", readback="settings", expected=config.expected_readback,
            restore=True, confidence="watch", help="settings (read-modify-write only)",
            evidence="handler 0x08010368, committed later by 0x0801519e"),
    Command(0x34, "set_weekdays", "write", since=FW_00_01_11, app="oap_set_world_time_req", readback="weekdays",
            expected=weekdays.expected_readback, restore=True, confidence="verified",
            help="world time offset + weekday labels (also the badge)"),
    Command(0x36, "set_faces", "write", since=FW_00_01_11, app="oap_set_face_req", readback="faces", expected=faces.expected_readback,
            restore=True, confidence="watch", help="faces table"),
    Command(0x3B, "set_databank", "write", since=FW_00_01_11, app="oap_set_databank_req", readback="databank",
            expected=databank.expected_readback, restore=True, confidence="watch",
            help="Databank, all 10 entries (220 bytes)", evidence="handler 0x08010cdc"),
    # -- actions (acked, nothing to read back) --------------------------------------------------
    Command(0x22, "set_backlight_live", "action", since=FW_00_01_11, confidence="watch",
            help="[mode, R, G, B, dim]: light now; mode 0/1 also saves", evidence="handler 0x0800f7cc"),
    Command(0x23, "set_clock", "action", since=FW_00_01_11, app="oap_set_timeref_req", confidence="verified",
            help="clock + UTC offset + location", evidence="handler 0x0800f8c0"),
    Command(0x38, "remote_button", "action", since=FW_00_01_11, app="oap_set_io_req", confidence="watch",
            help="button events [ALARM, MODE, LIGHT]: 0 none, 1 down, 2 up, 3 held",
            evidence="handler 0x08010a54 -> event 0x2b -> 0x0801520c"),
    Command(0x3A, "set_weather", "action", since=FW_00_01_11, app="oap_set_weather_req", decode=weather.decode_weather, confidence="watch",
            help="5-day forecast for the Weather face", evidence="handler 0x08010b20"),
    Command(0x29, "set_pair_code", "action", since=FW_00_01_11, app="oap_set_pair_code_req", decode=screen.decode_screen,
            confidence="watch",
            help="pairing screen [a, b, mode]: show pair code a<<8|b ('PC'), 2 = 'hello' greeting, 1 = back to clock",
            evidence="handler 0x08010560 -> 0x0801b828 / 0x0801b838 / 0x0801b7e4"),
    # -- delete -----------------------------------------------------------------------------
    Command(0x2D, "clear_history", "delete", since=FW_00_01_11, app="oap_erase_activity_req", safety="destructive", confidence="verified",
            help="deletes the step records already read", evidence="openOllee"),
]

# What a command does to the watch is shown in the CLI as a reason when it is refused.
SAFETY_REASON = {
    "system_command": "SYSTEM_COMMAND: factory-resets settings, hangs or erases flash",
    "enter_bootloader": "ENTER_BOOTLOADER: reboots the watch into its firmware-update loader",
    "clear_history": "CLEAR_HISTORY: deletes the history (steps, temperature, ...) stored on the watch",
}

