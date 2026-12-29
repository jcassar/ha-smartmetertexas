<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# Entities and statistics

Each meter is a device named after the property. Days are Smart Meter Texas' days, in Central time.

## Statistics

| Statistic | Unit | What it is |
|---|---|---|
| `smartmetertexas:<ESI ID>_consumption` (*<property> consumption*) | kWh | Each hour's use, from the 15-minute reads |
| `smartmetertexas:<ESI ID>_cost` (*<property> cost*) | your currency | Each hour's kWh × the rate, plus the day's share of the base charge on its first hour. Only with a rate |
| `smartmetertexas:<ESI ID>_surplus` (*<property> surplus to grid*) | kWh | Energy sent to the grid, when the meter records any |

They are external statistics: the Energy dashboard and statistics graphs read them, with no sensor behind them.
Each day is imported when Smart Meter Texas posts it (about a day late), and again when it changes: the last 3
days are read again every 6 hours, and a day with estimated or missing reads is read again until it is 10 days
old. Deleting the integration deletes them.

## Sensors

| Sensor | Unit | Attributes |
|---|---|---|
| Latest day energy, Latest day cost | kWh, $ | `date`, `complete` (every 15 minutes in) |
| This week energy, This week cost | kWh, $ | `start` (the Sunday), `end` (the latest day) |
| Last week energy, Last week cost | kWh, $ | `start`, `end` |
| Billing cycle energy, Billing cycle cost | kWh, $ | `start`, `end`, `days`, `days_elapsed`, `days_with_data` |
| Projected cycle energy, Projected cycle cost | kWh, $ | the cycle's: the cycle so far ÷ the days elapsed × the cycle's days |
| Meter reading | kWh | `read_at`: the meter's register at its latest on-demand read |
| Data through (diagnostic) | timestamp | `first_day`, `days`, `days_to_read` |

The cost sensors exist only with a rate or a base charge. The weeks, the cycle and the projection stop at the
latest day Smart Meter Texas has, like your provider's reports; the projection, like theirs, leaves out taxes and
fees you did not put in the rate.

## Button

**Read the meter now** asks the meter for a read (Smart Meter Texas takes a minute or two) and updates *Meter
reading*. Smart Meter Texas allows 2 an hour and 24 a day; the integration keeps them 30 minutes apart and never
asks on its own.

[← Back to the README](../README.md)
