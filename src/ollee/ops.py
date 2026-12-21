"""Multi-step jobs over ONE connection: auto-backup, sync, restore.

    async with ollee.connect(addr) as w:
        enable_auto_backup(w, Path("~/.local/state/ollee/backups").expanduser())
        await sync(w, lat=52.37, lon=4.90)

Nothing here runs on its own schedule: this is a toolkit, callers decide when.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .firmware import resolve
from .firmware.codecs import alarm
from .firmware.commands import ALIASES
from .watch import Watch


def enable_auto_backup(watch: Watch, directory: Path) -> dict[str, Any]:
    """Before the first write on this connection, save a full backup to ``directory``.
    Returns a dict that gets ``path`` filled in once the backup is written."""
    state: dict[str, Any] = {"path": None}

    async def hook(w: Watch, target: int, payload: bytes) -> None:
        if state["path"] is not None:
            return
        state["path"] = "pending"
        snap = await w.backup()
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"ollee-backup-{snap['created'][:19].replace(':', '')}.json"
        path.write_text(json.dumps(snap, indent=2) + "\n")
        state["path"] = str(path)

    watch.before_write(hook)
    return state


async def sync(watch: Watch, *, lat: float, lon: float, badge: int | None = None,
               normal_labels: list[str] | None = None, now: float | None = None,
               utc_offset_s: int | None = None, sunmoon_offset_min: int | None = None) -> dict[str, Any]:
    """One-shot sync: clock + timezone + location (+ badge). World time is never touched."""
    out: dict[str, Any] = {"clock": await watch.clock.set(lat=lat, lon=lon, now=now, utc_offset_s=utc_offset_s,
                                                          sunmoon_offset_min=sunmoon_offset_min)}
    if badge is not None:
        out["badge"] = await watch.weekdays.set_badge(badge, normal_labels)
    out["status"] = await watch.status()
    return out


async def sync_all(watch: Watch, *, lat: float, lon: float, forecast: list[dict[str, Any]] | None = None,
                   history_path: Path | None = None, badge: int | None = None,
                   normal_labels: list[str] | None = None, sunmoon_offset_min: int | None = None) -> dict[str, Any]:
    """What the official app does when it opens, over one connection: clock + timezone + location
    (+ badge), the weather forecast (if given) and saving the history to CSV (if a path is given;
    nothing is deleted from the watch)."""
    out = await sync(watch, lat=lat, lon=lon, badge=badge, normal_labels=normal_labels,
                     sunmoon_offset_min=sunmoon_offset_min)
    if forecast:
        out["weather"] = await watch.weather.set(forecast)
    if history_path is not None:
        out["history"] = await watch.steps.save(history_path, clear=False)
    return out


# -- restore ------------------------------------------------------------------------------
def restorable(watch: Watch | None = None) -> list[str]:
    fw = watch.firmware if watch is not None else resolve()
    return list(fw.restorable)


def _restore_payload(name: str, raw: bytes) -> bytes:
    # the alarm read lacks the playNow byte the write needs
    return alarm.apply_alarm(raw) if name == "alarm" else raw


async def restore(watch: Watch, backup: dict[str, Any], *, only: list[str] | None = None,
                  dry_run: bool = False, ignore_firmware: bool = False) -> dict[str, Any]:
    """Write back every restorable register that differs from the backup.

    The timer is never restored (quirk ``timer_slots_write_only``: a backup can't hold the slots).
    """
    if backup.get("format") != "ollee-backup/1":
        raise ValueError("not an ollee backup file")
    table = watch.firmware.restorable
    names = only or list(table)
    bad = [n for n in names if n not in table]
    if bad:
        raise ValueError(f"cannot restore: {', '.join(bad)} (restorable: {', '.join(table)})")
    fw_now = (await watch.status()).get("firmware")
    if backup.get("firmware") != fw_now and not ignore_firmware:
        raise ValueError(f"backup is from firmware {backup.get('firmware')}, watch runs {fw_now}")
    old_names = {new: old for old, new in ALIASES.items()}
    plan, results = [], {}
    for n in names:
        reg = backup["registers"].get(n) or backup["registers"].get(old_names.get(n, ""), {})
        if "raw" not in reg:
            results[n] = {"skipped": "not in backup"}
            continue
        want = bytes.fromhex(reg["raw"])
        have = await watch.read_payload(n)
        if have == want:
            results[n] = {"unchanged": True}
            continue
        payload = _restore_payload(n, want)
        plan.append(n)
        if dry_run:
            results[n] = {"would_write": payload.hex(" "), "current": have.hex(" ")}
        else:
            results[n] = await watch.write_verified(table[n].target, payload)
    return {"changed": plan, "dry_run": dry_run, "registers": results}


# kept for scripts written against 0.4
async def save_steps(watch: Watch, path: Path, *, clear: bool = False) -> dict[str, Any]:
    return await watch.steps.save(path, clear=clear)


async def set_badge(watch: Watch, count: int, normal_labels: list[str] | None = None) -> dict[str, Any]:
    return await watch.weekdays.set_badge(count, normal_labels)
