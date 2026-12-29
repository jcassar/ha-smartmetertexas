"""The client: reading the 15-minute slots (daylight saving time days too), signing in again, and errors.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from datetime import date, datetime, timezone

import aiohttp
import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.smartmetertexas.api import (
    SmtAuthError,
    SmtClient,
    SmtConnectionError,
    SmtError,
    SmtRateLimitError,
    day_range,
    parse_intervals,
    parse_odr_time,
)

from .conftest import ESIID, METER, PASSWORD, USERNAME, FakeSmt, reads_for


def test_parse_a_normal_day() -> None:
    intervals = parse_intervals(date(2026, 12, 27), reads_for(date(2026, 12, 27), estimate_hour=3))
    assert len(intervals) == 96
    # Midnight Central (CST, UTC-6) is 06:00 UTC.
    assert intervals[0].start == datetime(2026, 12, 27, 6, 0, tzinfo=timezone.utc)
    assert intervals[-1].start == datetime(2026, 12, 28, 5, 45, tzinfo=timezone.utc)
    assert round(sum(i.kwh for i in intervals), 3) == 24.5
    assert sum(i.estimated for i in intervals) == 4


def test_parse_the_day_the_clocks_go_back() -> None:
    """November 1, 2026: 1 AM comes twice; slots 8 to 11 hold the second one (CST)."""
    slots = ["0.25-A"] * 100
    intervals = parse_intervals(date(2026, 11, 1), ",".join(slots))
    assert len(intervals) == 100
    first_one_am = intervals[4].start  # 1:00 CDT = 06:00 UTC
    second_one_am = intervals[8].start  # 1:00 CST = 07:00 UTC
    assert first_one_am == datetime(2026, 11, 1, 6, 0, tzinfo=timezone.utc)
    assert second_one_am == datetime(2026, 11, 1, 7, 0, tzinfo=timezone.utc)
    assert len({i.start for i in intervals}) == 100


def test_parse_the_day_the_clocks_go_forward() -> None:
    """March 8, 2026: 2 AM does not exist; a read in its slots is dropped, blanks and junk are skipped."""
    slots = ["0.25-A"] * 100
    slots[8:12] = [""] * 4
    slots[20] = "junk-A"
    intervals = parse_intervals(date(2026, 3, 8), ",".join(slots))
    starts = [i.start for i in intervals]
    assert len(starts) == len(set(starts))
    assert len(intervals) == 100 - 4 - 4 - 1  # the blank repeat, 2 AM, the junk
    short = parse_intervals(date(2026, 12, 27), "0.1-A,0.2-E")
    assert [i.estimated for i in short] == [False, True]


def test_odr_time_and_day_range() -> None:
    assert parse_odr_time("12/28/2026 08:00:00") == datetime(2026, 12, 28, 14, 0, tzinfo=timezone.utc)
    assert parse_odr_time("2026-07-01 08:00:00") == datetime(2026, 7, 1, 13, 0, tzinfo=timezone.utc)
    assert parse_odr_time("yesterday") is None
    assert parse_odr_time(None) is None
    assert day_range(date(2026, 12, 30), date(2027, 1, 2))[-1] == date(2027, 1, 2)


async def test_client_reads_and_signs_in_again(hass: HomeAssistant, smt: FakeSmt) -> None:
    client = SmtClient(async_get_clientsession(hass), USERNAME, PASSWORD)
    meters = await client.async_meters()
    assert meters[0].esiid == ESIID and meters[0].meter_number == METER
    assert meters[0].address == "1 MADE UP ST NOWHERE TX 70000"
    assert client.username == USERNAME
    smt.expire_next = True
    day = await client.async_day(ESIID, date(2026, 12, 27))
    assert day is not None and len(day.consumption) == 96 and day.surplus == []
    assert smt.logins == 2
    assert await client.async_day(ESIID, date(2026, 12, 28)) is None
    read = await client.async_latest_read(ESIID)
    assert read.reading == 34079.25 and read.status == "COMPLETED"


async def test_client_errors(hass: HomeAssistant, smt: FakeSmt, aioclient_mock: AiohttpClientMocker) -> None:
    session = async_get_clientsession(hass)
    with pytest.raises(SmtAuthError):
        await SmtClient(session, USERNAME, "wrong").async_login()
    smt.login_status = 403
    with pytest.raises(SmtRateLimitError):
        await SmtClient(session, USERNAME, PASSWORD).async_login()
    smt.login_status = 500
    with pytest.raises(SmtError):
        await SmtClient(session, USERNAME, PASSWORD).async_login()
    smt.login_status = None
    client = SmtClient(session, USERNAME, PASSWORD)
    smt.fail["/api/meter"] = 500
    with pytest.raises(SmtError):
        await client.async_meters()
    smt.fail["/api/meter"] = 403
    with pytest.raises(SmtRateLimitError):
        await client.async_meters()
    smt.fail.clear()
    smt.meters = []
    assert await client.async_meters() == []


async def test_client_odd_answers(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    session = async_get_clientsession(hass)
    base = "https://www.smartmetertexas.com"
    aioclient_mock.post(f"{base}/commonapi/user/authenticate", json={"errormessage": "ERR-USR-USERNOTFOUND"})
    with pytest.raises(SmtAuthError):
        await SmtClient(session, USERNAME, PASSWORD).async_login()
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{base}/commonapi/user/authenticate", json={"something": "else"})
    with pytest.raises(SmtError, match="no token"):
        await SmtClient(session, USERNAME, PASSWORD).async_login()
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{base}/commonapi/user/authenticate", exc=aiohttp.ClientError("down"))
    with pytest.raises(SmtConnectionError):
        await SmtClient(session, USERNAME, PASSWORD).async_login()
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{base}/commonapi/user/authenticate", exc=TimeoutError())
    with pytest.raises(SmtConnectionError):
        await SmtClient(session, USERNAME, PASSWORD).async_login()

    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{base}/commonapi/user/authenticate", json={"token": "t"})
    aioclient_mock.post(f"{base}/api/meter", json={"data": "nope"})
    aioclient_mock.post(f"{base}/api/adhoc/intervalsynch", json={"data": {"energyData": [], "errorMessage": "Bad ESIID"}})
    aioclient_mock.post(f"{base}/api/usage/latestodrread", text="not json")
    client = SmtClient(session, USERNAME, PASSWORD)
    with pytest.raises(SmtError):
        await client.async_meters()
    with pytest.raises(SmtError, match="Bad ESIID"):
        await client.async_day(ESIID, date(2026, 12, 27))
    with pytest.raises(SmtError):
        await client.async_latest_read(ESIID)

    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{base}/commonapi/user/authenticate", json={"token": "t"})
    aioclient_mock.post(f"{base}/api/adhoc/intervalsynch", json={"data": None})
    with pytest.raises(SmtError):
        await SmtClient(session, USERNAME, PASSWORD).async_day(ESIID, date(2026, 12, 27))

    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{base}/commonapi/user/authenticate", json={"token": "t"})
    aioclient_mock.post(
        f"{base}/api/adhoc/intervalsynch",
        json={"data": {"energyData": ["junk", {"DT": "bad", "RT": "X", "RD": "0.1-A"}], "errorMessage": ""}},
    )
    assert await SmtClient(session, USERNAME, PASSWORD).async_day(ESIID, date(2026, 12, 27)) is None

    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{base}/commonapi/user/authenticate", json={"token": "t"})
    aioclient_mock.post(f"{base}/api/meter", status=401)
    with pytest.raises(SmtAuthError):
        await SmtClient(session, USERNAME, PASSWORD).async_meters()


async def test_request_read(hass: HomeAssistant, smt: FakeSmt) -> None:
    client = SmtClient(async_get_clientsession(hass), USERNAME, PASSWORD)
    smt.odr_pending = 0
    read = await client.async_request_read(ESIID, METER, 3, 0)
    assert read.reading == 34081.5
    # Never finishes: the same read stays.
    with pytest.raises(SmtError, match="in time"):
        await client.async_request_read(ESIID, METER, 2, 0)
    smt.odr = {"odrstatus": "FAILED", "odrread": "", "odrdate": ""}
    smt.odr_after = smt.odr
    with pytest.raises(SmtError, match="FAILED"):
        await client.async_request_read(ESIID, METER, 2, 0)
