"""When an entity that is no longer in the file can go. Free of Home Assistant."""

from __future__ import annotations

from datetime import datetime, timedelta

from .catalog import Key, held, present
from .model import Snapshot

KEEP = timedelta(hours=24)


class MissingTracker:
    """Remembers since when an entity has been missing.

    Only in memory: a restart of Home Assistant starts the day anew, which at
    worst keeps an entity longer.
    """

    def __init__(self) -> None:
        self._since: dict[Key, datetime] = {}

    def update(self, known: set[Key], snapshot: Snapshot, now: datetime) -> set[Key]:
        """Return what has been missing for more than a day."""
        if not snapshot.complete:
            # A failed query looks just like something that was removed.
            return set()
        there = present(snapshot)
        missing = {key for key in known - there if not held(key, snapshot)}
        self._since = {key: self._since.get(key, now) for key in missing}
        return {key for key, since in self._since.items() if now - since > KEEP}
