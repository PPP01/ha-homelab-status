"""Both languages are complete and say the same."""

import json
import re
from pathlib import Path

import pytest

import custom_components.homelab_status as integration
from custom_components.homelab_status import binary_sensor, client, sensor
from custom_components.homelab_status.catalog import GROUPS
from custom_components.homelab_status.model import HEALTH

FOLDER = Path(integration.__file__).parent
CODES = set(client.CODES)


def texts(value, path="") -> dict[str, str]:
    if isinstance(value, str):
        return {path: value}
    found = {}
    for key, item in value.items():
        found |= texts(item, f"{path}.{key}" if path else key)
    return found


def load(language: str) -> dict:
    return json.loads((FOLDER / "translations" / f"{language}.json").read_text("utf-8"))


def placeholders(text: str) -> set[str]:
    return set(re.findall(r"{(\w+)}", text))


def test_same_keys_and_placeholders():
    english, german = texts(load("en")), texts(load("de"))
    assert english.keys() == german.keys()
    assert all(english.values())
    assert all(german.values())
    for key, text in english.items():
        assert placeholders(text) == placeholders(german[key]), key


@pytest.mark.parametrize("language", ["en", "de"])
def test_every_error_has_a_text(language):
    config = load(language)["config"]
    assert config["error"].keys() == CODES | {"https_required", "invalid_fingerprint"}
    assert config["abort"].keys() == {"already_configured", "reconfigure_successful"}
    fields = {"url", "fingerprint", "token"}
    for step in ("user", "reconfigure"):
        assert config["step"][step]["data"].keys() == fields
    assert "{webhook_url}" in config["step"]["push"]["description"]
    assert "{webhook_url}" in config["step"]["reconfigure"]["description"]


def test_codes_match_the_client():
    """A code added to the client needs a text."""
    source = (FOLDER / "client.py").read_text("utf-8")
    assert set(re.findall(r'FetchError\(\s*"(\w+)"', source)) == CODES


@pytest.mark.parametrize("language", ["en", "de"])
def test_every_entity_has_a_name(language):
    entity = load(language)["entity"]
    hub_sensors = {"alerts", "evaluated", "connection", "last_push"}
    assert entity["sensor"].keys() == sensor.PLATFORM_KINDS | hub_sensors
    assert entity["binary_sensor"].keys() == binary_sensor.PLATFORM_KINDS | {"complete"}
    for group in GROUPS:
        assert "{name}" in entity["binary_sensor"][group]["name"]
    assert entity["sensor"]["health"]["state"].keys() == set(HEALTH)
    assert entity["sensor"]["connection"]["state"].keys() == CODES | {"ok"}
