"""The card's websocket commands and its file, served without caching; its JavaScript, run with Node when installed.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Any
from unittest.mock import patch

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.smartmetertexas.const import CARD_URL
from custom_components.smartmetertexas.frontend import async_register_frontend

from .conftest import NAME, FakeSmt

SCRIPT = Path(__file__).parent / "js" / "card.test.mjs"


async def test_entries_and_subscribe(hass: HomeAssistant, hass_ws_client: Any, setup_integration: MockConfigEntry, smt: FakeSmt) -> None:
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "smartmetertexas/entries"})
    msg = await client.receive_json()
    assert msg["result"] == {"entries": [{"entry_id": setup_integration.entry_id, "title": NAME}]}

    await client.send_json_auto_id({"type": "smartmetertexas/subscribe", "entry": NAME})
    msg = await client.receive_json()
    assert msg["success"]
    msg = await client.receive_json()
    data = msg["event"]
    assert data["title"] == NAME and data["currency"] == hass.config.currency and data["priced"]
    assert data["latest_day"] == "2026-12-27" and len(data["days"]) == 62
    assert data["meter_reading"] == 34079.25 and data["available"]
    assert data["cycle"]["days"] == 31

    # A new reading is sent again.
    await setup_integration.runtime_data.coordinator.async_refresh()
    msg = await client.receive_json()
    assert msg["event"]["latest_day"] == "2026-12-27"

    await client.send_json_auto_id({"type": "smartmetertexas/subscribe", "entry": "nope"})
    msg = await client.receive_json()
    assert msg["error"]["code"] == "not_found"
    await client.send_json_auto_id({"type": "smartmetertexas/subscribe"})
    msg = await client.receive_json()
    assert msg["success"]


async def test_card_file(hass: HomeAssistant, hass_client: Any, setup_integration: MockConfigEntry) -> None:
    assert await async_setup_component(hass, "http", {})
    with patch("homeassistant.components.frontend.add_extra_js_url") as add:
        hass.config.components.add("frontend")
        await async_register_frontend(hass)
    assert add.call_args[0][1].startswith(f"{CARD_URL}?v=")
    client = await hass_client()
    resp = await client.get(CARD_URL)
    assert resp.status == 200 and resp.headers["Cache-Control"] == "no-cache"
    body = await resp.text()
    assert "smartmetertexas-card" in body and 'SMT_LOGO_PATH = "M' in body
    resp = await client.get(CARD_URL, headers={"If-None-Match": resp.headers["ETag"]})
    assert resp.status == 304


async def test_no_frontend(hass: HomeAssistant) -> None:
    with patch.object(hass, "http", None):
        await async_register_frontend(hass)  # no web server: nothing to register, no error


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_card_javascript() -> None:
    result = subprocess.run(["node", str(SCRIPT)], capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
