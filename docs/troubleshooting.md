<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# Troubleshooting

**"Smart Meter Texas refused the user name or password."** Sign in on www.smartmetertexas.com with the same
account. Your electric provider's account is a different one. Smart Meter Texas asks for a new password now and
then; after a change, Home Assistant asks for it (Settings → Devices & services → *Reconfigure* or the repair
notice).

**"Refusing sign-ins for now."** Too many sign-ins in a short time trip Smart Meter Texas' brute-force protection.
Wait an hour and try again.

**"This account has no meter."** Add your meter on www.smartmetertexas.com first (*My meters*), with the ESI ID and
meter number from your bill.

**No usage yet, or yesterday is missing.** Smart Meter Texas gets each day from the utility the next day, sometimes
later; the integration asks again every 2 hours. Days long before your account or your meter never come; they are
asked once.

**The latest day is lighter in the chart.** Some of its reads are estimated by the utility. They are read again
until the day is 10 days old, and the statistics are corrected.

**"Cannot connect to host www.smartmetertexas.com" with a DNS timeout.** Some routers and DNS filters (Pi-hole,
AdGuard) answer in a way Home Assistant's resolver rejects. Point Home Assistant at another DNS server (Settings →
System → Network), or allow www.smartmetertexas.com in the filter.

**"Answered in a way this integration does not know."** Smart Meter Texas changed its website. Open an issue with
the diagnostics download (Settings → Devices & services → the integration → ⋮ → *Download diagnostics*): it has no
account, ESI ID or usage in it.

**The read button says "less than 30 minutes ago."** Smart Meter Texas allows 2 meter reads an hour and 24 a day.

**Debug logs:**

```yaml
logger:
  logs:
    custom_components.smartmetertexas: debug
```

[← Back to the README](../README.md)
