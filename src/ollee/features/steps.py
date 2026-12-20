"""Step history: count, read (never deletes), save to CSV and optionally clear."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..extras import steps_csv
from .base import Feature


class Steps(Feature):
    async def count(self) -> int:
        return (await self._read("activity")).get("pending_records", 0)

    async def read(self, limit: int | None = None) -> dict[str, Any]:
        """Pending records, oldest first. Nothing is deleted: they come back next time.
        Quirk ``step_record_per_connect``: every connection adds one record."""
        return await self.w.activity(limit=limit)

    async def save(self, path: Path, *, clear: bool = False) -> dict[str, Any]:
        """Append all pending records to a CSV; with ``clear``, delete them from the watch
        only after every record is confirmed in the file."""
        data = await self.w.activity()
        records = data["records"]
        broken = [r for r in records if "steps" not in r]
        if broken:
            raise ValueError(f"{len(broken)} undecodable record(s); not saving or clearing anything")
        new = steps_csv.append_steps_csv(path, records)
        out: dict[str, Any] = {"read": len(records), "new_in_file": new, "file": str(path), "cleared": False}
        if clear and records:
            on_disk = steps_csv.keys_in(path)
            missing = [r for r in records if (r["start_epoch"], r["end_epoch"]) not in on_disk]
            if missing:
                raise RuntimeError(f"{len(missing)} record(s) not found in {path} after saving; not clearing")
            await self.w.commit_activity()
            out["cleared"] = True
            out["pending_after"] = await self.count()
        return out
