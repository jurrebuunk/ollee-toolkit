"""Draw the README status overview (docs/status.svg) from the code and docs/status.toml.

    python tools/gen_status.py           # write docs/status.svg
    python tools/gen_status.py --check   # exit 1 if it is out of date

Normally run through tools/gen_docs.py. Sections:
  - firmware commands      src/ollee/firmware/commands.py (Command.confidence)
  - settings bits          src/ollee/firmware/codecs/config.py (NAMED_BITS, BIT_NOTES)
  - history record types   src/ollee/firmware/codecs/activity.py (KINDS)
  - quirks                 src/ollee/firmware/quirks.py
  - settings fields, faces docs/status.toml (hand-maintained)
  - official app parity    docs/FEATURES.md (status column)
"""

from __future__ import annotations

import re
import sys

try:
    import tomllib
except ImportError:  # Python 3.10
    import tomli as tomllib  # pip install tomli
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))  # this checkout, not an installed copy

from ollee.firmware import commands, quirks, samples  # noqa: E402
from ollee.firmware.codecs import activity, config  # noqa: E402

OUT = ROOT / "docs" / "status.svg"
STATES = {  # fill, label
    "done": ("#2ea043", "implemented"),
    "known": ("#1f6feb", "understood, not exposed"),
    "partial": ("#d29922", "partly understood"),
    "open": ("#6e7681", "open"),
    "none": ("#30363d", "nothing to do / unused"),
}
W, PAD, TILE_W, TILE_H, GAP = 960, 16, 113, 22, 4
COLS = (W - 2 * PAD + GAP) // (TILE_W + GAP)


# -- data ---------------------------------------------------------------------------------
def command_items() -> list[tuple[str, str, str]]:
    out = []
    for c in sorted(commands.COMMANDS, key=lambda c: c.target):
        state = "open" if c.confidence == "unknown" else "done"
        out.append((f"{c.target:02X} {c.name}", state, f"0x{c.target:02X} {c.name}: {c.help}"))
    return out


def bit_items() -> list[tuple[str, str, str]]:
    named = {b: n for n, b in config.NAMED_BITS.items()}
    named.update({config.BIT_AUTOSLEEP: "autosleep", config.BIT_BLE_ALWAYS_ON_PROBABLY: "ble_always_on",
                  7: "light (1/3)", 8: "light (2/3)", 9: "light (3/3)"})
    out = []
    for bit in range(32):
        note = config.BIT_NOTES.get(bit)
        if bit in named:
            state, label = "done", named[bit]
        elif note is None:
            state, label = "open", "?"
        elif "no code reads" in note:
            state, label = "none", "unused"
        elif "open" in note:
            state, label = "partial", note.split(":")[0].split(" (")[0]
        else:
            state, label = "known", note.split(":")[0].split(" (")[0]
        out.append((f"{bit:02d} {label}", state, f"bit {bit}: {note or 'unknown'}"))
    return out


def history_items() -> list[tuple[str, str, str]]:
    return [(f"{t} {k}", "done", f"history record type {t}: {k}") for t, k in sorted(activity.KINDS.items())]


def quirk_items() -> list[tuple[str, str, str]]:
    return [(q.id.replace("_", " "), "done", f"{q.title} ({q.kind})") for q in quirks.QUIRKS]


def toml_sections() -> list[tuple[str, list[tuple[str, str, str]]]]:
    data = tomllib.loads((ROOT / "docs" / "status.toml").read_text())
    out = []
    for sec in data.get("section", []):
        items = []
        for it in sec["items"]:
            if it["state"] not in STATES:
                raise SystemExit(f"docs/status.toml: unknown state {it['state']!r} for {it['name']!r}")
            items.append((it["name"], it["state"], it.get("note", it["name"])))
        out.append((sec["title"], items))
    return out


def feature_items() -> list[tuple[str, str, str]]:
    """Rows of docs/FEATURES.md; rows marked '(not in app)' are toolkit extras and left out."""
    emoji = {"✅": "done", "🟡": "partial", "🔜": "open", "❓": "open", "🚫": "none"}
    out = []
    for line in (ROOT / "docs" / "FEATURES.md").read_text().splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) < 4 or not cells[2] or cells[1] in ("Official app feature", "---") or cells[1].startswith("-"):
            continue
        if "not in app" in cells[2]:
            continue
        state = next((v for k, v in emoji.items() if cells[2].startswith(k)), None)
        if state:
            name = re.sub(r"\s+", " ", cells[1])
            out.append((name, state, f"{name}: {cells[2]}"))
    return out


# -- drawing --------------------------------------------------------------------------------
def summary(items) -> str:
    n = len(items)
    counted = [i for i in items if i[1] != "none"] or items
    done = sum(1 for i in counted if i[1] == "done")
    known = sum(1 for i in counted if i[1] in ("done", "known"))
    pct = 100 * known / len(counted) if counted else 100
    return f"{pct:.0f}% understood · {done}/{len(counted)} implemented" + (f" · {n - len(counted)} unused" if n != len(counted) else "")


def badge(x: int, y: int, label: str, value: str, color: str) -> tuple[str, int]:
    lw, vw = 7 * len(label) + 12, 7 * len(value) + 12
    svg = (f'<rect x="{x}" y="{y}" width="{lw}" height="20" fill="#3d444d"/>'
           f'<rect x="{x + lw}" y="{y}" width="{vw}" height="20" fill="{color}"/>'
           f'<text x="{x + 6}" y="{y + 14}" class="b">{escape(label)}</text>'
           f'<text x="{x + lw + 6}" y="{y + 14}" class="b">{escape(value)}</text>')
    return svg, lw + vw


def render(sections: list[tuple[str, list]], badges: list[tuple[str, str, str]]) -> str:
    parts, y = [], PAD
    parts.append(f'<text x="{PAD}" y="{y + 18}" class="h1">Ollee Watch firmware {escape(samples.VERIFIED[-1])}: '
                 f'reverse engineering status</text>')
    y += 34
    x = PAD
    for label, value, color in badges:
        svg, w = badge(x, y, label, value, color)
        if x + w > W - PAD:
            x, y = PAD, y + 26
            svg, w = badge(x, y, label, value, color)
        parts.append(svg)
        x += w + 8
    y += 34
    for title, items in sections:
        parts.append(f'<text x="{PAD}" y="{y + 14}" class="h2">{escape(title)}: '
                     f'<tspan class="s">{escape(summary(items))}</tspan></text>')
        y += 22
        for i, (name, state, tip) in enumerate(items):
            col, row = i % COLS, i // COLS
            tx, ty = PAD + col * (TILE_W + GAP), y + row * (TILE_H + GAP)
            fill = STATES[state][0]
            short = name if len(name) <= 17 else name[:16] + "…"
            parts.append(f'<g><title>{escape(tip)}</title><rect x="{tx}" y="{ty}" width="{TILE_W}" '
                         f'height="{TILE_H}" rx="2" fill="{fill}"/><text x="{tx + 5}" y="{ty + 15}" '
                         f'class="t">{escape(short)}</text></g>')
        y += ((len(items) + COLS - 1) // COLS) * (TILE_H + GAP) + 14
    x = PAD
    for state, (fill, label) in STATES.items():
        parts.append(f'<rect x="{x}" y="{y}" width="14" height="14" rx="2" fill="{fill}"/>'
                     f'<text x="{x + 20}" y="{y + 12}" class="l">{escape(label)}</text>')
        x += 30 + 7 * len(label)
    y += 14 + PAD
    style = ("<style>text{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif}"
             ".h1{font-size:18px;font-weight:600;fill:#e6edf3}.h2{font-size:13px;font-weight:600;fill:#e6edf3}"
             ".s{font-weight:400;fill:#9198a1}.t{font-size:11px;fill:#fff}.b{font-size:11px;fill:#fff}"
             ".l{font-size:12px;fill:#9198a1}</style>")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{y}" viewBox="0 0 {W} {y}" '
            f'role="img" aria-label="Ollee firmware reverse engineering status">{style}'
            f'<rect width="{W}" height="{y}" rx="6" fill="#0d1117"/>' + "".join(parts) + "</svg>\n")


def build() -> str:
    cmd, bits, hist, qk = command_items(), bit_items(), history_items(), quirk_items()
    manual = toml_sections()
    feats = feature_items()
    sections = [("Firmware commands (0x20-0x3C)", cmd), ("Settings bits (config +0x44)", bits),
                *manual, ("History record types (0x28)", hist), ("Firmware quirks (handled)", qk),
                ("Official app features", feats)]

    def frac(items, states=("done",)):
        counted = [i for i in items if i[1] != "none"]
        return f"{sum(1 for i in counted if i[1] in states)}/{len(counted)}"

    understood = ("done", "known")
    badges = [
        ("firmware", ", ".join(samples.VERIFIED), "#8957e5"),
        ("commands", frac(cmd, understood), "#2ea043"),
        ("settings bits", frac(bits, understood), "#2ea043" if frac(bits, understood).split("/")[0] ==
         frac(bits, understood).split("/")[1] else "#d29922"),
        ("faces", frac(manual[1][1], understood) if len(manual) > 1 else "-", "#2ea043"),
        ("app features", frac(feats), "#d29922"),
        ("quirks handled", f"{len(qk)}/{len(qk)}", "#2ea043"),
    ]
    return render(sections, badges)


def main(argv: list[str]) -> int:
    svg = build()
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text() != svg:
            print("out of date: docs/status.svg (run python tools/gen_docs.py)")
            return 1
        return 0
    OUT.write_text(svg)
    print("wrote docs/status.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
