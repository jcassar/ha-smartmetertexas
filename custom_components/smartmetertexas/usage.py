"""The usage history: every hour's kWh and cost read so far, kept in Home Assistant's storage, and what the sensors and
the card show from it (weeks, the billing cycle, its projection).

Hours are keyed by their start in UTC; days are Smart Meter Texas' days, in Central time.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .api import DayReads, Interval
from .const import (
    CARD_DAYS,
    CARD_HOURLY_DAYS,
    MAX_BACKFILL_DAYS,
    RECENT_DAYS,
    REFRESH_RECENT,
    RETRY_NO_DATA,
    SETTLE_DAYS,
    SMT_TZ,
)

HOUR = timedelta(hours=1)


def local_day_bounds(day: date) -> tuple[datetime, datetime]:
    """A Central-time day's start and end, in UTC (23 or 25 hours on the days the clocks change)."""
    start = datetime(day.year, day.month, day.day, tzinfo=SMT_TZ).astimezone(timezone.utc)
    nxt = day + timedelta(days=1)
    end = datetime(nxt.year, nxt.month, nxt.day, tzinfo=SMT_TZ).astimezone(timezone.utc)
    return start, end


def expected_intervals(day: date) -> int:
    """96 15-minute intervals, 92 or 100 on the days the clocks change."""
    start, end = local_day_bounds(day)
    return int((end - start).total_seconds() // 900)


def local_day(moment: datetime) -> date:
    """The Central-time day of a moment."""
    return moment.astimezone(SMT_TZ).date()


def cycle_bounds(ref: date, cycle_day: int) -> tuple[date, date]:
    """The billing cycle around ref: its first day, and the first day of the next one. The cycle starts on cycle_day
    of each month (the month's last day when it is shorter)."""

    def start_in(year: int, month: int) -> date:
        return date(year, month, min(cycle_day, calendar.monthrange(year, month)[1]))

    start = start_in(ref.year, ref.month)
    if ref < start:
        year, month = (ref.year - 1, 12) if ref.month == 1 else (ref.year, ref.month - 1)
        start = start_in(year, month)
    year, month = (start.year + 1, 1) if start.month == 12 else (start.year, start.month + 1)
    return start, start_in(year, month)


def week_start(day: date) -> date:
    """The Sunday that starts day's week, as retail electric providers' weekly usage reports count them."""
    return day - timedelta(days=(day.weekday() + 1) % 7)


@dataclass
class Hour:
    """One hour: consumption, surplus (sent to the grid) and cost, and how many of its reads were estimated."""

    kwh: float = 0.0
    surplus: float = 0.0
    cost: float = 0.0
    estimated: int = 0
    reads: int = 0


class UsageHistory:
    """Every hour read so far, and when each day was last asked for."""

    def __init__(self) -> None:
        self.hours: dict[int, Hour] = {}  # hour start (UTC timestamp) -> Hour
        self.days: dict[str, dict[str, Any]] = {}  # ISO day -> {fetched, reads, estimated, empty}
        self.pruned = Hour()  # the sums of the hours pruned away, so the statistics' running sums stay right
        self.rate = 0.0
        self.base_charge = 0.0

    # Storage.

    def as_dict(self) -> dict[str, Any]:
        """For Home Assistant's storage."""
        return {
            "hours": {str(k): [round(h.kwh, 4), round(h.surplus, 4), round(h.cost, 5), h.estimated, h.reads]
                      for k, h in sorted(self.hours.items())},
            "days": self.days,
            "pruned": [self.pruned.kwh, self.pruned.surplus, self.pruned.cost],
            "rate": self.rate,
            "base_charge": self.base_charge,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> UsageHistory:
        """From Home Assistant's storage; empty when there is none."""
        history = cls()
        if not isinstance(raw, dict):
            return history
        for key, value in (raw.get("hours") or {}).items():
            try:
                kwh, surplus, cost, est, reads = (list(value) + [0, 0, 0, 0, 0])[:5]
                history.hours[int(key)] = Hour(float(kwh), float(surplus), float(cost), int(est), int(reads))
            except (TypeError, ValueError):
                continue
        history.days = {k: v for k, v in (raw.get("days") or {}).items() if isinstance(v, dict)}
        pruned = (list(raw.get("pruned") or []) + [0, 0, 0])[:3]
        history.pruned = Hour(float(pruned[0]), float(pruned[1]), float(pruned[2]))
        history.rate = float(raw.get("rate") or 0)
        history.base_charge = float(raw.get("base_charge") or 0)
        return history

    # Reading days in.

    def days_to_fetch(self, today: date, backfill_days: int, now: datetime, limit: int) -> list[date]:
        """The days to ask for now, newest first: those never read, those not posted yet (again after a while), the
        last few days (estimates become actual reads), and recent days still incomplete. Today is never complete."""
        wanted: list[date] = []
        for back in range(1, backfill_days + 1):
            day = today - timedelta(days=back)
            info = self.days.get(day.isoformat())
            if info is None:
                wanted.append(day)
            else:
                age = now - datetime.fromtimestamp(float(info.get("fetched", 0)), timezone.utc)
                if info.get("empty"):
                    # Not posted yet; days long past that never came are not asked again after one more try.
                    if age > RETRY_NO_DATA and (back <= SETTLE_DAYS or not info.get("final")):
                        wanted.append(day)
                elif back <= RECENT_DAYS and age > REFRESH_RECENT:
                    wanted.append(day)
                elif back <= SETTLE_DAYS and age > REFRESH_RECENT and (
                    info.get("estimated", 0) or info.get("reads", 0) < expected_intervals(day)
                ):
                    wanted.append(day)
            if len(wanted) >= limit:
                break
        return wanted

    def mark_empty(self, day: date, now: datetime, today: date) -> None:
        """Smart Meter Texas has no data for that day (not yet, or never: before the meter or the account)."""
        info = self.days.setdefault(day.isoformat(), {})
        info.update(fetched=now.timestamp(), empty=True, reads=0, estimated=0)
        if (today - day).days > SETTLE_DAYS:
            info["final"] = True

    def apply_day(self, reads: DayReads, now: datetime) -> datetime | None:
        """A day's reads replace that day's hours. The first hour that changed (UTC), or None."""
        start, end = local_day_bounds(reads.day)
        new: dict[int, Hour] = {}

        def add(intervals: list[Interval], surplus: bool) -> None:
            for iv in intervals:
                if not start <= iv.start < end:
                    continue
                hour = iv.start.replace(minute=0, second=0, microsecond=0)
                h = new.setdefault(int(hour.timestamp()), Hour())
                if surplus:
                    h.surplus += iv.kwh
                else:
                    h.kwh += iv.kwh
                    h.reads += 1
                    h.estimated += int(iv.estimated)

        add(reads.consumption, False)
        add(reads.surplus, True)
        self._price(reads.day, new)
        old = {k: h for k, h in self.hours.items() if start.timestamp() <= k < end.timestamp()}
        for k in old:
            del self.hours[k]
        self.hours.update(new)
        self.days[reads.day.isoformat()] = {
            "fetched": now.timestamp(),
            "empty": False,
            "reads": sum(h.reads for h in new.values()),
            "estimated": sum(h.estimated for h in new.values()),
        }
        changed = [k for k in set(old) | set(new) if old.get(k) != new.get(k)]
        return datetime.fromtimestamp(min(changed), timezone.utc) if changed else None

    def _price(self, day: date, hours: dict[int, Hour]) -> None:
        """Each hour's cost: kWh x the rate; the day's share of the monthly base charge goes on its first hour."""
        for h in hours.values():
            h.cost = h.kwh * self.rate
        if self.base_charge and hours:
            first = min(hours)
            hours[first].cost += self.base_charge / calendar.monthrange(day.year, day.month)[1]

    def set_prices(self, rate: float, base_charge: float, *, reprice: bool) -> datetime | None:
        """A new rate for the days read from now on; with reprice, for the whole history too. The first hour whose
        cost changed, or None."""
        self.rate, self.base_charge = float(rate), float(base_charge)
        if not reprice or not self.hours:
            return None
        by_day: dict[date, dict[int, Hour]] = {}
        for k, h in self.hours.items():
            by_day.setdefault(local_day(datetime.fromtimestamp(k, timezone.utc)), {})[k] = h
        for day, hours in by_day.items():
            self._price(day, hours)
        return datetime.fromtimestamp(min(self.hours), timezone.utc)

    def prune(self, today: date) -> None:
        """Drops what is older than Smart Meter Texas keeps (13 months), keeping its sums."""
        cutoff = local_day_bounds(today - timedelta(days=MAX_BACKFILL_DAYS + 10))[0].timestamp()
        for k in [k for k in self.hours if k < cutoff]:
            h = self.hours.pop(k)
            self.pruned.kwh += h.kwh
            self.pruned.surplus += h.surplus
            self.pruned.cost += h.cost
        oldest = (today - timedelta(days=MAX_BACKFILL_DAYS + 10)).isoformat()
        for k in [k for k in self.days if k < oldest]:
            del self.days[k]

    # Statistics.

    def series_from(self, start: datetime) -> tuple[Hour, list[tuple[datetime, Hour]]]:
        """The sums of every hour before start, and each hour from start on, in order."""
        cut = start.timestamp()
        before = Hour(self.pruned.kwh, self.pruned.surplus, self.pruned.cost)
        after: list[tuple[datetime, Hour]] = []
        for k in sorted(self.hours):
            h = self.hours[k]
            if k < cut:
                before.kwh += h.kwh
                before.surplus += h.surplus
                before.cost += h.cost
            else:
                after.append((datetime.fromtimestamp(k, timezone.utc), h))
        return before, after

    @property
    def has_surplus(self) -> bool:
        """Whether the meter ever recorded energy sent to the grid."""
        return self.pruned.surplus > 0 or any(h.surplus for h in self.hours.values())

    # What the sensors and the card show.

    def daily(self) -> dict[date, Hour]:
        """Each day's totals."""
        out: dict[date, Hour] = {}
        for k, h in self.hours.items():
            d = out.setdefault(local_day(datetime.fromtimestamp(k, timezone.utc)), Hour())
            d.kwh += h.kwh
            d.surplus += h.surplus
            d.cost += h.cost
            d.estimated += h.estimated
            d.reads += h.reads
        return out

    def summary(self, cycle_day: int, priced: bool) -> dict[str, Any]:
        """The latest day, this week and last week, the billing cycle and its projection, and the card's days and
        hours. Costs are None when no rate is set."""
        daily = self.daily()
        if not daily:
            return {"latest_day": None, "days": [], "hours": {}, "priced": priced}
        latest = max(daily)

        def total(first: date, last: date) -> tuple[float, float]:
            days = [daily[d] for d in daily if first <= d <= last]
            return round(sum(d.kwh for d in days), 3), round(sum(d.cost for d in days), 2)

        def cost(value: float) -> float | None:
            return round(value, 2) if priced else None

        this_week = week_start(latest)
        last_week = this_week - timedelta(days=7)
        tw_kwh, tw_cost = total(this_week, latest)
        lw_kwh, lw_cost = total(last_week, this_week - timedelta(days=1))
        c_start, c_next = cycle_bounds(latest, cycle_day)
        c_kwh, c_cost = total(c_start, latest)
        cycle_days = (c_next - c_start).days
        with_data = sum(1 for d in daily if c_start <= d <= latest)
        days_in = (latest - c_start).days + 1
        # The days with data set the pace: days still being read, or never posted, would pull it down.
        projected_kwh = round(c_kwh / with_data * cycle_days, 1) if with_data else None
        projected_cost = round(c_cost / with_data * cycle_days, 2) if with_data and priced else None
        last_hour = max(self.hours)
        data_through = datetime.fromtimestamp(last_hour, timezone.utc) + HOUR

        card_days = []
        for back in range(CARD_DAYS - 1, -1, -1):
            d = latest - timedelta(days=back)
            h = daily.get(d)
            card_days.append({
                "date": d.isoformat(),
                "kwh": round(h.kwh, 3) if h else None,
                "cost": cost(h.cost) if h else None,
                "surplus": round(h.surplus, 3) if h and h.surplus else 0,
                "estimated": bool(h and h.estimated),
                "complete": bool(h and h.reads >= expected_intervals(d)),
            })
        hours: dict[str, list[list[Any]]] = {}
        for back in range(CARD_HOURLY_DAYS):
            d = latest - timedelta(days=back)
            if d not in daily:
                continue
            start, end = local_day_bounds(d)
            row = []
            t = start
            while t < end:
                h = self.hours.get(int(t.timestamp()))
                row.append([t.astimezone(SMT_TZ).hour, round(h.kwh, 3) if h else None, bool(h and h.estimated)])
                t += HOUR
            hours[d.isoformat()] = row
        return {
            "priced": priced,
            "rate": self.rate if priced else None,
            "latest_day": latest.isoformat(),
            "latest_day_kwh": round(daily[latest].kwh, 3),
            "latest_day_cost": cost(daily[latest].cost),
            "latest_day_complete": daily[latest].reads >= expected_intervals(latest),
            "data_through": data_through.isoformat(),
            "this_week": {"start": this_week.isoformat(), "end": latest.isoformat(), "kwh": tw_kwh, "cost": cost(tw_cost)},
            "last_week": {
                "start": last_week.isoformat(),
                "end": (this_week - timedelta(days=1)).isoformat(),
                "kwh": lw_kwh,
                "cost": cost(lw_cost),
            },
            "cycle": {
                "start": c_start.isoformat(),
                "end": (c_next - timedelta(days=1)).isoformat(),
                "days": cycle_days,
                "days_elapsed": days_in,
                "days_with_data": with_data,
                "kwh": c_kwh,
                "cost": cost(c_cost),
                "projected_kwh": projected_kwh,
                "projected_cost": projected_cost,
            },
            "first_day": min(daily).isoformat(),
            "history_days": len(daily),
            "days": card_days,
            "hours": hours,
        }
