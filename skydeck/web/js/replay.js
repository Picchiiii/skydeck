/** One flight of the logbook: replay, approach check, report and exports. */

/* global L */
import { api, el, icon } from "./api.js";
import { render } from "./dashboard.js";
import { distance, duration, number, weight } from "./format.js";
import { rows } from "./logbook.js";
import { baseMap, planeMarker, turnPlane } from "./map.js";
import { handOver, native } from "./native.js";
import { drawPicture } from "./picture.js";
import { day } from "./trends.js";

const ANGLES = new Set(["hdg_mag_deg", "hdg_true_deg", "wind_dir_deg"]);
const STEPS = new Set(["flaps_index", "flaps_max", "ap_altitude_target_ft", "ap_speed_target_kt", "time_utc_s", "time_local_s"]);
const SPEED_KEY = "skydeck-replay-rate";

const byId = (id) => document.getElementById(id);
const pfd = byId("pfd");
const home = pfd.parentElement;
const scrub = byId("scrub");
const play = byId("play");
const message = byId("flight-message");
const flownFor = byId("flown-for");
const rates = [...byId("replay-rates").children];

let id;
let flight;
let samples; // one list per value; null without a recording
let time = 0;
let rate = Number(localStorage.getItem(SPEED_KEY)) || 10;
let frame = null;
let lastFrame;
let map;
let track;
let plane;
let messageTimer;

function say(text) {
  message.textContent = text;
  clearTimeout(messageTimer);
  messageTimer = setTimeout(() => (message.textContent = ""), 4000);
}

/** Open a flight. @param {string} flightId Its id in the logbook. */
export function showFlight(flightId) {
  id = flightId;
  document.dispatchEvent(new CustomEvent("open-view", { detail: "replay" }));
}

// --- Samples ------------------------------------------------------------------

/** Index of the last sample at or before a time. */
function indexAt(seconds) {
  let [low, high] = [0, samples.t.length - 1];
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    if (samples.t[middle] <= seconds) low = middle;
    else high = middle - 1;
  }
  return low;
}

/** Telemetry at any time, with values between two samples filled in. */
function sampleAt(seconds) {
  const i = indexAt(seconds);
  const next = Math.min(i + 1, samples.t.length - 1);
  const share = next === i ? 0 : Math.min(1, (seconds - samples.t[i]) / (samples.t[next] - samples.t[i] || 1));
  const result = { aircraft: flight.aircraft, sim_rate: 1 };
  for (const [name, values] of Object.entries(samples)) {
    const [a, b] = [values[i], values[next]];
    if (typeof a !== "number" || typeof b !== "number" || STEPS.has(name)) result[name] = a;
    else if (ANGLES.has(name)) result[name] = (a + ((((b - a) % 360) + 540) % 360 - 180) * share + 360) % 360;
    else result[name] = a + (b - a) * share;
  }
  return result;
}

/** Times worth jumping to. */
function moments() {
  const { t, on_ground: ground, height_ft: height, alt_msl_ft: altitude } = samples;
  const liftoff = ground.findIndex((value, i) => i > 0 && !value && ground[i - 1]);
  const top = Math.max(...altitude);
  const level = altitude.findIndex((value) => value > top - 200);
  const touchdown = ground.findLastIndex((value, i) => i > 0 && value && !ground[i - 1]);
  const final = touchdown < 0 ? -1 : height.findLastIndex((value, i) => i < touchdown && value > 1500);
  return [
    ["Takeoff", liftoff < 0 ? null : t[liftoff] - 25],
    ["Cruise", level < 0 ? null : t[level]],
    ["Approach", final < 0 ? null : t[final]],
    ["Touchdown", touchdown < 0 ? null : t[touchdown] - 10],
  ].filter(([, at]) => at !== null);
}

// --- Player -------------------------------------------------------------------

function draw() {
  const now = sampleAt(time);
  render(now);
  plane.setLatLng([now.lat, now.lon]);
  turnPlane(plane, now.hdg_true_deg ?? 0);
  if (!map.getBounds().contains(plane.getLatLng())) map.panTo(plane.getLatLng());
  scrub.value = time;
  const text = clock(time);
  byId("replay-time").textContent = text;
  scrub.setAttribute("aria-valuetext", `${text}, ${number(now.alt_msl_ft)} ft`);
}

const clock = (seconds) => {
  const whole = Math.floor(seconds);
  const parts = [Math.floor(whole / 3600), Math.floor(whole / 60) % 60, whole % 60];
  return parts.map((part, i) => (i ? String(part).padStart(2, "0") : part)).join(":");
};

function step(now) {
  time = Math.min(samples.t.at(-1), time + ((now - lastFrame) / 1000) * rate);
  lastFrame = now;
  draw();
  if (time >= samples.t.at(-1)) pause();
  else frame = requestAnimationFrame(step);
}

function pause() {
  cancelAnimationFrame(frame);
  frame = null;
  play.replaceChildren(icon("play"));
  play.setAttribute("aria-label", "Play");
}

function start() {
  if (time >= samples.t.at(-1)) time = 0;
  lastFrame = performance.now();
  frame = requestAnimationFrame(step);
  play.replaceChildren(icon("pause"));
  play.setAttribute("aria-label", "Pause");
}

function goTo(seconds) {
  time = Math.min(samples.t.at(-1), Math.max(0, seconds));
  draw();
}

function setRate(value) {
  rate = value;
  localStorage.setItem(SPEED_KEY, String(value));
  for (const button of rates) button.setAttribute("aria-pressed", String(Number(button.dataset.rate) === rate));
}

function drawProfile() {
  const { t, alt_msl_ft: altitude } = samples;
  const top = Math.max(...altitude, 1000);
  const low = Math.min(...altitude, 0);
  const points = t.map((at, i) => `${at.toFixed(0)} ${(100 - ((altitude[i] - low) / (top - low)) * 78).toFixed(1)}`);
  const profile = byId("profile");
  profile.setAttribute("viewBox", `0 0 ${t.at(-1)} 100`);
  profile.innerHTML = `<path d="M0 100L${points.join("L")}V100Z"/>`; // Numbers only.
  byId("profile-top").textContent = `${number(top)} ft`;
}

function drawMap() {
  if (!map) {
    // On a phone, dragging here must still scroll the page.
    map = baseMap("replay-map", { dragging: !L.Browser.mobile, scrollWheelZoom: false });
    track = L.polyline([], { color: "#ffb938", weight: 3 }).addTo(map);
    plane = planeMarker().addTo(map);
  }
  map.invalidateSize();
  track.setLatLngs(samples.lat.map((lat, i) => [lat, samples.lon[i]]));
  map.fitBounds(track.getBounds(), { padding: [24, 24], animate: false });
}

function openPlayer() {
  byId("replay").hidden = false;
  byId("replay-display").append(pfd);
  // Keep going east or west across the date line instead of around the world.
  samples.lon.forEach((lon, i) => {
    if (i) samples.lon[i] = lon + 360 * Math.round((samples.lon[i - 1] - lon) / 360);
  });
  drawMap();
  drawProfile();
  scrub.max = samples.t.at(-1);
  byId("replay-total").textContent = `of ${clock(samples.t.at(-1))}`;
  byId("jumps").replaceChildren(...moments().map(([name, at]) => {
    const button = el("button", { type: "button", text: name });
    button.addEventListener("click", () => goTo(at));
    return button;
  }));
  goTo(0);
}

// --- Page ---------------------------------------------------------------------

function drawFlight(airlines) {
  const route = `${flight.departure ?? "–"} to ${flight.arrival ?? "–"}`;
  byId("flight-title").textContent = route;
  byId("flight-note").textContent = [flight.callsign, day(flight.started_at), flight.aircraft].filter(Boolean).join(", ");
  const facts = {
    "Flown for": `${flight.operation_name}${flight.rostered ? ", on the roster" : ""}`,
    "Air time": duration(flight.air_s / 60),
    "Block time": duration(flight.block_s / 60),
    Distance: distance(flight.distance_nm),
    "Fuel used": weight(flight.fuel_used_kg),
    "Highest altitude": `${number(flight.max_alt_ft)} ft`,
    ...(flight.landing_fpm !== null && {
      Landing: `${flight.landing_label}, ${number(flight.landing_fpm)} ft/min`,
      Score: `${flight.landing_score} of 100`,
    }),
  };
  byId("flight-facts").replaceChildren(...Object.entries(facts).map(([name, value]) =>
    el("div", {}, el("dt", { text: name }), el("dd", { text: value }))));
  flownFor.replaceChildren(
    el("option", { value: "auto", text: flight.virtual_airline === null ? `Automatic: ${flight.operation_name}` : "Automatic" }),
    ...Object.entries(airlines).map(([code, name]) => el("option", { value: code, text: name })),
    el("option", { value: "", text: "Personal" }),
  );
  flownFor.value = flight.virtual_airline ?? "auto";
  for (const type of ["kml", "gpx"]) {
    byId(type).hidden = !flight.recorded;
    byId(type).href = `/api/flights/${flight.id}/${type}`;
  }
  byId("no-recording").hidden = flight.recorded;
}

function drawApproach(approach) {
  byId("approach").hidden = !approach;
  if (!approach) return;
  const from = approach.stable_from_ft;
  const verdict = byId("approach-verdict");
  verdict.textContent = from ? `Stable from ${number(from)} ft` : "Not stable by 500 ft";
  verdict.className = from ? "engaged" : "caution";
  rows(byId("approach-checks"), approach.checks.map(({ label, ok_from_ft: ok, detail }) => ({
    title: label,
    note: detail,
    value: ok ? "OK" : "Outside limits",
    valueNote: ok ? `From ${number(ok)} ft` : "Below 500 ft",
  })), "");
}

/** Load and draw the flight chosen with `showFlight`. */
export async function openReplay() {
  const mine = id;
  byId("replay").hidden = true;
  removePicture();
  message.textContent = "";
  try {
    const [loaded, settings] = await Promise.all([api(`flights/${mine}`), api("settings")]);
    const recording = loaded.recorded ? await api(`flights/${mine}/recording`) : null;
    if (mine !== id || document.body.dataset.view !== "replay") return;
    flight = loaded;
    samples = recording?.t.length > 1 ? recording : null;
    drawFlight(settings.virtual_airlines);
    drawApproach(flight.approach);
    if (samples) openPlayer();
  } catch (error) {
    message.textContent = error.message;
  }
}

/** Stop and give the flight display back to the Flight view. */
export function closeReplay() {
  pause();
  home.prepend(pfd);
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

const picture = byId("picture");
let file = null;

function removePicture() {
  picture.hidden = true;
  if (file) URL.revokeObjectURL(byId("save-picture").href);
  file = null;
}

async function makePicture() {
  const mine = id;
  const blob = await drawPicture(flight, samples);
  if (mine !== id) return;
  removePicture();
  const name = ["skydeck", flight.started_at.slice(0, 10), flight.departure, flight.arrival].filter(Boolean).join("-");
  file = new File([blob], `${name}.png`, { type: "image/png" });
  const url = URL.createObjectURL(file);
  byId("picture-image").src = url;
  byId("picture-image").alt = report().replaceAll("\n", ", ");
  Object.assign(byId("save-picture"), { href: url, download: file.name });
  // Browsers share files only over HTTPS or on the PC itself.
  byId("share-picture").hidden = !native && !navigator.canShare?.({ files: [file] });
  picture.hidden = false;
  picture.scrollIntoView({ block: "nearest" });
}

/** The flight as text. */
function report() {
  const begin = new Date(flight.started_at);
  const lines = [
    ["Flight", flight.callsign],
    ["Flown for", flight.operation_name],
    ["Date", begin.toISOString().slice(0, 10)],
    ["Off blocks", `${begin.toISOString().slice(11, 16)} UTC`],
    ["From", flight.departure],
    ["To", flight.arrival],
    ["Aircraft", flight.aircraft],
    ["Block time", duration(flight.block_s / 60)],
    ["Air time", duration(flight.air_s / 60)],
    ["Distance", distance(flight.distance_nm)],
    ["Fuel used", weight(flight.fuel_used_kg)],
    ["Landing rate", flight.landing_fpm !== null && `-${flight.landing_fpm} ft/min`],
  ];
  return lines.filter(([, value]) => value).map(([name, value]) => `${name}: ${value}`).join("\n");
}

play.addEventListener("click", () => (frame ? pause() : start()));
scrub.addEventListener("input", () => goTo(Number(scrub.value)));
for (const button of rates) button.addEventListener("click", () => setRate(Number(button.dataset.rate)));
setRate(rate);
byId("copy-report").addEventListener("click", async () => {
  say((await copy(report())) ? "Report copied" : "This browser does not allow copying.");
});
byId("make-picture").addEventListener("click", () => makePicture().catch((error) => say(error.message)));
byId("save-picture").addEventListener("click", (event) => {
  if (!native) return;
  event.preventDefault();
  handOver(file, file.name, false);
});
byId("share-picture").addEventListener("click", async () => {
  if (native) return handOver(file, file.name, true);
  try {
    await navigator.share({ files: [file] });
  } catch (error) {
    if (error.name !== "AbortError") say("This browser could not share the picture. Save it instead.");
  }
});
flownFor.addEventListener("change", async () => {
  const code = flownFor.value === "auto" ? null : flownFor.value;
  try {
    flight = { ...flight, ...(await api(`flights/${flight.id}`, "PATCH", { operation: code })) };
    removePicture(); // It names who the flight was for.
    drawFlight((await api("settings")).virtual_airlines);
    say(`Counts for: ${flight.operation_name}`);
  } catch (error) {
    say(error.message);
  }
});
