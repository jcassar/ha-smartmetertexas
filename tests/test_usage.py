"""The usage history: which days to ask for, the billing cycle, the weeks, the projection, prices and pruning.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from custom_components.smartmetertexas.const import SMT_TZ
from custom_components.smartmetertexas.tariff import Tariff
from custom_components.smartmetertexas.api import DayReads, Interval, parse_intervals
from custom_components.smartmetertexas.usage import (
    UsageHistory,
    cycle_bounds,
    expected_intervals,
    local_day_bounds,
    week_start,
)

from .conftest import hour_kwh, reads_for

NOW = datetime(2026, 12, 28, 18, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 28)


def day_reads(day: date, **kw) -> DayReads:
    return DayReads(day=day, consumption=parse_intervals(day, reads_for(day, **kw)), surplus=[])


def test_calendar_helpers() -> None:
    assert cycle_bounds(date(2026, 12, 27), 5) == (date(2026, 12, 5), date(2027, 1, 5))
    assert cycle_bounds(date(2026, 12, 3), 5) == (date(2026, 11, 5), date(2026, 12, 5))
    assert cycle_bounds(date(2027, 1, 2), 5) == (date(2026, 12, 5), date(2027, 1, 5))
    assert cycle_bounds(date(2026, 2, 28), 31) == (date(2026, 2, 28), date(2026, 3, 31))
    assert cycle_bounds(date(2026, 12, 15), 1) == (date(2026, 12, 1), date(2027, 1, 1))
    assert week_start(date(2026, 12, 26)) == date(2026, 12, 20)  # a Saturday: its Sunday
    assert week_start(date(2026, 12, 27)) == date(2026, 12, 27)
    assert expected_intervals(date(2026, 12, 27)) == 96
    assert expected_intervals(date(2026, 11, 1)) == 100
    assert expected_intervals(date(2026, 3, 8)) == 92
    start, end = local_day_bounds(date(2026, 11, 1))
    assert end - start == timedelta(hours=25)


def test_days_to_fetch() -> None:
    h = UsageHistory()
    assert h.days_to_fetch(TODAY, 5, NOW, 3) == [date(2026, 12, 27), date(2026, 12, 26), date(2026, 12, 25)]
    for d in range(21, 28):
        h.apply_day(day_reads(date(2026, 12, d)), NOW)
    assert h.days_to_fetch(TODAY, 7, NOW, 10) == []
    later = NOW + timedelta(hours=7)
    # The last 3 days are read again after 6 hours.
    assert h.days_to_fetch(TODAY, 7, later, 10) == [date(2026, 12, 27), date(2026, 12, 26), date(2026, 12, 25)]
    # A recent day with an estimate, or a missing hour, too.
    h.apply_day(day_reads(date(2026, 12, 22), estimate_hour=4), NOW)
    h.apply_day(day_reads(date(2026, 12, 21), missing_hour=4), NOW)
    assert date(2026, 12, 22) in h.days_to_fetch(TODAY, 7, later, 10)
    assert date(2026, 12, 21) in h.days_to_fetch(TODAY, 7, later, 10)
    # Not posted yet: asked again after 2 hours; long past: once more, then never.
    h.mark_empty(date(2026, 12, 20), NOW, TODAY)
    h.mark_empty(date(2026, 11, 1), NOW, TODAY)
    assert date(2026, 12, 20) not in h.days_to_fetch(TODAY, 60, NOW + timedelta(hours=1), 100)
    assert date(2026, 12, 20) in h.days_to_fetch(TODAY, 60, NOW + timedelta(hours=3), 100)
    assert date(2026, 11, 1) not in h.days_to_fetch(TODAY, 60, NOW + timedelta(hours=3), 100)


def test_apply_summary_and_storage() -> None:
    h = UsageHistory()
    h.set_tariff(Tariff(energy_rate=0.15, base_charge=31.0), 1, reprice=False)
    for d in range(1, 28):
        first = h.apply_day(day_reads(date(2026, 12, d)), NOW)
    assert first == datetime(2026, 12, 27, 6, tzinfo=timezone.utc)
    assert h.apply_day(day_reads(date(2026, 12, 27)), NOW) is None  # nothing changed
    changed = h.apply_day(day_reads(date(2026, 12, 27), estimate_hour=20), NOW)
    assert changed == datetime(2026, 12, 28, 2, tzinfo=timezone.utc)  # 8 PM CST
    s = h.summary(5, True)
    assert s["latest_day"] == "2026-12-27" and s["latest_day_kwh"] == 24.5
    assert s["latest_day_cost"] == round(24.5 * 0.15 + 1.0, 2)  # $31 a month in December: $1 a day
    assert s["this_week"] == {
        "start": "2026-12-27", "end": "2026-12-27", "kwh": 24.5, "cost": round(24.5 * 0.15 + 1, 2), "last_year_kwh": None,
    }
    assert s["last_week"]["kwh"] == 24.5 * 7 and s["last_week"]["start"] == "2026-12-20"
    cycle = s["cycle"]
    assert (cycle["start"], cycle["end"], cycle["days"], cycle["days_elapsed"]) == ("2026-12-05", "2027-01-04", 31, 23)
    assert cycle["kwh"] == 24.5 * 23
    assert cycle["projected_kwh"] == round(24.5 * 31, 1)
    assert cycle["projected_cost"] == round((24.5 * 0.15 + 1) * 31, 2)
    assert s["data_through"] == "2026-12-28T06:00:00+00:00"
    assert len(s["days"]) == 62 and s["days"][-1]["estimated"] and s["days"][0]["kwh"] is None
    assert len(s["hours"]["2026-12-27"]) == 24 and s["hours"]["2026-12-27"][20] == [20, 2.0, True, None]
    assert s["first_day"] == "2026-12-01" and s["history_days"] == 27

    unpriced = h.summary(1, False)
    assert unpriced["latest_day_cost"] is None and unpriced["cycle"]["projected_cost"] is None

    gaps = UsageHistory.from_dict(h.as_dict())  # The first 10 days not read yet: the pace comes from the rest.
    gaps.hours = {k: v for k, v in gaps.hours.items() if datetime.fromtimestamp(k, SMT_TZ).date() >= date(2026, 12, 11)}
    gap_cycle = gaps.summary(1, True)["cycle"]
    assert (gap_cycle["days_elapsed"], gap_cycle["days_with_data"]) == (27, 17)
    assert gap_cycle["projected_kwh"] == round(24.5 * 31, 1)

    again = UsageHistory.from_dict(h.as_dict())
    assert again.summary(5, True)["cycle"] == cycle
    assert UsageHistory.from_dict(None).hours == {}
    assert UsageHistory.from_dict({"hours": {"x": [1], "5": "bad"}, "days": {"a": 1}}).hours == {}
    assert UsageHistory().summary(1, True)["latest_day"] is None


def test_surplus_reprice_and_prune() -> None:
    h = UsageHistory()
    day = date(2026, 12, 27)
    surplus = [Interval(start=datetime(2026, 12, 27, 18, tzinfo=timezone.utc), kwh=0.4, estimated=False)]
    reads = DayReads(day=day, consumption=parse_intervals(day, reads_for(day)), surplus=surplus)
    h.apply_day(reads, NOW)
    assert h.has_surplus
    assert h.daily()[day].cost == 0
    assert h.set_tariff(Tariff(energy_rate=0.2), 1, reprice=False) is None
    assert h.set_tariff(Tariff(energy_rate=0.2), 1, reprice=True) == datetime(2026, 12, 27, 6, tzinfo=timezone.utc)
    assert round(h.daily()[day].cost, 2) == 4.9
    before, after = h.series_from(datetime(2026, 12, 27, 12, tzinfo=timezone.utc))
    assert len(after) == 18 and round(before.kwh, 2) == 3.0  # midnight to 6 AM CST: 6 hours of 0.5 kWh
    h.prune(date(2028, 3, 1))  # 405 days later
    assert h.hours == {} and round(h.pruned.kwh, 3) == 24.5 and h.days == {}
    before, after = h.series_from(datetime(2026, 1, 1, tzinfo=timezone.utc))
    assert after == [] and round(before.kwh, 3) == 24.5 and h.has_surplus


def test_comparisons_over_time() -> None:
    h = UsageHistory()
    day = date(2025, 11, 1)
    while day <= date(2026, 12, 27):
        h.apply_day(day_reads(day), NOW)
        day += timedelta(days=1)
    s = h.summary(5, False)
    months = s["months"]
    assert len(months) == 13 and months[0]["month"] == "2025-12" and months[-1]["month"] == "2026-12"
    assert months[-1] == {"month": "2026-12", "kwh": 24.5 * 27, "cost": None, "days_with_data": 27, "days": 31}
    assert s["last_month"]["month"] == "2026-11" and s["last_month"]["kwh"] == 24.5 * 30
    month = s["month"]
    assert month["start"] == "2026-12-01" and month["kwh"] == 24.5 * 27
    assert month["last_month_kwh"] == 24.5 * 27 and month["last_year_kwh"] == 24.5 * 27
    assert s["cycle"]["last_year_kwh"] == 24.5 * 23  # Dec 5 to 27, a year before
    assert s["this_week"]["last_year_kwh"] == 24.5  # the week so far is one Sunday
    assert set(s["typical"]) == {"weekday", "weekend"}
    assert s["typical"]["weekday"][20] == hour_kwh(20) and s["typical"]["weekend"][3] == hour_kwh(3)

    # A short history: no year before, a month missing a day compares with nothing.
    short = UsageHistory()
    for d in (1, 2, 4, 5):
        short.apply_day(day_reads(date(2026, 12, d)), NOW)
    s = short.summary(1, False)
    assert len(s["months"]) == 1 and s["last_month"] is None
    assert s["month"]["last_month_kwh"] is None and s["month"]["last_year_kwh"] is None
    assert s["cycle"]["last_year_kwh"] is None and s["this_week"]["last_year_kwh"] is None
    assert set(s["typical"]) == {"weekday"}  # 3 weekdays read; one Saturday is not enough


def test_year_back_on_february_29() -> None:
    h = UsageHistory()
    for d in (date(2027, 2, 28), date(2028, 2, 1), date(2028, 2, 29)):
        h.apply_day(day_reads(d), NOW)
    s = h.summary(29, False)
    assert s["latest_day"] == "2028-02-29" and s["cycle"]["start"] == "2028-02-29"
    assert s["cycle"]["last_year_kwh"] == 24.5  # the 28th of February 2027
