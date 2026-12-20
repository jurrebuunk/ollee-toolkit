"""Compare the BLE command handlers of two (or more) Ollee firmware images.

    pip install 'ollee[re]'        # capstone
    python tools/compare_firmware.py OLD.bin NEW.bin [MORE.bin ...] [--base 0x08007000] [--json]

Images come from the official app: assets/flutter_assets/assets/firmware/*.bin in the APK.
For each image it finds the command dispatcher (``target - 0x20``, ``cmp #0x1c``, then a
jump table), follows every case to its handler, and fingerprints the handler's code with
addresses masked out (so code that only moved compares equal). Small constants are kept:
that is where payload lengths and field offsets live.

Output per target: same / changed / missing, plus the payload-length checks seen in each
handler. "changed" means: look at that handler before trusting the old Command entry
for the new firmware (see src/ollee/firmware/commands.py for how to add a version range).
Read-only: never touches a watch.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

DISPATCH_SIG = bytes.fromhex("203b1c2b")  # subs r3, #0x20 ; cmp r3, #0x1c
JUMP_LDR = bytes.fromhex("52f823f0")  # ldr.w pc, [r2, r3, lsl #2]
FIRST, COUNT = 0x20, 0x1D  # targets 0x20..0x3C
_ADDR = re.compile(r"#0x[0-9a-f]{5,}")
_PCREL = re.compile(r"\[pc, #[^\]]+\]")


def _capstone():
    try:
        import capstone
    except ImportError:
        sys.exit("capstone is missing: pip install 'ollee[re]'")
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
    return md


class Image:
    def __init__(self, path: Path, base: int) -> None:
        self.path, self.base, self.data = path, base, path.read_bytes()
        self.md = _capstone()

    def at(self, addr: int, n: int) -> bytes:
        o = addr - self.base
        return self.data[o : o + n]

    def disasm(self, addr: int, limit: int = 0x600):
        return self.md.disasm(self.at(addr, limit), addr)

    def find_table(self) -> int:
        """Address of the 29-entry jump table after the dispatcher's computed jump."""
        hits = []
        start = 0
        while (i := self.data.find(DISPATCH_SIG, start)) >= 0:
            j = self.data.find(JUMP_LDR, i, i + 24)
            if j >= 0:
                hits.append((j + 4 + 3) & ~3)
            start = i + 1
        if len(hits) != 1:
            raise SystemExit(f"{self.path.name}: expected one dispatcher, found {len(hits)}")
        return self.base + hits[0]

    def handlers(self) -> dict[int, int | None]:
        """target -> handler address (None when the case only builds an error reply)."""
        table = self.find_table()
        out: dict[int, int | None] = {}
        for k in range(COUNT):
            stub = struct.unpack("<I", self.at(table + 4 * k, 4))[0] & ~1
            handler = None
            for ins in self.disasm(stub, 0x20):
                if ins.mnemonic == "bl":
                    handler = int(ins.op_str.lstrip("#"), 16)
                    break
                if ins.mnemonic.startswith("b") and ins.mnemonic not in ("bl", "blx", "bic", "bics"):
                    break
            out[FIRST + k] = handler
        return out

    def fingerprint(self, addr: int) -> dict:
        """Normalised code of one function (until its first return)."""
        norm, consts = [], set()
        for ins in self.disasm(addr):
            ops = _PCREL.sub("[pc, OFF]", _ADDR.sub("ADDR", ins.op_str))
            if ins.mnemonic in ("bl", "b", "b.w", "beq", "bne", "bhi", "bls", "bcc", "bcs", "blo", "bhs") \
                    or ins.mnemonic.startswith(("b.", "cb")):
                ops = "TGT"
            norm.append(f"{ins.mnemonic} {ops}")
            if ins.mnemonic.startswith("cmp") and (m := re.search(r"#(0x[0-9a-f]+|\d+)$", ins.op_str)):
                consts.add(int(m.group(1), 0))
            if (ins.mnemonic.startswith("pop") and "pc" in ins.op_str) or (ins.mnemonic == "bx" and ins.op_str == "lr"):
                break
        text = "\n".join(norm)
        return {"hash": hashlib.sha1(text.encode()).hexdigest()[:12], "instructions": len(norm),
                "compares": sorted(consts)}


def compare(paths: list[Path], base: int) -> dict:
    images = [Image(p, base) for p in paths]
    found = {img.path.name: img.handlers() for img in images}
    rows = []
    for t in range(FIRST, FIRST + COUNT):
        per = {}
        for img in images:
            h = found[img.path.name][t]
            per[img.path.name] = None if h is None else {"handler": f"0x{h:08x}", **img.fingerprint(h)}
        hashes = {v["hash"] if v else None for v in per.values()}
        status = "missing" if None in hashes and len(hashes) > 1 else ("same" if len(hashes) == 1 else "changed")
        rows.append({"target": f"0x{t:02X}", "status": status, "images": per})
    return {"images": [p.name for p in paths], "targets": rows,
            "changed": [r["target"] for r in rows if r["status"] != "same"]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--base", type=lambda s: int(s, 0), default=0x08007000, help="load address (app image)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if len(a.images) < 2:
        ap.error("give at least two images")
    res = compare(a.images, a.base)
    if a.json:
        print(json.dumps(res, indent=2))
        return 0
    names = res["images"]
    print("target  status   " + "  ".join(f"{n[:28]:28}" for n in names))
    for r in res["targets"]:
        cells = []
        for n in names:
            v = r["images"][n]
            cells.append(f"{'-' if v is None else v['handler'] + ' ' + v['hash']:28}")
        print(f"{r['target']:7} {r['status']:8} " + "  ".join(cells))
    print(f"\n{len(res['changed'])} of {len(res['targets'])} handlers differ: {', '.join(res['changed']) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
