"""CLI commands, one module per area. Each module has ``register(sub, common)``.

To add a command group: write a module with ``register`` and list it here.
"""

from . import batch, features, frame, gatt, raw, read, scan, sync, write

MODULES = [scan, read, write, features, sync, batch, gatt, raw, frame]
