"""Setting up: the days read, the statistics, the sensors, the button, errors, diagnostics and removal.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest

from homeassistant.components.recorder.statistics import get_last_statistics, statistics_during_period
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.smartmetertexas.const import DOMAIN
from custom_components.smartmetertexas.diagnostics import async_get_config_entry_diagnostics
from custom_components.smartmetertexas.statistics import statistic_ids

from .conftest import ESIID, FakeSmt, make_entry, reads_for

IDS = statistic_ids(ESIID)


async def _stats(hass: HomeAssistant, statistic_id: str) -> list[dict[str, Any]]:
    await async_wait_recording_done(hass)
    rows = await hass.async_add_executor_job(
        statistics_during_period,
        hass,
        datetime(2026, 12, 1, tzinfo=timezone.utc),
        None,
        {statistic_id},
        "hour",
        None,
        {"state", "sum"},
    )
    return rows.get(statistic_id, [])


def entry_of(hass: HomeAssistant) -> Any:
    """The integration's (last added) entry."""
    return hass.config_entries.async_entries(DOMAIN)[-1]


def _state(hass: HomeAssistant, key: str) -> Any:
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{ESIID}_{key}")
    assert entity_id, key
    return hass.states.get(entity_id)


async def test_setup_reads_days_and_imports_statistics(
    hass: HomeAssistant, smt: FakeSmt, setup_integration: MockConfigEntry
) -> None:
    assert setup_integration.state is ConfigEntryState.LOADED
    asked = [b["startDate"] for p, b in smt.calls if p == "/api/adhoc/intervalsynch"]
    assert asked == [f"12/{d}/2026" for d in range(27, 20, -1)]  # newest first, 7 days

    consumption = await _stats(hass, IDS["consumption"])
    assert len(consumption) == 7 * 24
    assert consumption[0]["state"] == 0.5 and round(consumption[-1]["sum"], 3) == 7 * 24.5
    cost = await _stats(hass, IDS["cost"])
    assert round(cost[-1]["sum"], 3) == round(7 * 24.5 * 0.15, 3)
    assert await _stats(hass, IDS["surplus"]) == []

    assert float(_state(hass, "latest_day_energy").state) == 24.5
    assert _state(hass, "latest_day_energy").attributes["date"] == "2026-12-27"
    assert float(_state(hass, "latest_day_cost").state) == round(24.5 * 0.15, 2)
    assert float(_state(hass, "this_week_energy").state) == 24.5
    assert float(_state(hass, "last_week_energy").state) == 24.5 * 6  # the 20th was not read (7 days)
    assert float(_state(hass, "cycle_energy").state) == 24.5 * 7
    cycle = _state(hass, "projected_energy")
    assert float(cycle.state) == round(24.5 * 31, 1)  # the 7 days read set the pace
    assert cycle.attributes["start"] == "2026-12-05" and cycle.attributes["days"] == 31
    assert float(_state(hass, "meter_reading").state) == 34079.25
    through = _state(hass, "data_through")
    assert through.state == "2026-12-28T06:00:00+00:00"
    assert through.attributes["days"] == 7 and through.attributes["days_to_read"] == 0


async def test_later_updates_correct_and_extend(
    hass: HomeAssistant, smt: FakeSmt, setup_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    coordinator = setup_integration.runtime_data.coordinator
    # The 27th had an estimate; the 28th arrives; Smart Meter Texas now has some surplus too.
    smt.days["12/27/2026"] = reads_for(date(2026, 12, 27), estimate_hour=20)
    smt.add_days(date(2026, 12, 28), date(2026, 12, 28))
    smt.surplus["12/28/2026"] = ",".join(["0.1-A"] * 8 + [""] * 92)
    freezer.move_to("2026-12-29 18:00:00+00:00")
    await entry_of(hass).runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.data.summary["latest_day"] == "2026-12-28"
    assert coordinator.data.summary["days"][-2]["estimated"]
    consumption = await _stats(hass, IDS["consumption"])
    assert round(consumption[-1]["sum"], 3) == 8 * 24.5
    surplus = await _stats(hass, IDS["surplus"])
    assert round(surplus[-1]["sum"], 3) == 0.8


async def test_long_backfill_in_steps(hass: HomeAssistant, smt: FakeSmt, freezer: FrozenDateTimeFactory) -> None:
    entry = make_entry(backfill_days=40)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data.coordinator
    assert coordinator.data.fetched_days == 15 and coordinator.data.pending_days == 25
    freezer.tick(timedelta(hours=1, minutes=1))
    await entry_of(hass).runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.data.pending_days == 10
    freezer.tick(timedelta(hours=1, minutes=1))
    await entry_of(hass).runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    # November is not in the made-up Smart Meter Texas: those days, long past, are marked empty for good.
    assert coordinator.data.pending_days == 0
    assert coordinator.history.days["2026-11-20"]["empty"]
    assert coordinator.data.summary["first_day"] == "2026-12-01"


async def test_no_rate_no_cost(hass: HomeAssistant, smt: FakeSmt) -> None:
    entry = make_entry(energy_rate=0)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{ESIID}_cycle_cost") is None
    assert await _stats(hass, IDS["cost"]) == []


async def test_setup_errors(hass: HomeAssistant, smt: FakeSmt) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    smt.password = "changed"
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert any(f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress())

    entry2 = make_entry()
    entry2.add_to_hass(hass)
    smt.password = "made-up-password"
    smt.login_status = 500
    await hass.config_entries.async_setup(entry2.entry_id)
    assert entry2.state is ConfigEntryState.SETUP_RETRY


async def test_update_errors(hass: HomeAssistant, smt: FakeSmt, freezer: FrozenDateTimeFactory) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    smt.fail["/api/adhoc"] = 500
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY

    smt.fail = {"/api/usage": 500}
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED  # no meter read: fine
    coordinator = entry.runtime_data.coordinator
    assert coordinator.data.meter_read is None

    # Days read, then an error part way: the days read so far are kept.
    smt.fail = {}
    smt.days["12/27/2026"] = reads_for(date(2026, 12, 27), estimate_hour=1)
    freezer.tick(timedelta(hours=7))
    smt.fail = {"/api/usage": 401}
    await entry_of(hass).runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert any(f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress())


async def test_update_auth_error_on_days(hass: HomeAssistant, smt: FakeSmt, setup_integration: MockConfigEntry, freezer: FrozenDateTimeFactory) -> None:
    smt.fail = {"/api/adhoc": 401}
    freezer.tick(timedelta(hours=7))
    await entry_of(hass).runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert any(f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress())


async def test_partial_update(hass: HomeAssistant, smt: FakeSmt, setup_integration: MockConfigEntry, freezer: FrozenDateTimeFactory) -> None:
    """The first day reads, the next fails: the first is kept, no error."""
    coordinator = setup_integration.runtime_data.coordinator
    smt.add_days(date(2026, 12, 28), date(2026, 12, 28))
    freezer.move_to("2026-12-29 18:00:00+00:00")
    calls = {"n": 0}
    original = smt.answer

    def flaky(path: str, body: Any, auth: Any) -> Any:
        if path == "/api/adhoc/intervalsynch":
            calls["n"] += 1
            if calls["n"] > 1:
                return 500, {}
        return original(path, body, auth)

    smt.answer = flaky
    await entry_of(hass).runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success
    assert coordinator.data.summary["latest_day"] == "2026-12-28" and coordinator.data.fetched_days == 1


async def test_button(hass: HomeAssistant, smt: FakeSmt, setup_integration: MockConfigEntry, freezer: FrozenDateTimeFactory) -> None:
    entity_id = er.async_get(hass).async_get_entity_id("button", DOMAIN, f"{ESIID}_read_meter")
    await hass.services.async_call("button", "press", {"entity_id": entity_id}, blocking=True)
    assert float(_state(hass, "meter_reading").state) == 34081.5
    with pytest.raises(HomeAssistantError, match="30 minutes"):
        await hass.services.async_call("button", "press", {"entity_id": entity_id}, blocking=True)
    coordinator = setup_integration.runtime_data.coordinator
    coordinator.reading_meter = True
    with pytest.raises(HomeAssistantError, match="in progress"):
        await hass.services.async_call("button", "press", {"entity_id": entity_id}, blocking=True)
    coordinator.reading_meter = False
    freezer.tick(timedelta(minutes=31))
    smt.odr_after = {"odrstatus": "FAILED", "odrread": "", "odrdate": ""}
    with pytest.raises(HomeAssistantError, match="could not be read"):
        await hass.services.async_call("button", "press", {"entity_id": entity_id}, blocking=True)
    freezer.tick(timedelta(minutes=31))
    smt.fail = {"/api/ondemandread": 401}
    with pytest.raises(HomeAssistantError, match="refused"):
        await hass.services.async_call("button", "press", {"entity_id": entity_id}, blocking=True)


async def test_diagnostics_and_removal(hass: HomeAssistant, smt: FakeSmt, setup_integration: MockConfigEntry) -> None:
    diag = await async_get_config_entry_diagnostics(hass, setup_integration)
    assert diag["entry"]["password"] == "**REDACTED**" and diag["entry"]["esiid"] == "**REDACTED**"
    assert diag["history"]["days_read"] == 7 and diag["history"]["hours"] == 168
    assert ESIID not in str(diag)

    assert await hass.config_entries.async_remove(setup_integration.entry_id)
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)
    last = await hass.async_add_executor_job(get_last_statistics, hass, 1, IDS["consumption"], True, {"sum"})
    assert last == {}
