# CLAUDE.md: notes for agents working on ollee-toolkit

Read this, then README.md and docs/development.md. History per version: CHANGELOG.md.

## Goal

A complete, safe Python interface (library + `ollee` CLI) to the Ollee Watch firmware's BLE command set,
with support per firmware version. It replaces the official app for day-to-day use; official-app parity
(docs/status.toml "Official app features"; detail in research/tracking/FEATURES.md) is a checklist, not the definition of done. Goal 2 is Forge (custom faces) once Ollee
ships Forge firmware. Supported now: firmware 00.01.11; other firmware is read-only unless forced.

## Working with the user

- They are on NixOS, use an iPhone, own an Ollee Watch (hardware 01.05.00). Keep answers short.
- Push straight to `main` (no PRs). Public repo: github.com/jurrebuunk/ollee-toolkit.
- It's a toolkit: no daemon, no background sync, no automation. One-shot commands only.
- Never flash or modify firmware (bricking risk). Never send `0x20` or `0x21` (the code refuses both).
- Odd firmware behaviour becomes a quirk in `firmware/quirks.py` with a GitHub issue
  (`tools/file_quirk_issues.py`), never a silent special case. Fewer quirks is better.
- Releases are GitHub releases only (not PyPI); NixOS users use the flake.

## Rules of the codebase

- Firmware knowledge is data: `firmware/commands.py` and `firmware/quirks.py`, each entry with
  `since`/`until`. No per-version inheritance.
- The codecs' dicts are the `--json` contract (docs/scripting.md). Since 1.0.0rc1 the CLI, `--json` keys,
  exit codes and Python API are frozen for scripting: change them only to fix problems found during the
  release candidates, and list every change in CHANGELOG.md. Still no aliases or old keys before 1.0.
- Every write: read-modify-write where shared, `--dry-run`, auto-backup, read-back verified.
- After changing commands, quirks, settings or CLI commands: `python tools/gen_docs.py` (regenerates the
  tables in docs/protocol.md, docs/settings.md, docs/scripting.md and docs/quirks.md; a test checks it).
- Public docs (README, docs/) are for users and for people building on the protocol: facts, not project
  history. The README "Coverage" grids (tools/gen_status.py, docs/status.toml) show tiles only: no
  percentages or estimates (the user asked). The detailed app-parity table is local in research/tracking/.
- `--fake` never touches the real data/state dirs (main.py points XDG_*_HOME at a temp dir).
- Exit codes: 0 ok, 1 error, 2 usage, 3 no reply, 4 Bluetooth, 5 unsupported firmware.

## Hardware

- Watch address is in `~/.config/ollee/config.json`. It advertises every 4 s ("always on"), every 0.5 s after holding
  ALARM on the clock face, and not while the iPhone app is connected; a connect takes ~20 s. If it isn't found, a 90 s
  `BleakScanner.find_device_by_address` usually catches it.
- `pytest tests/hardware --hw` restores everything it changes and checks against a pre-test backup.
- Ask before anything that can't be undone (history clear, timer slots, factory reset).

## Research

- Firmware evidence: docs/firmware.md. Raw material is local only in `research/` (gitignored, not
  published: firmware images, Ghidra project, transcripts with personal data).
- Helpers there: `research/ollee-re/fn.py` (decompiled functions), `refs.py` (literal users),
  `thumb.py` (disassembly with literals). Firmware base 0x08007000.
- Analysis from other agents (DeepSeek/opencode sessions) has been wrong before: verify every claim in
  the firmware before implementing it.
- The official Android app is decompiled-readable: `research/app/` (libapp.so from the arm64 split APK,
  Flutter, not obfuscated; `strings.txt`). Its CONFIG_* flags and help texts name every setting
  (docs/firmware.md, "The official app"). Get a newer APK with apkeep `-o split_apk=true` into an existing dir.
- Out of scope: app flags LIGHT_CORRECT / EL_BT_SAFE_MODE (bits 18/25, unread by this firmware). Open: Forge.
