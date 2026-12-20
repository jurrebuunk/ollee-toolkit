"""Codec tests against golden vectors from FreeOllee-Faces tests and docs."""

import struct

import pytest

from ollee import protocol


def h(s: str) -> bytes:
    return bytes.fromhex(s)


def test_set_clock_golden_vector():
    # docs/reference/ollee-ble-protocol.md: now=1783729820, offset=-21600, lat=40140, lon=-105144
    payload = struct.pack("<IiiiHH", 1783729820, -21600, 40140, -105144, 0x0003, 0xFFFF)
    assert protocol.build(0x23, payload).hex() == "001aaa55fb5302239c8e516aa0abffffcc9c00004865feff0300ffff"


def test_weekday_golden_vector():
    payload = h("00007E90") + b"MOTUWETHFRSASU"
    assert protocol.build(0x34, payload) == h("0018AA557EAB023400007E904D4F545557455448465253415355")


@pytest.mark.parametrize(
    "header,mode,expected",
    [
        ((0, 3, 0), 0, "0032AA5577CA022600030000"),
        ((0, 7, 7), 1, "0032AA550558022600070701"),
        ((0, 4, 44), 1, "0032AA55FE95022600042C01"),
    ],
)
def test_timer_golden_vectors(header, mode, expected):
    slots = [180, 30, 180, 30, 0, 60, 120, 600, 900, 1800]
    payload = bytes([*header, mode]) + b"".join(s.to_bytes(4, "little") for s in slots)
    tail = "B40000001E000000B40000001E000000000000003C00000078000000580200008403000008070000"
    assert protocol.build(0x26, payload).hex().upper() == expected + tail


def test_parse_temperature_reply():
    f = protocol.parse(h("000CAA55CB6D024E202035342046"))
    assert f.target == 0x4E and f.payload == b"  54 F" and f.crc_ok


def test_parse_rejects_garbage():
    with pytest.raises(protocol.ProtocolError):
        protocol.parse(h("00060000022A"))
    with pytest.raises(protocol.ProtocolError):
        protocol.parse(b"\x00\x06")


def test_bad_crc_is_flagged_not_raised():
    raw = bytearray(protocol.build(0x2F, b"HELLO"))
    raw[5] ^= 0xFF
    assert protocol.parse(bytes(raw)).crc_ok is False


def test_read_request_shape():
    assert protocol.read_request(0x2A) == bytes([0, 6, 0xAA, 0x55]) + protocol.crc16(b"\x02\x2a").to_bytes(2, "big") + b"\x02\x2a"


def test_reassembler_fragments_and_resync():
    a = protocol.build(0x4A, bytes(range(36)))
    b = protocol.build(0x4E, b"  54 F")
    r = protocol.Reassembler()
    stream = b"\xff\x01" + a + b"\x00\x99" + b  # junk, frame, bad-magic junk, frame
    out = []
    for part in protocol.chunks(stream, 20):
        out += r.feed(part)
    assert out == [a, b]


def test_chunking():
    f = protocol.build(0x26, bytes(44))
    parts = protocol.chunks(f)
    assert all(len(p) <= 20 for p in parts) and b"".join(parts) == f
