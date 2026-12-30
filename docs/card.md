<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# The card

The **Smart Meter Texas** card comes with the integration: no resource to add. Edit a dashboard → **Add card** →
*Smart Meter Texas*. Its visual editor sets everything.

<p align="center">
  <img width="520" alt="The Smart Meter Texas card in a dark theme: the weeks, the billing cycle and its projection, the daily chart and a day's hours." src="https://raw.githubusercontent.com/jcassar/ha-smartmetertexas/main/images/screenshot_card_dark.jpg">
</p>

- **Last week, This week**: Sunday to Saturday, in kWh and dollars; this week shows how it compares with last
  week once it is complete.
- **Billing cycle, Projected**: the cycle so far (day *n* of *N*) and where it ends at this pace, with the credit or
  minimum fee it would get and the average price per kWh. Below them, the cycle's charges as the bill will list them,
  and how many kWh are left to the credit.
- **Daily use**: a bar per day; estimated reads are lighter. Tap a day for its 24 hours below. With an outdoor
  temperature (a zone or a sensor in the integration's settings), an orange line shows each day's average, and each
  hour's below, on the scale at the right.
- **The hours** of the day picked, with the typical weekday or weekend (each hour's average over the last 4 weeks)
  as a dashed line.
- **Months**: the last 13 calendar months (this one lighter while it runs), and this month against the same days
  of last month and of last year. The billing cycle's tile says how it compares with the same days last year.
- **Unusual use**: a warning under the title when the latest complete day was unusual, with what was high.
- The footer: how recent the data is, the meter's latest reading, the always-on load, and how much history is still being read.

## Options

```yaml
type: custom:smartmetertexas-card
entry: Lakeside      # optional: the meter (its name or config entry ID), when there are several
title: Lakeside      # optional: the meter's name when left out; "" for no title
days: 14             # optional: days in the daily chart, 7 to 62
show_summary: true   # optional: the weeks, the cycle and the projection
show_daily: true     # optional: the daily chart
show_hourly: true    # optional: the hours of the day picked in the daily chart
show_cost: true      # optional: the costs (when the integration has prices)
show_temperature: true # optional: the outdoor temperature (when the integration has one)
show_typical: true   # optional: the typical weekday or weekend over the hours
show_months: true    # optional: the last 13 months
show_alerts: true    # optional: the unusual-use warning
```

## A dashboard of its own

Settings → Dashboards → **Add dashboard** → *New dashboard from scratch*, with the icon `smartmetertexas:logo` for
the integration's mark in the sidebar. Add the card in a *Panel* view, or beside a statistics graph of
*<property> consumption*.

The colors follow the theme; `--smt-bar-color`, `--smt-selected-color` and `--smt-temperature-color` change them
from a theme.

[← Back to the README](../README.md)
