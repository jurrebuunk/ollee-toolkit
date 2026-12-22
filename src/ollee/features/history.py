"""History queue (steps, temperature, heart rate, counter, stopwatch): count, read
(never deletes), save to CSV and optionally clear."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..extras import steps_csv
from ..firmware.codecs import activity
from .base import Feature


class History(Feature):
    async def count(self) -> int:
        return (await self._read("history"))["count"]

    async def read(self, limit: int | None = None) -> dict[str, Any]:
        """Pending records, oldest first. Nothing is deleted: they come back next time.
        Quirk ``step_record_per_connect``: every connection adds one record.
        Quirk ``step_times_local``: record times count the watch's local clock; ``start_utc`` /
        ``end_utc`` are added using the watch's current UTC offset (0x24), so records from before
        a DST change are off by that change."""
        data = await self.w.read_history_records(limit=limit)
        if self.firmware.has("clock") and data["records"]:
            import datetime as dt
            off = (await self.w.read("clock")).get("utc_offset_seconds")
            if off is not None:
                data["utc_offset_seconds"] = off
                for r in data["records"]:
                    for k in ("start", "end"):
                        if r.get(k):
                            e = activity.local_epoch(r[k])
                            r[f"{k}_utc"] = dt.datetime.fromtimestamp(e - off, dt.timezone.utc).isoformat()
        return data

    async def save(self, path: Path, *, clear: bool = False) -> dict[str, Any]:
        """Append all pending records to CSV: steps to ``path``, every other kind to
        history.csv next to it. With ``clear``, delete them from the watch only after
        every record is confirmed on disk (0x2D deletes all records that were read)."""
        data = await self.w.read_history_records()
        records = data["records"]
        broken = [r for r in records if "kind" not in r]
        if broken:
            raise ValueError(f"{len(broken)} undecodable record(s); not saving or clearing anything")
        steps = [r for r in records if r["kind"] == "steps"]
        other = [r for r in records if r["kind"] != "steps"]
        hist = steps_csv.history_path(path)
        new = steps_csv.append_steps_csv(path, steps)
        new_other = steps_csv.append_steps_csv(hist, other, steps_csv.HISTORY_FIELDS) if other else 0
        out: dict[str, Any] = {"read": len(records), "new_in_file": new, "file": str(path), "cleared": False}
        if other:
            out.update({"other_records": len(other), "new_in_history_file": new_other, "history_file": str(hist)})
        if clear and records:
            on_disk = steps_csv.keys_in(path) | {k for k in steps_csv.keys_in(hist)}
            missing = [r for r in records if steps_csv.key(r) not in on_disk]
            if missing:
                raise RuntimeError(f"{len(missing)} record(s) not found in {path} after saving; not clearing")
            await self.w.clear_history()
            out["cleared"] = True
            out["pending_after"] = await self.count()
        return out
