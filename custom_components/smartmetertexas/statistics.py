"""The long-term statistics the Energy dashboard reads: each hour's consumption (kWh), its cost ($), and the surplus
sent to the grid when the meter has any. They are external statistics (smartmetertexas:<ESI ID>_consumption ...),
imported again from the first hour that changed, with running sums from the usage history: Smart Meter Texas posts a
day about a day late, and estimated reads become actual ones later.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticData, StatisticMeanType, StatisticMetaData
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.util.unit_conversion import EnergyConverter

from .const import DOMAIN
from .usage import UsageHistory


def statistic_ids(esiid: str) -> dict[str, str]:
    """consumption, cost and surplus: their statistic IDs."""
    key = "".join(c for c in esiid.lower() if c.isalnum())
    return {kind: f"{DOMAIN}:{key}_{kind}" for kind in ("consumption", "cost", "surplus")}


def _meta(statistic_id: str, name: str, unit: str | None, unit_class: str | None) -> StatisticMetaData:
    return StatisticMetaData(
        mean_type=StatisticMeanType.NONE,
        has_sum=True,
        name=name,
        source=DOMAIN,
        statistic_id=statistic_id,
        unit_class=unit_class,
        unit_of_measurement=unit,
    )


def async_import_statistics(
    hass: HomeAssistant, history: UsageHistory, esiid: str, name: str, start: datetime, *, priced: bool, currency: str
) -> int:
    """Imports every hour from start on. How many hours were sent."""
    before, hours = history.series_from(start)
    if not hours:
        return 0
    ids = statistic_ids(esiid)
    sums = {"consumption": before.kwh, "cost": before.cost, "surplus": before.surplus}
    rows: dict[str, list[StatisticData]] = {"consumption": [], "cost": [], "surplus": []}
    for moment, h in hours:
        for kind, value in (("consumption", h.kwh), ("cost", h.cost), ("surplus", h.surplus)):
            sums[kind] += value
            rows[kind].append(StatisticData(start=moment, state=round(value, 5), sum=round(sums[kind], 5)))
    energy = EnergyConverter.UNIT_CLASS
    async_add_external_statistics(
        hass, _meta(ids["consumption"], f"{name} consumption", UnitOfEnergy.KILO_WATT_HOUR, energy), rows["consumption"]
    )
    if priced:
        async_add_external_statistics(hass, _meta(ids["cost"], f"{name} cost", currency, None), rows["cost"])
    if history.has_surplus:
        async_add_external_statistics(
            hass, _meta(ids["surplus"], f"{name} surplus to grid", UnitOfEnergy.KILO_WATT_HOUR, energy), rows["surplus"]
        )
    return len(hours)


def async_clear_statistics(hass: HomeAssistant, esiid: str) -> None:
    """Removes the meter's statistics (when its integration entry is deleted)."""
    get_instance(hass).async_clear_statistics(list(statistic_ids(esiid).values()))
