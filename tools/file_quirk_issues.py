"""Open one GitHub issue per firmware quirk that has no tracker yet.

    python tools/file_quirk_issues.py                          # dry run: print what would be filed
    python tools/file_quirk_issues.py --repo OWNER/NAME --apply [--gh "nix shell nixpkgs#gh -c gh"]

With --apply it runs `gh issue create` for each quirk without a ``tracker``, writes the
issue URL into src/ollee/firmware/quirks.py (``tracker="…"``) and regenerates docs/quirks.md.
The issue body is the quirk's own write-up: what was seen, the workaround now, the better fix.
"""

from __future__ import annotations

import argparse
import re
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))  # this checkout, not an installed copy

from ollee.firmware.quirks import QUIRKS

ROOT = Path(__file__).resolve().parents[1]
QUIRKS_PY = ROOT / "src" / "ollee" / "firmware" / "quirks.py"
LABEL = "firmware-quirk"


def body(q) -> str:
    rng = f"{q.since}+" if q.until is None else f"{q.since} – <{q.until}"
    cmds = ", ".join(f"`{c}`" for c in q.commands) or "–"
    return (
        f"Firmware quirk `{q.id}` ({q.kind}), firmware {rng}, commands: {cmds}.\n\n"
        f"**Seen**\n{q.seen}\n\n"
        f"**Workaround in the toolkit now**\n{q.workaround}\n\n"
        f"**Better fix to try**\n{q.better}\n\n"
        f"Write-up: `docs/quirks.md#{q.id}`, entry in `src/ollee/firmware/quirks.py`.\n"
        f"Done when the workaround can be removed or narrowed (set `until=` on the quirk for firmware that "
        f"no longer needs it)."
    )


def set_tracker(quirk_id: str, url: str) -> None:
    src = QUIRKS_PY.read_text()
    pat = re.compile(r'(Quirk\(\n\s+"' + re.escape(quirk_id) + r'",[^\n]*\n)')
    if not pat.search(src):
        raise SystemExit(f"could not find quirk {quirk_id} in {QUIRKS_PY}")
    src = pat.sub(lambda m: m.group(1) + f'        tracker="{url}",\n', src, count=1)
    QUIRKS_PY.write_text(src)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", help="OWNER/NAME on GitHub")
    ap.add_argument("--apply", action="store_true", help="really create the issues")
    ap.add_argument("--gh", default="gh", help="command that runs the GitHub CLI")
    a = ap.parse_args(argv)
    todo = [q for q in QUIRKS if not q.tracker]
    if not todo:
        print("every quirk already has a tracker issue")
        return 0
    if a.apply and not a.repo:
        ap.error("--apply needs --repo")
    gh = shlex.split(a.gh)
    if a.apply:  # make sure the label exists (ignore "already exists")
        subprocess.run([*gh, "label", "create", LABEL, "-R", a.repo, "--color", "c5def5",
                        "--description", "Firmware behaviour the toolkit works around"], capture_output=True)
    for q in todo:
        title = f"Quirk: {q.title}"
        if not a.apply:
            print(f"--- would file: {title}\n{body(q)}\n")
            continue
        r = subprocess.run([*gh, "issue", "create", "-R", a.repo, "--title", title, "--body", body(q),
                            "--label", LABEL], capture_output=True, text=True)
        if r.returncode:
            print(r.stderr, file=sys.stderr)
            return r.returncode
        url = r.stdout.strip().splitlines()[-1]
        set_tracker(q.id, url)
        print(f"{q.id}: {url}")
    if a.apply:
        subprocess.run([sys.executable, str(ROOT / "tools" / "gen_docs.py")], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
