"""What several test modules need."""

import json
from datetime import UTC, datetime, timedelta

from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.homelab_status.model import Snapshot, parse

NOW = datetime(2026, 12, 15, 17, 33, tzinfo=UTC)


def document(servers: dict | None = None, *, time: datetime = NOW, **top) -> bytes:
    """A valid file; every server gets a name."""
    data = {
        "version": 1,
        "time": time.isoformat(),
        "complete": True,
        "alerts": [],
        "servers": {
            key: {"name": key, **server} for key, server in (servers or {}).items()
        },
    }
    return json.dumps(data | top).encode()


def snapshot(servers: dict | None = None, **top) -> Snapshot:
    """The same, already checked."""
    return parse(document(servers, **top))


async def settle(hass) -> None:
    """Wait for everything, including the fetch after a push."""
    await hass.async_block_till_done(wait_background_tasks=True)


async def later(hass, freezer, **time) -> None:
    """Let time pass, such as `seconds=61`."""
    freezer.tick(timedelta(**time))
    async_fire_time_changed(hass)
    await settle(hass)


async def load(hass, entry):
    """Set up the entry and return the coordinator, None if that failed."""
    await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    return getattr(entry, "runtime_data", None)
