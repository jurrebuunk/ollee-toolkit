"""Step 2 writes: encoders (offline) and commands against the fake watch."""

import json

import pytest

from ollee import FakeLink, Watch, WriteMismatch, ops, protocol
from ollee.firmware.codecs import alarm, button, clock, config, faces, nametag, timer, weekdays
from ollee_cli.main import main
from ollee.firmware.codecs import faces as faces_codec

from ollee.firmware import resolve


def T(name: str) -> int:
    return resolve().command(name).target

REAL_ALARM = bytes.fromhex("0000010c00020005ffffffff" + "0c000000" * 5)  # user's watch
REAL_CONFIG = bytes.fromhex("024e742d00000005ff0069ff000002")


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    for v in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(v, str(tmp_path / v.lower()))
    monkeypatch.delenv("OLLEE_ADDRESS", raising=False)


# -- encoders ---------------------------------------------------------------------
def test_clock_matches_golden_vector():
    p = clock.encode_clock(1783729820, -21600, 40.140, -105.144)
    assert protocol.build(0x23, p).hex() == "001aaa55fb5302239c8e516aa0abffffcc9c00004865feff0300ffff"


def test_alarm_roundtrip_real_payload():
    p = alarm.apply_alarm(REAL_ALARM)  # byte 0 follows the days; the watch reads back 'rings today' there
    assert len(p) == 33 and alarm.expected_readback(p)[1:] == REAL_ALARM[1:]


def test_alarm_changes():
    p = alarm.apply_alarm(REAL_ALARM, time="07:30", days=alarm.parse_days("weekdays"),
                          chime_hours=alarm.parse_hours("6-19"))
    d = alarm.decode_alarm(alarm.expected_readback(p))
    assert p[0] == 1 and d["time"] == "07:30" and d["days"] == ["Mon", "Tue", "Wed", "Thu", "Fri"]
    assert d["chime_hours"] == list(range(6, 20)) and p[8] == 0 and p[12] == 0xFF
    assert alarm.encode_alarm(d, play_now=True)[8] == 1


def test_alarm_parsers():
    assert alarm.parse_days("mon,FRI,sun") == ["Mon", "Fri", "Sun"]
    assert alarm.parse_days("none") == []
    assert alarm.parse_hours("8,12,18") == [8, 12, 18]
    with pytest.raises(ValueError):
        alarm.parse_days("funday")
    with pytest.raises(ValueError):
        alarm.parse_hours("20-5")


def test_config_rmw_keeps_other_bytes():
    p = config.apply_config(REAL_CONFIG, backlight=(255, 136, 0), bits={6: True}, autosleep_seconds=30)
    assert p[8:12] == bytes([0xFF, 255, 136, 0]) and p[12:] == REAL_CONFIG[12:]
    assert int.from_bytes(p[0:4], "big") == int.from_bytes(REAL_CONFIG[0:4], "big") | 0x40
    assert int.from_bytes(p[4:8], "big") == 30
    with pytest.raises(ValueError):
        config.apply_config(REAL_CONFIG, autosleep_seconds=7)
    assert config.parse_rgb("#0069FF") == (0, 0x69, 0xFF)


def test_nametag():
    assert nametag.encode_nametag("OK") == b"OK    "
    with pytest.raises(ValueError):
        nametag.encode_nametag("TOOLONG")


def test_weekdays_offset_and_badge():
    assert weekdays.parse_offset("+1") == 3600 and weekdays.parse_offset("-5:30") == -19800
    assert weekdays.parse_offset("0") == 0
    p = weekdays.encode_weekdays(-21600, weekdays.DEFAULT_LABELS)
    assert protocol.build(0x34, weekdays.encode_weekdays(32400, weekdays.DEFAULT_LABELS)).hex().upper() == \
        "0018AA557EAB023400007E904D4F545557455448465253415355"
    assert p[:4] == bytes.fromhex("FFFFABA0")
    assert [weekdays.badge_cell(n) for n in (0, 3, 10, 40)] == ["  ", "3 ", "10", "11"]
    with pytest.raises(ValueError):
        weekdays.parse_offset("+19")


def test_timer_golden_header():
    p = timer.encode_timer(20 * 3600 + 5 * 60, [], "single")
    assert p[:4] == bytes.fromhex("14050001") and len(p) == 44
    p = timer.encode_timer(300, [60, 90], "interval")
    assert p[4:12] == (60).to_bytes(4, "little") + (90).to_bytes(4, "little")
    assert timer.parse_duration("1:30:00") == 5400 and timer.parse_duration("90") == 90


def test_faces_rmw():
    raw = FakeLink().replies[0x37]
    p = faces.apply_faces(raw, show=["alarm"], hide=["poker"], favorite="timer", order=["timer", "alarm"])
    f = {x["name"]: x for x in faces_codec.decode_faces(p)["faces"]}
    assert f["alarm"]["shown"] and not f["poker"]["shown"]
    assert f["timer"]["favorite"] and not f["steps"]["favorite"]
    assert f["timer"]["slot"] == 1 and f["alarm"]["slot"] == 2
    assert sorted(x["slot"] for x in f.values()) == list(range(1, len(f) + 1))
    with pytest.raises(ValueError):
        faces.apply_faces(raw, hide=["nope"])


def test_button():
    assert button.encode_button("light") == b"\x00\x00\x01"


# -- library writes against the fake ---------------------------------------------------
async def test_write_verified_and_mismatch():
    link = FakeLink()
    async with Watch(link) as w:
        r = await w.write_verified(T("set_nametag"), nametag.encode_nametag("HI"))
        assert r["verified"] and r["after"]["text"] == "HI    "
        link._persist = lambda *a: None  # watch "ignores" the next write
        with pytest.raises(WriteMismatch):
            await w.write_verified(T("set_nametag"), nametag.encode_nametag("NO"))


async def test_auto_backup_once_before_first_write(tmp_path):
    async with Watch(FakeLink()) as w:
        state = ops.enable_auto_backup(w, tmp_path)
        await w.write_verified(T("set_nametag"), b"A     ")
        await w.write_verified(T("set_nametag"), b"B     ")
    files = list(tmp_path.glob("ollee-backup-*.json"))
    assert len(files) == 1 and state["path"] == str(files[0])
    assert json.loads(files[0].read_text())["registers"]["nametag"]["text"] == "  54 F"  # pre-write state


async def test_sync_keeps_world_time_and_sets_badge():
    link = FakeLink()
    async with Watch(link) as w:
        r = await ops.sync(w, lat=52.37, lon=4.9, badge=3, now=1783729820, utc_offset_s=3600)
        assert r["clock"]["utc_offset"] == "+1:00"
        wd = await w.read("weekdays")
        assert wd["world_time_offset_seconds"] == 9 * 3600 and wd["weekday_labels"] == ["3 "] * 7
        await w.weekdays.set_badge(0)
        assert (await w.read("weekdays"))["weekday_labels"][0] == "MO"
    clock_frames = [f for f in link.writes if f.target == 0x23]
    assert clock_frames[0].payload == clock.encode_clock(1783729820, 3600, 52.37, 4.9)


async def test_restore_writes_only_differences():
    link = FakeLink()
    async with Watch(link) as w:
        snap = await w.backup()
        await w.write_verified(T("set_nametag"), b"XX    ")
        dry = await ops.restore(w, snap, dry_run=True)
        assert dry["changed"] == ["nametag"]
        res = await ops.restore(w, snap)
        assert res["changed"] == ["nametag"] and res["registers"]["nametag"]["verified"]
        assert (await ops.restore(w, snap))["changed"] == []


async def test_save_steps_then_clear(tmp_path):
    link = FakeLink()
    path = tmp_path / "steps.csv"
    async with Watch(link) as w:
        r = await w.history.save(path)
        assert r["read"] == 2 and r["new_in_file"] == 2 and not r["cleared"]
        assert all(f.target != 0x2D for f in link.writes)
    async with Watch(link) as w:
        r = await w.history.save(path, clear=True)
        assert r["new_in_file"] == 0 and r["cleared"] and r["pending_after"] == 0
    assert len(path.read_text().strip().splitlines()) == 3  # header + 2 records, no duplicates


# -- CLI against the fake ------------------------------------------------------------------
def run(capsys, *argv):
    code = main([*argv, "--fake", "--json"])
    out = capsys.readouterr().out
    return code, (json.loads(out) if out.strip() else None)


def test_cli_nametag_and_dry_run(capsys):
    code, out = run(capsys, "nametag", "OK", "--dry-run")
    assert code == 0 and out["nametag"]["dry_run"] and out["nametag"]["would_read_back"]["text"] == "OK    "
    code, out = run(capsys, "nametag", "OK")
    assert code == 0 and out["nametag"]["verified"]
    assert run(capsys, "nametag", "WAYTOOLONG")[0] == 2


def test_cli_settings_alarm_timer_faces(capsys):
    code, out = run(capsys, "settings", "--backlight", "ff8800", "--autosleep", "on")
    assert code == 0 and out["settings"]["after"]["backlight_color"] == "ff8800"
    code, out = run(capsys, "alarm", "on", "--time", "6:45", "--days", "weekdays")
    assert code == 0 and out["alarm"]["after"]["time"] == "06:45"
    code, out = run(capsys, "timer", "--quick", "3:00", "--slots", "1:00,0:30")
    assert code == 0 and out["timer"]["after"]["quick_timer_seconds"] == 180 and "note" not in out
    code, out = run(capsys, "faces", "--hide", "poker,blackjack", "--favorite", "alarm")
    assert code == 0 and out["faces"]["verified"]
    assert run(capsys, "settings")[0] == 2
    assert run(capsys, "alarm", "--days", "funday")[0] == 2


def test_cli_worldtime_weekdays_badge(capsys):
    code, out = run(capsys, "world-time", "-5:30")
    assert code == 0 and out["world_time"]["after"]["world_time_offset_seconds"] == -19800
    code, out = run(capsys, "badge", "4")
    assert out["badge"]["after"]["weekday_labels"] == ["4 "] * 7
    code, out = run(capsys, "badge", "0")
    assert out["badge"]["after"]["weekday_labels"][0] == "MO"


def test_cli_sync_needs_location_then_remembers(capsys):
    assert run(capsys, "sync")[0] == 2
    code, out = run(capsys, "sync", "--lat", "52.37", "--lon", "4.9", "--save-location")
    assert code == 0 and out["clock"]["location"] == [52.37, 4.9]
    assert run(capsys, "sync")[0] == 0


def test_cli_restore(capsys, tmp_path):
    f = tmp_path / "b.json"
    assert main(["backup", "--fake", "-o", str(f)]) == 0
    capsys.readouterr()
    code, out = run(capsys, "restore", str(f), "--dry-run")
    assert code == 0 and out["changed"] == []


def test_cli_steps_save(capsys, tmp_path):
    code, out = run(capsys, "history", "--save", str(tmp_path / "s.csv"))
    assert code == 0 and out["new_in_file"] == 2 and not out["cleared"]


def test_cli_batch_one_connection(capsys, tmp_path, monkeypatch):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO("# comment\nnametag AB\n\nget nametag\nbadge 2\n"))
    connects = []
    orig = FakeLink.connect

    async def counting(self):
        connects.append(1)
        await orig(self)

    monkeypatch.setattr(FakeLink, "connect", counting)
    assert main(["batch", "--fake", "--json"]) == 0
    assert len(connects) == 1
    assert main(["batch", "--fake"]) == 0  # empty stdin now: nothing to do


def test_cli_batch_rejects_bad_lines(capsys, monkeypatch):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO("nametag OK\nscan\n"))
    assert main(["batch", "--fake"]) == 2


async def test_writes_are_not_retried_and_late_acks_are_swallowed():
    link = FakeLink()
    sent = []
    orig_write = link.write

    async def silent_first(data):
        sent.append(data)
        if len(sent) == 1:
            return  # first write: no ack now
        await orig_write(data)

    link.write = silent_first
    async with Watch(link, timeout=0.05, retries=2, detect=False) as w:
        from ollee import WatchTimeout
        with pytest.raises(WatchTimeout):
            await w.write(T("remote_button"), b"\x03\x00\x00")
        assert len(sent) == 1  # not retried
        link._reply(0x58, b"")  # the late ack shows up now: must not satisfy anything later
        ack = await w.write(T("remote_button"), b"\x00\x03\x00")
        assert ack.target == 0x58 and len(sent) == 2


async def test_reads_are_still_retried():
    link = FakeLink()
    sent = []
    orig_write = link.write

    async def drop_first(data):
        sent.append(data)
        if len(sent) > 1:
            await orig_write(data)

    link.write = drop_first
    async with Watch(link, timeout=0.05, retries=1, detect=False) as w:
        assert (await w.status())["firmware"]
    assert len(sent) == 2


def test_cli_timer_keeps_last_written_slots(capsys):
    code, out = run(capsys, "timer", "--slots", "1:00,0:30")
    assert code == 0 and "note" not in out
    code, out = run(capsys, "timer", "--quick", "2:00")
    assert code == 0 and "kept the 2 interval slot(s)" in out["note"]
    assert out["timer"]["sent"].replace(" ", "")[8:24] == "3c0000001e000000"  # 60 s, 30 s
    code, out = run(capsys, "timer", "--slots", "none")
    assert code == 0 and out["timer"]["sent"].replace(" ", "")[8:] == "00" * 40


async def test_alarm_readback_ignores_rings_today_byte():
    """Quirk alarm_reads_rings_today: the watch replaces byte 0 of the read with 'rings today'."""
    link = FakeLink()
    orig_persist = link._persist

    def persist(target, payload):
        orig_persist(target, payload)
        if target == 0x25:
            r = bytearray(link.replies[0x2B]); r[0] ^= 1; link.replies[0x2B] = bytes(r)

    link._persist = persist
    async with Watch(link) as w:
        res = await w.alarm.set(time="06:30")
        assert res["verified"] is True


def test_csv_refuses_a_file_with_other_columns(tmp_path):
    from ollee.extras.steps_csv import append_steps_csv
    p = tmp_path / "steps.csv"
    p.write_text("start,end,start_epoch,end_epoch,steps,type_flags\r\n")
    with pytest.raises(ValueError, match="columns"):
        append_steps_csv(p, [{"type": 0, "kind": "steps", "start": "2026-01-01T00:00:00",
                              "end": "2026-01-01T01:00:00", "value": 3}])


def test_fake_watch_never_writes_the_real_data_dir(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    assert main(["history", "--save", "--fake", "--json"]) == 0
    assert not list(tmp_path.iterdir())
