"""The firmware table: version ranges, resolving, and round trips on real payloads."""

import re
from pathlib import Path

import pytest

from ollee import ops
from ollee.firmware import FirmwareVersion, commands, quirks, resolve, samples
from ollee.firmware.spec import Command
from ollee.firmware.version import hardware_of, in_range

ROOT = Path(__file__).resolve().parents[2]


def test_version_parsing_and_ranges():
    v = FirmwareVersion.parse("01.05.0000.01.11")
    assert str(v) == "00.01.11" and v == FirmwareVersion.parse("00.01.11") and hardware_of("01.05.0000.01.11") == "01.05.00"
    assert FirmwareVersion.parse("00.01.11") < FirmwareVersion.parse("00.02.00")
    assert in_range(v, "00.01.11", None) and not in_range(v, "00.01.11", "00.01.11")
    with pytest.raises(ValueError):
        FirmwareVersion.parse("banana")


def test_resolve_known_version_has_all_29_commands():
    fw = resolve("01.05.0000.01.11")
    assert fw.known and fw.hardware == "01.05.00" and len(fw.commands) == 29
    assert sorted(c.target for c in fw.commands.values()) == list(range(0x20, 0x3D))
    assert set(fw.dangerous) == {0x20, 0x21} and set(fw.destructive) == {0x2D}


def test_unknown_version_is_marked_unknown():
    assert not resolve("00.02.00").known
    assert not resolve("00.00.01").known and len(resolve("00.00.01").commands) == 29


def test_since_until_replaces_one_command(monkeypatch):
    old = next(c for c in commands.COMMANDS if c.name == "set_alarm")
    capped = Command(**{**old.__dict__, "until": "00.02.00"})
    new = Command(**{**old.__dict__, "since": "00.02.00", "help": "v2"})
    table = [capped if c is old else c for c in commands.COMMANDS] + [new]
    monkeypatch.setattr("ollee.firmware.resolver.COMMANDS", table)
    assert resolve("00.01.11").command("set_alarm").help != "v2"
    assert resolve("00.02.00").command("set_alarm").help == "v2"
    monkeypatch.setattr("ollee.firmware.resolver.COMMANDS", commands.COMMANDS + [new])  # overlap
    with pytest.raises(ValueError, match="two 'set_alarm'"):
        resolve("00.02.00")


@pytest.mark.parametrize("version", samples.VERIFIED)
def test_table_is_consistent(version):
    fw = resolve(version)
    for c in fw.commands.values():
        if c.kind == "write":
            assert c.readback in fw.reads and c.expected is not None, c.name
    for name in fw.restorable:
        assert name in fw.reads


@pytest.mark.parametrize("version", samples.VERIFIED)
def test_real_payloads_decode_and_round_trip(version):
    """Every read sample decodes cleanly; every restorable one survives decode -> write -> read-back."""
    fw = resolve(version)
    watch = samples.BY_VERSION[version].WATCH
    assert set(watch) == set(fw.reads), "add a sample for every backed-up read"
    for name, raw in watch.items():
        out = fw.command(name).decoded(raw)
        assert "warnings" not in out, (name, out)
    for name, write in fw.restorable.items():
        payload = ops._restore_payload(name, watch[name])
        got, want = bytearray(write.expected(payload)), bytearray(watch[name])
        for i in write.readback_ignore:
            got[i] = want[i]
        assert got == want, name


def test_every_quirk_used_in_code_exists_and_is_documented():
    ids = {q.id for q in quirks.QUIRKS}
    src = "\n".join(p.read_text() for p in (ROOT / "src").rglob("*.py"))
    used = set(re.findall(r'(?:has_quirk|quirks\.get)\("(\w+)"\)', src))
    assert used and used <= ids, used - ids
    doc = (ROOT / "docs" / "quirks.md").read_text()
    for q in quirks.QUIRKS:
        assert f'<a id="{q.id}"></a>' in doc, f"docs/quirks.md has no section for {q.id}"


def test_generated_docs_are_up_to_date():
    import subprocess
    import sys
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "gen_docs.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
