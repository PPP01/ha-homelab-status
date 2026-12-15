"""Loading, the one-minute interval and the push."""

from datetime import timedelta

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .tls import TOKEN

WEBHOOK = "/api/webhook/test-webhook-that-must-not-leak"


async def settle(hass):
    await hass.async_block_till_done(wait_background_tasks=True)


async def load(hass, entry):
    await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    return getattr(entry, "runtime_data", None)


async def pass_time(hass, freezer, seconds):
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await settle(hass)


@pytest.fixture
async def http(hass, hass_client_no_auth):
    # Has to come first: the running web server accepts no new routes.
    await async_setup_component(hass, "webhook", {})
    return await hass_client_no_auth()


@pytest.fixture
def listening(hass, entry):
    """Without a listener the coordinator does not poll. Counts the calls."""
    calls = []

    async def start():
        coordinator = await load(hass, entry)
        entry.async_on_unload(
            coordinator.async_add_listener(lambda: calls.append(coordinator.connection))
        )
        return coordinator, calls

    return start


async def test_setup_and_unload(hass, entry):
    await load(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    await load(hass, entry)  # the webhook ID must be free again
    assert entry.state is ConfigEntryState.LOADED


async def test_setup_retries(hass, entry, server, freezer):
    server.status = 500
    await load(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    server.status = 200
    await pass_time(hass, freezer, 30)
    assert entry.state is ConfigEntryState.LOADED


async def test_push_fetches_once(hass, entry, server, http):
    coordinator = await load(hass, entry)
    assert coordinator.last_push is None
    server.open.clear()
    before = server.fetches
    response = await http.post(WEBHOOK)  # answers although the fetch is stuck
    assert response.status == 200
    server.open.set()
    await settle(hass)
    assert server.fetches == before + 1
    assert abs(dt_util.utcnow() - coordinator.last_push) < timedelta(seconds=5)


async def test_push_burst(hass, entry, server, http, freezer):
    await load(hass, entry)
    before = server.fetches
    for _ in range(5):
        await http.post(WEBHOOK)
    await settle(hass)
    assert server.fetches == before + 1
    await pass_time(hass, freezer, 3)
    assert server.fetches == before + 2
    await pass_time(hass, freezer, 3)
    assert server.fetches == before + 2


async def test_push_needs_post(hass, entry, server, http):
    coordinator = await load(hass, entry)
    assert (await http.get(WEBHOOK)).status == 405
    assert coordinator.last_push is None


async def test_polls_every_minute(hass, server, listening, freezer):
    await listening()
    before = server.fetches
    for count in (1, 2, 3):
        await pass_time(hass, freezer, 61)
        assert server.fetches == before + count


async def test_stale_while_server_answers(hass, server, listening, freezer):
    server.time = dt_util.utcnow()
    coordinator, _ = await listening()
    assert coordinator.connection == "ok"
    for _ in range(2):
        await pass_time(hass, freezer, 61)
        assert coordinator.last_update_success
    await pass_time(hass, freezer, 61)
    assert not coordinator.last_update_success
    assert coordinator.connection == "stale"
    server.time = None
    await pass_time(hass, freezer, 61)
    assert coordinator.last_update_success
    assert coordinator.connection == "ok"


async def test_connection_reason_changes_while_failing(
    hass, server, listening, freezer
):
    """Home Assistant tells nobody about a second failure in a row."""
    coordinator, calls = await listening()
    server.status = 500
    await pass_time(hass, freezer, 61)
    assert coordinator.connection == calls[-1] == "cannot_connect"
    server.status = 401
    await pass_time(hass, freezer, 61)
    assert coordinator.connection == calls[-1] == "invalid_auth"


async def test_new_reason_is_logged(hass, server, listening, freezer, caplog):
    """The sensor only has the code; the place in the file is in the log."""
    await listening()
    server.status = 503
    await pass_time(hass, freezer, 61)
    server.status = 200
    server.servers = {"host_a": {"cpu": "13"}}
    for _ in range(3):
        await pass_time(hass, freezer, 61)
    errors = [
        r.getMessage()
        for r in caplog.records
        if r.levelname == "ERROR" and "homelab_status" in r.name
    ]
    assert len(errors) == 2
    assert "503" in errors[0]
    assert "servers.host_a.cpu" in errors[1]


async def test_no_secret_in_log(hass, server, http, listening, freezer, caplog):
    await listening()
    await http.post(WEBHOOK)
    await settle(hass)
    server.status = 401
    await pass_time(hass, freezer, 61)
    ours = [r.getMessage() for r in caplog.records if "homelab_status" in r.name]
    assert any("refused the token" in text for text in ours)
    assert not any(TOKEN in text or "must-not-leak" in text for text in ours)
