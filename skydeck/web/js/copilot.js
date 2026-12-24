/** The co-pilot strip, trip figures, alerts and the landing card. */

import { el, fillRing } from "./api.js";
import { number, TRIP } from "./format.js";
import { speak } from "./speech.js";

const PHASES = {
  parked: "Parked", taxi: "Taxi", takeoff: "Takeoff", climb: "Climb",
  cruise: "Cruise", descent: "Descent", approach: "Approach", landed: "Landed",
};
const ALERT_MS = { callout: 2500, info: 8000, caution: 6000, warning: 6000 };
const RANK = { callout: 0, info: 1, caution: 2, warning: 3 };
const CARD_MS = 45000;

const strip = document.getElementById("copilot");
const phase = document.getElementById("phase");
const advice = document.getElementById("advice");
const card = document.getElementById("landing-card");
const trip = [...document.querySelectorAll("[data-trip]")];
const legs = [...document.querySelectorAll(".leg-line")];

let state = {};
let alertTimer = null;
let cardTimer = null;

function showAdvice() {
  delete strip.dataset.level;
  phase.textContent = PHASES[state.phase] ?? "Co-pilot";
  advice.textContent = state.advice ?? "";
}

/** @param {object} data Co-pilot message; an empty object clears everything. */
export function updateCopilot(data) {
  state = data;
  for (const element of trip) {
    const text = TRIP[element.dataset.trip](data);
    if (element.textContent !== text) element.textContent = text;
  }
  for (const leg of legs) {
    leg.classList.toggle("unknown", data.route_done == null);
    leg.style.setProperty("--done", data.route_done ?? 0);
  }
  if (!strip.dataset.level) showAdvice();
}

/** @param {{level: string, text: string, say: string}} alert */
export function showAlert(alert) {
  speak(alert);
  // A height callout must not hide a warning that is still on screen.
  if (RANK[alert.level] < RANK[strip.dataset.level]) return;
  strip.dataset.level = alert.level;
  phase.textContent = alert.text;
  advice.textContent = "";
  if (alert.level === "warning") navigator.vibrate?.([200, 100, 200]);
  clearTimeout(alertTimer);
  alertTimer = setTimeout(showAdvice, ALERT_MS[alert.level]);
}

function side(value, positive, negative) {
  const rounded = Math.round(Math.abs(value ?? 0));
  return rounded ? `${rounded} kt ${value > 0 ? positive : negative}` : "None";
}

/** @param {object} landing Landing message. */
export function showLanding(landing) {
  document.getElementById("landing-label").textContent = landing.label;
  document.getElementById("landing-score").textContent = `${landing.score} of 100`;
  fillRing(document.getElementById("landing-ring"), landing.score / 100);
  const rows = {
    "Touchdown rate": `${number(landing.fpm)} ft/min`,
    "G-force": landing.g_force.toFixed(2),
    Airspeed: `${number(landing.ias_kt)} kt`,
    Crosswind: side(landing.crosswind_kt, "from right", "from left"),
    Pitch: `${landing.pitch_deg ?? "–"}°`,
    Bank: `${Math.abs(landing.bank_deg ?? 0)}°`,
    Bounces: landing.bounces,
    Airport: landing.airport ?? "Unknown",
  };
  document.getElementById("landing-details").replaceChildren(
    ...Object.entries(rows).map(([name, value]) => el("div", {}, el("dt", { text: name }), el("dd", { text: value }))),
  );
  card.hidden = false;
  clearTimeout(cardTimer);
  cardTimer = setTimeout(() => (card.hidden = true), CARD_MS);
}

document.getElementById("landing-close").addEventListener("click", () => (card.hidden = true));
