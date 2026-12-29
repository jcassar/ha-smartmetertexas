"""Fixtures: a made-up Smart Meter Texas answering its API on a mocked HTTP session, and the recorder.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from datetime import date
import re
from typing import Any
from unittest.mock import patch

import pytest

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME

try:  # The newest test harness patches habluetooth.util.recover_adapter, which newer habluetooth releases dropped.
    import habluetooth.util as _habluetooth_util

    if not hasattr(_habluetooth_util, "recover_adapter"):  # pragma: no cover
        async def _recover_adapter(*args: Any, **kwargs: Any) -> bool:
            return False

        _habluetooth_util.recover_adapter = _recover_adapter
except ImportError:  # pragma: no cover
    pass
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.smartmetertexas.const import (
    CONF_BACKFILL_DAYS,
    CONF_BASE_CHARGE,
    CONF_CYCLE_DAY,
    CONF_ENERGY_RATE,
    CONF_ESIID,
    CONF_METER,
    CONF_NAME,
    DOMAIN,
)

USERNAME = "someone"
PASSWORD = "made-up-password"
ESIID = "10000000000000001"
ESIID_2 = "10000000000000002"
METER = "123456789LG"
NAME = "Lakeside"
NOW = "2026-12-28 18:00:00+00:00"  # noon in Texas; Smart Meter Texas has every day up to the 27th


def hour_kwh(hour: int) -> float:
    """A made-up day: 0.5 kWh an hour at night, 1 kWh in the day, 2 kWh in the evening."""
    return 2.0 if 17 <= hour <= 21 else 1.0 if 7 <= hour <= 16 else 0.5


def reads_for(day: date, *, estimate_hour: int | None = None, missing_hour: int | None = None) -> str:
    """A day's 100 slots as Smart Meter Texas sends them (slots 8 to 11 blank: the clocks did not change)."""
    slots: list[str] = []
    for slot in range(100):
        if 8 <= slot <= 11:
            slots.append("")
            continue
        minutes = slot * 15 if slot < 8 else (slot - 4) * 15
        hour = minutes // 60
        if hour > 23 or hour == missing_hour:
            slots.append("")
            continue
        flag = "E" if hour == estimate_hour else "A"
        slots.append(f"{hour_kwh(hour) / 4:.3f}-{flag}")
    return ",".join(slots)


class FakeSmt:
    """The API, by path. Tests change its days, or set fail = {path: status}."""

    def __init__(self) -> None:
        self.password = PASSWORD
        self.meters = [{"esiid": ESIID, "meterNumber": METER, "address": "1 MADE UP ST  NOWHERE TX 70000"}]
        self.days: dict[str, str] = {}  # "MM/DD/YYYY" -> RD; days not in it answer "no data"
        self.surplus: dict[str, str] = {}
        self.fail: dict[str, int] = {}
        self.login_status: int | None = None
        self.expire_next = False
        self.logins = 0
        self.calls: list[tuple[str, Any]] = []
        self.odr = {"odrstatus": "COMPLETED", "odrread": "34079.250", "odrdate": "12/28/2026 08:00:00"}
        self.odr_after = {"odrstatus": "COMPLETED", "odrread": "34081.500", "odrdate": "12/28/2026 12:01:00"}
        self.odr_pending = 0

    def add_days(self, first: date, last: date, **kw: Any) -> None:
        d = first
        while d <= last:
            self.days[d.strftime("%m/%d/%Y")] = reads_for(d, **kw)
            d = date.fromordinal(d.toordinal() + 1)

    def answer(self, path: str, body: Any, auth: str | None) -> tuple[int, Any]:
        self.calls.append((path, body))
        if path == "/commonapi/user/authenticate":
            self.logins += 1
            if self.login_status:
                return self.login_status, {"errormessage": "ERR"}
            if body.get("username") != USERNAME or body.get("password") != self.password:
                return 400, {"errormessage": "ERR-USR-INVALIDPASSWORDERROR"}
            return 200, {"token": f"tok{self.logins}"}
        if not auth or not auth.startswith("Bearer tok"):
            return 401, {"message": "Invalid Token"}
        if self.expire_next:
            self.expire_next = False
            return 401, {"message": "Invalid Token"}
        for prefix, status in self.fail.items():
            if path.startswith(prefix):
                return status, {"errormessage": "Boom"}
        if path == "/api/meter":
            return 200, {"data": self.meters}
        if path == "/api/adhoc/intervalsynch":
            stamp = body["startDate"]
            rows = []
            if stamp in self.days:
                rows.append({"DT": stamp, "RT": "C", "RD": self.days[stamp]})
            if stamp in self.surplus:
                rows.append({"DT": stamp, "RT": "G", "RD": self.surplus[stamp]})
            if not rows:
                return 200, {"data": {"energyData": [], "errorMessage": "No Energy Data received from the respective TDSP"}}
            return 200, {"data": {"energyData": rows, "errorMessage": ""}}
        if path == "/api/usage/latestodrread":
            if self.odr_pending:
                self.odr_pending -= 1
                return 200, {"data": {**self.odr, "odrstatus": "PENDING"}}
            return 200, {"data": self.odr}
        if path == "/api/ondemandread":
            self.odr = self.odr_after
            return 200, {"data": {"statusCode": "0"}}
        return 404, {"errormessage": "Not found"}  # pragma: no cover


@pytest.fixture
def smt(aioclient_mock: AiohttpClientMocker) -> FakeSmt:
    """The made-up Smart Meter Texas, with every day of December up to the 27th."""
    fake = FakeSmt()
    fake.add_days(date(2026, 12, 1), date(2026, 12, 27))

    async def answer(method: str, url: Any, data: Any) -> AiohttpClientMockResponse:
        headers = aioclient_mock.mock_calls[-1][3] or {}
        status, body = fake.answer(url.path, data, headers.get("Authorization"))
        return AiohttpClientMockResponse(method, url, status=status, json=body)

    aioclient_mock.post(re.compile(r"^https://www\.smartmetertexas\.com/"), side_effect=answer)
    return fake


@pytest.fixture(autouse=True)
def clock(freezer: Any) -> None:
    """Now is NOW."""
    freezer.move_to(NOW)


@pytest.fixture(autouse=True)
def no_pause() -> Any:
    """No pause between two days' requests, nor between two checks of a meter read."""
    with patch("custom_components.smartmetertexas.coordinator.REQUEST_PAUSE", 0), patch(
        "custom_components.smartmetertexas.coordinator.ODR_POLL", 0
    ):
        yield


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock: Any, enable_custom_integrations: Any) -> None:
    """The recorder (the integration needs it for its statistics; it must start before Home Assistant), and Home
    Assistant loading the integration from custom_components."""
    return


def make_entry(**options: Any) -> MockConfigEntry:
    """A meter set up with a rate, the cycle on the 5th, and 7 days of history (read in one update)."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=NAME,
        data={CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD, CONF_ESIID: ESIID, CONF_METER: METER, CONF_NAME: NAME},
        options={CONF_ENERGY_RATE: 0.15, CONF_BASE_CHARGE: 0.0, CONF_CYCLE_DAY: 5, CONF_BACKFILL_DAYS: 7, **options},
        unique_id=ESIID,
    )


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """The meter's entry."""
    return make_entry()


@pytest.fixture
async def setup_integration(hass: HomeAssistant, smt: FakeSmt, config_entry: MockConfigEntry) -> MockConfigEntry:
    """The meter, set up and loaded."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
