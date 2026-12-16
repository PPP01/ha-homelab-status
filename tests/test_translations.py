"""Both languages are complete and say the same."""

import json
import re
from pathlib import Path

import pytest
import yaml
from homeassistant.helpers.translation import recursive_flatten

import custom_components.homelab_status as integration
from custom_components.homelab_status import binary_sensor, client, sensor, services
from custom_components.homelab_status.catalog import GROUPS
from custom_components.homelab_status.model import HEALTH

FOLDER = Path(integration.__file__).parent
CODES = set(client.CODES)


def load(language: str) -> dict:
    return json.loads((FOLDER / "translations" / f"{language}.json").read_text("utf-8"))


def placeholders(text: str) -> set[str]:
    return set(re.findall(r"{(\w+)}", text))


def test_same_keys_and_placeholders():
    english, german = (
        recursive_flatten("", load(language)) for language in ("en", "de")
    )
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


@pytest.mark.parametrize("language", ["en", "de"])
def test_every_action_has_texts(language):
    texts = load(language)
    described = yaml.safe_load((FOLDER / "services.yaml").read_text("utf-8"))
    icons = json.loads((FOLDER / "icons.json").read_text("utf-8"))
    actions = {services.ACKNOWLEDGE, services.UNACKNOWLEDGE}
    assert texts["services"].keys() == described.keys() == actions
    assert icons["services"].keys() == actions
    for name, action in described.items():
        assert texts["services"][name]["fields"].keys() == action["fields"].keys()
    source = (FOLDER / "services.py").read_text("utf-8")
    keys = set(re.findall(r'translation_key="(\w+)"', source))
    assert texts["exceptions"].keys() == keys
