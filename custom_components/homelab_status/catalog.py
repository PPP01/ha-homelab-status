"""Which entities a file leads to. Free of Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass

from .model import Snapshot

# One entity per field. Fields not listed here are details of another one, such
# as disk_path for disk.
FIELDS: dict[str, str] = {
    "health": "health",
    "clears_at": "clears_at",
    "reason": "reason",
    "online": "online",
    "cpu": "cpu",
    "memory": "memory",
    "disk": "disk",
    "temperature": "temperature",
    "boot": "boot",
    "updates": "updates",
    "image_updates": "image_updates",
    "reboot_required": "reboot_required",
    "undervoltage": "undervoltage",
    "mounts": "mounts_ok",
    "backup": "backup_ok",
    "backup_time": "backup_time",
    "storage": "storage",
    "disks": "disks_ok",
}

# One entity per entry of the object in that field.
GROUPS: dict[str, str] = {
    "container": "containers",
    "guest": "guests",
    "service": "services",
}


@dataclass(frozen=True)
class Key:
    """One entity of one server. `item` is the raw name from the file."""

    server: str
    kind: str
    item: str | None = None

    @property
    def uid(self) -> str:
        """Stable across restarts; keeps `a-b` and `a_b` apart."""
        uid = f"{self.server}:{self.kind}"
        return uid if self.item is None else f"{uid}:{self.item}"

    @classmethod
    def from_uid(cls, uid: str) -> Key:
        """Undo `uid`. Only the item may contain colons itself."""
        return cls(*uid.split(":", 2))


def present(snapshot: Snapshot) -> set[Key]:
    """Everything the file mentions, whether the value is known or not."""
    keys = set()
    for name, server in snapshot.servers.items():
        keys |= {Key(name, kind) for kind, field in FIELDS.items() if field in server}
        for kind, field in GROUPS.items():
            keys |= {Key(name, kind, item) for item in server.get(field) or ()}
    return keys


def listed(key: Key, snapshot: Snapshot) -> bool | None:
    """Whether the file has this entry; None if it cannot say.

    `null` instead of an object means the server did not answer. Its containers
    are unknown then, not gone.
    """
    server = snapshot.servers.get(key.server, {})
    # .get, because Home Assistant may remember kinds of an earlier version.
    if key.item is None:
        return FIELDS.get(key.kind) in server
    group = server.get(GROUPS.get(key.kind), {})
    return None if group is None else key.item in group
