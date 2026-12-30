"""The Smart Meter Texas integration: a Texas home's 15-minute electricity use, from Smart Meter Texas, as hourly
statistics for the Energy dashboard, with its cost, the week and the billing cycle, and a dashboard card.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .api import SmtAuthError, SmtClient, SmtError
from .const import CONF_ESIID, DOMAIN, STORAGE_VERSION
from .coordinator import SmtConfigEntry, SmtCoordinator, SmtRuntime, storage_key
from .frontend import async_register_frontend
from .statistics import async_clear_statistics
from .websocket import async_register_websocket

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
REPRICE = f"{DOMAIN}_reprice"  # hass.data: the entries whose next setup applies the rate to the whole history


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Registers the card and its websocket commands."""
    async_register_websocket(hass)
    await async_register_frontend(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SmtConfigEntry) -> bool:
    """Signs in to Smart Meter Texas and reads the meter's days."""
    client = SmtClient(async_get_clientsession(hass), entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
    try:
        await client.async_login()
    except SmtAuthError as err:
        raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="auth_failed") from err
    except SmtError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="cannot_connect", translation_placeholders={"error": str(err)}
        ) from err
    coordinator = SmtCoordinator(hass, entry, client)
    pending: set[str] = hass.data.get(REPRICE, set())
    reprice = entry.entry_id in pending
    pending.discard(entry.entry_id)
    await coordinator.async_load(reprice=reprice)
    entry.runtime_data = SmtRuntime(client=client, coordinator=coordinator)
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SmtConfigEntry) -> bool:
    """Stops reading."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: SmtConfigEntry) -> None:
    """Deletes the usage history and the statistics with the entry."""
    await Store(hass, STORAGE_VERSION, storage_key(entry.entry_id)).async_remove()
    ir.async_delete_issue(hass, DOMAIN, f"stale_data_{entry.entry_id}")
    if "recorder" in hass.config.components:
        async_clear_statistics(hass, entry.data[CONF_ESIID])
