"""Exceptions raised by the library (the CLI maps each to an exit code)."""


class TransportError(RuntimeError):
    """Bluetooth problem: not found, not connected, connect failed."""


class WatchTimeout(TimeoutError):
    """The watch did not answer a request in time."""


class UnsafeTarget(ValueError):
    """Refused to send a target that can brick the watch or delete data."""


class WriteMismatch(RuntimeError):
    """The watch accepted a write but reads back something else."""

    def __init__(self, msg: str, result: dict) -> None:
        super().__init__(msg)
        self.result = result


class Unsupported(Exception):
    """This firmware has no such command, or writes are refused on an unverified firmware."""
