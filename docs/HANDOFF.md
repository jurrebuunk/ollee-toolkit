# Handoff: ollee-toolkit (state as of 2026-12-21, 0.8.0b1)

You can carry this project on from here without any earlier chat. `CLAUDE.md` holds the
running notes behind it. This file is the version to work from.

## 1. Where things are

| What | Where |
|---|---|
| Repo | `~/repos/ollee-toolkit`, branch **`restructure`** (0.5.0, on top of `step2` 0.4.0); `main` is still at the step-1 handoff. No remote. |
| Watch | Ollee Watch, BLE address in the CLI config, hardware `01.05.00`, firmware `00.01.11` (reported as `01.05.0000.01.11`) |
| CLI config | `~/.config/ollee/config.json` (watch address, location, saved weekday labels) |
| Automatic backups | `~/.local/state/ollee/backups/` (one before the first write of every run; `hwtest-*` from test runs) |
| Step history export | `~/.local/share/ollee/steps.csv` (37 records saved, then cleared from the watch on 2026-12-18) |
| Official APK | `~/Downloads/ollee-apk/app.ollee.ollee_watch.ollee_watch.apk`, SHA-256 `ee7795d4…13fd03`, from Google Play, signature checked (Play app-signing key, source stamp OK). **Base APK only.** The split with the compiled Dart code (`lib/arm64-v8a/libapp.so`) was not downloaded. |
| Firmware images in the APK | `assets/flutter_assets/assets/firmware/OW-FW-APP_HW_{01.04.00,01.05.00,02.02.00}_FW_00.01.11.bin`. Your hardware's image is the `01.05.00` one, the same version the watch runs now. **No newer or Forge firmware ships in the current app.** Not analysed. |

To unpack the APK yourself: `nix shell nixpkgs#unzip -c unzip app.ollee.ollee_watch.ollee_watch.apk -d ~/ollee-apk-unpacked`

## 2. Setup and tests

```sh
cd ~/repos/ollee-toolkit
nix shell nixpkgs#python312 -c python -m venv .venv      # once (NixOS)
.venv/bin/pip install -e '.[dev,re]'
.venv/bin/pytest                                         # ~90 offline tests, about 1 s, no watch needed
.venv/bin/pytest tests/hardware --hw -v -s               # real watch, about 2 min, restores everything afterwards
```

Opt-in hardware tests, because they change things that can't be read back:
`OLLEE_HW_LAT=… OLLEE_HW_LON=…` (sync), `OLLEE_HW_TIMER=1` (wipes the interval slots),
`OLLEE_HW_CLEAR_STEPS=1` (deletes the step history on the watch).

**Connecting:** keep "BLE always on" enabled and the iPhone app disconnected. A connect takes
about 20 s (the watch advertises roughly every 8 s); after that each request takes about 100 ms.
So do things in one connection: `ollee batch`, `sync`, or the hardware test session.

## 3. What works (all tested on your watch unless marked)

| Area | Read | Write | Command |
|---|---|---|---|
| Firmware / hardware version, battery | ✅ | – | `status` |
| Clock + timezone + location | no read exists | ✅ | `sync` |
| World Time offset | ✅ (+6:00 = factory default) | ✅ | `get weekdays` / `worldtime` |
| Weekday labels, notification badge | ✅ | ✅ | `weekdays`, `badge N` |
| Alarm: on/off, time, days, snooze, tone, hourly chime + hours, play tone | ✅ | ✅ | `alarm …` |
| Quick timer; 10 interval slots; start | ✅ quick only | ✅ | `timer …` |
| Faces: show/hide, order, favorite | ✅ | ✅ | `faces …` |
| Name tag | ✅ | ✅ | `nametag` |
| Backlight colour, auto-sleep | ✅ | ✅ (read-back waits ~0.7 s for the delayed save) | `settings …` |
| Remote actions: light, clock, name tag, alarm, steps | – | ✅ | `button …` |
| Step history: show, save to CSV, clear | ✅ | ✅ | `steps [--save] [--clear]` |
| Backup / restore (not the timer) | ✅ | ✅ | `backup`, `restore` |
| Several commands, one connection | ✅ | ✅ | `batch` |

**0.4.0 (2026-12-18, from firmware RE, see `docs/FINDINGS.md`), all tested on the watch:**
`get clock` (0x24), `multialarm` (0x25 slots; alarm writes no longer wipe them), `databank` (0x3B/0x3C),
`weather` (0x3A, `--fetch` from Open-Meteo), `facesettings` (0x30/0x31), `backlight` (0x22),
`settings --dim/--ble-always-on/--bit`, 0x20 blocked. Hardware: `pytest tests/hardware --hw`
(+ `OLLEE_HW_WEATHER=1` to send and clear a test forecast).

**0.5–0.7 (2026-12-20):** restructure into per-firmware tables (README "Layout"); from more firmware RE:
named settings (`--mute`, `--lift-to-light`, `--night-mode`, `--flash-on-alarm`, `--random-backlight`,
`--motion-sensor`, `--goal-sound`, `--temperature-log`, `--clock-format`, `--bedtime`), Multi-Alarm "once",
`ollee screen`, `ollee press` (any button event), daily step goal, history kinds (steps, temperature, heart
rate, counter, stopwatch → `steps --save` writes steps.csv + history.csv), `get connection_interval`.
Quirks #1, #2, #4 fixed or improved and closed. Published: github.com/jurrebuunk/ollee-toolkit (push to main).

**0.8 (2026-12-21):** every understood settings bit is a `settings` flag (experimental names marked in
`--help`), `sync --sunmoon-offset`, `sync --all` (time, location, Open-Meteo weather, history to CSV).
New quirk: the alarm read's byte 0 is 'rings today' (issue filed); read-back checks ignore it.

**Not done:**
- Settings bits 3, 21, 27 unnamed; the official app's names for the experimental settings (app-diff or the
  arm64 split APK + blutter).
- Whether the alarm's on/off byte does anything (quirk alarm_reads_rings_today).
- What the Weather face's "d" view shows (a second percentage; humidity is a guess).
- Today's live step count: the firmware keeps it in RAM only, no command returns it.
- Step 3, Forge: needs Forge firmware, which no app version has shipped yet.

## 4. How to find the missing features (black-box, no app code needed)

The diff method has already worked twice (it identified bit 13 and the faces "hidden" byte):

1. `ollee backup -o before.json`
2. Change **one** thing in the official iPhone app and let it sync, then fully close the app or
   turn off the phone's Bluetooth.
3. `ollee backup -o after.json`, then compare the raw bytes of each register:
   `python3 - <<'E'\nimport json;a,b=[json.load(open(f))['registers'] for f in('before.json','after.json')]\nfor k in a:\n  if a[k].get('raw')!=b[k].get('raw'):print(k,'\\n ',a[k]['raw'],'\\n ',b[k]['raw'])\nE`

This finds settings stored in registers we can already read. For commands the app **sends**
(Weather, Databank, Multi-Alarm), capture the traffic instead:

- **iPhone + Mac:** Apple's PacketLogger (Additional Tools for Xcode) with the Bluetooth
  logging profile installed on the iPhone. Export the capture, filter on ATT writes to handle
  `0x000D` (NUS RX `6e400002…`) and notifications on `0x000F` (NUS TX).
- **Android phone:** Developer options → "Enable Bluetooth HCI snoop log", use the app,
  then `adb bugreport` and open `btsnoop_hci.log` in Wireshark (filter `btatt`).
- Decode a captured frame with `ollee frame --decode 'HEX…'`. Frames look like
  `00 LEN AA 55 CRC CRC 02 TARGET payload` and the reply comes at `TARGET + 0x20`.
- Probing reads on targets not in the table: `ollee raw read 0xNN` (read-only, empty payload).
  **Never** `0x21` (the toolkit refuses it anyway). `0x2D` deletes step history.

## 5. Adding a feature (code layout, 0.5.0)

```
src/ollee/firmware/codecs/<feature>.py   decode_* + encode_*/apply_* (read-modify-write) + expected_readback
src/ollee/firmware/commands.py           one Command entry per target (name, kind, since/until, decode, readback)
src/ollee/firmware/samples/fw_*.py       add the real read payload to WATCH (round-trip test uses it)
src/ollee/features/<feature>.py          get()/set(..., dry_run) on top of the codec; add it to watch.py
src/ollee_cli/commands/<group>.py        command that calls the feature; list it in commands/__init__.py
tests/cli/ , tests/firmware/             offline tests (fake watch persists writes via the command table)
tests/hardware/                          write -> verify -> restore on the real watch
python tools/gen_docs.py                 regenerates the command table and docs/QUIRKS.md
docs/FEATURES.md                         update the matrix
```

Write path: `Session.write_command()` handles `--dry-run` and the read-back (`write_verified`);
the auto-backup is a `before_write` hook. Odd firmware behaviour goes in `firmware/quirks.py`
(checked with `firmware.has_quirk(id)`), never as a special case hidden in a codec.
New firmware version: README → "Adding a firmware version".

## 6. Watch quirks

All in `src/ollee/firmware/quirks.py` and written up in `docs/QUIRKS.md` (generated).

## 7. Sources

- FreeOllee-Faces protocol doc + Kotlin codec (GPL-3), copied into `docs/reference/`.
- openOllee (github.com/Felix-Lanz/openOllee): facts only, no licence, no code copied.
- Benjamin Ali's firmware write-up (benjaminali.com/writeups/casio-f91w-ollee-firmware).
- Gadgetbridge Ollee support (Codeberg; blocks automated fetches).
- Forge: github.com/olleewatch/forge_emulator; ask about Beta 2 firmware in the Forge channel on the Ollee Discord.
