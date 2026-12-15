"""Everything that is either on or off."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.components.binary_sensor import (
    DOMAIN as PLATFORM,
)
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import slugify

from .catalog import GROUPS, Key
from .coordinator import HomelabConfigEntry, HomelabCoordinator
from .entity import FieldEntity, HubEntity, ServerEntity, add_as_they_appear

FLAGS: dict[str, BinarySensorDeviceClass | None] = {
    "online": BinarySensorDeviceClass.CONNECTIVITY,
    "reboot_required": None,
    "undervoltage": BinarySensorDeviceClass.PROBLEM,
}
# The file says what is fine, Home Assistant turns on for a problem.
INVERTED = {"backup", "disks"}
ITEMS = {
    "container": BinarySensorDeviceClass.RUNNING,
    "guest": BinarySensorDeviceClass.RUNNING,
    "service": BinarySensorDeviceClass.CONNECTIVITY,
}
PLATFORM_KINDS = FLAGS.keys() | INVERTED | ITEMS.keys()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HomelabConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors."""
    coordinator = entry.runtime_data

    def create(key: Key) -> ServerEntity:
        if key.kind in FLAGS:
            return FlagSensor(coordinator, key)
        if key.kind in INVERTED:
            return ProblemSensor(coordinator, key)
        # Guests are listed by number and bring their name along.
        item = coordinator.data.servers[key.server][GROUPS[key.kind]][key.item]
        name = item["name"] if key.kind == "guest" else key.item
        return CLASSES[key.kind](coordinator, key, name)

    async_add_entities([CompleteSensor(coordinator)])
    add_as_they_appear(coordinator, PLATFORM_KINDS, create, async_add_entities)


class CompleteSensor(HubEntity, BinarySensorEntity):
    """Whether the server could ask all its sources."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: HomelabCoordinator) -> None:
        super().__init__(coordinator, PLATFORM, "complete")

    @property
    def is_on(self) -> bool:
        """The flag from the file."""
        return self.coordinator.data.complete


class FlagSensor(FieldEntity, BinarySensorEntity):
    """One field, as it is in the file."""

    def __init__(self, coordinator: HomelabCoordinator, key: Key) -> None:
        super().__init__(coordinator, key, PLATFORM, key.kind)
        self._attr_device_class = FLAGS[key.kind]

    @property
    def is_on(self) -> bool | None:
        """The value of the field."""
        return self.value


class ProblemSensor(FieldEntity, BinarySensorEntity):
    """The opposite of one field."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: HomelabCoordinator, key: Key) -> None:
        super().__init__(coordinator, key, PLATFORM, f"{key.kind}_problem")

    @property
    def is_on(self) -> bool | None:
        """On if something is wrong."""
        return None if self.value is None else not self.value


class ItemSensor(ServerEntity, BinarySensorEntity):
    """One service, and the common part of containers and guests."""

    def __init__(self, coordinator: HomelabCoordinator, key: Key, name: str) -> None:
        super().__init__(coordinator, key, PLATFORM, f"{key.kind}_{slugify(name)}")
        self._attr_translation_placeholders = {"name": name}
        self._attr_device_class = ITEMS[key.kind]

    @property
    def _group(self) -> Mapping[str, Any] | None:
        return self.server.get(GROUPS[self.key.kind], {})

    @property
    def item(self) -> Any:
        """The entry in the file, None if there is none."""
        return (self._group or {}).get(self.key.item)

    @property
    def available(self) -> bool:
        """A server that did not answer says nothing about its containers."""
        group = self._group
        return super().available and (group is None or self.key.item in group)

    @property
    def is_on(self) -> bool | None:
        """The value itself."""
        return self.item


class ContainerSensor(ItemSensor):
    """One container."""

    @property
    def is_on(self) -> bool | None:
        """Whether it is running."""
        return (self.item or {}).get("running")

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        """What else is known about it."""
        item = self.item or {}
        return {
            name: item.get(name) for name in ("healthy", "image_update", "expected_off")
        }


class GuestSensor(ItemSensor):
    """One virtual machine or container of a hypervisor."""

    @property
    def is_on(self) -> bool | None:
        """Whether it is running."""
        return (self.item or {}).get("running")

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        """What else is known about it."""
        return {
            "expected_off": (self.item or {}).get("expected_off"),
            "guest_id": self.key.item,
        }


CLASSES = {"container": ContainerSensor, "guest": GuestSensor, "service": ItemSensor}
