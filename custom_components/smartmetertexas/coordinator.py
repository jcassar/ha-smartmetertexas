"""The coordinator: once an hour, asks Smart Meter Texas for the days it does not have yet (newest first, a few at a
time, back to the history's length), updates the usage history and the long-term statistics, and reads the meter's
latest on-demand read.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import MeterRead, SmtAuthError, SmtClient, SmtConnectionError, SmtError
from .const import (
    CONF_ALERT_DAY_KWH,
    CONF_ALERT_HOUR_KWH,
    CONF_ALERT_PERCENT,
    CONF_STALE_DAYS,
    DEFAULT_ALERT_DAY_KWH,
    DEFAULT_ALERT_HOUR_KWH,
    DEFAULT_ALERT_PERCENT,
    DEFAULT_STALE_DAYS,
    CONF_TEMPERATURE_ENTITY,
    CONF_WEATHER_ZONE,
    WEATHER_DAYS,
    WEATHER_REFRESH,
    CONF_BACKFILL_DAYS,
    CONF_CYCLE_DAY,
    CONF_ESIID,
    CONF_METER,
    CONF_NAME,
    DAYS_PER_UPDATE,
    DEFAULT_BACKFILL_DAYS,
    DEFAULT_CYCLE_DAY,
    DOMAIN,
    LOGGER,
    ODR_MIN_SPACING,
    ODR_POLL,
    ODR_POLLS,
    REQUEST_PAUSE,
    SMT_TZ,
    STORAGE_VERSION,
    UPDATE_INTERVAL,
)
from .statistics import async_import_statistics
from .tariff import Tariff
from .weather import WeatherError, async_temperatures
from .usage import AlertSettings, UsageHistory


@dataclass
class SmtData:
    """What the coordinator read."""

    summary: dict[str, Any] = field(default_factory=dict)
    meter_read: MeterRead | None = None
    updated: datetime | None = None
    fetched_days: int = 0  # days read at the last update
    pending_days: int = 0  # days still to read for the history


@dataclass
class SmtRuntime:
    """What one config entry keeps."""

    client: SmtClient
    coordinator: SmtCoordinator


type SmtConfigEntry = ConfigEntry[SmtRuntime]


def storage_key(entry_id: str) -> str:
    """The usage history's file in .storage."""
    return f"{DOMAIN}.{entry_id}"


def _earliest(a: datetime | None, b: datetime | None) -> datetime | None:
    return min(a, b) if a is not None and b is not None else a or b


class SmtCoordinator(DataUpdateCoordinator[SmtData]):
    """Reads one meter's days and keeps its history."""

    config_entry: SmtConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SmtConfigEntry, client: SmtClient) -> None:
        super().__init__(hass, LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self.client = client
        self.esiid: str = entry.data[CONF_ESIID]
        self.meter_number: str = entry.data.get(CONF_METER, "")
        self.site: str = entry.data.get(CONF_NAME) or entry.title
        options = entry.options
        self.tariff = Tariff.from_options(options)
        self.temperature_entity: str | None = options.get(CONF_TEMPERATURE_ENTITY) or None
        self.weather_zone: str | None = options.get(CONF_WEATHER_ZONE) or None
        self.alerts = AlertSettings(
            percent=float(options.get(CONF_ALERT_PERCENT, DEFAULT_ALERT_PERCENT)),
            day_kwh=float(options.get(CONF_ALERT_DAY_KWH, DEFAULT_ALERT_DAY_KWH)),
            hour_kwh=float(options.get(CONF_ALERT_HOUR_KWH, DEFAULT_ALERT_HOUR_KWH)),
        )
        self.stale_days = int(options.get(CONF_STALE_DAYS, DEFAULT_STALE_DAYS))
        self.cycle_day = int(options.get(CONF_CYCLE_DAY, DEFAULT_CYCLE_DAY))
        self.backfill_days = int(options.get(CONF_BACKFILL_DAYS, DEFAULT_BACKFILL_DAYS))
        self.store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, storage_key(entry.entry_id))
        self.history = UsageHistory()
        self.last_odr: datetime | None = None
        self.reading_meter = False

    @property
    def priced(self) -> bool:
        """Whether the plan has any price: costs are shown and imported only then."""
        return self.tariff.priced

    async def async_load(self, *, reprice: bool = False) -> None:
        """Loads the history, with the rate from the options (applied to the whole history with reprice)."""
        self.history = UsageHistory.from_dict(await self.store.async_load())
        changed = self.history.set_tariff(self.tariff, self.cycle_day, reprice=reprice)
        settled = self.history.settle_cycles(dt_util.utcnow().astimezone(SMT_TZ).date())
        changed = _earliest(changed, settled)
        if changed is not None:
            self._import(changed)
            await self.store.async_save(self.history.as_dict())

    def _import(self, start: datetime) -> None:
        async_import_statistics(
            self.hass,
            self.history,
            self.esiid,
            self.site,
            start,
            priced=self.priced,
            currency=self.hass.config.currency,
        )

    async def _async_update_data(self) -> SmtData:
        now = dt_util.utcnow()
        today = now.astimezone(SMT_TZ).date()
        days = self.history.days_to_fetch(today, self.backfill_days, now, DAYS_PER_UPDATE)
        changed: datetime | None = None
        fetched = 0
        error: SmtError | None = None
        for i, day in enumerate(days):
            if i:
                await asyncio.sleep(REQUEST_PAUSE)
            try:
                reads = await self.client.async_day(self.esiid, day)
            except SmtAuthError as err:
                raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="auth_failed") from err
            except SmtError as err:
                error = err
                break
            fetched += 1
            if reads is None:
                self.history.mark_empty(day, now, today)
                continue
            first = self.history.apply_day(reads, now)
            if first is not None and (changed is None or first < changed):
                changed = first
        if error is not None and not fetched:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="update_failed", translation_placeholders={"error": str(error)}
            ) from error
        if error is not None:
            LOGGER.debug("Stopped after %s days: %s", fetched, error)
        if fetched:
            self.history.prune(today)
            changed = _earliest(changed, self.history.settle_cycles(today))
            if changed is not None:
                self._import(changed)
            await self.store.async_save(self.history.as_dict())

        await self._async_weather(now)

        meter_read = self.data.meter_read if self.data else None
        try:
            latest = await self.client.async_latest_read(self.esiid)
            if latest.reading:
                meter_read = latest
        except SmtAuthError as err:
            raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="auth_failed") from err
        except SmtError as err:
            LOGGER.debug("No latest meter read: %s", err)

        pending = len(self.history.days_to_fetch(today, self.backfill_days, now, 10_000))
        summary = self.history.summary(
            self.cycle_day, self.priced, self.hass.config.units.temperature_unit, self.alerts
        )
        self._check_stale(summary.get("latest_day"), today)
        if pending and fetched and error is None:
            LOGGER.debug("%s days read, %s still to read", fetched, pending)
        return SmtData(
            summary=summary,
            meter_read=meter_read,
            updated=now,
            fetched_days=fetched,
            pending_days=pending,
        )

    @property
    def stale_issue_id(self) -> str:
        return f"stale_data_{self.config_entry.entry_id}"

    def _check_stale(self, latest: str | None, today: date) -> None:
        """A repair issue while Smart Meter Texas has posted nothing new for more than stale_days (0: never), gone
        as soon as a day comes. Before the first day is read there is nothing to compare."""
        if not self.stale_days or latest is None:
            ir.async_delete_issue(self.hass, DOMAIN, self.stale_issue_id)
            return
        age = (today - date.fromisoformat(latest)).days
        if age > self.stale_days:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self.stale_issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="stale_data",
                translation_placeholders={"name": self.site, "days": str(age), "latest": latest},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, self.stale_issue_id)

    async def _async_weather(self, now: datetime) -> None:
        """Reads the outdoor temperatures again every few hours, when a sensor or a zone is picked."""
        if not (self.temperature_entity or self.weather_zone):
            return
        if now.timestamp() - self.history.weather_fetched < WEATHER_REFRESH.total_seconds():
            return
        try:
            temps = await async_temperatures(
                self.hass, entity_id=self.temperature_entity, zone=self.weather_zone, now=now, days=WEATHER_DAYS
            )
        except (WeatherError, HomeAssistantError) as err:
            LOGGER.debug("No outdoor temperatures: %s", err)
            return
        self.history.merge_temps(temps, now)
        await self.store.async_save(self.history.as_dict())

    async def async_request_meter_read(self) -> MeterRead:
        """Asks the meter for a read now (at most one every 30 minutes; Smart Meter Texas allows 2 an hour, 24 a
        day) and waits for it."""
        now = dt_util.utcnow()
        if self.reading_meter:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="read_in_progress")
        if self.last_odr and now - self.last_odr < ODR_MIN_SPACING:
            wait = ODR_MIN_SPACING - (now - self.last_odr)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="read_too_soon",
                translation_placeholders={"minutes": str(max(1, round(wait / timedelta(minutes=1))))},
            )
        self.reading_meter = True
        self.last_odr = now
        try:
            read = await self.client.async_request_read(self.esiid, self.meter_number, ODR_POLLS, ODR_POLL)
        except SmtAuthError as err:
            self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="auth_failed") from err
        except (SmtConnectionError, SmtError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="read_failed", translation_placeholders={"error": str(err)}
            ) from err
        finally:
            self.reading_meter = False
        if self.data is not None:
            self.data.meter_read = read
            self.async_update_listeners()
        return read
