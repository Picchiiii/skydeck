/** The briefing page: flight plan, SimBrief import and airport weather. */

import { api, el, icon } from "./api.js";
import { distance, duration, number, weight as kg } from "./format.js";

const REFRESH_MS = 5 * 60 * 1000;

const head = document.getElementById("plan-head");
const facts = document.getElementById("plan-facts");
const weather = document.getElementById("weather");
const message = document.getElementById("briefing-message");
const importForm = document.getElementById("simbrief-form");
const importButton = importForm.querySelector("button");
const remove = document.getElementById("remove-plan");
const manual = document.getElementById("manual-form");

let planId;
let destination;
let request = 0;
let drawnFor;

const visible = () => document.body.dataset.view === "briefing";

/** Unix time as "24 Dec 14:30"; flight planning always uses UTC. */
function utc(seconds, withDay = true) {
  return new Date(seconds * 1000).toLocaleString(undefined, {
    ...(withDay ? { day: "numeric", month: "short" } : {}),
    hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: "UTC",
  });
}

function list(rows) {
  return el("dl", {}, ...rows.filter(([, value]) => value).map(([name, value]) =>
    el("div", {}, el("dt", { text: name }), el("dd", { text: value }))));
}

const airport = (a) => `${a.icao}${a.runway ? `, runway ${a.runway}` : ""}`;

function drawPlan(plan) {
  remove.hidden = !plan;
  if (!plan) {
    head.replaceChildren(el("p", { class: "empty", text: "No flight plan yet. Import one from SimBrief or enter it by hand." }));
    facts.replaceChildren();
    return;
  }
  const airline = plan.airline_name && plan.airline_name !== plan.airline ? ` ${plan.airline_name}` : "";
  head.replaceChildren(
    ...(plan.callsign ? [el("p", { class: "flight-no" }, el("b", { text: plan.callsign }), airline)] : []),
    el("p", { class: "legs" },
      el("b", { text: plan.origin.icao }),
      el("span", { class: "leg-line", "aria-hidden": "true" }, icon("plane")),
      el("b", { text: plan.destination.icao })),
    el("p", { class: "leg-names" }, el("span", { text: plan.origin.name }), el("span", { text: plan.destination.name })),
  );
  const speeds = plan.takeoff;
  const sections = [
    ["Flight", list([
      ["Departure (UTC)", plan.departs_at && utc(plan.departs_at)],
      ["Flight time", plan.ete_min && duration(plan.ete_min)],
      ["Distance", distance(plan.distance_nm)],
      ["Cruise", plan.cruise_ft && `${number(plan.cruise_ft)} ft`],
      ["From", airport(plan.origin)],
      ["To", airport(plan.destination)],
      ["Alternate", plan.alternate && airport(plan.alternate)],
      ["Aircraft", [plan.aircraft, plan.registration].filter(Boolean).join(", ")],
      ["Passengers", plan.passengers && number(plan.passengers)],
      ["Cost index", plan.cost_index],
    ])],
    plan.fuel && ["Fuel", list([
      ["Load before start", kg(plan.fuel.ramp)],
      ["For the trip", kg(plan.fuel.trip)],
      ["To the alternate", kg(plan.fuel.alternate)],
      ["Final reserve", kg(plan.fuel.reserve)],
      ["Left after landing", kg(plan.fuel.landing)],
    ])],
    speeds && ["Takeoff", list([
      ["V1", speeds.v1 && `${speeds.v1} kt`],
      ["Rotate", speeds.vr && `${speeds.vr} kt`],
      ["V2", speeds.v2 && `${speeds.v2} kt`],
      ["Flaps", speeds.flaps],
      // Always in °C, because the aircraft computer takes it that way.
      ["Flex temperature", speeds.flex_c && `${speeds.flex_c} °C`],
    ])],
    plan.route && ["Route", el("p", { class: "route-text", text: plan.route })],
  ];
  facts.replaceChildren(...sections.filter(Boolean).map(([title, content]) =>
    el("section", { class: "panel" }, el("h2", { text: title }), content)));
}

const caution = (texts) => (texts.length ? [el("p", { class: "caution", text: texts.join(", ") })] : []);

function runwayWind(wind) {
  const along = Math.abs(wind.headwind_kt);
  const across = Math.abs(wind.crosswind_kt);
  return `${wind.headwind_kt < 0 ? "Tailwind" : "Headwind"} ${along} kt, crosswind ${across} kt`;
}

function drawStation({ role, icao, name, metar, taf, landing }) {
  const parts = [el("h2", { text: role }),
    el("p", { class: "station" }, el("b", { text: icao }), el("span", { text: name }))];
  if (metar) {
    parts.push(
      ...caution(metar.cautions),
      el("p", { class: "report", text: metar.text }),
      list([
        ["Temperature", metar.temperature],
        ["QNH", metar.qnh],
        metar.runway_wind ? [`On runway ${metar.runway_wind.runway}`, runwayWind(metar.runway_wind)] : ["", null],
        ["Observed (UTC)", metar.observed_at && utc(metar.observed_at)],
      ]),
    );
  } else {
    parts.push(el("p", { class: "empty", text: "This airport publishes no current weather." }));
  }
  if (landing) parts.push(...drawRunways(landing));
  if (taf) {
    parts.push(el("h3", { text: "Forecast, times in UTC" }), el("ul", { class: "forecast" }, ...taf.periods.map((p) =>
      el("li", p.at_arrival ? { class: "now" } : {},
        el("p", { class: "when", text: `${utc(p.from)} to ${utc(p.to, false)}${p.at_arrival ? ", when you arrive" : ""}` }),
        ...caution(p.cautions),
        el("p", { text: `${p.label ? `${p.label}: ` : ""}${p.text}` })))));
  }
  const raw = [metar?.raw, taf?.raw].filter(Boolean);
  if (raw.length) {
    parts.push(el("details", {}, el("summary", { text: "Original reports" }), ...raw.map((text) => el("p", { class: "note", text }))));
  }
  return el("section", { class: "panel" }, ...parts);
}

const SURFACES = { dry: "", wet: " on a wet runway", snow: " on snow or ice" };

function drawRunways({ state, runways }) {
  const needed = runways[0]?.needed_ft;
  return [
    el("h3", { text: "Runways for landing" }),
    el("ul", { class: "rows runways" }, ...runways.map((r) => {
      const labels = [r.best && "best choice", r.planned && "in your plan", r.hard === false && "not paved"].filter(Boolean);
      const wind = r.headwind_kt === null ? "No steady wind direction" : runwayWind(r);
      return el("li", r.best ? { class: "best" } : {},
        el("span", { class: "main" }, el("b", { text: `${r.runway}${labels.length ? `, ${labels.join(", ")}` : ""}` }), el("small", { text: wind })),
        el("span", { class: "num" }, el("b", { text: `${number(r.length_ft)} ft` }),
          el("small", r.long_enough === false ? { class: "caution", text: "Too short" } : { text: "" })));
    })),
    el("p", { class: "note", text: needed
      ? `Your aircraft needs about ${number(needed)} ft${SURFACES[state]}, estimated from its stall speed.`
      : "Load your aircraft to see how much runway it needs." }),
  ];
}

/** Load and draw the briefing. */
export async function openBriefing() {
  const mine = ++request;
  try {
    const [plan, settings] = await Promise.all([api("plan"), api("settings")]);
    if (mine !== request) return; // A newer request is on its way.
    if (document.activeElement !== importForm.user) importForm.user.value = settings.simbrief_user;
    drawPlan(plan);
    // The weather can take seconds, so the plan does not wait for it.
    if (drawnFor !== (plan?.id ?? destination)) {
      weather.replaceChildren(el("p", { class: "empty", text: "Loading weather…" }));
    }
    const data = await api("briefing");
    if (mine !== request) return;
    drawnFor = plan?.id ?? destination;
    weather.replaceChildren(
      ...(data.error ? [el("p", { class: "caution", role: "alert", text: data.error })] : []),
      ...data.weather.map(drawStation),
    );
  } catch (error) {
    if (mine === request) message.textContent = error.message;
  }
}

/** @param {object} data Co-pilot message; redraws when the plan or destination changed. */
export function updateBriefing(data) {
  const to = data.destination?.icao;
  if (data.plan_id === planId && to === destination) return;
  planId = data.plan_id;
  destination = to;
  if (visible()) openBriefing();
}

/** Run a change, show how it went and redraw. */
async function change(button, busy, action, done) {
  button.disabled = true;
  message.textContent = busy;
  try {
    await action();
    message.textContent = done;
    openBriefing();
  } catch (error) {
    message.textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

importForm.addEventListener("submit", (event) => {
  event.preventDefault();
  change(importButton, "Asking SimBrief…", async () => {
    await api("settings", "PATCH", { simbrief_user: importForm.user.value.trim() });
    await api("plan/simbrief", "POST");
  }, "Latest SimBrief plan imported");
});
manual.addEventListener("submit", (event) => {
  event.preventDefault();
  const cruise = manual.cruise.value;
  change(manual.querySelector("button"), "", () => api("plan", "PUT", {
    origin: manual.origin.value, destination: manual.destination.value,
    cruise_ft: cruise === "" ? null : Number(cruise), aircraft: manual.aircraft.value,
  }), "Plan saved");
});
remove.addEventListener("click", () => change(remove, "", () => api("plan", "DELETE"), "Plan removed"));
setInterval(() => visible() && !document.hidden && openBriefing(), REFRESH_MS);
