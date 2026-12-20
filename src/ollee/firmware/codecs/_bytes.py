"""Byte helpers shared by the codecs.

A codec module owns one watch feature's byte layouts: ``decode_*`` turns a
payload into a plain dict (this dict is also the CLI's --json output, so its
keys are a contract), ``encode_*`` / ``apply_*`` build write payloads, and
``expected_readback`` says what the matching read returns after a write.
Decoders may raise; ``Command.decode`` turns that into ``warnings`` so an
odd firmware shows up instead of crashing the tool.

When a later firmware changes a layout, add the new functions next to the old
ones in the same module (e.g. ``decode_alarm_v2``) and point a new Command
entry with ``since=`` at them; see firmware/commands.py.
"""

from __future__ import annotations

from typing import Any

Decoded = dict[str, Any]


def be(b: bytes) -> int:
    return int.from_bytes(b, "big")


def be_signed(b: bytes) -> int:
    return int.from_bytes(b, "big", signed=True)


def too_short(p: bytes, n: int, exact: bool = False) -> Decoded | None:
    """Return a warning dict if ``p`` is shorter than ``n`` (or not exactly ``n``)."""
    if (len(p) != n) if exact else (len(p) < n):
        return {"warnings": [f"expected {'' if exact else '>= '}{n} bytes, got {len(p)}"]}
    return None


def decode_raw(p: bytes) -> Decoded:
    """For commands whose payload meaning is unknown: raw bytes only."""
    return {}
