# Feature parity: ollee toolkit vs official Ollee Watch app

Status: ✅ done · 🟡 partial · 🔜 planned · ❓ needs reverse engineering · 🚫 won't do

Confirmed: **lib** = tested against captured frames only · **watch** = tested on a real watch with this toolkit

| Official app feature | Toolkit | Command | Register | Confirmed | Step |
|---|---|---|---|---|---|
| Firmware version | ✅ hw + fw split | `ollee status` | `0x2A` | watch 01.05.0000.01.11 | 1 |
| Battery voltage + % estimate | ✅ | `ollee status` | `0x2A` | watch 01.05.0000.01.11 | 1 |
| Read alarm / hourly chime | ✅ days decoded (bit 1 = Mon) | `ollee get alarm` | `0x2B` | watch 01.05.0000.01.11 | 1 |
| Read settings (auto-sleep) | ✅ | `ollee get config` | `0x32` | watch 01.05.0000.01.11 | 1 |
| Read backlight colour | ✅ (firmware: config +0x4c) | `ollee get config` | `0x32` | watch 01.05.0000.01.11 | 1 |
| Read world time offset | ✅ (+6:00 = the factory default; sync doesn't touch it) | `ollee get weekdays` | `0x35` | watch 01.05.0000.01.11 | 1 |
| Read enabled faces + favorite + order | ✅ (byte 2 = hidden) | `ollee get faces` | `0x37` | watch 01.05.0000.01.11 | 1 |
| Read quick timer | ✅ (fw sends no interval slots) | `ollee get timer` | `0x2C` | watch 01.05.0000.01.11 | 1 |
| Block bootloader target `0x21` / guard `0x2D` | ✅ (not in app) | library + `raw` | – | lib | 1 |
| Block system command `0x20` (factory reset / hang / erase) | ✅ (not in app) | library + `raw` | – | lib | 4 |
| Firmware detection; unknown firmware = read-only (`--force-firmware`, exit code 5) | ✅ (not in app) | every command | `0x2A` | lib | 5 |
| Works on hardware 01.04.00 / 02.02.00 (same handlers as 01.05.00) | 🟡 firmware-identical, untested on a watch (not in app) | every command | – | firmware | 5 |
| Backup of all settings | ✅ (not in app) | `ollee backup` | all reads | watch 01.05.0000.01.11 | 1 |
| Sync time + timezone + location | ✅ (read back via 0x24) | `ollee sync [--lat --lon --save-location] [--badge N]` | `0x23` | watch 01.05.0000.01.11 | 2 |
| Set alarm, days, chime hours, snooze, tone, test tone (off = no days; the watch has no real on/off) | ✅ incl. `--test` (plays the tone) | `ollee alarm [on\|off] --time --days --chime --chime-hours --snooze --tone --test` | `0x25` | watch 01.05.0000.01.11 | 2 |
| Quick timer, 10 interval slots, start | ✅ slots kept locally, like the official app; incl. `--start` (read-back status byte 00 → 02 when running); always sets all 10 slots | `ollee timer --quick --slots --start` | `0x26` | watch 01.05.0000.01.11 | 2 |
| World time offset (keeps labels) | ✅ | `ollee worldtime +9` | `0x34` | watch 01.05.0000.01.11 | 2 |
| Show / hide / order faces, favorite | ✅ | `ollee faces --show --hide --order --favorite` | `0x36` | watch 01.05.0000.01.11 | 2 |
| Name tag (read) | ✅ | `ollee get nametag` | `0x2E` | watch 01.05.0000.01.11 | 1 |
| Name tag | ✅ | `ollee nametag TEXT` | `0x2F` | watch 01.05.0000.01.11 | 2 |
| Notification badge (keeps world time) | ✅ | `ollee badge N` (0 clears) | `0x34` labels | watch 01.05.0000.01.11 | 2 |
| Auto-sleep setting | ✅ (read-back waits for the delayed save) | `ollee settings --autosleep --autosleep-seconds` | `0x33` | watch 01.05.0000.01.11 | 2 |
| Backlight colour | ✅ (read-back waits for the delayed save) | `ollee settings --backlight RRGGBB` | `0x33` | watch 01.05.0000.01.11 | 2 |
| Custom weekday labels | ✅ | `ollee weekdays MO TU …` | `0x34` | watch 01.05.0000.01.11 | 2 |
| Press any button remotely (down / up / hold) | ✅ (not in app) | `ollee press alarm\|mode\|light [click\|down\|up\|hold]` | `0x38` | watch 01.05.0000.01.11 | 7 |
| Remote actions (light, clock, name tag, alarm, steps) | ✅ (the name tag's ack is released by a follow-up read) | `ollee button ACTION` | `0x38` | watch 01.05.0000.01.11 | 2 |
| Several commands, one connection | ✅ (not in app) | `ollee batch` | – | watch 01.05.0000.01.11 | 2 |
| Auto-backup before first write | ✅ (not in app) | every write command | – | watch 01.05.0000.01.11 | 2 |
| One-shot app-style sync: time, location, weather, history to CSV | ✅ | `ollee sync --all` | `0x23`, `0x3A`, `0x28` | watch 01.05.0000.01.11 | 8 |
| Tide mode: lunitidal interval (Sun, Moon & Tide face) | ✅ (remembered like the location) | `ollee sync --tide-interval MIN\|none` | `0x23` last u16 | lib | 9 |
| Settings named from the firmware (auto return, face animation, counter/stopwatch log, sync beep, step correction, double flick, …) | ✅ experimental names (write + read-back tested) | `ollee settings --<name> on\|off` | `0x33` bits 1, 10–12, 14, 15, 17, 19, 22, 23 | watch 01.05.0000.01.11 | 8 |
| Read watch clock + drift vs PC | ✅ (not in app) | `ollee get clock` | `0x24` | watch 01.05.0000.01.11 | 4 |
| Multi-Alarm face: 5 slots (time, off / on every day / once, sound) | ✅ | `ollee multialarm [N on\|off\|once --time --sound]` | `0x25`/`0x2B` bytes 13–32 | watch 01.05.0000.01.11 | 4 |
| Alarm writes keep the Multi-Alarm slots | ✅ (was a bug: reset to empty) | `ollee alarm …` | `0x25` | watch 01.05.0000.01.11 | 4 |
| Databank entries (10 × 20 chars, icon) | ✅ read + write | `ollee databank [N TEXT --icon --clear]` | `0x3C` / `0x3B` | watch 01.05.0000.01.11 | 4 |
| Weather face: 5-day forecast | ✅ (watch acks; no read exists; "d" = humidity, per the app) | `ollee weather --day/--file/--fetch/--clear` | `0x3A` | watch 01.05.0000.01.11 (acked) | 4 |
| Weather from Open-Meteo | ✅ (not in app; sends only lat/lon) | `ollee weather --fetch` | – | lib | 4 |
| Heart Rate face setting (5/10/20/30) | ✅ | `ollee facesettings --heart-rate N` | `0x30`/`0x31` | watch 01.05.0000.01.11 | 4 |
| Daily step goal | ✅ | `ollee facesettings --step-goal N` | `0x30`/`0x31` | watch 01.05.0000.01.11 | 7 |
| Step-goal sound, temperature log, clock format 12h/24h | ✅ named from the firmware | `ollee settings --goal-sound/--temperature-log on\|off --clock-format 12h\|24h\|watch` | `0x33` bits 5, 2, byte 13 | firmware | 7 |
| Backlight dimming 0–8 | ✅ | `ollee settings --dim N` | `0x33` byte 12 | lib | 4 |
| Backlight live preview / save + show | ✅ | `ollee backlight RRGGBB [--dim] [--save]` | `0x22` | watch 01.05.0000.01.11 (preview) | 4 |
| "BLE always on" toggle | ✅ bit 13 (firmware switches the advertising mode) | `ollee settings --ble-always-on on\|off` | `0x33` bit 13 | firmware | 4 |
| Mute, lift-to-light, night mode, flash on alarm, random backlight, motion sensor | ✅ named from the firmware; effects confirmed on the watch | `ollee settings --mute/--lift-to-light/--night-mode/--flash-on-alarm/--random-backlight/--motion-sensor on\|off` | `0x33` bits 4, 16, 24, 20, 26, 0 | firmware | 6 |
| Bedtime (motion sensor off at an hour until a button press) | ✅ | `ollee settings --bedtime HOUR\|off` | `0x33` byte 14 | firmware | 6 |
| Watch screen: "hello" greeting, show a number, back to clock | ✅ (not in app) | `ollee screen hello\|number N\|clock` | `0x29` | watch 01.05.0000.01.11 | 6 |
| All app settings (CONFIG_* flags) | ✅ 21 named after the app; light timing as `--bit`; LIGHT_CORRECT / EL_BT_SAFE_MODE unused by this firmware | `ollee settings --bit N=on\|off --yes-i-know` | `0x33` bits, bytes 13–14 | lib | later |
| Restore from backup (only what differs; not timer; incl. databank, Multi-Alarm, face settings) | ✅ | `ollee restore FILE [--only] [--dry-run]` | writes | watch 01.05.0000.01.11 | 2 |
| Forge: send/receive data to faces | 🔜 | `ollee forge push/listen` | Forge GATT | – | 3 |
| Forge: check / minify face | 🔜 | `ollee forge check/build` | offline | – | 3 |
| Forge: install face to slot A/B/C | ❓ use app "Load from file" | – | unknown | – | later |
| Forge App Store | 🚫 (use app / emulator) | – | cloud | – | – |
| Step history (read, no delete) | ✅ | `ollee steps` | `0x27/0x28` | watch 01.05.0000.01.11 | 1 |
| Step history: save to CSV, then clear | ✅ (clears only after the CSV is checked) | `ollee steps --save [CSV] [--clear]` | `0x2D` | watch 01.05.0000.01.11 | 2 |
| Temperature history (hourly) and heart-rate measurements | ✅ in the history queue (types 1 and 2) → history.csv | `ollee steps [--save] [--clear]` | `0x27/0x28` | watch 01.05.0000.01.11 (temperature) | 7 |
| Today's steps / live values | 🚫 today's count stays in RAM; no command returns it (firmware 00.01.11) | – | – | firmware | – |
| BLE connection interval | ✅ (not in app) | `ollee get connection_interval` | `0x39` | watch 01.05.0000.01.11 | 7 |
| Apple Health / Google Health export | 🚫 (export CSV later instead) | – | – | – | – |
| Ollee account / cloud | 🚫 | – | – | – | – |
| Background sync | 🚫 by choice (toolkit only) | – | – | – | – |
| Firmware update | 🚫 stays in the official app | – | – | – | – |

Update the **Confirmed** column to `watch` (with firmware version) as each feature is tested on hardware.
