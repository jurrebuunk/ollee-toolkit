# Firmware findings (00.01.11, hardware 01.05.00)

Static analysis of `OW-FW-APP_HW_01.05.00_FW_00.01.11.bin` from the official Android APK
(`assets/flutter_assets/assets/firmware/`). Started by an opencode agent on 2026-12-18 (it ran
out of quota before writing anything up); checked again and finished by Claude Code the same day,
then implemented in 0.4.0 and tested on the user's watch.

The command and quirk tables in the code (`src/ollee/firmware/`) are the maintained version
of this file's results; this file keeps the evidence.

Raw material (Ghidra dumps, scripts, analysis transcripts) is kept in a local `research/` folder and is not published.
The firmware images and the Ghidra project stay local (`.gitignore`).

## Setup

- Image base **`0x08007000`** (file offset = address − 0x08007000); Cortex-M4 Thumb-2.
- Ghidra 12 headless with Java scripts (`research/ollee-re/*.java`); `q.py NCHARS FUN_xxx…`
  prints decompiled functions from the dumps. Table pointers carry the Thumb bit: decompile
  the even address. Run Ghidra jobs one at a time (the project locks).
- Command dispatcher `0x0800f3a0`: `switch (target - 0x20)`, 29 cases (`0x20`–`0x3C`).
  Replies go to target + 0x20 via `0x08011e04`; errors via `0x0800f5c0(code, target)`.
- Settings live in a 0x1F8-byte struct (RAM `0x200035ec`, loaded/committed by
  `0x080116e0` / `0x080116bc`), with accessor pairs in `0x0800dcc0`–`0x0800eae4`.

## Hardware variants

`tools/compare_firmware.py` on the three images in the APK (hardware 01.04.00, 01.05.00, 02.02.00,
all firmware 00.01.11): all 29 command handlers are identical apart from their addresses
(01.05.00 addresses are used throughout this file). Only 01.05.00 has been tested on a watch.

## Commands

| Target | Handler | What it does | Status |
|---|---|---|---|
| `0x20` | `0x0800f628` | 1 byte: `01` factory defaults (`0x0800dc78` copies the template over the settings) + reboot event; `02` endless loop; `03` erase (`0x080118d8`) | **blocked** in the library |
| `0x21` | `0x0800f6cc` | bootloader | blocked |
| `0x22` | `0x0800f7cc` | `[mode, R, G, B, dim]`: applies colour (`0x0800f0f8`, each channel `>> dim`, dim ≤ 8); mode 0 saves (+0x4c, +0x26), mode 1 saves + lights, other modes only light | `ollee backlight` |
| `0x23` | `0x0800f8c0` | clock; `0x0800d244(unix, offset, ms)` sets the RTC to **local** time; offset → +0x6c; lat/lon → +0x70/+0x74; last u16 → +0xea | existing `sync` |
| `0x24` | `0x0800fa38` | reply `u32 RTC (local epoch, LE)`, `i32 +0x6c` | `ollee get clock` |
| `0x25` | `0x0800fa98` | 33 bytes. If byte 8 (playNow) ≠ 0: only plays tone byte 6. Else saves the alarm block and bytes 13–32 = 5 Multi-Alarm slots (+0xac..+0xbf) | `alarm`, `multialarm` |
| `0x2B` | `0x0800fbbc` | read: alarm block (no playNow) + the 5 slots | `get alarm` |
| `0x30` / `0x31` | `0x08010070` / `0x08010114` | BE u32 +0x48 + u8 +0x27 | `facesettings` |
| `0x32` / `0x33` | `0x08010204` / `0x08010368` | 15 bytes: mask +0x44, auto-sleep +0x50, colour +0x4c, dim +0x26, +0x7c, +0xc0. 0x33 stages the bytes and commits them later (event 0x2a, `0x0801519e`), which is why 0x32 is stale until reconnect | `settings` |
| `0x39` | → `0x08025db8` | BE u16 at RAM `0x20005482`, written only in `0x08024eb4` (an internal radio/BLE handler) | unknown |
| `0x3A` | `0x08010b20` | 41 bytes weather → +0xc1..+0xe8 (5 × 8) and +0xe9 (no reader) | `ollee weather` |
| `0x3B` / `0x3C` | `0x08010cdc` / `0x08010db4` | databank, 220 bytes into a 504-byte flash record (the rest is zeroed on write) | `ollee databank` |

No handler reads heart-rate or temperature history; `0x27`/`0x28`/`0x2D` are the only history
commands and they carry step records.

## Faces (descriptor table at `0x0803c978`, rows `[id, enter, exit, …]`)

- **0x13 Multi-Alarm** (`0x080171cc`–`0x080179ec`): slot `[hour, minute, state, sound]`;
  validation `0x08017120` (hour ≤ 23, minute ≤ 59, state ≤ 2, sound ≤ 14). State is shown as
  `of` / `on` / `oS` after HH:MM (strings at `0x08038fa0`). Sound 0 = default alarm sound,
  1–14 = sound patterns 5–18 (`0x08017904`). Any slot with state ≠ 0 lights the alarm
  indicator (`0x080170e4`, used by `0x08015b26`). Settings bit 20 is read when the slots load,
  bit 14 when a slot rings. **Open:** what state 2 does differently from 1.
- **0x14 Weather** (`0x08023118`, render `0x08023324`): 7 views, one letter each:
  H = byte 2, L = byte 3, F = byte 7 (signed °C, `ldrsb`; F conversion `0x080232ec`),
  C = byte 4 low nibble (strings at `0x08039630`: clear/sunny by day-night, partly cloudy,
  cloudy, rainy, snow, storm, foggy; ≥ 7 "no dat"), P = byte 5 %, d = byte 6 %,
  U = byte 4 high nibble (Lo < 3, Mod < 6, Hi < 8, VHi < 11, else Ext — the UV index scale).
  The day shown is the record whose `[day, month]` matches today + N (`0x08023214`, STM32
  HAL date order). **Open:** whether "d" is humidity.
- **0x15 Databank** (`0x08017a40`, draw `0x08017b50`): entry `[icon, text[20], pad]`; empty if
  text[0] is 00/FF (`0x08017f24`); icons 1–5 drawn with glyphs P L N r S (`0x08017f68`).
- **0x0A Steps** uses +0x48 (the step counter `0x0801bc28` also keeps today's total at +0x68,
  which no BLE command returns).
- **0x0C Heart Rate** (`0x0801c040`): measures from button taps (`%4dbp`); its button cycles
  +0x27 through 5/10/20/30; used only when bit 10 is set.
- **0x11 Sun & Moon**: uses +0x6c, +0x70/+0x74 and, when not FFFF, +0xea as a minutes offset.

## Settings mask (+0x44), what the code shows

| Bit | Evidence |
|---|---|
| 0 | step counter / Heart Rate face code |
| 1 | step counter only accumulates when set (`0x0801bc28`) |
| 6 | auto-sleep (community) |
| 7–9 | combined into a 3-bit duration (1–10 s) in `0x0801c9e4` |
| 10 | Heart Rate face uses its setting (`0x0801c5f8`) |
| 13 | "BLE always on" (observed: the only bit that changed when the user enabled it) |
| 14 | checked when a Multi-Alarm slot rings |
| 20 | read when Multi-Alarm slots load |
| 21 | `0x0801c740` |

The user's watch: `0x024e742d` = bits 0, 2, 3, 5, 10, 12, 13, 14, 17, 18, 19, 22, 25.
Naming the rest needs the black-box diff (HANDOFF §4): change one setting in the official app,
compare `ollee backup` before/after.

## Still open

- Multi-Alarm state 2 ("oS"); the "d" weather view; steps value +0x48 (100); config bytes
  +0x7c and +0xc0; settings bits without a name; `0x29`; `0x39`.
- World Time reading +6:00 on a watch in NL.
- Forge: this firmware has no Forge service; nothing to analyse until Ollee ships one.
