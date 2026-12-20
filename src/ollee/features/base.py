"""Base for feature accessors: ``watch.alarm``, ``watch.databank``, …

A feature speaks in plain values (times, texts, flags) and dicts; it looks up
its commands in ``watch.firmware`` (raising ``Unsupported`` when the firmware
lacks one) and lets the session do the sending, read-back and dry runs.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..watch import Watch


class Feature:
    def __init__(self, watch: Watch) -> None:
        self.w = watch

    @property
    def firmware(self):
        return self.w.firmware

    async def _read(self, name: str) -> dict[str, Any]:
        return await self.w.read(name)

    async def _raw(self, name: str) -> bytes:
        return await self.w.read_payload(name)

    async def _send(self, name: str, payload: bytes, dry_run: bool = False) -> dict[str, Any]:
        return await self.w.write_command(name, payload, dry_run=dry_run)
