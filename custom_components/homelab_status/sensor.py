"""Numbers, times and texts."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    MAX_LENGTH_STATE_STATE,
    PERCENTAGE,
    EntityCategory,
    Platform,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .catalog import Key
from .client import CODES
from .coordinator import HomelabConfigEntry, HomelabCoordinator
from .entity import FieldEntity, HubEntity, add_as_they_appear
from .model import HEALTH


def _plain(items: Iterable[Mapping[str, Any]] | None) -> list[dict[str, Any]] | None:
    """Attributes have to survive JSON, so times become text."""
    if items is None:
        return None
    return [
        {
            name: value.isoformat() if isinstance(value, datetime) else value
            for name, value in item.items()
        }
        for item in items
    ]


def _percent(kind: str) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=kind,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    )


def _time(kind: str) -> SensorEntityDescription:
    return SensorEntityDescription(key=kind, device_class=SensorDeviceClass.TIMESTAMP)


DESCRIPTIONS = {
    description.key: description
    for description in (
        SensorEntityDescription(
            key="health", device_class=SensorDeviceClass.ENUM, options=list(HEALTH)
        ),
        _time("clears_at"),
        SensorEntityDescription(key="reason"),
        _percent("cpu"),
        _percent("memory"),
        _percent("disk"),
        _percent("storage"),
        SensorEntityDescription(
            key="temperature",
            device_class=SensorDeviceClass.TEMPERATURE,
            native_unit_of_measurement=UnitOfTemperature.CELSIUS,
            state_class=SensorStateClass.MEASUREMENT,
        ),
        _time("boot"),
        _time("backup_time"),
        SensorEntityDescription(key="updates"),
        SensorEntityDescription(key="image_updates"),
        SensorEntityDescription(key="mounts"),
    )
}
PLATFORM_KINDS = DESCRIPTIONS.keys()

# Attribute -> field of the server
DETAILS = {
    "reason": {"findings": "findings", "muted": "muted", "issues": "issues"},
    "disk": {"path": "disk_path"},
    "storage": {"storage_name": "storage_name"},
    "mounts": {"total": "mounts_total", "missing": "mounts_missing"},
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HomelabConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    coordinator = entry.runtime_data

    def create(key: Key) -> ServerSensor:
        cls = ReasonSensor if key.kind == "reason" else ServerSensor
        return cls(coordinator, key)

    async_add_entities(
        [
            AlertsSensor(coordinator, Platform.SENSOR, "alerts"),
            EvaluatedSensor(coordinator, Platform.SENSOR, "evaluated"),
            ConnectionSensor(coordinator, Platform.SENSOR, "connection"),
            LastPushSensor(coordinator, Platform.SENSOR, "last_push"),
        ]
    )
    add_as_they_appear(coordinator, PLATFORM_KINDS, create, async_add_entities)


class ServerSensor(FieldEntity, SensorEntity):
    """One field, as it is in the file."""

    def __init__(self, coordinator: HomelabCoordinator, key: Key) -> None:
        super().__init__(coordinator, key, Platform.SENSOR, key.kind)
        self.entity_description = DESCRIPTIONS[key.kind]

    @property
    def native_value(self) -> Any:
        """The value of the field."""
        return self.value

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        """Fields that explain this one."""
        details = DETAILS.get(self.key.kind, {})
        return {name: self.server.get(field) for name, field in details.items()}


class ReasonSensor(ServerSensor):
    """Why the health is not green."""

    _unrecorded_attributes = frozenset({"findings", "muted", "issues"})

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        """The lists, and each issue with what is needed to acknowledge it."""
        attributes = super().extra_state_attributes
        return {**attributes, "issues": _plain(attributes["issues"])}

    @property
    def native_value(self) -> str | None:
        """Empty if there is nothing to explain, unknown if nobody knows."""
        if self.value is None:
            return None if self.server.get("health") is None else ""
        if len(self.value) > MAX_LENGTH_STATE_STATE:
            return self.value[: MAX_LENGTH_STATE_STATE - 1] + "…"
        return self.value


class AlertsSensor(HubEntity, SensorEntity):
    """How many alerts are active, with all of them as an attribute."""

    _unrecorded_attributes = frozenset({"alerts"})

    @property
    def native_value(self) -> int | None:
        """The number of alerts."""
        alerts = self.coordinator.data.alerts
        return None if alerts is None else len(alerts)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        """The alerts themselves."""
        return {"alerts": _plain(self.coordinator.data.alerts)}


class EvaluatedSensor(HubEntity, SensorEntity):
    """When the server evaluated everything."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> datetime:
        """The time from the file."""
        return self.coordinator.data.time


class ConnectionSensor(HubEntity, SensorEntity):
    """Why there is no data. Has to work when nothing else does."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = ["ok", *CODES]

    @property
    def available(self) -> bool:
        """Always."""
        return True

    @property
    def native_value(self) -> str:
        """`ok` or the code of the last failure."""
        return self.coordinator.connection


class LastPushSensor(HubEntity, SensorEntity):
    """When the server last called the webhook."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        """Always: a push can arrive while fetching fails."""
        return True

    @property
    def native_value(self) -> datetime | None:
        """Unknown until the first push after a start."""
        return self.coordinator.last_push
