"""Homelab Status: the state of your servers from one JSON file."""

from __future__ import annotations

from aiohttp import web
from aiohttp.hdrs import METH_POST
from homeassistant.components import webhook
from homeassistant.const import CONF_WEBHOOK_ID
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .coordinator import HomelabConfigEntry, HomelabCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: HomelabConfigEntry) -> bool:
    """Fetch once, then listen for pushes."""
    coordinator = HomelabCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    _listen_for_push(hass, entry)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HomelabConfigEntry) -> bool:
    """Nothing to do besides what was handed to entry.async_on_unload."""
    return True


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
