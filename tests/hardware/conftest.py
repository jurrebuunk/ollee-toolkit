"""One Bluetooth connection for the whole hardware session (read + write tests)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
import pytest_asyncio

from ollee import Watch, ops
from ollee_cli.common import load_config, state_dir


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def watch():
    addr = os.environ.get("OLLEE_ADDRESS") or load_config().get("address")
    if not addr:
        pytest.skip("no watch address: run `ollee scan --save` or set OLLEE_ADDRESS")
    t0 = time.monotonic()
    w = Watch.ble(addr, timeout=5.0)
    async with w:
        print(f"\nconnected in {time.monotonic() - t0:.1f}s")
        # safety net: full backup before anything, restored (and checked) at the end
        original = await w.backup()
        bdir = state_dir() / "backups"
        bdir.mkdir(parents=True, exist_ok=True)
        path = bdir / f"hwtest-{original['created'][:19].replace(':', '')}.json"
        path.write_text(json.dumps(original, indent=2) + "\n")
        print(f"pre-test backup: {path}")
        w.original_backup = original
        yield w
        res = await ops.restore(w, original)
        print(f"\nfinal restore changed: {res['changed'] or 'nothing'}")
        await w.link.disconnect()  # reconnect: proves the restored state survives a new connection
        await w.link.connect()
        still = await ops.restore(w, original, dry_run=True)
        assert still["changed"] == [], f"watch differs from the pre-test backup: {still['changed']}"
