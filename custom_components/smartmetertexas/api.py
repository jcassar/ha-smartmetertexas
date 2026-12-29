"""The Smart Meter Texas client: the JSON API behind www.smartmetertexas.com, signed in with the account's user name
and password, the way the website itself does.

    POST /commonapi/user/authenticate  {username, password}        -> {token}
    POST /api/meter                    {esiid: "*"}                -> the account's meters
    POST /api/adhoc/intervalsynch      {startDate, endDate, ESIID} -> one day's 15-minute reads
    POST /api/usage/latestodrread      {ESIID}                     -> the latest on-demand read (no new read)
    POST /api/ondemandread             {ESIID, MeterNumber}        -> asks the meter for a read now

Every call after the sign-in carries the token as a bearer token; it lasts 15 minutes after the last call, and a 401
means it ran out: the client signs in again once. The same endpoints are used by the smart-meter-texas library
(MIT) behind Home Assistant's own smart_meter_texas integration.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import time
from typing import Any

import aiohttp

from .const import SMT_TZ, TIMEOUT, TOKEN_LIFETIME

BASE_URL = "https://www.smartmetertexas.com"
AUTH_PATH = "/commonapi/user/authenticate"
METER_PATH = "/api/meter"
INTERVAL_PATH = "/api/adhoc/intervalsynch"
LATEST_ODR_PATH = "/api/usage/latestodrread"
ODR_PATH = "/api/ondemandread"

# The website's own headers: Smart Meter Texas refuses calls that do not look like its web app's.
HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
    "Content-Type": "application/json",
    "Origin": BASE_URL,
    "Referer": f"{BASE_URL}/home",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
}
NO_DATA = "No Energy Data received from the respective TDSP"


class SmtError(Exception):
    """Smart Meter Texas answered with an error, or not as its API does."""


class SmtConnectionError(SmtError):
    """Smart Meter Texas did not answer."""


class SmtAuthError(SmtError):
    """Smart Meter Texas refused the user name or password."""


class SmtRateLimitError(SmtError):
    """Smart Meter Texas is refusing sign-ins for a while (too many, or its brute-force protection)."""


@dataclass(frozen=True)
class MeterInfo:
    """One meter of the account."""

    esiid: str
    meter_number: str
    address: str


@dataclass(frozen=True)
class Interval:
    """One 15-minute read: when it starts (UTC), the kWh, and whether the utility estimated it."""

    start: datetime
    kwh: float
    estimated: bool


@dataclass
class DayReads:
    """One day's 15-minute reads: consumption, and surplus (energy sent back to the grid) when there is any."""

    day: date
    consumption: list[Interval]
    surplus: list[Interval]


@dataclass(frozen=True)
class MeterRead:
    """An on-demand read: the meter's register (kWh) and when it was read (UTC)."""

    status: str
    reading: float | None
    time: datetime | None


def _float(value: Any) -> float | None:
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None


def parse_intervals(day: date, reads: str) -> list[Interval]:
    """A day's comma-separated reads ("0.123-A,0.118-E,...") as 15-minute intervals in UTC.

    Smart Meter Texas sends 100 slots a day: slots 8 to 11 hold the repeated 1 AM hour of the day daylight saving time
    ends and are blank on other days, so a slot's time comes from its position. A blank slot is a missing read. The
    suffix says whether the read is actual (A) or estimated (E).
    """
    slots = reads.split(",")
    out: list[Interval] = []
    for slot, raw in enumerate(slots):
        raw = raw.strip()
        if not raw:
            continue
        value, _, flag = raw.partition("-")
        kwh = _float(value)
        if kwh is None:
            continue
        fold = 0
        minutes = slot * 15
        if len(slots) == 100 and slot >= 8:
            minutes = (slot - 4) * 15
            fold = 1 if slot < 12 else 0
        hour, minute = divmod(minutes, 60)
        if hour > 23:
            continue
        local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=SMT_TZ, fold=fold)
        utc = local.astimezone(timezone.utc)
        if utc.astimezone(SMT_TZ).replace(tzinfo=None) != local.replace(tzinfo=None):
            continue  # 2 AM the day daylight saving time starts: a time that does not exist
        out.append(Interval(start=utc, kwh=kwh, estimated=flag.strip().upper().startswith("E")))
    return out


def parse_odr_time(value: Any) -> datetime | None:
    """An on-demand read's time ("12/27/2026 14:05:31", Central time) in UTC."""
    if not isinstance(value, str) or not value.strip():
        return None
    for fmt in ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            parsed = datetime.strptime(value.strip(), fmt)
        except ValueError:
            continue
        return parsed.replace(tzinfo=SMT_TZ).astimezone(timezone.utc)
    return None


class SmtClient:
    """Calls Smart Meter Texas for one account."""

    def __init__(self, session: aiohttp.ClientSession, username: str, password: str, base_url: str = BASE_URL) -> None:
        self._session = session
        self._username = username.strip()
        self._password = password
        self._base = base_url.rstrip("/")
        self._token: str | None = None
        self._token_until = 0.0
        self._lock = asyncio.Lock()

    @property
    def username(self) -> str:
        """The account's user name."""
        return self._username

    async def _post(self, path: str, body: dict[str, Any], *, token: str | None = None) -> tuple[int, Any]:
        headers = dict(HEADERS)
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            async with asyncio.timeout(TIMEOUT.total_seconds()):
                resp = await self._session.post(f"{self._base}{path}", json=body, headers=headers)
                try:
                    data = await resp.json(content_type=None)
                except (aiohttp.ContentTypeError, ValueError):
                    data = None
                return resp.status, data
        except TimeoutError as err:
            raise SmtConnectionError("Smart Meter Texas did not answer in time") from err
        except aiohttp.ClientError as err:
            raise SmtConnectionError(f"Smart Meter Texas could not be reached: {err}") from err

    async def async_login(self) -> None:
        """Signs in, for a new token."""
        status, data = await self._post(
            AUTH_PATH, {"username": self._username, "password": self._password, "rememberMe": "true"}
        )
        if status == 400 or status == 401:
            raise SmtAuthError("User name or password not accepted")
        if status == 403:
            raise SmtRateLimitError("Smart Meter Texas is refusing sign-ins for now")
        if status != 200 or not isinstance(data, dict):
            raise SmtError(f"Sign-in answered HTTP {status}")
        token = data.get("token")
        if not token:
            message = str(data.get("errormessage") or data.get("message") or "")
            if "PASSWORD" in message.upper() or "USERNOTFOUND" in message.upper():
                raise SmtAuthError(message)
            raise SmtError(f"Sign-in gave no token: {message or 'unknown answer'}")
        self._token = str(token)
        self._token_until = time.monotonic() + TOKEN_LIFETIME.total_seconds()

    async def _call(self, path: str, body: dict[str, Any]) -> Any:
        """A call with the token, signing in first when needed, and again once on a 401."""
        for attempt in range(2):
            async with self._lock:
                if not self._token or time.monotonic() > self._token_until:
                    await self.async_login()
                token = self._token
            status, data = await self._post(path, body, token=token)
            if status == 401 and attempt == 0:
                async with self._lock:
                    if self._token == token:
                        self._token = None
                continue
            if status == 401:
                raise SmtAuthError("Smart Meter Texas refused the new token")
            if status == 403:
                raise SmtRateLimitError(f"{path} answered HTTP 403")
            if status != 200:
                raise SmtError(f"{path} answered HTTP {status}")
            self._token_until = time.monotonic() + TOKEN_LIFETIME.total_seconds()
            return data
        raise SmtError("unreachable")  # pragma: no cover

    async def async_meters(self) -> list[MeterInfo]:
        """The account's meters."""
        data = await self._call(METER_PATH, {"esiid": "*"})
        rows = data.get("data") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            raise SmtError("The meter list is not as expected")
        meters = []
        for row in rows:
            if isinstance(row, dict) and row.get("esiid"):
                meters.append(
                    MeterInfo(
                        esiid=str(row["esiid"]).strip(),
                        meter_number=str(row.get("meterNumber") or "").strip(),
                        address=" ".join(str(row.get("address") or "").split()),
                    )
                )
        return meters

    async def async_day(self, esiid: str, day: date) -> DayReads | None:
        """One day's 15-minute reads; None when the utility has not sent that day yet."""
        stamp = day.strftime("%m/%d/%Y")
        data = await self._call(
            INTERVAL_PATH,
            {
                "startDate": stamp,
                "endDate": stamp,
                "reportFormat": "JSON",
                "ESIID": [esiid],
                "versionDate": None,
                "readDate": None,
                "versionNum": None,
                "dataType": None,
            },
        )
        body = data.get("data") if isinstance(data, dict) else None
        if not isinstance(body, dict):
            raise SmtError("The interval data is not as expected")
        energy = body.get("energyData")
        error = str(body.get("errorMessage") or "")
        if not isinstance(energy, list) or not energy:
            if NO_DATA in error or not error:
                return None
            raise SmtError(error)
        reads = DayReads(day=day, consumption=[], surplus=[])
        for row in energy:
            if not isinstance(row, dict):
                continue
            try:
                row_day = datetime.strptime(str(row.get("DT")), "%m/%d/%Y").date()
            except ValueError:
                row_day = day
            intervals = parse_intervals(row_day, str(row.get("RD") or ""))
            kind = str(row.get("RT") or "").upper()
            if kind == "C":
                reads.consumption.extend(intervals)
            elif kind == "G":
                reads.surplus.extend(intervals)
        if not reads.consumption and not reads.surplus:
            return None
        return reads

    async def async_latest_read(self, esiid: str) -> MeterRead:
        """The latest on-demand read, without asking for a new one."""
        data = await self._call(LATEST_ODR_PATH, {"ESIID": esiid})
        body = data.get("data") if isinstance(data, dict) else None
        if not isinstance(body, dict) or "odrstatus" not in body:
            raise SmtError("The latest read is not as expected")
        return MeterRead(
            status=str(body.get("odrstatus") or "").upper(),
            reading=_float(body.get("odrread")) or None,
            time=parse_odr_time(body.get("odrdate")),
        )

    async def async_request_read(self, esiid: str, meter_number: str, polls: int, pause: float) -> MeterRead:
        """Asks the meter for a read now and waits for it (Smart Meter Texas takes a minute or two)."""
        try:
            before = (await self.async_latest_read(esiid)).time
        except SmtError:
            before = None
        await self._call(ODR_PATH, {"ESIID": esiid, "MeterNumber": meter_number})
        for _ in range(polls):
            await asyncio.sleep(pause)
            read = await self.async_latest_read(esiid)
            if read.status == "COMPLETED" and read.reading and read.time != before:
                return read
            if read.status not in ("COMPLETED", "PENDING"):
                raise SmtError(f"The meter read ended {read.status or 'without a status'}")
        raise SmtError("The meter read did not finish in time")


def day_range(first: date, last: date) -> list[date]:
    """first to last, both included."""
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]
