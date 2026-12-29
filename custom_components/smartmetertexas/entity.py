"""The base entity: every entity belongs to the meter's device.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SmtCoordinator, SmtData


class SmtEntity(CoordinatorEntity[SmtCoordinator]):
    """An entity fed by the coordinator."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SmtCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{coordinator.esiid}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.esiid)},
            name=entry.title,
            manufacturer="Smart Meter Texas",
            model="Electric meter",
            serial_number=coordinator.meter_number or None,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://www.smartmetertexas.com/",
        )

    @property
    def data(self) -> SmtData:
        """The coordinator's latest reading."""
        return self.coordinator.data
