"""What a firmware entry looks like: commands and quirks, each with a version range.

There are no per-version profiles that build on each other. Every Command and
Quirk says for which firmware it is valid (``since`` inclusive, ``until``
exclusive); ``resolve(version)`` picks the entries that cover a version.
When a firmware changes a command, put ``until=`` on the old entry and add a
new one with ``since=``. Commands that did not change need nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from ..protocol import RESPONSE_OFFSET
from .codecs._bytes import Decoded, decode_raw

KINDS = ("read", "write", "action", "delete", "system")
SAFETY = ("safe", "destructive", "dangerous")
CONFIDENCE = ("watch", "verified", "derived", "unknown")


@dataclass(frozen=True)
class Command:
    """One firmware command (request target; the watch answers at target + 0x20).

    name        stable id used by the API, CLI (`ollee get NAME`) and backups
    kind        read | write | action (does something, nothing to read back) |
                delete | system
    safety      safe | destructive (deletes data, needs explicit consent) |
                dangerous (never sent)
    decode      payload -> dict, for reads (and to show what a write would do)
    readback    for writes: name of the read command that shows the result
    expected    for writes: payload -> bytes the readback returns afterwards
    backup      include in `get` (all) / backup snapshots (reads only)
    restore     a backup of ``readback`` can be written back with this command
    """

    target: int
    name: str
    kind: str
    help: str
    since: str
    until: str | None = None
    safety: str = "safe"
    decode: Callable[[bytes], Decoded] = decode_raw
    readback: str | None = None
    expected: Callable[[bytes], bytes] | None = None
    readback_ignore: tuple[int, ...] = ()  # byte offsets of the read-back the firmware computes itself
    backup: bool = False
    restore: bool = False
    confidence: str = "derived"
    evidence: str = ""
    app: str = ""  # the official app's name for this command (oap_*), where it has one

    def __post_init__(self) -> None:
        assert self.kind in KINDS and self.safety in SAFETY and self.confidence in CONFIDENCE, self

    @property
    def reply_target(self) -> int:
        return self.target + RESPONSE_OFFSET

    def decoded(self, payload: bytes) -> Decoded:
        """Decode without ever raising; adds ``raw`` and ``confidence``."""
        try:
            out = self.decode(payload)
        except Exception as e:  # noqa: BLE001 - never crash on odd firmware
            out = {"warnings": [f"decode failed: {e}"]}
        out["raw"] = payload.hex(" ")
        out["confidence"] = self.confidence
        return out


@dataclass(frozen=True)
class Quirk:
    """Firmware behaviour that breaks the plain send -> reply -> read-back pattern.

    ``id`` is what the code checks (``firmware.has_quirk(id)``) and the anchor of its
    write-up in docs/quirks.md (generated from this table). ``tracker`` is the URL of
    the issue about a better fix, once filed.
    """

    id: str
    title: str
    since: str
    until: str | None = None
    commands: tuple[str, ...] = ()
    kind: str = "workaround"  # workaround | limitation | decoding
    seen: str = ""
    workaround: str = ""
    better: str = ""
    tracker: str = ""
    extra: dict[str, Any] = field(default_factory=dict)
