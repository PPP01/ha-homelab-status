"""The actions: acknowledge an issue, or take that back."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from homeassistant.helpers import config_validation as cv

from .client import FetchError
from .const import DOMAIN
from .coordinator import HomelabCoordinator

ACKNOWLEDGE = "acknowledge"
UNACKNOWLEDGE = "unacknowledge"

ATTR_SERVER = "server"
ATTR_ISSUE = "issue"
SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_SERVER): cv.string,
        vol.Optional(ATTR_ISSUE): vol.All(cv.ensure_list, [cv.string]),
    }
)


def async_register_services(hass: HomeAssistant) -> None:
    """Make both actions available."""

    async def handle(call: ServiceCall) -> None:
        await _require_admin(hass, call)
        await _order(hass, call)

    for action in (ACKNOWLEDGE, UNACKNOWLEDGE):
        hass.services.async_register(DOMAIN, action, handle, schema=SCHEMA)


async def _require_admin(hass: HomeAssistant, call: ServiceCall) -> None:
    """Acknowledging means "I have read this", which no automation can say.

    Home Assistant's own admin check lets calls without a user pass.
    """
    if call.context.user_id is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="user_required"
        )
    user = await hass.auth.async_get_user(call.context.user_id)
    if user is None or not user.is_admin:
        raise Unauthorized(context=call.context)


async def _order(hass: HomeAssistant, call: ServiceCall) -> None:
    server = call.data[ATTR_SERVER]
    coordinator = _coordinator_of(hass, server)
    if not coordinator.data.accepts_acknowledgements:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="not_supported"
        )
    issues = coordinator.data.servers[server].get("issues") or ()
    if (wanted := call.data.get(ATTR_ISSUE)) is None:
        # What is planned counts as acknowledged, but nobody did that by hand.
        wanted = [
            issue["id"]
            for issue in issues
            if (
                not issue["acknowledged"]
                if call.service == ACKNOWLEDGE
                else issue["acknowledged_at"] is not None
            )
        ]
    elif unknown := set(wanted) - {issue["id"] for issue in issues}:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="issue_not_found",
            translation_placeholders={
                "server": server,
                "issue": ", ".join(sorted(unknown)),
            },
        )
    if not wanted:
        return
    try:
        await coordinator.async_send(
            {"action": call.service, "server": server, "issues": wanted}
        )
    except FetchError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="send_failed",
            translation_placeholders={"detail": str(err)},
        ) from err


def _coordinator_of(hass: HomeAssistant, server: str) -> HomelabCoordinator:
    """The entry whose file has this server; the first one if several do."""
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        if server in entry.runtime_data.data.servers:
            return entry.runtime_data
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="server_not_found",
        translation_placeholders={"server": server},
    )
