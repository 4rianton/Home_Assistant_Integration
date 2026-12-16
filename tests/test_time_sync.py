"""Access Point clock correction and manual action."""

from datetime import timedelta
from unittest.mock import AsyncMock

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from oepl import APStatus
from pytest_homeassistant.common import MockConfigEntry

from custom_components.open_epaper_link.const import DOMAIN


async def test_clock_sync(
    hass: HomeAssistant, ap_config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Check drift, partial updates, cooldown, stale fallback and manual override."""
    ap_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(ap_config_entry.entry_id)
    await hass.async_block_till_done()
    ap = ap_config_entry.runtime_data
    now = int(dt_util.utcnow().timestamp())
    ap._handle_ap_status(APStatus.from_dict({"heap": 123}))
    ap._handle_ap_status(APStatus.from_dict({"currtime": now}))
    await hass.async_block_till_done()
    mock_client.set_time.assert_not_awaited()

    ap._handle_ap_status(APStatus.from_dict({"currtime": now - 2}))
    await hass.async_block_till_done()
    mock_client.set_time.assert_awaited_once()
    ap._handle_ap_status(APStatus.from_dict({"currtime": 0}))
    await hass.async_block_till_done()
    mock_client.set_time.assert_awaited_once()

    await ap.clock.check_stale(ap.clock.last_activity + timedelta(minutes=19))
    mock_client.set_time.assert_awaited_once()
    await ap.clock.check_stale(ap.clock.last_activity + timedelta(minutes=20))
    assert mock_client.set_time.await_count == 2

    await hass.services.async_call(DOMAIN, "sync_ap_time", {}, blocking=True)
    assert mock_client.set_time.await_count == 3
