"""The button: asks the meter for a read now (an on-demand read). Smart Meter Texas allows 2 an hour and 24 a day;
the integration keeps them at least 30 minutes apart and never asks on its own.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SmtConfigEntry
from .entity import SmtEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: SmtConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """The meter's button."""
    async_add_entities([SmtReadButton(entry.runtime_data.coordinator, "read_meter")])


class SmtReadButton(SmtEntity, ButtonEntity):
    """Read the meter now."""

    async def async_press(self) -> None:
        await self.coordinator.async_request_meter_read()
