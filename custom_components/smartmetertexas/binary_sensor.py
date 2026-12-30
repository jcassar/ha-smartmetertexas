"""Unusual use: on when the latest complete day, one of its hours, or the always-on load is well above what is
typical for the property (each hour's average over the 4 weeks before, weekdays and weekends apart). Smart Meter
Texas posts each day about a day later, so it tells about yesterday, not now.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SmtConfigEntry
from .entity import SmtEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: SmtConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """The meter's unusual-use alert."""
    async_add_entities([SmtUnusualUse(entry.runtime_data.coordinator, "unusual_use")])


class SmtUnusualUse(SmtEntity, BinarySensorEntity):
    """The latest complete day against the typical one."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def _unusual(self) -> dict[str, Any] | None:
        value = self.data.summary.get("unusual")
        return value if isinstance(value, dict) else None

    @property
    def is_on(self) -> bool | None:
        unusual = self._unusual
        return None if unusual is None else bool(unusual.get("is_unusual"))

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        unusual = self._unusual
        if unusual is None:
            return None
        attrs = {k: v for k, v in unusual.items() if k != "is_unusual"}
        baseload = self.data.summary.get("baseload") or {}
        attrs["baseload_watts"] = baseload.get("watts")
        attrs["baseload_change_percent"] = baseload.get("change_percent")
        return attrs
