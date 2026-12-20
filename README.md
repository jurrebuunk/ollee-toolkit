# ollee: talk to an Ollee Watch from Python

Unofficial Python package for the [Ollee Watch](https://www.olleewatch.com): a complete, safe
interface to the watch firmware's BLE command set, with the `ollee` command line on top.
Built from the community protocol work and a static analysis of the firmware image that ships
in the official app (`docs/FINDINGS.md`). Firmware updates stay in the official app; this package
never writes firmware.

- Commands: **[docs/protocol.md](docs/protocol.md)** (all 29, generated from the code)
- Quirks and their workarounds: **[docs/QUIRKS.md](docs/QUIRKS.md)**
- Coverage vs the official app: **[docs/FEATURES.md](docs/FEATURES.md)**

Supported firmware: **00.01.11** (hardware 01.04.00 / 01.05.00 / 02.02.00 have identical command
handlers; tested on 01.05.00). Other firmware: reads work, writes are refused unless
`--force-firmware`, because commands may have changed.

## Status

![Reverse engineering status](docs/status.svg?v=a7a244a6)

The headline percentage is an estimate: each tile counts 100% when implemented (green), 70% when understood
but not exposed (blue), 40% when partly understood (amber) and 0% when open (grey); unused tiles (dark) don't
count. Areas are weighted (commands, app features and Forge 3, settings 2, faces and history 1). Forge is
goal 2 of the project and waits on firmware Ollee hasn't shipped, which is most of the gap.

Quirks are a cost, not progress: every red tile is firmware behaviour the toolkit has to work around, so
fewer is better. They don't count towards the percentage. Details: [docs/FINDINGS.md](docs/FINDINGS.md)
(firmware evidence), [docs/protocol.md](docs/protocol.md), [docs/QUIRKS.md](docs/QUIRKS.md),
[docs/FEATURES.md](docs/FEATURES.md).

**Updating it:** commands, settings bits, history types and quirks come from the code
(`src/ollee/firmware/`), app parity from `docs/FEATURES.md`, settings fields and faces from
[`docs/status.toml`](docs/status.toml). Change those, then run `python tools/gen_docs.py`
(a test fails while the image is out of date).

## Install

Needs Python 3.10+ and, for Bluetooth, BlueZ (any normal Linux desktop has it).

```sh
python -m venv ~/.venvs/ollee && . ~/.venvs/ollee/bin/activate
pip install './ollee-toolkit[ble]'   # [ble] = Bluetooth (bleak); without it: offline codecs + fake watch only
ollee --version
```

## First run

```sh
ollee status --fake        # try everything without a watch
ollee scan --save          # waits up to 30 s; the watch advertises in short bursts
ollee status               # firmware + battery
ollee get                  # every readable register
ollee backup               # writes ollee-backup-<date>.json
```

The official app may hold the watch's only connection. Close it (or turn off Bluetooth on
the phone) before connecting from Linux.

## CLI

| Command | What it does |
|---|---|
| `ollee scan [--all] [--save]` | find watches; `--save` stores the best match |
| `ollee use ADDR` | set the default watch |
| `ollee status` | firmware version and battery |
| `ollee steps [--limit N]` | show the history queue: steps, hourly temperature, heart-rate measurements, counter, stopwatch (read-only) |
| `ollee steps --save [CSV] [--clear]` | append history to CSV: steps to `steps.csv`, temperature / heart rate / counter / stopwatch to `history.csv` (default `~/.local/share/ollee/`); `--clear` then deletes them from the watch |
| `ollee get [REG…] [--list] [--raw]` | read registers (`version clock alarm timer nametag activity face_settings config weekdays faces databank …`) |
| `ollee backup [-o FILE\|-]` | JSON snapshot of all readable registers |
| `ollee nametag TEXT` | name tag, ≤ 6 chars |
| `ollee settings [--autosleep on\|off] [--autosleep-seconds N] [--backlight RRGGBB] [--dim 0-8] [--mute/--lift-to-light/--night-mode/--flash-on-alarm/--random-backlight/--motion-sensor/--goal-sound/--temperature-log/--ble-always-on on\|off] [--clock-format 12h\|24h\|watch] [--bedtime HOUR\|off] [--bit N=on\|off --yes-i-know]` | settings (read-modify-write) |
| `ollee worldtime OFFSET` | World Time face, e.g. `+9`, `-5:30` |
| `ollee weekdays [L1 … L7]` | weekday labels (none = MO … SU) |
| `ollee badge N` | notification count in the weekday cells, `0` clears |
| `ollee alarm [on\|off] [--time HH:MM] [--days …] [--chime on\|off] [--chime-hours 6-19] [--snooze …] [--tone N] [--test]` | daily alarm and hourly chime |
| `ollee multialarm [SLOT [on\|off\|once] [--time HH:MM] [--sound 0-14]]` | Multi-Alarm face, 5 slots: on = every day, once = rings once (no slot = show) |
| `ollee databank [SLOT TEXT] [--icon 0-5] [--clear]` | Databank face, 10 × 20 chars (no slot = show) |
| `ollee weather --day DATE,high=,low=,cond=,… \| --file JSON \| --fetch [--lat --lon] \| --clear` | 5-day forecast for the Weather face (`--fetch` uses Open-Meteo) |
| `ollee facesettings [--step-goal STEPS] [--heart-rate 5\|10\|20\|30]` | daily step goal, Heart Rate face setting |
| `ollee backlight RRGGBB [--dim 0-8] [--save]` | light the backlight in a colour now (preview unless `--save`) |
| `ollee timer [--quick 5:00] [--slots 1:00,0:30,…] [--start save\|single\|interval]` | timer; always writes all 10 slots |
| `ollee faces [--show F,…] [--hide F,…] [--order F,…] [--favorite F\|none]` | faces |
| `ollee button light\|clock\|nametag\|alarm\|steps` | remote action (named presses) |
| `ollee press alarm\|mode\|light [click\|down\|up\|hold]` | press any button remotely |
| `ollee screen hello\|number N\|clock` | "hello" greeting with chime, show a number, or the clock face |
| `ollee sync [--lat X --lon Y [--save-location]] [--badge N]` | clock + timezone + location in one go |
| `ollee restore FILE [--only REGS] [--dry-run]` | write back what differs from a backup |
| `ollee batch [FILE\|-] [--keep-going]` | several commands over ONE connection |
| `ollee gatt` | list the watch's Bluetooth services (spot Forge support) |
| `ollee frame TARGET [HEX]` / `--decode HEX` | build or decode frames offline |
| `ollee raw read TARGET` | bare read of any register |
| `ollee raw send TARGET [HEX] [--dry-run] [--yes-i-know]` | send any frame |
| `ollee raw listen [--seconds N]` | print every frame the watch sends |

Global flags: `--json`, `--fake`, `--address/-a` (or `$OLLEE_ADDRESS`), `--timeout`, `--force-firmware`, `-v`/`-vv`.

Exit codes: `0` ok · `1` error · `2` usage · `3` watch not found / no reply · `4` Bluetooth error ·
`5` unsupported firmware (the command doesn't exist there, or it's a write on unverified firmware).

### Bash

```sh
mv=$(ollee status --json | jq .battery_mv)
[ "$mv" -lt 2600 ] && notify-send "Ollee battery low: ${mv} mV"
```

## Library

```python
import asyncio
import ollee

async def main():
    async with ollee.connect("00:80:E1:XX:XX:XX") as w:   # reads the version, picks the firmware rules
        print(w.firmware.describe())                       # {'firmware': '00.01.11', 'known': True, ...}
        print(await w.status())                            # battery, versions
        await w.alarm.set(time="07:00", enabled=True)      # read-modify-write, read back, verified
        await w.multialarm.set_slot(2, time="06:15", state="on")
        await w.databank.set(3, "Buy milk")
        await w.weather.set([{"date": "2026-12-20", "high": 6, "low": 1, "condition": "rain"}])
        print(await w.alarm.set(time="06:30", dry_run=True))  # only shows what would be sent
        snapshot = await w.backup()

asyncio.run(main())
```

Feature accessors: `clock alarm multialarm timer settings backlight faces nametag face_settings
button weekdays databank weather steps`. Lower level: `w.read(name)`, `w.write_command(name, payload)`,
`w.request(target, payload)`. `ollee.Watch(ollee.FakeLink())` is a fake watch for tests; any object
with `connect/disconnect/write/on_notify` works as a link.

### Layout

```
src/ollee/
  protocol.py     frames, CRC, chunks (same on every firmware)
  transport/      BleakLink (Bluetooth), FakeLink
  firmware/       per-version knowledge, one flat table each:
    commands.py   all commands, each with since/until firmware
    quirks.py     behaviour that needs workarounds, each with since/until
    codecs/       byte layouts per feature (every version of a format side by side)
    samples/      real payloads per verified firmware (tests + fake watch)
    resolver.py   version -> the commands and quirks that apply
  session.py      request/reply, safety guard, firmware detection
  watch.py        Watch = session + features/ (the API above)
  ops.py          multi-step jobs: sync, restore, auto-backup
  extras/         not protocol: Open-Meteo weather, step CSV
src/ollee_cli/    the `ollee` command (only calls the library)
tools/            gen_docs.py, compare_firmware.py, file_quirk_issues.py
```

### Adding a firmware version

1. Get the new image from the official APK (`assets/flutter_assets/assets/firmware/`) and run
   `python tools/compare_firmware.py OLD.bin NEW.bin` (needs `pip install '.[re]'`). It lists the
   command handlers that changed.
2. For each changed command: set `until="<new>"` on its entry in `firmware/commands.py`, add a new
   entry with `since="<new>"`, and put the new codec functions next to the old ones in `codecs/`.
   Same for quirks in `firmware/quirks.py`. Unchanged commands need nothing.
3. Add `firmware/samples/fw_XX_XX_XX.py` with payloads read from a watch on that firmware and list
   it in `samples/__init__.py` (this marks the version verified, which enables writes).
4. `pytest` (round-trips every sample), `pytest tests/hardware --hw`, `python tools/gen_docs.py`.

## Development

```sh
pip install -e '.[dev]' && pytest     # core, firmware tables, CLI against the fake watch
python tools/gen_docs.py              # after changing commands.py or quirks.py (a test checks this)
```

## License

GPL-3.0-or-later (derived from FreeOllee-Faces). Not affiliated with Ollee Technologies Inc.

## Tests

```sh
pytest                              # fast: protocol + fake watch, no Bluetooth
pytest tests/hardware --hw -v -s    # real watch over one connection; every change is restored (~2 min)
```

## Writes are safe by default

- Every write command takes `--dry-run`. Shared registers are read-modify-write.
- The first write of a run saves a full backup to `~/.local/state/ollee/backups/` (skip with `--no-backup`).
- After a write the register is read back and compared. Settings (`0x33`) are saved by the watch about
  0.5 s after the write, so their read-back waits up to 3 s for it (see `docs/QUIRKS.md`).
- `0x20` (factory reset / hang / erase) and `0x21` (bootloader) are always refused. The step-history delete only runs from `steps --clear`, after the CSV
  has been written and checked.
- Connecting takes about 20 s (the watch advertises about every 8 s); requests take about 100 ms. Use `batch` or `sync` to do
  several things in one connection.
