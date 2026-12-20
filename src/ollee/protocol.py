"""Ollee Watch wire protocol: framing, CRC and stream reassembly.

Ported from FreeOllee-Faces ``OlleeProtocol.kt`` / ``NotifyFrameReassembler.kt``
(GPL-3.0, kenblizzardcaron), with the original reverse-engineering by
Arthur86000/FreeOllee. See docs/protocol.md for the register catalogue.

Frame::

    00 | LEN | AA 55 | CRC_hi CRC_lo | CMD TARGET | payload...

* ``LEN = len(CMD TARGET payload) + 4`` (= total frame length - 2)
* ``CMD`` is always 0x02
* CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) over ``CMD TARGET payload``
* A read is ``02 <target>`` with no payload; the reply arrives at ``target + 0x20``.
  A write is ``02 <target> <payload>`` and is acked at ``target + 0x20``.
"""

from __future__ import annotations

from dataclasses import dataclass

CMD = 0x02
MAGIC = b"\xaa\x55"
RESPONSE_OFFSET = 0x20
MIN_FRAME_LEN = 8
MAX_INNER_LEN = 0xFF - 4  # LEN is one byte
ATT_CHUNK = 20


class ProtocolError(ValueError):
    pass


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE."""
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return crc


@dataclass(frozen=True)
class Frame:
    cmd: int
    target: int
    payload: bytes
    crc_ok: bool = True

    def __str__(self) -> str:
        crc = "" if self.crc_ok else " CRC-BAD"
        return f"02 {self.target:02x} | {self.payload.hex(' ') or '-'}{crc}"


def build(target: int, payload: bytes = b"") -> bytes:
    """Build a complete frame writing ``payload`` to ``target`` (empty payload = read)."""
    if not 0 <= target <= 0xFF:
        raise ProtocolError(f"target must be one byte, got {target}")
    inner = bytes([CMD, target]) + bytes(payload)
    if len(inner) > MAX_INNER_LEN:
        raise ProtocolError(f"payload too large ({len(payload)} bytes)")
    crc = crc16(inner)
    return bytes([0x00, len(inner) + 4]) + MAGIC + bytes([crc >> 8, crc & 0xFF]) + inner


def read_request(target: int) -> bytes:
    return build(target)


def parse(data: bytes) -> Frame:
    """Parse one complete frame. CRC failures are reported via ``crc_ok``, not raised."""
    data = bytes(data)
    if len(data) < MIN_FRAME_LEN or data[0] != 0x00 or data[2:4] != MAGIC:
        raise ProtocolError(f"not an Ollee frame: {data.hex(' ')}")
    if data[1] + 2 != len(data):
        raise ProtocolError(f"LEN {data[1]} does not match frame length {len(data)}")
    crc = (data[4] << 8) | data[5]
    inner = data[6:]
    return Frame(cmd=inner[0], target=inner[1], payload=inner[2:], crc_ok=crc16(inner) == crc)


def chunks(frame: bytes, size: int = ATT_CHUNK) -> list[bytes]:
    return [frame[i : i + size] for i in range(0, len(frame), size)]


class Reassembler:
    """Rebuilds frames from 20-byte notification fragments.

    Leading bytes that can't start a frame are dropped as soon as that is
    decidable, so a stray fragment can't wedge the stream.
    """

    def __init__(self) -> None:
        self._buf = bytearray()

    def feed(self, fragment: bytes) -> list[bytes]:
        self._buf += fragment
        out: list[bytes] = []
        while True:
            self._resync()
            if len(self._buf) < 4:
                break
            total = self._buf[1] + 2
            if len(self._buf) < total:
                break
            out.append(bytes(self._buf[:total]))
            del self._buf[:total]
        return out

    def _resync(self) -> None:
        buf = self._buf
        while True:
            while buf and buf[0] != 0x00:
                del buf[0]
            if len(buf) >= 4 and buf[2:4] != MAGIC:
                del buf[0]
                continue
            return

    def reset(self) -> None:
        self._buf.clear()
