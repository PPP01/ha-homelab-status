"""Build files for tests without spelling out the whole format."""

import json
from datetime import UTC, datetime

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
