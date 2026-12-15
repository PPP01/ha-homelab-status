"""What all entities have in common."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Set
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .catalog import FIELDS, Key, present
from .const import DOMAIN
from .coordinator import HomelabCoordinator

# Stands in for the server in the unique IDs of the overall entities. No server
# can be called that, because server keys have no "@".
HUB = "@hub"


class HomelabEntity(CoordinatorEntity[HomelabCoordinator]):
    """Sets the unique ID and the translated name."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HomelabCoordinator, key: Key) -> None:
        super().__init__(coordinator)
        self.key = key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}:{key.uid}"
        self._attr_translation_key = key.kind


class HubEntity(HomelabEntity):
    """Belongs to the evaluation as a whole."""

    def __init__(
        self, coordinator: HomelabCoordinator, platform: str, kind: str
    ) -> None:
        super().__init__(coordinator, Key(HUB, kind))
        self.entity_id = f"{platform}.{DOMAIN}_{kind}"
        self._attr_device_info = hub_device(coordinator)


class ServerEntity(HomelabEntity):
    """Belongs to one server.

    The entity ID is given explicitly. Otherwise Home Assistant would derive it
    from the translated name, and dashboards could not be shared.
    """

    def __init__(
        self, coordinator: HomelabCoordinator, key: Key, platform: str, suffix: str
    ) -> None:
        super().__init__(coordinator, key)
        self.entity_id = f"{platform}.{key.server}_{suffix}"
        entry_id = coordinator.config_entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}:{key.server}")},
            name=coordinator.data.servers[key.server]["name"],
            via_device_id=coordinator.hub_id,
        )

    @property
    def server(self) -> Mapping[str, Any]:
        """The server's part of the file; empty if it is gone."""
        return self.coordinator.data.servers.get(self.key.server, {})


class FieldEntity(ServerEntity):
    """Shows one field of a server."""

    @property
    def available(self) -> bool:
        """A field that is null is unknown, a field that is gone unavailable."""
        return super().available and FIELDS[self.key.kind] in self.server

    @property
    def value(self) -> Any:
        """The value from the file."""
        return self.server.get(FIELDS[self.key.kind])


def hub_device(coordinator: HomelabCoordinator) -> DeviceInfo:
    """The device for the evaluation as a whole."""
    entry = coordinator.config_entry
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        entry_type=DeviceEntryType.SERVICE,
    )


def add_as_they_appear(
    coordinator: HomelabCoordinator,
    kinds: Set[str],
    create: Callable[[Key], Entity],
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add what is in the file now, and later whatever is new in it."""

    @callback
    def add_new() -> None:
        new = {
            key
            for key in present(coordinator.data) - coordinator.known
            if key.kind in kinds
        }
        if new:
            coordinator.known |= new
            # Two names can lead to the same entity ID. In a fixed order the same
            # one always gets the number.
            async_add_entities(
                [create(key) for key in sorted(new, key=lambda key: key.uid)]
            )

    add_new()
    coordinator.config_entry.async_on_unload(coordinator.async_add_listener(add_new))
