"""The electricity plan, priced the way a Texas bill is: the retail provider's energy charge (with off-peak hours for
free-nights or free-weekends plans) and base charge, the utility's delivery charges passed through per kWh and per
month, a bill credit or a minimum usage fee by the cycle's kWh, and taxes and fees as a percentage of it all. Every
number comes from the plan's Electricity Facts Label and the bill; none is built in.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import calendar
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from datetime import date, datetime
from typing import Any

from .const import (
    CONF_BASE_CHARGE,
    CONF_CREDIT,
    CONF_CREDIT_KWH,
    CONF_DELIVERY_CHARGE,
    CONF_DELIVERY_RATE,
    CONF_ENERGY_RATE,
    CONF_MINIMUM_FEE,
    CONF_MINIMUM_KWH,
    CONF_OFFPEAK_END,
    CONF_OFFPEAK_RATE,
    CONF_OFFPEAK_START,
    CONF_OFFPEAK_WEEKENDS,
    CONF_TAX_PERCENT,
)


@dataclass(frozen=True)
class Tariff:
    """A plan's prices. Rates are per kWh, charges per month; the tax is a percentage of everything else."""

    energy_rate: float = 0.0
    base_charge: float = 0.0
    delivery_rate: float = 0.0
    delivery_charge: float = 0.0
    offpeak_rate: float = 0.0
    offpeak_start: int = 0  # off-peak from this hour (0 to 23) ...
    offpeak_end: int = 0  # ... up to this one; the same hour: no off-peak hours
    offpeak_weekends: bool = False  # Saturdays and Sundays off-peak all day
    credit: float = 0.0  # a bill credit ...
    credit_kwh: float = 0.0  # ... for a cycle of at least this many kWh
    minimum_fee: float = 0.0  # a fee ...
    minimum_kwh: float = 0.0  # ... for a cycle of fewer kWh than this
    tax_percent: float = 0.0

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> Tariff:
        """From the config entry's options (missing ones are 0)."""

        def num(key: str) -> float:
            try:
                return float(options.get(key) or 0)
            except (TypeError, ValueError):
                return 0.0

        return cls(
            energy_rate=num(CONF_ENERGY_RATE),
            base_charge=num(CONF_BASE_CHARGE),
            delivery_rate=num(CONF_DELIVERY_RATE),
            delivery_charge=num(CONF_DELIVERY_CHARGE),
            offpeak_rate=num(CONF_OFFPEAK_RATE),
            offpeak_start=int(num(CONF_OFFPEAK_START)) % 24,
            offpeak_end=int(num(CONF_OFFPEAK_END)) % 24,
            offpeak_weekends=bool(options.get(CONF_OFFPEAK_WEEKENDS)),
            credit=num(CONF_CREDIT),
            credit_kwh=num(CONF_CREDIT_KWH),
            minimum_fee=num(CONF_MINIMUM_FEE),
            minimum_kwh=num(CONF_MINIMUM_KWH),
            tax_percent=num(CONF_TAX_PERCENT),
        )

    def as_dict(self) -> dict[str, Any]:
        """For the history's storage."""
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> Tariff:
        """From the history's storage: only the fields it knows."""
        if not isinstance(raw, Mapping):
            return cls()
        values: dict[str, Any] = {}
        for f in fields(cls):
            if f.name not in raw:
                continue
            kind = type(f.default)  # bool, int or float, as the field's default says
            try:
                values[f.name] = kind(raw[f.name])
            except (TypeError, ValueError):
                continue
        return cls(**values)

    @property
    def priced(self) -> bool:
        """Whether anything costs money: costs are shown and imported only then."""
        return any(
            (self.energy_rate, self.base_charge, self.delivery_rate, self.delivery_charge, self.offpeak_rate,
             self.credit, self.minimum_fee)
        )

    @property
    def has_offpeak(self) -> bool:
        """Whether some hours are priced at the off-peak rate."""
        return self.offpeak_start != self.offpeak_end or self.offpeak_weekends

    @property
    def tax_factor(self) -> float:
        """What a dollar of charges costs with the taxes and fees."""
        return 1 + self.tax_percent / 100

    def is_offpeak(self, moment: datetime) -> bool:
        """Whether an hour, in Central time, is off-peak: in the off-peak hours (which may run past midnight) or on
        a weekend when weekends are off-peak."""
        if self.offpeak_weekends and moment.weekday() >= 5:
            return True
        start, end, hour = self.offpeak_start, self.offpeak_end, moment.hour
        if start == end:
            return False
        return start <= hour < end if start < end else hour >= start or hour < end

    def hour_charges(self, kwh: float, moment: datetime) -> tuple[float, float]:
        """(energy, delivery) for an hour's kWh, before taxes."""
        rate = self.offpeak_rate if self.is_offpeak(moment) else self.energy_rate
        return kwh * rate, kwh * self.delivery_rate

    def daily_charges(self, day: date) -> tuple[float, float]:
        """(base, delivery) monthly charges' share for one day, before taxes."""
        days = calendar.monthrange(day.year, day.month)[1]
        return self.base_charge / days, self.delivery_charge / days

    def usage_adjustment(self, kwh: float) -> float:
        """The cycle's bill credit (negative) or minimum usage fee (positive) for its kWh, before taxes."""
        amount = 0.0
        if self.credit and kwh >= self.credit_kwh:
            amount -= self.credit
        if self.minimum_fee and kwh < self.minimum_kwh:
            amount += self.minimum_fee
        return amount
