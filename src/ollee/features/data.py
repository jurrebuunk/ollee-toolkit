"""Data the phone pushes to faces: Databank (0x3B / 0x3C) and Weather (0x3A)."""

from __future__ import annotations

from typing import Any

from ..firmware.codecs import databank, weather
from .base import Feature


class Databank(Feature):
    async def get(self) -> list[dict[str, Any]]:
        return (await self._read("databank"))["entries"]

    async def set(self, slot: int, text: str | None = None, *, icon: int | None = None,
                  dry_run: bool = False) -> dict[str, Any]:
        """Entry 0-9: up to 20 printable ASCII chars, icon 0 (none) or 1-5. Other entries are kept."""
        payload = databank.apply_databank(await self._raw("databank"), slot, text=text, icon=icon)
        return await self._send("set_databank", payload, dry_run=dry_run)

    async def clear(self, slot: int, *, dry_run: bool = False) -> dict[str, Any]:
        return await self.set(slot, "", icon=0, dry_run=dry_run)


class Weather(Feature):
    async def set(self, days: list[dict[str, Any]], *, dry_run: bool = False) -> dict[str, Any]:
        """Up to 5 days: {date, high, low, condition, uv, rain, humidity, feels} (temps in C).
        There is no read command; the result carries the decoded forecast that was sent."""
        payload = weather.encode_weather(days)
        res = await self._send("set_weather", payload, dry_run=dry_run)
        res["forecast"] = weather.decode_weather(payload)["days"]
        return res

    async def clear(self, *, dry_run: bool = False) -> dict[str, Any]:
        """Remove the forecast (the face shows 'no dat')."""
        res = await self._send("set_weather", weather.clear_payload(), dry_run=dry_run)
        res["forecast"] = []
        return res
