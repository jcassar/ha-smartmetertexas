<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# Entities and statistics

Each meter is a device named after the property. Days are Smart Meter Texas' days, in Central time.

## Statistics

| Statistic | Unit | What it is |
|---|---|---|
| `smartmetertexas:<ESI ID>_consumption` (*<property> consumption*) | kWh | Each hour's use, from the 15-minute reads |
| `smartmetertexas:<ESI ID>_cost` (*<property> cost*) | your currency | Each hour's kWh at its energy charge (off-peak or not) plus delivery, the day's share of the monthly charges on its first hour, with taxes; a finished cycle's credit or fee on its last hour. Only with prices |
| `smartmetertexas:<ESI ID>_surplus` (*<property> surplus to grid*) | kWh | Energy sent to the grid, when the meter records any |

They are external statistics: the Energy dashboard and statistics graphs read them, with no sensor behind them.
Each day is imported when Smart Meter Texas posts it (about a day late), and again when it changes: the last 3
days are read again every 6 hours, and a day with estimated or missing reads is read again until it is 10 days
old. Deleting the integration deletes them.

## Sensors

| Sensor | Unit | Attributes |
|---|---|---|
| Latest day energy, Latest day cost | kWh, $ | `date`, `complete` (every 15 minutes in) |
| This week energy, This week cost | kWh, $ | `start` (the Sunday), `end` (the latest day), `last_year_kwh` (the same days 52 weeks before) |
| Last week energy, Last week cost | kWh, $ | `start`, `end` |
| Billing cycle energy, Billing cycle cost | kWh, $ | `start`, `end`, `days`, `days_elapsed`, `days_with_data`, `kwh_to_credit`, `last_year_kwh` (the same days last year), with an outdoor temperature `heating_degree_days` and `cooling_degree_days` (°F days, base 65 °F); the cost: its charges so far, as for the last cycle |
| Projected cycle energy, Projected cycle cost | kWh, $ | the cycle so far ÷ its days with data × the cycle's days; the cost with the credit or fee for that kWh (`projected_credit_or_fee`) |
| This month energy, This month cost | kWh, $ | `start`, `end`, `days_with_data`; `last_month_kwh` and `last_year_kwh`: the same days of last month and of last year, when they have every day |
| Last month energy, Last month cost | kWh, $ | `month`, `days`, `days_with_data` |
| Last cycle energy, Last cycle cost | kWh, $ | `start`, `end`, `days`, `days_with_data`, `complete`; the cost's charges as the bill lists them: `energy_charge`, `base_charge`, `delivery_charges`, `credit_or_fee`, `taxes_and_fees`, `total` |
| Average price | $/kWh | the projected cycle cost ÷ its projected kWh, like the EFL's average price |
| Always-on load | W | `previous_watts` (the week before), `change_percent`, `days`: the median of each day's lowest hour over the last 7 complete days |
| Meter reading | kWh | `read_at`: the meter's register at its latest on-demand read |
| Data through (diagnostic) | timestamp | `first_day`, `days`, `days_to_read` |

The cost sensors exist only with prices. The charges listed in the attributes use the plan's current prices; the
cost itself keeps what each day cost when it was read, so the two differ only after a change of prices. The weeks, the cycle and the projection stop at the
latest day Smart Meter Texas has, like your provider's reports; the projection, like theirs, leaves out taxes and
fees you did not put in the rate.

## Unusual use (binary sensor)

On when the latest complete day was unusual for the property, against the typical day of its kind (weekday or
weekend: each hour's average over the 4 weeks before it):

- the day used more than the typical day by the **Alerts** setting's percentage (50 % by default) and by at least
  its kWh (3 by default);
- an hour did, by the percentage and at least its hour kWh (1 by default);
- the always-on load moved up or down by the percentage, and by at least 50 W.

Attributes: `date`, `reasons` (`day`, `hours`, `baseload_up`, `baseload_down`), `kwh`, `typical_kwh`, `high_hours`
(each with `hour`, `kwh`, `typical_kwh`), `compared_days`, `baseload_watts`, `baseload_change_percent`. Unknown
until there are 3 days of the same kind to compare. Smart Meter Texas posts a day about a day later, so it tells
about yesterday.

**Get it on your phone:** [import the blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjcassar%2Fha-smartmetertexas%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fsmartmetertexas%2Funusual_use_notify.yaml), pick the property's *Unusual use* and your phone.

## Repairs

A notice in Settings → Repairs when Smart Meter Texas has posted nothing newer than the **Alerts** setting's days
(3 by default; 0 for never). It goes away by itself when a day comes.

## Button

**Read the meter now** asks the meter for a read (Smart Meter Texas takes a minute or two) and updates *Meter
reading*. Smart Meter Texas allows 2 an hour and 24 a day; the integration keeps them 30 minutes apart and never
asks on its own.

[← Back to the README](../README.md)
