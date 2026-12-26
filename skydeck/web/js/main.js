/** Entry point: connects the WebSocket and the tabs to the views. */

import { openBriefing, updateBriefing } from "./briefing.js";
import { openChecklist, updateChecklist } from "./checklist.js";
import { checkConnected, greet, updateDevice } from "./connect.js";
import { Connection } from "./connection.js";
import { openControls, updateControls, updateStatus } from "./controls.js";
import { showAlert, showLanding, updateCopilot } from "./copilot.js";
import { render } from "./dashboard.js";
import { updateAwake } from "./device.js";
import { openLogbook } from "./logbook.js";
import { openMap, reloadTrail, updatePosition, updateRoute } from "./map.js";
import { native } from "./native.js";
import { closeReplay, openReplay } from "./replay.js";
import { openRoster, updateRoster } from "./roster.js";
import { openSettings, updateAircraft, updateSpeeds } from "./settings.js";
import { openTest, updateTest, updateTestValues } from "./simtest.js";
import { setUnits } from "./units.js";
import { lookForUpdate } from "./update.js";
import { updateVoice } from "./voice.js";

const NOTICES = {
  offline: ["Can’t reach SkyDeck", "Check that SkyDeck is running on your PC and that this device is on the same Wi-Fi. Trying again…"],
  waiting: ["Waiting for MSFS…", "Start Microsoft Flight Simulator on your PC. This page connects by itself."],
  stored: ["Your PC is not connected", "Your logbook, replays and roster are stored on this phone. Live data appears when SkyDeck runs on your PC."],
  loading: ["Waiting for flight data…", "MSFS is running. Data appears when your flight has loaded."],
  menu: ["No flight active", "Start a flight in MSFS to see live data."],
  paused: ["Paused", ""],
  live: ["", ""],
};
const LINKS = { offline: "Not connected", waiting: "Waiting for MSFS", loading: "MSFS connected", menu: "MSFS connected", paused: "Paused", live: "Live" };

let mock = false;
let away = false; // connected through Tailscale, where SkyDeck only shows
let trip = {}; // newest co-pilot message
let live = {}; // newest telemetry, also while a replay uses the flight display
let looked = false; // for a new version, once per page

function show(telemetry) {
  live = telemetry;
  if (document.body.dataset.view !== "replay") render(live);
}

function showState(state) {
  const [title, text] = NOTICES[state === "offline" && native ? "stored" : state];
  document.body.dataset.state = state;
  updateStatus(state);
  updateAwake(state);
  document.getElementById("notice-title").textContent = title;
  document.getElementById("notice-text").textContent = text;
  document.getElementById("link").textContent = LINKS[state] + (mock && state !== "offline" ? " (mock flight)" : "") + (away && state !== "offline" ? ", away from home" : "");
  if (state === "offline" || state === "waiting") {
    show({});
    trip = {};
    updateCopilot(trip);
  }
}

const handlers = {
  hello(data) {
    mock = data.mock;
    away = data.away;
    document.body.toggleAttribute("data-away", away);
    document.getElementById("version").textContent = data.version;
    greet(data);
    reloadTrail();
    if (!looked) lookForUpdate();
    looked = true;
  },
  device: updateDevice,
  status: (data) => showState(data.status),
  telemetry(data) {
    show(data);
    updatePosition(data);
    updateAircraft(data);
    updateControls(data);
    updateTestValues(data);
  },
  units(data) {
    if (!setUnits(data)) return;
    show(live);
    updateCopilot(trip);
    OPENED[document.body.dataset.view]();
  },
  copilot(data) {
    trip = data;
    updateCopilot(data);
    updateRoute(data);
    updateBriefing(data);
    updateRoster(data);
    updateSpeeds(data);
  },
  checklist: updateChecklist,
  update: () => lookForUpdate(1),
  simtest: updateTest,
  voice: updateVoice,
  alert: showAlert,
  landing(data) {
    showLanding(data);
    if (document.body.dataset.view === "logbook") openLogbook();
  },
};

const OPENED = { flight() {}, controls: openControls, briefing: openBriefing, checklist: openChecklist, map: openMap, logbook: openLogbook, replay: openReplay, roster: openRoster, settings: openSettings, test: openTest };
// These are reached from another view, so its tab stays marked.
const PARENT = { controls: "flight", replay: "logbook", test: "settings" };
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const tabs = [...document.querySelectorAll("[data-open]")];

/** Switch views, with a short cross-fade where the browser can do that. */
function openView(name) {
  if (name === document.body.dataset.view) return;
  if (document.startViewTransition && !calm.matches) document.startViewTransition(() => switchView(name));
  else switchView(name);
}

function switchView(name) {
  const before = document.body.dataset.view;
  document.body.dataset.view = name;
  for (const view of document.querySelectorAll(".view")) view.hidden = view.id !== `view-${name}`;
  for (const tab of tabs) {
    if (tab.dataset.open === (PARENT[name] ?? name)) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
  if (before === "replay") {
    closeReplay();
    render(live);
  }
  OPENED[name]();
}

for (const tab of tabs) tab.addEventListener("click", () => openView(tab.dataset.open));

document.addEventListener("open-view", (event) => openView(event.detail));

new Connection(
  // Unknown types are ignored so an older open page survives an update.
  (message) => handlers[message.type]?.(message.data),
  () => {
    showState("offline");
    if (!native) checkConnected(); // The app shows the way to a new code by itself.
  },
);
