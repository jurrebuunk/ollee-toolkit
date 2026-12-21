# CLAUDE.md: handoff for the ollee toolkit

> Current state and next steps: see docs/HANDOFF.md (2026-12-18).

This file carries over everything from the planning chat (Dec 17–18, 2026) where this
project was started. Read it fully before doing anything.

## Working with the user (important)

- **Plan before building.** The user twice said "don't build yet" mid-task. Discuss and get
  an explicit go before writing code for a new step. When told to stop, stop immediately.
- **Reuse existing code wherever possible** ("steal as much code as possible to save
  tokens"). If something already works in a community project, port it rather than
  reinventing. Keep answers short.
- The user is on **Linux**, uses an **iPhone**, owns an **Ollee Watch**, and dislikes the
  official iOS app. They see the watch as a standalone device you occasionally sync with.
- **It's just a toolkit.** No auto sync, no daemon, no systemd timer. After full
  implementation the user decides what to build on top.
- **Out of scope permanently:** firmware flashing and custom firmware (bricking risk).
  Firmware updates stay in the official app.
- Goals: **(1) a complete, safe interface to the watch firmware's command set, as a Python
  package, with support per firmware version (one flat table with since/until, no inheritance);
  this replaces the official app for day-to-day use. (2) Forge support, including managing faces
  once the watch's firmware supports Forge.** Official-app parity (docs/FEATURES.md) is a checklist,
  not the definition of done. Supported now: firmware 00.01.11 only; others are read-only.
- Firmware quirks get an entry in `firmware/quirks.py` (+ a GitHub issue for a better fix once the
  repo has a remote: `tools/file_quirk_issues.py`), never a silent special case.

## Decisions

| Topic | Decision |
|---|---|
| Language | Python 3.10+, `bleak` for BLE (BlueZ). Rust was considered; rejected: BLE latency dominates, Python iterates faster. A Rust CLI could come later behind the same CLI interface. |
| Licence | **GPL-3.0-or-later**, because code is ported from FreeOllee-Faces (GPL-3). Ollee's `forge_emulator` has **no licence yet**: link to it, don't copy its code; call `terser` via `npx` instead of vendoring. |
| Layout | One repo/package. Library `ollee` (all protocol code) + separate CLI package `ollee_cli` (no protocol code, only calls the library). Entry point `ollee`. |
| CLI contract | Every command supports `--json`; fixed exit codes `0 ok, 1 error, 2 usage, 3 no watch/no reply, 4 bluetooth`. Bash scripts depend on this; keep it stable. |
| Safety | Read-modify-write on shared registers, `--dry-run` on every write, `ollee backup`/`restore`, auto-backup before first write, unverified writes need `--yes-i-know`. |
| Parity tracking | `docs/FEATURES.md`: one row per official-app feature, status + how confirmed (`lib` = against captured frames, `watch` = on the user's real watch + firmware version). Update it with every change. |

## Plan and status

### Step 1: core library + read-only CLI ✅ built, ⏳ awaiting hardware test
Done: framing/CRC/reassembly (`protocol.py`), register map + tolerant decoders
(`registers.py`), `BleakLink` + pluggable `Link` protocol (`transport.py`), `OlleeWatch`
async API with request/reply, retries, `read_all`, `backup` (`watch.py`), `FakeLink` built
from community captures (`fake.py`), CLI: `scan [--save]`, `use`, `status`, `get`, `backup`,
`gatt`, `frame` (offline build/decode), `raw read|send|listen`. 24 tests pass, including
golden vectors (set-clock, weekday, timers, temperature) — so framing + CRC are proven.

**Next action:** the user runs on their Linux machine:
```sh
pip install -e . && ollee scan --save && ollee status && ollee get --raw && ollee backup && ollee gatt
```
(Close the iOS app / turn off phone Bluetooth first; the watch may allow one connection.)
Then: compare decoders against their real payloads, mark FEATURES.md rows `watch` with
the firmware version, and check `gatt` output for the Forge service `c6fb0001-…`.

Unconfirmed in step 1: alarm day-mask bit order, `0x2C` timer state layout, `0x30`/`0x39`
meaning, extra bytes of `0x32` config (only bit 6 autosleep + period are known).

### Step 2: replace the app day to day (writes) — ✅ built 2026-12-18 (see the section at the end)
Port write builders from `docs/reference/OlleeProtocol.kt`. Commands:
`sync` (one-shot: clock + tz + location + world-time keep + badge), `alarm set`,
`timer set|start`, `worldtime set`, `faces enable|disable|order`, `nametag`, `badge`,
`settings set` (autosleep, backlight colour), `restore`. Each tested on the watch one at a
time; read back after every write. No automation.

### Step 3: Forge — not started (needs Forge firmware on the watch)
`forge push|listen` over the official Forge GATT service; `forge check|build face.js`
(8158-byte limit, minify with terser via npx). Face **install** is not possible yet:
until decoded, the user installs via the official app ("Load from file").

### Later: reverse engineering
Static analysis of the **Ollee Android APK** (user must supply it; Claude can't download it).
The app is reportedly Flutter (blutter mentioned in the firmware write-up); the watch
firmware image ships unencrypted inside it, so its command dispatcher = full command table.
Targets: (1) step/HR/temp history download, (2) Forge face install to slot FA/FB/FC,
(3) databank write, (4) remaining `0x33` settings bits (DND, gestures, pedometer…).
Optional confirmation: Android HCI snoop log from a borrowed Android phone, or Mac
PacketLogger with the iPhone.

## Findings: protocol (sources + details)

Full community reference copied to `docs/reference/` (GPL-3, commit `2280ceb` of
FreeOllee-Faces, 2026-07-28): `freeollee-faces-ble-protocol.md` and `OlleeProtocol.kt`.
Our condensed register table: `docs/protocol.md`.

- **Transport:** Nordic UART Service `6e400001-b5a3-f393-e0a9-e50e24dcca9e`
  (write `…0002`, notify `…0003`). Writes split into 20-byte chunks; reassemble by LEN.
- **Frame:** `00 LEN AA 55 CRChi CRClo 02 TARGET payload`; LEN = len(02 TARGET payload)+4;
  CRC-16/CCITT-FALSE over `02 TARGET payload`. Read = empty payload, reply at target+0x20.
- **Writes:** `0x23` clock, `0x25` alarm (13 bytes), `0x26` timers, `0x2F` name tag (≤6
  ASCII), `0x33` config, `0x34` world-time offset + weekday labels, `0x36` faces,
  `0x38` remote button press. **Reads:** `0x2A` version (+ battery mV at payload offset 34),
  `0x2B` alarm, `0x2C` timer, `0x2E` temp cache, `0x30` ?, `0x32` config, `0x35` weekdays,
  `0x37` faces, `0x39` ?.
- **Pitfalls:** `0x34` holds both the world-time offset and the labels that carry the
  notification badge. Always read `0x35` and keep the offset (FreeOllee-Faces issue #34 reset
  World Time to +9:00). `0x33` must always be read-modify-write.
- **Benjamin Ali firmware write-up** (benjaminali.com/writeups/casio-f91w-ollee-firmware):
  STM32WB55 (M4 app + M0+ BLE stack); `0x33` settings are **15 bytes**, bytes 8–11 =
  `FF RR GG BB` backlight colour; `0x38` payload `00 00 01` presses LIGHT (only from the
  clock face, name-tag overlay must be cleared first). OTA via ST `BLE_Ota` loader (first
  28K, app base `0x08007000`, magic word at image offset `0x140`). The author bricked a
  watch with custom firmware → reason flashing is out of scope.
- **Weather:** the Temperature face shows the watch's own sensor, but the Weather face (0x14)
  takes a 5-day forecast over `0x3A` (found in the firmware, 0.4.0).
- **Gadgetbridge** (Android) supports the watch since PR #6411 (merged 2026-07-24,
  "partially supported"): time/location, one alarm, world time, badge, battery, **step
  history sync**. Its source is on **Codeberg**, which blocks AI agents (serves junk) —
  don't try to scrape it. If step-history download is needed, ask the user to download
  `service/devices/ollee` manually. Gadgetbridge tested on firmware `01.05.0000.01.10`.
- Other community projects: FreeOllee (Arthur86000, original RE), ollee-time (iOS clock
  setter), OlleeTasker, Zmanim/glycemia faces.

## Findings: Forge (Ollee's official watch-face SDK, "Beta 2")

Docs: https://github.com/olleewatch/forge_emulator (`docs/`). Help: Ollee Discord, Forge
channel. The required firmware version is still a TODO in their docs; the user's watch does
**not** have Forge yet and the iOS app doesn't offer the firmware. Advice given: ask on
Discord, or let the official app on a borrowed Android phone update the watch.

- A face = one JavaScript file, **max 8158 bytes**; no modules/require/network/storage.
  Up to 4 timers. M button is reserved; can't draw weekday digits or bell/chime indicators.
- `init()` runs at upload and every boot; globals survive switching faces, not reboots.
- **Feedback:** `Ollee.beep()` (~2 kHz), `Ollee.beepShort()` (~4 kHz), `led_on/off`. No
  tones/melodies/volume. On screen, beeps ignore mute/DND; background beeps respect them.
- **Sensors:** `steps()` (today only), `temperature()`, `battery()`, `hwRand()`,
  `latitude()/longitude()` (set by phone), `clockFormat()`, `databank(0..9)` (≤20 chars,
  **read-only** for faces; set by the phone), `hmacSha1`, `sha1`.
- **No gyro**, no raw accelerometer. Gestures only as events: `tilt()`, `tap()` (triple tap),
  on-screen only, user can disable gestures.
- **No persistent storage** and no access to step history. Pattern for long-term data:
  face collects in memory → sends over Forge BLE → Linux stores it. Databank round-trip
  (face → Linux → databank write → face reads) is possible once databank write is decoded
  (~200 bytes total).
- **Forge BLE service:** `C6FB0001-A37D-40AC-89BE-887D25E1F5B3`, RX (phone writes)
  `C6FB0002-…`, TX (watch notifies) `C6FB0003-…`. Each write ≤ 20 bytes → one
  `ble_rx(data)` call (delivered only on screen, or anytime after
  `Ollee.subscribe(E_BLE_RX)`). Face replies with `Ollee.send(data)` up to 256 bytes (sent
  as 20-byte notifications). `ble_connect/ble_disconnect` hooks exist.
- Background events available via `subscribe`: `E_BLE_RX`, `E_CLOCK_MINUTE`,
  `E_CLOCK_HOUR`, `E_BLE_CONNECT`, `E_BLE_DISCONNECT`.

## Repo map

Since 0.5.0 the layout is in README.md ("Layout", "Adding a firmware version") and
docs/HANDOFF.md §5 ("Adding a feature"). The 0.2–0.4 `registers/` package no longer exists.

## Findings: online research 2026-12-18 (after first hardware test)

Hardware test on the user's watch passed (address saved in `~/.config/ollee/config.json`, firmware string
`01.05.0000.01.11`; advertises only briefly and only while the iPhone is disconnected —
the 8 s `ollee scan` missed it). User confirmed: all faces enabled, alarm correct, backlight
correct, name tag set, lives in NL (world time read +6:00 — unexplained).

**openOllee** (github.com/Felix-Lanz/openOllee, Kotlin Android app + `tools/ollee_protocol.py`,
pushed 2026-12-13, **no licence** → read for facts, reimplement, don't copy code). Says
"hardware-verified on FW 00.01.11" — same firmware as ours (it parses hw = payload[8:16],
fw = payload[16:24] of the `0x4A` reply, so `01.05.0000.01.11` = hw `01.05.00` + fw `00.01.11`).
New facts vs our reference:
- **`0x21` = ENTER_BOOTLOADER — DANGEROUS** (reboots into OTA loader). Our `raw send` must block it.
- Faces record `[ID, 01, HIDDEN, 01, STARRED, SLOT]`: byte 2 is *hidden* (0 = shown), byte 4 =
  Favorite Glance star. IDs `0x13` Multi-Alarm, `0x14` Weather, `0x15` Databank.
- `0x2E` = GET_NAME_TAG (we mislabel it temperature).
- Alarm day mask: bit 1 = Mon … bit 7 = Sun, bit 0 unused. Read reply 12 bytes; bytes 8–10 =
  LE 24-bit hourly-chime hour mask. Write `0x25` = 33 bytes: 13-byte block (byte 8 = playNow,
  9–11 hour mask, 12 = FF) + 5 × LE u32 `0x0C` trailer (mandatory).
- Timer `0x2C` read on this fw returns only `[h, m, s, mode]` quick timer. Write `0x26` = 44 bytes:
  `[h, m, s, startMode(0 save/1 single/2 interval)]` + 10 × LE u32 seconds.
- Step history: `0x27` → BE u32 pending count; `0x28` → 16-byte record (BE u32 typeFlags, start
  epoch, end epoch, steps); `0x2D` commit **removes records from the watch** — persist first.
- `0x38` remote IO tuples: (0,0,1) light, (0,3,0) clock, (3,0,0) name tag, (0,1,0) alarm, (0,0,3) steps.
- Forge bridge handshake: write `Q`, face replies `H<proto>,<faceId>,<ver>`.
- `0x30`, `0x39` still undocumented anywhere.

FreeOllee-Faces paused development on 2026-07-28; no newer commits than our reference.

## Step 1 fixes: 0.2.0, 2026-12-18 (user said "fix as much as possible")

Done and tested on the watch (33 tests pass; scan, status, get, steps and backup ran on hardware):
- Faces decoder: byte 2 = HIDDEN, byte 4 = favorite, sorted by slot, names for 0x13–0x15.
- `0x2E` renamed `nametag` (alias `temperature` kept for the CLI contract).
- New: `activity` register (0x27) and `ollee steps`, which reads 0x28 and never commits.
- Alarm: hour mask fixed at offset 8, `days` decoded. Timer decoded. Version split into
  hw/fw, plus battery %.
- Safety: `OlleeWatch.request` raises `UnsafeTarget` for 0x21 always, and for 0x2D unless
  `allow_destructive`. The CLI exits 2; `raw read/send 0x2d` need `--yes-i-know`.
- Scan: 30 s window that stops at the first watch (about 1.4 s while advertising). Connect
  first waits for the advert (`find_device_by_address`), which fixes BlueZ "device not found".
- Observed: config bit 13 turned on when the user enabled "BLE always on" (the only change).
  Step record times are watch-local seconds. Each BLE connect closes a record, so the
  queue grows by one per toolkit connection until something commits 0x2D.
Open: world time reads +6:00 although the user is in NL; 0x30/0x39 unknown.

## Decision 2026-12-18: one connection, as fast as possible

The user found per-command reconnects too slow (each CLI call takes about 18 s: wait for an
advert, then connect and run GATT discovery). Before or early in step 2:
- Skip the advert wait when BlueZ already knows the device; fall back to scanning only if the connect fails.
- One connection per run: `get`, `backup` and `steps` already share one. Add a batch or
  session mode so several commands, and especially `sync` (clock + tz + location + world time
  + badge), run over a single connection. Keep it a one-shot command, not a daemon.

## Connect latency, measured 2026-12-18

- About 100 ms per request once connected. The connect is the slow part, about 16–23 s:
  bleak's device lookup (about 2 s), then BlueZ `Connect` (about 20 s) until Connected,
  services (0.5 s, cached), and disconnect (2.4 s).
- The watch advertises only about every 8 s ("BLE always on" mode), and an LE connection can
  only start on an advert, so BlueZ waits through 2–3 adverts. The PC can't fix this: use
  **one connection per run**. The fast path (skipping our own advert wait when BlueZ knows
  the device) works but saves little, because BlueZ still waits for an advert itself.
- Untested ideas: whether a button press makes the watch advertise faster; skipping the
  2.4 s disconnect wait.

## Step 2: writes, 0.3.0, 2026-12-18

Built: encoders next to the decoders in `registers/*.py` (+ `clock.py`, `button.py`);
`OlleeWatch.write`, `write_verified` (read-back compare, `WriteMismatch`) and `before_write` hooks;
`ollee/ops.py` with `enable_auto_backup`, `sync`, `set_badge`, `restore`, `save_steps`.
CLI modules: `commands/write.py` (nametag, settings, worldtime, weekdays, badge, alarm, timer, faces,
button), `commands/sync.py` (sync, restore), `commands/batch.py` (one connection, stdin/file),
`steps --save/--clear`. Every write: `--dry-run`, auto-backup to `~/.local/state/ollee/backups/`,
read-back. Negative offsets (`worldtime -5:30`) are rewritten to `UTC-5:30` before argparse.

Hardware (fw 00.01.11), each change restored and the session checks the pre-test backup at the end:
nametag, config backlight + autosleep, world time, labels, badge, faces hide/favorite/order,
alarm, button clock/light all pass (`pytest tests/hardware --hw`, about 90 s with 3 reconnects).
**Finding:** `0x33` is applied, but `0x32` returns the pre-write bytes until the next connection
(`READBACK_AFTER_RECONNECT` in `registers/config.py`).

Not yet run on the watch (each needs the user's OK; the tests are opt-in via env vars):
- `sync` needs the user's location (`OLLEE_HW_LAT`/`OLLEE_HW_LON`).
- Timer writes wipe the 10 interval slots, which can't be read back (`OLLEE_HW_TIMER=1`).
- `steps --clear` deletes step history from the watch (`OLLEE_HW_CLEAR_STEPS=1`). The iPhone app
  would then never see those steps.

2026-12-18, with the user's OK, one `ollee batch` run (23 s): `sync` (the user's location,
saved in config.json), timer write and restore (the user has no interval timers yet),
`steps --save --clear` (37 records saved to ~/.local/share/ollee/steps.csv, watch at 0). Step 2 is
fully tested on hardware.

2026-12-18, remote actions on the watch: `button nametag/alarm/steps/clock/light`, `alarm --test` and
`timer --quick 0:10 --start single` were all acked; the timer status byte read 02 while running.
**Finding:** while the name tag overlay is on screen (a few seconds), the watch answers NOTHING, and
it acks `0x38 03 00 00` only when the overlay closes. Fixes in `watch.py`: writes (and the empty
0x2D commit) are never retried, only plain reads are; replies still owed after a timeout or a
`send_no_wait` are swallowed (`_late`, 60 s TTL) so they can't answer a later request for the same
target. `button nametag` uses `send_no_wait`.

The user confirmed on the watch itself (2026-12-18) that the screens, overlay, alarm tone and timer beep all happened.

## 0.4.0, 2026-12-18: firmware reverse engineering

An opencode agent decompiled the 00.01.11 firmware in Ghidra and ran out of quota before reporting.
Its work is saved in `research/` (firmware images and the Ghidra project are gitignored); the
consolidated result is `docs/FINDINGS.md`. Built from it and verified on the watch:
`get clock`, `multialarm`, `databank`, `weather` (acked, sent + cleared), `facesettings`,
`backlight` (preview). Offline-tested only: `weather --fetch` (Open-Meteo), `settings --dim/--ble-always-on/--bit`. Fixed: alarm writes used to reset the
Multi-Alarm slots. Blocked: `0x20` (factory reset / hang / erase). `unknown_30` is now
`face_settings` (old name still accepted, also in old backups).

## 0.5.0, 2026-12-20: restructure (branch `restructure`)

Agreed with the user: the package is only for interfacing with the watch; one firmware for now,
more later. Built: `firmware/` (commands.py + quirks.py, each entry with since/until; codecs/;
samples/; resolver.py), `session.py` (detects the firmware on connect; unknown firmware = reads
only, writes need `allow_unknown_firmware` / `--force-firmware`, exit code 5), `watch.py` +
`features/` (API: `w.alarm.set(...)`), `transport/`, `extras/` (Open-Meteo, CSV), `tools/`
(gen_docs, compare_firmware, file_quirk_issues). CLI unchanged. bleak is the `ble` extra.
Decision: no dataclass models; the codecs' dicts are the data shape (they are the --json contract),
a second typed copy would have to be kept in sync. compare_firmware: all 29 handlers identical on
hardware 01.04.00 / 01.05.00 / 02.02.00.

## 0.6.0, 2026-12-20: more firmware RE (branch `firmware-settings-re`, PR)

A second DeepSeek session (opencode) worked on 8 open questions and stopped without writing its report;
its notes and Ghidra output are in `research/deepseek-2026-12-20/` (local only). Claude Code checked its
leads in the firmware and finished them: all 36 settings-bit checks mapped (docs/FINDINGS.md); named
bits mute(4), lift_to_light(16), flash_on_alarm(20), night_mode(24), random_backlight(26),
motion_sensor(0); bedtime hour (+0xc0); Multi-Alarm state 2 = once; `0x29` = `ollee screen`
(hello / number / clock). Correction: bit 14 is the Counter face, not Multi-Alarm. Quirk #1: the
watch saves 0x33 from a 500 ms timer; read-back after 0.7 s works, so settings writes are now
verified in the same connection (poll up to 3 s). Still open: +0x48, weather "d", +0x7c, 0x39,
World Time +6:00.

## 0.7.0, 2026-12-20: history kinds, step goal, connection interval, clock format (pushed to main)

The user wants plain pushes to main (no PRs). From the DeepSeek session's later summary, checked in the
firmware: the history queue (0x27/0x28/0x2D) holds steps (type 0), hourly temperature in 1/100 °C (1, bit 2),
heart-rate measurements in bpm (2), Counter values (3, bit 14) and Stopwatch times (6, bit 15). `steps --save`
writes steps to steps.csv and the rest to history.csv; `--clear` only after both are on disk. The user's
steps.csv had 10 temperature rows stored as steps: moved to history.csv (backup steps.csv.bak-2026-12-20).
+0x48 = daily step goal (`facesettings --step-goal`), bit 5 = goal sound, +0x7c = clock format, 0x39 =
BLE connection interval in ms (`get connection_interval`), bits 18/25 unread. `0x38` = button events `[ALARM, MODE, LIGHT]` (0 none, 1 down, 2 up, 3 held):
`ollee press BUTTON [click|down|up|hold]`.
World Time +6:00 is the factory default (settings template 0x08039a08, `FACTORY_DEFAULTS` in
samples/fw_00_01_11.py); sync only sets the home offset. Timer slots: `ollee timer` without --slots now
rewrites the slots it last wrote (state dir timer-slots.json) instead of wiping them.
Correction 2026-12-20 (issue #2): the watch does NOT go silent during the name tag overlay. Only the
0x58 ack of "hold ALARM" (03 00 00) stays queued until the watch receives its next frame; other requests
answer normally. `Session.write_with_kick` sends a version read 0.5 s later, which releases it.
Measurement scripts: research/measure_nametag*.py.

## README status overview (2026-12-21)

The user wanted an anyps5-style overview. `tools/gen_status.py` (called from `tools/gen_docs.py`) writes
all its text into README.md between the status markers (the user wants it README-sized, so no text
inside images; the heading is the estimate itself) and docs/status/*.svg only hold tile grids and bars;
hand-maintained parts in `docs/status.toml`. Keep it current: after any change run
`python tools/gen_docs.py` (a test fails otherwise). Third DeepSeek session hit the free limit with only
the RE-ANSWERS-2.md skeleton; its Q1 notes (motion sensor ID 0x47 at reg 0x0F) are in FINDINGS. Settled by
Claude: bit 11 face-change animation, 17 sync beep, 19 step correction x0.5188, 22 double wrist gesture,
stopwatch records in ms. Open: bits 3, 21, 27; weather "d" view.

## 0.8.0b1, 2026-12-21

All understood settings bits are `settings` flags, generated from `config.SETTINGS` (bit, help,
experimental). `auto_return` is inverted (on = bit 1 clear). `sync --sunmoon-offset` is remembered in
config.json, because every sync sends it. `sync --all` = ops.sync_all: clock, Open-Meteo forecast, and
history saved to CSV without clearing. New quirk: the 0x2B read's byte 0 is "rings today" (0x08015ae8),
not the on/off byte; Command.readback_ignore=(0,) for set_alarm. Before this, `get alarm` enabled=True
on a Monday was mistaken for the alarm having been switched on. First release: v0.8.0b1, a GitHub
pre-release (not PyPI); the CLI contract may still change before 1.0.
