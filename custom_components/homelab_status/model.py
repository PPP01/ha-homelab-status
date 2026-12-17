"""Turn the JSON file into checked data. Free of Home Assistant.

A field that is missing does not exist for that server; a field that is `None`
exists but is currently unknown. Everything that follows relies on that
difference, so nothing in here fills in a default for a missing field.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

VERSION = 2
MAX_AGE = timedelta(seconds=180)
MAX_AHEAD = timedelta(seconds=60)
HEALTH = ("green", "fading", "yellow", "red")
SEVERITIES = ("yellow", "red")

# Server keys end up in entity IDs, which allow nothing else.
_SERVER_KEY = re.compile(r"[a-z0-9]+(_[a-z0-9]+)*")


class FormatError(ValueError):
    """The file does not follow the format; the text names the place."""


class StaleError(ValueError):
    """The file is valid, but too old or from the future."""


@dataclass(frozen=True)
class Snapshot:
    """One evaluation of all servers."""

    time: datetime
    complete: bool
    alerts: tuple[Mapping[str, Any], ...] | None
    servers: Mapping[str, Mapping[str, Any]]
    accepts_acknowledgements: bool = False


type _Check = Callable[[Any, str], Any]


def _text(value: Any, path: str) -> str:
    if not isinstance(value, str):
        raise FormatError(f"{path}: expected text")
    return value


def _flag(value: Any, path: str) -> bool:
    if not isinstance(value, bool):
        raise FormatError(f"{path}: expected true or false")
    return value


def _number(value: Any, path: str) -> int | float:
    # bool is an int in Python
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise FormatError(f"{path}: expected a number")
    # 1e999 is valid JSON and becomes infinity.
    if not abs(value) <= sys.float_info.max:
        raise FormatError(f"{path}: the number is too large")
    return value


def _time(value: Any, path: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(_text(value, path))
    except ValueError as err:
        raise FormatError(f"{path}: expected an ISO 8601 time") from err
    if parsed.tzinfo is None:
        raise FormatError(f"{path}: the time needs a time zone")
    return parsed


def _texts(value: Any, path: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise FormatError(f"{path}: expected a list of texts")
    return tuple(value)


def _one_of(allowed: tuple[str, ...]) -> _Check:
    def check(value: Any, path: str) -> str:
        if value not in allowed:
            raise FormatError(f"{path}: expected one of {', '.join(allowed)}")
        return value

    return check


def _object(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise FormatError(f"{path}: expected an object")
    return value


def _optional(check: _Check) -> _Check:
    return lambda value, path: None if value is None else check(value, path)


def _list(check: _Check) -> _Check:
    def check_all(value: Any, path: str) -> tuple[Any, ...]:
        if not isinstance(value, list):
            raise FormatError(f"{path}: expected a list")
        return tuple(check(item, f"{path}.{i}") for i, item in enumerate(value))

    return check_all


def _items(check: _Check) -> _Check:
    """An object whose values all follow the same rule."""
    return lambda value, path: {
        key: check(item, f"{path}.{key}") for key, item in _object(value, path).items()
    }


def _record(**fields: _Check) -> _Check:
    """An object with known fields; a missing one counts as null."""

    def check(value: Any, path: str) -> dict[str, Any]:
        data = _object(value, path)
        return {
            name: rule(data.get(name), f"{path}.{name}")
            for name, rule in fields.items()
        }

    return check


_CONTAINER = _record(
    running=_optional(_flag),
    healthy=_optional(_flag),
    image_update=_optional(_flag),
    expected_off=_optional(_flag),
)
_GUEST = _record(name=_text, running=_optional(_flag), expected_off=_optional(_flag))
_ALERT = _record(
    name=_text,
    server=_optional(_text),
    severity=_optional(_text),
    text=_text,
    since=_time,
)
_ISSUE = _record(
    id=_text,
    severity=_one_of(SEVERITIES),
    text=_text,
    acknowledged=_flag,
    acknowledged_at=_optional(_time),
    planned_until=_optional(_time),
    clears_at=_optional(_time),
)

# Every field a server can have, besides `name`. All may be missing or null.
SERVER_FIELDS: dict[str, _Check] = {
    "health": _one_of(HEALTH),
    "clears_at": _time,
    "reason": _text,
    "findings": _texts,
    "muted": _texts,
    "issues": _list(_ISSUE),
    "online": _flag,
    "cpu": _number,
    "memory": _number,
    "disk": _number,
    "disk_path": _text,
    "temperature": _number,
    "boot": _time,
    "updates": _number,
    "image_updates": _number,
    "reboot_required": _flag,
    "undervoltage": _flag,
    "containers": _items(_CONTAINER),
    "guests": _items(_GUEST),
    "services": _items(_optional(_flag)),
    "mounts_ok": _number,
    "mounts_total": _number,
    "mounts_missing": _texts,
    "backup_ok": _flag,
    "backup_time": _time,
    "storage": _number,
    "storage_name": _text,
    "disks_ok": _flag,
}


def _server(value: Any, path: str) -> dict[str, Any]:
    data = _object(value, path)
    return {"name": _text(data.get("name"), f"{path}.name")} | {
        name: _optional(check)(data[name], f"{path}.{name}")
        for name, check in SERVER_FIELDS.items()
        if name in data
    }


def _servers(value: Any) -> dict[str, dict[str, Any]]:
    servers = _object(value, "servers")
    for key in servers:
        if not _SERVER_KEY.fullmatch(key):
            raise FormatError(
                f"servers: key {key!r} may only contain a-z, 0-9 and single underscores"
            )
    return _items(_server)(servers, "servers")


def _alerts(value: Any) -> tuple[dict[str, Any], ...] | None:
    return _optional(_list(_ALERT))(value, "alerts")


def _no_constant(name: str) -> None:
    raise ValueError(f"{name} is not a JSON number")


def parse(raw: bytes) -> Snapshot:
    """Check the whole file. Raises FormatError, never returns half of it."""
    try:
        data = json.loads(raw, parse_constant=_no_constant)
    except (ValueError, RecursionError) as err:
        raise FormatError(f"not valid JSON: {err}") from err
    if not isinstance(data, dict):
        raise FormatError("expected a JSON object")
    # Before anything else: another version may look entirely different.
    if data.get("version") != VERSION:
        raise FormatError(f"version: expected {VERSION}, found {data.get('version')!r}")
    for name in ("time", "complete", "alerts", "servers"):
        if name not in data:
            raise FormatError(f"{name}: missing")
    return Snapshot(
        time=_time(data["time"], "time"),
        complete=_flag(data["complete"], "complete"),
        alerts=_alerts(data["alerts"]),
        servers=_servers(data["servers"]),
        accepts_acknowledgements=_flag(
            data.get("accepts_acknowledgements", False), "accepts_acknowledgements"
        ),
    )


def check_fresh(snapshot: Snapshot, now: datetime) -> None:
    """Refuse a file nobody updates any more.

    This compares two clocks, so a time clearly in the future is just as wrong.
    """
    age = now - snapshot.time
    if age > MAX_AGE:
        raise StaleError(f"the file is {int(age.total_seconds())} s old")
    if age < -MAX_AHEAD:
        raise StaleError(
            f"the file is {int(-age.total_seconds())} s ahead of this clock"
        )
