<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# Development

```bash
python -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest --cov
```

The tests use `pytest-homeassistant-custom-component` against a made-up Smart Meter Texas: `tests/conftest.py`
answers its API (`FakeSmt`), with the recorder for the statistics. `tests/js/card.test.mjs` runs the card's
logic, rendering and editor in Node; pytest runs it when Node is installed. Nothing in them is real.

GitHub Actions runs the tests on every push, on the oldest Home Assistant this integration supports and on the
newest, with `hassfest` and the HACS validation.

`tools/demo.html` shows the card on made-up data outside Home Assistant (serve the repository with
`python -m http.server 8798` and open `/tools/demo.html`; `?theme=dark`, `?days=31`). The README's screenshots
come from it. `tools/gen_logo.py` draws the icon and the banners, and writes the card's logo.

## How it works

- `api.py` signs in like the website (`/commonapi/user/authenticate`, a bearer token for 15 minutes, again once on
  a 401) and reads `/api/meter`, `/api/adhoc/intervalsynch` (one day's 15-minute reads: 100 slots, slots 8 to 11
  for the repeated 1 AM when daylight saving time ends; `-A` actual, `-E` estimated),
  `/api/usage/latestodrread` and `/api/ondemandread`. Times are Central.
- `usage.py` keeps each hour's kWh, surplus and cost in `.storage/smartmetertexas.<entry>`, decides which days to
  ask for, and works out the weeks, the cycle and the projection.
- `coordinator.py` reads up to 15 days an hour, newest first, then imports the statistics from the first hour that
  changed (`statistics.py`, external statistics with running sums from the history).
- `tariff.py` prices each hour like the bill (energy with off-peak hours, delivery, monthly charges, taxes) and
  each cycle's credit or minimum fee; `usage.py` settles them on finished cycles and lists the charges.
- `usage.py` also works out the always-on load and the unusual-use check; `binary_sensor.py` shows it, and the
  coordinator raises the Repairs notice when the data stops. `blueprints/` has the notification blueprint.
- `weather.py` reads the outdoor temperature from a sensor's statistics or from Open-Meteo at a zone.
- `websocket.py`: `smartmetertexas/entries` for the editor, `smartmetertexas/subscribe` for the card.
- `frontend.py` serves `frontend/smartmetertexas-card.js` without caching and adds it to every dashboard.

[← Back to the README](../README.md)
