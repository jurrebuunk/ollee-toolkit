"""0.4.0 features on the real watch. Every write is put back and checked; the session
fixture also restores the full pre-test backup at the end.

Weather has no read command, so it is only tested when asked:
  OLLEE_HW_WEATHER=1  -> send a 1-day test forecast, then clear it again (face shows "no dat")
"""

from __future__ import annotations

import os

import pytest

from ollee.firmware.codecs import alarm, config, databank, face_settings, weather
from ollee.firmware import resolve


def T(name: str) -> int:
    return resolve().command(name).target

pytestmark = [pytest.mark.hardware, pytest.mark.asyncio(loop_scope="session")]


async def test_new_reads(watch):
    c = await watch.read("clock")
    print(f"\nclock: {c}")
    assert "watch_time" in c and abs(c["drift_seconds"]) < 24 * 3600
    a = await watch.read("alarm")
    print(f"multi_alarm: {a.get('multi_alarm')}")
    assert len(a["multi_alarm"]) == 5
    f = await watch.read("face_settings")
    print(f"face_settings: {f}")
    assert "heart_rate_setting" in f
    d = await watch.read("databank")
    print(f"databank: {[e['text'] for e in d['entries']]}")
    assert len(d["entries"]) == 10
    cfg = await watch.read("settings")
    print(f"config: {cfg}")
    assert "backlight_dim" in cfg


async def test_multialarm_slot(watch):
    orig = await watch.read_payload("alarm")
    new = alarm.apply_slot(orig, 5, time="23:58", state="on", sound=2)
    ch = await watch.write_verified(T("set_alarm"), new)
    assert ch["after"]["multi_alarm"][4] == {"slot": 5, "time": "23:58", "state": "on", "sound": 2}
    back = await watch.write_verified(T("set_alarm"), alarm.apply_alarm(orig))
    assert back["after"]["raw"] == orig.hex(" ")


async def test_databank_entry(watch):
    orig = await watch.read_payload("databank")
    new = databank.apply_databank(orig, 9, text="ollee-toolkit", icon=1)
    ch = await watch.write_verified(T("set_databank"), new)
    assert ch["after"]["entries"][9]["text"] == "ollee-toolkit"
    await watch.write(T("set_databank"), orig[:databank.SIZE])
    assert await watch.read_payload("databank") == orig[:databank.SIZE]


async def test_face_settings(watch):
    orig = await watch.read_payload("face_settings")
    cur = face_settings.decode_face_settings(orig)["heart_rate_setting"]
    other = 10 if cur != 10 else 30
    ch = await watch.write_verified(T("set_face_settings"), face_settings.apply_face_settings(orig, heart_rate=other))
    assert ch["after"]["heart_rate_setting"] == other
    back = await watch.write_verified(T("set_face_settings"), orig)
    assert back["after"]["raw"] == orig.hex(" ")


async def test_backlight_preview_does_not_save(watch):
    before = await watch.read_payload("settings")
    ack = await watch.write(T("set_backlight_live"), config.encode_backlight_live((0, 255, 0), 0))
    assert ack.target == 0x42
    assert await watch.read_payload("settings") == before


@pytest.mark.skipif(not os.environ.get("OLLEE_HW_WEATHER"), reason="set OLLEE_HW_WEATHER=1")
async def test_weather_send_and_clear(watch):
    import datetime as dt
    today = dt.date.today().isoformat()
    ack = await watch.write(T("set_weather"), weather.encode_weather(
        [{"date": today, "high": 21, "low": -4, "condition": "snow", "uv": 3, "rain": 55, "humidity": 66, "feels": 19}]))
    assert ack.target == 0x5A
    ack = await watch.write(T("set_weather"), weather.clear_payload())
    assert ack.target == 0x5A


async def test_screen_hello_then_clock(watch):
    """0x29: 'hello' greeting (plays a short chime), then back to the clock face. Nothing is saved."""
    from ollee.firmware.codecs import screen
    ack = await watch.write(T("set_pair_code"), screen.encode_screen("hello"))
    assert ack.target == 0x49
    import asyncio
    await asyncio.sleep(3)
    ack = await watch.write(T("set_pair_code"), screen.encode_screen("clock"))
    assert ack.target == 0x49


async def test_config_readback_delay(watch):
    """Quirk config_stale_readback: the firmware saves a 0x33 write from a 500 ms timer.
    Measure whether 0x32 shows the new bytes after a short wait (no reconnect)."""
    import asyncio
    import time
    orig = await watch.read_payload("settings")
    cur = config.decode_config(orig)
    new = config.apply_config(orig, autosleep_seconds=10 if cur["autosleep_seconds"] != 10 else 30)
    await watch.write(T("set_settings"), new)
    t0, seen = time.monotonic(), None
    for _ in range(12):
        await asyncio.sleep(0.5)
        if await watch.read_payload("settings") == new:
            seen = round(time.monotonic() - t0, 1)
            break
    print(f"\nconfig read-back showed the new bytes after: {seen} s (None = not within 6 s)")
    await watch.write(T("set_settings"), orig)
    watch.config_readback_delay = seen


async def test_named_settings_and_bedtime(watch):
    """Flip mute and the bedtime hour, verify in the same connection (delayed save), put back."""
    orig = await watch.read_payload("settings")
    cur = config.decode_config(orig)
    new_bed = 3 if cur.get("bedtime_hour") != 3 else 4
    fmt = "24h" if cur.get("clock_format") != "24h" else "12h"
    light = "3" if cur.get("light") != "3" else "5"
    r = await watch.settings.set(named={"mute": not cur["mute"]}, bedtime_hour=new_bed, clock_format=fmt,
                                 light=light)
    assert r["after"]["light"] == light
    assert r["verified"] is True and r["after"]["mute"] is (not cur["mute"]) and r["after"]["bedtime_hour"] == new_bed
    assert r["after"]["clock_format"] == fmt
    back = await watch.write_verified(T("set_settings"), orig)
    assert back["verified"] is True


async def test_step_goal_and_history_kinds(watch):
    orig = await watch.read_payload("face_settings")
    goal = (await watch.face_settings.get())["step_goal"]
    r = await watch.face_settings.set(step_goal=goal + 500)
    assert r["verified"] and r["after"]["step_goal"] == goal + 500
    back = await watch.write_verified(T("set_face_settings"), orig)
    assert back["verified"]
    hist = await watch.history.read()  # read-only: nothing is deleted
    kinds = sorted({x.get("kind") for x in hist["records"]})
    print(f"\nhistory: {hist['count']} records, kinds {kinds}")
    assert all(k is not None for k in kinds)
    print(f"connection interval: {(await watch.read('connection_interval'))}")


async def test_press_mode_then_back_to_clock(watch):
    """0x38 generic event: MODE click moves one face on; MODE hold goes back to the clock face."""
    r = await watch.button.event("mode", "click")
    assert r["down"]["ack"] is not None and r["up"]["ack"] is not None
    r = await watch.button.event("mode", "hold")
    assert "hold" in r and "up" in r


async def test_new_named_bits_round_trip(watch):
    """Flip every 0.8 named bit, verify in the same connection, put the original bytes back."""
    from ollee.firmware.codecs import config as cfg
    orig = await watch.read_payload("settings")
    cur = cfg.decode_config(orig)
    new = ["auto_return", "heart_rate_tilt", "face_animation", "hold_for_home", "counter_log", "stopwatch_log",
           "bluetooth_chime", "step_accuracy", "favorite_glance", "flip_snooze", "gestures", "bluetooth_tap", "screensaver"]
    r = await watch.settings.set(named={n: not cur[n] for n in new})
    assert r["verified"] is True and all(r["after"][n] is (not cur[n]) for n in new)
    assert (await watch.write_verified(T("set_settings"), orig))["verified"] is True
