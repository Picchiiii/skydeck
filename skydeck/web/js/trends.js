/** Landings over time, and averages by aircraft and airport. */

import { el } from "./api.js";
import { number } from "./format.js";

const byId = (id) => document.getElementById(id);
const chart = byId("landing-chart");
const SVG = "http://www.w3.org/2000/svg";
const MAX_SHOWN = 40;
const WINDOW = 5; // landings in the moving average
const LEVELS = [0, 500, 1000];
const HEIGHT = 190;

/** A date such as "25 Dec 2026". */
export const day = (iso) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

const stable = (ft) => (ft ? `Stable from ${number(ft)} ft` : "Not stable by 500 ft");

const METRICS = {
  fpm: {
    title: "Touchdown rate, ft/min",
    value: (l) => l.fpm,
    text: (l) => `${number(l.fpm)} ft/min, ${l.label}`,
    ticks: (values) => {
      const max = Math.max(400, Math.ceil(Math.max(...values) / 200) * 200);
      return [0, 1, 2, 3, 4].map((i) => [(max / 4) * i, number((max / 4) * i)]);
    },
  },
  score: {
    title: "Landing score, of 100",
    value: (l) => l.score,
    text: (l) => `${l.score} of 100, ${l.label}`,
    ticks: () => [0, 25, 50, 75, 100].map((v) => [v, String(v)]),
  },
  approach: {
    title: "Height from which the approach was stable",
    value: (l) => (l.approach_stable_ft === null ? null : LEVELS.indexOf(l.approach_stable_ft)),
    text: (l) => stable(l.approach_stable_ft),
    ticks: () => [[0, "Not"], [1, "500 ft"], [2, "1,000 ft"]],
    dots: true,
  },
};

let all = [];
let metric = "fpm";
let group = "aircraft";

function svg(tag, attributes, text) {
  const element = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  if (text) element.textContent = text;
  return element;
}

const mean = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;

function drawChart() {
  const { title, value, text, ticks, dots } = METRICS[metric];
  byId("trend-title").textContent = title;
  const wanted = [["aircraft", byId("trend-aircraft").value], ["airport", byId("trend-airport").value]];
  const landings = all.filter((l) => wanted.every(([name, chosen]) => !chosen || l[name] === chosen) && value(l) !== null).reverse();
  byId("trend-legend").hidden = dots || landings.length < WINDOW;
  if (!landings.length) {
    const reason = !all.length ? "Your landings appear here after your first flight."
      : dots ? "No approach was recorded for these landings." : "No landings match.";
    return chart.replaceChildren(el("p", { class: "empty", text: reason }));
  }
  const values = landings.map(value);
  const averages = values.map((_, i) => (i + 1 < WINDOW ? null : mean(values.slice(i + 1 - WINDOW, i + 1))));
  const first = Math.max(0, landings.length - MAX_SHOWN);
  const shown = landings.slice(first);
  const width = chart.clientWidth;
  const [left, bottom, top] = [dots ? 62 : 44, 22, dots ? 48 : 12];
  const scale = ticks(values.slice(first));
  const max = scale.at(-1)[0];
  const y = (v) => top + (HEIGHT - top - bottom) * (1 - v / max);
  const slot = Math.min(48, (width - left) / shown.length);
  const barWidth = Math.min(24, Math.max(2, slot - 2));
  const centre = (i) => left + slot * (i + 0.5);
  const plot = svg("svg", { viewBox: `0 0 ${width} ${HEIGHT}`, role: "group", "aria-label": `${title}, ${shown.length} landings, oldest first` });
  for (const [at, label] of scale) {
    plot.append(svg("line", { class: "grid", x1: left, x2: width, y1: y(at), y2: y(at) }));
    plot.append(svg("text", { x: left - 8, y: y(at) + 4, "text-anchor": "end" }, label));
  }
  plot.append(svg("text", { x: left, y: HEIGHT - 4 }, day(shown[0].at)));
  if (slot * shown.length > 200) plot.append(svg("text", { x: left + slot * shown.length, y: HEIGHT - 4, "text-anchor": "end" }, day(shown.at(-1).at)));
  const tip = el("div", { class: "tip", hidden: "" });
  shown.forEach((landing, i) => {
    const label = `${text(landing)}, ${landing.airport ?? "unknown airport"}, ${day(landing.at)}`;
    const hit = svg("rect", { class: "hit", x: left + slot * i, y: 0, width: slot, height: HEIGHT - bottom, tabindex: 0, role: "img", "aria-label": label });
    const show = () => {
      tip.textContent = label;
      tip.hidden = false;
      const half = tip.offsetWidth / 2;
      tip.style.left = `${Math.max(half, Math.min(width - half, centre(i)))}px`;
    };
    hit.addEventListener("pointerenter", show);
    hit.addEventListener("focus", show);
    for (const name of ["pointerleave", "blur"]) hit.addEventListener(name, () => (tip.hidden = true));
    plot.append(hit, dots ? dot(centre(i), y(value(landing)), slot) : bar(centre(i) - barWidth / 2, y(0), y(value(landing)), barWidth));
  });
  const line = averages.slice(first).map((v, i) => (v === null ? null : `${centre(i).toFixed(1)} ${y(v).toFixed(1)}`)).filter(Boolean);
  if (!dots && line.length > 1) plot.append(svg("path", { class: "average", d: `M${line.join("L")}` }));
  chart.replaceChildren(plot, tip);
}

const dot = (cx, cy, slot) => svg("circle", { class: "mark dot", cx, cy, r: Math.min(5, Math.max(3, slot / 2 - 1)) });

function bar(x, base, end, width) {
  const tall = Math.max(1, base - end);
  const radius = Math.min(4, width / 2, tall);
  return svg("path", {
    class: "mark",
    d: `M${x} ${base}v${radius - tall}q0 ${-radius} ${radius} ${-radius}h${width - 2 * radius}q${radius} 0 ${radius} ${radius}v${tall - radius}z`,
  });
}

function drawAverages() {
  const groups = new Map();
  for (const landing of all) {
    const name = landing[group] ?? "Unknown";
    groups.set(name, [...(groups.get(name) ?? []), landing]);
  }
  const lines = [...groups].sort((a, b) => b[1].length - a[1].length).map(([name, landings]) => {
    const judged = landings.filter((l) => l.approach_stable_ft !== null);
    const good = judged.filter((l) => l.approach_stable_ft).length;
    return el("tr", {},
      el("th", { scope: "row", text: name }),
      ...[landings.length, mean(landings.map((l) => l.fpm)), mean(landings.map((l) => l.score))].map((v) => el("td", { text: number(v) })),
      el("td", { text: judged.length ? `${good} of ${judged.length}` : "–" }));
  });
  byId("averages").replaceChildren(...lines);
  byId("averages-group").textContent = group === "aircraft" ? "Aircraft" : "Airport";
  byId("averages-section").hidden = !all.length;
}

function fillSelect(select, names, everything) {
  const chosen = select.value;
  select.replaceChildren(el("option", { value: "", text: everything }), ...names.map((name) => el("option", { value: name, text: name })));
  select.value = names.includes(chosen) ? chosen : "";
}

/** @param {object[]} landings Newest first. */
export function drawTrends(landings) {
  all = landings;
  const names = (key) => [...new Set(landings.map((l) => l[key]).filter(Boolean))].sort();
  fillSelect(byId("trend-aircraft"), names("aircraft"), "All aircraft");
  fillSelect(byId("trend-airport"), names("airport"), "All airports");
  drawChart();
  drawAverages();
}

function choice(id, choose) {
  const buttons = [...byId(id).children];
  for (const button of buttons) {
    button.addEventListener("click", () => {
      for (const other of buttons) other.setAttribute("aria-pressed", String(other === button));
      choose(button.value);
    });
  }
}

choice("trend-metric", (value) => {
  metric = value;
  drawChart();
});
choice("averages-by", (value) => {
  group = value;
  drawAverages();
});
for (const id of ["trend-aircraft", "trend-airport"]) byId(id).addEventListener("change", drawChart);
new ResizeObserver(() => {
  if (chart.clientWidth && chart.querySelector("svg")) drawChart();
}).observe(chart);
