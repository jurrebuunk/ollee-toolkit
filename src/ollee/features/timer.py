"""Quick timer and the 10 interval slots (0x26 / 0x2C)."""

from __future__ import annotations

from typing import Any

from ..firmware.codecs import timer
from .base import Feature


class Timer(Feature):
    async def get(self) -> dict[str, Any]:
        return await self._read("timer")

    async def set(self, *, quick_s: int | None = None, slots_s: list[int] = (), start: str = "save",
                  dry_run: bool = False) -> dict[str, Any]:
        """Quirk ``timer_slots_write_only``: the slots can't be read, so all 10 are always
        written (``slots_s`` + zeros). ``quick_s=None`` keeps the current quick timer."""
        if quick_s is None:
            quick_s = (await self.get()).get("quick_timer_seconds", 0)
        payload = timer.encode_timer(quick_s, list(slots_s), start)
        return await self._send("set_timers", payload, dry_run=dry_run)
