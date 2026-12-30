"""Config flow: the Smart Meter Texas account (user name and password), then the meter, the property's name, the
billing cycle and the plan's prices. Options: the billing cycle's first day, the history's length and the plan.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import MeterInfo, SmtAuthError, SmtClient, SmtConnectionError, SmtError, SmtRateLimitError
from .const import (
    CONF_ALERT_DAY_KWH,
    CONF_ALERT_HOUR_KWH,
    CONF_ALERT_PERCENT,
    CONF_STALE_DAYS,
    DEFAULT_ALERT_DAY_KWH,
    DEFAULT_ALERT_HOUR_KWH,
    DEFAULT_ALERT_PERCENT,
    DEFAULT_STALE_DAYS,
    CONF_BACKFILL_DAYS,
    CONF_BASE_CHARGE,
    CONF_CREDIT,
    CONF_CREDIT_KWH,
    CONF_CYCLE_DAY,
    CONF_DELIVERY_CHARGE,
    CONF_DELIVERY_RATE,
    CONF_ENERGY_RATE,
    CONF_MINIMUM_FEE,
    CONF_MINIMUM_KWH,
    CONF_OFFPEAK_END,
    CONF_OFFPEAK_RATE,
    CONF_OFFPEAK_START,
    CONF_OFFPEAK_WEEKENDS,
    CONF_TAX_PERCENT,
    CONF_TEMPERATURE_ENTITY,
    CONF_WEATHER_ZONE,
    TARIFF_KEYS,
    CONF_ESIID,
    CONF_METER,
    CONF_NAME,
    CONF_REPRICE,
    DEFAULT_BACKFILL_DAYS,
    DEFAULT_CYCLE_DAY,
    DOMAIN,
    LOGGER,
    MAX_BACKFILL_DAYS,
)

USERNAME_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT, autocomplete="username"))
PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password"))
NAME_SELECTOR = TextSelector()


def _money(unit: str, step: float | str, maximum: float) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(min=0, max=maximum, step=step, mode=NumberSelectorMode.BOX, unit_of_measurement=unit)
    )


HOUR_SELECTOR = NumberSelector(NumberSelectorConfig(min=0, max=23, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="h"))
KWH_SELECTOR = NumberSelector(NumberSelectorConfig(min=0, max=100000, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="kWh"))
PERCENT_SELECTOR = NumberSelector(NumberSelectorConfig(min=0, max=50, step="any", mode=NumberSelectorMode.BOX, unit_of_measurement="%"))

# The plan's prices, by section as on an Electricity Facts Label and a bill: (section, collapsed, fields).
SECTIONS: tuple[tuple[str, bool, tuple[str, ...]], ...] = (
    ("plan", False, (CONF_ENERGY_RATE, CONF_BASE_CHARGE, CONF_TAX_PERCENT)),
    ("delivery", False, (CONF_DELIVERY_RATE, CONF_DELIVERY_CHARGE)),
    ("off_peak", True, (CONF_OFFPEAK_RATE, CONF_OFFPEAK_START, CONF_OFFPEAK_END, CONF_OFFPEAK_WEEKENDS)),
    ("usage", True, (CONF_CREDIT, CONF_CREDIT_KWH, CONF_MINIMUM_FEE, CONF_MINIMUM_KWH)),
)
INTEGER_KEYS = (CONF_OFFPEAK_START, CONF_OFFPEAK_END)


def _field_selector(key: str, currency: str) -> Any:
    if key in (CONF_ENERGY_RATE, CONF_DELIVERY_RATE, CONF_OFFPEAK_RATE):
        return _money(f"{currency}/kWh", "any", 5)
    if key in (CONF_BASE_CHARGE, CONF_DELIVERY_CHARGE):
        return _money(f"{currency}/month", 0.01, 1000)
    if key in (CONF_CREDIT, CONF_MINIMUM_FEE):
        return _money(currency, 0.01, 1000)
    if key in INTEGER_KEYS:
        return HOUR_SELECTOR
    if key == CONF_OFFPEAK_WEEKENDS:
        return BooleanSelector()
    if key == CONF_TAX_PERCENT:
        return PERCENT_SELECTOR
    return KWH_SELECTOR


def options_schema(current: Mapping[str, Any], currency: str, *, reprice: bool) -> vol.Schema:
    """The billing cycle's first day, the history's length and the plan's prices by section (with the reprice box
    after setup). Each field shows the value kept, flat or in its section."""
    flat = flatten(current)
    fields: dict[Any, Any] = {
        vol.Required(CONF_CYCLE_DAY, default=flat.get(CONF_CYCLE_DAY, DEFAULT_CYCLE_DAY)): NumberSelector(
            NumberSelectorConfig(min=1, max=31, step=1, mode=NumberSelectorMode.BOX)
        ),
        vol.Required(CONF_BACKFILL_DAYS, default=flat.get(CONF_BACKFILL_DAYS, DEFAULT_BACKFILL_DAYS)): NumberSelector(
            NumberSelectorConfig(min=7, max=MAX_BACKFILL_DAYS, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="days")
        ),
    }
    for name, collapsed, keys in SECTIONS:
        inner = {
            vol.Required(key, default=flat.get(key, False if key == CONF_OFFPEAK_WEEKENDS else 0)): _field_selector(key, currency)
            for key in keys
        }
        fields[vol.Required(name)] = section(vol.Schema(inner), {"collapsed": collapsed})
    fields[vol.Required("weather")] = section(
        vol.Schema(
            {
                vol.Optional(CONF_WEATHER_ZONE, description={"suggested_value": flat.get(CONF_WEATHER_ZONE)}): EntitySelector(
                    EntitySelectorConfig(domain="zone")
                ),
                vol.Optional(
                    CONF_TEMPERATURE_ENTITY, description={"suggested_value": flat.get(CONF_TEMPERATURE_ENTITY)}
                ): EntitySelector(EntitySelectorConfig(domain="sensor", device_class="temperature")),
            }
        ),
        {"collapsed": not (flat.get(CONF_WEATHER_ZONE) or flat.get(CONF_TEMPERATURE_ENTITY))},
    )
    fields[vol.Required("alerts")] = section(
        vol.Schema(
            {
                vol.Required(CONF_ALERT_PERCENT, default=flat.get(CONF_ALERT_PERCENT, DEFAULT_ALERT_PERCENT)): NumberSelector(
                    NumberSelectorConfig(min=10, max=500, step=5, mode=NumberSelectorMode.BOX, unit_of_measurement="%")
                ),
                vol.Required(CONF_ALERT_DAY_KWH, default=flat.get(CONF_ALERT_DAY_KWH, DEFAULT_ALERT_DAY_KWH)): NumberSelector(
                    NumberSelectorConfig(min=0, max=500, step=0.5, mode=NumberSelectorMode.BOX, unit_of_measurement="kWh")
                ),
                vol.Required(CONF_ALERT_HOUR_KWH, default=flat.get(CONF_ALERT_HOUR_KWH, DEFAULT_ALERT_HOUR_KWH)): NumberSelector(
                    NumberSelectorConfig(min=0, max=100, step=0.1, mode=NumberSelectorMode.BOX, unit_of_measurement="kWh")
                ),
                vol.Required(CONF_STALE_DAYS, default=flat.get(CONF_STALE_DAYS, DEFAULT_STALE_DAYS)): NumberSelector(
                    NumberSelectorConfig(min=0, max=30, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="days")
                ),
            }
        ),
        {"collapsed": True},
    )
    if reprice:
        fields[vol.Optional(CONF_REPRICE, default=False)] = BooleanSelector()
    return vol.Schema(fields)


def flatten(user_input: Mapping[str, Any]) -> dict[str, Any]:
    """The form's sections' fields at the top, with the rest."""
    out: dict[str, Any] = {}
    for key, value in user_input.items():
        if isinstance(value, Mapping):
            out.update(value)
        else:
            out[key] = value
    return out


def clean_options(user_input: Mapping[str, Any]) -> dict[str, Any]:
    """The options as kept: flat numbers, without the reprice box."""
    flat = flatten(user_input)
    out: dict[str, Any] = {
        CONF_CYCLE_DAY: int(flat[CONF_CYCLE_DAY]),
        CONF_BACKFILL_DAYS: int(flat[CONF_BACKFILL_DAYS]),
    }
    for key, default in (
        (CONF_ALERT_PERCENT, DEFAULT_ALERT_PERCENT),
        (CONF_ALERT_DAY_KWH, DEFAULT_ALERT_DAY_KWH),
        (CONF_ALERT_HOUR_KWH, DEFAULT_ALERT_HOUR_KWH),
        (CONF_STALE_DAYS, DEFAULT_STALE_DAYS),
    ):
        value = float(flat.get(key, default))
        out[key] = int(value) if key in (CONF_STALE_DAYS, CONF_ALERT_PERCENT) else round(value, 2)
    for key in (CONF_WEATHER_ZONE, CONF_TEMPERATURE_ENTITY):
        if flat.get(key):
            out[key] = str(flat[key])
    for key in TARIFF_KEYS:
        value = flat.get(key)
        if key == CONF_OFFPEAK_WEEKENDS:
            out[key] = bool(value)
        elif key in INTEGER_KEYS:
            out[key] = int(value or 0) % 24
        else:
            out[key] = round(float(value or 0), 6)
    return out


async def validate(hass: HomeAssistant, username: str, password: str) -> tuple[dict[str, str], list[MeterInfo]]:
    """(errors, meters): signs in and lists the account's meters."""
    if not username.strip() or not password:
        return {"base": "invalid_auth"}, []
    client = SmtClient(async_get_clientsession(hass), username, password)
    try:
        await client.async_login()
        meters = await client.async_meters()
    except SmtAuthError:
        return {"base": "invalid_auth"}, []
    except SmtRateLimitError:
        return {"base": "rate_limited"}, []
    except SmtConnectionError:
        return {"base": "cannot_connect"}, []
    except SmtError:
        return {"base": "unexpected_answer"}, []
    except Exception:  # noqa: BLE001
        LOGGER.exception("Unexpected error signing in to Smart Meter Texas")
        return {"base": "unknown"}, []
    if not meters:
        return {"base": "no_meters"}, []
    return {}, meters


def _meter_label(m: MeterInfo) -> str:
    return " · ".join(p for p in (f"ESI ID {m.esiid}", f"meter {m.meter_number}" if m.meter_number else "", m.address) if p)


class SmtConfigFlow(ConfigFlow, domain=DOMAIN):
    """Sets up one meter."""

    VERSION = 1

    def __init__(self) -> None:
        self._account: dict[str, str] = {}
        self._meters: list[MeterInfo] = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SmtOptionsFlow:
        """The rate, the base charge, the cycle and the history."""
        return SmtOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The account."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors, meters = await validate(self.hass, user_input[CONF_USERNAME], user_input[CONF_PASSWORD])
            if not errors:
                self._account = {CONF_USERNAME: user_input[CONF_USERNAME].strip(), CONF_PASSWORD: user_input[CONF_PASSWORD]}
                configured = {e.unique_id for e in self._async_current_entries()}
                self._meters = [m for m in meters if m.esiid not in configured]
                if not self._meters:
                    return self.async_abort(reason="already_configured")
                return await self.async_step_meter()
        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME, default=(user_input or {}).get(CONF_USERNAME, "")): USERNAME_SELECTOR,
                vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="user", data_schema=schema, errors=errors, description_placeholders={"url": "https://www.smartmetertexas.com"}
        )

    async def async_step_meter(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The meter, the property's name, the rate and the billing cycle."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input.get(CONF_NAME) or "").strip()
            esiid = user_input.get(CONF_ESIID) or self._meters[0].esiid
            meter = next((m for m in self._meters if m.esiid == esiid), None)
            if not name:
                errors[CONF_NAME] = "name_required"
            elif meter is None:  # pragma: no cover - the list selector allows only the account's meters
                errors[CONF_ESIID] = "unknown_meter"
            else:
                await self.async_set_unique_id(meter.esiid)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=name,
                    data={**self._account, CONF_ESIID: meter.esiid, CONF_METER: meter.meter_number, CONF_NAME: name},
                    options=clean_options(user_input),
                )
        fields: dict[Any, Any] = {}
        if len(self._meters) > 1:
            fields[vol.Required(CONF_ESIID, default=self._meters[0].esiid)] = SelectSelector(
                SelectSelectorConfig(
                    options=[SelectOptionDict(value=m.esiid, label=_meter_label(m)) for m in self._meters],
                    mode=SelectSelectorMode.LIST,
                )
            )
        fields[vol.Required(CONF_NAME, default=(user_input or {}).get(CONF_NAME, ""))] = NAME_SELECTOR
        schema = vol.Schema({**fields, **options_schema(user_input or {}, self.hass.config.currency, reprice=False).schema})
        return self.async_show_form(
            step_id="meter",
            data_schema=schema,
            errors=errors,
            description_placeholders={"meter": _meter_label(self._meters[0]) if len(self._meters) == 1 else ""},
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Smart Meter Texas refused the password (it was changed)."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The new password."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors, meters = await validate(self.hass, entry.data[CONF_USERNAME], user_input[CONF_PASSWORD])
            if not errors and entry.unique_id not in {m.esiid for m in meters}:
                return self.async_abort(reason="meter_gone")
            if not errors:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR}),
            description_placeholders={"username": entry.data[CONF_USERNAME], "name": entry.title},
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A new name, or another account that has the same meter."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input.get(CONF_NAME) or "").strip()
            if not name:
                errors[CONF_NAME] = "name_required"
            else:
                errors, meters = await validate(self.hass, user_input[CONF_USERNAME], user_input[CONF_PASSWORD])
                if not errors and entry.unique_id not in {m.esiid for m in meters}:
                    return self.async_abort(reason="meter_gone")
            if not errors:
                return self.async_update_reload_and_abort(
                    entry,
                    title=name,
                    data_updates={
                        CONF_USERNAME: user_input[CONF_USERNAME].strip(),
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        CONF_NAME: name,
                    },
                )
        current = {**entry.data, **(user_input or {})}
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=current.get(CONF_NAME) or entry.title): NAME_SELECTOR,
                vol.Required(CONF_USERNAME, default=current[CONF_USERNAME]): USERNAME_SELECTOR,
                vol.Required(CONF_PASSWORD, default=current[CONF_PASSWORD]): PASSWORD_SELECTOR,
            }
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)


class SmtOptionsFlow(OptionsFlowWithReload):
    """The rate, the base charge, the billing cycle's first day and the history's length."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            if user_input.get(CONF_REPRICE):
                # Read by async_setup_entry when the entry reloads with the new options.
                from . import REPRICE  # noqa: PLC0415

                self.hass.data.setdefault(REPRICE, set()).add(self.config_entry.entry_id)
                if clean_options(user_input) == dict(self.config_entry.options):
                    # Same options: no reload of its own, so one for the reprice.
                    self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
            return self.async_create_entry(data=clean_options(user_input))
        return self.async_show_form(
            step_id="init",
            data_schema=options_schema(self.config_entry.options, self.hass.config.currency, reprice=True),
        )
