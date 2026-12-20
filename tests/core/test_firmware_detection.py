"""The session picks firmware rules from the version the watch reports."""

import json

import pytest

from ollee import FakeLink, Unsupported, Watch
from ollee.firmware.samples.fw_00_01_11 import _version_payload
from ollee_cli.main import main


def unknown_fw_link():
    link = FakeLink()
    link.replies[0x2A] = _version_payload("01.05.0000.02.00")
    return link


async def test_known_firmware_detected():
    async with Watch(FakeLink()) as w:
        assert w.firmware.known and str(w.firmware.version) == "00.01.11"


async def test_unknown_firmware_reads_but_refuses_writes():
    async with Watch(unknown_fw_link()) as w:
        assert not w.firmware.known and str(w.firmware.version) == "00.02.00"
        assert (await w.nametag.get())["text"]
        with pytest.raises(Unsupported):
            await w.nametag.set("HI")
    async with Watch(unknown_fw_link(), allow_unknown_firmware=True) as w:
        assert (await w.nametag.set("HI"))["verified"]


def test_cli_exit_code_5_on_unknown_firmware(monkeypatch, capsys, tmp_path):
    for v in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(v, str(tmp_path / v.lower()))
    monkeypatch.setattr("ollee_cli.common.ollee.FakeLink", unknown_fw_link)
    assert main(["nametag", "HI", "--fake", "--json"]) == 5
    capsys.readouterr()
    assert main(["nametag", "HI", "--fake", "--json", "--force-firmware"]) == 0
    assert json.loads(capsys.readouterr().out)["nametag"]["verified"]
