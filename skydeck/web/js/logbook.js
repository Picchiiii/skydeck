/** The logbook: totals, landing chart and lists. */

import { api, el, icon } from "./api.js";
import { duration, number } from "./format.js";
import { showFlight } from "./replay.js";

const chart = document.getElementById("landing-chart");
const SVG = "http://www.w3.org/2000/svg";
const MAX_BARS = 40;

/** A date such as "25 Dec 2026". */
export const day = (iso) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

function svg(tag, attributes, text) {
  const element = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  if (text) element.textContent = text;
  return element;
}

/** Fill a list with rows: a title and a note on the left, a value and a note on the right. */
export function rows(target, entries, empty) {
  if (!entries.length) return target.replaceChildren(el("li", { class: "empty", text: empty }));
  target.replaceChildren(...entries.map(({ title, note, value = "", valueNote = "", open }) => {
    const parts = [
      el("span", { class: "main" }, el("b", { text: title }), el("small", { text: note })),
      el("span", { class: "num" }, el("b", { text: value }), el("small", { text: valueNote })),
    ];
    if (!open) return el("li", {}, ...parts);
    const button = el("button", { type: "button" }, ...parts, icon("next"));
    button.addEventListener("click", open);
    return el("li", {}, button);
  }));
}

function drawChart(landings) {
  if (!landings.length) {
    chart.replaceChildren(el("p", { class: "empty", text: "Your landings appear here after your first flight." }));
    return;
  }
  const width = chart.clientWidth;
  const [height, left, bottom, top] = [176, 40, 20, 10];
  const shown = landings.slice(0, MAX_BARS).reverse();
  const max = Math.max(400, Math.ceil(Math.max(...shown.map((l) => l.fpm)) / 200) * 200);
  const y = (fpm) => top + (height - top - bottom) * (1 - fpm / max);
  const slot = Math.min(48, (width - left) / shown.length);
  const barWidth = Math.min(24, Math.max(2, slot - 2));
  const plot = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": "Touchdown rate of recent landings. The list of landings below has the values." });
  for (let fpm = 0; fpm <= max; fpm += max / 4) {
    plot.append(svg("line", { x1: left, x2: width, y1: y(fpm), y2: y(fpm) }));
    plot.append(svg("text", { x: left - 8, y: y(fpm) + 4, "text-anchor": "end" }, String(fpm)));
  }
  plot.append(svg("text", { x: left, y: height - 3 }, "Oldest"));
  if (slot * shown.length > 120) plot.append(svg("text", { x: left + slot * shown.length, y: height - 3, "text-anchor": "end" }, "Latest"));
  const tip = el("div", { class: "tip", hidden: "" });
  shown.forEach((landing, i) => {
    const x = left + slot * i + (slot - barWidth) / 2;
    const tall = Math.max(1, y(0) - y(landing.fpm));
    const radius = Math.min(4, barWidth / 2, tall);
    const hit = svg("rect", { class: "hit", x: left + slot * i, y: 0, width: slot, height: height - bottom, tabindex: 0 });
    const show = () => {
      tip.textContent = `${number(landing.fpm)} ft/min, ${landing.label}, ${landing.airport ?? "unknown airport"}, ${day(landing.at)}`;
      tip.hidden = false;
      const half = tip.offsetWidth / 2;
      tip.style.left = `${Math.max(half, Math.min(width - half, x + barWidth / 2))}px`;
    };
    hit.addEventListener("pointerenter", show);
    hit.addEventListener("focus", show);
    for (const name of ["pointerleave", "blur"]) hit.addEventListener(name, () => (tip.hidden = true));
    plot.append(hit, svg("path", {
      class: "bar-mark",
      "pointer-events": "none",
      d: `M${x} ${y(0)}v${radius - tall}q0 ${-radius} ${radius} ${-radius}h${barWidth - 2 * radius}q${radius} 0 ${radius} ${radius}v${tall - radius}z`,
    }));
  });
  chart.replaceChildren(plot, tip);
}

/** Sum up flights the way the logbook shows them. */
function summarise(flights, landings) {
  const airports = new Set([...flights.map((f) => f.departure), ...landings.map((l) => l.airport)].filter(Boolean));
  const sum = (name) => flights.reduce((total, f) => total + f[name], 0);
  const favourite = mostCommon(flights, (f) => f.aircraft, (f) => f.air_s);
  return {
    Flights: number(flights.length),
    "Air time": duration(sum("air_s") / 60),
    Distance: `${number(sum("distance_nm"))} NM`,
    "Airports visited": number(airports.size),
    "Favourite aircraft": favourite ?? "None yet",
  };
}

function mostCommon(entries, key, weight = () => 1) {
  const totals = new Map();
  for (const entry of entries) {
    if (key(entry)) totals.set(key(entry), (totals.get(key(entry)) ?? 0) + weight(entry));
  }
  return [...totals].sort((a, b) => b[1] - a[1])[0]?.[0];
}

const best = (entries, value) => entries.reduce((top, entry) => (value(entry) > value(top) ? entry : top));
const routeOf = (f) => `${f.departure ?? "–"} to ${f.arrival ?? "–"}`;

function records(flights, landings) {
  if (!flights.length) return {};
  const longest = best(flights, (f) => f.air_s);
  const softest = landings.length && best(landings, (l) => -l.fpm);
  const average = landings.reduce((total, l) => total + l.fpm, 0) / landings.length;
  return {
    "Longest flight": `${duration(longest.air_s / 60)}, ${routeOf(longest)}`,
    ...(softest && {
      "Softest landing": `${number(softest.fpm)} ft/min${softest.airport ? `, ${softest.airport}` : ""}`,
      "Average landing": `${number(average)} ft/min`,
    }),
    "Highest altitude": `${number(Math.max(...flights.map((f) => f.max_alt_ft)))} ft`,
    "Most flown route": mostCommon(flights.filter((f) => f.departure && f.arrival), routeOf) ?? "None yet",
  };
}

const facts = (values) => Object.entries(values).map(([name, value]) =>
  el("div", {}, el("dt", { text: name }), el("dd", { text: value })));

let book;
let shown = null; // name of the virtual airline shown; null for all

function drawFilter() {
  const names = [...new Set(book.flights.map((f) => f.operation_name))].sort();
  if (!names.includes(shown)) shown = null;
  const filter = document.getElementById("operations");
  filter.hidden = names.length < 2;
  filter.replaceChildren(...[null, ...names].map((name) => {
    const button = el("button", { type: "button", "aria-pressed": String(name === shown), text: name ?? "All" });
    button.addEventListener("click", () => {
      shown = name;
      drawFilter();
      drawBook();
    });
    return button;
  }));
}

function drawBook() {
  const flights = book.flights.filter((f) => shown === null || f.operation_name === shown);
  const ids = new Set(flights.map((f) => f.id));
  const landings = book.landings.filter((l) => ids.has(l.flight_id));
  document.getElementById("totals").replaceChildren(...facts(summarise(flights, landings)));
  document.getElementById("records").replaceChildren(...facts(records(flights, landings)));
  document.getElementById("records-section").hidden = !flights.length;
  drawChart(landings);
  // Airlines come from the flight plan, so they add nothing within one virtual airline.
  document.getElementById("airlines-section").hidden = !book.airlines.length || shown !== null;
  rows(document.getElementById("airlines"), book.airlines.map((a) => ({
    title: a.name,
    note: a.flights === 1 ? "1 flight" : `${number(a.flights)} flights`,
    value: duration(a.air_s / 60),
    valueNote: `${number(a.distance_nm)} NM`,
  })), "");
  rows(document.getElementById("landings"), landings.map((l) => ({
    title: l.label,
    note: `${l.airport ?? "Unknown airport"}, ${day(l.at)}`,
    value: `${number(l.fpm)} ft/min`,
    valueNote: [`${l.score} of 100`, `${l.g_force.toFixed(2)} g`,
      ...(l.bounces ? [l.bounces === 1 ? "1 bounce" : `${l.bounces} bounces`] : [])].join(", "),
  })), "No landings yet.");
  rows(document.getElementById("flights"), flights.map((f) => ({
    title: routeOf(f),
    note: [f.operation_name, f.callsign, day(f.started_at)].filter(Boolean).join(", "),
    value: duration(f.air_s / 60),
    valueNote: `${number(f.distance_nm)} NM`,
    open: () => showFlight(f.id),
  })), "Flights are logged automatically once you take off.");
}

/** Load and draw the logbook. */
export async function openLogbook() {
  try {
    book = await api("logbook");
  } catch (error) {
    chart.replaceChildren(el("p", { class: "empty", text: error.message }));
    return;
  }
  drawFilter();
  drawBook();
}
