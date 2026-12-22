"""World Time offset, weekday labels and the notification badge (all in 0x34 / 0x35)."""

from __future__ import annotations

from typing import Any

from ..firmware.codecs import weekdays
from .base import Feature


def is_badge(labels: list[str]) -> bool:
    return len(set(labels)) == 1 and labels[0] in {weekdays.badge_cell(n) for n in range(1, 12)}


class Weekdays(Feature):
    """Offset and labels share one write: every change reads first and keeps the other part."""

    async def get(self) -> dict[str, Any]:
        return await self._read("weekdays")

    async def current(self) -> tuple[int, list[str]]:
        return weekdays.current(await self._raw("weekdays"))

    async def set_world_time(self, offset_s: int, *, dry_run: bool = False) -> dict[str, Any]:
        _, labels = await self.current()
        return await self._send("set_weekdays", weekdays.encode_weekdays(offset_s, labels), dry_run=dry_run)

    async def set_labels(self, labels: list[str], *, dry_run: bool = False) -> dict[str, Any]:
        off, _ = await self.current()
        return await self._send("set_weekdays", weekdays.encode_weekdays(off, labels), dry_run=dry_run)

    async def set_badge(self, count: int, normal_labels: list[str] | None = None, *,
                        dry_run: bool = False) -> dict[str, Any]:
        """Show ``count`` in the weekday cells; 0 goes back to ``normal_labels`` (default MO..SU)."""
        off, labels = await self.current()
        new = [weekdays.badge_cell(count)] * 7 if count > 0 else (normal_labels or weekdays.DEFAULT_LABELS)
        out = await self._send("set_weekdays", weekdays.encode_weekdays(off, new), dry_run=dry_run)
        out["previous_labels"] = labels
        return out
