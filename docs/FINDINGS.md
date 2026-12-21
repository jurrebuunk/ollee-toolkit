# Firmware findings (00.01.11, hardware 01.05.00)

Static analysis of `OW-FW-APP_HW_01.05.00_FW_00.01.11.bin` from the official Android APK
(`assets/flutter_assets/assets/firmware/`). Started by an opencode agent on 2026-12-18; a second DeepSeek session on 2026-12-20 found the `0x29`
screen modes, that bit 14 belongs to the Counter face, the step goal, the `0x39` connection interval
and the clock format, and Claude Code checked and extended its leads (it ran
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
| `0x32` / `0x33` | `0x08010204` / `0x08010368` | 15 bytes: mask +0x44, auto-sleep +0x50, colour +0x4c, dim +0x26, +0x7c, +0xc0. 0x33 stages the bytes and saves them from a 500 ms timer (event 0x2a, `0x0801519e`); on the watch the read-back changes after 0.7 s | `settings` |
| `0x29` | `0x08010560` | 3 bytes `[a, b, mode]`: 1 → clock face (`0x0801b828`); 2 → face 2 "hello" greeting: h, he, hel, hell, hello with tones 2093/2637/3136/3136/4186 Hz (C7 E7 G7 G7 C8, `0x0801b858`); else → face 2 shows `a<<8|b` as `  NN  ` + "PC" (`0x0801b7e4`). Any button on face 2 → clock. Nothing saved | `ollee screen` |
| `0x38` | `0x08010a54` → event 0x2b → `0x0801520c` | 3 bytes `[ALARM, MODE, LIGHT]`, each 0 / 1 down / 2 up / 3 held; raised as the same events as the real buttons (ALARM 0x0b/0x0c/0x11, MODE 0x0d/0x0e/0x12, LIGHT 0x0f/0x10/0x13; pin handler `0x0800bb90`, hold timers `0x0800bd74`/`bd8c`/`bda4`) | `ollee press`, `ollee button` |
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

Every check goes through `0x0800dfa8(mask)`. A linear scan for `bl 0x0800dfa8` finds 36 call sites; each
was traced to the flag it sets and the code that reads that flag. Names in **bold** are exposed in the
API/CLI (`settings --mute …`), the rest are notes only.

| Bit | Checked in | Effect |
|---|---|---|
| 0 | `0x0801c740`, `0x0801bbbc`, `0x0801bc28`, `0x0801cfb4` | **motion_sensor**: switches the motion sensor on (`0x08012b48`) or off (`0x08012b24`); steps and gestures need it |
| 1 | `0x0801c9e4` | when *clear*, every face switch (event 0x30) starts a timer back to the clock face (`0x0801ce34`) |
| 2 | `0x08021ed0` (Temperature), `0x0801c740`, `0x0801c8dc` | **temperature_log**: registers the hourly handler `0x08022068` that writes a temperature record (type 1) into the history queue; also passed to the motion-sensor setup |
| 3 | `0x0801c740` → `0x08012b48` | motion sensor: picks which built-in sensor program is loaded (register tables at `0x08039c20`/`0x08039cbc`/`0x08039d5c`); the sensor reports ID `0x47` at register `0x0F`. Exact feature open |
| 21 | `0x0801c740` → `0x080125ec` | motion sensor: sets a flag (`0x400`) in the sensor config registers `0x6F`–`0x75`. Exact feature open |
| 4 | `0x0800d114` → `0x0800d0e8` | **mute**: the sound player `0x0800c760` skips sounds 0–4 (button beeps); alarm sounds (5+) still play. On the watch: while ALARM is held on the clock face (`0x080167cc`), LIGHT toggles it (`0x080166d4`) and shows "sound Y" / "sound N" |
| 5 | `0x0801c004` | **goal_sound**: event 0x2d (daily step goal reached, fired once by `0x0801bc28`) plays sound 2 |
| 6 | `0x08016894`, `0x08016cfc` | auto-sleep; `0x08016cfc` *clears* it when an alarm rings (called with 0x23 from the alarm and Multi-Alarm ring code) |
| 7–9 | `0x0801c9e4`, press `0x0801c83c`, release `0x0801c890` | **LIGHT button** (`--light`), a 3-bit code: 0 = hold only (light while held, app CONFIG_LIGHT_HOLD), 1/2/3/4/5 = 1/2/3/5/10 s, 6 = toggle, 7 = 2 s |
| 10 | `0x0801c5f8` | Heart Rate face uses its 5/10/20/30 setting (`+0x27`) and listens to event 0x1f |
| 11 | `0x080152b0` | face-change animation: each face switch calls `0x08024360`, which arms the display's scrolling animation (`0x20004fbf`, read by `0x0802438c`) |
| 12 | `0x0801c9e4` | event 0x12 → `0x0801cd4c`: from any other face, beep and go to the clock face |
| 13 | `0x08025d58` | BLE always on: switches the advertising mode (`0x08025660` on / `0x08025724` off) |
| 14 | `0x08017020` | **Counter face** (0x0D) clear handler: beep (`0x0800cc38`) and log the count as a history record type 3 (`0x08011914`). Not Multi-Alarm (earlier notes said so; wrong) |
| 15 | `0x0801dacc` | Stopwatch: log the time as a history record type 6 |
| 16 | `0x0801c9e4` | **lift_to_light**: event 0x1f (wrist gesture) → `0x0801cd6c` lights the backlight 1.5 s on the clock face |
| 17 | `0x08016894` → `0x08016b94` | beep (sound 4) when the watch wakes its Bluetooth for a sync (`0x08025660(2)`) |
| 27 | `0x08016894` | clock face: flag `0x2000495c` + button handler `0x08016df8`; open |
| 18, 25, 28–31 | – | no code reads them |
| 22 | `0x08016894` → `0x08016c78` | double wrist gesture: the first event 0x1f arms a timer, a second one in time calls `0x08014c60(1)` (likely the Favorite Glance) |
| 19 | `0x0801bbbc` → `0x0801bc28` | step correction: each sensor step counts ×0.5188 (double at `0x0801be30`), the remainder carried; the firmware's "CALP/CALM effective steps" log strings belong to this |
| 20 | `0x08015f54`, `0x080170b8`, `0x08017120`, `0x08022f88` | **flash_on_alarm**: while an alarm / Multi-Alarm slot / timer rings, `0x0801b584` flashes the light (cleared by `0x0801b5bc`) |
| 23 | `0x08015f54` | alarm face: while the alarm rings, also runs the motion-sensor handler (`0x08015b70` → `0x0801c740`) |
| 24 | `0x0801c9e4` | **night_mode**: `0x0801cba0` = "night mode and the sun is down" (`0x08021e2c`, the same day/night test the Weather face uses). Then button beeps are muted, and lift-to-light only works at night |
| 26 | `0x0800f2e4` | **random_backlight**: each time the light turns on, the colour comes from the hardware RNG (`0x0800ef68`; 0 → red) |

The user's watch: `0x024e742d` = bits 0, 2, 3, 5, 10, 12, 13, 14, 17, 18, 19, 22, 25.

Config byte 14 (`+0xc0`) is a **bedtime** hour, stored as hour + 1 (0 = off). On the hourly event 0x16
(`0x0801cf64`) at that hour, `0x0801cfb4` switches to the clock face and turns the motion sensor off until a
button is pressed. The user's watch: 2 = 01:00. Exposed as `settings --bedtime HOUR|off`.

Config byte 13 (`+0x7c`) is the **clock format**, applied by `0x08016894`: 1 → 12h flag `0x20004920` = 1,
2 → 24h (flag 0); 0 or ≥ 3 → the format stays and the clock face's button may switch it (`0x20002582`).
Every face reads the flag through `0x080167b4`. Exposed as `settings --clock-format 12h|24h|watch`.

## Factory defaults and the +6:00 World Time

`0x0800dc78` (command `0x20 01`) copies a 0x1F8-byte template at `0x08039a08` over the settings. Its values:
World Time `+0x40` = 21600 (+6:00), home offset `+0x6c` = 3600 (+1:00), mask `0x0206542d` (bits 0, 2, 3, 5,
10, 12, 14, 17, 18, 25), step goal 5000, backlight `00ff00` dim 3, auto-sleep 5 s, Heart Rate 20, clock
format 0, bedtime byte 2. **That explains World Time reading +6:00**: `0x23` (sync) only sets the home offset
`+0x6c`; the World Time offset `+0x40` keeps its factory +6:00 until set with `0x34` or on the watch.
The user's mask differs from the default only in bits 13 (BLE always on), 19 and 22.
Kept in `firmware/samples/fw_00_01_11.py` as `FACTORY_DEFAULTS`.

## History queue (0x27 / 0x28 / 0x2D)

Not just steps. `0x08011408` appends 16-byte records `[type, start, end, value]` (BE u32 in the 0x28 reply):

| Type | Written by | Record |
|---|---|---|
| 0 steps | step counter `0x0801bc28` | period start/end, value = steps |
| 1 temperature | Temperature face, hourly `0x08022068` (bit 2) | hour start/end, value = hundredths of °C (the face prints value/100 with `%4ld#C`) |
| 2 heart_rate | Heart Rate face `0x0801c420` → `0x08011946` | time, value = bpm (only 20 ≤ bpm ≤ max are logged) |
| 3 counter | Counter face clear `0x08011914` (bit 14) | time, value = count |
| 6 stopwatch | Stopwatch `0x0801dacc` (bit 15) | time, value = elapsed ms (the face divides it by 1000 and 3600) |

The user's saved history had 10 hourly type-1 records (20.3–20.6 °C indoors, 32.9 °C on the wrist), which
0.6 still stored as "steps". So temperature and heart-rate history *are* available over BLE.
The Heart Rate face has no sensor: the wearer taps along with their pulse.

## Step goal and connection interval

- `+0x48` (command `0x30`/`0x31`, first 4 bytes) is the **daily step goal** in steps: `0x0801bc28` loads it to
  `0x20004ce8` and compares today's count `0x20004ce4`; reaching it fires event 0x2d once (flag `0x20004d10`).
  The user's watch: 100 on 2026-12-18, 9000 on 2026-12-20 (changed in the app). Today's count stays in RAM;
  no command returns it.
- `0x39` is the **BLE connection interval in ms**: `0x08024eb4` stores the interval of a connection update
  (1.25 ms units × 1.25, double `0x3ff40000` at `0x0802517c`) at `0x20005482`. The firmware asks for 36 units =
  45 ms (`0x08024e14`); the user's watch reads 45.

## Multi-Alarm ringing

The minute check `0x080177b4` rings slot *i* when `state != 0` and its hour and minute match the RTC; there is
no day mask, so state 1 ("on") rings every day. For state 2 ("oS", **once**) it then sets the state to 0 and
saves the slots (`0x0800e838`): the slot rings once. The sound is byte 3 (`0x08017904`); with bit 20 the light
flashes too.

## The official app (Android, decompiled strings, 2026-12-21)

`libapp.so` from the arm64 split APK (Flutter, Dart 3.12.2, **not obfuscated**) names the settings and
explains them in its help texts. It confirms the firmware readings above and fills the gaps:

| App flag | Bit | | App flag | Bit |
|---|---|---|---|---|
| CONFIG_ACCEL_ENABLE | 0 | | CONFIG_EVENT_STOPWATCH | 15 |
| CONFIG_FACE_TIMEOUT ("Face timeout disable": jump back to Clock after 3 min) | 1 | | CONFIG_LIGHT_TILT | 16 |
| CONFIG_ACCEL_TEMP ("Enables temperature measurements") | 2 | | CONFIG_BLE_BEEP ("unique chime when Bluetooth is activated") | 17 |
| CONFIG_ACCEL_GESTURE ("motion sensing gestures like tilt to wake and tap") | 3 | | CONFIG_PEDOMETER_FILT ("Step count accuracy mode", H/L) | 19 |
| CONFIG_AUDIO_DISABLE ("Audio mute") | 4 | | CONFIG_ALARM_LIGHT | 20 |
| CONFIG_PEDOMETER_BEEP ("Step count chime", "Goal alert") | 5 | | CONFIG_BLE_TAP ("triple tap on Clock face to activate Bluetooth") | 21 |
| CONFIG_AUTOSLEEP_ON | 6 | | CONFIG_DOUBLE_GLANCE ("tilt twice … to jump to favorite face") | 22 |
| CONFIG_PULSE_TILT ("wrist tilt gesture for heart rate") | 10 | | CONFIG_FLIP_SNOOZE ("Alarm flip snooze") | 23 |
| CONFIG_ANIMATE_ENABLE ("Animations between watch faces") | 11 | | CONFIG_SUNSET_MUTE ("Night mode DND") | 24 |
| CONFIG_HOLD_FOR_HOME | 12 | | CONFIG_DISCO_LIGHT ("Backlight disco mode") | 26 |
| CONFIG_BLE_CONTINUOUS ("Bluetooth always on") | 13 | | CONFIG_SCREENSAVER ("name tag … after 30 seconds of inactivity") | 27 |
| CONFIG_EVENT_COUNTER ("Enable counter events to be stored") | 14 | | | |

The app has 26 `CONFIG_*` flags. **LIGHT_HOLD** is the "hold only" value of the LIGHT button code in bits 7–9
(the app's "Set the LIGHT button behavior": hold only, 1/2/3/5/10 seconds, toggle). **LIGHT_CORRECT**
("Backlight color correction") and **EL_BT_SAFE_MODE** fall on bits 18 and 25, which firmware 00.01.11 never
reads (its colour correction flag `0x2000215d` is only ever cleared), so they are out of scope.

The app names its commands `oap_*_req` (see the "App name" column in docs/protocol.md): 27 of the 29
targets. It never uses `0x22` (live backlight) or `0x24` (clock read). `0x29` is `oap_set_pair_code_req`: the
"PC" number screen shows a **pairing code**, the "hello" mode is the greeting.

Interval timer slots: the app can't read them either. It keeps `TimerData` in its own storage
(`package:ollee_watch/data/timerData.dart`) and merges it with the 4-byte `0x2C` reply (`mergeOapTimerData`),
the same as the toolkit's local copy.

Bluetooth advertising: in "always on" mode the watch advertises every **4 s** (`0x08025660(1)`, interval
`0x1900` × 0.625 ms). When Bluetooth is activated on the watch, by holding ALARM on the clock face
(`0x080167cc`) or a triple tap with CONFIG_BLE_TAP (sensor event 0x24, `0x080120d4`), it advertises every
**0.5 s** (`0x08025660(2)`, interval 800).

Other facts from the app:
- Weather "d" view = **humidity % (day average)**; "P" = precipitation % (day max); "F" = feels-like (day max).
  The app asks Open-Meteo for `temperature_2m_max/min, apparent_temperature_max,
  precipitation_probability_max, weather_code, uv_index_max` daily and `relative_humidity_2m` hourly.
- `+0xea` (last u16 of `0x23`) is the **lunitidal interval** for the **Tide** mode of the Sun, Moon & Tide face
  ("Settings > Time > Location & Tide"); the watch estimates the tides itself. The app gets tide data from
  worldtides.info.
- The app syncs in the background every few hours on Android (activity records, health services, weather).

## Still open

- What the "PC" number screen (`0x29`) is for in the official app.
- World Time reading +6:00 on a watch in NL.
- Forge: this firmware has no Forge service; nothing to analyse until Ollee ships one.
