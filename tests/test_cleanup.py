"""What disappears from the file disappears from Home Assistant a day later."""

from datetime import timedelta

from custom_components.homelab_status.catalog import Key
from custom_components.homelab_status.cleanup import MissingTracker

from .helpers import NOW, snapshot

WEB = Key("a", "container", "web")
THERE = snapshot({"a": {"containers": {"web": {}}}})
GONE = snapshot({"a": {"containers": {}}})
SECOND = timedelta(seconds=1)


def hours(number: float):
    return NOW + timedelta(hours=number)


def test_removed_after_24h():
    tracker = MissingTracker()
    assert tracker.update({WEB}, THERE, hours(-1)) == set()
    assert tracker.update({WEB}, GONE, hours(0)) == set()
    assert tracker.update({WEB}, GONE, hours(24)) == set()
    assert tracker.update({WEB}, GONE, hours(24) + SECOND) == {WEB}


def test_back_again_resets():
    tracker = MissingTracker()
    tracker.update({WEB}, GONE, hours(0))
    tracker.update({WEB}, THERE, hours(20))
    tracker.update({WEB}, GONE, hours(21))
    assert tracker.update({WEB}, GONE, hours(40)) == set()


def test_incomplete_never_removes():
    tracker = MissingTracker()
    incomplete = snapshot({"a": {"containers": {}}}, complete=False)
    tracker.update({WEB}, GONE, hours(0))
    assert tracker.update({WEB}, incomplete, hours(48)) == set()
    assert tracker.update({WEB}, GONE, hours(49)) == {WEB}


def test_null_containers_hold_children():
    tracker = MissingTracker()
    unknown = snapshot({"a": {"containers": None}})
    tracker.update({WEB}, GONE, hours(0))
    for hour in range(1, 73):
        assert tracker.update({WEB}, unknown, hours(hour)) == set()
    # the time before the outage no longer counts
    assert tracker.update({WEB}, GONE, hours(73)) == set()


def test_server_gone():
    tracker = MissingTracker()
    known = {WEB, Key("a", "cpu"), Key("b", "cpu")}
    rest = snapshot({"b": {"cpu": 1}})
    tracker.update(known, rest, hours(0))
    assert tracker.update(known, rest, hours(25)) == {WEB, Key("a", "cpu")}


def test_forgets_what_is_no_longer_known():
    tracker = MissingTracker()
    tracker.update({WEB}, GONE, hours(0))
    tracker.update(set(), GONE, hours(25))
    assert tracker.update({WEB}, GONE, hours(26)) == set()
