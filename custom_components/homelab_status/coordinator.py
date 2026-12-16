"""Keep the data current: once a minute, and right away after a push."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_TOKEN, CONF_URL
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .catalog import Key
from .client import FetchError, fetch, send
from .const import CONF_FINGERPRINT, DOMAIN, LOGGER, PUSH_COOLDOWN, UPDATE_INTERVAL
from .model import Snapshot

type HomelabConfigEntry = ConfigEntry[HomelabCoordinator]


async def async_fetch(hass: HomeAssistant, data: Mapping[str, Any]) -> Snapshot:
    """Fetch with the data of a config entry, existing or about to be created."""
    return await fetch(
        async_get_clientsession(hass),
        url=data[CONF_URL],
        fingerprint=data[CONF_FINGERPRINT],
        token=data[CONF_TOKEN],
        now=dt_util.utcnow(),
    )


class HomelabCoordinator(DataUpdateCoordinator[Snapshot]):
    """Fetches the file for one config entry."""

    config_entry: HomelabConfigEntry

    def __init__(self, hass: HomeAssistant, entry: HomelabConfigEntry) -> None:
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
            request_refresh_debouncer=Debouncer(
                hass, LOGGER, cooldown=PUSH_COOLDOWN, immediate=True, background=True
            ),
        )
        self.connection = "ok"  # or the code of the last FetchError
        self.last_push: datetime | None = None
        self.known: set[Key] = set()  # everything that has an entity object
        self.hub_id = ""  # device ID, set before the platforms start

    async def _async_update_data(self) -> Snapshot:
        try:
            snapshot = await async_fetch(self.hass, self.config_entry.data)
        except FetchError as err:
            changed = err.code != self.connection
            self.connection = err.code
            # Home Assistant logs the first failure only, and tells listeners about
            # no other. A new reason has to show up in both places.
            if changed and not self.last_update_success:
                LOGGER.error("Error fetching %s data: %s", self.name, err)
                self.async_update_listeners()
            raise UpdateFailed(str(err)) from err
        self.connection = "ok"
        return snapshot

    async def async_send(self, order: Mapping[str, Any]) -> None:
        """Leave an order for the server. Its next evaluation shows the result."""
        data = self.config_entry.data
        await send(
            async_get_clientsession(self.hass),
            url=data[CONF_URL],
            fingerprint=data[CONF_FINGERPRINT],
            token=data[CONF_TOKEN],
            order=order,
        )

    @callback
    def handle_push(self) -> None:
        """Fetch soon, without making the sender wait for it."""
        self.last_push = dt_util.utcnow()
        self.async_update_listeners()
        self.config_entry.async_create_background_task(
            self.hass, self.async_request_refresh(), f"{DOMAIN} push"
        )
