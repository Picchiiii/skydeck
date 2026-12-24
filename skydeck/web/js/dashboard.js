/** Draws telemetry on the dashboard. */

import { FIELDS, TONES } from "./format.js";

const world = document.getElementById("world");
const pfd = world.parentElement;
const fuelBar = document.getElementById("fuel-bar");
const windArrow = document.getElementById("wind-arrow");
const aircraft = document.getElementById("aircraft");
const modes = [...document.querySelectorAll("[data-mode]")];
const fields = [...document.querySelectorAll("[data-field]")].map((element) => ({
  element,
  format: FIELDS[element.dataset.field],
  tone: TONES[element.dataset.field],
}));

/** Degrees of pitch that fit in the height of the display. */
const VISIBLE_PITCH = 50;

drawLadder();

function drawLadder() {
  const unitsPerDegree = 200 / VISIBLE_PITCH;
  let marks = "";
  for (let pitch = -30; pitch <= 30; pitch += 5) {
    if (pitch === 0) continue;
    const y = -pitch * unitsPerDegree;
    const half = pitch % 10 ? 9 : 20;
    marks += `<path d="M${-half} ${y}H${half}"/>`;
    if (pitch % 10 === 0) marks += `<text x="${half + 3}" y="${y + 1.8}">${Math.abs(pitch)}</text>`;
  }
  document.getElementById("ladder").innerHTML = marks;
}

/** Only touches the page when the text changed, which keeps phones cool. */
function setText(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

/** @param {object} t Telemetry snapshot; an empty object clears the display. */
export function render(t) {
  for (const { element, format, tone } of fields) {
    setText(element, format(t));
    if (tone) element.className = tone(t);
  }
  for (const mode of modes) mode.classList.toggle("on", Boolean(t[mode.dataset.mode]));

  const pixelsPerDegree = pfd.clientHeight / VISIBLE_PITCH;
  world.style.transform = `rotate(${-(t.bank_deg ?? 0)}deg) translateY(${(t.pitch_deg ?? 0) * pixelsPerDegree}px)`;

  fuelBar.style.transform = `scaleX(${Math.min(1, (t.fuel_pct ?? 0) / 100)})`;
  // Up on the screen is ahead of the aircraft. The arrow points where the wind
  // blows to; at 0 degrees it is drawn as a headwind, pointing down.
  windArrow.style.transform = `rotate(${(t.wind_dir_deg ?? 0) - (t.hdg_true_deg ?? 0)}deg)`;
  setText(aircraft, t.aircraft ?? "");
}
