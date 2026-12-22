"""0.4.0: features found in the firmware (Multi-Alarm, databank, weather, clock read,
face settings, config tail, live backlight, 0x20 guard)."""

import asyncio
import json

import pytest

from ollee import FakeLink, Watch, UnsafeTarget, ops
from ollee.firmware.codecs import alarm, clock, config, databank, face_settings, weather
from ollee.extras import open_meteo
from ollee_cli.main import main

REAL_ALARM = bytes.fromhex("0000010c00020005ffffffff" + "0c000000" * 5)  # user's watch
REAL_CONFIG = bytes.fromhex("024e742d00000005ff0069ff000002")
REAL_30 = bytes.fromhex("0000006414")


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    for v in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(v, str(tmp_path / v.lower()))
    monkeypatch.delenv("OLLEE_ADDRESS", raising=False)


def run(capsys, *argv):
    code = main([*argv, "--fake", "--json"])
    out = capsys.readouterr().out
    return code, (json.loads(out) if out.strip() else None)


# -- safety --------------------------------------------------------------------------------
def test_system_command_0x20_is_refused():
    async def go():
        async with Watch(FakeLink(), timeout=0.2) as w:
            with pytest.raises(UnsafeTarget):
                await w.request(0x20, b"\x01")
            with pytest.raises(UnsafeTarget):
                await w.write(0x20, b"\x03")
    asyncio.run(go())


# -- Multi-Alarm ---------------------------------------------------------------------------
def test_multialarm_decoded_from_real_alarm():
    slots = alarm.decode_alarm(REAL_ALARM)["multi_alarm"]
    assert len(slots) == 5 and slots[0] == {"slot": 1, "time": "12:00", "state": "off", "sound": 0}


def test_alarm_write_keeps_multialarm_slots():
    raw = REAL_ALARM[:12] + bytes([6, 30, 1, 3]) + REAL_ALARM[16:]
    p = alarm.apply_alarm(raw, time="07:00")
    assert p[13:17] == bytes([6, 30, 1, 3])  # was always reset to 0C 00 00 00 before 0.4


def test_apply_slot():
    p = alarm.apply_slot(REAL_ALARM, 3, time="7:05", state="on", sound=14)
    assert p[13 + 8 : 13 + 12] == bytes([7, 5, 1, 14]) and p[:13] == alarm.apply_alarm(REAL_ALARM)[:13]
    with pytest.raises(ValueError):
        alarm.apply_slot(REAL_ALARM, 1, sound=15)
    with pytest.raises(ValueError):
        alarm.apply_slot(REAL_ALARM[:12], 1, state="on")  # no slots in the read-back: refuse


# -- databank ------------------------------------------------------------------------------
def test_databank_roundtrip():
    raw = bytes(220)
    p = databank.apply_databank(raw, 9, text="Hello world", icon=2)
    assert len(p) == 220 and p[9 * 22] == 2 and p[9 * 22 + 1 : 9 * 22 + 12] == b"Hello world"
    d = databank.decode_databank(p)["entries"]
    assert d[9] == {"slot": 9, "icon": 2, "text": "Hello world", "empty": False} and d[0]["empty"]
    erased = databank.decode_databank(bytes([0xFF]) * 220)["entries"][0]
    assert erased["empty"] and erased["icon"] == 0
    with pytest.raises(ValueError):
        databank.check_text("x" * 21)
    with pytest.raises(ValueError):
        databank.check_text("café")


# -- weather -------------------------------------------------------------------------------
def test_weather_encoding():
    p = weather.encode_weather([{"date": "2026-12-18", "high": 5, "low": -3, "condition": "rain",
                                 "uv": 2, "rain": 80, "humidity": 91, "feels": 1}])
    assert len(p) == 41 and p[:8] == bytes([18, 12, 5, 0xFD, 0x23, 80, 91, 1]) and p[8:] == bytes(33)
    d = weather.decode_weather(p)["days"]
    assert d == [{"day_month": "18-12", "high": 5, "low": -3, "condition": "rain", "uv": 2,
                  "rain": 80, "humidity": 91, "feels": 1}]
    assert weather.clear_payload() == bytes(41)
    with pytest.raises(ValueError):
        weather.encode_weather([{"date": "2026-12-18", "high": 300, "low": 0}])


def test_open_meteo_mapping():
    data = {"daily": {
        "time": ["2026-12-18", "2026-12-19"], "temperature_2m_max": [4.6, 7.0], "temperature_2m_min": [-1.2, 2.0],
        "apparent_temperature_max": [1.0, 5.0], "weather_code": [61, 3], "uv_index_max": [0.9, None],
        "precipitation_probability_max": [70, None], "relative_humidity_2m_mean": [88, 80]}}
    days = open_meteo.days_from_open_meteo(data)
    assert days[0]["condition"] == "rain" and days[1]["condition"] == "cloudy"
    assert weather.encode_weather(days)[:8] == bytes([18, 12, 5, 0xFF, 0x13, 70, 88, 1])
    assert [open_meteo.wmo_to_condition(c) for c in (0, 2, 45, 73, 95, 81)] == \
        ["clear", "partly_cloudy", "fog", "snow", "storm", "rain"]


# -- clock read, face settings, config ------------------------------------------------------------
def test_clock_read():
    p = (1_765_000_000 + 3600).to_bytes(4, "little") + (3600).to_bytes(4, "little")
    d = clock.decode_clock(p)
    assert d["watch_time"].startswith("2025-12-06T") and d["watch_time"].endswith("+01:00")
    assert d["utc_offset_seconds"] == 3600


def test_face_settings():
    assert face_settings.decode_face_settings(REAL_30) == {"step_goal": 100, "heart_rate_setting": 20}
    assert face_settings.apply_face_settings(REAL_30, step_goal=9000) == bytes.fromhex("0000232814")
    assert face_settings.apply_face_settings(REAL_30, heart_rate=5) == bytes.fromhex("0000006405")
    with pytest.raises(ValueError):
        face_settings.apply_face_settings(REAL_30, heart_rate=7)


def test_config_tail_and_bits():
    d = config.decode_config(REAL_CONFIG)
    assert d["backlight_dim"] == 0 and d["clock_format"] == "watch" and d["bedtime_hour"] == 1 and d["ble_always_on"]
    p = config.apply_config(REAL_CONFIG, dim=3, bits={13: False, 1: True})
    assert p[12] == 3 and p[13:] == REAL_CONFIG[13:] and p[4:12] == REAL_CONFIG[4:12]
    assert int.from_bytes(p[:4], "big") == (0x024E742D & ~(1 << 13)) | 2
    assert config.parse_bit("13=off") == (13, False)
    assert config.encode_backlight_live((0, 0x69, 0xFF), 2) == bytes([2, 0, 0x69, 0xFF, 2])


# -- CLI against the fake watch ------------------------------------------------------------------
def test_cli_get_new_registers(capsys):
    code, out = run(capsys, "get", "clock", "face_settings", "databank", "alarm")
    assert code == 0 and out["clock"]["utc_offset_seconds"] == 3600
    assert out["databank"]["entries"][0]["text"] == "Hello" and len(out["alarm"]["multi_alarm"]) == 5


def test_cli_multialarm(capsys):
    code, out = run(capsys, "multi-alarm")
    assert code == 0 and out["multi_alarm"][0]["time"] == "12:00"
    code, out = run(capsys, "multi-alarm", "2", "on", "--time", "6:15", "--sound", "4")
    assert code == 0 and out["multi_alarm"]["verified"]
    assert out["multi_alarm"]["after"]["multi_alarm"][1] == {"slot": 2, "time": "06:15", "state": "on", "sound": 4}
    assert run(capsys, "multi-alarm", "2")[0] == 2


def test_cli_databank(capsys):
    code, out = run(capsys, "databank", "3", "Buy milk", "--icon", "1")
    assert code == 0 and out["databank"]["verified"]
    e = out["databank"]["after"]["entries"]
    assert e[3]["text"] == "Buy milk" and e[3]["icon"] == 1 and e[0]["text"] == "Hello"
    assert run(capsys, "databank", "3", "x" * 21)[0] == 2


def test_cli_weather_facesettings_backlight_settings(capsys):
    code, out = run(capsys, "weather", "--day", "2026-12-18,high=5,low=-1,cond=snow,uv=1,rain=40")
    assert code == 0 and out["weather"]["forecast"][0]["condition"] == "snow"
    assert run(capsys, "weather", "--clear")[0] == 0
    assert run(capsys, "weather")[0] == 2
    code, out = run(capsys, "face-settings", "--heart-rate", "10")
    assert code == 0 and out["face_settings"]["after"]["heart_rate_setting"] == 10
    code, out = run(capsys, "face-settings", "--step-goal", "8000")
    assert code == 0 and out["face_settings"]["after"]["step_goal"] == 8000
    code, out = run(capsys, "backlight", "ff0000", "--dim", "2")
    assert code == 0 and out["backlight"]["sent"] == "02 ff 00 00 02" and out["backlight"]["saved"] is False
    code, out = run(capsys, "settings", "--dim", "4", "--ble-always-on", "on")
    assert code == 0 and out["settings"]["after"]["backlight_dim"] == 4
    assert run(capsys, "settings", "--bit", "18=on")[0] == 2


def test_restore_includes_new_registers():
    async def go():
        link = FakeLink()
        async with Watch(link, timeout=0.5) as w:
            snap = await w.backup()
            snap["registers"]["face_settings"]["raw"] = "00 00 00 64 05"
            snap["registers"]["databank"]["raw"] = bytes(220).hex(" ")
            res = await ops.restore(w, snap)
            assert set(res["changed"]) == {"face_settings", "databank"}
            assert (await w.read("face_settings"))["heart_rate_setting"] == 5
    asyncio.run(go())


# -- 0.6: settings bits, bedtime, screen, Multi-Alarm "once" (firmware RE 2026-12-20) ----------------
def test_config_named_bits_and_bedtime():
    from ollee.firmware.codecs import config as cfg
    d = cfg.decode_config(REAL_CONFIG)  # user's watch: mask 0x024e742d, byte 14 = 2
    assert d["motion_sensor"] and not d["mute"] and not d["lift_to_light"] and not d["random_backlight"]
    assert d["bedtime_hour"] == 1 and d["light"] == "hold"
    p = cfg.apply_config(REAL_CONFIG, bits={cfg.NAMED_BITS["mute"]: True}, bedtime_hour=23)
    assert cfg.decode_config(p)["mute"] and p[14] == 24 and p[4:14] == REAL_CONFIG[4:14]
    assert cfg.apply_config(REAL_CONFIG, bedtime_hour="off")[14] == 0
    with pytest.raises(ValueError):
        cfg.apply_config(REAL_CONFIG, bedtime_hour=24)


def test_multialarm_once():
    p = alarm.apply_slot(REAL_ALARM, 1, state="once", time="7:00")
    assert p[13:17] == bytes([7, 0, 2, 0])
    assert alarm.decode_alarm(alarm.expected_readback(p))["multi_alarm"][0]["state"] == "once"


def test_screen_codec():
    from ollee.firmware.codecs import screen
    assert screen.encode_screen("hello") == bytes([0, 0, 2])
    assert screen.encode_screen("clock") == bytes([0, 0, 1])
    assert screen.encode_screen("number", 42) == bytes([0, 42, 0])
    assert screen.decode_screen(bytes([0, 42, 0])) == {"mode": "number", "number": 42}
    with pytest.raises(ValueError):
        screen.encode_screen("number", 100)


def test_cli_screen_and_named_settings(capsys):
    code, out = run(capsys, "screen", "hello")
    assert code == 0 and out["screen"]["sent"] == "00 00 02"
    code, out = run(capsys, "screen", "number", "7")
    assert code == 0 and out["screen"]["sent"] == "00 07 00"
    assert run(capsys, "screen", "number")[0] == 2
    code, out = run(capsys, "settings", "--mute", "on", "--lift-to-light", "on")
    assert code == 0 and out["settings"]["after"]["mute"] and out["settings"]["after"]["lift_to_light"]
    code, out = run(capsys, "multi-alarm", "3", "once", "--time", "6:00")
    assert code == 0 and out["multi_alarm"]["after"]["multi_alarm"][2]["state"] == "once"


def test_history_record_kinds():
    from ollee.firmware.codecs import activity
    rec = lambda t, a, b, v: b"".join(x.to_bytes(4, "big") for x in (t, a, b, v))  # noqa: E731
    assert activity.decode_activity_record(rec(0, 100, 200, 42))["value"] == 42
    t = activity.decode_activity_record(rec(1, 7200, 10800, 2031))
    assert t["kind"] == "temperature" and t["value"] == 20.31
    assert activity.decode_activity_record(rec(2, 100, 0, 72))["value"] == 72
    assert activity.decode_activity_record(rec(3, 100, 0, 9))["value"] == 9
    sw = activity.decode_activity_record(rec(6, 100, 100, 1500))
    assert sw["kind"] == "stopwatch" and sw["value"] == 1.5


async def test_save_splits_history_and_clears_only_when_all_saved(tmp_path):
    from ollee import FakeLink, Watch
    from ollee.firmware.samples.fw_00_01_11 import activity_record
    link = FakeLink()
    link.activity = [activity_record(1_765_000_000, 500), activity_record(1_765_003_600, 2031, flags=1),
                     activity_record(1_765_007_200, 72, flags=2)]
    link.replies[0x27] = (3).to_bytes(4, "big")
    async with Watch(link) as w:
        res = await w.history.save(tmp_path / "steps.csv", clear=True)
    assert res["cleared"] and res["other_records"] == 2
    assert "temperature" in (tmp_path / "history.csv").read_text() and "heart_rate" in (tmp_path / "history.csv").read_text()
    assert (tmp_path / "steps.csv").read_text().count("\n") == 2  # header + the one step record
    # CSV columns unchanged from earlier versions: raw value plus the unit column
    hist = (tmp_path / "history.csv").read_text().splitlines()
    assert hist[0] == "kind,start,end,start_epoch,end_epoch,value,temperature_c,bpm,count,type"
    assert ",2031,20.31,,," in hist[1] and hist[1].startswith("temperature,")
    steps_row = (tmp_path / "steps.csv").read_text().splitlines()[1]
    assert steps_row.endswith(",1765000000,1765003600,500,0")


def test_button_events():
    from ollee.firmware.codecs import button
    assert button.encode_press("light", "down") == button.encode_button("light")
    assert button.encode_press("alarm", "hold") == button.encode_button("nametag")
    assert button.encode_press("mode", "hold") == button.encode_button("clock")
    assert button.encode_press("mode", "up") == bytes([0, 2, 0])
    with pytest.raises(ValueError):
        button.encode_press("start")


def test_cli_press(capsys):
    code, out = run(capsys, "press", "mode")
    assert code == 0 and out["press"]["down"]["sent"] == "00 01 00" and out["press"]["up"]["sent"] == "00 02 00"
    code, out = run(capsys, "press", "light", "hold")  # hold is always followed by its release
    assert code == 0 and out["press"]["hold"]["sent"] == "00 00 03" and out["press"]["up"]["sent"] == "00 00 02"


async def test_nametag_hold_is_released_and_release_frees_the_ack():
    """Quirk nametag_late_ack: the watch keeps the ack queued until its next frame."""
    from ollee import FakeLink, Watch, protocol
    link = FakeLink()
    held = []
    orig = link.write

    async def write(data):
        frame = protocol.parse(data) if len(data) >= 8 and data[1] + 2 == len(data) else None
        if frame and frame.target == 0x38 and frame.payload == bytes([3, 0, 0]):
            link.writes.append(frame)
            held.append(frame)  # no ack yet
            return
        if held:  # next frame: the watch sends the held ack first
            held.clear()
            link._reply(0x58, b"")
        await orig(data)

    link.write = write
    async with Watch(link, timeout=1.0) as w:
        res = await w.button.press("nametag")  # hold ALARM, then the release frees the held ack
        assert res["hold"]["sent"] == "03 00 00" and res["up"]["sent"] == "02 00 00"
        assert link.writes[-1].payload == bytes([2, 0, 0])
        assert (await w.status())["firmware"]  # the kick's own reply did not confuse later reads


# -- 0.8: all understood bits named, tide interval, sync --all ----------------------------------
def test_all_understood_bits_are_named_and_auto_return_is_inverted():
    from ollee.firmware.codecs import config as cfg
    assert len(cfg.NAMED_BITS) == 23 and cfg.NAMED_BITS["favorite_glance"] == 22
    d = cfg.decode_config(REAL_CONFIG)  # mask 0x024e742d: bit 1 clear -> auto_return on
    assert d["auto_return"] is True and d["step_accuracy"] is True and d["counter_log"] is True


def test_cli_settings_auto_return_off_sets_bit_1(capsys):
    code, out = run(capsys, "settings", "--auto-return", "off", "--favorite-glance", "on")
    assert code == 0 and out["settings"]["after"]["auto_return"] is False and out["settings"]["after"]["favorite_glance"]
    mask = int(out["settings"]["after"]["mask"], 16)
    assert mask >> 1 & 1 and mask >> 22 & 1


def test_tide_interval_in_clock_payload():
    p = clock.encode_clock(1_765_000_000, 3600, 52.0, 6.3, tide_interval_min=-30)
    assert p[-2:] == (0xFFE2).to_bytes(2, "little")
    assert clock.encode_clock(1_765_000_000, 3600, 52.0, 6.3)[-2:] == b"\xff\xff"
    with pytest.raises(ValueError):
        clock.encode_clock(1_765_000_000, 3600, 52.0, 6.3, tide_interval_min=-1)


def test_cli_sync_all(capsys, monkeypatch, tmp_path):
    days = [{"date": "2026-12-21", "high": 4, "low": -1, "condition": "rain"}]
    monkeypatch.setattr("ollee.extras.open_meteo.fetch_open_meteo", lambda lat, lon: days)
    code, out = run(capsys, "sync", "--lat", "52.0", "--lon", "6.3", "--tide-interval", "15", "--all")
    assert code == 0 and out["clock"]["tide_interval_min"] == 15
    assert out["weather"]["forecast"][0]["condition"] == "rain" and out["history"]["cleared"] is False
    code, out = run(capsys, "sync", "--lat", "52.0", "--lon", "6.3")
    assert out["clock"]["tide_interval_min"] == 15  # remembered


def test_cli_sync_all_plain_text(capsys, monkeypatch):
    monkeypatch.setattr("ollee.extras.open_meteo.fetch_open_meteo", lambda lat, lon: [])
    assert main(["sync", "--lat", "52.0", "--lon", "6.3", "--all", "--fake"]) == 0
    assert "clock:" in capsys.readouterr().out


def test_cli_alarm_off_clears_days_and_on_restores_them(capsys):
    code, out = run(capsys, "alarm", "off")  # every fake run starts from the sample alarm
    prev = out["alarm"]["previous_days"]
    assert code == 0 and out["alarm"]["after"]["days"] == [] and prev
    code, out = run(capsys, "alarm", "on")
    assert code == 0 and out["alarm"]["after"]["days"] == prev  # remembered in config.json


def test_light_setting():
    from ollee.firmware.codecs import config as cfg
    p = cfg.apply_config(REAL_CONFIG, light="10")
    assert cfg.decode_config(p)["light"] == "10" and (int.from_bytes(p[:4], "big") >> 7 & 7) == 5
    assert cfg.decode_config(cfg.apply_config(REAL_CONFIG, light="toggle"))["light"] == "toggle"
    assert p[4:] == REAL_CONFIG[4:]
    with pytest.raises(ValueError):
        cfg.apply_config(REAL_CONFIG, light="4")
