"""What the documentation promises has to work."""

import json
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from custom_components.homelab_status.model import (
    SERVER_FIELDS,
    check_fresh,
    parse,
)

ROOT = Path(__file__).parent.parent


def produce(path: str = "/usr/bin:/bin", **environment) -> dict:
    """Run the example script the way cron would: with next to no environment."""
    done = subprocess.run(
        ["sh", ROOT / "examples" / "producer.sh"],
        env={"PATH": path, **environment},
        capture_output=True,
        check=True,
    )
    assert done.stderr == b""
    check_fresh(parse(done.stdout), datetime.now(UTC))
    return json.loads(done.stdout)["servers"]


@pytest.fixture
def impatient(tmp_path) -> str:
    """A PATH on which sleep does not wait; only the CPU value needs the second."""
    sleep = tmp_path / "sleep"
    sleep.write_text("#!/bin/sh\n")
    sleep.chmod(0o755)
    return f"{tmp_path}:/usr/bin:/bin"


needs_jq = pytest.mark.skipif(not shutil.which("jq"), reason="jq is not installed")


@needs_jq
def test_producer():
    servers = produce(NAME="Host A.b-1", DISK_LIMIT="101")
    assert servers.keys() == {"host_a_b_1"}
    server = servers["host_a_b_1"]
    assert server["name"] == "Host A.b-1"
    assert (server["health"], server["reason"]) == ("green", None)
    assert server["online"] is True
    for field in ("cpu", "memory", "disk"):
        assert 0 <= server[field] <= 100, field
    assert datetime.fromisoformat(server["boot"]) < datetime.now(UTC)


@needs_jq
def test_producer_full_disk(impatient):
    (server,) = produce(impatient, DISK_LIMIT="0").values()
    assert server["health"] == "red"
    assert "Disk" in server["reason"]


@needs_jq
def test_producer_unknown_value(impatient):
    """What cannot be read is unknown, and then the health is not green."""
    (server,) = produce(impatient, DISK="/does/not/exist").values()
    assert server["disk"] is None
    assert server["health"] is None


def test_format_names_every_field():
    text = (ROOT / "docs" / "format.md").read_text("utf-8")
    fields = {*SERVER_FIELDS, "version", "time", "complete", "alerts", "servers"}
    fields |= {"text", "since", "server", "severity"}
    fields |= {"accepts_acknowledgements", "id", "acknowledged"}
    fields |= {"acknowledged_at", "planned_until", "action"}
    fields |= {"running", "healthy", "image_update", "expected_off", "name"}
    assert not {field for field in fields if f"`{field}`" not in text}


def test_format_example_is_valid():
    text = (ROOT / "docs" / "format.md").read_text("utf-8")
    (block,) = re.findall(r"```json\n(.*?)```", text, re.S)
    assert parse(block.encode()).servers
