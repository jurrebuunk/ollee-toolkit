"""tools/compare_firmware.py on the images from the APK (skipped when they aren't on disk)."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
IMAGES = sorted((ROOT / "research" / "ollee-re").glob("OW-FW-APP_HW_*_FW_00.01.11.bin"))

pytestmark = pytest.mark.skipif(len(IMAGES) < 2 or importlib.util.find_spec("capstone") is None,
                                reason="needs the firmware images (gitignored) and capstone")


def test_all_hardware_variants_have_identical_handlers():
    spec = importlib.util.spec_from_file_location("compare_firmware", ROOT / "tools" / "compare_firmware.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    res = mod.compare(IMAGES, 0x08007000)
    assert len(res["targets"]) == 29 and res["changed"] == []
    v105 = next(n for n in res["images"] if "01.05.00" in n)
    assert res["targets"][0x25 - 0x20]["images"][v105]["handler"] == "0x0800fa98"  # matches docs/firmware.md
