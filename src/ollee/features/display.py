"""Things on the screen: settings + backlight, faces, name tag, Steps/Heart Rate face settings,
remote button actions."""

from __future__ import annotations

from typing import Any

from ..firmware.codecs import button, config, face_settings, faces, nametag, screen
from .base import Feature


class Settings(Feature):
    async def get(self) -> dict[str, Any]:
        return await self._read("config")

    async def set(self, *, autosleep: bool | None = None, autosleep_seconds: int | None = None,
                  backlight: tuple[int, int, int] | None = None, dim: int | None = None,
                  bits: dict[int, bool] | None = None, named: dict[str, bool] | None = None,
                  bedtime_hour: int | str | None = None, clock_format: str | None = None,
                  dry_run: bool = False) -> dict[str, Any]:
        """Read-modify-write of the 15 settings bytes. ``named`` takes the names in
        ``config.NAMED_BITS`` (mute, lift_to_light, night_mode, ...); ``bedtime_hour`` 0-23 or 'off'.
        Quirk ``config_stale_readback``: the firmware saves ~0.5 s later; the read-back waits for it."""
        all_bits = dict(bits or {})
        for name, on in (named or {}).items():
            if name not in config.NAMED_BITS:
                raise ValueError(f"unknown setting {name!r} (known: {', '.join(config.NAMED_BITS)})")
            all_bits[config.NAMED_BITS[name]] = on
        payload = config.apply_config(await self._raw("config"), autosleep=autosleep,
                                      autosleep_seconds=autosleep_seconds, backlight=backlight, dim=dim,
                                      bits=all_bits, bedtime_hour=bedtime_hour, clock_format=clock_format)
        return await self._send("set_config", payload, dry_run=dry_run)


class Backlight(Feature):
    async def show(self, rgb: tuple[int, int, int], *, dim: int = 0, save: bool = False,
                   dry_run: bool = False) -> dict[str, Any]:
        """Light the backlight in ``rgb`` now; ``save`` also stores it as the backlight colour."""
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
                  steps: int | None = None, dry_run: bool = False) -> dict[str, Any]:
        """``step_goal``: daily step goal in steps (``steps`` is the pre-0.7 name)."""
        payload = face_settings.apply_face_settings(await self._raw("face_settings"), step_goal=step_goal,
                                                    steps=steps, heart_rate=heart_rate)
        return await self._send("set_face_settings", payload, dry_run=dry_run)


class Button(Feature):
    ACTIONS = tuple(button.ACTIONS)

    async def press(self, action: str, *, dry_run: bool = False) -> dict[str, Any]:
        """Remote action. Quirk ``nametag_late_ack``: the name tag overlay blocks the link and
        acks only when it closes, so that one is sent without waiting."""
        payload = button.encode_button(action)
        q = self.firmware.quirks.get("nametag_late_ack")
        if q and action in q.extra.get("late_ack_actions", ()) and not dry_run:
            cmd = self.firmware.command("remote_button")
            await self.w.send_no_wait(cmd.target, payload)
            return {"target": f"0x{cmd.target:02x}", "sent": payload.hex(" "),
                    "ack": "comes when the overlay closes (not waited for)"}
        return await self._send("remote_button", payload, dry_run=dry_run)

    async def event(self, which: str, kind: str = "down", *, dry_run: bool = False) -> dict[str, Any]:
        """Any button event: ``which`` alarm/mode/light, ``kind`` down/up/hold or click (down, then up).
        Holding ALARM on the clock face opens the name tag overlay (quirk ``nametag_late_ack``):
        that event is sent without waiting for its ack."""
        if kind == "click":
            return {"down": await self.event(which, "down", dry_run=dry_run),
                    "up": await self.event(which, "up", dry_run=dry_run)}
        payload = button.encode_press(which, kind)
        q = self.firmware.quirks.get("nametag_late_ack")
        late = {button.encode_button(a) for a in (q.extra.get("late_ack_actions", ()) if q else ())}
        if payload in late and not dry_run:
            cmd = self.firmware.command("remote_button")
            await self.w.send_no_wait(cmd.target, payload)
            return {"target": f"0x{cmd.target:02x}", "sent": payload.hex(" "),
                    "ack": "comes when the overlay closes (not waited for)"}
        return await self._send("remote_button", payload, dry_run=dry_run)


class Screen(Feature):
    """Command 0x29: put something on the watch screen. Nothing is saved."""

    async def hello(self, *, dry_run: bool = False) -> dict[str, Any]:
        """'hello' greeting with a short chime (ignores mute)."""
        return await self._send("show_screen", screen.encode_screen("hello"), dry_run=dry_run)

    async def number(self, n: int, *, dry_run: bool = False) -> dict[str, Any]:
        """Show a 2-digit number with the label 'PC'; any button returns to the clock."""
        return await self._send("show_screen", screen.encode_screen("number", n), dry_run=dry_run)

    async def clock(self, *, dry_run: bool = False) -> dict[str, Any]:
        """Go to the clock face."""
        return await self._send("show_screen", screen.encode_screen("clock"), dry_run=dry_run)
