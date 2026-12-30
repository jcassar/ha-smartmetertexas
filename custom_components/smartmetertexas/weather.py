"""Outdoor temperature beside the usage: hourly, in °C, from a temperature sensor's long-term statistics in Home
Assistant, or from Open-Meteo (free, no key) at a zone's coordinates. Only the zone's latitude and longitude go to
Open-Meteo, and only when a zone is picked.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Any

import aiohttp

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import LOGGER, OPEN_METEO_URL, TIMEOUT


class WeatherError(Exception):
    """No temperatures this time."""


async def async_open_meteo(hass: HomeAssistant, latitude: float, longitude: float, days: int) -> dict[int, float]:
    """Each hour's temperature (UTC hour timestamp -> °C) for the last days, from Open-Meteo."""
    params: dict[str, Any] = {
        "latitude": round(latitude, 3),
        "longitude": round(longitude, 3),
        "hourly": "temperature_2m",
        "past_days": min(max(days, 1), 92),
        "forecast_days": 1,
        "timeformat": "unixtime",
        "timezone": "GMT",
    }
    try:
        async with async_get_clientsession(hass).get(
            OPEN_METEO_URL, params=params, timeout=aiohttp.ClientTimeout(total=TIMEOUT.total_seconds())
        ) as resp:
            if resp.status != 200:
                raise WeatherError(f"Open-Meteo answered {resp.status}")
            body = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, asyncio.TimeoutError, ValueError) as err:
        raise WeatherError(str(err) or type(err).__name__) from err
    hourly = body.get("hourly") if isinstance(body, dict) else None
    if not isinstance(hourly, dict):
        raise WeatherError("Open-Meteo sent no hourly temperatures")
    out: dict[int, float] = {}
    for t, v in zip(hourly.get("time") or [], hourly.get("temperature_2m") or [], strict=False):
        if isinstance(t, (int, float)) and isinstance(v, (int, float)):
            out[int(t)] = round(float(v), 2)
    return out


async def async_sensor_statistics(hass: HomeAssistant, entity_id: str, start: datetime, end: datetime) -> dict[int, float]:
    """Each hour's mean temperature (UTC hour timestamp -> °C) from a sensor's long-term statistics."""
    stats = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        start,
        end,
        {entity_id},
        "hour",
        {"temperature": UnitOfTemperature.CELSIUS},
        {"mean"},
    )
    out: dict[int, float] = {}
    for row in stats.get(entity_id, []):
        start_at, mean = row.get("start"), row.get("mean")
        if mean is None or start_at is None:
            continue
        ts = start_at if isinstance(start_at, (int, float)) else start_at.timestamp()
        out[int(ts)] = round(float(mean), 2)
    return out


async def async_temperatures(
    hass: HomeAssistant, *, entity_id: str | None, zone: str | None, now: datetime, days: int
) -> dict[int, float]:
    """The last days' hourly temperatures from the sensor, else from Open-Meteo at the zone; {} without either."""
    if entity_id:
        return await async_sensor_statistics(hass, entity_id, now - timedelta(days=days), now)
    if zone:
        state = hass.states.get(zone)
        lat = state.attributes.get("latitude") if state else None
        lon = state.attributes.get("longitude") if state else None
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            LOGGER.debug("Zone %s has no coordinates", zone)
            return {}
        return await async_open_meteo(hass, float(lat), float(lon), days)
    return {}


def to_unit(celsius: float | None, unit: str) -> float | None:
    """°C in Home Assistant's temperature unit, to a tenth."""
    if celsius is None:
        return None
    return round(celsius * 9 / 5 + 32, 1) if unit == UnitOfTemperature.FAHRENHEIT else round(celsius, 1)
