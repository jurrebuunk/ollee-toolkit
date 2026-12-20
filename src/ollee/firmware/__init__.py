"""Firmware knowledge: which commands and quirks each firmware version has.

    from ollee.firmware import resolve
    fw = resolve("01.05.0000.01.11")      # what the watch reports in 0x2A
    fw.command("alarm"), fw.has_quirk("config_stale_readback")

Layout:
  version.py   FirmwareVersion parsing / comparison
  spec.py      Command and Quirk (each with since / until)
  commands.py  every command, one flat table
  quirks.py    every quirk, one flat table
  codecs/      byte layouts, one module per feature (all versions of a format side by side)
  samples/     real payloads per verified version (tests + fake watch)
  resolver.py  version -> Firmware (the entries that apply)
"""

from .resolver import Firmware, latest_verified, resolve
from .spec import Command, Quirk
from .version import FirmwareVersion

__all__ = ["Command", "Firmware", "FirmwareVersion", "Quirk", "latest_verified", "resolve"]
