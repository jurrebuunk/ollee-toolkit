"""Session: request/reply over a link, safety guard, firmware detection.

Version-independent. Which commands exist, which are refused and which quirks
apply all come from ``self.firmware`` (see ollee.firmware), detected from the
version read (0x2A) right after connecting.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import time
from typing import Any

from . import protocol
from .errors import Unsupported, UnsafeTarget, WatchTimeout, WriteMismatch
from .firmware import Firmware, resolve
from .protocol import Frame
from .transport import Link

log = logging.getLogger("ollee")


class Session:
    """One connection to a watch.

    ``detect=True`` reads the version after connecting and picks the matching
    firmware entries. On a firmware nobody has verified, reads work but writes
    raise ``Unsupported`` unless ``allow_unknown_firmware=True``.
    """

    def __init__(self, link: Link, *, timeout: float = 5.0, retries: int = 1, detect: bool = True,
                 allow_unknown_firmware: bool = False, firmware: Firmware | None = None) -> None:
        self.link = link
        self.timeout = timeout
        self.retries = retries
        self.detect = detect
        self.allow_unknown_firmware = allow_unknown_firmware
        # until detection runs, the newest verified firmware's rules apply (incl. the safety guard)
        self.firmware: Firmware = firmware or resolve()
        self._reasm = protocol.Reassembler()
        self._waiters: dict[int, list[asyncio.Future[Frame]]] = {}
        self._listeners: list = []
        self._lock = asyncio.Lock()
        self._before_write: list = []
        # reply target -> expiry times of replies still on their way for an earlier request
        # (timed out, or sent without waiting); they must not answer a later request
        self._late: dict[int, list[float]] = {}
        self.late_reply_ttl = 60.0
        link.on_notify(self._on_fragment)

    async def __aenter__(self):
        await self.link.connect()
        if self.detect:
            await self.detect_firmware()
        return self

    async def __aexit__(self, *exc) -> None:
        await self.link.disconnect()

    async def detect_firmware(self) -> Firmware:
        """Read 0x2A and switch to the firmware entries for the reported version."""
        info = await self.read("version")
        reported = info.get("firmware")
        if reported:
            self.firmware = resolve(reported)
            if not self.firmware.known:
                log.warning("firmware %s has not been verified with this library: reads only "
                            "(writes need allow_unknown_firmware)", self.firmware.version)
        q = self.firmware.quirks.get("nametag_late_ack")
        if q:
            self.late_reply_ttl = q.extra.get("late_reply_ttl_s", self.late_reply_ttl)
        return self.firmware

    # -- low level -------------------------------------------------------------------------
    def add_listener(self, cb) -> None:
        """``cb(frame: Frame, raw: bytes)`` for every frame the watch sends."""
        self._listeners.append(cb)

    def _on_fragment(self, data: bytes) -> None:
        log.debug("rx %s", data.hex(" "))
        for raw in self._reasm.feed(data):
            try:
                frame = protocol.parse(raw)
            except protocol.ProtocolError as e:
                log.warning("%s", e)
                continue
            if not frame.crc_ok:
                log.warning("CRC mismatch: %s", raw.hex(" "))
            for cb in list(self._listeners):
                cb(frame, raw)
            if self._take_late(frame.target):
                log.info("late reply at 0x%02x swallowed (belongs to an earlier request)", frame.target)
                continue
            for fut in self._waiters.pop(frame.target, []):
                if not fut.done():
                    fut.set_result(frame)

    def _expect_late(self, rt: int) -> None:
        self._late.setdefault(rt, []).append(time.monotonic() + self.late_reply_ttl)

    def _take_late(self, rt: int) -> bool:
        now = time.monotonic()
        pending = [t for t in self._late.get(rt, []) if t > now]
        if pending:
            pending.pop(0)
            self._late[rt] = pending
            return True
        self._late.pop(rt, None)
        return False

    async def send_frame(self, frame: bytes) -> None:
        log.debug("tx %s", frame.hex(" "))
        for part in protocol.chunks(frame):
            await self.link.write(part)

    def _guard(self, target: int, allow_destructive: bool) -> None:
        dangerous, destructive = self.firmware.dangerous, self.firmware.destructive
        if target in dangerous:
            raise UnsafeTarget(f"refusing 0x{target:02x}: {dangerous[target]}")
        if target in destructive and not allow_destructive:
            raise UnsafeTarget(f"0x{target:02x} needs explicit confirmation: {destructive[target]}")

    def _guard_write(self) -> None:
        if not self.firmware.known and not self.allow_unknown_firmware:
            raise Unsupported(f"firmware {self.firmware.version} has not been verified with this library; "
                              "writes are refused (allow_unknown_firmware / --force-firmware to go ahead)")

    async def request(self, target: int, payload: bytes = b"", *, reply_target: int | None = None,
                      allow_destructive: bool = False) -> Frame:
        """Send ``02 target payload`` and wait for the reply/ack at target + 0x20.

        Dangerous targets are always refused; destructive ones need ``allow_destructive``.
        """
        self._guard(target, allow_destructive)
        rt = target + protocol.RESPONSE_OFFSET if reply_target is None else reply_target
        frame = protocol.build(target, payload)
        # only plain reads are retried: re-sending a write (or the empty-payload
        # step commit) could repeat an action such as starting a timer
        retries = self.retries if not payload and target not in self.firmware.destructive else 0
        async with self._lock:
            sent = 0
            fut: asyncio.Future[Frame] = asyncio.get_running_loop().create_future()
            self._waiters.setdefault(rt, []).append(fut)
            try:
                for attempt in range(retries + 1):
                    await self.send_frame(frame)
                    sent += 1
                    try:
                        return await asyncio.wait_for(asyncio.shield(fut), self.timeout)
                    except asyncio.TimeoutError:
                        log.info("no reply at 0x%02x (attempt %d)", rt, attempt + 1)
            finally:
                w = self._waiters.get(rt, [])
                if fut in w:
                    w.remove(fut)
                for _ in range(sent - (1 if fut.done() else 0)):
                    self._expect_late(rt)
        raise WatchTimeout(f"watch did not answer 0x{target:02x} (expected reply 0x{rt:02x})")

    # -- reads -------------------------------------------------------------------------------
    async def read(self, name: str) -> dict[str, Any]:
        cmd = self.firmware.command(name)
        frame = await self.request(cmd.target)
        out = cmd.decoded(frame.payload)
        if not frame.crc_ok:
            out.setdefault("warnings", []).append("CRC mismatch")
        return out

    async def read_payload(self, name: str) -> bytes:
        """Raw payload of a read (for read-modify-write)."""
        return (await self.request(self.firmware.command(name).target)).payload

    async def read_raw(self, target: int) -> bytes:
        return (await self.request(target)).payload

    async def status(self) -> dict[str, Any]:
        return await self.read("version")

    async def read_all(self, names: list[str] | None = None) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name in names or list(self.firmware.reads):
            try:
                out[name] = await self.read(name)
            except WatchTimeout as e:
                out[name] = {"error": str(e)}
        return out

    # -- writes ------------------------------------------------------------------------------
    def before_write(self, hook) -> None:
        """``await hook(session, target, payload)`` runs before every write (e.g. auto-backup)."""
        self._before_write.append(hook)

    async def _hooks(self, target: int, payload: bytes) -> None:
        for hook in list(self._before_write):
            await hook(self, target, payload)

    async def send_no_wait(self, target: int, payload: bytes) -> None:
        """Send a write whose ack comes much later (quirk ``nametag_late_ack``); the late
        ack is swallowed instead of confusing later requests."""
        if target in self.firmware.dangerous or target in self.firmware.destructive:
            raise UnsafeTarget(f"refusing 0x{target:02x} without an ack")
        self._guard_write()
        await self._hooks(target, payload)
        async with self._lock:
            self._expect_late(target + protocol.RESPONSE_OFFSET)
            await self.send_frame(protocol.build(target, payload))

    async def write_with_kick(self, target: int, payload: bytes, *, kick_after: float = 0.5,
                              kick_target: int = 0x2A) -> Frame:
        """Write whose ack the watch keeps queued until it receives its next frame (quirk
        ``nametag_late_ack``): after ``kick_after`` s send a harmless read (version), which
        makes the watch send both replies. Returns the write's ack."""
        self._guard(target, False)
        self._guard_write()
        await self._hooks(target, payload)
        rt = target + protocol.RESPONSE_OFFSET
        async with self._lock:
            fut: asyncio.Future[Frame] = asyncio.get_running_loop().create_future()
            self._waiters.setdefault(rt, []).append(fut)
            try:
                await self.send_frame(protocol.build(target, payload))
                try:
                    return await asyncio.wait_for(asyncio.shield(fut), kick_after)
                except asyncio.TimeoutError:
                    pass
                self._expect_late(kick_target + protocol.RESPONSE_OFFSET)  # the kick's own reply
                await self.send_frame(protocol.build(kick_target))
                try:
                    return await asyncio.wait_for(asyncio.shield(fut), self.timeout)
                except asyncio.TimeoutError:
                    self._expect_late(rt)
                    raise WatchTimeout(f"watch did not ack 0x{target:02x} even after a kick read") from None
            finally:
                w = self._waiters.get(rt, [])
                if fut in w:
                    w.remove(fut)

    async def write(self, target: int, payload: bytes, *, allow_destructive: bool = False) -> Frame:
        """Send a write and wait for its ack. Runs the write hooks first."""
        self._guard(target, allow_destructive)
        self._guard_write()
        await self._hooks(target, payload)
        return await self.request(target, payload, allow_destructive=allow_destructive)

    async def write_verified(self, target: int | str, payload: bytes) -> dict[str, Any]:
        """Write, then read the matching read command back and compare.

        Returns ``{"register", "target", "sent", "before", "after", "verified"}``.
        Raises ``WriteMismatch`` if the read-back differs.
        """
        cmd = self.firmware.command(target) if isinstance(target, str) else self.firmware.writes.get(target)
        if cmd is None or cmd.kind != "write":
            raise Unsupported(f"0x{target:02x} is not a write with a read-back on firmware {self.firmware.version}"
                              if isinstance(target, int) else f"'{target}' is not a write with a read-back")
        read = self.firmware.command(cmd.readback)
        before = await self.read(read.name)
        await self.write(cmd.target, payload)
        base = {"register": read.name, "target": f"0x{cmd.target:02x}", "sent": payload.hex(" "), "before": before}
        want = cmd.expected(payload)

        def same(after: bytes) -> bool:
            a, w = bytearray(after[: len(want)]), bytearray(want)
            for i in cmd.readback_ignore:
                if i < len(a) and i < len(w):
                    a[i] = w[i]
            return bytes(a) == bytes(w)

        after_raw = await self.read_payload(read.name)
        ok = same(after_raw)
        q = self.firmware.quirks.get("config_stale_readback")
        if not ok and q and cmd.name in q.commands:
            # the firmware saves this write from a timer (~500 ms): poll until it shows up
            deadline = time.monotonic() + q.extra.get("readback_wait_s", 3.0)
            while not ok and time.monotonic() < deadline:
                await asyncio.sleep(q.extra.get("readback_poll_s", 0.25))
                after_raw = await self.read_payload(read.name)
                ok = same(after_raw)
        result = {**base, "after": read.decoded(after_raw), "verified": ok}
        if not ok:
            raise WriteMismatch(
                f"{read.name}: read-back {after_raw.hex(' ')} does not match what was written ({want.hex(' ')})",
                result)
        return result

    async def write_command(self, name: str, payload: bytes, *, dry_run: bool = False) -> dict[str, Any]:
        """Send command ``name``: verified write if it has a read-back, else write + ack.
        ``dry_run`` only describes what would be sent (and what would read back)."""
        cmd = self.firmware.command(name)
        if dry_run:
            out: dict[str, Any] = {"dry_run": True, "target": f"0x{cmd.target:02x}", "would_send": payload.hex(" ")}
            if cmd.readback:
                read = self.firmware.command(cmd.readback)
                out["register"] = read.name
                out["now"] = await self.read(read.name)
                out["would_read_back"] = read.decoded(cmd.expected(payload))
            return out
        if cmd.readback:
            return await self.write_verified(cmd.target, payload)
        ack = await self.write(cmd.target, payload)
        return {"target": f"0x{cmd.target:02x}", "sent": payload.hex(" "), "ack": ack.payload.hex(" ")}

    # -- step history / backup --------------------------------------------------------------
    async def activity(self, limit: int | None = None) -> dict[str, Any]:
        """Read pending step records WITHOUT committing (nothing is deleted)."""
        count = (await self.read("activity")).get("pending_records", 0)
        n = count if limit is None else min(count, limit)
        rec = self.firmware.command("activity_record")
        records = []
        for _ in range(n):
            frame = await self.request(rec.target)
            records.append(rec.decoded(frame.payload))
        return {"pending_records": count, "records": records, "committed": False}

    async def commit_activity(self) -> None:
        """Delete the step records already read from the watch (destructive)."""
        cmd = self.firmware.command("commit_activity")
        await self.request(cmd.target, allow_destructive=True)

    async def backup(self) -> dict[str, Any]:
        """Snapshot every readable register (raw + decoded) for later restore."""
        regs = await self.read_all()
        return {
            "format": "ollee-backup/1",
            "created": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "firmware": regs.get("version", {}).get("firmware"),
            "firmware_rules": str(self.firmware.version),
            "registers": {name: {"target": f"0x{self.firmware.command(name).target:02x}", **data}
                          for name, data in regs.items()},
        }
