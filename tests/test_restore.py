"""Lifetime totals survive a Home Assistant restart."""

from __future__ import annotations

from unittest.mock import AsyncMock

from homeassistant.components.application_credentials import (
    ClientCredential,
    async_import_client_credential,
)
from homeassistant.core import HomeAssistant, State
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)

from custom_components.miele_plus.const import DOMAIN

WATER = "sensor.waschmaschine_water_total"


@pytest.mark.parametrize(
    ("stored_state", "extra", "expected"),
    [
        # Current format: total stored in the extra data
        ("52.0", {"total": 52.0, "last_program_value": 10}, "52.0"),
        # Older versions stored only the baseline -> use the last state
        ("40.0", {"last_program_value": 10}, "40.0"),
    ],
)
async def test_total_restored(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    stored_state: str,
    extra: dict,
    expected: str,
) -> None:
    mock_restore_cache_with_extra_data(hass, [(State(WATER, stored_state), extra)])
    assert await async_setup_component(hass, "application_credentials", {})
    await async_import_client_credential(
        hass, DOMAIN, ClientCredential("client-id", "client-secret"), DOMAIN
    )
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(WATER).state == expected
