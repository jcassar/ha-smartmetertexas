"""Alerts for a home you are not at: the always-on load, unusual use against the typical day, and the repair issue
when Smart Meter Texas stops posting.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from custom_components.smartmetertexas.api import DayReads, Interval, parse_intervals
from custom_components.smartmetertexas.const import DOMAIN, SMT_TZ
from custom_components.smartmetertexas.usage import AlertSettings, UsageHistory

from .conftest import FakeSmt, make_entry, reads_for
from .test_usage import NOW


def _day(day: date, scale: dict[range, float] | None = None) -> DayReads:
    """A made-up day, some hours scaled."""
    out = []
    for iv in parse_intervals(day, reads_for(day)):
        hour = iv.start.astimezone(SMT_TZ).hour
        factor = next((f for hours, f in (scale or {}).items() if hour in hours), 1.0)
        out.append(Interval(start=iv.start, kwh=iv.kwh * factor, estimated=False))
    return DayReads(day=day, consumption=out, surplus=[])


def _history(last: dict[range, float] | None = None, recent_nights: float = 1.0) -> UsageHistory:
    h = UsageHistory()
    day = date(2026, 11, 22)
    while day <= date(2026, 12, 27):
        scale = {range(0, 7): recent_nights, range(22, 24): recent_nights} if day >= date(2026, 12, 21) else None
        h.apply_day(_day(day, last if last and day == date(2026, 12, 27) else scale), NOW)
        day += timedelta(days=1)
    return h


def test_a_normal_week() -> None:
    s = _history().summary(1, False)
    assert s["baseload"] == {"watts": 500, "previous_watts": 500, "change_percent": 0, "days": 7}
    unusual = s["unusual"]
    assert unusual["date"] == "2026-12-27" and not unusual["is_unusual"] and unusual["reasons"] == []
    assert unusual["kwh"] == unusual["typical_kwh"] == 24.5 and unusual["compared_days"] == 8  # the 4 weeks' Saturdays and Sundays


def test_an_evening_spike() -> None:
    s = _history({range(17, 22): 3.0}).summary(1, False)  # 5 hours at 6 kWh instead of 2
    unusual = s["unusual"]
    assert unusual["is_unusual"] and unusual["reasons"] == ["day", "hours"]
    assert unusual["kwh"] == 44.5 and [h["hour"] for h in unusual["high_hours"]] == [17, 18, 19, 20, 21]
    assert unusual["high_hours"][0] == {"hour": 17, "kwh": 6.0, "typical_kwh": 2.0}
    # Less sensitive: 300 % above, at least 25 kWh more in the day, 5 kWh in an hour.
    quiet = _history({range(17, 22): 3.0}).summary(1, False, alerts=AlertSettings(percent=300, day_kwh=25, hour_kwh=5))
    assert not quiet["unusual"]["is_unusual"]


def test_the_always_on_load_doubles() -> None:
    s = _history(recent_nights=2.0).summary(1, False)  # the last 7 nights at 1 kWh an hour
    assert s["baseload"]["watts"] == 1000 and s["baseload"]["change_percent"] == 100
    assert s["unusual"]["reasons"] == ["baseload_up"]
    down = _history(recent_nights=0.2).summary(1, False)
    assert down["baseload"]["watts"] == 100 and "baseload_down" in down["unusual"]["reasons"]


def test_too_little_history() -> None:
    h = UsageHistory()
    for d in (26, 27):
        h.apply_day(_day(date(2026, 12, d)), NOW)
    s = h.summary(1, False)
    assert s["unusual"] is None and s["baseload"]["previous_watts"] is None and s["baseload"]["change_percent"] is None
    incomplete = UsageHistory()
    incomplete.apply_day(DayReads(day=date(2026, 12, 27), consumption=_day(date(2026, 12, 27)).consumption[:40], surplus=[]), NOW)
    assert incomplete.summary(1, False)["unusual"] is None and incomplete.summary(1, False)["baseload"] is None


async def test_sensors_and_the_stale_issue(hass: HomeAssistant, smt: FakeSmt, freezer: Any) -> None:
    entry = make_entry(backfill_days=30)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await entry.runtime_data.coordinator.async_refresh()  # 15 days a reading: all of December in two
    unusual = hass.states.get("binary_sensor.lakeside_unusual_use")
    assert unusual.state == "off" and unusual.attributes["date"] == "2026-12-27"
    assert unusual.attributes["baseload_watts"] == 500
    assert hass.states.get("sensor.lakeside_always_on_load").state == "500"
    coordinator = entry.runtime_data.coordinator
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, coordinator.stale_issue_id) is None

    freezer.move_to(datetime(2027, 1, 3, 18, tzinfo=SMT_TZ))  # 7 days without a new day
    smt.days.clear()
    await coordinator.async_refresh()
    issue = issues.async_get_issue(DOMAIN, coordinator.stale_issue_id)
    assert issue is not None and issue.translation_placeholders == {"name": "Lakeside", "days": "7", "latest": "2026-12-27"}

    coordinator.stale_days = 0  # never
    await coordinator.async_refresh()
    assert issues.async_get_issue(DOMAIN, coordinator.stale_issue_id) is None
    coordinator.stale_days = 3
    await coordinator.async_refresh()
    assert issues.async_get_issue(DOMAIN, coordinator.stale_issue_id) is not None
    await hass.config_entries.async_remove(entry.entry_id)
    assert issues.async_get_issue(DOMAIN, coordinator.stale_issue_id) is None
