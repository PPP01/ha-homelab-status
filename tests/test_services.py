"""The actions, from the call to what the server receives."""

import pytest
from homeassistant.core import Context
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from voluptuous import Invalid

from custom_components.homelab_status.const import DOMAIN

from .helpers import load

OPEN = {"severity": "red", "text": "x", "acknowledged": False}
DONE = OPEN | {"acknowledged": True, "acknowledged_at": "2026-12-15T17:00:00Z"}
PLANNED = OPEN | {"acknowledged": True, "planned_until": "2026-12-16T12:00:00Z"}


@pytest.fixture
async def ready(hass, server, entry):
    """A loaded entry; the server has issues of every sort."""
    server.servers = {
        "host_a": {
            "issues": [
                {"id": "open:1"} | OPEN,
                {"id": "open:2"} | OPEN,
                {"id": "done"} | DONE,
                {"id": "planned"} | PLANNED,
            ]
        },
        "host_b": {"issues": [{"id": "other"} | OPEN]},
        "host_c": {},
    }
    server.top = {"accepts_acknowledgements": True}
    await load(hass, entry)
    return server


async def call(hass, user, action="acknowledge", **data):
    context = Context(user_id=user.id if user else None)
    await hass.services.async_call(DOMAIN, action, data, blocking=True, context=context)


@pytest.mark.parametrize(
    ("action", "data", "issues"),
    [
        ("acknowledge", {"issue": "open:1"}, ["open:1"]),
        ("acknowledge", {"issue": ["open:1", "done"]}, ["open:1", "done"]),
        ("acknowledge", {}, ["open:1", "open:2"]),
        ("unacknowledge", {"issue": "done"}, ["done"]),
        ("unacknowledge", {}, ["done"]),
    ],
)
async def test_order(hass, hass_admin_user, ready, action, data, issues):
    await call(hass, hass_admin_user, action, server="host_a", **data)
    assert list(ready.orders.values()) == [
        {"action": action, "server": "host_a", "issues": issues}
    ]


async def test_nothing_to_do(hass, hass_admin_user, ready):
    await call(hass, hass_admin_user, server="host_c")
    await call(hass, hass_admin_user, "unacknowledge", server="host_b")
    assert ready.order_tokens == []


async def test_only_an_admin_in_person(hass, hass_read_only_user, ready):
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, None, server="host_a")
    assert err.value.translation_key == "user_required"
    with pytest.raises(Unauthorized):
        await call(hass, hass_read_only_user, server="host_a")
    assert ready.order_tokens == []


@pytest.mark.parametrize(
    ("data", "key"),
    [
        ({"server": "nowhere"}, "server_not_found"),
        ({"server": "host_a", "issue": "gone"}, "issue_not_found"),
        ({"server": "host_c", "issue": "gone"}, "issue_not_found"),
    ],
)
async def test_refused(hass, hass_admin_user, ready, data, key):
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, hass_admin_user, **data)
    assert err.value.translation_key == key
    assert ready.order_tokens == []


async def test_not_supported(hass, hass_admin_user, server, entry):
    await load(hass, entry)
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, hass_admin_user, server="host_a")
    assert err.value.translation_key == "not_supported"


async def test_server_refuses(hass, hass_admin_user, ready):
    ready.order_status = 500
    with pytest.raises(HomeAssistantError) as err:
        await call(hass, hass_admin_user, server="host_a")
    assert err.value.translation_key == "send_failed"
    assert "500" in err.value.translation_placeholders["detail"]


async def test_there_without_an_entry(hass, hass_admin_user, entry, server):
    """The action exists even if the first fetch failed, and says what is wrong."""
    server.status = 500
    await load(hass, entry)
    with pytest.raises(ServiceValidationError):
        await call(hass, hass_admin_user, server="host_a")
    with pytest.raises(Invalid):
        await call(hass, hass_admin_user)
