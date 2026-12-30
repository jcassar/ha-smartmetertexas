<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/jcassar/ha-smartmetertexas/main/images/logo_wordmark_dark.png">
  <img alt="Smart Meter Texas Energy for Home Assistant" src="https://raw.githubusercontent.com/jcassar/ha-smartmetertexas/main/images/logo_wordmark.png">
</picture>

# Your Texas meter's hourly use, in Home Assistant ⚡

If your home is on a Texas smart meter (Oncor, CenterPoint, AEP Texas or TNMP), Smart Meter Texas already has every
15 minutes of its use. This brings that history into Home Assistant: hourly statistics for the **Energy dashboard**,
with their cost priced like your bill; the week, the billing cycle so far and where it is heading; and a card with daily
and hourly charts.

Signs in to Smart Meter Texas with your own account. No YAML.

[![Latest release](https://img.shields.io/github/release/jcassar/ha-smartmetertexas.svg)](https://github.com/jcassar/ha-smartmetertexas/releases)
[![Validate](https://github.com/jcassar/ha-smartmetertexas/actions/workflows/validate.yaml/badge.svg)](https://github.com/jcassar/ha-smartmetertexas/actions/workflows/validate.yaml)
[![Tests](https://github.com/jcassar/ha-smartmetertexas/actions/workflows/tests.yaml/badge.svg)](https://github.com/jcassar/ha-smartmetertexas/actions/workflows/tests.yaml)
[![Home Assistant 2026.2 or newer](https://img.shields.io/badge/Home%20Assistant-2026.2%2B-41bdf5.svg)](https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/installation.md)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](https://github.com/jcassar/ha-smartmetertexas/blob/main/LICENSE)

<p align="center">
  <img width="560" alt="The Smart Meter Texas card: the weeks, the billing cycle against last year and its projection, the bill breakdown, the daily use with the outdoor temperature, a day's hours against the typical day, and the last 13 months." src="https://raw.githubusercontent.com/jcassar/ha-smartmetertexas/main/images/screenshot_card.jpg">
</p>
<p align="center"><sub>The Smart Meter Texas card. Every number here is made up.</sub></p>

## Sound familiar?

- Your electric provider emails a weekly usage report, and it is the only place you see your use.
- Home Assistant's own Smart Meter Texas integration shows one meter reading, not the hours behind it.
- The Energy dashboard sits empty for the one meter that really matters: the utility's.

## What you get

**📊 The Energy dashboard, filled in.** Each hour's kWh, imported as long-term statistics from Smart Meter Texas'
15-minute reads, back up to 13 months. Smart Meter Texas posts a day about a day later, and estimated reads become
actual ones after that: the integration reads the last days again and corrects the statistics. Pick
*<your property> consumption* as the grid consumption, and *<your property> cost* as its cost.
[Energy dashboard](https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/entities.md#statistics)

**💲 The cost, like your bill.** Enter your plan as its Electricity Facts Label and your bill list it: the energy
charge (with off-peak hours for free-nights or free-weekends plans), the base charge, the utility's delivery charges,
a bill credit or minimum usage fee, and the taxes and fees. Or just one all-in price per kWh. Each finished billing
cycle gets its credit or fee, the projection counts it, and *Last cycle cost* lists the charges line by line to
check against the bill. New prices count from then on, like a new contract, or for the whole history if you ask.
[Your plan's prices](https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/installation.md#your-plans-prices)

**📅 The week and the billing cycle.** Last week and this week (Sunday to Saturday, like the providers' reports),
the billing cycle so far, and the cycle's projection at this pace, in kWh and dollars.
[Sensors](https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/entities.md)

**🌡️ The weather beside it.** Pick a zone at the property (temperatures from Open-Meteo, free) or an outdoor
temperature sensor: the card draws the temperature over the daily and hourly use, and the cycle sensors count its
heating and cooling degree days, so a high bill and a cold week line up.

**📆 Over time.** This month and last month, the last 13 months side by side, this month and the billing cycle
against the same days last year, and the typical weekday or weekend from the last 4 weeks drawn over any day's
hours, so an odd day stands out.

**🏠 Watch a home you are not at.** *Always-on load* is everything that runs all the time (the fridge, the water
heater, a pump); *Unusual use* turns on when yesterday, one of its hours, or that load is well above the property's
typical day: someone in the house, or the heating stuck on. A notice in Repairs when Smart Meter Texas stops
posting, and a blueprint to get it on your phone.
[![Open the blueprint in your Home Assistant.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjcassar%2Fha-smartmetertexas%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fsmartmetertexas%2Funusual_use_notify.yaml)

**📈 A card.** The weeks, the cycle and the projection; a bar for each day (tap one for its 24 hours); estimated
reads drawn lighter. It comes with the integration, and its visual editor sets everything. Give its dashboard the
icon `smartmetertexas:logo` and the sidebar shows the integration's mark.
[The card](https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/card.md)

**🔌 The meter's register, on demand.** The latest meter reading as a sensor, and a button to ask the meter for a
fresh read (Smart Meter Texas allows two an hour; the integration never asks on its own).

## Safe to try

- **Free and open source.** GPL-3.0 licensed. Nothing is sent anywhere but Smart Meter Texas, and Open-Meteo
  (a zone's coordinates only) if you pick a zone for the temperature.
- **Gentle with Smart Meter Texas.** One reading an hour, a few days at a time, and no on-demand meter reads
  unless you press the button.
- **Private.** Your password stays in Home Assistant. The diagnostics download leaves out the account, the ESI ID,
  the meter number, the property's name and its zone, and has no usage in it.
- **Easy to remove.** Delete the integration, and its device, entities, history and statistics go with it.

> **This is not part of the Home Assistant project, and it is not made by Smart Meter Texas, ERCOT, any utility or
> any retail electric provider.** It is a community project, not made, endorsed or supported by any of them, and
> it comes as-is, without warranty. It uses the same website API as Smart Meter Texas' own web pages, which can
> change without notice. The Smart Meter Texas name is used only to say which service this works with.

## Get it

You need Home Assistant 2026.2 or newer, and a Smart Meter Texas account with your meter on it
(www.smartmetertexas.com, with the ESI ID and meter number from your bill). Your retail electric provider's
account does not work here.

[![Open this repository in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=jcassar&repository=ha-smartmetertexas&category=integration)

1. **Install** Smart Meter Texas Energy from the Marketplace of your Home Assistant, and restart Home Assistant.
2. **Add the integration**: Settings → Devices & services → Add integration → **Smart Meter Texas Energy**. Sign in
   with your Smart Meter Texas user name and password.
3. **Name the property and enter its plan**: a name (the town, or Home), the day of the month your billing cycle
   starts, and your plan's prices (or leave them for later).

Done. The history comes in over the next hours. Then add the **Smart Meter Texas** card to a dashboard, and the
statistics to the Energy dashboard.
[Installation and setup, step by step](https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/installation.md)

## More

- **Something not working?** The [troubleshooting page](https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/troubleshooting.md)
  covers the usual suspects; for the rest, [open an issue](https://github.com/jcassar/ha-smartmetertexas/issues).
- **Documentation:** [the card](https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/card.md),
  [entities and statistics](https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/entities.md),
  [installation](https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/installation.md),
  [troubleshooting](https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/troubleshooting.md).
- **Contributing:** start with the [development guide](https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/development.md).
- **License:** Copyright (C) JP Cassar, Cassar & Son Industries L.L.C. This program is free software: you can
  redistribute it and/or modify it under the terms of the
  [GNU General Public License](https://github.com/jcassar/ha-smartmetertexas/blob/main/LICENSE) as published by the
  Free Software Foundation, either version 3 of the License, or (at your option) any later version. It is
  distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY.
