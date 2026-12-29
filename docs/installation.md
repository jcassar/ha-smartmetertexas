<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# Installation and setup

## Before you start

- **Home Assistant 2026.2 or newer**, with the recorder (it is on unless you turned it off).
- **A Smart Meter Texas account with your meter on it.** On www.smartmetertexas.com, create a residential account
  and add your meter with the ESI ID and meter number printed on your electric bill. Smart Meter Texas covers the
  Oncor, CenterPoint, AEP Texas Central, AEP Texas North and TNMP areas; city utilities and electric cooperatives
  are not on it.
- **Your rate** (optional): your all-in price per kWh. On your provider's weekly usage report, divide the week's
  cost by its kWh; on a bill, divide the energy charges by the kWh. Add a fixed monthly charge separately if you
  have one.
- **Your billing cycle's first day**: the first day of the service period on your bill.

## Install

[![Open this repository in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=jcassar&repository=ha-smartmetertexas&category=integration)

1. In Home Assistant, open the **Marketplace**, add `https://github.com/jcassar/ha-smartmetertexas` as a custom
   repository (type *Integration*) if it is not listed, and download **Smart Meter Texas Energy**.
2. Restart Home Assistant.

Manually: copy `custom_components/smartmetertexas` into your configuration's `custom_components` folder, and
restart.

## Set up

Settings → Devices & services → **Add integration** → **Smart Meter Texas Energy**.

1. **Sign in** with your Smart Meter Texas user name and password.
2. **The meter and its rate.** When the account has several meters, pick one (add the integration again for the
   others). Then:
   - **Property name**: names the device, the sensors and the statistics, for example the town the property is in.
   - **Energy rate**: your price per kWh; 0 for no cost.
   - **Base charge**: a fixed monthly charge, spread over the days; 0 for none.
   - **Billing cycle starts on day**: 1 to 31 (the month's last day for shorter months).
   - **History to read**: 7 to 395 days. The integration reads 15 days an hour, newest first, so 90 days take
     about 6 hours and 13 months about a day.

The first days show up within a minute.

## The Energy dashboard

Settings → Dashboards → **Energy** → Electricity grid → **Add consumption**: pick *<property> consumption*, and for
the cost *Use an entity tracking the total costs* → *<property> cost*. With solar, add *<property> surplus to grid*
as the return to grid.

Home Assistant has one Energy dashboard: if it already shows another home, put this meter on a dashboard of its own
with the card and a statistics graph instead.

## Change the rate or the cycle

The integration's **Configure** button: the rate, the base charge, the cycle's first day and the history's length.
A new rate counts from the days read from then on. Tick **Apply the rate to the whole history** to price every day
again; the cost statistics are rewritten.

**Reconfigure** changes the property's name or the account (the account must still have the meter). A new
password after a change on Smart Meter Texas: Home Assistant asks for it on its own.

[← Back to the README](../README.md)
