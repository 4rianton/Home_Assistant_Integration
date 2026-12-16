"""Keep the AP clock aligned with Home Assistant."""

import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.components import persistent_notification
from homeassistant.core import ServiceCall, callback
from homeassistant.util import dt as dt_util
from oepl import APStatus, OEPLError

from .const import DOMAIN

if TYPE_CHECKING:
    from .coordinator import APCoordinator

_LOGGER = logging.getLogger(__name__)
CHECK_INTERVAL = timedelta(minutes=5)


class ClockSync:
    """Track timing independently for each access point."""

    def __init__(self, ap: APCoordinator) -> None:
        self.ap = ap
        self.last_activity = dt_util.utcnow()
        self.last_sync: datetime | None = None
        self.busy = False

    @callback
    def status(self, status: APStatus) -> None:
        """Check only fresh clock samples, not partial status messages."""
        if "currtime" not in status.raw:
            return
        now = self.last_activity = dt_util.utcnow()
        if abs(int(now.timestamp()) - status.current_time) < 2:
            return
        if self.last_sync and now - self.last_sync < CHECK_INTERVAL:
            return
        if self.ap.online and not self.busy:
            self.ap.config_entry.async_create_task(
                self.ap.hass, self.sync(), "oepl_clock_sync"
            )

    async def check_stale(self, now: datetime) -> None:
        """Resync after twenty minutes without clock data."""
        if now - self.last_activity >= timedelta(minutes=20):
            await self.sync()

    async def sync(self) -> bool:
        """Set the AP clock using the native OEPL client."""
        if self.busy or not self.ap.online:
            return False
        self.busy = True
        try:
            await self.ap.client.set_time()
        except OEPLError:
            _LOGGER.exception("Clock sync failed for %s", self.ap.host)
            return False
        finally:
            self.busy = False
        self.last_activity = self.last_sync = dt_util.utcnow()
        return True


async def async_sync_ap_time(call: ServiceCall) -> None:
    """Preserve the existing targetless manual sync action."""
    from .coordinator import APCoordinator

    aps = [
        entry.runtime_data
        for entry in call.hass.config_entries.async_loaded_entries(DOMAIN)
        if isinstance(entry.runtime_data, APCoordinator)
    ]
    ok = len(aps) == 1 and await aps[0].clock.sync()
    persistent_notification.async_create(
        call.hass,
        "AP time synchronized from Home Assistant."
        if ok
        else "Sync failed. Check that exactly one AP is loaded and online.",
        title="OEPL AP Time Sync",
        notification_id="oepl_ap_time_sync",
    )
