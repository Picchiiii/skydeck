/** Draws telemetry on the dashboard. */

import { fillRing } from "./api.js";
import { FIELDS, TONES } from "./format.js";
import { Tape } from "./tape.js";

const world = document.getElementById("world");
const pfd = world.parentElement;
const fuelRing = document.getElementById("fuel-ring");
const bankPointer = document.getElementById("bank-pointer");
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

const speedTape = new Tape(document.getElementById("speed-tape"), {
  step: 20, pixels: 2.6, label: (v) => (v < 0 ? "" : String(v)),
});
const altitudeTape = new Tape(document.getElementById("altitude-tape"), {
  step: 500, pixels: 0.13, label: (v) => (v < -1500 ? "" : v.toLocaleString("en-US").replace("-", "−")),
});
const headingTape = new Tape(document.getElementById("heading-tape"), {
  step: 30, pixels: 2.6, across: true,
  label: (v) => {
    const heading = ((v % 360) + 360) % 360;
    return { 0: "N", 90: "E", 180: "S", 270: "W" }[heading] ?? String(heading / 10);
  },
});
let turned = null; // heading that keeps counting past north, so the scale never spins back

drawLadder();

/** The sky follows the clock in the simulator. */
function skyAt(seconds) {
  if (seconds == null) return "night";
  const hour = seconds / 3600;
  if (hour < 5.5 || hour >= 20) return "night";
  if (hour < 7.5) return "dawn";
  return hour < 17.5 ? "day" : "dusk";
}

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

  bankPointer.style.transform = `rotate(${-(t.bank_deg ?? 0)}deg)`;

  speedTape.show(t.ias_kt ?? null);
  altitudeTape.show(t.alt_msl_ft ?? null);
  const heading = t.hdg_mag_deg ?? null;
  if (heading === null) turned = null;
  else turned = turned === null ? heading : turned + ((((heading - turned) % 360) + 540) % 360) - 180;
  headingTape.show(turned);

  const sky = skyAt(t.time_local_s);
  if (pfd.dataset.sky !== sky) pfd.dataset.sky = sky;

  fillRing(fuelRing, (t.fuel_pct ?? 0) / 100);
  // Up on the screen is ahead of the aircraft. The arrow points where the wind
  // blows to; at 0 degrees it is drawn as a headwind, pointing down.
  windArrow.style.transform = `rotate(${(t.wind_dir_deg ?? 0) - (t.hdg_true_deg ?? 0)}deg)`;
  setText(aircraft, t.aircraft ?? "");
}
