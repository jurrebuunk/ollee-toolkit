"""Write checks on the real watch. Each test changes one thing, verifies the
read-back, then puts the original bytes back and verifies again. The session
fixture restores the full pre-test backup at the end as a safety net.

Not run unless asked, because they change what the user relies on:
  OLLEE_HW_LAT / OLLEE_HW_LON  -> also test `sync` (sets the clock + location)
  OLLEE_HW_TIMER=1             -> also test timer writes (wipes interval slots!)
  OLLEE_HW_CLEAR_STEPS=1       -> also save + clear step history (CSV in a temp dir)
"""

from __future__ import annotations

import os

import pytest

from ollee import ops
from ollee.firmware.codecs import alarm, button, config, faces, nametag, timer, weekdays
from ollee.firmware import resolve


def T(name: str) -> int:
    return resolve().command(name).target

pytestmark = [pytest.mark.hardware, pytest.mark.asyncio(loop_scope="session")]


async def _roundtrip(watch, name: str, target: int, new_payload: bytes, restore_payload: bytes):
    """Write new, check; write original back, check. Returns (changed, restored) results."""
    changed = await watch.write_verified(target, new_payload)
    restored = await watch.write_verified(target, restore_payload)
    return changed, restored


async def test_nametag(watch):
    orig = await watch.read_payload("nametag")
    ch, back = await _roundtrip(watch, "nametag", T("set_nametag"), nametag.encode_nametag("TEST1"), orig)
    assert ch["after"]["text"] == "TEST1 " and back["after"]["raw"] == orig.hex(" ")


async def _reconnect(watch):
    await watch.link.disconnect()
    await watch.link.connect()


@pytest.mark.parametrize("change", ["backlight", "autosleep"])
async def test_config(watch, change):
    """Quirk config_stale_readback: write_verified waits for the delayed save; a reconnect confirms it stuck."""
    orig = await watch.read_payload("settings")
    cur = config.decode_config(orig)
    if change == "backlight":
        new = config.apply_config(orig, backlight=(255, 0, 0))
    else:
        new = config.apply_config(orig, bits={6: not cur["autosleep"]},
                                  autosleep_seconds=30 if cur["autosleep_seconds"] != 30 else 60)
    r = await watch.write_verified(T("set_settings"), new)
    assert r["verified"] is True
    await _reconnect(watch)
    after = await watch.read_payload("settings")
    await watch.write(T("set_settings"), orig)  # put it back (checked by the session teardown)
    assert after == new, f"sent {new.hex(' ')}, watch has {after.hex(' ')}"


async def test_worldtime_labels_and_badge(watch):
    orig = await watch.read_payload("weekdays")
    off, labels = weekdays.current(orig)
    ch, _ = await _roundtrip(watch, "weekdays", T("set_weekdays"),
                             weekdays.encode_weekdays(3600 if off != 3600 else 7200, labels), orig)
    assert ch["after"]["weekday_labels"] == labels  # labels kept while offset changes
    b = await watch.weekdays.set_badge(3, labels)
    assert b["after"]["weekday_labels"] == ["3 "] * 7 and b["after"]["world_time_offset_seconds"] == off
    b = await watch.weekdays.set_badge(0, labels)
    assert b["after"]["raw"] == orig.hex(" ")


async def test_faces_hide_favorite_order(watch):
    orig = await watch.read_payload("faces")
    new = faces.apply_faces(orig, hide=["poker"], favorite="timer", order=["timer"])
    ch, back = await _roundtrip(watch, "faces", T("set_faces"), new, orig)
    f = {x["name"]: x for x in ch["after"]["faces"]}
    assert not f["poker"]["shown"] and f["timer"]["favorite"] and f["timer"]["slot"] == 1
    assert back["after"]["raw"] == orig.hex(" ")  # same weekday, so byte 0 matches again


async def test_alarm(watch):
    orig = await watch.read_payload("alarm")
    cur = alarm.decode_alarm(orig)
    new = alarm.apply_alarm(orig, time="06:45" if cur["time"] != "06:45" else "07:15",
                            days=["Tue", "Thu"], chime_hours=list(range(8, 21)))
    ch, back = await _roundtrip(watch, "alarm", T("set_alarm"), new, alarm.apply_alarm(orig))
    assert ch["after"]["days"] == ["Tue", "Thu"] and ch["after"]["chime_hours"] == list(range(8, 21))
    # byte 0 of the read is 'rings today' (quirk alarm_reads_rings_today), so it follows the new days
    assert ch["after"]["time"] != cur["time"] and ch["after"]["snooze_minutes"] == cur["snooze_minutes"]
    assert back["after"]["raw"] == orig.hex(" ")


async def test_button_clock_and_light(watch):
    """Complete gestures: hold MODE + release (clock), LIGHT press + release."""
    r = await watch.button.press("clock")
    assert "hold" in r and "up" in r
    r = await watch.button.press("light")
    assert "down" in r and "up" in r
    assert (await watch.status())["firmware"]


@pytest.mark.skipif(not os.environ.get("OLLEE_HW_LAT"), reason="set OLLEE_HW_LAT/OLLEE_HW_LON to test sync")
async def test_sync_clock(watch):
    r = await ops.sync(watch, lat=float(os.environ["OLLEE_HW_LAT"]), lon=float(os.environ["OLLEE_HW_LON"]))
    assert r["status"]["firmware"]


@pytest.mark.skipif(not os.environ.get("OLLEE_HW_TIMER"), reason="wipes interval slots: set OLLEE_HW_TIMER=1")
async def test_timer_quick(watch):
    orig = (await watch.read("timer"))["quick_timer_seconds"]
    r = await watch.write_verified(T("set_timers"), timer.encode_timer(orig + 60 if orig < 3600 else 60, []))
    assert r["verified"]
    await watch.write_verified(T("set_timers"), timer.encode_timer(orig, []))


@pytest.mark.skipif(not os.environ.get("OLLEE_HW_CLEAR_STEPS"), reason="deletes step history: set OLLEE_HW_CLEAR_STEPS=1")
async def test_steps_save_and_clear(watch, tmp_path):
    r = await watch.history.save(tmp_path / "steps.csv", clear=True)
    assert r["cleared"] or r["read"] == 0
