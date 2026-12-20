"""0x37 -> 0x57 read, 0x36 write: which faces are shown, favorite and order."""

from __future__ import annotations

from ._bytes import Decoded

HEADER_LEN, RECORD_LEN = 6, 6
# record: [ID, 01, HIDDEN, 01, STARRED, SLOT] (openOllee, fw 00.01.11).
IDX_ID, IDX_HIDDEN, IDX_STARRED, IDX_SLOT = 0, 2, 4, 5

FACE_NAMES = {
    0x05: "alarm",
    0x06: "world_time",
    0x07: "stopwatch",
    0x08: "set_clock",
    0x09: "timer",
    0x0A: "steps",
    0x0B: "temperature",
    0x0C: "heart_rate",
    0x0D: "counter",
    0x0E: "flashlight",
    0x0F: "ping",
    0x10: "blackjack",
    0x11: "sun_moon",
    0x12: "poker",
    0x13: "multi_alarm",
    0x14: "weather",
    0x15: "databank",
}


def decode_faces(p: bytes) -> Decoded:
    # HIDDEN 00 = shown; confirmed on the user's watch (all faces on, all 00).
    # The older FreeOllee capture (2026-05-31) read this byte with the opposite meaning.
    header, body = p[:HEADER_LEN], p[HEADER_LEN:]
    faces = []
    for i in range(0, len(body) - len(body) % RECORD_LEN, RECORD_LEN):
        rec = body[i : i + RECORD_LEN]
        fid = rec[IDX_ID]
        faces.append(
            {
                "id": fid,
                "name": FACE_NAMES.get(fid, f"unknown_0x{fid:02x}"),
                "enabled": rec[IDX_HIDDEN] == 0,
                "favorite": rec[IDX_STARRED] != 0,
                "slot": rec[IDX_SLOT],
                "raw": rec.hex(" "),
            }
        )
    faces.sort(key=lambda f: (f["slot"], f["id"]))
    out: Decoded = {"header": header.hex(" "), "faces": faces}
    if len(body) % RECORD_LEN:
        out["warnings"] = [f"{len(body) % RECORD_LEN} trailing bytes"]
    return out


def face_id(name: str) -> int:
    n = name.strip().lower().replace("-", "_")
    for fid, fname in FACE_NAMES.items():
        if fname == n:
            return fid
    try:
        return int(n, 0)
    except ValueError:
        raise ValueError(f"unknown face {name!r} (known: {', '.join(FACE_NAMES.values())})") from None


def apply_faces(
    raw: bytes,
    *,
    show: list[str] = (),
    hide: list[str] = (),
    favorite: str | None = None,
    order: list[str] = (),
) -> bytes:
    """Read-modify-write of the faces table. ``favorite='none'`` clears the star.
    ``order`` moves the named faces to the front in that order; the rest keep
    their relative order. Unknown face records and the header are kept as-is.
    """
    if len(raw) < HEADER_LEN + RECORD_LEN or (len(raw) - HEADER_LEN) % RECORD_LEN:
        raise ValueError(f"unexpected faces read-back ({len(raw)} bytes), refusing to write")
    header = raw[:HEADER_LEN]
    recs = [bytearray(raw[i : i + RECORD_LEN]) for i in range(HEADER_LEN, len(raw), RECORD_LEN)]
    by_id = {r[IDX_ID]: r for r in recs}

    def rec(name: str) -> bytearray:
        fid = face_id(name)
        if fid not in by_id:
            raise ValueError(f"face {name!r} is not on this watch")
        return by_id[fid]

    for n in show:
        rec(n)[IDX_HIDDEN] = 0
    for n in hide:
        rec(n)[IDX_HIDDEN] = 1
    if favorite is not None:
        target = None if favorite.lower() == "none" else rec(favorite)
        for r in recs:
            r[IDX_STARRED] = 1 if r is target else 0
    if order:
        front = [rec(n) for n in order]
        if len({id(r) for r in front}) != len(front):
            raise ValueError("a face appears twice in --order")
        rest = sorted((r for r in recs if all(r is not f for f in front)), key=lambda r: r[IDX_SLOT])
        for slot, r in enumerate(front + rest, 1):
            r[IDX_SLOT] = slot
    return bytes(header) + b"".join(bytes(r) for r in recs)


def expected_readback(payload: bytes) -> bytes:
    return payload
