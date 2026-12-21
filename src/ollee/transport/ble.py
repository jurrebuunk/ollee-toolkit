"""BleakLink: a real watch over the Nordic UART Service (BlueZ via bleak), and scan()."""

from __future__ import annotations

import logging

from ..errors import TransportError
from . import NotifyCallback

NUS_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
NUS_RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"  # phone -> watch (write)
NUS_TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"  # watch -> phone (notify)

# Official Forge service (olleewatch/forge_emulator docs/concepts/input.md)
FORGE_SERVICE = "c6fb0001-a37d-40ac-89be-887d25e1f5b3"
FORGE_RX = "c6fb0002-a37d-40ac-89be-887d25e1f5b3"
FORGE_TX = "c6fb0003-a37d-40ac-89be-887d25e1f5b3"

log = logging.getLogger("ollee")


def _bleak():
    try:
        import bleak
    except ImportError as e:  # pragma: no cover
        raise TransportError("bleak is not installed: pip install 'ollee[ble]'") from e
    return bleak


def _is_ollee(dev, adv) -> bool:
    name = adv.local_name or dev.name
    uuids = {u.lower() for u in adv.service_uuids or []}
    return bool(name and "ollee" in name.lower()) or bool(uuids & {NUS_SERVICE, FORGE_SERVICE})


async def scan(timeout: float = 30.0, all_devices: bool = False) -> list[dict]:
    """Find nearby watches: devices named like Ollee or advertising NUS/Forge.

    The watch advertises only in short bursts (and not at all while a phone is
    connected), so the window is long; without ``all_devices`` the scan stops
    as soon as a watch is seen.
    """
    import asyncio

    bleak = _bleak()

    found: dict[str, tuple] = {}
    hit = asyncio.Event()

    def seen(dev, adv) -> None:
        found[dev.address] = (dev, adv)
        if not all_devices and _is_ollee(dev, adv):
            hit.set()

    async with bleak.BleakScanner(seen):
        try:
            await asyncio.wait_for(hit.wait(), timeout)
        except asyncio.TimeoutError:
            pass
    out = []
    for dev, adv in found.values():
        name = adv.local_name or dev.name
        uuids = {u.lower() for u in adv.service_uuids or []}
        likely = _is_ollee(dev, adv)
        if likely or all_devices:
            out.append(
                {
                    "address": dev.address,
                    "name": name,
                    "rssi": adv.rssi,
                    "likely_ollee": likely,
                    "forge": FORGE_SERVICE in uuids,
                }
            )
    return sorted(out, key=lambda d: (not d["likely_ollee"], -(d["rssi"] or -999)))


class BleakLink:
    def __init__(self, address: str, timeout: float = 20.0, write_with_response: bool = False) -> None:
        self.address = address
        self.timeout = timeout
        self.write_with_response = write_with_response
        self._client = None
        self._cb: NotifyCallback | None = None

    def on_notify(self, cb: NotifyCallback) -> None:
        self._cb = cb

    async def connect(self) -> None:
        """Fast path: connect straight away if BlueZ still knows the watch.
        Slow path: BlueZ forgot it between advertising bursts ("device not
        found"), so wait for an advert first, then connect.
        """
        bleak = _bleak()
        from bleak.exc import BleakDeviceNotFoundError

        try:
            try:
                self._client = bleak.BleakClient(self.address, timeout=self.timeout)
                await self._client.connect()
                log.info("connected to %s (known device)", self.address)
            except BleakDeviceNotFoundError:
                log.info("%s not known to BlueZ, waiting for an advert", self.address)
                dev = await bleak.BleakScanner.find_device_by_address(self.address, timeout=self.timeout)
                if dev is None:
                    raise TransportError(
                        f"watch {self.address} not seen within {self.timeout:.0f}s "
                        "(disconnect the phone app; hold ALARM on the clock face to make it advertise every 0.5 s)"
                    ) from None
                self._client = bleak.BleakClient(dev, timeout=self.timeout)
                await self._client.connect()
            await self._client.start_notify(NUS_TX, self._notify)
        except TransportError:
            raise
        except Exception as e:  # noqa: BLE001
            raise TransportError(f"could not connect to {self.address}: {e}") from e

    def _notify(self, _char, data: bytearray) -> None:
        if self._cb:
            self._cb(bytes(data))

    async def disconnect(self) -> None:
        if self._client is None:
            return
        try:
            if self._client.is_connected:
                await self._client.stop_notify(NUS_TX)
        except Exception:  # noqa: BLE001
            pass
        await self._client.disconnect()
        self._client = None

    async def write(self, data: bytes) -> None:
        if not self._client or not self._client.is_connected:
            raise TransportError("not connected")
        await self._client.write_gatt_char(NUS_RX, data, response=self.write_with_response)

    async def gatt_dump(self) -> list[dict]:
        """List services/characteristics (exploration aid)."""
        return [
            {
                "service": s.uuid,
                "characteristics": [{"uuid": c.uuid, "properties": list(c.properties)} for c in s.characteristics],
            }
            for s in self._client.services
        ]
