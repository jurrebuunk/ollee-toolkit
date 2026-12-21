"""Alarm, hourly chime and the Multi-Alarm face's 5 slots (all in 0x25 / 0x2B)."""

from __future__ import annotations

from typing import Any

from ..firmware.codecs import alarm
from .base import Feature


class Alarm(Feature):
    async def get(self) -> dict[str, Any]:
        return await self._read("alarm")

    async def set(self, *, dry_run: bool = False, **changes) -> dict[str, Any]:
        """Change alarm fields (time 'HH:MM', days (the alarm rings on these; none = off), snooze, snooze_minutes,
        hourly_chime, chime_hours, chime_tone). The Multi-Alarm slots are kept."""
        payload = alarm.apply_alarm(await self._raw("alarm"), **changes)
        return await self._send("set_alarm", payload, dry_run=dry_run)

    async def test(self, *, dry_run: bool = False) -> dict[str, Any]:
        """Play the alarm tone once. Quirk ``play_now_ignores_settings``: this write
        only plays the tone, so the current settings are sent unchanged with it."""
        cur = alarm.decode_alarm(await self._raw("alarm"))
        payload = alarm.encode_alarm(cur, play_now=True)
        return await self._send("set_alarm", payload, dry_run=dry_run)


    async def turn_off(self, *, dry_run: bool = False) -> dict[str, Any]:
        """Really stop the alarm: the watch rings on its days and ignores the on/off byte (quirk
        alarm_reads_rings_today, confirmed on the watch 2026-12-21), so this clears the days.
        Returns the days it had as ``previous_days`` so a caller can turn it back on."""
        cur = alarm.decode_alarm(await self._raw("alarm"))
        res = await self.set(days=[], dry_run=dry_run)
        res["previous_days"] = cur.get("days", [])
        return res

    async def turn_on(self, days: list[str], *, dry_run: bool = False) -> dict[str, Any]:
        """Set the days the alarm rings on (an empty list would keep it silent)."""
        if not days:
            raise ValueError("give the days to ring on (e.g. weekdays)")
        return await self.set(days=days, dry_run=dry_run)


class MultiAlarm(Feature):
    async def get(self) -> list[dict[str, Any]]:
        return (await self._read("alarm")).get("multi_alarm", [])

    async def set_slot(self, slot: int, *, time: str | None = None, state: str | None = None,
                       sound: int | None = None, dry_run: bool = False) -> dict[str, Any]:
        """Slot 1-5: time 'HH:MM', state off/on/os, sound 0-14. The alarm and other slots are kept."""
        payload = alarm.apply_slot(await self._raw("alarm"), slot, time=time, state=state, sound=sound)
        return await self._send("set_alarm", payload, dry_run=dry_run)
