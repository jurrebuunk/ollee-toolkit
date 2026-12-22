"""History as CSV (append-only, no duplicates). Not part of the watch protocol.

Step records go to the steps file (columns unchanged since 0.2); every other kind
(temperature, heart_rate, counter, stopwatch) goes to a history file next to it.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from ..firmware.codecs.activity import local_epoch, raw_value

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


def key(record: dict[str, Any]) -> tuple[int, int]:
    """(start, end) as the watch's seconds counter: what identifies a record in the files."""
    return (local_epoch(record["start"]), local_epoch(record["end"]) if record.get("end") else 0)


def row(record: dict[str, Any]) -> dict[str, Any]:
    """A decoded record as a CSV row (the columns stay as they were in earlier versions)."""
    kind, value = record["kind"], record["value"]
    start, end = key(record)
    out = {"kind": kind, "start": record["start"], "end": record.get("end"), "start_epoch": start,
           "end_epoch": end, "value": raw_value(kind, value), "type": record["type"]}
    out[{"steps": "steps", "temperature": "temperature_c", "heart_rate": "bpm", "counter": "count"}
        .get(kind, "_")] = value
    return out


def append_steps_csv(path: Path, records: list[dict[str, Any]], fields: list[str] = CSV_FIELDS) -> int:
    """Append records not yet in the file (keyed by start/end). Returns how many were new."""
    seen = keys_in(path)
    new = [row(r) for r in records if key(r) not in seen]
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
