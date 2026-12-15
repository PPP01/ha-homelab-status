"""Which entities a file leads to."""

from custom_components.homelab_status.catalog import Key, held, present
from custom_components.homelab_status.model import parse

from .helpers import snapshot


def test_present_example(example):
    keys = present(parse(example))
    assert {key for key in keys if key.server == "nas_a"} == {
        Key("nas_a", "health"),
        Key("nas_a", "reason"),
        Key("nas_a", "online"),
    }
    assert {key for key in keys if key.item is not None} == {
        Key("docker_a", "container", "media"),
        Key("docker_a", "container", "radio"),
        Key("docker_a", "container", "wiki"),
        Key("docker_a", "container", "pdf"),
        Key("docker_a", "service", "Media"),
        Key("docker_a", "service", "Wiki"),
        Key("host_a", "guest", "101"),
        Key("host_a", "guest", "107"),
    }
    assert {key.kind for key in keys if key.server == "host_a" and not key.item} == {
        "health",
        "reason",
        "online",
        "cpu",
        "memory",
        "disk",
        "boot",
        "updates",
        "reboot_required",
        "backup",
        "backup_time",
        "storage",
        "disks",
        "temperature",
    }


def test_null_exists_but_missing_does_not():
    keys = present(snapshot({"a": {"cpu": None}}))
    assert keys == {Key("a", "cpu")}


def test_details_are_no_entities():
    server = {"disk_path": "/", "findings": [], "muted": [], "storage_name": "x"}
    server |= {"mounts_total": 2, "mounts_missing": []}
    assert present(snapshot({"a": server})) == set()


def test_uid_roundtrip():
    for key in (Key("a", "cpu"), Key("a", "service", "Web: A"), Key("a", "guest", "1")):
        assert Key.from_uid(key.uid) == key
    assert Key("a", "container", "a-b").uid != Key("a", "container", "a_b").uid


def test_held_only_while_the_group_is_null():
    web = Key("a", "container", "web")
    assert held(web, snapshot({"a": {"containers": None}}))
    assert not held(web, snapshot({"a": {"containers": {}}}))
    assert not held(web, snapshot({"a": {}}))
    assert not held(web, snapshot({}))
    assert not held(Key("a", "cpu"), snapshot({"a": {"containers": None}}))
