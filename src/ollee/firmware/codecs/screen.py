"""0x29 write: the pairing screen (the official app's oap_set_pair_code_req; firmware 00.01.11,
handler 0x08010560). The app shows a pair code on the watch while pairing, then the greeting.

3 bytes [a, b, mode]; the watch only acks (0x49), nothing is saved:
- mode 1: go to the clock face (face 4) (0x0801b828)
- mode 2: "hello" greeting on face 2: h, he, hel, hell, hello with a rising
  C7-E7-G7-G7-C8 chime (0x0801b838 -> 0x0801b858, tones via 0x0800bed8)
- other modes: face 2 shows the number (a << 8 | b) as "  NN  " with the label "PC"
  (0x0801b7e4 / 0x0801b6c0)
Any button on face 2 goes back to the clock face (0x0801b7b8).
"""

from __future__ import annotations

MODES = {"number": 0, "clock": 1, "hello": 2}
MAX_NUMBER = 99  # "  %02d  " in a 7-character field: two digits display cleanly


def encode_screen(mode: str, number: int = 0) -> bytes:
    if mode not in MODES:
        raise ValueError(f"screen mode must be one of {list(MODES)}")
    if mode == "number" and not 0 <= number <= MAX_NUMBER:
        raise ValueError(f"number must be 0-{MAX_NUMBER}")
    n = number if mode == "number" else 0
    return bytes([n >> 8, n & 0xFF, MODES[mode]])


def decode_screen(p: bytes) -> dict:
    if len(p) < 3:
        return {"warnings": [f"expected 3 bytes, got {len(p)}"]}
    mode = {v: k for k, v in MODES.items()}.get(p[2], "number")
    return {"mode": mode, **({"number": p[0] << 8 | p[1]} if mode == "number" else {})}
