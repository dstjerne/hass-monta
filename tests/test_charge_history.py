"""Tests for the get_charge_history action."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import AsyncMock

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from monta import MontaApiClientError

from custom_components.monta.const import DOMAIN

from .conftest import make_charge, make_charge_point, setup_entry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceResponse
    from monta.models import ChargePoint
    from pytest_homeassistant.common import MockConfigEntry

    from .conftest import FakeMontaClient

CHARGE_POINT_ID = 7


@pytest.fixture
def initial_charge_points() -> dict[int, ChargePoint]:
    """Start with one idle charger."""
    return {CHARGE_POINT_ID: make_charge_point(CHARGE_POINT_ID)}


@pytest.fixture
async def client(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    clients: list[FakeMontaClient],
    mock_client: None,  # noqa: ARG001
) -> FakeMontaClient:
    """Set up the entry and return the client it talks through."""
    await setup_entry(hass, config_entry)
    return clients[0]


async def get_history(hass: HomeAssistant, **data: object) -> ServiceResponse:
    """Call the action and return its response."""
    return await hass.services.async_call(
        DOMAIN,
        "get_charge_history",
        {"charge_point_id": CHARGE_POINT_ID, **data},
        blocking=True,
        return_response=True,
    )


async def test_returns_the_charges_and_passes_the_filters(
    hass: HomeAssistant, client: FakeMontaClient,
) -> None:
    """Dates are read in Home Assistant's time zone, and paging is passed on."""
    await hass.config.async_set_time_zone("Europe/Copenhagen")
    client.async_get_charges = AsyncMock(
        return_value=[make_charge(2, CHARGE_POINT_ID, "completed", cost=12.5)],
    )

    response = await get_history(
        hass, from_date="2026-12-01 00:00:00", limit=50, page=1,
    )

    assert response is not None
    charges = cast("list[dict[str, Any]]", response["charges"])
    assert [(c["id"], c["cost"]) for c in charges] == [(2, 12.5)]
    client.async_get_charges.assert_awaited_once_with(
        CHARGE_POINT_ID,
        from_date=datetime(
            2026, 12, 1, tzinfo=dt_util.get_time_zone("Europe/Copenhagen"),
        ),
        to_date=None,
        page=1,
        per_page=50,
    )


async def test_api_failure_reaches_the_caller(
    hass: HomeAssistant, client: FakeMontaClient,
) -> None:
    """A failed request is a readable action error."""
    client.async_get_charges = AsyncMock(side_effect=MontaApiClientError("boom"))

    with pytest.raises(HomeAssistantError, match="boom"):
        await get_history(hass)
