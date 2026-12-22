# Firmware internals (00.01.11)

Where everything in [protocol.md](protocol.md) and [settings.md](settings.md) was found, for anyone who
wants to check it, extend it or port it. Addresses are for hardware 01.05.00.

## The image

- The firmware ships inside the official Android app: `assets/flutter_assets/assets/firmware/`, one image
  per hardware revision (`OW-FW-APP_HW_01.05.00_FW_00.01.11.bin`, also 01.04.00 and 02.02.00).
- STM32WB55 (Cortex-M4, Thumb-2). Image base **`0x08007000`**: file offset = address − `0x08007000`.
- Pointers in tables carry the Thumb bit: disassemble the even address.
- The three hardware images have identical command handlers apart from their addresses
  (`tools/compare_firmware.py`). Only 01.05.00 has been tested on a watch.

## Core structures

- **Command dispatcher** `0x0800f3a0`: `switch (target - 0x20)` with 29 cases (`0x20`–`0x3C`). Replies go to
  target + 0x20 via `0x08011e04`; errors via `0x0800f5c0(code, target)`.
- **Settings struct**: 0x1F8 bytes in RAM at `0x200035ec`, loaded and saved by `0x080116e0` / `0x080116bc`,
  accessors in `0x0800dcc0`–`0x0800eae4`. Offsets below are into this struct.
- **Settings bits**: every check calls `0x0800dfa8(mask)`; its 36 call sites map to the bits in
  [settings.md](settings.md).
- **Events**: `0x0800eb70` registers a handler, `0x0800ec14` removes it, `0x0800eae4` raises an event.
  Buttons: ALARM `0x0b` down / `0x0c` up / `0x11` held, MODE `0x0d` / `0x0e` / `0x12`, LIGHT `0x0f` / `0x10` /
  `0x13` (pin handler `0x0800bb90`, hold timers `0x0800bd74` / `bd8c` / `bda4`). Other events: `0x16` hourly,
  `0x1f` wrist gesture, `0x24` triple tap, `0x2a` settings save timer, `0x2b` remote button, `0x2d` step
  goal reached, `0x30` face switch.
- **Faces**: descriptor table at `0x0803c978`, rows `[id, enter, exit, …]`.

## Command handlers

| Target | Handler | Notes |
|---|---|---|
| `0x20` | `0x0800f628` | `01`: `0x0800dc78` copies the factory template over the settings, then reboots; `02`: endless loop; `03`: erase (`0x080118d8`) |
| `0x21` | `0x0800f6cc` | reboot into the update loader |
| `0x22` | `0x0800f7cc` | colour applied by `0x0800f0f8` (each channel `>> dim`); mode 0/1 save to +0x4c and +0x26 |
| `0x23` | `0x0800f8c0` | `0x0800d244(unix, offset, ms)` sets the RTC to local time; offset → +0x6c, lat/lon → +0x70/+0x74, lunitidal interval → +0xea |
| `0x24` | `0x0800fa38` | RTC + the offset at +0x6c |
| `0x25` | `0x0800fa98` | play-now byte ≠ 0: only plays the tone; else saves the alarm block and the slots at +0xac..+0xbf |
| `0x26` | – | quick timer and slots, stored at `0x20003618` / `0x20003680` by `0x0800e43c` |
| `0x27` / `0x28` / `0x2D` | – | history queue, records appended by `0x08011408` |
| `0x29` | `0x08010560` | 1 → clock face (`0x0801b828`); 2 → "hello" (`0x0801b858`, tones C7 E7 G7 G7 C8); else the "PC" number screen (`0x0801b7e4`) |
| `0x2B` | `0x0800fbbc` | alarm block (without play-now) + the slots |
| `0x2C` | `0x0800fd7c` | always 4 bytes, whatever the request carries |
| `0x30` / `0x31` | `0x08010070` / `0x08010114` | step goal +0x48 (BE u32), Heart Rate setting +0x27 |
| `0x32` / `0x33` | `0x08010204` / `0x08010368` | mask +0x44, auto-sleep +0x50, colour +0x4c, dim +0x26, clock format +0x7c, bedtime +0xc0; `0x33` saves from a 500 ms timer (event `0x2a`, `0x0801519e`) |
| `0x38` | `0x08010a54` | raises event `0x2b` → `0x0801520c`, which raises the real button events |
| `0x39` | → `0x08025db8` | u16 at `0x20005482`, set by the connection-update handler `0x08024eb4` |
| `0x3A` | `0x08010b20` | 41 bytes → +0xc1..+0xe9 (the last byte is never read) |
| `0x3B` / `0x3C` | `0x08010cdc` / `0x08010db4` | 220 bytes into a 504-byte flash record; the rest of the record is zeroed on write |

## Behaviour worth knowing

- **Bluetooth advertising**: `0x08025660(mode)`. Mode 1 ("always on", bit 13) advertises every 4 s (interval
  `0x1900` × 0.625 ms); mode 2 every 0.5 s (interval 800). Mode 2 starts when Bluetooth is activated on the
  watch: hold ALARM on the clock face (`0x080167cc` → `0x08016b94`, which also beeps with `bluetooth_chime`)
  or the triple tap (event `0x24`, raised in `0x080120d4`, with `bluetooth_tap`). `0x08025724` stops it.
- **Mute toggle on the watch**: while ALARM is held on the clock face, LIGHT is re-hooked to `0x080166d4`,
  which flips bit 4 and shows "sound Y" / "sound N". Releasing ALARM restores LIGHT. A remote `0x38` hold
  without its release leaves the watch in this state.
- **Factory defaults**: the template at `0x08039a08`. World Time +0x40 = 21600 (+6:00), home offset
  +0x6c = 3600, mask `0x0206542d`, step goal 5000, backlight `00ff00` dim 3, auto-sleep 5 s, Heart Rate 20,
  clock format 0, bedtime byte 2. Sync (`0x23`) never touches the World Time offset, which is why a new
  watch shows +6:00 on that face.
- **Clock format** (+0x7c), applied by `0x08016894`: 1 → 12h flag `0x20004920` = 1; 2 → 24h; 0 or ≥ 3 leaves
  it and lets the clock face's button switch it (`0x20002582`). Every face reads the flag via `0x080167b4`.
- **Bedtime** (+0xc0, hour + 1): on the hourly event at that hour `0x0801cfb4` goes to the clock face and
  turns the motion sensor off until a button is pressed.
- **Step goal**: `0x0801bc28` compares today's count (`0x20004ce4`, not readable over BLE) with +0x48 and
  raises event `0x2d` once (flag `0x20004d10`).
- **Connection interval**: the firmware asks for 36 × 1.25 ms = 45 ms (`0x08024e14`).

## Faces

- **Multi-Alarm** (`0x13`, `0x080171cc`–`0x080179ec`): validation `0x08017120` (hour ≤ 23, minute ≤ 59,
  state ≤ 2, sound ≤ 14). The minute check `0x080177b4` rings a slot when its state ≠ 0 and the time
  matches; there's no day mask. State 2 is reset to 0 after ringing and saved (`0x0800e838`). Sound 0 =
  default, 1–14 = patterns 5–18 (`0x08017904`). Any active slot lights the alarm indicator (`0x080170e4`).
- **Weather** (`0x14`, `0x08023118`, drawn by `0x08023324`): views H (high), L (low), F (feels-like, signed;
  °F via `0x080232ec`), C (condition, strings at `0x08039630`; ≥ 7 = "no dat"), P (rain %), d (humidity %),
  U (UV: Lo < 3, Mod < 6, Hi < 8, VHi < 11, else Ext). Shows the record whose `[day, month]` matches
  today + N (`0x08023214`).
- **Databank** (`0x15`, `0x08017a40`, drawn by `0x08017b50`): empty if the text starts with `00`/`FF`
  (`0x08017f24`); icons 1–5 are the glyphs P L N r S (`0x08017f68`).
- **Steps** (`0x0A`): today's total is kept at +0x68 and in RAM; only finished periods reach the history.
- **Heart Rate** (`0x0C`, `0x0801c040`): no sensor; the wearer taps along and it prints `%4dbp`. Its button
  cycles +0x27 through 5/10/20/30.
- **Sun, Moon & Tide** (`0x11`): uses +0x6c, +0x70/+0x74 and +0xea (Tide mode; `FFFF` = unset).

## History records

`0x08011408` appends 16-byte records `[type, start, end, value]`:

| Type | Written by |
|---|---|
| 0 steps | the step counter `0x0801bc28` (step accuracy: × 0.5188 with bit 19, double at `0x0801be30`) |
| 1 temperature | hourly, `0x08022068` (bit 2); hundredths of °C (the face prints `%4ld#C`) |
| 2 heart rate | the Heart Rate face, `0x0801c420` → `0x08011946`; only 20 ≤ bpm ≤ max |
| 3 counter | the Counter face's clear, `0x08011914` (bit 14) |
| 6 stopwatch | the Stopwatch, `0x0801dacc` (bit 15); milliseconds |

## The official app

The Android app is Flutter (Dart 3.12.2) and not obfuscated: `libapp.so` in the arm64 split APK has
readable strings. It gave:

- **Names**: its `CONFIG_*` flags and help texts name every settings bit ([settings.md](settings.md)); its
  `oap_*_req` names cover 27 of the 29 commands ([protocol.md](protocol.md)). It never uses `0x22` or `0x24`.
- **Pairing**: `0x29` is `oap_set_pair_code_req`; the "PC" screen shows a pairing code.
- **Timer slots**: the app can't read them either; it keeps `TimerData` locally and merges it with the
  4-byte `0x2C` reply (`mergeOapTimerData`).
- **Weather**: it fetches Open-Meteo `temperature_2m_max/min`, `apparent_temperature_max`,
  `precipitation_probability_max`, `weather_code`, `uv_index_max` (daily) and `relative_humidity_2m`
  (hourly, averaged for the "d" view).
- **Tide**: the last u16 of `0x23` is the lunitidal interval from "Settings > Time > Location & Tide"
  (tide data from worldtides.info); the watch computes the tides itself.
- **Unused flags**: `LIGHT_CORRECT` and `EL_BT_SAFE_MODE` fall on bits 18 and 25, which this firmware never
  reads.

## Tools

- `tools/compare_firmware.py OLD.bin NEW.bin`: lists the command handlers that changed between two images,
  the first step for supporting a new firmware.
- `ollee frame TARGET [HEX]` / `ollee frame --decode HEX`: build and decode frames offline.
- `ollee raw read|send|listen`: talk to the watch frame by frame.
