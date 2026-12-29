"""Manual invoice checks independent of integration setup and credentials storage."""

from __future__ import annotations

import logging
from datetime import datetime

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import TauronClient
from .const import DOMAIN
from .current import Payment
from .models import AuthenticationError, ConnectionError, DocumentsPageChanged, PortalChanged, Snapshot
from .transport import AiohttpTransport

_LOGGER = logging.getLogger(__name__)


class TauronCoordinator(DataUpdateCoordinator[Snapshot]):
    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: TauronClient,
        transport: AiohttpTransport,
    ) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry, update_interval=None)
        self.client = client
        self.payment: Payment | None = None
        self.history = None
        self.transport = transport
        self.last_success: datetime | None = None
        self.check_status = "not_checked"
        self.last_error: str | None = None
        self.document_error: str | None = None

    async def _async_update_data(self) -> Snapshot:
        self.payment = None
        self.check_status = "checking"
        self.last_error = None
        self.document_error = None
        self.async_update_listeners()
        try:
            if self.history and self.history.target:
                try:
                    self.payment = await self.client.fetch_payment(self.history.target)
                except (PortalChanged, ConnectionError):
                    _LOGGER.warning("Current payment unavailable; checking archive separately")
            snapshot = await self.client.fetch(dt_util.now().date())
        except AuthenticationError:
            self.check_status = "failed"
            self.last_error = "invalid_auth"
            raise ConfigEntryAuthFailed("TAURON authentication requires attention") from None
        except ConnectionError:
            self.check_status = "failed"
            self.last_error = "cannot_connect"
            raise UpdateFailed("Cannot reach TAURON") from None
        except PortalChanged as err:
            self.check_status = "failed"
            self.last_error = err.ui_error
            if isinstance(err, DocumentsPageChanged):
                self.document_error = err.reason
            raise UpdateFailed("TAURON response not recognized; no complete scan") from None
        self.last_success = dt_util.utcnow()
        self.check_status = "success"
        return snapshot
