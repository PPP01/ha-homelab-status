"""Set up and change the connection in the user interface."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.components import webhook
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_TOKEN, CONF_URL, CONF_WEBHOOK_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.network import NoURLAvailableError
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import dt as dt_util
from yarl import URL

from .client import FetchError, fetch
from .const import CONF_FINGERPRINT, DOMAIN

TITLE = "Homelab Status"


def _schema(token: type[vol.Marker]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_URL): TextSelector(
                TextSelectorConfig(type=TextSelectorType.URL)
            ),
            vol.Optional(CONF_FINGERPRINT): TextSelector(),
            token(CONF_TOKEN): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            ),
        }
    )


def normalize_fingerprint(text: str) -> str | None:
    """Accept what openssl and browsers show; nothing entered means None."""
    if not text.strip():
        return None
    digits = re.sub(r"^.*=|[:\s]", "", text.strip()).lower()
    if not re.fullmatch(r"[0-9a-f]{64}", digits):
        raise ValueError("a SHA-256 fingerprint has 64 hexadecimal digits")
    return digits


def _is_https(text: str) -> bool:
    try:
        url = URL(text)
    except ValueError:
        return False
    # A user name in the address would clash with the token.
    return url.scheme == "https" and bool(url.host) and url.user is None


def _webhook_url(hass: HomeAssistant, webhook_id: str) -> str:
    try:
        return webhook.async_generate_url(
            hass, webhook_id, allow_external=False, prefer_external=False
        )
    except NoURLAvailableError:
        # Usually because Home Assistant has a certificate of its own, whose name
        # only the user knows.
        api = hass.config.api
        scheme = "https" if api.use_ssl else "http"
        path = webhook.async_generate_path(webhook_id)
        return f"{scheme}://<home-assistant>:{api.port}{path}"


class HomelabConfigFlow(ConfigFlow, domain=DOMAIN):
    """One entry per address."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the connection and try it."""
        errors: dict[str, str] = {}
        detail = ""
        if user_input is not None:
            data, errors, detail = await self._check(user_input)
            if not errors:
                # An abandoned dialog must not block a new one.
                await self.async_set_unique_id(data[CONF_URL], raise_on_progress=False)
                self._abort_if_unique_id_configured()
                self._data = data | {CONF_WEBHOOK_ID: webhook.async_generate_id()}
                return await self.async_step_push()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                _schema(vol.Required), user_input
            ),
            errors=errors,
            description_placeholders={"detail": detail},
        )

    async def async_step_push(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the address for the push, which is optional."""
        if user_input is not None:
            return self.async_create_entry(title=TITLE, data=self._data)
        return self.async_show_form(
            step_id="push",
            data_schema=vol.Schema({}),
            description_placeholders={
                "webhook_url": _webhook_url(self.hass, self._data[CONF_WEBHOOK_ID])
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the connection; the webhook address stays as it is."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        detail = ""
        if user_input is not None:
            url = user_input[CONF_URL].strip()
            if url != entry.unique_id:
                await self.async_set_unique_id(url, raise_on_progress=False)
                self._abort_if_unique_id_configured()
            data, errors, detail = await self._check(
                user_input, old_token=entry.data[CONF_TOKEN]
            )
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, unique_id=url, data_updates=data
                )
        # The stored token never leaves Home Assistant, not even into this form.
        shown = user_input or {
            CONF_URL: entry.data[CONF_URL],
            CONF_FINGERPRINT: entry.data.get(CONF_FINGERPRINT),
        }
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                _schema(vol.Optional), shown
            ),
            errors=errors,
            description_placeholders={
                "detail": detail,
                "webhook_url": _webhook_url(self.hass, entry.data[CONF_WEBHOOK_ID]),
            },
        )

    async def _check(
        self, user_input: Mapping[str, Any], old_token: str = ""
    ) -> tuple[dict[str, Any], dict[str, str], str]:
        """Return the cleaned data, the errors by field and the cause."""
        data: dict[str, Any] = {
            CONF_URL: user_input[CONF_URL].strip(),
            CONF_TOKEN: user_input.get(CONF_TOKEN, "").strip() or old_token,
        }
        if not _is_https(data[CONF_URL]):
            return data, {CONF_URL: "https_required"}, ""
        try:
            data[CONF_FINGERPRINT] = normalize_fingerprint(
                user_input.get(CONF_FINGERPRINT, "")
            )
        except ValueError:
            return data, {CONF_FINGERPRINT: "invalid_fingerprint"}, ""
        try:
            await fetch(
                async_get_clientsession(self.hass),
                url=data[CONF_URL],
                fingerprint=data[CONF_FINGERPRINT],
                token=data[CONF_TOKEN],
                now=dt_util.utcnow(),
            )
        except FetchError as err:
            return data, {"base": err.code}, str(err)
        return data, {}, ""
