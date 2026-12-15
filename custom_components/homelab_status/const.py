"""Constants."""

import logging
from datetime import timedelta

DOMAIN = "homelab_status"
LOGGER = logging.getLogger(__package__)

CONF_FINGERPRINT = "fingerprint"

UPDATE_INTERVAL = timedelta(minutes=1)
# Home Assistant would wait 10 seconds before it repeats a requested refresh. A
# push is meant to be visible right away.
PUSH_COOLDOWN = 2
