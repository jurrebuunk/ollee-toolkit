# Changelog

All versions target Ollee Watch firmware **00.01.11** (tested on hardware 01.05.00).
From 1.0.0rc1 the CLI, `--json` output, exit codes and Python API are the stable interface
([docs/scripting.md](docs/scripting.md)); release candidates only change them to fix problems.

## 1.0.0rc2 — 2026-12-22 (release candidate)

- **Breaking (`--json`)**: one form per value. Removed `reported` (version), `world_time_offset` (use
  `world_time_offset_seconds`), `quick_timer` (use `quick_timer_seconds`). History records: `value` is in
  the kind's unit (steps, °C, bpm, count, seconds); `steps`, `temperature_c`, `bpm`, `count`, `elapsed_s`,
  `start_epoch` and `end_epoch` are gone. The history CSV columns are unchanged.
- README: "Coverage" tile grids are back (no percentages).

## 1.0.0rc1 — 2026-12-22 (release candidate)

Names and structure reviewed and frozen for scripting. **Breaking renames** (no aliases):

- Commands: `steps` → `history`, `multialarm` → `multi-alarm`, `facesettings` → `face-settings`,
  `worldtime` → `world-time`; `button` is gone (`press` covers it: `press light`, `press mode hold`, …).
- Registers: `get config` → `get settings`, `get activity` → `get history`; command names `set_config` →
  `set_settings`, `commit_activity` → `clear_history`, `activity_record` → `history_record`.
- `--json` keys: version `firmware` is now the firmware version (`00.01.11`), with `hardware` and
  `reported` (the raw string); `battery_v` removed. Settings `settings_mask` → `mask`, `backlight_rgb` →
  `backlight_color` (`rrggbb`, no `#`). Weekdays `world_time_offset_s` → `world_time_offset_seconds`.
  Timer `mode_byte` → `running` + `state`. Faces `enabled` → `shown`; the faces `header` and per-face `raw`
  are gone. History `pending_records` → `count`, record `type_flags` → `type` (also the CSV column; existing
  CSVs with the old header are refused rather than mixed); `committed` removed. Alarm `day_mask` removed
  (`days` has it). World-time writes are keyed `world_time`.
- Every write result has `command` (the command name).
- Python: `w.steps` → `w.history` (`read`, `save`, `count`), `w.multialarm` → `w.multi_alarm`,
  `weekdays.set_worldtime` → `set_world_time`, `Session.activity` / `commit_activity` →
  `read_history_records` / `clear_history`. `settings.set(backlight=)` and `backlight.show()` take `"rrggbb"`.

Fixes:

- Remote button presses are complete gestures: `press X hold` ends with the release. An unreleased "hold
  ALARM" used to leave LIGHT acting as the sound toggle ("sound Y/N") on the clock face, muting the watch.
- `--fake` no longer writes to the real history CSVs, backups or timer cache.
- The timer write's read-back compares the running state correctly; no warning on `timer --dry-run`.
- The fake watch keeps the clock you set, so `sync --fake` verifies.
- Text output hides `raw` and `confidence` (use `--raw`, or `--json`).
- `--json` errors are JSON for every error kind.

Docs:

- README rewritten for users. `docs/` is now a reference for anyone building on the protocol:
  `protocol.md` (all commands and byte layouts), `settings.md` (every bit and field, generated),
  `firmware.md` (evidence), `quirks.md`, and `scripting.md` (CLI and `--json` reference, generated).
  Progress tracking moved out of the repository.
- The command table lists the official app's name for each command (`oap_*`). `0x29` is the pairing
  screen (`oap_set_pair_code_req`), command `set_pair_code`.
- The interval timer slots can't be read by the official app either: it keeps them locally, like this
  package.
- Holding ALARM on the clock face (or the triple tap) makes the watch advertise every 0.5 s instead of 4 s;
  the "watch not found" message says so.

## 0.9.0b1 — 2026-12-21

- Settings named after the official app (decompiled `libapp.so`): new `--gestures` (bit 3),
  `--bluetooth-tap` (bit 21), `--screensaver` (bit 27), `--hold-for-home` (bit 12); renamed
  `heart_rate_auto`→`heart_rate_tilt`, `timeout_to_clock`→`hold_for_home`, `sync_beep`→`bluetooth_chime`,
  `step_correction`→`step_accuracy`, `double_flick`→`favorite_glance`, `alarm_motion`→`flip_snooze`
  Nothing is experimental any more except `bluetooth_tap`'s bit.
- `sync --sunmoon-offset` is really the Tide mode's lunitidal interval: now `--tide-interval`.
- No backwards compatibility before 1.0, so old names are gone: the previous setting flags, `--sunmoon-offset`,
  `facesettings --steps`, `get temperature/unknown_*`, `OlleeWatch`, `ops.save_steps/set_badge`, the `steps_setting`,
  `byte_7c`, `byte_c0`, `ble_always_on_probably` and alarm `enabled` keys, and the Multi-Alarm state `os`.
  `--autosleep` and `--ble-always-on` are ordinary generated settings; restore ignores bytes the watch computes.
- Forge is shown in the status overview but no longer counted in the estimate.
- Weather "d" confirmed as humidity.
- `settings --light hold|1|2|3|5|10|toggle`: the LIGHT button behaviour (bits 7–9); replaces the
  `light_code` / `light_seconds` output keys with `light`.
- `alarm off` clears the alarm's days (the watch ignores its on/off byte, tested), `alarm on` restores them.
- Nix flake: `packages.default` (the `ollee` command), `overlays.default` (`pkgs.ollee`,
  `python3Packages.ollee`) and a dev shell; checks run the offline tests.
- GitHub Actions CI: offline tests on Python 3.10 and 3.12, plus the Nix build.
- Documentation cleanup: `docs/DEVELOPMENT.md` replaces `docs/HANDOFF.md`; the README is for users only.
- Fake watch answers the version read in the real layout.

## 0.8.0b1 — 2026-12-21 (first pre-release)

- Every understood settings bit is a `settings` flag, generated from `config.SETTINGS`; names inferred
  from the firmware are marked experimental (`auto_return`, `face_animation`, `timeout_to_clock`,
  `counter_log`, `stopwatch_log`, `sync_beep`, `step_correction`, `double_flick`, `alarm_motion`,
  `heart_rate_auto`).
- `sync --sunmoon-offset MIN|none` (remembered); `sync --all`: clock + Open-Meteo forecast + history to
  CSV over one connection. The clock write is verified through `0x24`.
- Quirk `alarm_reads_rings_today` (#11): byte 0 of the alarm read is "today is in the day mask", not the
  on/off byte; read-back checks ignore it; `get alarm` adds `rings_today`.
- README status overview: estimated completion, per-area bars and tile grids (`tools/gen_status.py`).

## 0.7.0 — 2026-12-20

- History queue decoded beyond steps: hourly temperature (1/100 °C), heart-rate measurements, Counter and
  Stopwatch records; `steps --save` writes steps to `steps.csv` and the rest to `history.csv`; `--clear`
  only after everything is on disk. Records also carry UTC times (#7).
- Daily step goal (`facesettings --step-goal`), clock format, goal sound, temperature log settings;
  `get connection_interval` (`0x39`, BLE interval in ms).
- `ollee press` (any button event via `0x38`); `ollee button nametag` verified via a follow-up read (#2).
- World Time +6:00 explained (factory default); `ollee timer` keeps the interval slots it last wrote (#4).

## 0.6.0 — 2026-12-20

- Settings bits mapped from the firmware; named: mute, lift-to-light, night mode, flash on alarm, random
  backlight, motion sensor; `--bedtime`.
- Multi-Alarm state 2 = once; `ollee screen hello|number|clock` (`0x29`).
- Settings writes verified in the same connection (the watch saves them ~0.5 s later) (#1).

## 0.5.0 — 2026-12-20

- Restructure: per-firmware command and quirk tables with version ranges, firmware detection (unknown
  firmware is read-only unless `--force-firmware`, exit code 5), `Watch` API with feature accessors,
  `tools/` (doc generator, firmware comparison, quirk issue filer). CLI unchanged.

## 0.4.0 — 2026-12-18

- From the first firmware analysis: clock read, Multi-Alarm slots, Databank, Weather, Steps/Heart Rate
  face settings, live backlight; `0x20` blocked; alarm writes no longer wipe the Multi-Alarm slots.

## 0.3.0 and earlier — 2026-12-17/18

- Protocol, read-only CLI, then writes (sync, alarm, timer, faces, name tag, settings, weekdays, badge,
  remote buttons, step history), backup/restore, batch mode; all verified on a real watch.
