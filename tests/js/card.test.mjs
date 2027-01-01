// The card's logic, rendering and editor, in Node with a tiny stand-in for the browser.
//
// Copyright (c) 2026 Cassar & Son Industries L.L.C.
// SPDX-License-Identifier: GPL-3.0-or-later

const defs = {};
class Node0 {
  constructor() {
    this.innerHTML = "";
    this.textContent = "";
    this.hidden = false;
    this.style = {};
    this.attrs = {};
  }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener() {}
  append() {}
}
globalThis.Element = Node0;
globalThis.HTMLElement = class extends Node0 {
  attachShadow() {
    const nodes = {};
    this.shadowRoot = { set innerHTML(v) {}, querySelector: (s) => (nodes[s] ||= new Node0()), addEventListener: (t, f) => (this._click = f) };
    this._nodes = nodes;
    return this.shadowRoot;
  }
  append() {}
  dispatchEvent(e) { (this.events ||= []).push(e); }
  get isConnected() { return false; }
};
globalThis.CustomEvent = class { constructor(t, o) { this.type = t; this.detail = o.detail; } };
globalThis.customElements = { get: (n) => defs[n], define: (n, c) => (defs[n] = c) };
globalThis.window = {};
globalThis.document = { createElement: (t) => (defs[t] ? new defs[t]() : Object.assign(new Node0(), { tag: t })) };
await import(new URL("../../custom_components/smartmetertexas/frontend/smartmetertexas-card.js", import.meta.url));
const Card = defs["smartmetertexas-card"], Editor = defs["smartmetertexas-card-editor"];
const { smtBars, smtNiceMax, smtHourLabel, smtDays, smtDate, SMT_LOGO_PATH } = globalThis.__smartmetertexas;
let failed = 0;
const ok = (c, m) => { if (!c) failed += 1; console.log(c ? "ok  " : "FAIL", m); };

ok(Card.getConfigElement() instanceof Editor, "getConfigElement gives the editor");
ok(window.customCards.some((c) => c.type === "smartmetertexas-card" && c.preview), "card picker entry with preview");
ok(Card.getStubConfig().days === 14, "stub config");
ok(SMT_LOGO_PATH.startsWith("M"), "logo path filled in by gen_logo");
const icon = await window.customIcons.smartmetertexas.getIcon("logo");
ok(icon.viewBox === "0 0 512 512" && (await window.customIcons.smartmetertexas.getIcon("x")) === undefined, "smartmetertexas:logo icon");

ok(smtNiceMax(0) === 1 && smtNiceMax(0.87) === 1 && smtNiceMax(3.2) === 4 && smtNiceMax(23) === 25 && smtNiceMax(140) === 150, "nice axis tops");
ok(smtHourLabel(0) === "12a" && smtHourLabel(6) === "6a" && smtHourLabel(12) === "12p" && smtHourLabel(18) === "6p", "hour labels");
ok(smtDate("2026-12-27").getDate() === 27 && smtDate("") === null, "local dates");
const svg = smtBars(
  [
    { key: "a", value: 2, label: "1", title: "<x>" },
    { key: "b", value: null, label: "2" },
    { key: "c", value: 4, estimated: true, label: "3" },
  ],
  { selected: "c", clickable: true },
);
ok(svg.includes('data-day="c"') && svg.includes("fill-opacity=\"0.45\"") && svg.includes("#8dc63f"), "bars: picked, estimated");
ok(svg.includes("&lt;x&gt;") && !svg.includes("<x>"), "bar titles are escaped");
ok((svg.match(/class="b/g) || []).length === 2, "no bar for a day without data");
ok(smtBars([]) === "", "no chart for no data");
ok(smtDays({ days: [1, 2, 3, 4] }, 2).join() === "3,4" && smtDays(null, 3).length === 0, "the last days");

let threw = false;
try { new Card().setConfig({ days: 3 }); } catch (e) { threw = true; }
ok(threw, "days out of range refused");

// Rendering.
const card = new Card();
card.setConfig({ days: 7 });
ok(card._el.foot.textContent === "Loading…", "loading before the data");
const days = [];
for (let d = 1; d <= 27; d += 1) days.push({ date: `2026-12-${String(d).padStart(2, "0")}`, kwh: 24.5, cost: 3.68, estimated: d === 27, complete: true });
const hours = { "2026-12-27": Array.from({ length: 24 }, (_, h) => [h, h > 16 && h < 22 ? 2 : 0.5, h === 20]), "2026-12-26": Array.from({ length: 24 }, (_, h) => [h, 1, false]) };
card._hass = { locale: { language: "en-US" } };
card._data = {
  title: "Lakeside", currency: "USD", priced: true, available: true, latest_day: "2026-12-27", data_through: "2026-12-28T06:00:00+00:00",
  meter_reading: 34079.25, meter_read_at: new Date().toISOString(), pending_days: 3,
  this_week: { start: "2026-12-27", end: "2026-12-27", kwh: 24.5, cost: 3.68 },
  last_week: { start: "2026-12-20", end: "2026-12-26", kwh: 171.5, cost: 25.73 },
  cycle: { start: "2026-12-05", end: "2027-01-04", days: 31, days_elapsed: 23, days_with_data: 23, kwh: 563.5, cost: 84.53, projected_kwh: 759.5, projected_cost: 113.93 },
  days, hours,
};
card._day = "2026-12-27";
card._render();
const el = card._el;
ok(el.head.innerHTML.includes("Lakeside") && el.head.innerHTML.includes("<svg"), "header: logo and the meter's name");
ok(el.tiles.innerHTML.includes("Last week") && el.tiles.innerHTML.includes("$25.73") && el.tiles.innerHTML.includes("day 23 of 31"), "tiles");
card._data.cycle = { ...card._data.cycle, days_with_data: 9 };
card._render();
ok(el.tiles.innerHTML.includes("9 of 23 days read"), "cycle still being read");
card._data.cycle = {
  ...card._data.cycle,
  projected_credit_or_fee: -11,
  kwh_to_credit: 38.5,
  breakdown: { energy_charge: 50.1, base_charge: 0, delivery_charges: 30.2, credit_or_fee: 0, taxes_and_fees: 8.03, total: 88.33 },
};
card._data.average_price = 0.1234;
card._render();
ok(el.tiles.innerHTML.includes("This cycle: Energy $50.10 · Delivery $30.20 · Taxes and fees $8.03 · credit in 38.5 kWh"), "bill line");
ok(el.tiles.innerHTML.includes("with $11.00 credit · 12.3¢/kWh"), "projection: credit and average price");
card._data.cycle = { ...card._data.cycle, projected_credit_or_fee: 9.95, kwh_to_credit: null, breakdown: { ...card._data.cycle.breakdown, credit_or_fee: 9.95 } };
card._render();
ok(el.tiles.innerHTML.includes("with $9.95 minimum fee") && el.tiles.innerHTML.includes("Minimum fee $9.95"), "minimum fee");
// Outdoor temperature: a line over each chart with its own scale, in the tooltips and the legend.
card._data.temperature_unit = "°F";
card._data.days = card._data.days.map((d, i) => ({ ...d, temp: i % 5 === 0 ? null : 50 + i }));
card._data.hours["2026-12-27"] = card._data.hours["2026-12-27"].map(([h, k, e]) => [h, k, e, 40 + h]);
card._render();
ok(el.daily.innerHTML.includes('class="temp"') && el.daily.innerHTML.includes("outdoor temperature") && el.daily.innerHTML.includes("average"), "daily temperature line");
ok((el.daily.innerHTML.match(/ M/g) || []).length === 0 && el.daily.innerHTML.includes("M") && el.daily.innerHTML.includes('class="ax tax"'), "temperature scale");
ok(el.hourly.innerHTML.includes('class="temp"') && el.hourly.innerHTML.includes("· 60°F"), "hourly temperature");
card._config = { ...card._config, show_temperature: false };
card._render();
ok(!el.daily.innerHTML.includes('class="temp"') && !el.hourly.innerHTML.includes('class="temp"'), "temperature turned off");
card._config = { ...card._config, show_temperature: true };
card._data.days = card._data.days.map((d) => ({ ...d, temp: null }));
card._render();
ok(!el.daily.innerHTML.includes('class="temp"') && !el.daily.innerHTML.includes("outdoor temperature"), "no temperature, no line");
// Comparisons: the months, this month against before, the cycle against last year, the typical day.
card._data.months = [
  { month: "2025-12", kwh: 300, cost: 40, days_with_data: 31, days: 31 },
  { month: "2026-01", kwh: null, cost: null, days_with_data: 0, days: 31 },
  { month: "2026-11", kwh: 250, cost: 35, days_with_data: 30, days: 30 },
  { month: "2026-12", kwh: 200, cost: 28, days_with_data: 27, days: 31 },
];
card._data.month = { start: "2026-12-01", end: "2026-12-27", kwh: 200, last_month_kwh: 220, last_year_kwh: 180 };
card._data.cycle = { ...card._data.cycle, kwh: 563.5, last_year_kwh: 500 };
card._data.typical = { weekday: Array.from({ length: 24 }, () => 0.4), weekend: Array.from({ length: 24 }, (_, h) => (h < 3 ? null : 0.6)) };
card._render();
ok(!el.months.hidden && el.months.innerHTML.includes("This month 200 kWh") && el.months.innerHTML.includes("▼9%</span> vs last month") && el.months.innerHTML.includes("▲11%</span> vs last year"), "months header");
ok(el.months.innerHTML.includes("300 kWh a year before") === false && el.months.innerHTML.includes("27 of 31 days"), "partial month, no year-before for it");
ok(el.months.innerHTML.includes("December 2026") && el.months.innerHTML.includes("November 2026: 250 kWh"), "month titles");
ok(el.tiles.innerHTML.includes("+13% vs last year"), "cycle against last year");
card._data.cycle = { ...card._data.cycle, kwh: 500 };
card._render();
ok(el.tiles.innerHTML.includes("same as last year"), "cycle same as last year");
ok(el.hourly.innerHTML.includes('class="typ"') && el.hourly.innerHTML.includes("typical weekend"), "typical weekend on a Sunday");
card._day = "2026-12-26";
card._render();
ok(el.hourly.innerHTML.includes("typical weekend"), "Saturday");
card._data.hours["2026-12-24"] = card._data.hours["2026-12-26"];
card._day = "2026-12-24";
card._render();
ok(el.hourly.innerHTML.includes("typical weekday"), "a Thursday");
card._config = { ...card._config, show_typical: false, show_months: false };
card._render();
ok(!el.hourly.innerHTML.includes('class="typ"') && el.months.hidden, "typical and months turned off");
card._config = { ...card._config, show_months: true };
card._data.months = [card._data.months[3]];
card._data.month = { kwh: 200 };
card._render();
ok(el.months.hidden, "one month: no chart");
card._day = "2026-12-27";
card._render();
// Unusual use and the always-on load.
card._data.unusual = { date: "2026-12-27", is_unusual: true, reasons: ["day", "hours", "baseload_up"], kwh: 44.5, typical_kwh: 24.5, high_hours: [{ hour: 0 }, { hour: 12 }, { hour: 17 }, { hour: 18 }, { hour: 19 }, { hour: 23 }] };
card._data.baseload = { watts: 1000, change_percent: 100 };
card._render();
ok(!el.alert.hidden && el.alert.textContent === "⚠ Unusual use on Sun, Dec 27: 44.5 kWh, typical 24.5 · high 12a, 12p, 5p–8p, 11p · always-on load up 100% (1000 W)", "unusual warning");
ok(el.foot.textContent.includes("Always on 1,000 W (+100% on the week before)"), "always on in the footer");
card._data.unusual = { ...card._data.unusual, reasons: ["hours", "baseload_down"], high_hours: [{ hour: 3 }] };
card._data.baseload = { watts: 100, change_percent: -80 };
card._render();
ok(el.alert.textContent === "⚠ Unusual use on Sun, Dec 27: high 3a · always-on load down 80% (100 W)" && el.foot.textContent.includes("(−80%"), "one hour, load down");
card._config = { ...card._config, show_alerts: false };
card._render();
ok(el.alert.hidden, "alerts turned off");
card._config = { ...card._config, show_alerts: true };
card._data.unusual = { ...card._data.unusual, is_unusual: false };
card._data.baseload = { watts: 500, change_percent: 0 };
card._render();
ok(el.alert.hidden && el.foot.textContent.includes("Always on 500 W ·"), "a normal day");
ok(el.tiles.innerHTML.includes("Projected") && el.tiles.innerHTML.includes(">760 <small>"), "projection");
ok((el.daily.innerHTML.match(/class="b/g) || []).length === 7, "7 days in the daily chart");
ok(el.hourly.innerHTML.includes("Sunday, December 27") && (el.hourly.innerHTML.match(/class="b"/g) || []).length === 24, "the picked day's 24 hours");
ok(el.foot.textContent.includes("Meter 34,079 kWh") && el.foot.textContent.includes("3 days to go"), "footer");

// Picking a day.
card._click({ composedPath: () => [{ dataset: { day: "2026-12-26" } }].map((o) => Object.assign(new Node0(), o)) });
ok(el.hourly.innerHTML.includes("December 26"), "a tap on a day shows its hours");

// Without costs, without the summary.
card.setConfig({ days: 7, show_cost: false, show_summary: false, title: "" });
ok(!el.daily.innerHTML.includes("$") && el.tiles.hidden && el.head.hidden, "no costs, no tiles, no title");
card._data.available = false;
card._render();
ok(!el.error.hidden && el.error.textContent.includes("may be old"), "stale data warned");
card._data = { title: "x", latest_day: null, days: [], hours: {} };
card._render();
ok(el.daily.innerHTML.includes("No usage yet"), "no usage yet");

// Subscribing.
const sub = new Card();
sub.setConfig({ entry: "abc" });
let sent;
sub._hass = { connection: { subscribeMessage: async (cb, msg) => { sent = msg; cb(card._data); return () => {}; } } };
await sub._subscribe();
ok(sent.type === "smartmetertexas/subscribe" && sent.entry === "abc", "subscribes to the named meter");
const bad = new Card();
bad.setConfig({});
bad._hass = { connection: { subscribeMessage: async () => { throw { code: "not_found" }; } } };
await bad._subscribe();
ok(bad._el.error.textContent.includes("add the Smart Meter Texas Energy integration"), "not set up message");

// The editor.
const ed = new Editor();
ed.hass = { connection: { sendMessagePromise: async () => ({ entries: [{ entry_id: "1", title: "A" }, { entry_id: "2", title: "B" }] }) } };
await new Promise((r) => setTimeout(r, 0));
ed.setConfig({ type: "custom:smartmetertexas-card" });
ok(ed._form.schema[0].name === "entry", "meter picker with two meters");
ok(ed._form.data.days === 14 && ed._form.data.show_cost === true, "editor defaults");
ed._changed({ entry: "2", title: "", days: 30, show_cost: false, show_daily: true });
const cfg = ed.events.at(-1).detail.config;
ok(cfg.entry === "2" && cfg.days === 30 && cfg.show_cost === false && !("show_daily" in cfg) && !("title" in cfg), "editor keeps the YAML short");
const ed1 = new Editor();
ed1.hass = { connection: { sendMessagePromise: async () => ({ entries: [] }) } };
await new Promise((r) => setTimeout(r, 0));
ed1.setConfig({});
ok(ed1._alert.textContent.includes("No meter is set up"), "editor: no meter");

console.log(failed ? `${failed} failed` : "all passed");
process.exit(failed ? 1 : 0);
