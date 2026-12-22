# Ollee Watch documentation

What we know about the Ollee Watch's firmware and its Bluetooth protocol: enough to build your own app,
integration or library, or to help extend this one.

| Document | What's in it |
|---|---|
| [protocol.md](protocol.md) | Transport, framing, all 29 commands and their byte layouts |
| [settings.md](settings.md) | The settings register: every bit and field, with the official app's names |
| [quirks.md](quirks.md) | Firmware behaviour that needs special handling, and how this package handles it |
| [firmware.md](firmware.md) | Where it was all found: handler addresses, events, faces, history, the official app |
| [scripting.md](scripting.md) | The `ollee` command and Python API as a stable interface: `--json` keys, exit codes |
| [development.md](development.md) | Working on this package: tests, layout, adding features and firmware versions |

Everything is for firmware **00.01.11**. Found something new, or have a watch on other firmware or
hardware? Open an issue: a `ollee backup` and `ollee get --raw` output are the most useful things to attach.
