"""Read-only checks against the real watch, all over ONE Bluetooth connection.

    pytest tests/hardware --hw -v

Address: $OLLEE_ADDRESS or the one saved by `ollee scan --save`.
Nothing here writes to the watch. The step-history commit (0x2D) is never sent.
The bootloader guard test swaps out the link's write so no bytes can leave.
"""

from __future__ import annotations

import re
import time

import pytest
import pytest_asyncio

from ollee import OlleeWatch, UnsafeTarget
from ollee.transport import NUS_SERVICE
from ollee.firmware.codecs import alarm as alarm_codec, config as config_codec

from ollee.firmware import resolve


def T(name: str) -> int:
    return resolve().command(name).target

pytestmark = [pytest.mark.hardware, pytest.mark.asyncio(loop_scope="session")]
STATIC = ["alarm", "timer", "nametag", "face_settings", "config", "databank", "weekdays", "faces", "connection_interval"]


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def snapshot(watch):
    """Every readable register once, shared by the checks below."""
    return await watch.read_all()


async def test_every_register_answers_cleanly(snapshot):
    assert set(snapshot) == set(resolve().reads)
    bad = {n: d for n, d in snapshot.items() if "error" in d or d.get("warnings")}
    assert not bad, bad


async def test_version_and_battery(snapshot):
    v = snapshot["version"]
    assert re.fullmatch(r"\d\d\.\d\d\.\d{4}\.\d\d\.\d\d", v["firmware"])
    assert v["hw_version"] and v["fw_version"]
    assert 2000 <= v["battery_mv"] <= 3400 and 0 <= v["battery_percent"] <= 100


async def test_alarm(snapshot):
    a = snapshot["alarm"]
    assert re.fullmatch(r"\d\d:\d\d", a["time"])
    assert set(a["days"]) <= set(alarm_codec.WEEKDAY_NAMES)
    assert all(0 <= h < 24 for h in a["chime_hours"]) and 1 <= a["snooze_minutes"] <= 60


async def test_timer(snapshot):
    assert 0 <= snapshot["timer"]["quick_timer_seconds"] < 100 * 3600


async def test_nametag(snapshot):
    t = snapshot["nametag"]["text"]
    assert len(t) == 6 and t.isascii()


async def test_config(snapshot):
    c = snapshot["config"]
    assert c["autosleep_seconds"] in config_codec.AUTOSLEEP_PERIODS
    assert re.fullmatch(r"#[0-9a-f]{6}", c["backlight_rgb"])


async def test_weekdays(snapshot):
    w = snapshot["weekdays"]
    assert len(w["weekday_labels"]) == 7 and abs(w["world_time_offset_s"]) <= 18 * 3600


async def test_faces(snapshot):
    faces = snapshot["faces"]["faces"]
    slots = [f["slot"] for f in faces]
    assert faces and len(set(slots)) == len(slots) and slots == sorted(slots)
    assert sum(f["favorite"] for f in faces) <= 1
    assert not [f for f in faces if f["name"].startswith("unknown_")]


async def test_registers_are_stable(watch, snapshot):
    """A second read of every static register gives the same bytes."""
    again = await watch.read_all(STATIC)
    changed = [n for n in STATIC if again[n]["raw"] != snapshot[n]["raw"]]
    assert not changed, {n: (snapshot[n]["raw"], again[n]["raw"]) for n in changed}


async def test_step_history_is_read_without_deleting(watch):
    before = (await watch.read("activity"))["pending_records"]
    data = await watch.activity(limit=3)
    assert data["committed"] is False and len(data["records"]) == min(before, 3)
    for r in data["records"]:
        assert "warnings" not in r and r["end_epoch"] >= r["start_epoch"] and r["steps"] >= 0
    after = (await watch.read("activity"))["pending_records"]
    assert after >= before  # nothing was removed


async def test_backup_complete(watch):
    b = await watch.backup()
    assert b["firmware"] and all("error" not in r for r in b["registers"].values())


async def test_bootloader_target_refused_before_any_io(watch):
    real_write = watch.link.write

    async def no_write(data: bytes) -> None:
        raise AssertionError(f"guard let bytes through: {data.hex(' ')}")

    watch.link.write = no_write
    try:
        with pytest.raises(UnsafeTarget):
            await watch.request(T("enter_bootloader"))
        with pytest.raises(UnsafeTarget):
            await watch.request(T("commit_activity"))
    finally:
        watch.link.write = real_write
    assert (await watch.status())["firmware"]  # link still fine afterwards


async def test_gatt_has_uart_service(watch):
    services = {s["service"] for s in await watch.link.gatt_dump()}
    assert NUS_SERVICE in services
    print(f"\nforge service present: {'c6fb0001-a37d-40ac-89be-887d25e1f5b3' in services}")


async def test_reply_latency(watch):
    t0 = time.monotonic()
    for _ in range(5):
        await watch.status()
    per = (time.monotonic() - t0) / 5
    print(f"\nround trip: {per * 1000:.0f} ms")
    assert per < 2.0
