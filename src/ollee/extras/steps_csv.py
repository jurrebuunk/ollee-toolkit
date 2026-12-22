"""History as CSV (append-only, no duplicates). Not part of the watch protocol.

Step records go to the steps file (columns unchanged since 0.2); every other kind
(temperature, heart_rate, counter, stopwatch) goes to a history file next to it.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

CSV_FIELDS = ["start", "end", "start_epoch", "end_epoch", "steps", "type"]
HISTORY_FIELDS = ["kind", "start", "end", "start_epoch", "end_epoch", "value", "temperature_c", "bpm", "count",
                  "type"]


def history_path(steps_path: Path) -> Path:
    return steps_path.with_name("history.csv")


def keys_in(path: Path, kind: str | None = None) -> set[tuple[int, int]]:
    if not path.exists():
        return set()
    with path.open(newline="") as f:
        return {(int(r["start_epoch"]), int(r["end_epoch"])) for r in csv.DictReader(f)
                if kind is None or r.get("kind", kind) == kind}


def append_steps_csv(path: Path, records: list[dict[str, Any]], fields: list[str] = CSV_FIELDS) -> int:
    """Append records not yet in the file (keyed by start/end). Returns how many were new."""
    seen = keys_in(path)
    new = [r for r in records if (r["start_epoch"], r["end_epoch"]) not in seen]
    path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not path.exists() or path.stat().st_size == 0
    if not write_header:
        with path.open(newline="") as f:
            header = next(csv.reader(f), [])
        if header != fields:
            raise ValueError(f"{path} has columns {','.join(header)}, expected {','.join(fields)}: "
                             "fix its header line or use a new file")
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if write_header:
            w.writeheader()
        w.writerows(new)
    return len(new)
