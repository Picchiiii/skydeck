/** The logbook: totals, landing chart and tables. */

import { api, el } from "./api.js";
import { duration, number } from "./format.js";

const chart = document.getElementById("landing-chart");
const SVG = "http://www.w3.org/2000/svg";
const MAX_BARS = 40;

const day = (iso) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

function svg(tag, attributes, text) {
  const element = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  if (text) element.textContent = text;
  return element;
}

function table(target, columns, rows, empty) {
  if (!rows.length) return target.replaceChildren(el("p", { class: "empty", text: empty }));
  const cell = (tag, column, value) => el(tag, column.num ? { class: "num" } : {}, value ?? "");
  target.replaceChildren(
    el("table", {},
      el("thead", {}, el("tr", {}, ...columns.map((c) => cell("th", c, c.name)))),
      el("tbody", {}, ...rows.map((row) => el("tr", {}, ...columns.map((c) => cell("td", c, c.value(row))))))),
  );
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
  const plot = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": "Touchdown rate of recent landings. The table below lists the values." });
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

/** Copy text. The clipboard API needs HTTPS, so the older way for the local network comes first. */
async function copy(text) {
  const area = el("textarea", { class: "sr", readonly: "" });
  area.value = text;
  document.body.append(area);
  area.select();
  const copied = document.execCommand("copy");
  area.remove();
  if (copied) return true;
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

/** A flight as text, for the report form of a virtual airline. */
function report(flight, landing) {
  const start = new Date(flight.started_at);
  const rows = [
    ["Flight", flight.callsign],
    ["Date", start.toISOString().slice(0, 10)],
    ["Off blocks", `${start.toISOString().slice(11, 16)} UTC`],
    ["From", flight.departure],
    ["To", flight.arrival],
    ["Aircraft", flight.aircraft],
    ["Block time", duration(flight.block_s / 60)],
    ["Air time", duration(flight.air_s / 60)],
    ["Distance", `${number(flight.distance_nm)} NM`],
    ["Fuel used", `${number(flight.fuel_used_kg)} kg`],
    ["Landing rate", landing && `-${landing.fpm} ft/min`],
  ];
  return rows.filter(([, value]) => value).map(([name, value]) => `${name}: ${value}`).join("\n");
}

function copyButton(flight, landings) {
  const button = el("button", { type: "button", text: "Copy report" });
  button.addEventListener("click", async () => {
    // The newest landing comes first, and it is the one that ended the flight.
    const done = await copy(report(flight, landings.find((l) => l.flight_id === flight.id)));
    document.getElementById("copy-message").textContent = done ? "Report copied" : "This browser does not allow copying.";
  });
  return button;
}

/** Load and draw the logbook. */
export async function openLogbook() {
  let data;
  try {
    data = await api("logbook");
  } catch (error) {
    chart.replaceChildren(el("p", { class: "empty", text: error.message }));
    return;
  }
  const { totals, airlines, flights, landings } = data;
  const summary = {
    Flights: number(totals.flights),
    "Air time": duration(totals.air_s / 60),
    Distance: `${number(totals.distance_nm)} NM`,
    "Airports visited": number(totals.airports),
    "Favourite aircraft": totals.favourite_aircraft ?? "None yet",
  };
  document.getElementById("totals").replaceChildren(
    ...Object.entries(summary).map(([name, value]) => el("div", {}, el("dt", { text: name }), el("dd", { text: value }))),
  );
  drawChart(landings);
  document.getElementById("airlines-section").hidden = !airlines.length;
  table(document.getElementById("airlines"), [
    { name: "Airline", value: (a) => a.name },
    { name: "Flights", num: true, value: (a) => number(a.flights) },
    { name: "Air time", num: true, value: (a) => duration(a.air_s / 60) },
    { name: "NM", num: true, value: (a) => number(a.distance_nm) },
  ], airlines, "");
  table(document.getElementById("landings"), [
    { name: "Date", value: (l) => day(l.at) },
    { name: "Airport", value: (l) => l.airport ?? "–" },
    { name: "Result", value: (l) => l.label },
    { name: "Score", num: true, value: (l) => l.score },
    { name: "Ft/min", num: true, value: (l) => number(l.fpm) },
    { name: "G", num: true, value: (l) => l.g_force.toFixed(2) },
    { name: "Bounces", num: true, value: (l) => l.bounces },
  ], landings, "No landings yet.");
  table(document.getElementById("flights"), [
    { name: "Date", value: (f) => day(f.started_at) },
    { name: "Flight", value: (f) => f.callsign ?? "–" },
    { name: "From", value: (f) => f.departure ?? "–" },
    { name: "To", value: (f) => f.arrival ?? "–" },
    { name: "Air time", num: true, value: (f) => duration(f.air_s / 60) },
    { name: "Block time", num: true, value: (f) => duration(f.block_s / 60) },
    { name: "NM", num: true, value: (f) => number(f.distance_nm) },
    { name: "Fuel, kg", num: true, value: (f) => number(f.fuel_used_kg) },
    { name: "Aircraft", value: (f) => f.aircraft ?? "–" },
    { name: "Report", value: (f) => copyButton(f, landings) },
  ], flights, "Flights are logged automatically once you take off.");
}
