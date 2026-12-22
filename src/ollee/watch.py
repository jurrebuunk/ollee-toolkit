"""Watch: a session plus one accessor per feature.

    import asyncio, ollee

    async def main():
        async with ollee.connect("00:80:E1:XX:XX:XX") as w:   # detects the firmware
            print(w.firmware.version, await w.status())
            await w.alarm.set(time="07:00", days=["Mon", "Tue", "Wed", "Thu", "Fri"])
            await w.multi_alarm.set_slot(2, time="06:15", state="on")
            await w.databank.set(3, "Buy milk")

    asyncio.run(main())

Every ``set`` is read-modify-write, verified by reading back where the
firmware can, and takes ``dry_run=True`` to only show what would be sent.
"""

from __future__ import annotations

from functools import cached_property

from . import features
from .session import Session
from .transport import BleakLink, Link


class Watch(Session):
    @cached_property
    def clock(self) -> features.Clock:
        return features.Clock(self)

    @cached_property
    def alarm(self) -> features.Alarm:
        return features.Alarm(self)

    @cached_property
    def multi_alarm(self) -> features.MultiAlarm:
        return features.MultiAlarm(self)

    @cached_property
    def timer(self) -> features.Timer:
        return features.Timer(self)

    @cached_property
    def settings(self) -> features.Settings:
        return features.Settings(self)

    @cached_property
    def backlight(self) -> features.Backlight:
        return features.Backlight(self)

    @cached_property
    def faces(self) -> features.Faces:
        return features.Faces(self)

    @cached_property
    def nametag(self) -> features.Nametag:
        return features.Nametag(self)

    @cached_property
    def face_settings(self) -> features.FaceSettings:
        return features.FaceSettings(self)

    @cached_property
    def button(self) -> features.Button:
        return features.Button(self)

    @cached_property
    def weekdays(self) -> features.Weekdays:
        return features.Weekdays(self)

    @cached_property
    def databank(self) -> features.Databank:
        return features.Databank(self)

    @cached_property
    def weather(self) -> features.Weather:
        return features.Weather(self)

    @cached_property
    def screen(self) -> features.Screen:
        return features.Screen(self)

    @cached_property
    def history(self) -> features.History:
        return features.History(self)

    @classmethod
    def ble(cls, address: str, *, connect_timeout: float = 20.0, **kw) -> Watch:
        return cls(BleakLink(address, timeout=connect_timeout), **kw)


def connect(address_or_link: str | Link, **kw) -> Watch:
    """``async with ollee.connect(addr) as w:`` (a Bluetooth address, or any Link)."""
    if isinstance(address_or_link, str):
        return Watch.ble(address_or_link, **kw)
    return Watch(address_or_link, **kw)

