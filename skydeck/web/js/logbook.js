/** The logbook: career, totals, landing trends and lists. */

import { api, el, icon } from "./api.js";
import { drawCareer } from "./career.js";
import { distance, duration, number } from "./format.js";
import { showFlight } from "./replay.js";
import { day, drawTrends } from "./trends.js";

const LANDINGS_LISTED = 100;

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

/** Sum up flights the way the logbook shows them. */
function summarise(flights, landings) {
  const airports = new Set([...flights.map((f) => f.departure), ...landings.map((l) => l.airport)].filter(Boolean));
  const sum = (name) => flights.reduce((total, f) => total + f[name], 0);
  const favourite = mostCommon(flights, (f) => f.aircraft, (f) => f.air_s);
  return {
    Flights: number(flights.length),
    "Air time": duration(sum("air_s") / 60),
    Distance: distance(sum("distance_nm")),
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
let careers = [];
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
  drawTrends(landings);
  drawCareer(careers.find((c) => (shown === null ? c.operation === null : c.operation !== null && c.name === shown)));
  // Airlines come from the flight plan, so they add nothing within one virtual airline.
  document.getElementById("airlines-section").hidden = !book.airlines.length || shown !== null;
  rows(document.getElementById("airlines"), book.airlines.map((a) => ({
    title: a.name,
    note: a.flights === 1 ? "1 flight" : `${number(a.flights)} flights`,
    value: duration(a.air_s / 60),
    valueNote: distance(a.distance_nm),
  })), "");
  rows(document.getElementById("landings"), landings.slice(0, LANDINGS_LISTED).map((l) => ({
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
    valueNote: distance(f.distance_nm),
    open: () => showFlight(f.id),
  })), "Flights are logged automatically once you take off.");
}

/** Load and draw the logbook. */
export async function openLogbook() {
  try {
    [book, careers] = await Promise.all([api("logbook"), api("career")]);
  } catch (error) {
    document.getElementById("landing-chart").replaceChildren(el("p", { class: "empty", text: error.message }));
    return;
  }
  drawFilter();
  drawBook();
}
