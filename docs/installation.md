<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# Installation and setup

## Before you start

- **Home Assistant 2026.2 or newer**, with the recorder (it is on unless you turned it off).
- **A Smart Meter Texas account with your meter on it.** On www.smartmetertexas.com, create a residential account
  and add your meter with the ESI ID and meter number printed on your electric bill. Smart Meter Texas covers the
  Oncor, CenterPoint, AEP Texas Central, AEP Texas North and TNMP areas; city utilities and electric cooperatives
  are not on it.
- **Your plan's prices** (optional): your plan's Electricity Facts Label (EFL, on your provider's website) and a
  recent bill. See [your plan's prices](#your-plans-prices).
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
2. **The meter and its plan.** When the account has several meters, pick one (add the integration again for the
   others). Then:
   - **Property name**: names the device, the sensors and the statistics, for example the town the property is in.
   - **Billing cycle starts on day**: 1 to 31 (the month's last day for shorter months).
   - **Your plan**, in sections: see [your plan's prices](#your-plans-prices). All 0: no cost.
   - **History to read**: 7 to 395 days. The integration reads 15 days an hour, newest first, so 90 days take
     about 6 hours and 13 months about a day.

The first days show up within a minute.

## The Energy dashboard

Settings → Dashboards → **Energy** → Electricity grid → **Add consumption**: pick *<property> consumption*, and for
the cost *Use an entity tracking the total costs* → *<property> cost*. With solar, add *<property> surplus to grid*
as the return to grid.

Home Assistant has one Energy dashboard: if it already shows another home, put this meter on a dashboard of its own
with the card and a statistics graph instead.

## Your plan's prices

Texas bills add up the same parts; every number is on your plan's EFL or your bill, and anything your plan does not
have stays at 0.

| Section | Field | Where to find it |
|---|---|---|
| Your plan | Energy charge | EFL: the energy charge, per kWh. Only an all-in price? Put it here (a week's cost ÷ its kWh on a weekly report) and leave the rest at 0 |
| | Base charge | EFL: the base or monthly charge |
| | Taxes and fees | Bill: the taxes and fees (gross receipts reimbursement, PUC assessment, sales tax where it applies) ÷ the charges above them, as a % |
| Utility delivery charges | Per kWh | Bill or EFL: the utility's (TDU's) delivery charges per kWh, added up |
| | Per month | Bill or EFL: the utility's monthly customer and metering charges |
| Off-peak hours | Off-peak energy charge, from, until, weekends | Free-nights or free-weekends plans: the energy charge in those hours (0 when free); hours 0 to 23, which may run past midnight. Delivery still counts |
| Bill credit and minimum usage fee | Credit, from; fee, below | EFL: a credit for a cycle of at least so many kWh, or a fee for a cycle under so many |

Hourly costs include delivery and taxes, so the Energy dashboard's cost is close to the bill. A credit or a fee is
settled when a cycle has all its days (on its last hour), and the projection counts it from the projected kWh. The
cycle's days follow the cycle's first day; the utility's real read dates move a day or two, so a cycle can differ
from the bill by a day.

## Outdoor temperature

Optional, in the **Outdoor temperature** section:

- **Zone (Open-Meteo)**: a zone at the property (Settings → Areas, labels & zones → Zones; make one if the property
  is not home). The integration reads Open-Meteo's hourly temperatures for its location every 6 hours, back about
  10 weeks; only the zone's latitude and longitude are sent, and no key or account is needed.
- **Outdoor temperature sensor**: a temperature sensor at the property, used instead of the zone; its long-term
  statistics give each hour's mean.

The card draws it over its charts, and the cycle sensors get the heating and cooling degree days (base 65 °F).

## Alerts

The **Alerts** section sets how far above the typical day a day, an hour or the always-on load must go for
*Unusual use* to turn on, and after how many days without new data Repairs shows a notice. See
[unusual use](entities.md#unusual-use-binary-sensor).

## Change the plan or the cycle

The integration's **Configure** button: the cycle's first day, the history's length and the plan. New prices count
from the days read from then on, like a new contract. Tick **Apply the prices to the whole history** to price every
day again and work out every cycle's credit or fee again; the cost statistics are rewritten.

**Reconfigure** changes the property's name or the account (the account must still have the meter). A new
password after a change on Smart Meter Texas: Home Assistant asks for it on its own.

[← Back to the README](../README.md)
