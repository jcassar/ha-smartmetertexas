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
from .tariff import Tariff
from .const import (
    CARD_DAYS,
    BASELOAD_DAYS,
    BASELOAD_MIN_CHANGE_W,
    CARD_HOURLY_DAYS,
    DEFAULT_ALERT_DAY_KWH,
    DEFAULT_ALERT_HOUR_KWH,
    DEFAULT_ALERT_PERCENT,
    DEGREE_DAY_BASE_C,
    MONTHS_SHOWN,
    TYPICAL_DAYS,
    MAX_BACKFILL_DAYS,
    RECENT_DAYS,
    REFRESH_RECENT,
    RETRY_NO_DATA,
    SETTLE_DAYS,
    SMT_TZ,
)

HOUR = timedelta(hours=1)


@dataclass(frozen=True)
class AlertSettings:
    """When a day is unusual: this many percent above the typical, and at least so many kWh more."""

    percent: float = DEFAULT_ALERT_PERCENT
    day_kwh: float = DEFAULT_ALERT_DAY_KWH
    hour_kwh: float = DEFAULT_ALERT_HOUR_KWH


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
        self.tariff = Tariff()
        self.cycle_day = 1
        # Each settled billing cycle's credit or minimum fee (with taxes), on the last hour of its last day:
        # cycle start (ISO) -> {"end": ISO last day, "hour": UTC timestamp, "kwh": the cycle's kWh, "amount": $}
        self.adjustments: dict[str, dict[str, Any]] = {}
        self.temps: dict[int, float] = {}  # hour start (UTC timestamp) -> outdoor °C
        self.weather_fetched = 0.0  # when the temperatures were last read (timestamp)

    # Storage.

    def as_dict(self) -> dict[str, Any]:
        """For Home Assistant's storage."""
        return {
            "hours": {str(k): [round(h.kwh, 4), round(h.surplus, 4), round(h.cost, 5), h.estimated, h.reads]
                      for k, h in sorted(self.hours.items())},
            "days": self.days,
            "pruned": [self.pruned.kwh, self.pruned.surplus, self.pruned.cost],
            "tariff": self.tariff.as_dict(),
            "cycle_day": self.cycle_day,
            "adjustments": self.adjustments,
            "temps": {str(k): v for k, v in sorted(self.temps.items())},
            "weather_fetched": self.weather_fetched,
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
        if isinstance(raw.get("tariff"), dict):
            history.tariff = Tariff.from_dict(raw["tariff"])
        else:  # 0.1: a rate and a base charge
            history.tariff = Tariff(energy_rate=float(raw.get("rate") or 0), base_charge=float(raw.get("base_charge") or 0))
        history.cycle_day = int(raw.get("cycle_day") or 1)
        for key, value in (raw.get("adjustments") or {}).items():
            try:
                history.adjustments[str(key)] = {
                    "end": str(value["end"]), "hour": int(value["hour"]), "kwh": float(value["kwh"]),
                    "amount": float(value["amount"]),
                }
            except (KeyError, TypeError, ValueError):
                continue
        for key, value in (raw.get("temps") or {}).items():
            try:
                history.temps[int(key)] = float(value)
            except (TypeError, ValueError):
                continue
        history.weather_fetched = float(raw.get("weather_fetched") or 0)
        return history

    def merge_temps(self, temps: dict[int, float], now: datetime) -> None:
        """New hourly temperatures over the old ones; only hours up to now are kept (no forecasts)."""
        cut = now.timestamp()
        self.temps.update({k: v for k, v in temps.items() if k <= cut})
        self.weather_fetched = cut

    def daily_temps(self) -> dict[date, float]:
        """Each day's mean outdoor temperature (°C), for days with at least 12 hours of it."""
        sums: dict[date, list[float]] = {}
        for k, v in self.temps.items():
            sums.setdefault(local_day(datetime.fromtimestamp(k, timezone.utc)), []).append(v)
        return {d: sum(v) / len(v) for d, v in sums.items() if len(v) >= 12}

    @property
    def rate(self) -> float:
        """The energy rate per kWh (outside off-peak hours)."""
        return self.tariff.energy_rate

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
        """Each hour's cost with taxes: its kWh at the hour's energy rate (off-peak or not) plus delivery; the day's
        share of the monthly charges goes on its first hour."""
        t = self.tariff
        for k, h in hours.items():
            energy, delivery = t.hour_charges(h.kwh, datetime.fromtimestamp(k, SMT_TZ))
            h.cost = (energy + delivery) * t.tax_factor
        if hours:
            base, delivery = t.daily_charges(day)
            hours[min(hours)].cost += (base + delivery) * t.tax_factor

    def set_tariff(self, tariff: Tariff, cycle_day: int, *, reprice: bool) -> datetime | None:
        """A new plan for the days read from now on; with reprice, for the whole history too (and every cycle's
        credit or fee again). The first hour whose cost changed, or None."""
        if cycle_day != self.cycle_day:
            # Settled cycles keep their dates; new ones that would overlap them are not settled.
            self.cycle_day = cycle_day
        self.tariff = tariff
        if not reprice or not self.hours:
            return None
        self.adjustments.clear()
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
        self.temps = {k: v for k, v in self.temps.items() if k >= cutoff}
        for key in [key for key, a in self.adjustments.items() if a["hour"] < cutoff]:
            self.pruned.cost += self.adjustments.pop(key)["amount"]
        oldest = (today - timedelta(days=MAX_BACKFILL_DAYS + 10)).isoformat()
        for k in [k for k in self.days if k < oldest]:
            del self.days[k]

    # Statistics.

    def series_from(self, start: datetime) -> tuple[Hour, list[tuple[datetime, Hour]]]:
        """The sums of every hour before start, and each hour from start on, in order."""
        cut = start.timestamp()
        before = Hour(self.pruned.kwh, self.pruned.surplus, self.pruned.cost)
        after: list[tuple[datetime, Hour]] = []
        extra = self._adjustment_by_hour()
        for k in sorted(self.hours):
            h = self.hours[k]
            if k in extra:
                h = Hour(h.kwh, h.surplus, h.cost + extra[k], h.estimated, h.reads)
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

    def _adjustment_by_hour(self) -> dict[int, float]:
        out: dict[int, float] = {}
        for a in self.adjustments.values():
            if a["amount"]:
                out[a["hour"]] = out.get(a["hour"], 0.0) + a["amount"]
        return out

    def daily(self, *, adjusted: bool = True) -> dict[date, Hour]:
        """Each day's totals; with adjusted, a settled cycle's credit or fee in its last day's cost."""
        out: dict[date, Hour] = {}
        extra = self._adjustment_by_hour() if adjusted else {}
        for k, h in self.hours.items():
            d = out.setdefault(local_day(datetime.fromtimestamp(k, timezone.utc)), Hour())
            d.kwh += h.kwh
            d.surplus += h.surplus
            d.cost += h.cost + extra.get(k, 0.0)
            d.estimated += h.estimated
            d.reads += h.reads
        return out

    def settle_cycles(self, today: date) -> datetime | None:
        """Works out the credit or minimum fee of every billing cycle that has all its days, on the last hour of its
        last day. A settled cycle is worked out again while its days may still change (SETTLE_DAYS); a cycle that
        overlaps one settled with another cycle day is left alone. The first hour whose cost changed, or None."""
        t = self.tariff
        daily = self.daily(adjusted=False)
        if not daily:
            return None
        first, latest = min(daily), max(daily)
        changed: list[int] = []
        start, nxt = cycle_bounds(latest, self.cycle_day)
        while nxt > first:
            last = nxt - timedelta(days=1)
            key = start.isoformat()
            settled = self.adjustments.get(key)
            complete = last <= latest and all(start + timedelta(days=i) in daily for i in range((nxt - start).days))
            overlaps = any(
                k != key and k <= last.isoformat() and a["end"] >= key for k, a in self.adjustments.items()
            )
            if complete and not overlaps and (settled is None or (today - last).days <= SETTLE_DAYS):
                kwh = round(sum(daily[start + timedelta(days=i)].kwh for i in range((nxt - start).days)), 3)
                amount = round(t.usage_adjustment(kwh) * t.tax_factor, 4)
                hour = max(k for k in self.hours if local_day(datetime.fromtimestamp(k, timezone.utc)) == last)
                entry = {"end": last.isoformat(), "hour": hour, "kwh": kwh, "amount": amount}
                if settled != entry:
                    self.adjustments[key] = entry
                    if amount or (settled and settled["amount"]):
                        changed.append(min(hour, settled["hour"]) if settled else hour)
            start, nxt = cycle_bounds(start - timedelta(days=1), self.cycle_day)
        return datetime.fromtimestamp(min(changed), timezone.utc) if changed else None

    def breakdown(self, first: date, last: date, adjustment: float) -> dict[str, float]:
        """The days' charges as a bill lists them, at the plan's current prices: energy, delivery per kWh, the
        monthly charges' shares for the days with data, the credit or fee (before taxes), taxes and the total."""
        t = self.tariff
        lo, hi = local_day_bounds(first)[0].timestamp(), local_day_bounds(last)[1].timestamp()
        energy = delivery = 0.0
        days: set[date] = set()
        for k, h in self.hours.items():
            if lo <= k < hi:
                moment = datetime.fromtimestamp(k, SMT_TZ)
                e, d = t.hour_charges(h.kwh, moment)
                energy, delivery = energy + e, delivery + d
                days.add(moment.date())
        base = sum(t.daily_charges(d)[0] for d in days)
        fixed = sum(t.daily_charges(d)[1] for d in days)
        before_tax = energy + delivery + base + fixed + adjustment
        taxes = before_tax * t.tax_percent / 100
        return {
            "energy_charge": round(energy, 2),
            "base_charge": round(base, 2),
            "delivery_charges": round(delivery + fixed, 2),
            "credit_or_fee": round(adjustment, 2),
            "taxes_and_fees": round(taxes, 2),
            "total": round(before_tax + taxes, 2),
        }

    def _comparisons(
        self, daily: dict[date, Hour], latest: date, c_start: date, cost: Any
    ) -> dict[str, Any]:
        """Calendar months, this month and the cycle against the same days before, and the typical day's hours."""

        def span(first: date, last: date) -> tuple[float | None, float, int]:
            days = [daily[d] for d in daily if first <= d <= last]
            if not days:
                return None, 0.0, 0
            return round(sum(d.kwh for d in days), 3), sum(d.cost for d in days), len(days)

        def year_back(d: date) -> date:
            try:
                return d.replace(year=d.year - 1)
            except ValueError:  # February 29th
                return d.replace(year=d.year - 1, day=28)

        def month_back(d: date) -> date:
            y, m = (d.year, d.month - 1) if d.month > 1 else (d.year - 1, 12)
            return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))

        months: list[dict[str, Any]] = []
        first = min(daily)
        y, m = latest.year, latest.month
        for _ in range(MONTHS_SHOWN):
            m_first = date(y, m, 1)
            m_last = date(y, m, calendar.monthrange(y, m)[1])
            if m_last < first:
                break
            kwh, c, with_data = span(m_first, m_last)
            months.append({
                "month": f"{y:04d}-{m:02d}",
                "kwh": kwh,
                "cost": cost(c) if kwh is not None else None,
                "days_with_data": with_data,
                "days": (m_last - m_first).days + 1,
            })
            y, m = (y, m - 1) if m > 1 else (y - 1, 12)
        months.reverse()

        m_first = latest.replace(day=1)
        kwh, c, with_data = span(m_first, latest)
        prev_kwh, _, prev_n = span(month_back(m_first), month_back(latest))
        ly_kwh, _, ly_n = span(year_back(m_first), year_back(latest))
        n = (latest - m_first).days + 1
        month = {
            "start": m_first.isoformat(),
            "end": latest.isoformat(),
            "kwh": kwh,
            "cost": cost(c) if kwh is not None else None,
            "days_with_data": with_data,
            # The same days last month and last year, when they have every day too.
            "last_month_kwh": prev_kwh if prev_n == n and with_data == n else None,
            "last_year_kwh": ly_kwh if ly_n == n and with_data == n else None,
        }
        c_kwh, _, c_n = span(c_start, latest)
        cy_kwh, _, cy_n = span(year_back(c_start), year_back(latest))
        cycle_last_year = cy_kwh if c_n and cy_n == c_n == (latest - c_start).days + 1 else None
        w_start = week_start(latest)
        wy_kwh, _, wy_n = span(w_start - timedelta(days=364), latest - timedelta(days=364))
        week_last_year = wy_kwh if wy_n == (latest - w_start).days + 1 else None

        # The typical day: each hour's average over the last 4 weeks' complete days, weekdays and weekends apart.
        sums: dict[str, list[list[float]]] = {"weekday": [[] for _ in range(24)], "weekend": [[] for _ in range(24)]}
        counted = {"weekday": 0, "weekend": 0}
        for back in range(1, TYPICAL_DAYS + 1):
            d = latest - timedelta(days=back)
            if d not in daily or daily[d].reads < expected_intervals(d):
                continue
            kind = "weekend" if d.weekday() >= 5 else "weekday"
            counted[kind] += 1
            t, end = local_day_bounds(d)
            while t < end:
                h = self.hours.get(int(t.timestamp()))
                if h is not None:
                    sums[kind][t.astimezone(SMT_TZ).hour].append(h.kwh)
                t += HOUR
        typical = {
            kind: [round(sum(v) / len(v), 3) if v else None for v in hours]
            for kind, hours in sums.items()
            if counted[kind] >= 3  # a typical day out of at least 3 days
        }
        return {
            "months": months,
            "month": month,
            "cycle_last_year_kwh": cycle_last_year,
            "week_last_year_kwh": week_last_year,
            "typical": typical,
        }

    def _day_hours(self, d: date) -> list[float | None]:
        """A day's kWh by local hour (24 slots; the repeated hour of the fall-back day adds to its slot)."""
        out: list[float | None] = [None] * 24
        t, end = local_day_bounds(d)
        while t < end:
            h = self.hours.get(int(t.timestamp()))
            if h is not None:
                slot = t.astimezone(SMT_TZ).hour
                out[slot] = (out[slot] or 0.0) + h.kwh
            t += HOUR
        return out

    def _baseload(self, days: list[date]) -> float | None:
        """The always-on load (W): the median of the days' lowest hour."""
        lows = sorted(min(v for v in self._day_hours(d) if v is not None) for d in days)
        if not lows:
            return None
        mid = len(lows) // 2
        kwh = lows[mid] if len(lows) % 2 else (lows[mid - 1] + lows[mid]) / 2
        return round(kwh * 1000)

    def _alerts(self, daily: dict[date, Hour], latest: date, settings: AlertSettings) -> dict[str, Any]:
        """The always-on load, and whether the latest complete day was unusual against the typical day of its kind
        (weekday or weekend, each hour's average over the 4 weeks before it), with the reasons."""
        complete = sorted(
            (d for d in daily if daily[d].reads >= expected_intervals(d) and d >= latest - timedelta(days=60)),
            reverse=True,
        )
        if not complete:
            return {"baseload": None, "unusual": None}
        day = complete[0]
        recent, before = complete[:BASELOAD_DAYS], complete[BASELOAD_DAYS : 2 * BASELOAD_DAYS]
        baseload = self._baseload(recent)
        previous = self._baseload(before) if len(before) == BASELOAD_DAYS else None
        baseload_info = {
            "watts": baseload,
            "previous_watts": previous,
            "change_percent": round((baseload - previous) / previous * 100) if baseload is not None and previous else None,
            "days": len(recent),
        }

        weekend = day.weekday() >= 5
        same_kind = [
            d for d in complete[1:]
            if (d.weekday() >= 5) == weekend and d >= day - timedelta(days=TYPICAL_DAYS)
        ]
        if len(same_kind) < 3:
            return {"baseload": baseload_info, "unusual": None}
        rows = [self._day_hours(d) for d in same_kind]
        typical_hours = [
            sum(r[i] for r in rows if r[i] is not None) / max(1, sum(1 for r in rows if r[i] is not None))
            for i in range(24)
        ]
        typical_day = sum(daily[d].kwh for d in same_kind) / len(same_kind)
        factor = 1 + settings.percent / 100
        reasons: list[str] = []
        day_kwh = daily[day].kwh
        if day_kwh > typical_day * factor and day_kwh - typical_day >= settings.day_kwh:
            reasons.append("day")
        hours = self._day_hours(day)
        high_hours = [
            {"hour": i, "kwh": round(v, 2), "typical_kwh": round(typical_hours[i], 2)}
            for i, v in enumerate(hours)
            if v is not None and v > typical_hours[i] * factor and v - typical_hours[i] >= settings.hour_kwh
        ]
        if high_hours:
            reasons.append("hours")
        change = baseload_info["change_percent"]
        if (
            change is not None
            and abs(change) >= settings.percent
            and abs(baseload - previous) >= BASELOAD_MIN_CHANGE_W  # type: ignore[operator]
        ):
            reasons.append("baseload_up" if change > 0 else "baseload_down")
        return {
            "baseload": baseload_info,
            "unusual": {
                "date": day.isoformat(),
                "is_unusual": bool(reasons),
                "reasons": reasons,
                "kwh": round(day_kwh, 2),
                "typical_kwh": round(typical_day, 2),
                "high_hours": high_hours,
                "compared_days": len(same_kind),
            },
        }

    def summary(
        self, cycle_day: int, priced: bool, temp_unit: str = "°C", alerts: AlertSettings | None = None
    ) -> dict[str, Any]:
        """The latest day, this week and last week, the billing cycle and its projection, and the card's days and
        hours. Costs are None when no rate is set."""
        daily = self.daily()
        if not daily:
            return {"latest_day": None, "days": [], "hours": {}, "priced": priced}
        base_daily = self.daily(adjusted=False)
        latest = max(daily)
        day_temps = self.daily_temps()
        fahrenheit = temp_unit == "°F"

        def temp(celsius: float | None) -> float | None:
            if celsius is None:
                return None
            return round(celsius * 9 / 5 + 32, 1) if fahrenheit else round(celsius, 1)

        def degree_days(first: date, last: date) -> dict[str, float] | None:
            """Heating and cooling degree days (base 65 °F) over the days with a temperature, in °F days."""
            means = [c for d, c in day_temps.items() if first <= d <= last]
            if not means:
                return None
            return {
                "heating_degree_days": round(sum(max(0.0, DEGREE_DAY_BASE_C - c) for c in means) * 9 / 5, 1),
                "cooling_degree_days": round(sum(max(0.0, c - DEGREE_DAY_BASE_C) for c in means) * 9 / 5, 1),
            }
        plan = self.tariff

        def total(first: date, last: date, source: dict[date, Hour] = daily) -> tuple[float, float]:
            days = [source[d] for d in source if first <= d <= last]
            return round(sum(d.kwh for d in days), 3), round(sum(d.cost for d in days), 2)

        def cost(value: float) -> float | None:
            return round(value, 2) if priced else None

        this_week = week_start(latest)
        last_week = this_week - timedelta(days=7)
        tw_kwh, tw_cost = total(this_week, latest)
        lw_kwh, lw_cost = total(last_week, this_week - timedelta(days=1))
        c_start, c_next = cycle_bounds(latest, cycle_day)
        c_kwh, c_base = total(c_start, latest, base_daily)
        cycle_days = (c_next - c_start).days
        with_data = sum(1 for d in daily if c_start <= d <= latest)
        days_in = (latest - c_start).days + 1
        settled = self.adjustments.get(c_start.isoformat())
        c_cost = c_base + (settled["amount"] if settled else 0.0)
        # The days with data set the pace: days still being read, or never posted, would pull it down. The credit
        # or the minimum fee follows the projected kWh.
        projected_kwh = round(c_kwh / with_data * cycle_days, 1) if with_data else None
        projected_adj = plan.usage_adjustment(projected_kwh or 0) * plan.tax_factor
        projected_cost = (
            round(c_base / with_data * cycle_days + projected_adj, 2) if with_data and priced else None
        )
        average_price = (
            round(projected_cost / projected_kwh, 4) if projected_cost is not None and projected_kwh else None
        )
        p_start = cycle_bounds(c_start - timedelta(days=1), self.cycle_day)[0]
        p_last = c_start - timedelta(days=1)
        p_kwh, p_base = total(p_start, p_last, base_daily)
        p_with = sum(1 for d in daily if p_start <= d <= p_last)
        p_settled = self.adjustments.get(p_start.isoformat())
        p_adj = p_settled["amount"] if p_settled else 0.0
        tax = plan.tax_factor or 1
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
                "temp": temp(day_temps.get(d)),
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
                c = self.temps.get(int(t.timestamp()))
                row.append([
                    t.astimezone(SMT_TZ).hour, round(h.kwh, 3) if h else None, bool(h and h.estimated), temp(c),
                ])
                t += HOUR
            hours[d.isoformat()] = row
        comparisons = self._comparisons(daily, latest, c_start, cost)
        comparisons.update(self._alerts(daily, latest, alerts or AlertSettings()))
        last_month = comparisons["months"][-2] if len(comparisons["months"]) > 1 else None
        return {
            **comparisons,
            "priced": priced,
            "rate": self.rate if priced else None,
            "latest_day": latest.isoformat(),
            "latest_day_kwh": round(daily[latest].kwh, 3),
            "latest_day_cost": cost(daily[latest].cost),
            "latest_day_complete": daily[latest].reads >= expected_intervals(latest),
            "data_through": data_through.isoformat(),
            "this_week": {
                "start": this_week.isoformat(),
                "end": latest.isoformat(),
                "kwh": tw_kwh,
                "cost": cost(tw_cost),
                "last_year_kwh": comparisons["week_last_year_kwh"],
            },
            "last_month": last_month,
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
                "projected_credit_or_fee": round(projected_adj, 2) if priced and with_data else None,
                "last_year_kwh": comparisons["cycle_last_year_kwh"],
                "kwh_to_credit": (
                    round(max(plan.credit_kwh - c_kwh, 0), 1) if plan.credit and priced else None
                ),
                "breakdown": self.breakdown(c_start, latest, (settled["amount"] / tax) if settled else 0.0)
                if priced else None,
                **(degree_days(c_start, latest) or {}),
            },
            "last_cycle": {
                "start": p_start.isoformat(),
                "end": p_last.isoformat(),
                "days": (c_start - p_start).days,
                "days_with_data": p_with,
                "complete": p_with == (c_start - p_start).days,
                "kwh": p_kwh if p_with else None,
                "cost": cost(p_base + p_adj) if p_with else None,
                "breakdown": self.breakdown(p_start, p_last, p_adj / tax) if priced and p_with else None,
                **(degree_days(p_start, p_last) or {}),
            },
            "average_price": average_price,
            "temperature_unit": temp_unit if self.temps else None,
            "offpeak": plan.has_offpeak,
            "first_day": min(daily).isoformat(),
            "history_days": len(daily),
            "days": card_days,
            "hours": hours,
        }
