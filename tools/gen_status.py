"""Coverage grids for the README: one tile per command, settings bit, field, face, history type, app
feature and quirk, coloured by state. No percentages. Run through tools/gen_docs.py.

Sources: the firmware tables in src/ollee/firmware/ (commands, settings bits, history types, quirks)
and docs/status.toml (settings fields, faces, official app features, Forge).
"""

from __future__ import annotations

import hashlib
import sys

try:
    import tomllib
except ImportError:  # Python 3.10
    import tomli as tomllib
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))  # this checkout, not an installed copy

from ollee.firmware import commands, quirks  # noqa: E402
from ollee.firmware.codecs import activity, config  # noqa: E402

OUT_DIR = ROOT / "docs" / "status"
STATES = {  # fill, legend
    "done": ("#2ea043", "🟩 supported"),
    "known": ("#1f6feb", "🟦 understood, not exposed"),
    "partial": ("#d29922", "🟨 partly understood"),
    "open": ("#6e7681", "⬜ open"),
    "none": ("#30363d", "⬛ nothing to do"),
    "q_limitation": ("#b62324", "🟥 firmware limit"),
    "q_workaround": ("#da3633", "🟥 needs a workaround"),
    "q_decoding": ("#bd561d", "🟧 odd encoding"),
}
W, PAD, TILE_W, TILE_H, GAP = 908, 16, 84, 20, 4
COLS = (W - 2 * PAD + GAP) // (TILE_W + GAP)
BIT_LABELS = {0: "motion", 1: "face timeout", 2: "temp log", 3: "gestures", 4: "mute", 5: "goal chime",
              6: "auto-sleep", 7: "light 1/3", 8: "light 2/3", 9: "light 3/3", 10: "HR tilt",
              11: "face anim", 12: "hold for home", 13: "BLE on", 14: "counter log", 15: "stopwatch log",
              16: "tilt light", 17: "BT chime", 19: "step accuracy", 20: "alarm light", 21: "BT triple tap",
              22: "fav glance", 23: "flip snooze", 24: "night mode", 26: "disco light", 27: "screensaver"}

Item = tuple[str, str, str]  # label, state, tooltip


def command_items() -> list[Item]:
    return [(f"{c.target:02X} {c.name.replace('set_', '').replace('enter_', '').replace('_', ' ')}",
             "open" if c.confidence == "unknown" else "done", f"0x{c.target:02X} {c.name}: {c.help}")
            for c in sorted(commands.COMMANDS, key=lambda c: c.target)]


def bit_items() -> list[Item]:
    named = set(config.NAMED_BITS.values()) | {7, 8, 9}
    out = []
    for bit in range(32):
        note = config.BIT_NOTES.get(bit)
        state = ("done" if bit in named else "open" if note is None
                 else "none" if "no code reads" in note else "known")
        out.append((f"{bit} {BIT_LABELS.get(bit, 'unused')}", state, f"bit {bit}: {note or 'unknown'}"))
    return out


def history_items() -> list[Item]:
    return [(f"{t} {k.replace('_', ' ')}", "done", f"history record type {t}: {k}")
            for t, k in sorted(activity.KINDS.items())]


def quirk_items() -> list[Item]:
    return [(q.id.replace("_", " "), f"q_{q.kind}", f"{q.title} ({q.kind})") for q in quirks.QUIRKS]


def toml_sections() -> list[tuple[str, list[Item]]]:
    data = tomllib.loads((ROOT / "docs" / "status.toml").read_text())
    out = []
    for sec in data.get("section", []):
        for it in sec["items"]:
            if it["state"] not in STATES:
                raise SystemExit(f"docs/status.toml: unknown state {it['state']!r} for {it['name']!r}")
        out.append((sec["title"], [(it["name"], it["state"], it.get("note", it["name"])) for it in sec["items"]]))
    return out


def fit(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text.rstrip(",:;")
    cut = text[:max_chars]
    for sep in (" ", "_", "/", "("):
        i = cut.rfind(sep)
        if i >= max_chars // 2:
            return cut[:i].rstrip(" _/(,:;")
    return cut[: max_chars - 1] + "…"


def grid_svg(items: list[Item]) -> str:
    """Tiles only; all other text is in the README so it renders at normal size."""
    rows = (len(items) + COLS - 1) // COLS
    w = 2 * 4 + COLS * TILE_W + (COLS - 1) * GAP
    h = 2 * 4 + rows * TILE_H + (rows - 1) * GAP
    parts = []
    for i, (name, state, tip) in enumerate(items):
        tx, ty = 4 + (i % COLS) * (TILE_W + GAP), 4 + (i // COLS) * (TILE_H + GAP)
        parts.append(f'<g><title>{escape(tip)}</title><rect x="{tx}" y="{ty}" width="{TILE_W}" height="{TILE_H}" '
                     f'rx="3" fill="{STATES[state][0]}"/><text x="{tx + 5}" y="{ty + 14}" class="t">'
                     f'{escape(fit(name, 14))}</text></g>')
    style = ("<style>.t{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;font-size:10px;"
             "fill:#fff}</style>")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img">{style}<rect width="{w}" height="{h}" rx="5" fill="#0d1117"/>' + "".join(parts) + "</svg>\n")


def slug(title: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "-", title.lower().split("(")[0]).strip("-")


def build() -> tuple[dict[Path, str], str]:
    manual = toml_sections()
    forge = [m for m in manual if m[0].startswith("Forge")]
    manual = [m for m in manual if not m[0].startswith("Forge")]
    sections = [("Firmware commands", command_items()), ("Settings bits", bit_items()), *manual,
                ("History record types", history_items()), *forge, ("Firmware quirks", quirk_items())]
    files: dict[Path, str] = {}
    md: list[str] = []
    for title, items in sections:
        path = OUT_DIR / f"{slug(title)}.svg"
        files[path] = grid_svg(items)
        ver = hashlib.sha1(files[path].encode()).hexdigest()[:8]
        md += [f"**{title}**", "", f"![{title}](docs/status/{path.name}?v={ver})", ""]
    used = {s for _, items in sections for _, s, _ in items}
    md.append(" · ".join(label for k, (_, label) in STATES.items() if k in used))
    return files, "\n".join(md)


BEGIN, END = "<!-- status:begin (generated by tools/gen_docs.py) -->", "<!-- status:end -->"


def readme_with_status(readme: str) -> tuple[str, dict[Path, str]]:
    files, md = build()
    if BEGIN not in readme:
        raise SystemExit(f"README.md has no {BEGIN} marker")
    a, b = readme.index(BEGIN) + len(BEGIN), readme.index(END)
    return readme[:a] + "\n" + md + "\n" + readme[b:], files
