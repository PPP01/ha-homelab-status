"""Set up and change the connection in the user interface."""

from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN


class HomelabConfigFlow(ConfigFlow, domain=DOMAIN):
    """One entry per file."""
