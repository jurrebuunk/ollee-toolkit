"""Pick the commands and quirks that apply to one firmware version."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..errors import Unsupported
from . import samples
from .commands import ALIASES, COMMANDS, SAFETY_REASON
from .quirks import QUIRKS
from .spec import Command, Quirk
from .version import FirmwareVersion, hardware_of, in_range


@dataclass
class Firmware:
    """Everything the library knows about one firmware version.

    ``known`` is False for a version nobody has checked; the session then
    allows reads but refuses writes unless told to go ahead anyway.
    """

    version: FirmwareVersion
    reported: str | None
    known: bool
    commands: dict[str, Command] = field(default_factory=dict)
    quirks: dict[str, Quirk] = field(default_factory=dict)

    @property
    def hardware(self) -> str | None:
        return hardware_of(self.reported) if self.reported else None

    def has(self, name: str) -> bool:
        return ALIASES.get(name, name) in self.commands

    def command(self, name: str) -> Command:
        try:
            return self.commands[ALIASES.get(name, name)]
        except KeyError:
            raise Unsupported(f"firmware {self.version} has no '{name}' command") from None

    def has_quirk(self, quirk_id: str) -> bool:
        return quirk_id in self.quirks

    def by_target(self, target: int) -> Command | None:
        """Command for a request target, or a read whose reply target this is."""
        for c in self.commands.values():
            if c.target == target:
                return c
        for c in self.commands.values():
            if c.kind == "read" and c.reply_target == target:
                return c
        return None

    @property
    def reads(self) -> dict[str, Command]:
        """Reads that are safe to repeat: what `get` and backups use, in table order."""
        return {n: c for n, c in self.commands.items() if c.kind == "read" and c.backup}

    @property
    def writes(self) -> dict[int, Command]:
        """Write target -> write command (each has a ``readback`` read)."""
        return {c.target: c for c in self.commands.values() if c.kind == "write"}

    @property
    def restorable(self) -> dict[str, Command]:
        """Read name -> the write that restores it from a backup."""
        return {c.readback: c for c in self.commands.values() if c.restore and c.readback}

    @property
    def dangerous(self) -> dict[int, str]:
        return {c.target: SAFETY_REASON.get(c.name, c.help) for c in self.commands.values()
                if c.safety == "dangerous"}

    @property
    def destructive(self) -> dict[int, str]:
        return {c.target: SAFETY_REASON.get(c.name, c.help) for c in self.commands.values()
                if c.safety == "destructive"}

    def describe(self) -> dict:
        return {"firmware": str(self.version), "reported": self.reported, "hardware": self.hardware,
                "known": self.known, "commands": len(self.commands), "quirks": sorted(self.quirks)}


def latest_verified() -> FirmwareVersion:
    return max(FirmwareVersion.parse(v) for v in samples.VERIFIED)


def resolve(version: str | FirmwareVersion | None = None) -> Firmware:
    """Commands and quirks for ``version`` (a short ``00.01.11`` or the full string
    the watch reports). ``None`` = the newest verified version. A version older
    than every entry gets the oldest verified set, still marked unknown.
    """
    reported = version if isinstance(version, str) else None
    v = latest_verified() if version is None else FirmwareVersion.parse(version)
    known = str(v) in samples.VERIFIED
    oldest = min(FirmwareVersion.parse(c.since) for c in COMMANDS)
    eff = v if v >= oldest else oldest
    cmds: dict[str, Command] = {}
    for c in COMMANDS:
        if in_range(eff, c.since, c.until):
            if c.name in cmds:
                raise ValueError(f"two '{c.name}' entries cover firmware {eff}: fix their since/until")
            cmds[c.name] = c
    quirks = {q.id: q for q in QUIRKS if in_range(eff, q.since, q.until)}
    return Firmware(version=v, reported=reported, known=known, commands=cmds, quirks=quirks)
