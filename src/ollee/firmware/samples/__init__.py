"""Real payloads per firmware version: test vectors and the fake watch's answers.

One module per verified firmware version. ``VERIFIED`` lists the versions that
have been checked on a real watch; ``resolve`` treats any other version as
unknown (read-only unless forced).
"""

from __future__ import annotations

from types import ModuleType

from . import fw_00_01_11

BY_VERSION: dict[str, ModuleType] = {"00.01.11": fw_00_01_11}
VERIFIED = sorted(BY_VERSION)
