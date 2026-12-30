"""Diagnostics: the settings without the account, the ESI ID or the meter number, and the history's shape (how many
days, which are missing or estimated), without the usage itself.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .const import CONF_ESIID, CONF_METER, CONF_NAME, CONF_TEMPERATURE_ENTITY, CONF_WEATHER_ZONE
from .coordinator import SmtConfigEntry

TO_REDACT = {CONF_USERNAME, CONF_PASSWORD, CONF_ESIID, CONF_METER, CONF_NAME, CONF_WEATHER_ZONE, CONF_TEMPERATURE_ENTITY}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: SmtConfigEntry) -> dict[str, Any]:
    """The diagnostics of one meter."""
    coordinator = entry.runtime_data.coordinator
    history = coordinator.history
    data = coordinator.data
    days = history.days
    summary = data.summary if data else {}
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": async_redact_data(dict(entry.options), TO_REDACT),
        "last_update_success": coordinator.last_update_success,
        "history": {
            "hours": len(history.hours),
            "days_read": len(days),
            "days_empty": sorted(k for k, v in days.items() if v.get("empty")),
            "days_estimated": sorted(k for k, v in days.items() if v.get("estimated")),
            "first_day": summary.get("first_day"),
            "latest_day": summary.get("latest_day"),
            "data_through": summary.get("data_through"),
            "has_surplus": history.has_surplus,
            "settled_cycles": len(history.adjustments),
            "temperature_hours": len(history.temps),
        },
        "fetched_days": data.fetched_days if data else None,
        "pending_days": data.pending_days if data else None,
        "meter_read_status": data.meter_read.status if data and data.meter_read else None,
    }
