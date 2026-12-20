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
# quirks are a cost: each one is firmware behaviour the toolkit has to work around
QUIRK_STATES = {
    "q_limitation": ("#b62324", "quirk: firmware limit (can't be fixed)"),
    "q_workaround": ("#da3633", "quirk: needs a workaround"),
    "q_decoding": ("#bd561d", "quirk: odd encoding"),
}
ALL_STATES = {**STATES, **QUIRK_STATES}
# how much each tile counts towards the completion estimate
SCORE = {"done": 1.0, "known": 0.7, "partial": 0.4, "open": 0.0}
# how much each area matters for the goal (a complete, safe interface to the firmware)
WEIGHT = {"Firmware commands": 3, "Settings bits": 2, "Settings fields": 2, "Watch faces": 1,
          "History record types": 1, "Official app features": 3, "Forge support": 3}
W, PAD, TILE_W, TILE_H, GAP = 908, 16, 84, 20, 4
COLS = (W - 2 * PAD + GAP) // (TILE_W + GAP)


# -- data ---------------------------------------------------------------------------------
def command_items() -> list[tuple[str, str, str]]:
    out = []
    for c in sorted(commands.COMMANDS, key=lambda c: c.target):
        state = "open" if c.confidence == "unknown" else "done"
        short = c.name.replace("set_", "").replace("enter_", "").replace("_", " ")
        out.append((f"{c.target:02X} {short}", state, f"0x{c.target:02X} {c.name}: {c.help}"))
    return out


BIT_LABELS = {0: "motion", 1: "auto return", 2: "temp log", 3: "motion opt", 4: "mute", 5: "goal sound",
              6: "auto-sleep", 7: "light 1/3", 8: "light 2/3", 9: "light 3/3", 10: "HR setting",
              11: "face anim", 12: "go to clock", 13: "BLE on", 14: "counter log", 15: "stopwatch log",
              16: "lift light", 17: "sync beep", 19: "step correct", 20: "flash alarm", 21: "motion opt",
              22: "double flick", 23: "alarm motion", 24: "night mode", 26: "random colour", 27: "clock flag"}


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
        out.append((f"{bit} {BIT_LABELS.get(bit, label.replace('_', ' '))}", state, f"bit {bit}: {note or 'unknown'}"))
    return out


def history_items() -> list[tuple[str, str, str]]:
    return [(f"{t} {k.replace('_', ' ')}", "done", f"history record type {t}: {k}")
            for t, k in sorted(activity.KINDS.items())]


def quirk_items() -> list[tuple[str, str, str]]:
    return [(q.id.replace("_", " "), f"q_{q.kind}", f"{q.title} ({q.kind})") for q in quirks.QUIRKS]


def toml_data() -> dict:
    return tomllib.loads((ROOT / "docs" / "status.toml").read_text())


def toml_sections() -> list[tuple[str, list[tuple[str, str, str]]]]:
    data = toml_data()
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
            name = re.sub(r"\s+", " ", re.sub(r"[\"`()]|\(.*?\)", "", cells[1])).strip()
            name = name.replace("Forge: ", "Forge ")
            out.append((name, state, f"{name}: {cells[2]}"))
    return out


# -- drawing --------------------------------------------------------------------------------
def score(items) -> float | None:
    counted = [i for i in items if i[1] in SCORE]
    return sum(SCORE[i[1]] for i in counted) / len(counted) if counted else None


def overall(sections) -> float:
    total = weight = 0.0
    for title, items in sections:
        w = next((v for k, v in WEIGHT.items() if title.startswith(k)), 0)
        sc = score(items)
        if w and sc is not None:
            total, weight = total + w * sc, weight + w
    return 100 * total / weight if weight else 0.0


def bar(x: int, y: int, w: int, pct: float, h: int = 8) -> str:
    color = "#2ea043" if pct >= 90 else "#d29922" if pct >= 60 else "#da3633"
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h // 2}" fill="#30363d"/>'
            f'<rect x="{x}" y="{y}" width="{max(h, w * pct / 100):.1f}" height="{h}" rx="{h // 2}" fill="{color}"/>')


def summary(items) -> str:
    if items and items[0][1].startswith("q_"):
        kinds = {k: sum(1 for i in items if i[1] == f"q_{k}") for k in ("workaround", "limitation", "decoding")}
        return (f"{kinds['workaround']} need a workaround · {kinds['limitation']} firmware limits · "
                f"{kinds['decoding']} odd encodings")
    n = len(items)
    counted = [i for i in items if i[1] != "none"] or items
    done = sum(1 for i in counted if i[1] == "done")
    known = sum(1 for i in counted if i[1] == "known")
    part = sum(1 for i in counted if i[1] == "partial")
    bits = [f"{done} implemented"]
    if known:
        bits.append(f"{known} understood")
    if part:
        bits.append(f"{part} partial")
    rest = len(counted) - done - known - part
    if rest:
        bits.append(f"{rest} open")
    if n != len(counted):
        bits.append(f"{n - len(counted)} unused")
    return " · ".join(bits)


def fit(text: str, max_chars: int) -> str:
    """Shorten to max_chars, preferring a word boundary; no mid-word cut if avoidable."""
    if len(text) <= max_chars:
        return text.rstrip(",:;")
    cut = text[:max_chars]
    for sep in (" ", "_", "/", "("):
        i = cut.rfind(sep)
        if i >= max_chars // 2:
            return cut[:i].rstrip(" _/(,:;")
    return cut[: max_chars - 1] + "…"


def wrap(text: str, width_px: int, px_per_char: float = 6.4) -> list[str]:
    words, lines, cur = text.split(), [], ""
    limit = int(width_px / px_per_char)
    for w in words:
        if len(cur) + len(w) + 1 > limit and cur:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return lines + ([cur] if cur else [])


def badge(x: int, y: int, label: str, value: str, color: str) -> tuple[str, int]:
    lw, vw = int(6.2 * len(label)) + 14, int(6.2 * len(value)) + 14
    svg = (f'<rect x="{x}" y="{y}" width="{lw}" height="20" rx="3" fill="#3d444d"/>'
           f'<rect x="{x + lw}" y="{y}" width="{vw}" height="20" fill="{color}"/>'
           f'<rect x="{x + lw + vw - 6}" y="{y}" width="6" height="20" rx="3" fill="{color}"/>'
           f'<text x="{x + 7}" y="{y + 14}" class="b">{escape(label)}</text>'
           f'<text x="{x + lw + 7}" y="{y + 14}" class="b">{escape(value)}</text>')
    return svg, lw + vw


def render(sections: list[tuple[str, list]], badges: list[tuple[str, str, str]], gaps: list[str] = ()) -> str:
    parts, y = [], PAD
    inner = W - 2 * PAD
    parts.append(f'<text x="{PAD}" y="{y + 16}" class="h1">Ollee Watch firmware {escape(samples.VERIFIED[-1])} · '
                 f'reverse engineering status</text>')
    y += 30
    est = overall(sections)
    parts.append(f'<text x="{PAD}" y="{y + 28}" class="big">{est:.0f}%</text>'
                 f'<text x="{PAD + 86}" y="{y + 11}" class="s">estimated completion (see README for how it is scored)</text>'
                 + bar(PAD + 86, y + 18, inner - 86, est, 12))
    y += 44
    if gaps:
        parts.append(f'<text x="{PAD}" y="{y + 12}" class="h3">Biggest gaps</text>')
        y += 18
        colw = inner // 2
        for i, g in enumerate(gaps):
            gx, gy = PAD + (i % 2) * colw, y + (i // 2) * 17
            parts.append(f'<text x="{gx}" y="{gy + 12}" class="s">• {escape(fit(g, int(colw / 6.4) - 3))}</text>')
        y += ((len(gaps) + 1) // 2) * 17 + 8
    x = PAD
    for label, value, color in badges:
        svg, w = badge(x, y, label, value, color)
        if x + w > W - PAD:
            x, y = PAD, y + 26
            svg, w = badge(x, y, label, value, color)
        parts.append(svg)
        x += w + 8
    y += 36
    for title, items in sections:
        quirk = items and items[0][1].startswith("q_")
        sc = score(items)
        parts.append(f'<text x="{PAD}" y="{y + 13}" class="h2">{escape(title)}</text>')
        if sc is not None and not quirk:
            parts.append(bar(W - PAD - 150, y + 5, 110, 100 * sc)
                         + f'<text x="{W - PAD}" y="{y + 13}" class="h2" text-anchor="end">{100 * sc:.0f}%</text>')
        elif quirk:
            parts.append(f'<text x="{W - PAD}" y="{y + 13}" class="h2 bad" text-anchor="end">{len(items)}</text>')
        y += 18
        parts.append(f'<text x="{PAD}" y="{y + 11}" class="s">{escape(summary(items))}</text>')
        y += 18
        for i, (name, state, tip) in enumerate(items):
            col, row = i % COLS, i // COLS
            tx, ty = PAD + col * (TILE_W + GAP), y + row * (TILE_H + GAP)
            fill = ALL_STATES[state][0]
            parts.append(f'<g><title>{escape(tip)}</title><rect x="{tx}" y="{ty}" width="{TILE_W}" '
                         f'height="{TILE_H}" rx="3" fill="{fill}"/><text x="{tx + 5}" y="{ty + 14}" '
                         f'class="t">{escape(fit(name, 14))}</text></g>')
        y += ((len(items) + COLS - 1) // COLS) * (TILE_H + GAP) + 18
    for legend in (STATES, QUIRK_STATES):
        x = PAD
        for state, (fill, label) in legend.items():
            w = 26 + int(6.2 * len(label))
            if x + w > W - PAD:
                x, y = PAD, y + 20
            parts.append(f'<rect x="{x}" y="{y}" width="12" height="12" rx="2" fill="{fill}"/>'
                         f'<text x="{x + 18}" y="{y + 10}" class="l">{escape(label)}</text>')
            x += w + 14
        y += 20
    y += PAD - 4
    style = ("<style>text{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif}"
             ".h1{font-size:16px;font-weight:600;fill:#e6edf3}.h2{font-size:13px;font-weight:600;fill:#e6edf3}"
             ".h3{font-size:12px;font-weight:600;fill:#e6edf3}.bad{fill:#f85149}"
             ".s{font-size:12px;fill:#9198a1}.t{font-size:10px;fill:#fff}.b{font-size:11px;fill:#fff}"
             ".l{font-size:11px;fill:#9198a1}.big{font-size:30px;font-weight:700;fill:#e6edf3}</style>")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{y}" viewBox="0 0 {W} {y}" '
            f'role="img" aria-label="Ollee firmware reverse engineering status">{style}'
            f'<rect width="{W}" height="{y}" rx="6" fill="#0d1117"/>' + "".join(parts) + "</svg>\n")


def build() -> str:
    cmd, bits, hist, qk = command_items(), bit_items(), history_items(), quirk_items()
    manual = toml_sections()
    forge = [m for m in manual if m[0].startswith("Forge")]
    manual = [m for m in manual if not m[0].startswith("Forge")]
    feats = feature_items()
    sections = [("Firmware commands", cmd), ("Settings bits", bits),
                *manual, ("History record types", hist), ("Official app features", feats),
                *forge, ("Firmware quirks · fewer is better", qk)]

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
        ("quirks", str(len(qk)), "#da3633"),
    ]
    return render(sections, badges, toml_data().get("gaps", []))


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
