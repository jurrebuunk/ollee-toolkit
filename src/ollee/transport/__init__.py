"""Links: the byte pipe between the library and a watch.

A link has four methods (``Link``). ``BleakLink`` talks to a real watch over
Bluetooth; ``FakeLink`` answers like a watch from recorded payloads, for tests
and ``--fake``. Anything else with the same methods can be plugged into ``Watch``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

NotifyCallback = Callable[[bytes], None]


class Link(Protocol):
    async def connect(self) -> None: ...
    async def disconnect(self) -> None: ...
    async def write(self, data: bytes) -> None: ...
    def on_notify(self, cb: NotifyCallback) -> None: ...


from .ble import FORGE_RX, FORGE_SERVICE, FORGE_TX, NUS_RX, NUS_SERVICE, NUS_TX, BleakLink, scan  # noqa: E402
from .fake import FakeLink  # noqa: E402

__all__ = ["BleakLink", "FakeLink", "Link", "NotifyCallback", "scan", "NUS_SERVICE", "NUS_RX", "NUS_TX",
           "FORGE_SERVICE", "FORGE_RX", "FORGE_TX"]
