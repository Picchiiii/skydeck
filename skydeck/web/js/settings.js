/** The settings page. */

import { api, el, icon } from "./api.js";
import { openBackups } from "./backup.js";
import { drawDevice } from "./device.js";
import { testVoice } from "./speech.js";
import { toKg, toUnit } from "./units.js";

const speeds = document.getElementById("speeds");
const limits = document.getElementById("limits");
const units = document.getElementById("units");
const message = document.getElementById("settings-message");
const auto = document.getElementById("simbrief-auto");
const voice = document.getElementById("voice-settings");
let aircraft = null;
let messageTimer;
let reserveShown = "";
let bingoShown = "";
const cabin = document.getElementById("cabin");

function say(text) {
  message.textContent = text;
  clearTimeout(messageTimer);
  messageTimer = setTimeout(() => (message.textContent = ""), 4000);
}

async function save(changes, done) {
  try {
    await api("settings", "PATCH", changes);
    say(done);
    return true;
  } catch (error) {
    say(error.message);
    return false;
  }
}

const valueOf = (field) => (field.value === "" ? null : Number(field.value));

/** @param {object} t Telemetry; takeoff speeds belong to the current aircraft. */
export function updateAircraft(t) {
  if (!t.aircraft || t.aircraft === aircraft) return;
  aircraft = t.aircraft;
  if (document.body.dataset.view === "settings") openSettings();
}

const SOURCES = {
  plan: "from your flight plan",
  settings: "set here",
  profile: "typical for this aircraft. Enter your own to replace it",
};

/** @param {object} data Co-pilot message, which knows the speeds in use. */
export function updateSpeeds({ v_speeds: now, v_speeds_source: source }) {
  const parts = [now?.v1 && `V1 ${now.v1} kt`, now?.vr && `rotate ${now.vr} kt`].filter(Boolean);
  const text = parts.length ? `In use: ${parts.join(", ")}, ${SOURCES[source]}.` : "";
  const target = document.getElementById("speeds-now");
  if (target.textContent !== text) target.textContent = text;
}

/** Load and draw the settings. */
export async function openSettings() {
  try {
    const [settings, connection, controls] = await Promise.all([api("settings"), api("connect"), api("controls"), openBackups()]);
    drawPin(controls);
    const own = settings.v_speeds[aircraft] ?? {};
    speeds.v1.value = own.v1 ?? "";
    speeds.vr.value = own.vr ?? "";
    speeds.querySelector("button").disabled = !aircraft;
    document.getElementById("speeds-aircraft").textContent = aircraft
      ? `For ${aircraft}. The co-pilot calls them on the takeoff roll.`
      : "Load an aircraft in MSFS to set its speeds.";
    auto.checked = settings.simbrief_auto;
    voice.voice_language.value = settings.voice_language;
    voice.voice_name_first.checked = settings.voice_name_first;
    reserveShown = settings.reserve_kg === null ? "" : String(Math.round(toUnit("weight", settings.reserve_kg)));
    limits.reserve.value = reserveShown;
    for (const [kind, unit] of Object.entries(settings.units)) units.elements[kind].value = unit;
    limits.bank_limit_deg.value = settings.bank_limit_deg;
    limits.g_limit.value = settings.g_limit;
    const bingo = settings.bingo_kg[aircraft];
    bingoShown = bingo ? String(Math.round(toUnit("weight", bingo))) : "";
    limits.bingo.value = bingoShown;
    limits.bingo.disabled = !aircraft;
    cabin.value = settings.cabin;
    document.getElementById("alert-toggles").replaceChildren(...settings.alerts.map(toggle));
    drawConnection(connection);
    drawDevice(connection);
    drawAway(connection);
    drawAirlines(settings.virtual_airlines);
  } catch (error) {
    say(error.message);
  }
}

function toggle(alert) {
  const box = el("input", { type: "checkbox" });
  box.checked = alert.on;
  box.addEventListener("change", async () => {
    const saved = await save({ alerts: { [alert.id]: box.checked } }, `${alert.label}: ${box.checked ? "on" : "off"}`);
    if (!saved) box.checked = !box.checked;
  });
  return el("label", { text: alert.label }, box);
}

function drawConnection({ urls, qr_svg: code }) {
  const target = document.getElementById("connect");
  if (!urls.length) {
    target.replaceChildren(el("p", { text: "This PC is not on a local network." }));
    return;
  }
  const text = el("p", { text: "Scan this with your phone, or open " }, el("b", { text: urls[0] }),
    ". The phone must be on the same network as the PC.");
  const others = urls.slice(1).map((url) => el("p", { class: "note", text: `If that fails, try ${url}` }));
  target.innerHTML = code; // Drawn by SkyDeck itself, not by outside input.
  target.append(el("div", {}, text, ...others));
}

const awaySwitch = document.getElementById("away");

function drawAway({ away, can_change_away: here }) {
  awaySwitch.checked = away.on;
  awaySwitch.disabled = !here;
  let text = "Watch your flight and logbook from anywhere through Tailscale, a free private network between your own devices.";
  if (away.url) text = `Ready. The SkyDeck app finds it by itself. In a browser on your own devices, open ${away.url}.`;
  else if (away.on) text = away.installed ? "Tailscale is not connected. Open it on this PC and sign in." : "Install Tailscale on this PC and on your phone, and sign in to both with the same account.";
  document.getElementById("away-note").textContent = here ? text : `${text} Turn this on or off on the PC that runs SkyDeck.`;
}

awaySwitch.addEventListener("change", async () => {
  await save({ away: awaySwitch.checked }, `Away from home: ${awaySwitch.checked ? "on" : "off"}`);
  openSettings();
});

const airlineForm = document.getElementById("airline-form");
let airlines = {};

function drawAirlines(now) {
  airlines = now;
  document.getElementById("airline-list").replaceChildren(...Object.entries(now).map(([code, name]) => {
    const button = el("button", { type: "button", class: "round", "aria-label": `Remove ${name}`, title: "Remove" }, icon("remove"));
    button.addEventListener("click", () => {
      const { [code]: _removed, ...rest } = airlines;
      saveAirlines(rest, `${name} removed`);
    });
    return el("li", {}, el("span", { class: "main" }, el("b", { text: name }), el("small", { text: code })), button);
  }));
}

async function saveAirlines(next, done) {
  if (!(await save({ virtual_airlines: next }, done))) return false;
  drawAirlines(next);
  return true;
}

airlineForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const name = airlineForm.elements.name.value.trim();
  const code = airlineForm.elements.code.value.toUpperCase();
  if (await saveAirlines({ ...airlines, [code]: name }, `${name} added`)) airlineForm.reset();
});

const pinForm = document.getElementById("pin-form");
const pinNote = document.getElementById("pin-note");

function drawPin(state) {
  pinForm.hidden = !state.can_set_pin;
  document.getElementById("remove-pin").hidden = !state.pin_set;
  const now = state.pin_set ? "A PIN is set. " : "No PIN is set, so nothing can be controlled. ";
  pinNote.textContent = now + (state.can_set_pin
    ? "A new PIN locks all devices."
    : "Set or change it in a browser on the PC itself.");
}

async function changePin(pin, done) {
  try {
    drawPin(await api("controls/pin", "PUT", { pin }));
    pinForm.reset();
    say(done);
  } catch (error) {
    say(error.message);
  }
}

pinForm.addEventListener("submit", (event) => {
  event.preventDefault();
  changePin(pinForm.pin.value, "PIN set");
});
document.getElementById("remove-pin").addEventListener("click", () => changePin(null, "PIN removed"));
auto.addEventListener("change", async () => {
  const saved = await save({ simbrief_auto: auto.checked }, `Automatic import: ${auto.checked ? "on" : "off"}`);
  if (!saved) auto.checked = !auto.checked;
});
speeds.addEventListener("submit", (event) => {
  event.preventDefault();
  save({ v_speeds: { [aircraft]: { v1: valueOf(speeds.v1), vr: valueOf(speeds.vr) } } }, "Speeds saved");
});
units.addEventListener("change", async ({ target }) => {
  if (!(await save({ units: { [target.name]: target.value } }, "Units saved for all devices"))) openSettings();
});
voice.addEventListener("change", async ({ target }) => {
  const value = target.type === "checkbox" ? target.checked : target.value;
  if (!(await save({ [target.name]: value }, "Saved. A new accent counts from the next time you turn the microphone on."))) openSettings();
});
limits.addEventListener("submit", (event) => {
  event.preventDefault();
  const changes = { bank_limit_deg: valueOf(limits.bank_limit_deg), g_limit: valueOf(limits.g_limit) };
  if (aircraft && limits.bingo.value !== bingoShown) changes.bingo_kg = { [aircraft]: toKg(valueOf(limits.bingo) ?? 0) };
  // Only when edited, so converting back and forth never shifts the stored value.
  if (limits.reserve.value !== reserveShown) {
    const reserve = valueOf(limits.reserve);
    changes.reserve_kg = reserve === null ? null : toKg(reserve);
  }
  save(changes, "Limits saved");
});
cabin.addEventListener("change", async () => {
  if (!(await save({ cabin: cabin.value }, "Cabin announcements saved"))) openSettings();
});
document.getElementById("test-voice").addEventListener("click", testVoice);
