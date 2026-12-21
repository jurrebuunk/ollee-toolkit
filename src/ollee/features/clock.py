"""Clock: read the watch time (0x24), set time + UTC offset + location (0x23)."""

from __future__ import annotations

import datetime as dt
import time
from typing import Any

from ..firmware.codecs import clock, weekdays
from .base import Feature


def local_utc_offset(now: float | None = None) -> int:
    return time.localtime(now).tm_gmtoff


class Clock(Feature):
    async def get(self) -> dict[str, Any]:
        """Watch time, stored UTC offset and drift against this computer."""
        return await self._read("clock")

    async def set(self, *, lat: float, lon: float, now: float | None = None, utc_offset_s: int | None = None,
                  sunmoon_offset_min: int | None = None, dry_run: bool = False) -> dict[str, Any]:
        """Set the clock to ``now`` (default: this computer's time) with the home UTC offset and location
        (the location feeds the Sun & Moon face)."""
        now = time.time() if now is None else now
        off = local_utc_offset(now) if utc_offset_s is None else utc_offset_s
        epoch = int(now)
        payload = clock.encode_clock(epoch, off, lat, lon, sunmoon_offset_min)
        res = await self._send("set_clock", payload, dry_run=dry_run)
        if dry_run:
            return res
        out = {
            "target": res["target"],
            "sent": payload.hex(" "),
            "time": dt.datetime.fromtimestamp(epoch, dt.timezone(dt.timedelta(seconds=off))).isoformat(),
            "utc_offset": weekdays.fmt_offset(off),
            "location": [lat, lon],
            "sunmoon_offset_min": sunmoon_offset_min,
            "verified": None,
        }
        if self.firmware.has("clock"):
            out["after"] = await self.get()
            drift = out["after"].get("drift_seconds")
            out["verified"] = (drift is not None and abs(drift) <= 5
                               and out["after"].get("utc_offset_seconds") == off)
        return out
