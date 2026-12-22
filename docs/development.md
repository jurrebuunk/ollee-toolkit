# Development

## Setup

```sh
nix develop                      # Python + bleak, pytest, capstone, build; PYTHONPATH points at src/
# without Nix:
python -m venv .venv && .venv/bin/pip install -e '.[dev,re]'
```

## Tests

```sh
pytest                               # offline: protocol, firmware tables, CLI against the fake watch (~2 s)
pytest tests/hardware --hw -v -s     # real watch over one connection (~2 min); every change is restored
nix flake check                      # builds the package and runs the offline tests in the sandbox
```

Hardware tests take a full backup first and check at the end that the watch matches it again. Keep the
phone's Bluetooth off (the watch only advertises while no phone is connected). Opt-in tests, because they
change things that can't be read back: `OLLEE_HW_LAT=… OLLEE_HW_LON=…` (sync), `OLLEE_HW_TIMER=1`
(timer slots), `OLLEE_HW_CLEAR_STEPS=1` (deletes the history), `OLLEE_HW_WEATHER=1` (sends and clears a
forecast).

## Code layout

```
src/ollee/
  protocol.py     frames, CRC, chunks (same on every firmware)
  transport/      BleakLink (Bluetooth), FakeLink (answers from firmware/samples)
  firmware/       per-version knowledge, one flat table each:
    commands.py   every command, with since/until firmware
    quirks.py     behaviour that needs workarounds, with since/until
    codecs/       byte layouts per feature (every version of a format side by side)
    samples/      real payloads per verified firmware (tests + fake watch)
    resolver.py   version -> the commands and quirks that apply
  session.py      request/reply, safety guard, firmware detection
  watch.py        Watch = session + features/ (the public API)
  ops.py          multi-step jobs: sync, sync_all, restore, auto-backup
  extras/         not protocol: Open-Meteo weather, history CSV
src/ollee_cli/    the `ollee` command (calls the library only)
tools/            gen_docs.py, compare_firmware.py, file_quirk_issues.py
nix/package.nix   the Nix package (used by flake.nix)
```

## Adding a feature

1. `firmware/codecs/<feature>.py`: `decode_*`, `encode_*`/`apply_*` (read-modify-write), `expected_readback`.
2. `firmware/commands.py`: a `Command` entry per target (kind, since, decode, readback, evidence).
3. `firmware/samples/fw_*.py`: add the real read payload to `WATCH` (the round-trip test uses it).
4. `features/<feature>.py` + an accessor in `watch.py`; a CLI command in `ollee_cli/commands/`.
5. Tests in `tests/cli` or `tests/firmware`, a write → verify → restore test in `tests/hardware`.
6. Odd firmware behaviour goes in `firmware/quirks.py` (checked with `firmware.has_quirk(id)`), never as
   a hidden special case; file it with `python tools/file_quirk_issues.py --repo OWNER/NAME --apply`.
7. Update `docs/status.toml` if a settings field, face or app feature changed state, then
   `python tools/gen_docs.py`: regenerates the README coverage grids, the command table (`docs/protocol.md`), the settings bit table
   (`docs/settings.md`), the CLI and `--json` tables (`docs/scripting.md`) and `docs/quirks.md`; a test
   fails while they are out of date. Changing a `--json` key or CLI flag after 1.0 is a breaking change.

## Adding a firmware version

1. Get the image from the official APK (`assets/flutter_assets/assets/firmware/`) and run
   `python tools/compare_firmware.py OLD.bin NEW.bin`. It lists the command handlers that changed.
2. For each changed command: set `until="<new>"` on its entry, add a new entry with `since="<new>"`, and put
   the new codec functions next to the old ones. Same for quirks. Unchanged commands need nothing.
3. Add `firmware/samples/fw_XX_XX_XX.py` with payloads from a watch on that firmware and list it in
   `samples/__init__.py` (this marks the version verified, which enables writes).
4. `pytest`, `pytest tests/hardware --hw`, `python tools/gen_docs.py`.

## Research workflow

Firmware evidence lives in [firmware.md](firmware.md) (addresses for every claim). Raw material (firmware
images, Ghidra project, dumps, helper scripts, progress tracking) stays in a local, gitignored `research/`
folder. Check every claim from an analysis session against the firmware before implementing it.

Naming what the firmware alone can't name:

- **App diff:** `ollee backup -o before.json`, change **one** setting in the official app and let it sync,
  close the app (or turn off the phone's Bluetooth), `ollee backup -o after.json`, compare the `raw` bytes.
- **Traffic capture:** Android "Bluetooth HCI snoop log" + Wireshark (`btatt`), or Apple PacketLogger with
  the iPhone. Decode frames with `ollee frame --decode HEX`.
- **The app itself** is Flutter; its code is `libapp.so` in the arm64 split APK (not in the base APK).

Never send `0x20` or `0x21` (the toolkit refuses both); `0x2D` deletes the history.

## Releasing

1. Update `CHANGELOG.md` and the version in `pyproject.toml` and `src/ollee/__init__.py`.
2. `python tools/gen_docs.py && pytest && nix build`.
3. `python -m build`, check the archives contain no `research/` or personal data.
4. `git tag -a vX.Y.Z -m …`, push, `gh release create vX.Y.Z dist/* [--prerelease]`. Not published on PyPI.
