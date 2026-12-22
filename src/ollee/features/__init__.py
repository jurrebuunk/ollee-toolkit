"""Version-independent feature API, one accessor per watch feature (see ollee.watch.Watch)."""

from .alarm import Alarm, MultiAlarm
from .clock import Clock, local_utc_offset
from .data import Databank, Weather
from .display import Backlight, Button, FaceSettings, Faces, Nametag, Screen, Settings
from .history import History
from .timer import Timer
from .weekdays import Weekdays, is_badge

__all__ = ["Alarm", "History", "Backlight", "Button", "Clock", "Databank", "FaceSettings", "Faces", "MultiAlarm", "Nametag",
           "Screen", "Settings", "Timer", "Weather", "Weekdays", "is_badge", "local_utc_offset"]
