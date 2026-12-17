"""What Home Assistant shows for a file."""

import json

import pytest
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.homelab_status.binary_sensor import PLATFORM_KINDS as BINARY
from custom_components.homelab_status.catalog import FIELDS, GROUPS, present
from custom_components.homelab_status.model import SERVER_FIELDS
from custom_components.homelab_status.sensor import (
    DETAILS,
    AlertsSensor,
    ReasonSensor,
)
from custom_components.homelab_status.sensor import (
    PLATFORM_KINDS as SENSOR,
)

from .helpers import later, load, settle


@pytest.fixture
def example_server(server, example):
    data = json.loads(example)
    server.servers = data["servers"]
    server.top = {"alerts": data["alerts"]}
    return server


def registered(hass, entry) -> dict[str, str]:
    """Unique ID without the entry ID -> entity ID."""
    entries = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    return {
        e.unique_id.removeprefix(f"{entry.entry_id}:"): e.entity_id for e in entries
    }


def devices(hass, entry) -> dict[str, dr.DeviceEntry]:
    entries = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return {device.name: device for device in entries}


async def test_example_states(hass, example_server, entry):
    await load(hass, entry)
    for entity_id, state, attributes in (
        (
            "sensor.docker_a_health",
            "red",
            {"options": ["green", "fading", "yellow", "red"]},
        ),
        ("sensor.host_a_cpu", "13", {"state_class": "measurement"}),
        ("sensor.host_a_cpu", "13", {"unit_of_measurement": "%"}),
        ("sensor.host_a_disk", "14", {"path": "/"}),
        ("sensor.host_a_storage", "31", {"storage_name": "local"}),
        ("sensor.host_a_temperature", "63", {"unit_of_measurement": "°C"}),
        ("sensor.host_a_boot", "2026-11-02T07:10:00+00:00", {}),
        ("sensor.host_a_backup_time", "2026-12-15T02:04:00+00:00", {}),
        ("sensor.docker_a_updates", "4", {}),
        ("sensor.docker_a_image_updates", "2", {}),
        ("sensor.docker_a_mounts", "1", {"total": 2, "missing": ("/mnt/series",)}),
        (
            "sensor.docker_a_reason",
            "wiki: alert ContainerDown is active (critical)",
            {"muted": ("/mnt/movies: check takes up to 2.5 s",)},
        ),
        ("binary_sensor.docker_a_online", "on", {"device_class": "connectivity"}),
        ("binary_sensor.docker_a_reboot_required", "on", {}),
        ("binary_sensor.docker_a_container_media", "on", {"image_update": True}),
        ("binary_sensor.docker_a_container_media", "on", {"device_class": "running"}),
        ("binary_sensor.docker_a_container_pdf", "off", {"expected_off": True}),
        (
            "binary_sensor.docker_a_service_wiki",
            "off",
            {"device_class": "connectivity"},
        ),
        ("binary_sensor.host_a_guest_docker_a", "on", {"guest_id": "101"}),
        ("binary_sensor.host_a_guest_test", "off", {"expected_off": True}),
        ("binary_sensor.host_a_guest_test", "off", {"device_class": "running"}),
        ("binary_sensor.host_a_backup_problem", "off", {"device_class": "problem"}),
        ("binary_sensor.host_a_disks_problem", "off", {}),
        ("sensor.homelab_status_alerts", "1", {}),
        ("binary_sensor.homelab_status_complete", "on", {}),
        ("sensor.homelab_status_connection", "ok", {}),
        ("sensor.homelab_status_last_push", STATE_UNKNOWN, {}),
    ):
        found = hass.states.get(entity_id)
        assert found, entity_id
        assert found.state == state, entity_id
        assert attributes.items() <= found.attributes.items(), entity_id
    issues = hass.states.get("sensor.docker_a_reason").attributes["issues"]
    assert issues[1] == {
        "id": "restarts:radio",
        "severity": "yellow",
        "text": "radio: 4 restarts",
        "acknowledged": True,
        "acknowledged_at": "2026-12-15T16:05:00+00:00",
        "planned_until": None,
        "clears_at": None,
    }
    alert = hass.states.get("sensor.homelab_status_alerts").attributes["alerts"][0]
    assert alert == {
        "name": "ContainerDown",
        "server": "docker_a",
        "severity": "critical",
        "text": "Container wiki on docker-a is not running",
        "since": "2026-12-15T17:20:00+00:00",
    }


async def test_clears_at_sensor(hass, example_server, entry):
    await load(hass, entry)
    fading = hass.states.get("sensor.wiki_b_health")
    assert fading.state == "fading"
    clears = hass.states.get("sensor.wiki_b_clears_at")
    assert clears.state == "2026-12-16T05:33:00+00:00"
    assert clears.attributes["device_class"] == "timestamp"
    issues = hass.states.get("sensor.wiki_b_reason").attributes["issues"]
    assert [issue["clears_at"] for issue in issues] == [
        "2026-12-16T03:33:00+00:00",
        "2026-12-16T05:33:00+00:00",
    ]
    assert hass.states.get("sensor.docker_a_clears_at").state == STATE_UNKNOWN


async def test_names_and_devices(hass, example_server, entry):
    await load(hass, entry)
    assert hass.states.get("sensor.host_a_cpu").name == "Host A CPU"
    guest = hass.states.get("binary_sensor.host_a_guest_docker_a")
    assert guest.name == "Host A Guest docker-a"
    found = devices(hass, entry)
    assert found.keys() == {
        "Homelab Status",
        "Docker A",
        "Host A",
        "Pi A",
        "NAS A",
        "Wiki B",
    }
    hub = found.pop("Homelab Status")
    assert hub.entry_type is dr.DeviceEntryType.SERVICE
    assert {device.via_device_id for device in found.values()} == {hub.id}


async def test_every_key_has_one_entity(hass, example_server, entry):
    coordinator = await load(hass, entry)
    expected = {key.uid for key in present(coordinator.data)}
    hub = {"alerts", "evaluated", "complete", "connection", "last_push"}
    assert registered(hass, entry).keys() == expected | {f"@hub:{k}" for k in hub}


def test_every_kind_has_one_platform():
    assert SENSOR | BINARY == FIELDS.keys() | GROUPS.keys()
    assert not SENSOR & BINARY


def test_every_field_is_shown_once():
    """A field only the model knows would never appear anywhere."""
    details = [field for fields in DETAILS.values() for field in fields.values()]
    shown = [*FIELDS.values(), *GROUPS.values(), *details]
    assert sorted(shown) == sorted(SERVER_FIELDS)


async def test_server_named_hub(hass, server, entry):
    server.servers = {"hub": {"health": "green"}, "homelab_status": {"cpu": 1}}
    await load(hass, entry)
    assert hass.states.get("sensor.hub_health").state == "green"
    assert {"hub:health", "homelab_status:cpu", "@hub:alerts"} <= registered(
        hass, entry
    ).keys()


async def test_null_is_unknown(hass, example_server, entry):
    await load(hass, entry)
    known = {"binary_sensor.pi_a_online": "off", "sensor.pi_a_reason": "not reachable"}
    states = {
        s.entity_id: s.state for s in hass.states.async_all() if ".pi_a_" in s.entity_id
    }
    assert len(states) == 12
    assert states == dict.fromkeys(states, STATE_UNKNOWN) | known


async def test_inverted_problems(hass, server, entry):
    server.servers = {
        "a": {"backup_ok": False, "disks_ok": False},
        "b": {"backup_ok": None, "disks_ok": None},
    }
    await load(hass, entry)
    for name in ("backup", "disks"):
        assert hass.states.get(f"binary_sensor.a_{name}_problem").state == "on"
        assert hass.states.get(f"binary_sensor.b_{name}_problem").state == STATE_UNKNOWN


async def test_null_alerts(hass, server, entry):
    server.top = {"alerts": None}
    await load(hass, entry)
    assert hass.states.get("sensor.homelab_status_alerts").state == STATE_UNKNOWN


async def test_reason_texts(hass, server, entry):
    server.servers = {
        "fine": {"health": "green", "reason": None},
        "open": {"health": None, "reason": None},
        "long": {"health": "red", "reason": "x" * 300},
    }
    await load(hass, entry)
    assert hass.states.get("sensor.fine_reason").state == ""
    assert hass.states.get("sensor.open_reason").state == STATE_UNKNOWN
    assert hass.states.get("sensor.long_reason").state == "x" * 254 + "…"


async def test_similar_names_stay_apart(hass, server, entry):
    box = {"running": True}
    server.servers = {"host_a": {"containers": {"a-b": box, "a_b": {"running": False}}}}
    await load(hass, entry)
    before = registered(hass, entry)
    ids = (before["host_a:container:a-b"], before["host_a:container:a_b"])
    assert len(set(ids)) == 2
    assert [hass.states.get(i).state for i in ids] == ["on", "off"]
    await hass.config_entries.async_reload(entry.entry_id)
    await settle(hass)
    assert registered(hass, entry) == before
    assert [hass.states.get(i).state for i in ids] == ["on", "off"]


async def test_similar_names_in_fixed_order(hass, server, entry):
    names = ["a_b", "a.b", "a b", "a-b"]
    server.servers = {"x": {"services": dict.fromkeys(names, True)}}
    await load(hass, entry)
    found = registered(hass, entry)
    assert [found[f"x:service:{name}"] for name in sorted(names)] == [
        f"binary_sensor.x_service_a_b{number}" for number in ("", "_2", "_3", "_4")
    ]


async def test_unavailable_when_stale(hass, example_server, entry, freezer):
    coordinator = await load(hass, entry)
    coordinator.handle_push()
    await settle(hass)
    example_server.time = coordinator.data.time
    await later(hass, freezer, seconds=200)
    states = {s.entity_id: s.state for s in hass.states.async_all()}
    assert states.pop("sensor.homelab_status_connection") == "stale"
    assert states.pop("sensor.homelab_status_last_push").startswith("20")
    assert set(states.values()) == {STATE_UNAVAILABLE}


async def test_new_container_appears(hass, server, entry, freezer):
    server.servers = {"host_a": {"containers": {}}}
    await load(hass, entry)
    server.servers = {
        "host_a": {"containers": {"new": {"running": True}}},
        "host_b": {"health": "green"},
    }
    await later(hass, freezer, seconds=61)
    assert hass.states.get("binary_sensor.host_a_container_new").state == "on"
    assert hass.states.get("sensor.host_b_health").state == "green"


async def test_missing_and_held(hass, server, entry, freezer):
    """Gone from the file is something else than a server that is silent."""
    server.servers = {"a": {"cpu": 1, "containers": {"x": {"running": True}}}}
    await load(hass, entry)
    server.servers = {"a": {"containers": {}}}
    await later(hass, freezer, seconds=61)
    assert hass.states.get("sensor.a_cpu").state == STATE_UNAVAILABLE
    assert hass.states.get("binary_sensor.a_container_x").state == STATE_UNAVAILABLE
    server.servers = {"a": {"containers": None}}
    await later(hass, freezer, seconds=61)
    assert hass.states.get("binary_sensor.a_container_x").state == STATE_UNKNOWN


async def test_removed_after_a_day(hass, server, entry, freezer, caplog):
    box = {"running": True}
    server.servers = {
        "a": {"containers": {"stays": box, "goes": box}},
        "b": {"health": "green"},
    }
    await load(hass, entry)
    server.servers = {"a": {"containers": {"stays": box}}}
    await later(hass, freezer, seconds=61)
    await later(hass, freezer, hours=23)
    assert "a:container:goes" in registered(hass, entry)
    assert "b" in devices(hass, entry)

    await later(hass, freezer, hours=2)
    left = {uid for uid in registered(hass, entry) if not uid.startswith("@hub")}
    assert left == {"a:container:stays"}
    assert hass.states.get("binary_sensor.a_container_goes") is None
    assert devices(hass, entry).keys() == {"Homelab Status", "a"}

    server.servers = {
        "a": {"containers": {"stays": box, "goes": box}},
        "b": {"health": "red"},
    }
    await later(hass, freezer, seconds=61)
    assert hass.states.get("binary_sensor.a_container_goes").state == "on"
    assert hass.states.get("sensor.b_health").state == "red"
    assert devices(hass, entry).keys() == {"Homelab Status", "a", "b"}
    assert "will stop working" not in caplog.text


async def test_leftovers_from_before_a_restart(hass, server, entry, freezer):
    """Entities that went missing while Home Assistant was down go as well."""
    server.servers = {"a": {"cpu": 1, "memory": 2}}
    await load(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    server.servers = {"a": {"cpu": 1}}
    await load(hass, entry)
    assert "a:memory" in registered(hass, entry)
    await later(hass, freezer, hours=25)
    assert "a:memory" not in registered(hass, entry)


def test_unrecorded():
    """Long lists would fill the database."""
    assert ReasonSensor._unrecorded_attributes == {"findings", "muted", "issues"}
    assert AlertsSensor._unrecorded_attributes == {"alerts"}
