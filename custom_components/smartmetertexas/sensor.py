"""The sensors: the latest day, this week and last week, the billing cycle so far and its projection (kWh and $),
the meter's latest read, and how recent the data is.

They show the history; the Energy dashboard reads the hourly statistics instead (statistics.py), so none of these has
a state class that would make statistics of its own, except the meter's register.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import SmtConfigEntry, SmtCoordinator, SmtData
from .entity import SmtEntity

PARALLEL_UPDATES = 0


def _get(*path: str) -> Callable[[SmtData], Any]:
    def read(data: SmtData) -> Any:
        value: Any = data.summary
        for key in path:
            value = value.get(key) if isinstance(value, dict) else None
        return value

    return read


def _attrs(*path: str, with_breakdown: bool = False) -> Callable[[SmtData], dict[str, Any]]:
    def read(data: SmtData) -> dict[str, Any]:
        value: Any = data.summary
        for key in path:
            value = value.get(key) if isinstance(value, dict) else None
        if not isinstance(value, dict):
            return {}
        out = {k: v for k, v in value.items() if k in ATTR_KEYS and v is not None}
        if with_breakdown and isinstance(value.get("breakdown"), dict):
            out.update(value["breakdown"])
        return out

    return read


ATTR_KEYS = (
    "start", "end", "days", "days_elapsed", "days_with_data", "complete", "projected_credit_or_fee", "kwh_to_credit",
    "heating_degree_days", "cooling_degree_days", "last_year_kwh", "last_month_kwh", "month",
)


def _latest_attrs(data: SmtData) -> dict[str, Any]:
    s = data.summary
    return {"date": s.get("latest_day"), "complete": s.get("latest_day_complete")} if s.get("latest_day") else {}


def _data_through(data: SmtData) -> datetime | None:
    value = data.summary.get("data_through")
    return dt_util.parse_datetime(value) if value else None


def _baseload_attrs(data: SmtData) -> dict[str, Any]:
    value = data.summary.get("baseload")
    if not isinstance(value, dict):
        return {}
    return {k: value.get(k) for k in ("previous_watts", "change_percent", "days")}


def _meter_reading(data: SmtData) -> float | None:
    return data.meter_read.reading if data.meter_read else None


def _meter_attrs(data: SmtData) -> dict[str, Any]:
    read = data.meter_read
    return {"read_at": read.time.isoformat() if read and read.time else None}


def _history_attrs(data: SmtData) -> dict[str, Any]:
    s = data.summary
    return {"first_day": s.get("first_day"), "days": s.get("history_days", 0), "days_to_read": data.pending_days}


@dataclass(frozen=True, kw_only=True)
class SmtSensorDescription(SensorEntityDescription):
    """A sensor, how it reads its value and its attributes, and whether it is a cost (none without a rate)."""

    value: Callable[[SmtData], Any]
    attrs: Callable[[SmtData], dict[str, Any]] | None = None
    cost: bool = False
    per_kwh: bool = False


def _energy(key: str, value: Callable[[SmtData], Any], attrs: Any = None, enabled: bool = True) -> SmtSensorDescription:
    return SmtSensorDescription(
        key=key,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value=value,
        attrs=attrs,
        entity_registry_enabled_default=enabled,
    )


def _cost(key: str, value: Callable[[SmtData], Any], attrs: Any = None, enabled: bool = True) -> SmtSensorDescription:
    return SmtSensorDescription(
        key=key,
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        value=value,
        attrs=attrs,
        cost=True,
        entity_registry_enabled_default=enabled,
    )


SENSORS: tuple[SmtSensorDescription, ...] = (
    _energy("latest_day_energy", _get("latest_day_kwh"), _latest_attrs),
    _cost("latest_day_cost", _get("latest_day_cost"), _latest_attrs),
    _energy("this_week_energy", _get("this_week", "kwh"), _attrs("this_week")),
    _cost("this_week_cost", _get("this_week", "cost"), _attrs("this_week")),
    _energy("last_week_energy", _get("last_week", "kwh"), _attrs("last_week")),
    _cost("last_week_cost", _get("last_week", "cost"), _attrs("last_week")),
    _energy("cycle_energy", _get("cycle", "kwh"), _attrs("cycle")),
    _cost("cycle_cost", _get("cycle", "cost"), _attrs("cycle", with_breakdown=True)),
    _energy("projected_energy", _get("cycle", "projected_kwh"), _attrs("cycle")),
    _cost("projected_cost", _get("cycle", "projected_cost"), _attrs("cycle")),
    _energy("month_energy", _get("month", "kwh"), _attrs("month")),
    _cost("month_cost", _get("month", "cost"), _attrs("month")),
    _energy("last_month_energy", _get("last_month", "kwh"), _attrs("last_month")),
    _cost("last_month_cost", _get("last_month", "cost"), _attrs("last_month")),
    _energy("last_cycle_energy", _get("last_cycle", "kwh"), _attrs("last_cycle")),
    _cost("last_cycle_cost", _get("last_cycle", "cost"), _attrs("last_cycle", with_breakdown=True)),
    SmtSensorDescription(
        key="average_price",
        suggested_display_precision=3,
        value=_get("average_price"),
        attrs=_attrs("cycle"),
        cost=True,
        per_kwh=True,
    ),
    SmtSensorDescription(
        key="baseload",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value=_get("baseload", "watts"),
        attrs=_baseload_attrs,
    ),
    SmtSensorDescription(
        key="meter_reading",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=0,
        value=_meter_reading,
        attrs=_meter_attrs,
    ),
    SmtSensorDescription(
        key="data_through",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=_data_through,
        attrs=_history_attrs,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: SmtConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """The meter's sensors; the cost ones only with a rate."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(SmtSensor(coordinator, d) for d in SENSORS if coordinator.priced or not d.cost)


class SmtSensor(SmtEntity, SensorEntity):
    """One value of the summary."""

    entity_description: SmtSensorDescription

    def __init__(self, coordinator: SmtCoordinator, description: SmtSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        if description.cost:
            currency = coordinator.hass.config.currency
            self._attr_native_unit_of_measurement = f"{currency}/{UnitOfEnergy.KILO_WATT_HOUR}" if description.per_kwh else currency

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs is None:
            return None
        return self.entity_description.attrs(self.data) or None
