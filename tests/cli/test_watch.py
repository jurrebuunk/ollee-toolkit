"""Library + decoders against the fake watch (captured replies)."""

import json

import pytest

from ollee import FakeLink, OlleeWatch, WatchTimeout
from ollee_cli.main import main
from ollee.firmware.codecs import alarm as alarm_codec, config as config_codec, faces as faces_codec, timer as timer_codec, version as version_codec, weekdays as weekdays_codec

from ollee.firmware import resolve


async def test_status_firmware_and_battery():
    async with OlleeWatch(FakeLink()) as w:
        s = await w.status()
    assert s["firmware"] == "01.05.0000.01.11"
    assert s["battery_mv"] == 2843 and s["battery_v"] == 2.843


async def test_alarm_decode_from_capture():
    async with OlleeWatch(FakeLink()) as w:
        a = await w.read("alarm")
    assert a["time"] == "23:00" and a["hourly_chime"] and not a["enabled"]
    assert a["snooze_minutes"] == 5
    assert a["chime_hours"] == list(range(6, 20))


async def test_config_weekdays_faces():
    async with OlleeWatch(FakeLink()) as w:
        c = await w.read("config")
        wd = await w.read("weekdays")
        f = await w.read("faces")
    assert c["autosleep"] is False and c["autosleep_seconds"] == 120
    assert wd["world_time_offset"] == "+9:00"
    assert wd["weekday_labels"][0] == "MO"
    disabled = {x["name"] for x in f["faces"] if not x["enabled"]}
    assert disabled == {"alarm", "stopwatch", "timer", "sun_moon", "world_time"}


def test_config_autosleep_bit():
    on = bytes.fromhex("000471C2000000 78FFFF00000101".replace(" ", ""))
    assert config_codec.decode_config(on)["autosleep"] is True


def test_negative_world_offset():
    d = weekdays_codec.decode_weekdays(bytes.fromhex("FFFFABA0") + b"MOTUWETHFRSASU")
    assert d["world_time_offset"] == "-6:00"


async def test_backup_has_every_register():
    async with OlleeWatch(FakeLink()) as w:
        b = await w.backup()
    assert b["format"] == "ollee-backup/1" and b["firmware"] == "01.05.0000.01.11"
    assert set(b["registers"]) == set(resolve().reads)
    assert "activity_record" not in b["registers"]  # cursor read, never part of backup
    assert all("raw" in r for r in b["registers"].values())


async def test_timeout_on_silent_target():
    async with OlleeWatch(FakeLink(), timeout=0.05, retries=0) as w:
        with pytest.raises(WatchTimeout):
            await w.request(0x7F)


async def test_decoders_never_crash_on_short_payloads():
    for reg in resolve().reads.values():
        out = reg.decoded(b"\x01")
        assert "raw" in out


def test_cli_status_json(capsys):
    assert main(["status", "--fake", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["battery_mv"] == 2843


def test_cli_get_list(capsys):
    assert main(["get", "--list", "--json"]) == 0
    names = {r["name"] for r in json.loads(capsys.readouterr().out)}
    assert {"version", "alarm", "faces"} <= names


def test_cli_raw_write_needs_confirmation(capsys):
    assert main(["raw", "send", "0x2f", "48454c4c4f", "--fake"]) == 2
    assert main(["raw", "send", "0x2f", "48454c4c4f", "--dry-run", "--json"]) == 0


def test_cli_frame_decode(capsys):
    assert main(["frame", "--decode", "000CAA55CB6D024E202035342046", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["register"] == "nametag" and out["decoded"]["text"] == "  54 F"


def test_cli_no_address(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("OLLEE_ADDRESS", raising=False)
    assert main(["status"]) == 2


# -- payloads captured from the user's watch (fw 01.05.0000.01.11), 2026-12-18 ----
REAL_VERSION = bytes.fromhex(
    "4445414442454546" "30312e30352e303030302e30312e3131" "4445414442454546" "0000" "0b0b"
)
REAL_ALARM = bytes.fromhex("000001 0c00 02 00 05 ffffff ff".replace(" ", "") + "0c000000" * 5)
REAL_FACES = bytes.fromhex(
    "0400000000000501000100050601000100060701000100070801000100110901000100080a01000101010b01000100030c010001000a0d010001000b0e010001000c0f010001000d10010001000e11010001001012010001000f130100010009140100010002150100010004"
)


def test_real_version_split_and_battery():
    v = version_codec.decode_version(REAL_VERSION)
    assert v["firmware"] == "01.05.0000.01.11"
    assert v["hw_version"] == "01.05.00" and v["fw_version"] == "00.01.11"
    assert v["battery_mv"] == 2827 and v["battery_percent"] == 71


def test_real_alarm_monday_and_trailer():
    a = alarm_codec.decode_alarm(REAL_ALARM)
    assert a["time"] == "12:00" and not a["enabled"] and a["snooze"]
    assert a["days"] == ["Mon"] and a["snooze_minutes"] == 5
    assert a["chime_hours"] == list(range(24))


def test_real_faces_all_enabled_steps_favorite():
    f = faces_codec.decode_faces(REAL_FACES)["faces"]
    assert len(f) == 17 and all(x["enabled"] for x in f)
    assert [x["name"] for x in f if x["favorite"]] == ["steps"]
    assert [x["slot"] for x in f] == sorted(x["slot"] for x in f)
    assert {"multi_alarm", "weather", "databank"} <= {x["name"] for x in f}


def test_timer_quick_and_slots():
    assert timer_codec.decode_timer(bytes.fromhex("00050000"))["quick_timer_seconds"] == 300
    t = timer_codec.decode_timer(bytes.fromhex("00012801") + (90).to_bytes(4, "little") + bytes(36))
    assert t["quick_timer"] == "0:01:40" and t["interval_slots_seconds"][:2] == [90, 0]


async def test_activity_reads_without_deleting():
    link = FakeLink()
    async with OlleeWatch(link) as w:
        a = await w.activity()
    assert a["pending_records"] == 2 and not a["committed"]
    assert [r["steps"] for r in a["records"]] == [1234, 567]
    assert all(f.target != 0x2D for f in link.writes)
    async with OlleeWatch(link) as w:  # still there on the next connection
        assert (await w.activity())["pending_records"] == 2


async def test_library_refuses_bootloader_and_guards_commit():
    from ollee import UnsafeTarget
    async with OlleeWatch(FakeLink()) as w:
        with pytest.raises(UnsafeTarget):
            await w.request(0x21)
        with pytest.raises(UnsafeTarget):
            await w.request(0x2D)


def test_cli_raw_guards(capsys):
    assert main(["raw", "read", "0x21", "--fake"]) == 2
    assert main(["raw", "send", "0x21", "--dry-run"]) == 2
    assert main(["raw", "send", "0x21", "--fake", "--yes-i-know"]) == 2
    assert main(["raw", "read", "0x2d", "--fake"]) == 2
    assert main(["raw", "send", "0x2d", "--fake"]) == 2


def test_cli_get_temperature_alias(capsys):
    assert main(["get", "temperature", "--fake", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["text"] == "  54 F"


def test_cli_steps_json(capsys):
    assert main(["steps", "--fake", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["pending_records"] == 2 and out["committed"] is False


async def test_history_records_get_utc_times():
    from ollee import FakeLink, Watch
    async with Watch(FakeLink()) as w:
        data = await w.steps.read()
    assert data["utc_offset_seconds"] == 3600
    r = data["records"][0]
    assert r["start_utc"].endswith("+00:00") and r["start_utc"].startswith("2025-12-06T04:46:40")
