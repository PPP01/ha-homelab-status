"""The file is checked completely before anything is shown."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from custom_components.homelab_status.model import (
    FormatError,
    StaleError,
    check_fresh,
    parse,
)

from . import helpers
from .helpers import NOW


def document(server: dict | None = None, **top) -> bytes:
    """A minimal valid file with one server, `host_a`."""
    return helpers.document({"host_a": {"name": "Host A", **(server or {})}}, **top)


def test_example(example):
    snapshot = parse(example)
    assert snapshot.time == NOW
    assert snapshot.complete is True
    assert [alert["name"] for alert in snapshot.alerts] == ["ContainerDown"]
    assert snapshot.alerts[0]["since"] == datetime(2026, 12, 15, 17, 20, tzinfo=UTC)
    assert list(snapshot.servers) == ["docker_a", "host_a", "pi_a", "wiki_b", "nas_a"]
    host = snapshot.servers["host_a"]
    assert host["cpu"] == 13
    assert host["boot"] == datetime(2026, 11, 2, 7, 10, tzinfo=UTC)
    assert "containers" not in snapshot.servers["nas_a"]
    assert snapshot.servers["pi_a"]["containers"] is None


def test_only_name_required():
    assert parse(document()).servers["host_a"] == {"name": "Host A"}


def test_alerts_can_be_unknown():
    assert parse(document(alerts=None)).alerts is None


def test_alert_without_server_or_severity():
    alert = {"name": "A", "text": "t", "since": "2026-12-15T17:00:00+01:00"}
    parsed = parse(document(alerts=[alert])).alerts[0]
    assert (parsed["server"], parsed["severity"]) == (None, None)


def test_unknown_fields_ignored():
    snapshot = parse(
        document({"foo": 1, "containers": {"web": {"running": True, "foo": 1}}}, foo=1)
    )
    assert "foo" not in snapshot.servers["host_a"]
    assert snapshot.servers["host_a"]["containers"]["web"] == {
        "running": True,
        "healthy": None,
        "image_update": None,
        "expected_off": None,
    }


@pytest.mark.parametrize(
    ("server", "path"),
    [
        ({"cpu": "13"}, "servers.host_a.cpu"),
        ({"cpu": True}, "servers.host_a.cpu"),
        ({"online": 1}, "servers.host_a.online"),
        ({"reason": 1}, "servers.host_a.reason"),
        ({"findings": "x"}, "servers.host_a.findings"),
        ({"findings": [1]}, "servers.host_a.findings"),
        ({"containers": []}, "servers.host_a.containers"),
        ({"containers": {"web": None}}, "servers.host_a.containers.web"),
        (
            {"containers": {"web": {"running": 1}}},
            "servers.host_a.containers.web.running",
        ),
        ({"guests": {"101": {"running": True}}}, "servers.host_a.guests.101.name"),
        ({"services": {"Web": "up"}}, "servers.host_a.services.Web"),
        ({"boot": "yesterday"}, "servers.host_a.boot"),
        ({"boot": "2026-12-15T17:33:00"}, "servers.host_a.boot"),  # no time zone
        ({"name": None}, "servers.host_a.name"),
    ],
)
def test_wrong_type_names_path(server, path):
    with pytest.raises(FormatError) as err:
        parse(document(server))
    assert str(err.value).startswith(f"{path}:")


@pytest.mark.parametrize("field", ["version", "time", "complete", "alerts", "servers"])
def test_top_level_required(field):
    data = json.loads(document())
    del data[field]
    with pytest.raises(FormatError, match=field):
        parse(json.dumps(data).encode())


@pytest.mark.parametrize("raw", [b"<html>", b"[]", b"", b"\xff\xfe\x00", b"null"])
def test_not_the_file(raw):
    with pytest.raises(FormatError):
        parse(raw)


def test_number_must_be_finite():
    with pytest.raises(FormatError):
        parse(document().replace(b'"Host A"', b'"Host A", "cpu": NaN'))


@pytest.mark.parametrize("version", [1, 3, None])
def test_other_version(version):
    with pytest.raises(FormatError, match="version: expected 2"):
        parse(document(version=version))


@pytest.mark.parametrize("key", ["Host-A", "a__b", "_a", "a_", "", "ä"])
def test_bad_server_key(key):
    with pytest.raises(FormatError, match="servers"):
        parse(helpers.document({key: {}}))


@pytest.mark.parametrize("value", ["green", "fading", "yellow", "red", None])
def test_health_values(value):
    assert parse(document({"health": value})).servers["host_a"]["health"] == value


@pytest.mark.parametrize("word", ["blue", "pale"])
def test_health_unknown_word(word):
    with pytest.raises(FormatError, match=r"servers\.host_a\.health"):
        parse(document({"health": word}))


def test_clears_at():
    server = {"health": "fading", "clears_at": "2026-12-16T05:33:00Z"}
    issue = ISSUE | {"clears_at": "2026-12-16T03:33:00Z"}
    parsed = parse(document(server | {"issues": [issue]}))
    host = parsed.servers["host_a"]
    assert host["clears_at"] == datetime(2026, 12, 16, 5, 33, tzinfo=UTC)
    assert host["issues"][0]["clears_at"] == datetime(2026, 12, 16, 3, 33, tzinfo=UTC)
    null = parse(document({"clears_at": None, "issues": [ISSUE]}))
    assert null.servers["host_a"]["clears_at"] is None
    assert null.servers["host_a"]["issues"][0]["clears_at"] is None


@pytest.mark.parametrize("where", ["server", "issue"])
def test_clears_at_must_be_a_time(where):
    if where == "server":
        server = {"clears_at": "tomorrow"}
        path = r"servers\.host_a\.clears_at"
    else:
        server = {"issues": [ISSUE | {"clears_at": "tomorrow"}]}
        path = r"servers\.host_a\.issues\.0\.clears_at"
    with pytest.raises(FormatError, match=path):
        parse(document(server))


@pytest.mark.parametrize("seconds", [0, 180, -60])
def test_fresh(seconds):
    check_fresh(parse(document()), NOW + timedelta(seconds=seconds))


@pytest.mark.parametrize("seconds", [181, -61])
def test_not_fresh(seconds):
    with pytest.raises(StaleError):
        check_fresh(parse(document()), NOW + timedelta(seconds=seconds))


@pytest.mark.parametrize("number", [b"1e999", b"-1e999", b"1" + b"0" * 400])
def test_number_too_large_for_a_float(number):
    """Valid JSON, but Home Assistant cannot show it and would keep the old value."""
    raw = document({"cpu": 1}).replace(b'"cpu": 1', b'"cpu": ' + number)
    assert number in raw
    with pytest.raises(FormatError, match=r"servers\.host_a\.cpu"):
        parse(raw)


def test_nested_too_deep():
    with pytest.raises(FormatError):
        parse(b"[" * 200_000)


ISSUE = {"id": "a:b", "severity": "red", "text": "x", "acknowledged": False}


def test_issues():
    (issue,) = helpers.snapshot({"a": {"issues": [ISSUE]}}).servers["a"]["issues"]
    assert issue == ISSUE | {
        "acknowledged_at": None,
        "planned_until": None,
        "clears_at": None,
    }
    assert helpers.snapshot({"a": {"issues": None}}).servers["a"]["issues"] is None


@pytest.mark.parametrize(
    "change",
    [
        {"id": None},
        {"severity": "green"},
        {"acknowledged": None},
        {"acknowledged_at": "yesterday"},
    ],
)
def test_invalid_issue(change):
    (field,) = change
    with pytest.raises(FormatError, match=rf"servers\.a\.issues\.0\.{field}"):
        helpers.snapshot({"a": {"issues": [ISSUE | change]}})


def test_accepts_acknowledgements():
    """A file from before this field existed means no."""
    assert helpers.snapshot().accepts_acknowledgements is False
    assert (
        helpers.snapshot(accepts_acknowledgements=True).accepts_acknowledgements is True
    )
    with pytest.raises(FormatError, match="accepts_acknowledgements"):
        helpers.snapshot(accepts_acknowledgements=None)
