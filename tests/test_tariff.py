"""The plan priced like a Texas bill: off-peak hours, delivery charges, taxes, a cycle's credit or minimum fee, the
bill-style breakdown, and the history kept by 0.1.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from custom_components.smartmetertexas.const import SMT_TZ
from custom_components.smartmetertexas.tariff import Tariff
from custom_components.smartmetertexas.usage import UsageHistory, local_day

from .test_usage import NOW, TODAY, day_reads

PLAN = Tariff(
    energy_rate=0.10,
    delivery_rate=0.05,
    delivery_charge=3.10,
    offpeak_rate=0.0,
    offpeak_start=0,
    offpeak_end=6,
    credit=10.0,
    credit_kwh=700,
    tax_percent=10,
)


def test_plan_from_options_and_storage() -> None:
    plan = Tariff.from_options(
        {"energy_rate": "0.12", "offpeak_start": 21, "offpeak_end": 30, "offpeak_weekends": 1, "tax_percent": "x"}
    )
    assert plan.energy_rate == 0.12 and plan.offpeak_end == 6 and plan.tax_percent == 0 and plan.offpeak_weekends
    assert plan.priced and plan.has_offpeak and not Tariff().priced and not Tariff().has_offpeak
    late, early, noon = (datetime(2026, 12, 23, h, tzinfo=SMT_TZ) for h in (22, 5, 12))  # a Wednesday
    assert plan.is_offpeak(late) and plan.is_offpeak(early) and not plan.is_offpeak(noon)
    assert plan.is_offpeak(datetime(2026, 12, 26, 12, tzinfo=SMT_TZ))  # Saturday
    assert not Tariff(energy_rate=1).is_offpeak(late)
    assert Tariff.from_dict(plan.as_dict()) == plan
    assert Tariff.from_dict({"energy_rate": "bad", "offpeak_end": 4, "unknown": 1}) == Tariff(offpeak_end=4)
    assert Tariff.from_dict(None) == Tariff()


def test_usage_adjustment() -> None:
    both = Tariff(credit=50, credit_kwh=1000, minimum_fee=9.95, minimum_kwh=500)
    assert both.usage_adjustment(999) == 0 and both.usage_adjustment(1000) == -50
    assert both.usage_adjustment(400) == 9.95
    assert Tariff().usage_adjustment(5000) == 0


def _history() -> UsageHistory:
    h = UsageHistory()
    h.set_tariff(PLAN, 1, reprice=False)
    day = date(2026, 11, 1)
    while day <= date(2026, 12, 27):
        h.apply_day(day_reads(day), NOW)
        day += timedelta(days=1)
    return h


def test_hours_priced_by_the_plan() -> None:
    h = _history()
    day = date(2026, 12, 23)
    expected = 0.0
    for k, hour in h.hours.items():
        moment = datetime.fromtimestamp(k, SMT_TZ)
        if moment.date() == day:
            expected += hour.kwh * ((0.0 if moment.hour < 6 else 0.10) + 0.05)
    expected = (expected + 3.10 / 31) * 1.1
    assert round(h.daily()[day].cost, 4) == round(expected, 4)


def test_cycle_credit_settled_and_breakdown() -> None:
    h = _history()
    changed = h.settle_cycles(TODAY)
    nov = h.adjustments["2026-11-01"]
    assert nov["kwh"] == 735 and nov["amount"] == -11.0 and nov["end"] == "2026-11-30"
    assert local_day(datetime.fromtimestamp(nov["hour"], timezone.utc)) == date(2026, 11, 30)
    assert changed == datetime.fromtimestamp(nov["hour"], timezone.utc)
    assert "2026-12-01" not in h.adjustments  # December is not over
    assert h.settle_cycles(TODAY) is None  # nothing new
    last_day = date(2026, 11, 30)
    assert round(h.daily(adjusted=False)[last_day].cost - h.daily()[last_day].cost, 4) == 11.0
    before, after = h.series_from(datetime(2026, 12, 1, 6, tzinfo=timezone.utc))
    assert round(before.cost, 2) == round(sum(d.cost for d in h.daily().values() if d is not None) - sum(
        x.cost for _, x in after), 2)

    s = h.summary(1, True)
    last = s["last_cycle"]
    assert last["complete"] and last["kwh"] == 735 and last["days"] == 30
    b = last["breakdown"]
    assert b["credit_or_fee"] == -10.0 and b["delivery_charges"] == round(735 * 0.05 + 3.10, 2)
    assert abs(b["total"] - last["cost"]) <= 0.02
    assert round(b["energy_charge"] + b["base_charge"] + b["delivery_charges"] + b["credit_or_fee"] + b["taxes_and_fees"], 2) == b["total"]
    cycle = s["cycle"]
    assert cycle["kwh_to_credit"] == round(700 - 24.5 * 27, 1)
    assert cycle["projected_credit_or_fee"] == -11.0  # 759.5 kWh projected: the credit counts
    assert cycle["breakdown"]["credit_or_fee"] == 0
    assert s["average_price"] == round(cycle["projected_cost"] / cycle["projected_kwh"], 4)
    assert s["offpeak"] is True


def test_cycle_day_change_reprice_and_prune() -> None:
    h = _history()
    h.settle_cycles(TODAY)
    # A new cycle day: the cycle from Nov 15 overlaps the settled November, so it is left alone.
    h.set_tariff(PLAN, 15, reprice=False)
    h.settle_cycles(TODAY)
    assert set(h.adjustments) == {"2026-11-01"}
    # Reprice without the credit: every cycle worked out again, on the new days, with nothing to take off.
    h.set_tariff(Tariff(energy_rate=0.10), 15, reprice=True)
    assert h.adjustments == {}
    assert h.settle_cycles(TODAY) is None
    assert h.adjustments["2026-11-15"]["amount"] == 0
    # A credit again: settled cycles near today are worked out again with it.
    h.set_tariff(PLAN, 15, reprice=False)
    assert h.settle_cycles(date(2026, 12, 20)) is not None
    assert h.adjustments["2026-11-15"]["amount"] == -11.0
    total = h.pruned.cost + sum(d.cost for d in h.daily().values())
    h.prune(date(2028, 3, 1))
    assert h.adjustments == {} and round(h.pruned.cost, 2) == round(total, 2)


def test_storage_from_0_1() -> None:
    h = UsageHistory.from_dict({"rate": 0.2, "base_charge": 5, "adjustments": {"2026-11-01": {"end": "x"}}})
    assert h.tariff == Tariff(energy_rate=0.2, base_charge=5) and h.rate == 0.2 and h.adjustments == {}
    again = UsageHistory.from_dict(_history().as_dict())
    assert again.tariff == PLAN and again.cycle_day == 1
