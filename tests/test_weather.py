"""Outdoor temperature: Open-Meteo at a zone, a sensor's statistics, the daily means and degree days, the card's
data, and nothing at all when neither is picked or the source fails.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import re
from unittest.mock import patch

import aiohttp
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.core import HomeAssistant

from custom_components.smartmetertexas.const import CONF_TEMPERATURE_ENTITY, CONF_WEATHER_ZONE
from custom_components.smartmetertexas.usage import UsageHistory, local_day_bounds
from custom_components.smartmetertexas.weather import (
    WeatherError,
    async_open_meteo,
    async_sensor_statistics,
    async_temperatures,
    to_unit,
)

from .conftest import FakeSmt, make_entry
from .test_usage import NOW, day_reads

METEO = re.compile(r"^https://api\.open-meteo\.com/")


def _hours(first: date, last: date, celsius: float) -> dict[int, float]:
    start, end = local_day_bounds(first)[0], local_day_bounds(last)[1]
    out, t = {}, start
    while t < end:
        out[int(t.timestamp())] = celsius
        t += timedelta(hours=1)
    return out


async def test_open_meteo(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(METEO, json={"hourly": {"time": [1798500000, 1798503600, "x"], "temperature_2m": [10.5, None, 3]}})
    assert await async_open_meteo(hass, 27.87, -97.2, 70) == {1798500000: 10.5}
    params = aioclient_mock.mock_calls[-1][1].query
    assert params["latitude"] == "27.87" and params["past_days"] == "70" and params["timezone"] == "GMT"
    aioclient_mock.clear_requests()
    aioclient_mock.get(METEO, status=500)
    with pytest.raises(WeatherError, match="500"):
        await async_open_meteo(hass, 1, 2, 3)
    aioclient_mock.clear_requests()
    aioclient_mock.get(METEO, json=["not", "hourly"])
    with pytest.raises(WeatherError, match="no hourly"):
        await async_open_meteo(hass, 1, 2, 3)
    aioclient_mock.clear_requests()
    aioclient_mock.get(METEO, exc=aiohttp.ClientError("down"))
    with pytest.raises(WeatherError, match="down"):
        await async_open_meteo(hass, 1, 2, 3)


async def test_sensor_statistics_and_sources(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    rows = {"sensor.outside": [
        {"start": 1798500000.0, "mean": 12.345},
        {"start": datetime.fromtimestamp(1798503600, timezone.utc), "mean": 13},
        {"start": 1798507200.0, "mean": None},
    ]}
    with patch("custom_components.smartmetertexas.weather.statistics_during_period", return_value=rows) as stats:
        got = await async_sensor_statistics(hass, "sensor.outside", NOW - timedelta(days=1), NOW)
        assert got == {1798500000: 12.35, 1798503600: 13.0}
        assert stats.call_args.args[5] == {"temperature": "°C"}
        assert await async_temperatures(hass, entity_id="sensor.outside", zone="zone.x", now=NOW, days=2) == got
    assert await async_temperatures(hass, entity_id=None, zone=None, now=NOW, days=2) == {}
    assert await async_temperatures(hass, entity_id=None, zone="zone.missing", now=NOW, days=2) == {}
    hass.states.async_set("zone.lake", "0", {"latitude": 27.9, "longitude": -97.2})
    aioclient_mock.get(METEO, json={"hourly": {"time": [1798500000], "temperature_2m": [9]}})
    assert await async_temperatures(hass, entity_id=None, zone="zone.lake", now=NOW, days=2) == {1798500000: 9.0}
    assert to_unit(None, "°F") is None and to_unit(10, "°F") == 50.0 and to_unit(10.04, "°C") == 10.0


def test_history_temperatures() -> None:
    h = UsageHistory()
    for d in range(1, 28):
        h.apply_day(day_reads(date(2026, 12, d)), NOW)
    temps = _hours(date(2026, 11, 1), date(2026, 12, 27), 5.0)  # 41 °F: 24 heating degree days a day
    temps.update(_hours(date(2026, 12, 27), date(2026, 12, 27), 25.0))  # 77 °F: 12 cooling degree days
    future = int((NOW + timedelta(hours=3)).timestamp())
    h.merge_temps({**temps, future: 30.0}, NOW)
    assert future not in h.temps and h.weather_fetched == NOW.timestamp()
    h.temps.update({k: 0.0 for k in list(_hours(date(2026, 12, 26), date(2026, 12, 26), 0))[:6]})  # fewer than 12 hours
    s = h.summary(1, False, "°F")
    assert s["temperature_unit"] == "°F"
    assert s["days"][-1]["temp"] == 77.0 and s["days"][-2]["temp"] is not None
    assert s["hours"]["2026-12-27"][0][3] == 77.0
    cycle = s["cycle"]
    assert s["days"][-2]["temp"] == 38.8  # 6 hours at 32 °F, 18 at 41 °F
    assert abs(cycle["heating_degree_days"] - (25 * 24 + (65 - 38.75))) < 0.2  # Dec 1-25 at 41 °F, then the 26th
    assert cycle["cooling_degree_days"] == 12.0
    last = s["last_cycle"]
    assert abs(last["heating_degree_days"] - 24 * 30) < 0.2 and last["cooling_degree_days"] == 0
    assert h.summary(1, False)["days"][-1]["temp"] == 25.0  # °C
    again = UsageHistory.from_dict({**h.as_dict(), "temps": {**h.as_dict()["temps"], "bad": "x"}})
    assert again.temps == h.temps and again.weather_fetched == h.weather_fetched
    h.prune(date(2028, 3, 1))
    assert h.temps == {}
    assert UsageHistory().summary(1, False).get("temperature_unit") is None


async def test_coordinator_reads_the_zone(hass: HomeAssistant, smt: FakeSmt, aioclient_mock: AiohttpClientMocker) -> None:
    hass.states.async_set("zone.lake", "0", {"latitude": 27.9, "longitude": -97.2})
    start = int(local_day_bounds(date(2026, 12, 27))[0].timestamp())
    aioclient_mock.get(METEO, json={"hourly": {"time": [start + 3600 * i for i in range(24)], "temperature_2m": [10] * 24}})
    entry = make_entry(**{CONF_WEATHER_ZONE: "zone.lake"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data.coordinator
    assert coordinator.data.summary["days"][-1]["temp"] == to_unit(10, hass.config.units.temperature_unit)
    calls = len(aioclient_mock.mock_calls)
    await coordinator.async_refresh()  # read again only after 6 hours
    assert len([c for c in aioclient_mock.mock_calls[calls:] if "open-meteo" in str(c[1])]) == 0
    state = hass.states.get("sensor.lakeside_billing_cycle_energy")
    assert state.attributes["heating_degree_days"] > 0


async def test_coordinator_weather_fails_quietly(hass: HomeAssistant, smt: FakeSmt, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(METEO, status=503)
    hass.states.async_set("zone.lake", "0", {"latitude": 27.9, "longitude": -97.2})
    entry = make_entry(**{CONF_WEATHER_ZONE: "zone.lake", CONF_TEMPERATURE_ENTITY: None})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data.coordinator
    assert coordinator.data.summary.get("temperature_unit") is None and coordinator.history.temps == {}
