"""Shared fixtures."""

# Imported first on purpose: the Home Assistant test package has a folder named
# custom_components too, and whichever is imported first wins. Without this line
# Home Assistant reports "Integration not found".
import custom_components.homelab_status  # noqa: F401, I001

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    load_fixture_bytes,
)

from custom_components.homelab_status.const import DOMAIN

from .certificate import make_certificate
from .tls import TOKEN, WEBHOOK_ID, StatusServer


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Let Home Assistant load this integration in every test."""


@pytest.fixture
def example() -> bytes:
    """The example file from docs/format.md."""
    return load_fixture_bytes("example.json")


@pytest.fixture(scope="session")
def certificate(tmp_path_factory):
    """One throwaway key pair for the whole run."""
    return make_certificate(tmp_path_factory.mktemp("tls"))


@pytest.fixture
async def server(socket_enabled, certificate):
    """A running HTTPS server with the file."""
    server = StatusServer(*certificate)
    await server.start()
    yield server
    await server.close()


@pytest.fixture
def entry(hass, server) -> MockConfigEntry:
    """A configured entry that points to the server, not loaded yet."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Homelab Status",
        unique_id=server.url,
        data={
            "url": server.url,
            "fingerprint": server.fingerprint,
            "token": TOKEN,
            "webhook_id": WEBHOOK_ID,
        },
    )
    entry.add_to_hass(hass)
    return entry
