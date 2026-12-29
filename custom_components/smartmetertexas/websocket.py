"""The card's websocket commands: smartmetertexas/entries, the meters set up; smartmetertexas/subscribe, one meter's
summary, days and hours, sent again after each reading.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN
from .coordinator import SmtConfigEntry


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    """Registers the commands."""
    websocket_api.async_register_command(hass, ws_entries)
    websocket_api.async_register_command(hass, ws_subscribe)


def _entries(hass: HomeAssistant) -> list[SmtConfigEntry]:
    return [e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED]


def _entry(hass: HomeAssistant, wanted: str | None) -> SmtConfigEntry | None:
    """The meter a card names, by config entry ID or title; the first one when it names none."""
    entries = _entries(hass)
    if not wanted:
        return entries[0] if entries else None
    return next((e for e in entries if wanted in (e.entry_id, e.title)), None)


def snapshot(entry: SmtConfigEntry) -> dict[str, Any]:
    """What the card shows of one meter."""
    coordinator = entry.runtime_data.coordinator
    data = coordinator.data
    read = data.meter_read if data else None
    return {
        "entry_id": entry.entry_id,
        "title": entry.title,
        "currency": coordinator.hass.config.currency,
        "available": coordinator.last_update_success,
        "updated": data.updated.isoformat() if data and data.updated else None,
        "pending_days": data.pending_days if data else 0,
        "meter_reading": read.reading if read else None,
        "meter_read_at": read.time.isoformat() if read and read.time else None,
        "reading_meter": coordinator.reading_meter,
        **(data.summary if data else {"latest_day": None, "days": [], "hours": {}}),
    }


@websocket_api.websocket_command({vol.Required("type"): "smartmetertexas/entries"})
@callback
def ws_entries(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Every loaded meter: ID and title."""
    connection.send_result(msg["id"], {"entries": [{"entry_id": e.entry_id, "title": e.title} for e in _entries(hass)]})


@websocket_api.websocket_command({vol.Required("type"): "smartmetertexas/subscribe", vol.Optional("entry"): str})
@callback
def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The meter's summary, days and hours now, then after each reading, until the card unsubscribes."""
    entry = _entry(hass, msg.get("entry"))
    if entry is None:
        connection.send_error(msg["id"], "not_found", "No Smart Meter Texas meter by that name is set up")
        return
    coordinator = entry.runtime_data.coordinator

    @callback
    def send() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], snapshot(entry)))

    connection.subscriptions[msg["id"]] = coordinator.async_add_listener(send)
    connection.send_result(msg["id"])
    send()
