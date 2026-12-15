"""Shared fixtures."""

# Imported first on purpose: the Home Assistant test package has a folder named
# custom_components too, and whichever is imported first wins. Without this line
# Home Assistant reports "Integration not found".
import custom_components.homelab_status  # noqa: F401, I001

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Let Home Assistant load this integration in every test."""


@pytest.fixture
def example() -> bytes:
    """The example file from docs/format.md."""
    return (FIXTURES / "example.json").read_bytes()
