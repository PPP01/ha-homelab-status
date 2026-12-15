"""The setup and reconfigure dialogs, against a real HTTPS server."""

from datetime import timedelta

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    get_schema_suggested_value,
)

from custom_components.homelab_status.config_flow import normalize_fingerprint
from custom_components.homelab_status.const import DOMAIN

from .helpers import settle
from .tls import TOKEN

HEX = "0123456789abcdef" * 4
COLONS = ":".join(HEX[i : i + 2] for i in range(0, 64, 2)).upper()


def answers(server, **changes) -> dict:
    data = {"url": server.url, "fingerprint": server.fingerprint, "token": TOKEN}
    return {k: v for k, v in (data | changes).items() if v is not None}


async def submit(hass, flow, data):
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], data)
    await settle(hass)
    return result


async def start(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


async def test_happy_path(hass, server):
    hass.config.internal_url = "http://home.test:8123"
    form = await start(hass)
    assert (form["type"], form["step_id"]) == (FlowResultType.FORM, "user")
    # Copied addresses and tokens tend to bring a space or a line break along.
    push = await submit(
        hass, form, answers(server, url=f" {server.url} ", token=f"{TOKEN}\n")
    )
    assert (push["type"], push["step_id"]) == (FlowResultType.FORM, "push")
    address = push["description_placeholders"]["webhook_url"]
    assert hass.config_entries.async_entries(DOMAIN) == []

    done = await submit(hass, push, {})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert done["title"] == "Homelab Status"
    entry = done["result"]
    assert entry.unique_id == server.url
    webhook_id = entry.data["webhook_id"]
    assert len(webhook_id) == 64
    assert address == f"http://home.test:8123/api/webhook/{webhook_id}"
    assert dict(entry.data) == {
        "url": server.url,
        "fingerprint": server.fingerprint,
        "token": TOKEN,
        "webhook_id": webhook_id,
    }
    assert entry.state is ConfigEntryState.LOADED


async def test_unknown_own_address(hass, server):
    """With HTTPS of its own, Home Assistant does not know its name."""
    form = await start(hass)
    hass.config.api.use_ssl = True
    hass.config.api.port = 8443
    push = await submit(hass, form, answers(server))
    address = push["description_placeholders"]["webhook_url"]
    assert address.startswith("https://<home-assistant>:8443/api/webhook/")


@pytest.mark.parametrize(
    "text",
    [
        HEX,
        HEX.upper(),
        COLONS,
        f"sha256 Fingerprint={COLONS}",
        f"SHA256 Fingerprint={COLONS}\n",
        " ".join(HEX[i : i + 4] for i in range(0, 64, 4)),
    ],
)
def test_fingerprint_forms(text):
    assert normalize_fingerprint(text) == HEX


@pytest.mark.parametrize("text", ["", "  "])
def test_no_fingerprint(text):
    assert normalize_fingerprint(text) is None


@pytest.mark.parametrize(
    "text", [HEX[:-1], HEX + "00", "g" * 64, "sha256 Fingerprint="]
)
def test_bad_fingerprint(text):
    with pytest.raises(ValueError):
        normalize_fingerprint(text)


async def test_bad_fingerprint_in_form(hass, server):
    result = await submit(hass, await start(hass), answers(server, fingerprint="abc"))
    assert result["errors"] == {"fingerprint": "invalid_fingerprint"}
    assert server.fetches == 0


@pytest.mark.parametrize(
    "url",
    [
        "http://status.test/status.json",
        "status.test/status.json",
        "https://",
        "https://[",
        "https://user:secret@status.test/status.json",
    ],
)
async def test_https_required(hass, server, url):
    result = await submit(hass, await start(hass), answers(server, url=url))
    assert result["errors"] == {"url": "https_required"}
    assert server.fetches == 0


def _refuse(server):
    server.status = 401


def _break(server):
    server.status = 500


def _garble(server):
    server.servers = {"host_a": {"cpu": "much"}}


def _age(server):
    server.time = dt_util.utcnow() - timedelta(minutes=10)


@pytest.mark.parametrize(
    ("trouble", "changes", "code"),
    [
        (_refuse, {}, "invalid_auth"),
        (_break, {}, "cannot_connect"),
        (_garble, {}, "invalid_data"),
        (_age, {}, "stale"),
        (lambda server: None, {"fingerprint": HEX}, "wrong_certificate"),
    ],
)
async def test_errors_keep_form_open(hass, server, caplog, trouble, changes, code):
    good = (server.status, server.servers, server.time)
    trouble(server)
    form = await submit(hass, await start(hass), answers(server, **changes))
    assert (form["type"], form["step_id"]) == (FlowResultType.FORM, "user")
    assert form["errors"] == {"base": code}
    assert form["description_placeholders"]["detail"]
    if code == "invalid_data":
        assert "servers.host_a.cpu" in form["description_placeholders"]["detail"]

    server.status, server.servers, server.time = good
    push = await submit(hass, form, answers(server))
    assert push["step_id"] == "push"
    assert TOKEN not in caplog.text


async def test_already_configured(hass, server, entry):
    result = await submit(hass, await start(hass), answers(server))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_abandoned_dialog_blocks_nothing(hass, server):
    await submit(hass, await start(hass), answers(server))
    again = await submit(hass, await start(hass), answers(server))
    assert again["step_id"] == "push"


async def test_reconfigure(hass, server, entry):
    old = dict(entry.data)
    hass.config_entries.async_update_entry(entry, data=old | {"fingerprint": HEX})
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY

    form = await entry.start_reconfigure_flow(hass)
    assert form["step_id"] == "reconfigure"
    shown = {
        key: get_schema_suggested_value(form["data_schema"].schema, key)
        for key in ("url", "fingerprint", "token")
    }
    assert shown == {"url": server.url, "fingerprint": HEX, "token": None}
    address = form["description_placeholders"]["webhook_url"]
    assert address.endswith(old["webhook_id"])

    result = await submit(hass, form, answers(server, token=None))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert dict(entry.data) == old
    assert entry.state is ConfigEntryState.LOADED
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_reconfigure_address_and_token(hass, server, entry):
    hass.config_entries.async_update_entry(
        entry,
        unique_id="https://old.test/status.json",
        data=dict(entry.data) | {"url": "https://old.test/status.json", "token": "old"},
    )
    form = await entry.start_reconfigure_flow(hass)
    await submit(hass, form, answers(server))
    assert entry.unique_id == entry.data["url"] == server.url
    assert entry.data["token"] == TOKEN


async def test_reconfigure_error_changes_nothing(hass, server, entry):
    old = dict(entry.data)
    form = await entry.start_reconfigure_flow(hass)
    form = await submit(hass, form, answers(server, fingerprint=HEX))
    assert form["step_id"] == "reconfigure"
    assert form["errors"] == {"base": "wrong_certificate"}
    assert dict(entry.data) == old


async def test_reconfigure_to_address_of_another_entry(hass, server, entry):
    other = MockConfigEntry(domain=DOMAIN, unique_id="https://b.test/x", data={})
    other.add_to_hass(hass)
    form = await entry.start_reconfigure_flow(hass)
    result = await submit(hass, form, answers(server, url="https://b.test/x"))
    assert result["reason"] == "already_configured"
