"""Homelab Status: the state of your servers from one JSON file."""

from __future__ import annotations

from aiohttp import web
from aiohttp.hdrs import METH_POST
from homeassistant.components import webhook
from homeassistant.const import CONF_WEBHOOK_ID, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .catalog import Key
from .cleanup import MissingTracker
from .const import DOMAIN
from .coordinator import HomelabConfigEntry, HomelabCoordinator
from .entity import HUB
from .services import async_register_services

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions, whether or not an entry can be loaded."""
    async_register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HomelabConfigEntry) -> bool:
    """Fetch once, create the entities, then listen for pushes."""
    coordinator = HomelabCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    # The servers refer to this device, so it has to exist before them.
    hub = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        entry_type=dr.DeviceEntryType.SERVICE,
    )
    coordinator.hub_id = hub.id
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _clean_up_regularly(hass, entry)
    _listen_for_push(hass, entry)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HomelabConfigEntry) -> bool:
    """Remove the entities; the rest is in entry.async_on_unload."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _listen_for_push(hass: HomeAssistant, entry: HomelabConfigEntry) -> None:
    """Register the webhook. A push carries no data, it only says "fetch now"."""
    webhook_id = entry.data[CONF_WEBHOOK_ID]

    async def handle(
        hass: HomeAssistant, webhook_id: str, request: web.Request
    ) -> None:
        entry.runtime_data.handle_push()

    webhook.async_register(
        hass,
        DOMAIN,
        entry.title,
        webhook_id,
        handle,
        local_only=True,
        allowed_methods=[METH_POST],
    )
    entry.async_on_unload(lambda: webhook.async_unregister(hass, webhook_id))


def _clean_up_regularly(hass: HomeAssistant, entry: HomelabConfigEntry) -> None:
    """Delete what has been missing from the file for a day."""
    coordinator = entry.runtime_data
    tracker = MissingTracker()

    @callback
    def clean_up() -> None:
        if not coordinator.last_update_success:
            return
        # The registry also has what went missing while Home Assistant was down.
        registered = _registered(hass, entry)
        gone = tracker.update(set(registered), coordinator.data, dt_util.utcnow())
        for key in gone:
            er.async_get(hass).async_remove(registered[key])
        coordinator.known -= gone
        if gone:
            _remove_empty_devices(hass, entry)

    clean_up()
    entry.async_on_unload(coordinator.async_add_listener(clean_up))


def _registered(hass: HomeAssistant, entry: HomelabConfigEntry) -> dict[Key, str]:
    """All server entities Home Assistant remembers, with their entity IDs."""
    prefix = f"{entry.entry_id}:"
    found = {
        Key.from_uid(entity.unique_id.removeprefix(prefix)): entity.entity_id
        for entity in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
    }
    return {key: entity_id for key, entity_id in found.items() if key.server != HUB}


def _remove_empty_devices(hass: HomeAssistant, entry: HomelabConfigEntry) -> None:
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        if device.id != entry.runtime_data.hub_id and not er.async_entries_for_device(
            entities, device.id, include_disabled_entities=True
        ):
            devices.async_remove_device(device.id)
