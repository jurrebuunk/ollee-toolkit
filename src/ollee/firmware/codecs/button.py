"""0x38 write: remote button presses.

Firmware 00.01.11 (handler 0x08010a54 -> event 0x2b -> 0x0801520c): 3 bytes, one per
button: [ALARM, MODE, LIGHT]. Each is 0 (nothing), 1 (down), 2 (up) or 3 (held). The
firmware raises exactly the events the real buttons raise (0x0800bb90: pin down -> down
event + hold timer, pin up -> up event; the hold timers 0x0800bd74/bd8c/bda4 raise held):

    ALARM: down 0x0b, up 0x0c, held 0x11
    MODE:  down 0x0d, up 0x0e, held 0x12
    LIGHT: down 0x0f, up 0x10, held 0x13

The named ACTIONS below are the presses openOllee found useful (e.g. holding ALARM on the
clock face shows the name tag).
"""

from __future__ import annotations

# Named actions = complete gestures (button, "click" | "hold"); every gesture ends with the release,
# like a real finger. A press without its release leaves the watch thinking the button is still held:
# e.g. ALARM 'held' on the clock face turns LIGHT into the sound toggle ('sound Y/N', 0x080166d4).
ACTIONS = {
    "light": ("light", "click"),     # backlight (clock face)
    "clock": ("mode", "hold"),       # hold MODE: back to the clock face
    "nametag": ("alarm", "hold"),    # hold ALARM on the clock face: name tag (and Bluetooth fast advertising)
    "alarm": ("mode", "click"),      # MODE: next face (the alarm face from the clock)
    "steps": ("light", "hold"),      # hold LIGHT
}


BUTTONS = ("alarm", "mode", "light")
PRESS = {"down": 1, "up": 2, "hold": 3}


def encode_press(button: str, kind: str = "down") -> bytes:
    """One button event, e.g. ('mode', 'down'). Faces react to 'down' (and 'hold')."""
    if button not in BUTTONS:
        raise ValueError(f"button must be one of {BUTTONS}")
    if kind not in PRESS:
        raise ValueError(f"press must be one of {list(PRESS)}")
    out = [0, 0, 0]
    out[BUTTONS.index(button)] = PRESS[kind]
    return bytes(out)


def encode_button(action: str) -> bytes:
    """First event of a named action (the press; the release follows separately)."""
    try:
        which, gesture = ACTIONS[action]
    except KeyError:
        raise ValueError(f"unknown action {action!r} (use {', '.join(ACTIONS)})") from None
    return encode_press(which, "down" if gesture == "click" else "hold")
