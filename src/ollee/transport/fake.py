"""A fake watch for tests and ``ollee --fake``.

It answers from a firmware version's samples (ollee/firmware/samples), split
into 20-byte notifications like the real watch. Writes are recorded, acked and
remembered: a later read returns what the matching read command would show.
"""

from __future__ import annotations

import asyncio

from .. import protocol
from ..firmware import resolve, samples
from . import NotifyCallback



class FakeLink:
    def __init__(self, replies: dict[int, bytes] | None = None, latency: float = 0.0,
                 firmware: str = "00.01.11") -> None:
        sample = samples.BY_VERSION[firmware]
        self.firmware = resolve(firmware)
        self.replies = dict(sample.FAKE if replies is None else replies)
        self.latency = latency
        self.writes: list[protocol.Frame] = []
        self.connected = False
        self._cb: NotifyCallback | None = None
        self._reasm = protocol.Reassembler()
        self.activity = list(sample.ACTIVITY)
        self._cursor = 0

    def on_notify(self, cb: NotifyCallback) -> None:
        self._cb = cb

    async def connect(self) -> None:
        self.connected = True
        self._cursor = 0  # like the real watch: uncommitted records come back next time

    async def disconnect(self) -> None:
        self.connected = False

    async def write(self, data: bytes) -> None:
        for raw in self._reasm.feed(data):
            frame = protocol.parse(raw)
            self.writes.append(frame)
            if frame.payload:  # write -> persist like the watch, ack with empty payload
                self._persist(frame.target, frame.payload)
                asyncio.get_running_loop().call_soon(self._reply, frame.target + 0x20, b"")
            elif frame.target == 0x27:  # pending count
                self._later(frame.target + 0x20, len(self.activity).to_bytes(4, "big"))
            elif frame.target == 0x28 and self._cursor < len(self.activity):  # next record
                self._later(frame.target + 0x20, self.activity[self._cursor])
                self._cursor += 1
            elif frame.target == 0x2D:  # commit: drop what was read
                del self.activity[: self._cursor]
                self._cursor = 0
                self._later(frame.target + 0x20, b"")
            elif frame.target in self.replies:
                asyncio.get_running_loop().call_soon(self._reply, frame.target + 0x20, self.replies[frame.target])

    def _persist(self, target: int, payload: bytes) -> None:
        if target == 0x23 and len(payload) >= 8:  # set clock: the clock read shows local time + offset
            unix = int.from_bytes(payload[0:4], "little")
            off = int.from_bytes(payload[4:8], "little", signed=True)
            self.replies[0x24] = ((unix + off) & 0xFFFFFFFF).to_bytes(4, "little") + payload[4:8]
            return
        cmd = self.firmware.writes.get(target)
        if cmd is None:
            return
        read = self.firmware.command(cmd.readback)
        back = cmd.expected(payload)
        if cmd.name == "set_timers":
            back = back[:3] + bytes([2 if payload[3] else 0])  # read is [h, m, s, state]: 2 = running
        self.replies[read.target] = back

    def _later(self, target: int, payload: bytes) -> None:
        asyncio.get_running_loop().call_soon(self._reply, target, payload)

    def _reply(self, target: int, payload: bytes) -> None:
        for part in protocol.chunks(protocol.build(target, payload)):
            if self._cb:
                self._cb(part)
