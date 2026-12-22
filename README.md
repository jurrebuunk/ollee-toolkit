# ollee

Control your [Ollee Watch](https://www.olleewatch.com) from Linux: a command line tool and Python
library that does everything the official app does over Bluetooth, and a bit more.

```console
$ ollee status
firmware: 00.01.11
hardware: 01.05.00
reported: 01.05.0000.01.11
battery_mv: 2843
battery_percent: 74

$ ollee nametag HELLO
nametag: written and read back OK
  text: HELLO
```

- **Everything the app can set**: alarm and hourly chime, Multi-Alarm, timers, faces, name tag, every
  setting, backlight colour, step goal, World Time, Databank, weather forecast.
- **Your data**: step, temperature, heart-rate, counter and stopwatch history, saved to CSV.
- **Safe**: every change is read back from the watch and checked, a backup is made before the first change,
  and commands that could reset or brick the watch are refused.
- **Scriptable**: `--json` everywhere, stable exit codes, a fake watch for testing
  ([scripting guide](docs/scripting.md)).
- **No app or account needed**, no background service: it does what you run, then exits.

Supported: firmware **00.01.11** (the current one), tested on hardware 01.05.00. On other firmware it reads
but refuses to write. Not affiliated with Ollee.

## Install

**Nix** (NixOS or any flake setup):

```sh
nix run github:jurrebuunk/ollee-toolkit -- status      # try it
nix profile install github:jurrebuunk/ollee-toolkit    # install the `ollee` command
```

In a NixOS configuration, add the input and the overlay, then use `pkgs.ollee` (the command) or
`python3Packages.ollee` (the library):

```nix
{
  inputs.ollee.url = "github:jurrebuunk/ollee-toolkit";
  outputs = { nixpkgs, ollee, ... }: {
    nixosConfigurations.myhost = nixpkgs.lib.nixosSystem {
      modules = [
        { nixpkgs.overlays = [ ollee.overlays.default ]; }
        ({ pkgs, ... }: { environment.systemPackages = [ pkgs.ollee ]; })
      ];
    };
  };
}
```

**pip**: Python 3.10+ and BlueZ. Install a wheel from the
[releases](https://github.com/jurrebuunk/ollee-toolkit/releases) page, or from a checkout:

```sh
pip install './ollee-toolkit[ble]'
```

## Getting started

1. Close the official app or turn off your phone's Bluetooth: the watch talks to one device at a time.
2. Find your watch and remember it:

   ```sh
   ollee scan --save
   ```

   Hold ALARM on the clock face to make the watch easier to find.
3. Check it works, and make a backup:

   ```sh
   ollee status
   ollee backup
   ```

Every connection takes a few seconds, so commands that do several things at once save time:
`ollee sync --all`, or `ollee batch` with a list of commands.

## Everyday use

```sh
ollee sync --lat 52.37 --lon 4.90 --save-location   # clock, time zone, location (once, then remembered)
ollee sync --all                                     # clock + weather forecast + history to CSV

ollee alarm on --time 07:00 --days mon,tue,wed,thu,fri
ollee alarm off
ollee multi-alarm 1 once --time 06:15
ollee timer --quick 25:00 --start single

ollee settings --mute off --lift-to-light on --night-mode on
ollee settings --backlight ff8800 --light 3
ollee settings --help                                # every setting

ollee faces --hide poker,blackjack --favorite weather
ollee nametag HELLO
ollee databank 1 "Locker 42" --icon 1
ollee face-settings --step-goal 8000

ollee history                                        # what's waiting on the watch
ollee history --save --clear                         # save to CSV, then clear the watch
```

Add `--dry-run` to see what a change would send without sending it. `ollee --help` lists every command;
[docs/scripting.md](docs/scripting.md) has them all with their `--json` output.

If something goes wrong, `ollee restore FILE` writes back a backup. Automatic backups are in
`~/.local/state/ollee/backups/`.

## Python

```python
import asyncio
import ollee

async def main():
    async with ollee.connect("00:80:E1:XX:XX:XX") as w:
        print(await w.status())
        await w.alarm.set(time="07:00", days=["Mon", "Tue", "Wed", "Thu", "Fri"])
        await w.settings.set(named={"lift_to_light": True}, backlight="ff8800")
        for record in (await w.history.read())["records"]:
            print(record["kind"], record["start"], record["value"])

asyncio.run(main())
```

More in [docs/scripting.md](docs/scripting.md).

## How it works, and building your own

The Ollee Watch speaks a small protocol over Bluetooth Low Energy. Everything this package knows about it is
documented for anyone who wants to build something similar:

- [Protocol](docs/protocol.md): framing, all 29 commands, byte layouts
- [Settings](docs/settings.md): every settings bit, with the official app's names
- [Quirks](docs/quirks.md): firmware behaviour to watch out for
- [Firmware internals](docs/firmware.md): where each fact was found in the firmware image

It builds on community work: [FreeOllee](https://github.com/Arthur86000/FreeOllee),
[FreeOllee-Faces](https://github.com/kenblizzardcaron/FreeOllee-Faces),
[Gadgetbridge](https://gadgetbridge.org/internals/specifics/ollee-protocol/),
[Benjamin Ali's write-up](https://benjaminali.com/writeups/casio-f91w-ollee-firmware/) and
[openOllee](https://github.com/Felix-Lanz/openOllee), extended by analysing the firmware image and the
official app.

## Coverage

Everything the firmware offers, tile by tile: commands, settings, faces, history, the official app's
features, and the quirks that need special handling (fewer is better). Hover a tile for details.

<!-- status:begin (generated by tools/gen_docs.py) -->
**Firmware commands**

![Firmware commands](docs/status/firmware-commands.svg?v=ab661879)

**Settings bits**

![Settings bits](docs/status/settings-bits.svg?v=3d2d4619)

**Settings fields**

![Settings fields](docs/status/settings-fields.svg?v=cd15243c)

**Watch faces**

![Watch faces](docs/status/watch-faces.svg?v=2b603bac)

**Official app features**

![Official app features](docs/status/official-app-features.svg?v=7f5fbd3c)

**History record types**

![History record types](docs/status/history-record-types.svg?v=f4b29f52)

**Forge (waiting for Ollee firmware)**

![Forge (waiting for Ollee firmware)](docs/status/forge.svg?v=ad816a1e)

**Firmware quirks**

![Firmware quirks](docs/status/firmware-quirks.svg?v=7a5d8d66)

🟩 supported · ⬜ open · ⬛ nothing to do · 🟥 firmware limit · 🟥 needs a workaround · 🟧 odd encoding
<!-- status:end -->

## Contributing

Bug reports, watches on other firmware or hardware, and protocol findings are all welcome: open an issue.
Working on the code: [docs/development.md](docs/development.md). Changes per version:
[CHANGELOG.md](CHANGELOG.md).

## License

GPL-3.0-or-later. Not affiliated with Ollee Technologies Inc.
