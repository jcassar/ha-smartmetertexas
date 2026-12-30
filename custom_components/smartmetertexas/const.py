"""Constants for the Smart Meter Texas integration.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from datetime import timedelta
import logging
from zoneinfo import ZoneInfo

DOMAIN = "smartmetertexas"
LOGGER = logging.getLogger(__package__)

# Smart Meter Texas keeps its dates and times in Central time, whatever Home Assistant's own time zone is.
SMT_TZ = ZoneInfo("America/Chicago")

ATTR_CONFIG_ENTRY_ID = "config_entry_id"

# Entry data.
CONF_ESIID = "esiid"
CONF_METER = "meter_number"
CONF_NAME = "name"  # the property's name, for example the town: the entry's title and the statistics' names

# Options.
CONF_ENERGY_RATE = "energy_rate"  # $ per kWh; 0 for no cost
CONF_BASE_CHARGE = "base_charge"  # $ per month, spread over the days
CONF_DELIVERY_RATE = "delivery_rate"  # the utility's delivery charges, $ per kWh
CONF_DELIVERY_CHARGE = "delivery_charge"  # the utility's monthly customer and metering charges
CONF_OFFPEAK_RATE = "offpeak_rate"  # $ per kWh in the off-peak hours (0 for free nights)
CONF_OFFPEAK_START = "offpeak_start"  # hour, 0 to 23
CONF_OFFPEAK_END = "offpeak_end"  # hour, 0 to 23; the same as the start for no off-peak hours
CONF_OFFPEAK_WEEKENDS = "offpeak_weekends"
CONF_CREDIT = "usage_credit"  # $ off a cycle of at least CONF_CREDIT_KWH
CONF_CREDIT_KWH = "usage_credit_kwh"
CONF_MINIMUM_FEE = "minimum_fee"  # $ for a cycle of fewer than CONF_MINIMUM_KWH
CONF_MINIMUM_KWH = "minimum_kwh"
CONF_TAX_PERCENT = "tax_percent"  # taxes and fees, % of the rest
TARIFF_KEYS = (
    CONF_ENERGY_RATE, CONF_BASE_CHARGE, CONF_DELIVERY_RATE, CONF_DELIVERY_CHARGE, CONF_OFFPEAK_RATE, CONF_OFFPEAK_START,
    CONF_OFFPEAK_END, CONF_OFFPEAK_WEEKENDS, CONF_CREDIT, CONF_CREDIT_KWH, CONF_MINIMUM_FEE, CONF_MINIMUM_KWH,
    CONF_TAX_PERCENT,
)
CONF_CYCLE_DAY = "cycle_day"  # the day of the month the billing cycle starts
CONF_BACKFILL_DAYS = "backfill_days"  # how far back the history goes
CONF_WEATHER_ZONE = "weather_zone"  # Open-Meteo's temperatures at this zone
CONF_TEMPERATURE_ENTITY = "temperature_entity"  # or an outdoor temperature sensor's statistics
CONF_ALERT_PERCENT = "alert_percent"  # unusual: this much above the typical ...
CONF_ALERT_DAY_KWH = "alert_day_kwh"  # ... and at least this many kWh more in the day
CONF_ALERT_HOUR_KWH = "alert_hour_kwh"  # ... or in an hour
CONF_STALE_DAYS = "stale_days"  # a repair issue when Smart Meter Texas has posted nothing for this many days
DEFAULT_ALERT_PERCENT = 50
DEFAULT_ALERT_DAY_KWH = 3.0
DEFAULT_ALERT_HOUR_KWH = 1.0
DEFAULT_STALE_DAYS = 3
ALERT_KEYS = (CONF_ALERT_PERCENT, CONF_ALERT_DAY_KWH, CONF_ALERT_HOUR_KWH, CONF_STALE_DAYS)
BASELOAD_DAYS = 7  # the always-on load: the median of each day's lowest hour over this many days
BASELOAD_MIN_CHANGE_W = 50  # a change of the always-on load smaller than this is not unusual
CONF_REPRICE = "reprice_history"  # not kept: apply a new rate to the history already imported

DEFAULT_ENERGY_RATE = 0.0
DEFAULT_BASE_CHARGE = 0.0
DEFAULT_CYCLE_DAY = 1
DEFAULT_BACKFILL_DAYS = 90
MAX_BACKFILL_DAYS = 395  # Smart Meter Texas keeps 13 months

# Readings: once an hour. Each reading asks for at most DAYS_PER_UPDATE days, newest first, so a long backfill takes a
# few hours and stays gentle with Smart Meter Texas.
UPDATE_INTERVAL = timedelta(hours=1)
DAYS_PER_UPDATE = 15
REQUEST_PAUSE = 1.0  # seconds between two days' requests
RETRY_NO_DATA = timedelta(hours=2)  # a day not posted yet is asked again after this
REFRESH_RECENT = timedelta(hours=6)  # the last few days are read again this often (estimates become actual reads)
RECENT_DAYS = 3  # those last few days
SETTLE_DAYS = 10  # a day with estimated or missing intervals is read again until this old

# An on-demand meter read: Smart Meter Texas allows 2 an hour and 24 a day per meter. This keeps them 30 minutes apart.
ODR_MIN_SPACING = timedelta(minutes=30)
ODR_POLL = 15  # seconds between two checks of a pending read
ODR_POLLS = 20

TIMEOUT = timedelta(seconds=30)
TOKEN_LIFETIME = timedelta(minutes=14)  # Smart Meter Texas' token lasts 15 minutes after the last request

# The card's data.
CARD_DAYS = 62  # daily totals sent to the card
CARD_HOURLY_DAYS = 14  # days with their 24 hours sent to the card
MONTHS_SHOWN = 13  # calendar months in the card's months chart: this one and the same one last year
TYPICAL_DAYS = 28  # the typical day: each hour's average over this many days

# Outdoor temperature: read again this often, this many days back (Open-Meteo gives up to 92 past days).
WEATHER_REFRESH = timedelta(hours=6)
WEATHER_DAYS = 70
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
DEGREE_DAY_BASE_C = 18.333  # 65 °F, the usual base for heating and cooling degree days

STORAGE_VERSION = 1

# The card (frontend/smartmetertexas-card.js), loaded in every dashboard.
CARD_URL = "/smartmetertexas/smartmetertexas-card.js"
