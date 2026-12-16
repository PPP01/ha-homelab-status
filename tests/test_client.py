"""One fetch, and what each way to fail is called."""

import asyncio
import re
from datetime import timedelta

import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
from yarl import URL

from custom_components.homelab_status import client
from custom_components.homelab_status.client import FetchError, fetch, send

from .tls import TOKEN


async def get(hass, server, **changes):
    args = {"fingerprint": server.fingerprint, "token": TOKEN} | changes
    if "url" not in args:
        args["url"] = server.url
    return await fetch(async_get_clientsession(hass), now=dt_util.utcnow(), **args)


async def fails(hass, server, **changes) -> FetchError:
    with pytest.raises(FetchError) as err:
        await get(hass, server, **changes)
    assert TOKEN not in str(err.value)
    return err.value


async def test_ok(hass, server):
    snapshot = await get(hass, server)
    assert snapshot.servers["host_a"]["cpu"] == 13
    assert server.tokens == [f"Bearer {TOKEN}"]


async def test_wrong_fingerprint_sends_nothing(hass, server):
    await get(hass, server)  # a good connection before must not help
    server.tokens.clear()
    assert (await fails(hass, server, fingerprint="00" * 32)).code == (
        "wrong_certificate"
    )
    assert server.tokens == []


async def test_self_signed_without_fingerprint(hass, server):
    # The client hangs up in the middle of the handshake. The server sees that as
    # an error of its own, which would fail the test.
    asyncio.get_running_loop().set_exception_handler(lambda loop, context: None)
    assert (await fails(hass, server, fingerprint=None)).code == "wrong_certificate"
    assert server.tokens == []


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "invalid_auth"),
        (403, "invalid_auth"),
        (404, "cannot_connect"),
        (500, "cannot_connect"),
    ],
)
async def test_status(hass, server, status, code):
    server.status = status
    error = await fails(hass, server)
    assert error.code == code
    assert str(status) in str(error)


async def test_redirect_not_followed(hass, server):
    server.status = 302
    assert (await fails(hass, server)).code == "cannot_connect"
    assert server.elsewhere == []


async def test_refused(hass, server):
    url = server.url
    await server.close()
    error = await fails(hass, server, url=url)
    assert error.code == "cannot_connect"
    # This text is shown in the setup dialog.
    assert URL(url).authority in str(error)
    assert "object at" not in str(error)


async def test_timeout(hass, server, monkeypatch):
    monkeypatch.setattr(client, "TIMEOUT", 0.2)
    server.open.clear()
    assert (await fails(hass, server)).code == "cannot_connect"


async def test_invalid_data(hass, server):
    server.servers = {"host_a": {"cpu": "much"}}
    error = await fails(hass, server)
    assert error.code == "invalid_data"
    assert "servers.host_a.cpu" in str(error)


async def test_stale(hass, server):
    server.time = dt_util.utcnow() - timedelta(minutes=4)
    assert (await fails(hass, server)).code == "stale"


async def test_send(hass, server):
    session = async_get_clientsession(hass)
    access = {"fingerprint": server.fingerprint, "token": TOKEN}
    for number in (1, 2):
        await send(session, f"{server.url}?x=1", **access, order={"number": number})
    assert list(server.orders.values()) == [{"number": 1}, {"number": 2}]
    assert all(re.fullmatch("[0-9a-f]{32}", name) for name in server.orders)
    assert server.order_tokens == [f"Bearer {TOKEN}"] * 2


async def test_send_fails(hass, server):
    session = async_get_clientsession(hass)
    with pytest.raises(FetchError) as err:
        await send(session, server.url, "00" * 32, TOKEN, {})
    assert err.value.code == "wrong_certificate"
    assert server.order_tokens == []
    server.order_status = 404
    with pytest.raises(FetchError, match="404"):
        await send(session, server.url, server.fingerprint, TOKEN, {})
