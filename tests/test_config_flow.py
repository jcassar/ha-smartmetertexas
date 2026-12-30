"""The config flow: the account, the meter and its rate; sign in again; reconfigure; the options.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.smartmetertexas.const import (
    CONF_BACKFILL_DAYS,
    CONF_BASE_CHARGE,
    CONF_CYCLE_DAY,
    CONF_DELIVERY_CHARGE,
    CONF_DELIVERY_RATE,
    CONF_ENERGY_RATE,
    CONF_OFFPEAK_START,
    CONF_OFFPEAK_WEEKENDS,
    CONF_TAX_PERCENT,
    CONF_ESIID,
    CONF_METER,
    CONF_NAME,
    CONF_REPRICE,
    DOMAIN,
)

from .conftest import ESIID, ESIID_2, METER, NAME, PASSWORD, USERNAME, FakeSmt

RATES = {
    CONF_CYCLE_DAY: 5,
    CONF_BACKFILL_DAYS: 7,
    "plan": {CONF_ENERGY_RATE: 0.143, CONF_BASE_CHARGE: 0, CONF_TAX_PERCENT: 0},
    "delivery": {},
    "off_peak": {},
    "usage": {},
    "weather": {},
    "alerts": {},
}


async def _start(hass: HomeAssistant) -> dict:
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})


async def test_full_flow(hass: HomeAssistant, smt: FakeSmt) -> None:
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: f" {USERNAME} ", CONF_PASSWORD: PASSWORD}
    )
    assert result["step_id"] == "meter"
    assert CONF_ESIID not in result["data_schema"].schema  # one meter: nothing to pick
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NAME: "  ", **RATES})
    assert result["errors"] == {CONF_NAME: "name_required"}
    with patch("custom_components.smartmetertexas.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NAME: NAME, **RATES})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == NAME
    assert result["data"] == {
        CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD, CONF_ESIID: ESIID, CONF_METER: METER, CONF_NAME: NAME
    }
    assert result["options"][CONF_ENERGY_RATE] == 0.143 and result["options"][CONF_CYCLE_DAY] == 5
    assert "plan" not in result["options"] and len(result["options"]) == 19  # flat: 2 + the plan's 13 + 4 alerts
    assert result["result"].unique_id == ESIID

    # The only meter is set up: nothing left.
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"


async def test_two_meters(hass: HomeAssistant, smt: FakeSmt) -> None:
    smt.meters.append({"esiid": ESIID_2, "meterNumber": "", "address": "2 MADE UP ST"})
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD})
    assert CONF_ESIID in result["data_schema"].schema
    with patch("custom_components.smartmetertexas.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_ESIID: ESIID_2, CONF_NAME: "Farm", **RATES})
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["data"][CONF_ESIID] == ESIID_2


@pytest.mark.parametrize(
    ("setup", "error"),
    [
        ({"password": "wrong"}, "invalid_auth"),
        ({"login_status": 403}, "rate_limited"),
        ({"fail": {"/api/meter": 500}}, "unexpected_answer"),
        ({"meters": []}, "no_meters"),
    ],
)
async def test_flow_errors(hass: HomeAssistant, smt: FakeSmt, setup: dict, error: str) -> None:
    for key, value in setup.items():
        setattr(smt, key, value)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD})
    assert result["errors"] == {"base": error}


async def test_flow_empty_connection_and_unknown(hass: HomeAssistant, smt: FakeSmt) -> None:
    from custom_components.smartmetertexas.api import SmtConnectionError

    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_USERNAME: " ", CONF_PASSWORD: "x"})
    assert result["errors"] == {"base": "invalid_auth"}
    with patch("custom_components.smartmetertexas.config_flow.SmtClient.async_login", side_effect=SmtConnectionError):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD})
    assert result["errors"] == {"base": "cannot_connect"}
    with patch("custom_components.smartmetertexas.config_flow.SmtClient.async_login", side_effect=RuntimeError):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD})
    assert result["errors"] == {"base": "unknown"}


async def test_reauth(hass: HomeAssistant, smt: FakeSmt, config_entry: MockConfigEntry) -> None:
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "wrong"})
    assert result["errors"] == {"base": "invalid_auth"}
    smt.password = "new-password"
    with patch("custom_components.smartmetertexas.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "new-password"})
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_PASSWORD] == "new-password"

    smt.meters = [{"esiid": ESIID_2, "meterNumber": "", "address": ""}]
    result = await config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "new-password"})
    assert result["reason"] == "meter_gone"


async def test_reconfigure(hass: HomeAssistant, smt: FakeSmt, config_entry: MockConfigEntry) -> None:
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "", CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD}
    )
    assert result["errors"] == {CONF_NAME: "name_required"}
    with patch("custom_components.smartmetertexas.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_NAME: "Bay house", CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD}
        )
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.title == "Bay house" and config_entry.data[CONF_NAME] == "Bay house"

    smt.meters = []
    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "x", CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD}
    )
    assert result["errors"] == {"base": "no_meters"}
    smt.meters = [{"esiid": ESIID_2, "meterNumber": "", "address": ""}]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "x", CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD}
    )
    assert result["reason"] == "meter_gone"


async def test_options(hass: HomeAssistant, smt: FakeSmt, setup_integration: MockConfigEntry) -> None:
    entry = setup_integration
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert CONF_REPRICE in result["data_schema"].schema
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_CYCLE_DAY: 10,
            CONF_BACKFILL_DAYS: 7,
            "plan": {CONF_ENERGY_RATE: 0.2, CONF_BASE_CHARGE: 9.95, CONF_TAX_PERCENT: 0},
            "delivery": {CONF_DELIVERY_RATE: 0.05, CONF_DELIVERY_CHARGE: 4.9},
            "off_peak": {},
            "usage": {},
            "weather": {"weather_zone": "zone.home"},
            "alerts": {"alert_percent": 80, "alert_day_kwh": 5, "alert_hour_kwh": 1.5, "stale_days": 4},
            CONF_REPRICE: True,
        },
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_ENERGY_RATE] == 0.2 and entry.options[CONF_DELIVERY_CHARGE] == 4.9
    assert entry.options[CONF_OFFPEAK_START] == 0 and entry.options[CONF_OFFPEAK_WEEKENDS] is False
    assert CONF_REPRICE not in entry.options and entry.options["weather_zone"] == "zone.home"
    assert "temperature_entity" not in entry.options
    assert entry.options["alert_percent"] == 80 and entry.options["stale_days"] == 4
    assert entry.runtime_data.coordinator.alerts.day_kwh == 5
    coordinator = entry.runtime_data.coordinator
    assert coordinator.tariff.energy_rate == 0.2
    # Repriced: every day already read costs the new prices, with the monthly charges' daily shares.
    assert coordinator.data.summary["latest_day_cost"] == round(24.5 * 0.25 + (9.95 + 4.9) / 31, 2)

    # The same options with the reprice box: a reload of its own.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        await hass.config_entries.options.async_configure(
            result["flow_id"], {**_sectioned(entry.options), CONF_REPRICE: True}
        )
    reload.assert_called_once_with(entry.entry_id)


def _sectioned(options: dict) -> dict:
    """Kept options as the form sends them: the plan's fields in their sections."""
    from custom_components.smartmetertexas.config_flow import SECTIONS

    weather = ("weather_zone", "temperature_entity")
    alerts = ("alert_percent", "alert_day_kwh", "alert_hour_kwh", "stale_days")
    out = {
        k: v for k, v in options.items()
        if k not in weather + alerts and not any(k in keys for _, _, keys in SECTIONS)
    }
    for name, _, keys in SECTIONS:
        out[name] = {k: options[k] for k in keys if k in options}
    out["weather"] = {k: options[k] for k in weather if k in options}
    out["alerts"] = {k: options[k] for k in alerts if k in options}
    return out
