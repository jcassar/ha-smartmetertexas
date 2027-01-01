/* The Smart Meter Texas card of Home Assistant's smartmetertexas integration: a meter's last week and this week, the
 * billing cycle so far and its projection, each day's use and the hours of the day you pick.
 *
 *   type: custom:smartmetertexas-card
 *   entry: ...            # optional: a config entry ID or title, when there are several meters
 *   title: Lakeside       # optional: the card's title; the meter's name when left out, empty for none
 *   days: 14              # optional: how many days the daily chart shows (7 to 62)
 *   show_summary: true    # optional: the weeks, the cycle and the projection
 *   show_daily: true      # optional: the daily chart
 *   show_hourly: true     # optional: the hours of the day picked in the daily chart
 *   show_temperature: true # optional: the outdoor temperature over the charts (when the integration has it)
 *   show_typical: true    # optional: the typical weekday or weekend over the hours (last 4 weeks)
 *   show_months: true     # optional: the last 13 months, this month against last month and last year
 *   show_alerts: true     # optional: a warning when the latest complete day was unusual
 *   show_cost: true       # optional: the costs (when the integration has prices)
 *
 * Everything can be set in the card's visual editor (smartmetertexas-card-editor, below); YAML works as well.
 *
 * A tap on a day's bar shows its hours. Estimated reads are drawn lighter. The data comes over the websocket
 * (smartmetertexas/subscribe), again after each reading. Plain JavaScript, no build step and no library.
 *
 * Copyright (c) 2026 Cassar & Son Industries L.L.C.
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const SMT_COLORS = {
  bar: "var(--smt-bar-color, #2f73ba)",
  selected: "var(--smt-selected-color, #8dc63f)",
  grid: "var(--divider-color, rgba(127, 127, 127, 0.25))",
  temp: "var(--smt-temperature-color, #f08c2e)",
};

const smtEsc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// The integration's mark in one color: the icon smartmetertexas:logo below (the sidebar, any icon field).
// The path comes from tools/gen_logo.py (mark_path), which rewrites the line below.
const SMT_LOGO_PATH = "M214 384L298 384L298 436L214 436ZM164 424H348A24 24 0 0 1 372 448V448A24 24 0 0 1 348 472H164A24 24 0 0 1 140 448V448A24 24 0 0 1 164 424ZM90 52H422A62 62 0 0 1 484 114V330A62 62 0 0 1 422 392H90A62 62 0 0 1 28 330V114A62 62 0 0 1 90 52ZM96 86A34 34 0 0 0 62 120V324A34 34 0 0 0 96 358H416A34 34 0 0 0 450 324V120A34 34 0 0 0 416 86ZM346 392L404 392L404 358L346 358ZM310 344H336A14 14 0 0 1 350 358V392A14 14 0 0 1 336 406H310A14 14 0 0 1 296 392V358A14 14 0 0 1 310 344ZM352 360H386A6 6 0 0 1 392 366V366A6 6 0 0 1 386 372H352A6 6 0 0 1 346 366V366A6 6 0 0 1 352 360ZM352 378H386A6 6 0 0 1 392 384V384A6 6 0 0 1 386 390H352A6 6 0 0 1 346 384V384A6 6 0 0 1 352 378ZM86 318H322A4 4 0 0 1 326 322V326A4 4 0 0 1 322 330H86A4 4 0 0 1 82 326V322A4 4 0 0 1 86 318ZM97 262H119A7 7 0 0 1 126 269V315A7 7 0 0 1 119 322H97A7 7 0 0 1 90 315V269A7 7 0 0 1 97 262ZM143 226H165A7 7 0 0 1 172 233V315A7 7 0 0 1 165 322H143A7 7 0 0 1 136 315V233A7 7 0 0 1 143 226ZM189 244H211A7 7 0 0 1 218 251V315A7 7 0 0 1 211 322H189A7 7 0 0 1 182 315V251A7 7 0 0 1 189 244ZM235 190H257A7 7 0 0 1 264 197V315A7 7 0 0 1 257 322H235A7 7 0 0 1 228 315V197A7 7 0 0 1 235 190ZM281 150H303A7 7 0 0 1 310 157V315A7 7 0 0 1 303 322H281A7 7 0 0 1 274 315V157A7 7 0 0 1 281 150ZM374.8 112L425.2 112L395 181.4L429.7 181.4L337.8 301.3L362.5 212.8L330 212.8Z";
// The mark in color, for the card's header (from tools/gen_logo.py, mark_svg).
const SMT_LOGO_SVG = '<svg class="logo" viewBox="0 0 512 512" aria-hidden="true"><rect x="214" y="384" width="84" height="52" fill="#1565b0"/><rect x="140" y="424" width="232" height="48" rx="24" fill="#1565b0"/><rect x="28" y="52" width="456" height="340" rx="62" fill="#8dc63f"/><rect x="62" y="86" width="388" height="272" rx="34" fill="#ffffff"/><rect x="82" y="318" width="244" height="12" rx="4" fill="#0057aa"/><rect x="92" y="262" width="32" height="60" rx="7" fill="#1565b0"/><rect x="138" y="226" width="32" height="96" rx="7" fill="#1565b0"/><rect x="184" y="244" width="32" height="78" rx="7" fill="#1565b0"/><rect x="230" y="190" width="32" height="132" rx="7" fill="#1565b0"/><rect x="276" y="150" width="32" height="172" rx="7" fill="#8dc63f"/><rect x="346" y="352" width="58" height="46" fill="#ffffff"/><rect x="296" y="344" width="54" height="62" rx="14" fill="#8dc63f"/><rect x="346" y="360" width="46" height="12" rx="6" fill="#8dc63f"/><rect x="346" y="378" width="46" height="12" rx="6" fill="#8dc63f"/><polygon points="374.8,112 425.2,112 395,181.4 429.7,181.4 337.8,301.3 362.5,212.8 330,212.8" fill="#1565b0"/><polygon points="374.8,112 401.7,112 369.2,191.5 330,212.8" fill="#2f73ba"/></svg>';

/** A date "2026-12-26" as a local date (no time zone shift). */
function smtDate(iso) {
  const [y, m, d] = String(iso || "").split("-").map(Number);
  return y ? new Date(y, (m || 1) - 1, d || 1) : null;
}

/** A nice round top for an axis: 0.87 → 1, 3.2 → 4, 23 → 25, 140 → 150. */
function smtNiceMax(value) {
  if (!(value > 0)) return 1;
  const p = 10 ** Math.floor(Math.log10(value));
  const n = value / p;
  const step = n <= 1 ? 1 : n <= 1.5 ? 1.5 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 3 ? 3 : n <= 4 ? 4 : n <= 5 ? 5 : n <= 6 ? 6 : n <= 8 ? 8 : 10;
  return step * p;
}

/** "12a", "6a", "12p", "6p" ... for an hour 0 to 23. */
function smtHourLabel(h) {
  const n = Number(h);
  return `${n % 12 === 0 ? 12 : n % 12}${n < 12 ? "a" : "p"}`;
}

/** A bar chart as SVG. bars: [{value, label, key, estimated, title}]; the bar whose key is selected is green. */
function smtBars(bars, { selected = null, height = 140, unit = "kWh", labelEvery = 1, clickable = false, tempUnit = "", typical = null } = {}) {
  const n = bars.length;
  if (!n) return "";
  const temps = bars.map((b) => (Number.isFinite(b.temp) ? b.temp : null));
  const withTemp = temps.some((t) => t !== null);
  const W = withTemp ? 570 : 600; // room for the temperature's scale on the right
  const left = 34;
  const top = 8;
  const bottom = 20;
  const plotH = height - top - bottom;
  const max = smtNiceMax(Math.max(0, ...bars.map((b) => Number(b.value) || 0), ...(typical || []).map((v) => Number(v) || 0)));
  const slot = (W - left) / n;
  const bw = Math.max(1, slot * 0.72);
  const y = (v) => top + plotH - (Math.max(0, v) / max) * plotH;
  const fmt = (v) => (Number.isInteger(v) ? String(v) : v.toFixed(max < 3 ? 2 : 1).replace(/0$/, ""));
  let out = `<svg class="chart" viewBox="0 0 ${W} ${height}" role="img" aria-label="${smtEsc(unit)} chart">`;
  for (const v of [0, max / 2, max]) {
    out += `<line x1="${left}" x2="${W}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="${SMT_COLORS.grid}" stroke-width="1" vector-effect="non-scaling-stroke"/>`;
    out += `<text class="ax" x="${left - 4}" y="${(y(v) + 3).toFixed(1)}" text-anchor="end">${fmt(v)}</text>`;
  }
  bars.forEach((b, i) => {
    const x = left + i * slot + (slot - bw) / 2;
    const v = Number(b.value);
    if (b.value !== null && b.value !== undefined && Number.isFinite(v)) {
      const yy = y(v);
      const h = Math.max(v > 0 ? 1 : 0, top + plotH - yy);
      const color = b.key !== undefined && b.key === selected ? SMT_COLORS.selected : SMT_COLORS.bar;
      out += `<rect class="b${clickable ? " pick" : ""}" ${clickable ? `data-day="${smtEsc(b.key)}"` : ""} x="${x.toFixed(1)}" y="${(top + plotH - h).toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" rx="1.5" fill="${color}" fill-opacity="${b.estimated ? 0.45 : 1}"><title>${smtEsc(b.title || "")}</title></rect>`;
    }
    if (clickable) {
      out += `<rect class="hit pick" data-day="${smtEsc(b.key)}" x="${(left + i * slot).toFixed(1)}" y="${top}" width="${slot.toFixed(1)}" height="${plotH}" fill="transparent"><title>${smtEsc(b.title || "")}</title></rect>`;
    }
    if (b.label && i % labelEvery === 0) {
      out += `<text class="ax" x="${(left + i * slot + slot / 2).toFixed(1)}" y="${height - 5}" text-anchor="middle">${smtEsc(b.label)}</text>`;
    }
  });
  if (typical && typical.some((v) => Number.isFinite(v))) {
    let path = "";
    typical.forEach((v, i) => {
      if (!Number.isFinite(v)) return;
      path += `${path && Number.isFinite(typical[i - 1]) ? "L" : "M"}${(left + i * slot + slot / 2).toFixed(1)},${y(v).toFixed(1)}`;
    });
    out += `<path class="typ" d="${path}" fill="none" stroke="var(--secondary-text-color)" stroke-width="1.5" stroke-dasharray="4 3" vector-effect="non-scaling-stroke"/>`;
  }
  if (withTemp) out += smtTempLine(temps, { left, slot, top, plotH, W, unit: tempUnit });
  return `${out.replace(`viewBox="0 0 ${W} `, `viewBox="0 0 ${withTemp ? 600 : W} `)}</svg>`;
}

/** The outdoor temperature as a line over the bars, on its own scale (labels on the right). */
function smtTempLine(temps, { left, slot, top, plotH, W, unit }) {
  const known = temps.filter((t) => t !== null);
  let lo = Math.floor(Math.min(...known) / 5) * 5;
  let hi = Math.ceil(Math.max(...known) / 5) * 5;
  if (hi - lo < 10) hi = lo + 10;
  const y = (t) => top + plotH - ((t - lo) / (hi - lo)) * plotH;
  let out = "";
  let path = "";
  temps.forEach((t, i) => {
    if (t === null) return;
    const x = left + i * slot + slot / 2;
    path += `${path && temps[i - 1] !== null ? "L" : "M"}${x.toFixed(1)},${y(t).toFixed(1)}`;
    out += `<circle class="tp" cx="${x.toFixed(1)}" cy="${y(t).toFixed(1)}" r="2" fill="${SMT_COLORS.temp}"><title>${smtEsc(`${t}${unit}`)}</title></circle>`;
  });
  out = `<path class="temp" d="${path}" fill="none" stroke="${SMT_COLORS.temp}" stroke-width="2" vector-effect="non-scaling-stroke"/>${out}`;
  for (const t of [lo, (lo + hi) / 2, hi]) {
    out += `<text class="ax tax" x="${W + 4}" y="${(y(t) + 3).toFixed(1)}" text-anchor="start" fill="${SMT_COLORS.temp}">${Math.round(t)}°</text>`;
  }
  return out;
}

/** The days the daily chart shows: the last `count` of data.days. */
function smtDays(data, count) {
  const days = Array.isArray(data?.days) ? data.days : [];
  return days.slice(Math.max(0, days.length - count));
}

class SmartMeterTexasCard extends HTMLElement {
  static getStubConfig() {
    return { days: 14 };
  }

  /** The card's visual editor (smartmetertexas-card-editor). */
  static getConfigElement() {
    return document.createElement("smartmetertexas-card-editor");
  }

  setConfig(config) {
    const days = Number(config.days ?? 14);
    if (!Number.isInteger(days) || days < 7 || days > 62) throw new Error("days: 7 to 62");
    const previous = this._config;
    this._config = {
      ...config,
      days,
      show_summary: config.show_summary !== false,
      show_daily: config.show_daily !== false,
      show_hourly: config.show_hourly !== false,
      show_temperature: config.show_temperature !== false,
      show_typical: config.show_typical !== false,
      show_months: config.show_months !== false,
      show_alerts: config.show_alerts !== false,
      show_cost: config.show_cost !== false,
    };
    if (previous && previous.entry !== config.entry) this._resubscribe();
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first && this.isConnected) this._subscribe();
  }

  get hass() {
    return this._hass;
  }

  connectedCallback() {
    if (this._hass) this._subscribe();
  }

  disconnectedCallback() {
    this._unsubscribe();
  }

  getCardSize() {
    return 8;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  async _subscribe() {
    if (this._unsub || this._subscribing || !this._hass?.connection) return;
    this._subscribing = true;
    const msg = { type: "smartmetertexas/subscribe" };
    if (this._config?.entry) msg.entry = this._config.entry;
    try {
      this._unsub = await this._hass.connection.subscribeMessage((data) => {
        this._data = data;
        this._error = "";
        if (!this._day || !data.hours?.[this._day]) this._day = data.latest_day;
        this._render();
      }, msg);
    } catch (err) {
      this._error =
        err?.code === "not_found" || err?.code === "unknown_command"
          ? "No Smart Meter Texas meter is set up: add the Smart Meter Texas Energy integration first."
          : `Smart Meter Texas could not be read: ${err?.message || err}`;
      this._render();
    } finally {
      this._subscribing = false;
    }
  }

  _unsubscribe() {
    if (this._unsub) {
      const unsub = this._unsub;
      this._unsub = null;
      Promise.resolve(unsub()).catch(() => {});
    }
  }

  _resubscribe() {
    this._unsubscribe();
    this._data = null;
    this._day = null;
    if (this.isConnected && this._hass) this._subscribe();
  }

  _build() {
    if (this._built) return;
    this._built = true;
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        :host { display: block; }
        [hidden] { display: none !important; }
        ha-card { overflow: hidden; display: flex; flex-direction: column; height: 100%; }
        .head { display: flex; align-items: center; gap: 8px; padding: 12px 16px 4px; }
        .head .title { flex: 1; font-size: 1.25rem; font-weight: 500; color: var(--ha-card-header-color, var(--primary-text-color)); display: flex; align-items: center; gap: 8px; min-width: 0; }
        .head .title span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .head svg.logo { width: 28px; height: 28px; flex: none; }
        .error { margin: 8px 16px; padding: 8px 12px; border-radius: 8px; background: rgba(var(--rgb-error-color, 219, 68, 55), 0.12); color: var(--error-color, #db4437); font-size: 0.9rem; }
        .alert { margin: 8px 16px 0; padding: 8px 12px; border-radius: 8px; background: rgba(var(--rgb-warning-color, 255, 166, 0), 0.14); font-size: 0.85rem; }
        .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 8px; padding: 8px 16px; }
        .tile { border: 1px solid var(--divider-color); border-radius: 10px; padding: 8px 10px; min-width: 0; }
        .tile .l { font-size: 0.8rem; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .tile .v { font-size: 1.35rem; font-weight: 500; margin-top: 2px; white-space: nowrap; }
        .tile .v small { font-size: 0.8rem; font-weight: 400; color: var(--secondary-text-color); }
        .tile .c { font-size: 0.95rem; color: var(--primary-text-color); }
        .tile .s { font-size: 0.75rem; color: var(--secondary-text-color); margin-top: 2px; }
        .bill { grid-column: 1 / -1; font-size: 0.75rem; color: var(--secondary-text-color); }
        .tile.proj { border-style: dashed; }
        .up { color: var(--warning-color, #ffa600); }
        .down { color: var(--success-color, #43a047); }
        h3 { margin: 0; padding: 10px 16px 0; font-size: 0.95rem; font-weight: 500; display: flex; justify-content: space-between; gap: 8px; }
        h3 .muted { font-weight: 400; }
        .chartwrap { padding: 4px 12px 0 8px; }
        svg.chart { width: 100%; height: auto; display: block; }
        svg.chart text.ax { font-size: 11px; fill: var(--secondary-text-color); }
        svg.chart .pick { cursor: pointer; }
        svg.chart rect.hit:hover { fill: rgba(127, 127, 127, 0.08); }
        .legend { font-size: 0.75rem; color: var(--secondary-text-color); padding: 2px 16px 0; }
        .legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; vertical-align: -1px; margin: 0 4px 0 8px; background: ${SMT_COLORS.bar}; }
        .legend i.est { opacity: 0.45; }
        .legend i.sel { background: ${SMT_COLORS.selected}; }
        .legend i.typ { background: none; border-top: 2px dashed var(--secondary-text-color); height: 0; border-radius: 0; vertical-align: 3px; }
        .legend i.tmp { background: ${SMT_COLORS.temp}; height: 3px; vertical-align: 3px; }
        .muted { color: var(--secondary-text-color); }
        .empty { padding: 16px; text-align: center; color: var(--secondary-text-color); }
        .foot { padding: 8px 16px 10px; font-size: 0.75rem; color: var(--secondary-text-color); }
      </style>
      <ha-card>
        <div class="head"></div>
        <div class="error" hidden></div>
        <div class="alert" hidden></div>
        <div class="tiles" hidden></div>
        <div class="daily" hidden></div>
        <div class="hourly" hidden></div>
        <div class="months" hidden></div>
        <div class="foot"></div>
      </ha-card>`;
    this._el = {
      head: root.querySelector(".head"),
      error: root.querySelector(".error"),
      tiles: root.querySelector(".tiles"),
      daily: root.querySelector(".daily"),
      hourly: root.querySelector(".hourly"),
      months: root.querySelector(".months"),
      alert: root.querySelector(".alert"),
      foot: root.querySelector(".foot"),
    };
    root.addEventListener("click", (ev) => {
      const pick = ev.composedPath().find((n) => n instanceof Element && n.dataset?.day);
      if (pick && this._data?.hours?.[pick.dataset.day]) {
        this._day = pick.dataset.day;
        this._render();
      }
    });
  }

  _render() {
    if (!this._config) return;
    this._build();
    const c = this._config;
    const data = this._data;
    const el = this._el;
    const title = c.title ?? data?.title ?? "Smart Meter Texas";
    el.head.innerHTML = `<div class="title">${SMT_LOGO_SVG}<span>${smtEsc(title)}</span></div>`;
    el.head.hidden = !title;
    const error =
      this._error || (data && data.available === false ? "Smart Meter Texas did not answer at the last reading: the data may be old." : "");
    el.error.textContent = error;
    el.error.hidden = !error;
    if (!data) {
      el.tiles.hidden = el.daily.hidden = el.hourly.hidden = el.months.hidden = el.alert.hidden = true;
      el.foot.textContent = this._error ? "" : "Loading…";
      return;
    }
    if (!data.latest_day) {
      el.tiles.hidden = el.hourly.hidden = el.months.hidden = true;
      el.daily.hidden = false;
      el.daily.innerHTML = `<div class="empty">No usage yet: Smart Meter Texas posts each day about a day later. The history is being read.</div>`;
      el.foot.textContent = this._footer();
      return;
    }
    this._renderAlert();
    this._renderTiles();
    this._renderDaily();
    this._renderHourly();
    this._renderMonths();
    el.foot.textContent = this._footer();
  }

  // The unusual-use warning: what was high on the latest complete day, against the typical day.
  _renderAlert() {
    const el = this._el;
    const u = this._data.unusual;
    el.alert.hidden = !this._config.show_alerts || !u?.is_unusual;
    if (el.alert.hidden) return;
    const date = smtDate(u.date);
    const when = date ? date.toLocaleDateString(this._locale(), { weekday: "short", month: "short", day: "numeric" }) : u.date;
    const parts = [];
    if (u.reasons.includes("day")) parts.push(`${this._kwh(u.kwh)} kWh, typical ${this._kwh(u.typical_kwh)}`);
    if (u.reasons.includes("hours") && u.high_hours?.length) {
      // Back-to-back hours as one span (5p–8p covers 5, 6 and 7 p.m.), the others one by one.
      const spans = [];
      for (const { hour } of u.high_hours) {
        const span = spans[spans.length - 1];
        if (span && hour === span[1] + 1) span[1] = hour;
        else spans.push([hour, hour]);
      }
      parts.push(`high ${spans.map(([a, b]) => (a === b ? smtHourLabel(a) : `${smtHourLabel(a)}–${smtHourLabel((b + 1) % 24)}`)).join(", ")}`);
    }
    const b = this._data.baseload || {};
    if (u.reasons.includes("baseload_up")) parts.push(`always-on load up ${b.change_percent}% (${b.watts} W)`);
    if (u.reasons.includes("baseload_down")) parts.push(`always-on load down ${Math.abs(b.change_percent)}% (${b.watts} W)`);
    el.alert.textContent = `⚠ Unusual use on ${when}: ${parts.join(" · ")}`;
  }

  // The last 13 calendar months, this month against the same days last month and last year.
  _renderMonths() {
    const el = this._el;
    const months = this._data.months || [];
    el.months.hidden = !this._config.show_months || months.filter((m) => m.kwh !== null).length < 2;
    if (el.months.hidden) return;
    const label = (iso, opts) => {
      const [y, m] = iso.split("-").map(Number);
      return new Date(y, m - 1, 1).toLocaleDateString(this._locale(), opts);
    };
    const byMonth = Object.fromEntries(months.map((m) => [m.month, m]));
    const bars = months.map((m) => {
      const [y, mo] = m.month.split("-").map(Number);
      const before = byMonth[`${y - 1}-${String(mo).padStart(2, "0")}`];
      const money = this._money(m.cost);
      const partial = m.kwh !== null && m.days_with_data < m.days;
      return {
        value: m.kwh,
        estimated: partial,
        label: label(m.month, { month: "narrow" }),
        title: `${label(m.month, { month: "long", year: "numeric" })}: ${
          m.kwh === null ? "no data" : `${this._kwh(m.kwh)} kWh${money ? ` · ${money}` : ""}${partial ? ` (${m.days_with_data} of ${m.days} days)` : ""}`
        }${before && before.kwh !== null && !partial ? ` · ${this._kwh(before.kwh)} kWh a year before` : ""}`,
      };
    });
    const mo = this._data.month || {};
    const vs = [];
    const pct = (a, b) => (b > 0 ? Math.round(((a - b) / b) * 100) : null);
    const lm = mo.last_month_kwh != null ? pct(mo.kwh, mo.last_month_kwh) : null;
    const ly = mo.last_year_kwh != null ? pct(mo.kwh, mo.last_year_kwh) : null;
    const arrow = (p) => `<span class="${p > 0 ? "up" : "down"}">${p > 0 ? "▲" : "▼"}${Math.abs(p)}%</span>`;
    if (lm) vs.push(`${arrow(lm)} vs last month`);
    if (ly) vs.push(`${arrow(ly)} vs last year`);
    el.months.innerHTML = `<h3><span>Months</span><span class="muted">${
      mo.kwh != null ? `This month ${this._kwh(mo.kwh)} kWh${vs.length ? ` · ${vs.join(" · ")}` : ""}` : "kWh"
    }</span></h3>
      <div class="chartwrap">${smtBars(bars, { height: 120 })}</div>
      ${vs.length ? `<div class="legend">Against the same days of last month and of last year.</div>` : ""}`;
  }

  _money(v) {
    if (v === null || v === undefined || !this._config.show_cost || !this._data?.priced) return "";
    try {
      return new Intl.NumberFormat(this._locale(), { style: "currency", currency: this._data.currency || "USD" }).format(v);
    } catch (e) {
      return `$${Number(v).toFixed(2)}`;
    }
  }

  // A temperature as shown, or null when there is none or it is turned off.
  _temp(v) {
    if (v === null || v === undefined || !Number.isFinite(Number(v)) || !this._config.show_temperature) return null;
    return `${Math.round(Number(v))}${this._data?.temperature_unit || "°"}`;
  }

  _kwh(v) {
    if (v === null || v === undefined) return "–";
    const n = Number(v);
    return n.toLocaleString(this._locale(), { maximumFractionDigits: n < 100 ? 1 : 0 });
  }

  _range(a, b) {
    const f = { month: "short", day: "numeric" };
    const da = smtDate(a);
    const db = smtDate(b);
    if (!da) return "";
    const sa = da.toLocaleDateString(this._locale(), f);
    return db && b !== a ? `${sa} – ${db.toLocaleDateString(this._locale(), f)}` : sa;
  }

  _renderTiles() {
    const el = this._el;
    const d = this._data;
    el.tiles.hidden = !this._config.show_summary;
    if (el.tiles.hidden) return;
    const tile = (label, kwh, cost, sub, cls = "", extra = "") =>
      `<div class="tile ${cls}"><div class="l">${smtEsc(label)}</div><div class="v">${this._kwh(kwh)} <small>kWh</small>${extra}</div>
        ${this._money(cost) ? `<div class="c">${smtEsc(this._money(cost))}</div>` : ""}<div class="s">${smtEsc(sub)}</div></div>`;
    const lw = d.last_week || {};
    const tw = d.this_week || {};
    const cy = d.cycle || {};
    // This week against last week, day for day.
    let trend = "";
    const twDays = tw.start && tw.end ? Math.round((smtDate(tw.end) - smtDate(tw.start)) / 86400000) + 1 : 0;
    if (twDays === 7 && lw.kwh > 0 && tw.kwh !== undefined) {
      const pct = Math.round(((tw.kwh - lw.kwh) / lw.kwh) * 100);
      if (pct) trend = ` <small class="${pct > 0 ? "up" : "down"}">${pct > 0 ? "▲" : "▼"}${Math.abs(pct)}%</small>`;
    }
    el.tiles.innerHTML = [
      tile("Last week", lw.kwh, lw.cost, this._range(lw.start, lw.end)),
      tile("This week", tw.kwh, tw.cost, `${this._range(tw.start, tw.end)}${twDays && twDays < 7 ? ` · ${twDays} of 7 days` : ""}`, "", trend),
      tile("Billing cycle", cy.kwh, cy.cost, `${this._range(cy.start, d.latest_day)}${this._lastYear(cy)} · ${
        cy.days_with_data != null && cy.days_with_data < cy.days_elapsed
          ? `${cy.days_with_data} of ${cy.days_elapsed} days read`
          : `day ${cy.days_elapsed ?? "?"} of ${cy.days ?? "?"}`
      }`),
      tile("Projected", cy.projected_kwh, cy.projected_cost, this._projectedNote(cy, d), "proj"),
      this._billLine(cy),
    ].join("");
  }

  // The cycle so far against the same days last year.
  _lastYear(cy) {
    if (!(cy.last_year_kwh > 0) || cy.kwh === null || cy.kwh === undefined) return "";
    const pct = Math.round(((cy.kwh - cy.last_year_kwh) / cy.last_year_kwh) * 100);
    return pct === 0 ? " · same as last year" : ` · ${pct > 0 ? "+" : "−"}${Math.abs(pct)}% vs last year`;
  }

  // The projection's caption: the range, then the credit or fee it counts and the average price, when priced.
  _projectedNote(cy, d) {
    const parts = [`${this._range(cy.start, cy.end)} at this pace`];
    const adj = cy.projected_credit_or_fee;
    if (this._money(adj) && adj) parts.push(adj < 0 ? `with ${this._money(-adj)} credit` : `with ${this._money(adj)} minimum fee`);
    if (this._money(d.average_price) && d.average_price) parts.push(`${(d.average_price * 100).toFixed(1)}¢/kWh`);
    return parts.join(" · ");
  }

  // The cycle so far as the bill will list it, and how far the credit is.
  _billLine(cy) {
    const b = cy.breakdown;
    if (!b || !this._money(b.total)) return "";
    const items = [
      ["Energy", b.energy_charge],
      ["Base", b.base_charge],
      ["Delivery", b.delivery_charges],
      [b.credit_or_fee < 0 ? "Credit" : "Minimum fee", b.credit_or_fee],
      ["Taxes and fees", b.taxes_and_fees],
    ].filter(([, v]) => v);
    let text = items.map(([l, v]) => `${l} ${this._money(v)}`).join(" · ");
    if (cy.kwh_to_credit) text += ` · credit in ${this._kwh(cy.kwh_to_credit)} kWh`;
    return text ? `<div class="bill">${smtEsc(`This cycle: ${text}`)}</div>` : "";
  }

  _renderDaily() {
    const el = this._el;
    const c = this._config;
    el.daily.hidden = !c.show_daily;
    if (el.daily.hidden) return;
    const days = smtDays(this._data, c.days);
    const bars = days.map((d) => {
      const date = smtDate(d.date);
      const money = this._money(d.cost);
      const temp = this._temp(d.temp);
      return {
        key: d.date,
        value: d.kwh,
        estimated: d.estimated,
        temp: temp === null ? null : d.temp,
        label: date ? String(date.getDate()) : "",
        title: `${date ? date.toLocaleDateString(this._locale(), { weekday: "short", month: "short", day: "numeric" }) : d.date}: ${
          d.kwh === null ? "no data" : `${this._kwh(d.kwh)} kWh${money ? ` · ${money}` : ""}${d.estimated ? " (estimated)" : ""}${d.complete ? "" : " (incomplete)"}`
        }${temp !== null ? ` · ${temp} average` : ""}`,
      };
    });
    const withTemp = bars.some((b) => b.temp !== null && b.temp !== undefined);
    const every = days.length > 31 ? 4 : days.length > 16 ? 2 : 1;
    el.daily.innerHTML = `<h3><span>Daily use</span><span class="muted">kWh</span></h3>
      <div class="chartwrap">${smtBars(bars, { selected: c.show_hourly ? this._day : null, labelEvery: every, clickable: c.show_hourly, tempUnit: this._data.temperature_unit || "" })}</div>
      <div class="legend"><i></i>actual<i class="est"></i>estimated${c.show_hourly ? `<i class="sel"></i>shown below (tap a day)` : ""}${
        withTemp ? `<i class="tmp"></i>outdoor temperature` : ""
      }</div>`;
  }

  _renderHourly() {
    const el = this._el;
    const c = this._config;
    const row = this._data.hours?.[this._day];
    el.hourly.hidden = !c.show_hourly || !row;
    if (el.hourly.hidden) return;
    const day = (this._data.days || []).find((d) => d.date === this._day) || {};
    const date = smtDate(this._day);
    const bars = row.map(([hour, kwh, est, t]) => ({
      value: kwh,
      estimated: est,
      temp: this._temp(t) === null ? null : t,
      label: hour % 6 === 0 ? smtHourLabel(hour) : "",
      title: `${smtHourLabel(hour)}: ${kwh === null ? "no data" : `${this._kwh(kwh)} kWh`}${est ? " (estimated)" : ""}${
        this._temp(t) !== null ? ` · ${this._temp(t)}` : ""
      }`,
    }));
    const money = this._money(day.cost);
    const weekday = date ? date.getDay() : 1;
    const typical = c.show_typical ? this._data.typical?.[weekday === 0 || weekday === 6 ? "weekend" : "weekday"] || null : null;
    el.hourly.innerHTML = `<h3><span>${smtEsc(date ? date.toLocaleDateString(this._locale(), { weekday: "long", month: "long", day: "numeric" }) : this._day)}</span>
      <span class="muted">${this._kwh(day.kwh)} kWh${money ? ` · ${smtEsc(money)}` : ""}</span></h3>
      <div class="chartwrap">${smtBars(bars, { height: 130, tempUnit: this._data.temperature_unit || "", typical }).replace('class="chart"', 'class="chart hourly"')}</div>
      ${typical ? `<div class="legend"><i class="typ"></i>typical ${weekday === 0 || weekday === 6 ? "weekend" : "weekday"} (last 4 weeks)</div>` : ""}`;
  }

  _footer() {
    const d = this._data;
    const parts = [];
    if (d.data_through) {
      const t = new Date(d.data_through);
      parts.push(`Data through ${t.toLocaleString(this._locale(), { weekday: "short", month: "short", day: "numeric", hour: "numeric" })}`);
    }
    if (d.meter_reading) {
      parts.push(`Meter ${Number(d.meter_reading).toLocaleString(this._locale(), { maximumFractionDigits: 0 })} kWh${d.meter_read_at ? ` (${this._ago(d.meter_read_at)})` : ""}`);
    }
    if (d.baseload?.watts != null) {
      const b = d.baseload;
      parts.push(`Always on ${Number(b.watts).toLocaleString(this._locale())} W${b.change_percent ? ` (${b.change_percent > 0 ? "+" : "−"}${Math.abs(b.change_percent)}% on the week before)` : ""}`);
    }
    if (d.pending_days) parts.push(`Reading the history: ${d.pending_days} days to go`);
    parts.push("Smart Meter Texas");
    return parts.join(" · ");
  }

  _locale() {
    return this._hass?.locale?.language || this._hass?.language || undefined;
  }

  /** "5 minutes ago", "yesterday" ... in Home Assistant's language. */
  _ago(iso) {
    const t = Date.parse(iso);
    if (!iso || Number.isNaN(t)) return "";
    const s = Math.round((t - Date.now()) / 1000);
    const abs = Math.abs(s);
    const fmt = new Intl.RelativeTimeFormat(this._locale(), { numeric: "auto" });
    if (abs < 45) return fmt.format(0, "second");
    if (abs < 3600) return fmt.format(Math.round(s / 60), "minute");
    if (abs < 86400) return fmt.format(Math.round(s / 3600), "hour");
    return fmt.format(Math.round(s / 86400), "day");
  }
}

const SMT_LABELS = {
  entry: "Meter",
  title: "Title",
  days: "Days in the daily chart",
  show_summary: "Show the weeks and the billing cycle",
  show_daily: "Show the daily chart",
  show_hourly: "Show the hours of a day",
  show_cost: "Show the costs",
  show_temperature: "Show the outdoor temperature",
  show_typical: "Show the typical day on the hours",
  show_months: "Show the months",
  show_alerts: "Show unusual use",
};
const SMT_HELPERS = {
  title: "Empty for the meter's name.",
  show_cost: "When the integration has prices.",
  show_temperature: "When the integration has a zone or a temperature sensor.",
};

/** The card's visual editor: Home Assistant's ha-form. */
class SmartMeterTexasCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (this._form) this._form.hass = hass;
    if (first) this._loadEntries();
  }

  async _loadEntries() {
    try {
      const res = await this._hass.connection.sendMessagePromise({ type: "smartmetertexas/entries" });
      this._entries = res.entries || [];
      this._error = this._entries.length ? "" : "No meter is set up: add the Smart Meter Texas Energy integration first.";
    } catch (err) {
      this._entries = [];
      this._error = `Smart Meter Texas could not be read: ${err?.message || err}`;
    }
    this._render();
  }

  _schema() {
    const schema = [];
    if ((this._entries || []).length > 1) {
      schema.push({
        name: "entry",
        selector: { select: { mode: "dropdown", options: this._entries.map((e) => ({ value: e.entry_id, label: e.title })) } },
      });
    }
    schema.push(
      { name: "title", selector: { text: {} } },
      { name: "days", selector: { number: { min: 7, max: 62, step: 1, mode: "slider" } } },
      {
        type: "grid",
        name: "",
        schema: [
          { name: "show_summary", selector: { boolean: {} } },
          { name: "show_daily", selector: { boolean: {} } },
          { name: "show_hourly", selector: { boolean: {} } },
          { name: "show_cost", selector: { boolean: {} } },
          { name: "show_temperature", selector: { boolean: {} } },
          { name: "show_typical", selector: { boolean: {} } },
          { name: "show_months", selector: { boolean: {} } },
          { name: "show_alerts", selector: { boolean: {} } },
        ],
      },
    );
    return schema;
  }

  _render() {
    if (!this._config) return;
    if (!this._form) {
      this._alert = document.createElement("ha-alert");
      this._alert.setAttribute("alert-type", "warning");
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => SMT_LABELS[s.name] ?? s.name;
      this._form.computeHelper = (s) => SMT_HELPERS[s.name];
      this._form.addEventListener("value-changed", (ev) => this._changed(ev.detail.value));
      this.append(this._alert, this._form);
    }
    this._alert.textContent = this._error || "";
    this._alert.style.display = this._error ? "" : "none";
    const c = this._config;
    this._form.hass = this._hass;
    this._form.schema = this._schema();
    this._form.data = {
      days: 14,
      ...c,
      show_summary: c.show_summary !== false,
      show_daily: c.show_daily !== false,
      show_hourly: c.show_hourly !== false,
      show_cost: c.show_cost !== false,
      show_temperature: c.show_temperature !== false,
      show_typical: c.show_typical !== false,
      show_months: c.show_months !== false,
      show_alerts: c.show_alerts !== false,
    };
  }

  _changed(value) {
    const config = { ...this._config, ...value };
    // Defaults are left out, so the YAML stays short.
    for (const key of ["show_summary", "show_daily", "show_hourly", "show_cost", "show_temperature", "show_typical", "show_months", "show_alerts"]) {
      if (config[key] !== false) delete config[key];
    }
    if (!value.entry || (this._entries || []).length < 2) delete config.entry;
    if (config.title === "" || config.title === null) delete config.title;
    config.days = Number(config.days ?? 14);
    this._config = config;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
  }
}

if (!customElements.get("smartmetertexas-card-editor")) {
  customElements.define("smartmetertexas-card-editor", SmartMeterTexasCardEditor);
}
if (!customElements.get("smartmetertexas-card")) {
  customElements.define("smartmetertexas-card", SmartMeterTexasCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "smartmetertexas-card",
    name: "Smart Meter Texas",
    description: "A Texas meter's use from Smart Meter Texas: the weeks, the billing cycle and its projection, daily and hourly charts.",
    preview: true,
    documentationURL: "https://github.com/jcassar/ha-smartmetertexas/blob/main/docs/card.md",
  });
}
// The icon smartmetertexas:logo: a dashboard's sidebar icon, or any icon field.
window.customIcons = window.customIcons || {};
if (!window.customIcons.smartmetertexas) {
  window.customIcons.smartmetertexas = {
    getIcon: async (name) => (name === "logo" ? { path: SMT_LOGO_PATH, viewBox: "0 0 512 512" } : undefined),
    getIconList: async () => [{ name: "logo", keywords: ["smart meter texas", "energy", "electricity"] }],
  };
}
// For the tests (Node); harmless in the browser.
if (typeof globalThis !== "undefined") globalThis.__smartmetertexas = { smtBars, smtNiceMax, smtHourLabel, smtDays, smtDate, SMT_LOGO_PATH };
