"""Step history as CSV (append-only, no duplicates). Not part of the watch protocol."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

CSV_FIELDS = ["start", "end", "start_epoch", "end_epoch", "steps", "type_flags"]


def keys_in(path: Path) -> set[tuple[int, int]]:
    if not path.exists():
        return set()
    with path.open(newline="") as f:
        return {(int(r["start_epoch"]), int(r["end_epoch"])) for r in csv.DictReader(f)}


def append_steps_csv(path: Path, records: list[dict[str, Any]]) -> int:
    """Append records not yet in the file (keyed by start/end). Returns how many were new."""
    seen = keys_in(path)
    new = [r for r in records if (r["start_epoch"], r["end_epoch"]) not in seen]
    path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        if write_header:
            w.writeheader()
        w.writerows(new)
    return len(new)
