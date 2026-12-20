"""0x38 write: remote button / screen actions (openOllee, hardware-probed)."""

from __future__ import annotations

ACTIONS = {
    "light": bytes([0, 0, 1]),    # backlight; only from the clock face
    "clock": bytes([0, 3, 0]),    # return to the clock face
    "nametag": bytes([3, 0, 0]),  # show the name tag overlay
    "alarm": bytes([0, 1, 0]),    # open the alarm face
    "steps": bytes([0, 0, 3]),    # open the step counter face
}


# seen on the user's watch: the name tag overlay only acks once it closes
LATE_ACK = {"nametag"}


def encode_button(action: str) -> bytes:
    try:
        return ACTIONS[action]
    except KeyError:
        raise ValueError(f"unknown action {action!r} (use {', '.join(ACTIONS)})") from None
