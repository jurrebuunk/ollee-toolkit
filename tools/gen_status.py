"""Build the README status overview from the code and docs/status.toml.

All text goes into README.md itself (between the status markers) so it renders at normal README size;
docs/status/*.svg are only the tile grids and progress bars. Run through tools/gen_docs.py. Sections:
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

OUT_DIR = ROOT / "docs" / "status"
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
          "History record types": 1, "Official app features": 3}
# Forge (goal 2) is shown but kept out of the overall estimate: it waits on firmware Ollee hasn't shipped.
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


BIT_LABELS = {0: "motion", 1: "face timeout", 2: "temp log", 3: "gestures", 4: "mute", 5: "goal chime",
              6: "auto-sleep", 7: "light 1/3", 8: "light 2/3", 9: "light 3/3", 10: "HR tilt",
              11: "face anim", 12: "hold for home", 13: "BLE on", 14: "counter log", 15: "stopwatch log",
              16: "tilt light", 17: "BT chime", 19: "step accuracy", 20: "alarm light", 21: "BT triple tap",
              22: "fav glance", 23: "flip snooze", 24: "night mode", 26: "disco light", 27: "screensaver"}


def bit_items() -> list[tuple[str, str, str]]:
    named = {b: n for n, b in config.NAMED_BITS.items()}
    named.update({7: "light", 8: "light", 9: "light"})  # one 3-bit setting: --light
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
        if "not in app" in cells[2] or cells[1].startswith("Forge"):  # Forge has its own (uncounted) section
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


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower().split("·")[0].split("(")[0]).strip("-")


def grid_svg(items) -> str:
    """Tiles only (no other text), so GitHub scaling only affects the tiles."""
    rows = (len(items) + COLS - 1) // COLS
    w = 2 * 4 + COLS * TILE_W + (COLS - 1) * GAP
    h = 2 * 4 + rows * TILE_H + (rows - 1) * GAP
    parts = []
    for i, (name, state, tip) in enumerate(items):
        col, row = i % COLS, i // COLS
        tx, ty = 4 + col * (TILE_W + GAP), 4 + row * (TILE_H + GAP)
        parts.append(f'<g><title>{escape(tip)}</title><rect x="{tx}" y="{ty}" width="{TILE_W}" height="{TILE_H}" '
                     f'rx="3" fill="{ALL_STATES[state][0]}"/><text x="{tx + 5}" y="{ty + 14}" class="t">'
                     f'{escape(fit(name, 14))}</text></g>')
    style = ("<style>.t{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;font-size:10px;"
             "fill:#fff}</style>")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img">{style}<rect width="{w}" height="{h}" rx="5" fill="#0d1117"/>' + "".join(parts) + "</svg>\n")


def bar_svg(pct: float, w: int = 200, h: int = 12) -> str:
    color = "#2ea043" if pct >= 90 else "#d29922" if pct >= 60 else "#da3633"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{pct:.0f}%"><rect width="{w}" height="{h}" rx="{h // 2}" fill="#30363d"/>'
            f'<rect width="{max(h, w * pct / 100):.1f}" height="{h}" rx="{h // 2}" fill="{color}"/></svg>\n')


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


EMOJI = {"done": "🟩", "known": "🟦", "partial": "🟨", "open": "⬜", "none": "⬛",
         "q_limitation": "🟥", "q_workaround": "🟥", "q_decoding": "🟧"}


def build() -> tuple[dict[Path, str], str]:
    """Returns (svg files, README markdown block). Text lives in the markdown, so it renders at README
    size; the images are only the tile grids and progress bars."""
    cmd, bits, hist, qk = command_items(), bit_items(), history_items(), quirk_items()
    manual = toml_sections()
    forge = [m for m in manual if m[0].startswith("Forge")]
    manual = [m for m in manual if not m[0].startswith("Forge")]
    feats = feature_items()
    sections = [("Firmware commands", cmd), ("Settings bits", bits), *manual, ("History record types", hist),
                ("Official app features", feats), *forge]
    est = overall(sections)
    files: dict[Path, str] = {OUT_DIR / "overall.svg": bar_svg(est, 860, 16)}
    md = [f"## ≈ {est:.0f}% estimated completion", "", "![](docs/status/overall.svg)", ""]
    gaps = toml_data().get("gaps", [])
    if gaps:
        md += ["**Biggest gaps:**", ""] + [f"- {g}" for g in gaps] + [""]
    md += ["| Area | Progress | | Detail |", "|---|---|---:|---|"]
    for title, items in sections:
        sc = 100 * (score(items) or 0)
        name = slug(title)
        files[OUT_DIR / f"bar-{name}.svg"] = bar_svg(sc)
        md.append(f"| [{title}](#{name}) | ![](docs/status/bar-{name}.svg) | {sc:.0f}% | {summary(items)} |")
    md.append(f"| [Firmware quirks](#firmware-quirks) | fewer is better | **{len(qk)}** | {summary(qk)} |")
    md.append("")
    for title, items in sections + [("Firmware quirks", qk)]:
        name = slug(title)
        files[OUT_DIR / f"{name}.svg"] = grid_svg(items)
        quirk = items[0][1].startswith("q_")
        head = (f"{len(items)}, fewer is better" if quirk else f"{100 * (score(items) or 0):.0f}%")
        md += [f'<a id="{name}"></a>', f"#### {title} · {head}", "", summary(items), "",
               f"![{title}](docs/status/{name}.svg)", ""]
    md += ["**Legend:** " + " · ".join(f"{EMOJI[k]} {v[1]}" for k, v in STATES.items()), "",
           "**Quirks:** " + " · ".join(f"{EMOJI[k]} {v[1].removeprefix('quirk: ')}" for k, v in QUIRK_STATES.items()),
           ""]
    return files, "\n".join(md)


def apply_versions(md: str, files: dict[Path, str]) -> str:
    """Add a content hash to every image link so GitHub never shows a cached old image."""
    import hashlib
    for path, content in files.items():
        rel = path.relative_to(ROOT).as_posix()
        ver = hashlib.sha1(content.encode()).hexdigest()[:8]
        md = md.replace(f"({rel})", f"({rel}?v={ver})")
    return md


BEGIN, END = "<!-- status:begin (generated by tools/gen_status.py) -->", "<!-- status:end -->"


def readme_with_status(readme: str) -> tuple[str, dict[Path, str]]:
    files, md = build()
    md = apply_versions(md, files)
    if BEGIN not in readme:
        raise SystemExit(f"README.md has no {BEGIN} marker")
    a, b = readme.index(BEGIN) + len(BEGIN), readme.index(END)
    return readme[:a] + "\n" + md + "\n" + readme[b:], files
