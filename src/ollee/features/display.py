"""Things on the screen: settings + backlight, faces, name tag, Steps/Heart Rate face settings,
remote button actions."""

from __future__ import annotations

from typing import Any

from ..firmware.codecs import button, config, face_settings, faces, nametag, screen
from .base import Feature


class Settings(Feature):
    async def get(self) -> dict[str, Any]:
        return await self._read("settings")

    async def set(self, *, autosleep_seconds: int | None = None,
                  backlight: str | tuple[int, int, int] | None = None, dim: int | None = None,
                  bits: dict[int, bool] | None = None, named: dict[str, bool] | None = None,
                  bedtime_hour: int | str | None = None, clock_format: str | None = None,
                  light: str | None = None, dry_run: bool = False) -> dict[str, Any]:
        """Read-modify-write of the 15 settings bytes. ``named`` takes the names in
        ``config.NAMED_BITS`` (mute, lift_to_light, night_mode, ...); ``bedtime_hour`` 0-23 or 'off'.
        ``backlight`` is ``"rrggbb"`` or an (r, g, b) tuple.
        Quirk ``config_stale_readback``: the firmware saves ~0.5 s later; the read-back waits for it."""
        if isinstance(backlight, str):
            backlight = config.parse_rgb(backlight)
        all_bits = dict(bits or {})
        for name, on in (named or {}).items():
            if name not in config.NAMED_BITS:
                raise ValueError(f"unknown setting {name!r} (known: {', '.join(config.NAMED_BITS)})")
            all_bits[config.NAMED_BITS[name]] = on ^ (name in config.INVERTED)
        payload = config.apply_config(await self._raw("settings"),
                                      autosleep_seconds=autosleep_seconds, backlight=backlight, dim=dim,
                                      bits=all_bits, bedtime_hour=bedtime_hour, clock_format=clock_format,
                                      light=light)
        return await self._send("set_settings", payload, dry_run=dry_run)


class Backlight(Feature):
    async def show(self, rgb: str | tuple[int, int, int], *, dim: int = 0, save: bool = False,
                   dry_run: bool = False) -> dict[str, Any]:
        """Light the backlight in ``rgb`` (``"rrggbb"`` or a tuple) now; ``save`` also stores it."""
        if isinstance(rgb, str):
            rgb = config.parse_rgb(rgb)
        mode = config.LIVE_SAVE_AND_SHOW if save else config.LIVE_PREVIEW
        res = await self._send("set_backlight_live", config.encode_backlight_live(rgb, dim, mode), dry_run=dry_run)
        res["saved"] = save
        return res


class Faces(Feature):
    async def get(self) -> dict[str, Any]:
        return await self._read("faces")

    async def set(self, *, show: list[str] = (), hide: list[str] = (), favorite: str | None = None,
                  order: list[str] = (), dry_run: bool = False) -> dict[str, Any]:
        payload = faces.apply_faces(await self._raw("faces"), show=show, hide=hide, favorite=favorite, order=order)
        return await self._send("set_faces", payload, dry_run=dry_run)


class Nametag(Feature):
    async def get(self) -> dict[str, Any]:
        return await self._read("nametag")

    async def set(self, text: str, *, dry_run: bool = False) -> dict[str, Any]:
        return await self._send("set_nametag", nametag.encode_nametag(text), dry_run=dry_run)


class FaceSettings(Feature):
    async def get(self) -> dict[str, Any]:
        return await self._read("face_settings")

    async def set(self, *, heart_rate: int | None = None, step_goal: int | None = None,
                  dry_run: bool = False) -> dict[str, Any]:
        """``step_goal``: daily step goal in steps."""
        payload = face_settings.apply_face_settings(await self._raw("face_settings"), step_goal=step_goal,
                                                    heart_rate=heart_rate)
        return await self._send("set_face_settings", payload, dry_run=dry_run)


class Button(Feature):
    ACTIONS = tuple(button.ACTIONS)

    async def press(self, action: str, *, dry_run: bool = False) -> dict[str, Any]:
        """Named remote action (light, clock, nametag, alarm, steps), as a complete gesture."""
        if action not in button.ACTIONS:
            raise ValueError(f"unknown action {action!r} (use {', '.join(button.ACTIONS)})")
        which, gesture = button.ACTIONS[action]
        return await self.event(which, gesture, dry_run=dry_run)

    async def event(self, which: str, kind: str = "click", *, dry_run: bool = False) -> dict[str, Any]:
        """Button ``which`` (alarm/mode/light): ``click`` = down + up, ``hold`` = long press + release,
        or the raw ``down`` / ``up`` events. Raw events are not released for you: a down or hold
        without its up leaves the watch thinking the button is still held."""
        if kind == "click":
            return {"down": await self._send("remote_button", button.encode_press(which, "down"), dry_run=dry_run),
                    "up": await self._send("remote_button", button.encode_press(which, "up"), dry_run=dry_run)}
        if kind != "hold" or dry_run:
            return await self._send("remote_button", button.encode_press(which, kind), dry_run=dry_run)
        # hold + release. Quirk nametag_late_ack: holding ALARM on the clock face keeps its ack queued
        # until the next frame; the release is that next frame, so it doubles as the kick.
        cmd = self.firmware.command("remote_button")
        hold, release = button.encode_press(which, "hold"), button.encode_press(which, "up")
        ack, kicked = await self.w.write_with_kick(cmd.target, hold, kick_target=cmd.target, kick_payload=release)
        out: dict[str, Any] = {"hold": {"target": f"0x{cmd.target:02x}", "sent": hold.hex(" "),
                                        "ack": ack.payload.hex(" ")}}
        if kicked:
            out["up"] = {"target": f"0x{cmd.target:02x}", "sent": release.hex(" "),
                         "note": "also released the held ack (quirk nametag_late_ack)"}
        else:
            out["up"] = await self._send("remote_button", release, dry_run=False)
        return out


class Screen(Feature):
    """Command 0x29: put something on the watch screen. Nothing is saved."""

    async def hello(self, *, dry_run: bool = False) -> dict[str, Any]:
        """'hello' greeting with a short chime (ignores mute)."""
        return await self._send("set_pair_code", screen.encode_screen("hello"), dry_run=dry_run)

    async def number(self, n: int, *, dry_run: bool = False) -> dict[str, Any]:
        """Show a 2-digit number with the label 'PC'; any button returns to the clock."""
        return await self._send("set_pair_code", screen.encode_screen("number", n), dry_run=dry_run)

    async def clock(self, *, dry_run: bool = False) -> dict[str, Any]:
        """Go to the clock face."""
        return await self._send("set_pair_code", screen.encode_screen("clock"), dry_run=dry_run)
