/** Guided test of an aircraft in the simulator. */

import { api, el } from "./api.js";
import { FIELDS, weight } from "./format.js";

const NAMES = {
  com1: "Com 1", nav1: "Nav 1", squawk: "Transponder",
  fuel_kg: "Fuel", fuel_pct: "Of capacity", hdg_mag_deg: "Heading", ias_kt: "Speed", alt_msl_ft: "Altitude",
  vs_fpm: "V/S", pitch_deg: "Pitch", bank_deg: "Bank", gear: "Gear", flaps: "Flaps", parking_brake: "Parking brake",
  ap_altitude_target_ft: "Selected altitude", ap_speed_target_kt: "Selected speed", wind: "Wind", wind_components: "Relative",
};
const STATES = { ok: "Works", bad: "Problem", open: "Not tested" };

const message = document.getElementById("test-message");
const intro = document.getElementById("test-aircraft");
const groups = document.getElementById("test-steps");
let data = null;
let live = [];
let telemetry = {};
let messageTimer;

function say(text) {
  message.textContent = text;
  clearTimeout(messageTimer);
  messageTimer = setTimeout(() => (message.textContent = ""), 5000);
}

async function answer(step, value) {
  // A problem without a description helps nobody, but it is still optional.
  const note = value === "bad" ? window.prompt("What is wrong? For example: shows 5,000 ft, the cockpit shows 6,000 ft.", step.note) : "";
  if (note === null) return;
  try {
    draw(await api("simtest", "PUT", { step: step.id, answer: value, note: note.slice(0, 200) }));
  } catch (error) {
    say(error.message);
  }
}

function stepRow(step) {
  const button = (text, value) => {
    const chosen = step.answered && step.state === value;
    const element = el("button", { type: "button", "aria-pressed": String(chosen), "aria-label": `${step.title}: ${text}`, text });
    element.addEventListener("click", () => answer(step, chosen ? null : value));
    return element;
  };
  const values = step.shown.map((name) => {
    const value = el("b", {});
    live.push({ value, name });
    return el("span", {}, `${NAMES[name]} `, value);
  });
  const seen = step.auto && step.state === "ok" && !step.answered;
  return el("li", { class: "test-step", "data-result": step.state },
    el("div", { class: "main" },
      el("b", { text: step.title }),
      el("small", { text: step.how }),
      ...(values.length ? [el("p", { class: "test-values" }, ...values)] : []),
      ...(step.note ? [el("small", { text: `Your note: ${step.note}` })] : [])),
    el("div", { class: "test-answer" },
      el("span", { class: "test-state", text: seen ? "Seen in the simulator" : STATES[step.state] }),
      el("div", { class: "segmented" }, button("Works", "ok"), button("Problem", "bad"))));
}

function drawValues() {
  for (const { value, name } of live) {
    const text = name === "fuel_kg" ? weight(telemetry.fuel_kg) : FIELDS[name](telemetry);
    if (value.textContent !== text) value.textContent = text;
  }
}

function draw(next) {
  data = next;
  const done = data.steps.filter((s) => s.state !== "open").length;
  intro.textContent = data.aircraft
    ? `${data.aircraft}. ${data.profile ? `SkyDeck uses its ${data.profile} profile.` : "SkyDeck has no special profile for it."} ${done} of ${data.steps.length} checks done.`
    : "Load a flight in MSFS to begin.";
  live = [];
  const names = [...new Set(data.steps.map((s) => s.group))];
  groups.replaceChildren(...names.map((name) => el("section", { class: "panel" },
    el("h2", { text: name }),
    el("ul", { class: "test-steps" }, ...data.steps.filter((s) => s.group === name).map(stepRow)))));
  document.getElementById("test-controls").replaceChildren(...data.controls.map((c) =>
    el("li", { "data-result": c.state }, el("span", { class: "main", text: c.label }),
      el("span", { class: "test-state", text: { ...STATES, bad: "Not confirmed" }[c.state] }))));
  const problems = [
    ...data.problems.map((p) => `MSFS does not know the ${p}.`),
    ...(data.missing.length ? [`Never received: ${data.missing.join(", ")}.`] : []),
  ];
  document.getElementById("test-problems-section").hidden = !problems.length;
  document.getElementById("test-problems").replaceChildren(...problems.map((text) => el("li", { text })));
  drawValues();
}

/** Load and draw the test. */
export async function openTest() {
  try {
    draw(await api("simtest"));
  } catch (error) {
    say(error.message);
  }
}

/** @param {object} next Test message. */
export function updateTest(next) {
  if (document.body.dataset.view === "test") draw(next);
}

/** @param {object} t Telemetry. */
export function updateTestValues(t) {
  telemetry = t;
  if (document.body.dataset.view === "test") drawValues();
}

document.getElementById("test-reset").addEventListener("click", async () => {
  if (!window.confirm("Clear all results of this aircraft?")) return;
  try {
    draw(await api("simtest", "DELETE"));
  } catch (error) {
    say(error.message);
  }
});
